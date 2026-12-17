"""Stage an isolated FSO mod, supervise the client and produce a reproducible report."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import yaml

from common.sexp import SexpParser
from common.yaml_loader import UniqueKeyLoader
from common.text_styling_utils import flatten_fso_text, render_fso_punctuation

from .diagnosis import diagnose, warp_history
from .latency import latency_report
from .route import AttemptLimit, Route
from .campaign import CampaignMismatch, CampaignProgress, restore_checkpoint
from .protocol import (
    DECISION_FIELDS, EXIT_CODES, assertion_window, cache, evaluate, finite_number,
    matches, public_reader, queued, records, replay_rules, save_json, submit, validate_condition, validate_objective,
)

ASSETS = Path(__file__).parent
PROFILE_MODS = ["fsport-mediavps-4.7.2", "fsport-3.7.3", "MVPS-4.7.3", "MjnMHs-1.7.3"]
PROFILE_VERSION = (25, 0, 0)
BUILD_DIR = re.compile(r"FSO-(\d+)\.(\d+)\.(\d+)", re.I)
RETAIL_FILES = {"root_fs2.vp", "smarty_fs2.vp", "sparky_fs2.vp", "stu_fs2.vp"}
NATIVE_FATAL = re.compile(rb"^(?:ASSERTION:|FATAL ERROR:|LUA ERROR:)[^\r\n]*", re.M)
# Debriefing visibility is evaluated a second time for evidence. Only inspect
# expressions made entirely of queries and computations with no gameplay effects.
READ_ONLY = {
    "and", "or", "not", "true", "false", "=", "!=", ">", "<", ">=", "<=",
    "+", "-", "*", "min", "max", "abs", "string-equals", "string-less-than", "string-greater-than",
    "mission-time", "mission-time-msecs", "has-time-elapsed", "has-time-elapsed-msecs",
    "has-arrived", "has-arrived-delay", "has-departed", "has-departed-delay",
    "has-docked", "has-docked-delay", "has-undocked", "has-undocked-delay",
    "is-destroyed", "is-destroyed-delay", "is-goal-incomplete", "is-goal-true-delay", "is-goal-false-delay",
    "is-event-true", "is-event-false", "is-event-incomplete", "is-event-true-delay", "is-event-false-delay",
    "is-event-true-msecs-delay", "is-event-false-msecs-delay",
    "is-previous-goal-true", "is-previous-goal-false", "is-previous-goal-incomplete",
    "is-previous-event-true", "is-previous-event-false", "is-previous-event-incomplete",
}


def load_yaml(path):
    if path.suffix.casefold() == ".fsif":
        from FSIF_to_FS2_Converter.conditions import read_normalized
        value = read_normalized(path)
    else:
        value = yaml.load(path.read_text(encoding="utf-8-sig"), Loader=UniqueKeyLoader)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a YAML mapping in {path}")
    return value


def briefing_markers(mission, allowed):
    """Only mark navigation symbols on a stage whose text FSO actually delivers."""
    chart = {}
    briefing = (mission.get("mission_flow") or {}).get("briefing") or {}
    for stage in briefing.get("stages") or []:
        text = render_fso_punctuation(flatten_fso_text(stage["text"]))
        labels = []
        for icon in stage.get("icons") or []:
            label = render_fso_punctuation(flatten_fso_text(icon.get("label") or ""))
            if (label and label in text and (allowed is None or label in allowed)
                    and icon["icon_type"].lower() in ("waypoint", "jump node")):
                labels.append(label)
        if labels:
            chart[text] = labels
    return chart


def safe_stages(mission):
    debriefing = (mission.get("mission_flow") or {}).get("debriefing") or {}
    parser = SexpParser()
    result = []
    for stage in debriefing.get("stages") or []:
        condition = stage.get("display_condition")
        try:
            root, = parser.parse_field("( true )" if condition is None else condition)
        except (SyntaxError, RecursionError):
            result.append(False)
        else:
            result.append(all(node.text.casefold() in READ_ONLY for node in root.walk() if node.is_list))
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lua_literal(value):
    if value is None:
        return "nil"
    if isinstance(value, str):
        return '"' + "".join(chr(c) if 32 <= c < 127 and c not in (34, 92)
                             else f"\\{c:03}" for c in value.encode("utf-8")) + '"'
    if isinstance(value, dict):
        return "{" + ",".join("[" + lua_literal(k) + "]=" + lua_literal(v)
                              for k, v in value.items()) + "}"
    if isinstance(value, (list, tuple)):
        return "{" + ",".join(map(lua_literal, value)) + "}"
    return json.dumps(value, allow_nan=False)


def knossos_locations():
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        return (Path(appdata) / "KnossosNET" if appdata else None), None
    home = Path.home()
    if sys.platform == "darwin":
        support = home / "Library" / "Application Support"
        return support / "KnossosNET", support / "io.github.KnossosNET.Knossos_NET" / "FreespaceOpen"
    if sys.platform.startswith("linux"):
        config = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        base = config if config.is_absolute() else home / ".config"
        return base / "KnossosNET", home / "KnossosNET" / "FreespaceOpen"
    return None, None


def knossos_library():
    explicit = os.environ.get("NEURALFS_KNOSSOS")
    if explicit:
        return Path(explicit).expanduser().resolve()

    def is_library(path):
        return (path / "bin").is_dir() and (path / "FS2").is_dir()

    current = Path.cwd()
    if is_library(current):
        return current
    config, default = knossos_locations()
    candidates = []
    if config:
        try:
            data = json.loads((config / "settings.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            libraries = data.get("libraryPaths")
            locations = [*(libraries if isinstance(libraries, list) else []), data.get("base_path")]
            candidates = [Path(p) for p in locations if isinstance(p, str) and Path(p).is_absolute()]
    if default is not None:
        candidates.append(default)
    full = next((p for p in candidates if is_library(p)), None)
    partial = next((p for p in candidates if (p / "bin").is_dir() or (p / "FS2").is_dir()), None)
    return (full or partial or current).resolve()


def executable_file(path):
    return path.is_file() and (os.name == "nt" or os.access(path, os.X_OK))


def discover_binary(library):
    if sys.platform == "win32":
        host, suffixes = "windows", (".exe",)
    elif sys.platform == "darwin":
        host, suffixes = "macosx", ("",)
    else:
        host, suffixes = "linux", ("", ".appimage")
    machine = platform.machine().casefold()
    arm = machine in ("arm64", "aarch64")
    candidates = []
    for folder in (library / "bin").glob("FSO-*"):
        match = BUILD_DIR.fullmatch(folder.name)
        if not match:
            continue
        version = tuple(map(int, match.groups()))
        for path in folder.rglob("fs2_open*"):
            platform_dirs = {"windows", "linux", "macosx"}.intersection(path.relative_to(folder).parts[:-1])
            if platform_dirs - {host} or path.suffix.casefold() not in suffixes or not executable_file(path):
                continue
            name = path.name.casefold()
            if (arm and any(arch in name for arch in ("x64", "x86_64", "x86"))
                    or not arm and any(arch in name for arch in ("arm64", "aarch64"))):
                continue
            parent = path.parent.name.casefold()
            preferred_arch = machine in ("amd64", "x86_64") and parent.startswith("x64")
            priority = (version == PROFILE_VERSION, version, "fastdbg" in name or "debug" in name,
                        preferred_arch, parent == "x64_avx", name)
            candidates.append((priority, path))
    return max(candidates)[1] if candidates else None


def profile_paths(opts):
    if opts.profile == "fsport25":
        cfg = {"mods": PROFILE_MODS}
    else:
        cfg = load_yaml(Path(opts.profile).resolve())
    library = knossos_library()
    root = Path(opts.fs2_root or cfg.get("fs2_root") or os.environ.get("NEURALFS_FS2_ROOT")
                or library / "FS2").expanduser().resolve()
    executable = opts.binary or cfg.get("binary") or os.environ.get("NEURALFS_FSO_BINARY")
    if executable:
        binary = Path(executable).expanduser().resolve()
    else:
        binary = discover_binary(library)
    if binary is None or not executable_file(binary) or not root.is_dir():
        raise ValueError("Configure the FSO binary and FS2 data root using --binary and --fs2-root or NEURALFS_KNOSSOS")
    missing = RETAIL_FILES - {p.name.casefold() for p in root.iterdir() if p.is_file()}
    if missing:
        raise ValueError(f"Missing retail FS2 data under {root}: {', '.join(sorted(missing))}")
    mods = cfg.get("mods")
    if not isinstance(mods, list) or not all(isinstance(m, str) and m and
            Path(m).name == m and m not in (".", "..") and "," not in m and (root / m).is_dir() for m in mods):
        raise ValueError(f"Missing or invalid ordered mod dependencies under {root}: {mods}")
    return binary, root, mods


def check_setup(opts):
    try:
        binary, root, mods = profile_paths(opts)
    except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
        return {"ready": False, "profile": opts.profile, "reason": str(exc)}
    return {"ready": True, "profile": opts.profile, "binary": str(binary), "fs2_root": str(root), "mods": mods}


def convert(source, dest, log, validate_first=False):
    module = ("FCIF_to_FC2_Converter.fcif_to_fc2" if source.suffix.lower() == ".fcif"
              else "FSIF_to_FS2_Converter.fsif_to_fs2")
    with log.open("ab") as out:
        base = [sys.executable, "-m", module, str(source)]
        if validate_first:
            valid = subprocess.run([*base, "--validate-only"], stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.STDOUT, timeout=120)
            if valid.returncode:
                raise ValueError(f"Candidate validation failed for {source.name}. See {log}")
        proc = subprocess.run([*base, "-o", str(dest)], stdin=subprocess.DEVNULL,
                              stdout=out, stderr=subprocess.STDOUT, timeout=120)
    if proc.returncode or not dest.is_file():
        raise ValueError(f"Conversion failed for {source.name}. See {log}")


def stage_assets(source, data, mission):
    # FSIF fiction references are resolved relative to the source campaign.
    name = (mission.get("mission_flow") or {}).get("fiction_viewer")
    if name:
        filename = Path(name).name
        campaign = source.parent.parent if source.parent.name.lower() == "fsif" else source.parent
        locations = [source.parent / filename, campaign / "fiction" / filename, campaign / "data" / "fiction" / filename]
        design = campaign / "Detailed_Mission_Design_Documents"
        if design.is_dir():
            locations.extend(sorted(design.rglob(filename)))
        story = next((p for p in locations if p.is_file()), None)
        if story:
            (data / "fiction").mkdir(exist_ok=True)
            shutil.copy2(story, data / "fiction" / filename)
    for folder in (source.parent / "voice", source.parent / "data" / "voice", source.parent.parent / "data" / "voice"):
        if folder.is_dir():
            shutil.copytree(folder, data / "voice", dirs_exist_ok=True)


def validate_rules(rules):
    if not isinstance(rules, list):
        raise ValueError("Scripted rules must be a list")
    for index, rule in enumerate(rules, start=1):
        try:
            if not isinstance(rule, dict) or not isinstance(rule.get("do"), dict):
                raise ValueError("Each policy rule requires a cockpit condition and an objective")
            validate_condition(rule.get("when"))
            objective = rule["do"]
            if "action" not in objective or set(objective) - set(DECISION_FIELDS):
                raise ValueError("Supply an action and supported objective fields")
            validate_objective(**objective)
        except ValueError as exc:
            raise ValueError(f"Rule {index} {exc}") from exc


def case_policy(opts, run, src):
    saved_spec = Path(opts.replay) / "scenario.yaml" if opts.replay else None
    spec_file = Path(opts.scenario).resolve() if opts.scenario else (
        saved_spec.resolve() if saved_spec and saved_spec.is_file() else src.with_suffix(".playtest.yaml"))
    snapshot = run / "scenario.yaml"
    shutil.copyfile(spec_file, snapshot)
    spec = load_yaml(snapshot)
    policy = load_policy(spec, opts.case, spec_file, opts.campaign, opts.resume_run,
                         opts.policy == "scripted", opts.replay)
    return (*policy, spec_file, snapshot)


def load_policy(spec, name, spec_file, campaign=True, resume=False, scripted=True, replay=None):
    cases = spec.get("cases")
    if not isinstance(cases, dict) or not isinstance(cases.get(name), dict):
        raise ValueError(f"Unknown playtest case {name!r} in {spec_file}")
    case = cases[name]
    assignment = case.get("assignment")
    if not isinstance(assignment, str) or not assignment.strip() or not isinstance(case.get("checks"), list):
        raise ValueError("A case needs a pilot assignment and a list of checks")
    sample_seconds = spec.get("sample_seconds", 0.5)
    if not finite_number(sample_seconds) or not 0.1 <= sample_seconds <= 5:
        raise ValueError("sample_seconds must be between 0.1 and 5 mission seconds")
    limit = case.get("mission_timeout", 420)
    if not finite_number(limit) or limit <= 0:
        raise ValueError("mission_timeout must be a positive, finite number of mission seconds")
    for key in ("warp_start_timeout", "warp_departure_timeout"):
        if not finite_number(case.get(key, 15)) or case.get(key, 15) <= 0:
            raise ValueError(f"{key} must be positive simulation seconds")
    if type(case.get("warp_retries", 0)) is not int or case.get("warp_retries", 0) not in (0, 1):
        raise ValueError("warp_retries must be zero or one")
    markers = spec.get("markers", [])
    if not isinstance(markers, list) or not all(isinstance(n, str) and n.strip()
            and n.isprintable() for n in markers):
        raise ValueError("markers must be a list of non-blank navigation labels")
    watched = spec.get("watch_events", [])
    if not isinstance(watched, list) or not all(isinstance(n, str) and n and len(n) <= 64
            and all(c.isprintable() and c not in ('"', "\\") for c in n) for n in watched):
        raise ValueError("watch_events must contain named mission events")
    campaign_checks = case.get("campaign_checks", [])
    if not isinstance(campaign_checks, list):
        raise ValueError("campaign_checks must be a list")
    checks = [] if resume else list(case["checks"])
    if campaign:
        checks.extend(campaign_checks)
    authored_rules = case.get("rules", [])
    validate_rules(authored_rules)
    rules = authored_rules if scripted else []
    if replay:
        rules = replay_rules(Path(replay) / "decisions")
        validate_rules(rules)
    if not checks:
        raise ValueError("A case needs at least one assertion")
    for check in [*case["checks"], *campaign_checks]:
        if (not isinstance(check, dict) or ("expect" in check) == ("forbid" in check)
                or not all(isinstance(check.get(k), str) and check[k].strip() for k in ("name", "source"))
                or check.get("on_miss", "mission assertion failed") not in ("mission assertion failed", "inconclusive")):
            raise ValueError("Each assertion needs a name, source, after, and one expected or forbidden condition")
        for field in ("after", "expect", "forbid", "unless_seen"):
            if field == "after" or field in check:
                try:
                    validate_condition(check.get(field), assertion=True, forbidden=field == "forbid")
                except ValueError as exc:
                    raise ValueError(f"Assertion {check['name']!r} {field}: {exc}") from exc
        assertion_window(check)
    if resume:
        checks = [dict(c, after={"kind": "state", "name": "GS_STATE_BRIEFING"}) for c in checks]
    if case.get("warp_retries") and scripted and not replay:
        rules = [*rules, {"when": {"kind": "cockpit", "warp_retry_ready": True},
                          "do": {"action": "jump", "stop": "one fresh warp attempt"}}]
    return case, markers, sample_seconds, watched, rules, checks


def mission_sources(paths, start, opts):
    """Resolve candidate content independently of each mission's native filename."""
    authored = dict.fromkeys(paths)
    originals = {path.name.casefold(): path for path in paths}
    if opts.variant:
        authored[start] = Path(opts.variant).resolve(strict=True)
    for name, replacement in getattr(opts, "mission_variant", None) or []:
        filename = Path(name).with_suffix(".fsif").name.casefold()
        original = originals.get(filename)
        if original is None:
            raise ValueError(f"{name!r} is not a staged mission")
        if authored[original] is not None:
            raise ValueError(f"Multiple variants supplied for {original.name}")
        candidate = Path(replacement).resolve(strict=True)
        if not candidate.is_file() or candidate.suffix.casefold() != ".fsif":
            raise ValueError(f"Select an FSIF variant for {original.name}")
        authored[original] = candidate
    return {path: variant or path for path, variant in authored.items()}


