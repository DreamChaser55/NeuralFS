"""Private native inventory evidence and the FCIF guarantees it can verify."""
from FCIF_to_FC2_Converter.campaign_missions import MissionFile
from FCIF_to_FC2_Converter.fcif_to_fc2 import CampaignMission, _get_advance_condition_reference


def requirements(campaign, sources):
    starting = campaign.get("starting_loadout") or {}
    required = {k: set(starting.get(k) or []) for k in ("ships", "weapons")}
    requested = {k: set(items) for k, items in required.items()}
    optional = {"ships": set(), "weapons": set()}
    missions = {}
    for raw, (path, authored) in zip(campaign["missions"], sources.items()):
        slot = CampaignMission.model_validate(raw)
        source = MissionFile.read(authored, _get_advance_condition_reference(slot))
        if source.error:
            raise ValueError(source.error)
        ships, weapons = source.data.player_loadout()
        allowed = dict(ships=sorted(ships), weapons=sorted(weapons))
        missions[path.stem.lower()] = {
            "required": {k: sorted(v) for k, v in required.items()}, "allowed": allowed,
            "optional": {k: sorted(v - required[k]) for k, v in optional.items()},
            "carryover": source.data.is_red_alert() or bool(source.data.carry_names())}
        for kind in requested:
            requested[kind].update(allowed[kind])
        for grant in source.unlocks:
            kind = "ships" if grant.operator == "allow-ship" else "weapons"
            requested[kind].add(grant.item)
            if grant.reachable:
                optional[kind].add(grant.item)
        for operator, item in source.guaranteed_unlocks:
            required["ships" if operator == "allow-ship" else "weapons"].add(item)
    return missions, {k: sorted(v) for k, v in requested.items()}


def compare_snapshot(previous, current):
    result = {}
    for kind in ("ships", "weapons", "slots"):
        before = previous.get(kind, {})
        after = current.get(kind, {})
        if isinstance(before, list):
            before = dict(enumerate(before, 1))
        if isinstance(after, list):
            after = dict(enumerate(after, 1))
        result[kind] = dict(added=sorted(after.keys()-before.keys()), missing=sorted(before.keys()-after.keys()),
                            changed=sorted(k for k in before.keys() & after.keys() if before[k] != after[k]))
    return result


def audit_inventory(report, trace):
    checks = []
    # Missing samples must be explicit, including a briefing with no inventory
    # row at all. The restore-only probe deliberately stops before launch.
    def key(row):
        return tuple(row.get(k) for k in ("run", "mission", "attempt"))

    snapshots = {key(r) for r in trace if r["kind"] == "inventory"}
    launches = {key(r) for r in trace if r["kind"] == "loadout"}
    for row in trace:
        expected = {"briefing_ready": ("Briefing inventory observed", snapshots),
                    "sortie_started": ("Launch loadout observed", launches)}.get(row["kind"])
        if expected and key(row) not in expected[1]:
            checks.append(dict(name=expected[0], observed=None, source="player_setup",
                               mission=row["mission"], run=row["run"], attempt=row["attempt"], status="inconclusive"))
    for row in trace:
        spec = report.get("equipment", {}).get(row.get("mission"))
        if not spec or row["kind"] not in {"loadout", "inventory"}:
            continue
        def check(name, observed, verdict):
            checks.append(dict(name=name, observed=observed, source="player_setup",
                               mission=row["mission"], run=row["run"], attempt=row["attempt"],
                               status="inconclusive" if verdict is None else
                               "passed" if verdict else "mission assertion failed"))

        if row["kind"] == "inventory":
            for kind, names in spec["required"].items():
                for name in names:
                    item = row.get(kind, {}).get(name, {})
                    check("Permission for " + name, item, item.get("unlocked"))
                # Only a fresh initial inventory is an exact starting-set check.
                # A saved pilot or a replay can carry optional grants.
                if (names and row.get("attempt") == 1 and not report.get("resumed_from")
                        and not report.get("pilot_template") and not spec["carryover"]
                        and report.get("expected_missions", [None])[0] == row["mission"]):
                    for name, item in sorted(row.get(kind, {}).items()):
                        if name not in names and name not in spec["optional"][kind] and item.get("unlocked") is True:
                            check("Unexpected starting permission for " + name, item, False)
        elif not spec["carryover"]:
            for kind, names in (("ships", [row["ship"]]), ("weapons", row["primary"]+row["secondary"])):
                for name in sorted(set(filter(None, names))):
                    check("Launch with " + name, name, name in spec["allowed"][kind] if spec["allowed"][kind] else None)
    report["inventory_checks"] = checks
    report["inventories"] = [r for r in trace if r["kind"] == "inventory"]
    report["launches"] = [r for r in trace if r["kind"] == "loadout"]
    if report["status"] in ("passed", "inconclusive"):
        for verdict in ("mission assertion failed", "inconclusive"):
            first = next((c for c in checks if c["status"] == verdict), None)
            if first:
                report.update(status=verdict, first_unmet=first)
                break
