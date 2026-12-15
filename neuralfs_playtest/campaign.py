"""Verify campaign progress from native briefing and debrief records."""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

from .protocol import cache, save_json


class CampaignMismatch(ValueError):
    """The game reached a different outcome or briefing than the campaign requires."""


def campaign_revision(report):
    def hashes(file):
        return {key: file[key] for key in ("sha256", "generated")}

    return {"campaign": hashes(report["campaign"]),
            "missions": {name: hashes(file) for name, file in report["files"].items()}}


def mission_content(native):
    """Keep the converted mission content apart from its generated timestamps."""
    header = False
    content = []
    for line in native.splitlines(keepends=True):
        if line.startswith(b"#"):
            header = line.strip() == b"#Mission Info"
        if not (header and line.startswith((b"$Created:", b"$Modified:"))):
            content.append(line)
    return b"".join(content)


def matching_revision(before, after, previous, run):
    if before["campaign"] != after["campaign"] or before["missions"].keys() != after["missions"].keys():
        return False
    for name, expected in before["missions"].items():
        actual = after["missions"][name]
        if expected["sha256"] != actual["sha256"]:
            return False
        if expected["generated"] == actual["generated"]:
            continue
        staged = Path(name).with_suffix(".fs2").name
        original = (cache(previous).parent / "missions" / staged).read_bytes()
        regenerated = (cache(run).parent / "missions" / staged).read_bytes()
        if (hashlib.sha256(original).hexdigest() != expected["generated"]
                or mission_content(original) != mission_content(regenerated)):
            return False
    return True


def restore_checkpoint(previous, run, report, order):
    previous = Path(previous).resolve(strict=True)
    checkpoint = json.loads((previous / "checkpoint.json").read_text(encoding="utf-8"))
    if not matching_revision(checkpoint["revision"], campaign_revision(report), previous, run):
        raise ValueError("The campaign checkpoint belongs to a different campaign or mission revision")
    if checkpoint.get("script", {}).get("revision") != report.get("route"):
        raise ValueError("The campaign checkpoint belongs to a different scenario or policy")
    if "checksum" in checkpoint:
        checksum = checkpoint.pop("checksum")
        if checksum != checkpoint_digest(checkpoint):
            raise ValueError("Campaign checkpoint checksum mismatch")
    elif report.get("route"):
        raise ValueError("Missing scripted checkpoint checksum")
    completed = checkpoint["completed"]
    if (completed != order[:len(completed)] or len(completed) >= len(order)
            or checkpoint["next_mission"] != order[len(completed)]):
        raise ValueError("The saved campaign checkpoint has an invalid mission sequence")
    saves = (previous / checkpoint["players"]).resolve(strict=True)
    if not saves.is_relative_to(previous / "checkpoints"):
        raise ValueError("The saved pilot must be inside the run's checkpoints directory")
    if "save_hashes" in checkpoint and save_hashes(saves) != checkpoint["save_hashes"]:
        raise ValueError("The checkpoint pilot or save changed")
    copy_pilot(saves, run / "data" / "players", Path(report["campaign"]["path"]).stem)
    report["resumed_from"] = str(previous)
    report["resumed_checkpoint"] = {"next_mission": checkpoint["next_mission"], "run": checkpoint["run"]}
    return checkpoint


def copy_pilot(source, destination, campaign):
    pilot = source / "NfsPilot.json"
    save_name = f"NfsPilot.{campaign}.csg".casefold()
    save = next((path for path in source.iterdir() if path.name.casefold() == save_name), None)
    if not pilot.is_file() or save is None or not save.is_file():
        raise ValueError("The verified briefing has no matching isolated FSO pilot and campaign save")
    destination.mkdir(parents=True, exist_ok=True)
    for path in (pilot, save):
        shutil.copy2(path, destination / path.name)


def checkpoint_digest(checkpoint):
    return hashlib.sha256(json.dumps(checkpoint, sort_keys=True).encode()).hexdigest()


def save_hashes(players):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in players.iterdir() if p.is_file()}