def setup_run(opts, run, info):
    binary, root, mods = profile_paths(opts)
    playthrough = getattr(opts, "command", None) == "playthrough"
    src = None if playthrough else Path(opts.mission).resolve(strict=True)
    if playthrough:
        case = {"assignment": "Fly the campaign in order. Complete the primary objectives and follow recovery orders.",
                "mission_timeout": 1500}
        markers, sample_seconds, watched, checks = None, 0.5, [], []
        rules = replay_rules(Path(opts.replay) / "decisions", campaign=True) if opts.replay else []
        validate_rules(rules)
    else:
        case, markers, sample_seconds, watched, rules, checks, spec_file, snapshot = case_policy(opts, run, src)
        info.update(scenario=str(spec_file), scenario_sha256=digest(snapshot))
    data = cache(run).parent
    for folder in (data / "missions", data / "tables", cache(run), run / "decisions", run / "data"):
        folder.mkdir(parents=True, exist_ok=True)
    (cache(run) / "objective.txt").touch()
    stages = {}
    charts = {}
    player_ship = {}
    advance = {}
    paths = [src]
    if opts.campaign:
        from FCIF_to_FC2_Converter.fcif_to_fc2 import CampaignMission, campaign_advance_condition

        campaign = Path(opts.campaign).resolve(strict=True)
        authored_campaign = Path(opts.campaign_variant).resolve(strict=True) if opts.campaign_variant else campaign
        missions = load_yaml(authored_campaign).get("missions")
        if not isinstance(missions, list) or not missions:
            raise ValueError("A campaign requires at least one mission")
        paths = []
        for authored_slot in missions:
            slot = CampaignMission.model_validate(authored_slot)
            name = Path(slot.filename).with_suffix(".fsif").name
            possible = [src] if src and name.casefold() == src.name.casefold() else []
            possible.extend([campaign.parent / "fsif" / name, campaign.parent / name])
            path = next((p for p in possible if p.is_file()), possible[-1])
            paths.append(path)
            if playthrough:
                advance[path.stem.lower()] = campaign_advance_condition(slot)
        if playthrough:
            src = paths[0]
            info["expected_missions"] = [p.stem.lower() for p in paths]
            info["advance_conditions"] = advance
        elif paths[0] != src:
            raise ValueError("A fresh campaign case must start with its first mission")
    route = None
    prior_counts = {}
    revision = None
    if playthrough and opts.replay:
        prior_result = Path(opts.replay) / "result.json"
        if prior_result.is_file():
            revision = json.loads(prior_result.read_text(encoding="utf-8")).get("route")
    if playthrough and (revision is not None or opts.policy == "scripted" and not opts.replay):
        route = Route(opts, campaign, paths, run, info, load_policy, revision)
        route.recorded = rules
        if opts.resume_run:
            prior = json.loads((Path(opts.resume_run) / "checkpoint.json").read_text(encoding="utf-8"))
            prior_counts = prior["script"]["attempts"]
        rules = route
    sources = mission_sources(paths, src, opts)
    if opts.campaign:
        validation_source = authored_campaign
        replaced = authored_campaign != campaign or any(path != authored for path, authored in sources.items())
        if replaced:
            campaign_context = run / "source" / "fsif"
            campaign_context.mkdir(parents=True)
            for path, authored in sources.items():
                shutil.copy2(authored, campaign_context / path.name)
            validation_source = campaign_context.parent / campaign.name
            shutil.copy2(authored_campaign, validation_source)
        dest_campaign = data / "missions" / (campaign.stem + ".fc2")
        convert(validation_source, dest_campaign, run / "converter.log", replaced)
        info["campaign"] = {"path": str(campaign), "source": str(authored_campaign), "sha256": digest(authored_campaign),
                            "generated": digest(dest_campaign)}
    info["files"] = {}
    for path, authored in sources.items():
        dest = data / "missions" / path.with_suffix(".fs2").name
        convert(authored, dest, run / "converter.log", authored != path)
        parsed = load_yaml(authored)
        key = path.stem.lower()
        player_ship[key] = parsed["player_setup"]["start_ship"]
        charts[key] = briefing_markers(parsed, route.policies[key][0]["markers"] if route else markers)
        stages[key] = safe_stages(parsed)
        stage_assets(path, data, parsed)
        info["files"][path.name] = {"path": str(path), "source": str(authored),
                                    "sha256": digest(authored), "generated": digest(dest)}
    config = {"run": info["run"], "player": player_ship, "charts": charts,
              "safeStages": stages, "speed": opts.speed, "sampleSeconds": sample_seconds, "watch": watched,
              "limit": case.get("mission_timeout", 420), "campaign": bool(opts.campaign),
              "resume": bool(opts.resume_run) and not playthrough, "playthrough": playthrough,
              "nextShip": case.get("next_ship", ""), "advance": advance}
    if opts.campaign:
        from .inventory import requirements
        info["equipment"], config["inventory"] = requirements(load_yaml(authored_campaign), sources)
    config.update(warpStart=case.get("warp_start_timeout", 15),
                  warpDeparture=case.get("warp_departure_timeout", 30))
    if route:
        config.update(routes=route.settings, counts=prior_counts)
    script = (ASSETS / "pilot.lua").read_text(encoding="utf-8")
    (data / "tables" / "neuralfs-sct.lua").write_text("local cfg = " + lua_literal(config) + "\n" + script,
                                                       encoding="utf-8")
    (run / "fs2_open.ini").write_text("[Default]\nVideocardFs2open=OGL -(800x600)x32 bit\n", encoding="ascii")
    (run / "data" / "nfsplaytest_settings.ini").write_text("[Game]\nUnfocusedPause=false\n", encoding="ascii")
    if opts.pilot:
        pilot = Path(opts.pilot).resolve(strict=True)
        pilot_dir = run / "data" / "players"
        pilot_dir.mkdir(exist_ok=True)
        shutil.copy2(pilot, run / "initial-pilot.json")
        shutil.copy2(run / "initial-pilot.json", pilot_dir / "NfsPilot.json")
        info["pilot_template"] = str(pilot)
    if opts.resume_run and not playthrough:
        prior = Path(opts.resume_run).resolve(strict=True)
        previous = json.loads((prior / "result.json").read_text(encoding="utf-8"))
        if previous.get("campaign", {}).get("generated") != info["campaign"]["generated"]:
            raise ValueError("The saved test pilot belongs to a different campaign revision")
        saves = prior / "data" / "players"
        if not (saves / "NfsPilot.json").is_file() or not list(saves.glob("NfsPilot.*.csg")):
            raise ValueError("The previous run has no saved campaign pilot")
        shutil.copytree(saves, run / "data" / "players")
        info["resumed_from"] = str(prior)
    save_json(run / "assignment.json", {"run": info["run"], "assignment": case["assignment"], "wire_version": 2, "capabilities": ["compression", "navigation", "queue"],
                                       "policy": "replay" if opts.replay else opts.policy})
    info.update(mission=str(src), binary=str(binary), binary_sha256=digest(binary), mods=mods, fs2_root=str(root),
                speed=opts.speed)
    if opts.profile != "fsport25":
        info["profile"] = str(Path(opts.profile).resolve())
    if os.name == "nt":
        bindir = run / "engine"
        bindir.mkdir()
        for lib in binary.parent.glob("*.dll"):
            shutil.copy2(lib, bindir / lib.name)
        shutil.copy2(binary, bindir / binary.name)
        binary = bindir / binary.name
    flags = ["-parse_cmdline_only", "-mod", ",".join(["nfsplaytest", *mods]), "-window",
             "-no_unfocused_pause", "-noninteractive", "-nosound", "-nomovies", "-nograb"]
    if opts.campaign:
        flags.extend(["-campaign", Path(opts.campaign).stem])
    else:
        flags.extend(["-start_mission", src.with_suffix(".fs2").name])
    return [str(binary), *flags], root, rules, checks


