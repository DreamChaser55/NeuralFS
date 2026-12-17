"""Build a read-only offline view of authored mission geometry and dependencies."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
from html import escape
from itertools import product
import json
from pathlib import Path

from common.sexp import integer_literal
from common.utils import atomic_write
from .validator.diagnostics import locate
from .validator.event_index import literal


def world(position, axes, local):
    """FSO right, up and forward are stored in rows."""
    return [position[i] + sum(local[j]*axes[3*j+i] for j in range(3)) for i in range(3)]


def intersection(a, b, box):
    """Clip the segment against each pair of oriented faces."""
    lo, hi = 0., 1.
    for axis, half in zip(box["axes"], box["extents"]):
        start = sum((av-c)*v for av, c, v in zip(a, box["center"], axis))
        delta = sum((bv-av)*v for av, bv, v in zip(a, b, axis))
        if abs(delta) < 1e-8:
            if abs(start) > half:
                return None
            continue
        left, right = sorted(((-half-start)/delta, (half-start)/delta))
        lo, hi = max(lo, left), min(hi, right)
        if lo > hi:
            return None
    return [x+lo*(y-x) for x, y in zip(a, b)]


def overlay(directory, mission, digest):
    from neuralfs_playtest.protocol import finite_number, records
    directory = Path(directory).resolve()
    info = json.loads((directory / "result.json").read_text(encoding="utf-8"))
    if info.get("files", {}).get(mission.name, {}).get("sha256") != digest:
        raise ValueError("Completed run and mission revision do not match")
    trace = (directory / info["trace"]).resolve()
    if not trace.is_relative_to(directory):
        raise ValueError("Trace must be inside the completed run")
    rows = records(trace)[0]
    if not rows or rows[-1]["kind"] != "finished" or rows[-1].get("run") != info["run"]:
        raise ValueError("A completed trace is required")
    result = []
    for row in rows:
        if row.get("mission") != mission.stem.lower() or row.get("run") != info["run"]:
            continue
        if "position" in row:
            position = row["position"]
            if not isinstance(position, list) or len(position) != 3 or not all(map(finite_number, position)):
                raise ValueError("Invalid observed position in completed trace")
        if row["kind"] in {"event", "message_id", "goal", "cockpit", "position", "mission_debrief", "debrief"}:
            result.append({k: row[k] for k in ("kind", "time", "attempt", "name", "status", "markers", "position")
                           if k in row})
    if not result:
        raise ValueError("The completed run contains no observations for this mission")
    return result


def event_record(item, root):
    guard = item.guard
    time = None
    if guard.text in {"has-time-elapsed", "has-time-elapsed-msecs"} and len(guard.children) == 1:
        value = integer_literal(guard.children[0])
        if value is not None:
            time = value / (1000 if guard.text.endswith("msecs") else 1)
    return dict(name=item.name, field=item.path, source=locate(root, item.path), fixed=time,
                edges=[asdict(edge) for edge in item.edges],
                resets=[literal(c) for r in item.calls("reset-event") for c in r.children],
                terminal=bool(item.calls("end-mission")), guard=repr(guard),
                actions=[repr(a) for a in item.actions], primary=item.primary)


def model(validator, source, trace=None):
    source = Path(source)
    mission, index, root = validator.mission, validator.event_index, validator.fsif_root_node
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    data = dict(version=1, name=mission.mission_info.name, sha256=digest, player=mission.player_setup.start_ship,
                validation=validator.diagnostic_report(),
                entities=[], paths=mission.waypoints, intersections=[], volumes=[], moves=[],
                events=[event_record(item, root) for item in index.events.values()],
                goals=[event_record(item, root) for item in index.goals.values()],
                observations=overlay(trace, source, digest) if trace else [])
    ships = {s.name: s for s in mission.ships}
    wings = {s.name: w for w in mission.wings for s in w.ships}
    for ship in mission.ships:
        owner = wings.get(ship.name, ship)
        arrival = index.arrivals.get(ship.name)
        field = "entities.wings" if ship.name in wings else "entities.ships"
        mode = validator._arrival_mode(owner)
        position = validator._effective_arrival_position(owner, ships, ship.position)
        bounds = validator._get_world_obb(ship.ship_class, ship.orientation, position) if position else None
        approximate = ship.ship_class not in validator.ship_bounding_boxes
        data["entities"].append(dict(id=ship.name, kind=ship.ship_class, team=ship.team,
            position=position, authored=ship.position, orientation=ship.orientation, bounds=bounds,
            radius=validator._get_ship_radius(ship.ship_class), approximate=approximate,
            method=mode, anchor=owner.arrival_anchor, uncertain=mode != "hyperspace",
            owner=owner.name, cue=owner.arrival_cue, delay=owner.arrival_delay, field=field,
            phase="Launch" if arrival and arrival.initial else "Conditional" if arrival else "Unknown",
            source=locate(root, field, [owner.name])))
        if bounds and mode == "hyperspace" and arrival and arrival.initial:
            for name, points in mission.waypoints.items():
                for segment, (a, b) in enumerate(zip(points, points[1:]), 1):
                    hit = intersection(a, b, bounds)
                    if hit:
                        data["intersections"].append(dict(route=name, segment=segment, ship=ship.name,
                                                          approximate=approximate, position=hit))
    for node in mission.jump_nodes:
        data["entities"].append(dict(id=node.name, kind="Jump node", team="Navigation", position=node.position,
                                     phase="Chart", source=locate(root, "entities.jump_nodes", [node.name])))
    for path, points in mission.waypoints.items():
        for i, point in enumerate(points, 1):
            data["entities"].append(dict(id=f"{path}:{i}", kind="Waypoint", team="Navigation", position=point,
                                         phase="Chart", path=path, order=i, source=locate(root, "entities.waypoints."+path)))
    for event in index.events.values():
        for call in event.calls("set-object-position"):
            if len(call.children) >= 4:
                name, *coords = call.children[:4]
                data["moves"].append(dict(entity=literal(name), event=event.name, expression=repr(call),
                                          position=[integer_literal(c) for c in coords]))
        for node in event.guard.walk():
            if node.text != "is-in-box" or len(node.children) not in (7, 8):
                continue
            args = node.children
            values = [integer_literal(c) for c in args[1:7]]
            frame = literal(args[7]) if len(args) == 8 else None
            ship = ships.get(frame)
            points = []
            if None not in values and (ship or len(args) == 7):
                points = [world(ship.position, ship.orientation, point) if ship else point
                          for point in product(values[:2], values[2:4], values[4:])]
            data["volumes"].append(dict(event=event.name, subject=literal(args[0]), frame=frame,
                                        local=values, points=points, source=locate(root, event.path)))
    return data


def write_html(validator, source, output, trace=None):
    destination = Path(output)
    if destination.suffix.lower() not in {".htm", ".html"}:
        raise ValueError("Select an .html filename for the report")
    data = model(validator, source, trace)
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    page = Path(__file__).with_name("mission_report.html").read_text(encoding="utf-8")
    rows = "".join("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in
                   (e["id"], e["team"], e["kind"], e["phase"], e["position"] or "Unknown",
                    e["source"].get("line", "—"))) + "</tr>" for e in data["entities"])
    page = page.replace("<!--DATA-->", payload).replace("<!--ROWS-->", rows)
    atomic_write(destination, page)