class CampaignProgress:
    def __init__(self, run, report, order, checkpoint=None, route=None):
        self.route = route
        self.inventory = []
        self.saved_inventory = (checkpoint or {}).get("inventory")
        self.latest_inventory = None
        if checkpoint and route:
            route.restore(checkpoint)
        self.run = run
        self.report = report
        self.order = order
        self.current = None
        self.debrief = None
        self.advance = None
        self.terminal = None
        self.completed = list((checkpoint or {}).get("completed", ()))
        self.sorties = list((checkpoint or {}).get("sorties", ()))
        self.handoffs = list((checkpoint or {}).get("handoffs", ()))
        self.briefings = []
        self.checkpoint = None
        self.resuming = checkpoint is not None
        self.first_unmet = None

    def mismatch(self, message, observed):
        self.first_unmet = {"name": message, "source": "FreeSpace Open campaign sequence",
                            "mission": observed.get("mission"), "observed": observed}
        raise CampaignMismatch(message)

    def feed(self, row):
        kind = row["kind"]
        if kind == "inventory":
            self.latest_inventory = row
        if self.route:
            if row.get("run") != self.report["run"]:
                raise ValueError("Trace belongs to a different run")
            if kind in {"selectable_ship", "selectable_weapon", "inventory"}:
                self.inventory.append(row)
            elif self.route.active and self.active_sortie(row):
                self.route.rows.append(row)
        if kind == "briefing_ready":
            self.briefing(row)
        elif kind == "campaign_advance":
            if (not self.active_sortie(row) or self.debrief is not None or self.advance is not None):
                self.mismatch("Campaign advance evidence does not belong to the active campaign sortie", row)
            self.advance = row
        elif kind == "mission_debrief":
            if not self.active_sortie(row) or self.debrief is not None or not row["campaign"]:
                self.mismatch("Debrief does not belong to the active campaign sortie", row)
            all_primary_complete = all(g["status"] == "complete" for g in row["primary"])
            advances = self.verified_advance(row, all_primary_complete)
            self.debrief = {**row, "all_primary_complete": all_primary_complete, "advances": advances}
            if self.advance is not None:
                self.debrief["advance_condition"] = self.advance["condition"]
            self.sorties.append(self.debrief)
        elif kind == "campaign_terminal":
            if (not self.order or self.terminal or not self.debrief or not self.succeeded()
                    or self.completed != self.order[:-1]
                    or self.debrief["mission"] != self.order[-1]):
                self.mismatch("The campaign reached its ending before all mission advances were verified", row)
            self.completed.append(self.order[-1])
            self.terminal = row
            if self.route:
                self.route.close(self.debrief)

    def active_sortie(self, row):
        return self.current and all(row.get(key) == self.current[key] for key in ("mission", "attempt"))

    def verified_advance(self, row, all_primary_complete):
        conditions = self.report.get("advance_conditions")
        if conditions is None:
            return all_primary_complete and not row["must_replay"]
        condition = conditions[row["mission"]]
        if condition is None:
            satisfied = True
        elif (self.advance is None or self.advance.get("condition") != condition
                or type(self.advance.get("satisfied")) is not bool):
            self.mismatch("No native result for the authored campaign advance condition", row)
        else:
            satisfied = self.advance["satisfied"]
        if row["must_replay"] is not (not satisfied):
            self.mismatch("The native replay requirement disagrees with the authored advance condition", row)
        return satisfied

    def succeeded(self):
        return self.debrief["advances"]

    def briefing(self, row):
        mission = row["mission"]
        self.briefings.append(row)
        if not row["campaign"]:
            self.mismatch("The briefing was reached outside campaign mode", row)
        if len(self.completed) >= len(self.order):
            self.mismatch("The campaign reached a briefing after its final mission", row)
        expected = self.order[len(self.completed)]
        checkpoint_needed = self.resuming
        if self.current is not None:
            previous = self.current["mission"]
            self.handoffs.append({"from": previous, "mission": mission, "campaign": True,
                                   "attempt": row["attempt"], "run": row["run"]})
            if self.debrief is None:
                self.mismatch("The campaign reached another briefing before a native debrief", row)
            if self.succeeded():
                successor = len(self.completed) + 1
                expected = self.order[successor] if successor < len(self.order) else "the campaign ending"
                if mission != expected:
                    self.mismatch(f"Expected {expected} after {previous}, reached {mission}", row)
                self.completed.append(previous)
                checkpoint_needed = True
        if mission != expected:
            self.mismatch(f"Expected the {expected} briefing, reached {mission}", row)
        if self.resuming and self.saved_inventory:
            from .inventory import compare_snapshot
            if not self.latest_inventory:
                raise ValueError("No inventory at restored briefing")
            diff = compare_snapshot(self.saved_inventory, self.latest_inventory)
            self.report["inventory_restore"] = diff
            if any(any(fields.values()) for fields in diff.values()):
                self.mismatch("Saved briefing inventory changed", self.latest_inventory)
        if self.route and self.current:
            if row["attempt"] <= self.current["attempt"]:
                self.mismatch("Stale campaign attempt", row)
            self.route.close(self.debrief, row, self.inventory)
            checkpoint_needed = True
        self.inventory = []
        if checkpoint_needed:
            self.save_checkpoint(row)
        self.current, self.debrief, self.advance = row, None, None
        if self.route:
            self.route.begin(row)
        self.resuming = False
        save_json(self.run / "briefing.json", {"observation": row["id"], "attempt": row["attempt"]})

    def save_checkpoint(self, row):
        folder = self.run / "checkpoints" / uuid.uuid4().hex
        players = folder / "players"
        copy_pilot(self.run / "data" / "players", players, Path(self.report["campaign"]["path"]).stem)
        self.checkpoint = {"run": row["run"], "next_mission": row["mission"],
                           "players": players.relative_to(self.run).as_posix(),
                           "revision": campaign_revision(self.report), "completed": list(self.completed),
                           "sorties": list(self.sorties), "handoffs": list(self.handoffs)}
        if self.route:
            self.checkpoint["script"] = self.route.state()
        self.checkpoint["inventory"] = self.latest_inventory
        self.checkpoint["save_hashes"] = save_hashes(players)
        self.checkpoint["checksum"] = checkpoint_digest(self.checkpoint)
        save_json(self.run / "checkpoint.json", self.checkpoint)

    def summary(self):
        return {"expected_missions": self.order, "completed": self.completed, "sorties": self.sorties,
                "briefings": self.briefings, "handoffs": self.handoffs, "terminal": self.terminal,
                "checkpoint": self.checkpoint and {"next_mission": self.checkpoint["next_mission"],
                                                   "run": self.checkpoint["run"], "manifest": "checkpoint.json"},
                "first_unmet": self.first_unmet or self.report.get("first_unmet")}