def check_native_log(path, offset, *, final=False):
    try:
        with path.open("rb") as stream:
            stream.seek(offset)
            chunk = stream.read()
    except FileNotFoundError:
        return offset
    except PermissionError:
        if final:
            raise
        # Windows can temporarily deny reads while FSO holds the file.
        return offset
    complete = len(chunk) if final else chunk.rfind(b"\n") + 1
    fatal = NATIVE_FATAL.search(chunk, endpos=complete)
    if fatal:
        raise RuntimeError(fatal.group().decode("utf-8", errors="replace"))
    return offset + complete


class ReplayDiverged(Exception):
    """The recorded launch no longer belongs to the verified briefing."""


def launch_scripted(run, briefing, recorded=None):
    # The public and verifier logs are flushed independently. Either can arrive first.
    cue = next((r for r in public_reader(run).refresh().after(briefing["id"] - 1)
                if r["id"] == briefing["id"]), None)
    if cue is None:
        return False
    if any(cue.get(k) != briefing[k] for k in ("kind", "run", "attempt", "mission")):
        raise ValueError("Public briefing disagrees with the verified campaign sortie")
    if recorded is not None:
        if not recorded or recorded[0]["do"]["action"] != "launch" or not matches(cue, recorded[0]["when"]):
            raise ReplayDiverged("No matching recorded launch for this briefing")
        rule = recorded[0]
        submit(run, cue["id"], trigger=rule["when"], **rule["do"])
        recorded.pop(0)
    else:
        submit(run, cue["id"], "launch", trigger={"kind": "briefing_ready"})
    return True


def supervise(opts, run, cmd, root, rules, campaign=None):
    env = dict(os.environ, FSO_PREFERENCES_PATH=str(run))
    startup = None
    if os.name == "nt":
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 0
    start = progress = time.monotonic()
    pub_offset = trace_offset = log_offset = 0
    last_state = None
    awaiting_launch = False
    route = rules if isinstance(rules, Route) else None
    remaining = list(route.recorded if route else rules)
    launch_pending = False
    launch_time = None
    pending = []
    native = run / "data" / "fs2_open.log"
    with (run / "process.log").open("wb") as out:
        proc = subprocess.Popen(cmd, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, startupinfo=startup)
        try:
            while proc.poll() is None:
                now = time.monotonic()
                trace, trace_offset = records(cache(run) / "trace.jsonl", trace_offset)
                if trace:
                    progress = now
                    for row in trace:
                        if row["kind"] == "state":
                            last_state = row["name"]
                        if campaign:
                            campaign.feed(row)
                            if row["kind"] == "briefing_ready":
                                if getattr(opts, "verify_restore", False):
                                    raise RestoreComplete
                                awaiting_launch = True
                                if route:
                                    if not opts.replay:
                                        remaining = list(route.active["rules"])
                                    pending.clear()
                                    launch_pending = True
                                    launch_time = now
                            elif (row["kind"] == "objective" and row["action"] == "launch"
                                  and row.get("status") == "received" and campaign.active_sortie(row)
                                  and row.get("decision") == campaign.current["id"]):
                                awaiting_launch = False
                error = next((r["reason"] for r in trace if r["kind"] == "error"), None)
                if error:
                    raise RuntimeError(error)
                log_offset = check_native_log(native, log_offset)
                if now - start > opts.timeout:
                    raise RuntimeError(f"Wall-clock deadline exceeded in {last_state or 'startup'}")
                if now - progress > opts.stall_timeout and not (awaiting_launch and last_state == "GS_STATE_BRIEFING"):
                    reason = f"No Lua progress in {last_state}" if last_state else "No Lua startup heartbeat"
                    raise RuntimeError(reason)
                public, pub_offset = records(cache(run) / "cockpit.jsonl", pub_offset)
                if route:
                    if awaiting_launch and now - launch_time > opts.stall_timeout:
                        raise RuntimeError("Scripted briefing or launch receipt timed out")
                    if launch_pending and launch_scripted(run, campaign.current, remaining if opts.replay else None):
                        launch_pending = False
                    public = [r for r in public if campaign.active_sortie(r) and not campaign.debrief
                              and r["id"] > campaign.current["id"]]
                if route and campaign.debrief:
                    pending.clear()
                pending.extend(public)
                while pending and not (route and awaiting_launch):
                    row = pending[0]
                    candidates = remaining[:1] if opts.replay else remaining
                    live = opts.policy == "live" and not opts.replay
                    if live:
                        if row["kind"] in {"briefing_ready", "mission_debrief", "ended"}:
                            (run / "queue.json").unlink(missing_ok=True)
                        candidates = queued(run, row)
                    started_match = time.monotonic()
                    rule = next((r for r in candidates if matches(row, r["when"])), None)
                    if rule:
                        try:
                            submit(run, row["id"], trigger=rule["when"],
                                   match_ms=(time.monotonic()-started_match)*1000,
                                   automatic=rule if live else None, **rule["do"])
                        except (PermissionError, BlockingIOError):
                            break
                        if not live:
                            del remaining[:remaining.index(rule) + 1]
                    pending.pop(0)
                time.sleep(0.06)
            check_native_log(native, log_offset, final=True)
            if campaign:
                tail, _ = records(cache(run) / "trace.jsonl", trace_offset)
                for row in tail:
                    campaign.feed(row)
            if proc.returncode:
                raise RuntimeError(f"FSO exited with code {proc.returncode}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    return remaining


def remove_engine_copies(engine):
    """Best-effort cleanup of this run's staged binary and libraries."""
    warnings = []
    if not engine.is_dir():
        return warnings
    for copy in engine.iterdir():
        if copy.suffix.casefold() not in (".dll", ".exe") or not copy.is_file():
            continue
        for attempt in range(5):
            try:
                copy.unlink(missing_ok=True)
                break
            except OSError as exc:
                if isinstance(exc, PermissionError) and attempt < 4:
                    time.sleep(0.05)
                    continue
                warnings.append(f"Could not remove {copy.name}: {exc}")
                break
    return warnings


class RestoreComplete(Exception):
    """Stop the disposable engine after checking the restored briefing."""


def run_case(opts):
    playthrough = getattr(opts, "command", None) == "playthrough"
    run_id = uuid.uuid4().hex
    run = Path(opts.output or Path(".neuralfs-playtests") / run_id).resolve()
    if getattr(opts, "launcher_output", False):
        if not (run / "launcher.log").is_file() or {path.name for path in run.iterdir()} != {"launcher.log"}:
            raise ValueError("The launcher output directory must contain only launcher.log")
    else:
        run.mkdir(parents=True, exist_ok=False)
    print(f"Run directory: {run}", flush=True)
    policy = "replay" if opts.replay else opts.policy
    report = {"run": run_id, "case": opts.case, "policy": policy, "profile": opts.profile,
              "status": "runner error", "trace": "nfsplaytest/data/cache/trace.jsonl",
              "native_log": "data/fs2_open.log", "process_log": "process.log"}
    if getattr(opts, "launcher_output", False):
        report["launcher_log"] = "launcher.log"
    if playthrough:
        report["mode"] = "playthrough"
    campaign = None
    try:
        cmd, root, rules, checks = setup_run(opts, run, report)
        if playthrough:
            order = report["expected_missions"]
            checkpoint = restore_checkpoint(opts.resume_run, run, report, order) if opts.resume_run else None
            campaign = CampaignProgress(run, report, order, checkpoint, rules if isinstance(rules, Route) else None)
        remaining = supervise(opts, run, cmd, root, rules, campaign)
        trace, _ = records(cache(run) / "trace.jsonl")
        errors = [r for r in trace if r["kind"] == "error"]
        if errors:
            raise RuntimeError(errors[0]["reason"])
        if not trace or trace[-1]["kind"] != "finished":
            raise RuntimeError("The engine exited without a terminal trace record")
        checks = evaluate(checks, trace)
        if opts.replay:
            expected = len(rules.recorded if isinstance(rules, Route) else rules)
            report["replay"] = {"original": str(Path(opts.replay).resolve()), "expected": expected,
                                "matched": expected - len(remaining)}
            if remaining:
                checks.append({"name": "Replay reached every recorded cockpit cue", "source": "recorded decisions",
                               "status": "inconclusive", "expect": remaining[0]["when"], "observed": None})
        report["checks"] = checks
        report["status"] = next((s for s in ("mission assertion failed", "inconclusive")
                                 if any(c["status"] == s for c in checks)), "passed")
        report["first_unmet"] = (
            next((c for c in checks if c["status"] == report["status"]), None)
            if report["status"] != "passed" else None
        )
        if campaign and not campaign.terminal:
            report["status"] = "inconclusive"
    except RestoreComplete:
        report.update(status="passed" if "inventory_restore" in report else "inconclusive",
                      mode="verify-restore", checks=[])
    except (AttemptLimit, ReplayDiverged) as exc:
        report.update(status="inconclusive", reason=str(exc))
    except CampaignMismatch as exc:
        report.update(status="mission assertion failed", reason=str(exc))
    except KeyboardInterrupt:
        report.update(status="inconclusive", reason="The playtest was stopped")
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        report["reason"] = str(exc)
    finally:
        (run / "queue.json").unlink(missing_ok=True)
        if campaign:
            report.update(campaign.summary())
            if campaign.route and report.get("mode") != "verify-restore":
                campaign.route.reconcile(report, campaign.terminal)
            if report["status"] == "inconclusive" and not report["first_unmet"]:
                mission = (campaign.current or {}).get("mission")
                report["first_unmet"] = {"name": "The campaign did not reach its native ending",
                                         "source": "FreeSpace Open campaign sequence", "mission": mission}
        try:
            warnings = remove_engine_copies(run / "engine")
        except OSError as exc:
            warnings = [f"Could not inspect staged engine copies: {exc}"]
        if warnings:
            report["cleanup_warnings"] = warnings
        try:
            trace, _ = records(cache(run) / "trace.jsonl")
            report["latency"] = latency_report(run, trace, opts.speed)
            report["public_reader_fallbacks"] = public_reader(run).fallbacks
            report["loadout"] = next((r for r in trace if r["kind"] == "loadout"), None)
            report["decisions"] = [json.loads(p.read_text(encoding="utf-8"))
                                   for p in sorted((run / "decisions").glob("*.json"))]
            if report.get("equipment") and playthrough:
                from .inventory import audit_inventory
                audit_inventory(report, trace)
            report["warps"] = warp_history(trace)
            report["diagnosis"] = diagnose(report, trace, run)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report["diagnosis"] = {"version": 1, "category": "unknown", "confidence": "unknown", "reason": str(exc)}
        save_json(run / "result.json", report)
    print(f"{report['status']}: {report.get('reason') or run / 'result.json'}", flush=True)
    return EXIT_CODES[report["status"]]
