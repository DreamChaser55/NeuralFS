from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .protocol import ACTIONS, MENUS, OPTION_FIELDS, observe, queue_rules, submit
from .runner import check_setup, run_case


def engine_options(parser):
    parser.add_argument("--profile", default="fsport25", help="fsport25 or a profile YAML with binary, fs2_root and mods")
    parser.add_argument("--binary")
    parser.add_argument("--fs2-root")


def flight_options(parser, timeout):
    engine_options(parser)
    parser.add_argument("--output", help="New run directory, defaults to .neuralfs-playtests/<run ID>")
    parser.add_argument("--launcher-output", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=int, default=timeout, help="Wall-clock deadline in seconds")
    parser.add_argument("--stall-timeout", type=int, default=75)
    parser.add_argument("--speed", type=int, choices=(1, 2, 4), default=1, help="In-game time compression")


def variant_options(parser):
    parser.add_argument("--variant", help="Replace the starting FSIF under its original in-game filename")
    parser.add_argument("--mission-variant", nargs=2, metavar=("MISSION", "FSIF"), action="append",
                        help="Replace a named campaign mission for this trial. May be repeated")
    parser.add_argument("--campaign-variant", help="Stage a proposed FCIF repair in its original mission context")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="neuralfs-playtest", description="Fly and verify a mission in FreeSpace Open.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Stage, fly and assess an isolated mission")
    run.add_argument("mission", type=Path)
    run.add_argument("--case", required=True)
    run.add_argument("--scenario", help="YAML sidecar, defaults to MISSION.playtest.yaml")
    flight_options(run, 540)
    run.add_argument("--campaign", help="Start a fresh authored FCIF and check its first handoff")
    variant_options(run)
    saved = run.add_mutually_exclusive_group()
    saved.add_argument("--pilot", help="Use a disposable copy of this FSO pilot JSON")
    saved.add_argument("--resume-run", help="Reopen the campaign from a completed run's saved test pilot and check the loadout")
    policy = run.add_mutually_exclusive_group()
    policy.add_argument("--policy", choices=("scripted", "live"), default="scripted")
    policy.add_argument("--replay", help="Replay decisions from a prior run directory at matching cockpit cues")
    playthrough = sub.add_parser("playthrough", help="Fly a complete live FCIF campaign")
    playthrough.add_argument("campaign", type=Path)
    playthrough.add_argument("--verify-restore", action="store_true", help="Compare saved inventory and stop before launch")
    playthrough.add_argument("--resume-run", type=Path, help="Copy the most recent verified checkpoint from this run")
    selection = playthrough.add_mutually_exclusive_group()
    selection.add_argument("--case", help="Run the named campaign scenario locally")
    playthrough.add_argument("--scenario", type=Path)
    selection.add_argument("--replay", help="Replay decisions from a completed campaign playthrough")
    variant_options(playthrough)
    flight_options(playthrough, 5400)
    playthrough.set_defaults(case=None, policy="live", mission=None, scenario=None, pilot=None)
    doctor = sub.add_parser("doctor", help="Check the configured FSO installation and ordered mods")
    engine_options(doctor)
    obs = sub.add_parser("observe", help="Read the pilot assignment, latest cockpit and new visible events")
    obs.add_argument("run", type=Path)
    obs.add_argument("--after", type=int, default=0)
    act = sub.add_parser("objective", help="Submit one bounded objective in response to a cockpit observation")
    act.add_argument("run", type=Path)
    act.add_argument("observation", type=int)
    act.add_argument("action", choices=sorted(ACTIONS))
    for arg in ("target", "recipient", "order"):
        act.add_argument("--" + arg, default="")
    act.add_argument("--duration", type=float, default=60)
    act.add_argument("--stop", default="objective reached")
    act.add_argument("--until-radio", default="", help="Interrupt immediately on this delivered radio text")
    act.add_argument("--speed", type=int, choices=(1, 2, 4))
    queue = sub.add_parser("queue", help="Replace live cue rules with a JSON array, or cancel an ID")
    queue.add_argument("run", type=Path)
    queue.add_argument("observation", type=int)
    mode = queue.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rules", type=json.loads)
    mode.add_argument("--cancel")
    act.add_argument("--menu", choices=MENUS)
    act.add_argument("--selector", choices=("named", "reticle", "bomb"))
    act.add_argument("--bank", choices=("primary", "secondary"))
    act.add_argument("--weapon")
    act.add_argument("--fire", choices=("primary", "secondary", "both"))
    act.add_argument("--centerline")
    act.add_argument("--speed-mps", type=float)
    act.add_argument("--tolerance-deg", type=float)
    act.add_argument("--radius-m", type=float)
    act.add_argument("--standoff-m", type=float)
    act.add_argument("--match-speed", action="store_true", default=None)
    act.add_argument("--threat", choices=("bomb", "asteroid"))
    serve = sub.add_parser("tools", help="Serve the agent's flight and post-flight tools over MCP stdio")
    serve.add_argument("--run", type=Path, help="Attach to this live run (or NEURALFS_PLAYTEST_RUN)")
    serve.add_argument("--root", type=Path, help="Workspace for relative source and run paths (default: current directory)")
    serve.add_argument("--static-catalog", action="store_true", help="Advertise stable schemas for clients that cache tools")
    opts = parser.parse_args(argv)
    try:
        if opts.command in ("run", "playthrough"):
            if opts.timeout < 1 or opts.stall_timeout < 1:
                parser.error("timeouts must be positive")
            if (opts.resume_run or opts.campaign_variant) and not opts.campaign:
                parser.error("--resume-run and --campaign-variant require --campaign")
            if opts.command == "playthrough":
                if opts.verify_restore and not opts.resume_run:
                    parser.error("--verify-restore requires --resume-run")
                if opts.scenario and not opts.case:
                    parser.error("--scenario requires --case")
                if opts.case:
                    opts.policy = "scripted"
                else:
                    opts.case = "campaign-playthrough"
            return run_case(opts)
        if opts.command == "doctor":
            result = check_setup(opts)
            print(json.dumps(result, ensure_ascii=True, indent=2))
            return 0 if result["ready"] else 2
        if opts.command == "tools":
            from .tools import serve_stdio
            return serve_stdio(opts.run, root=opts.root, static_catalog=opts.static_catalog)
        if opts.command == "queue":
            result = queue_rules(opts.run, opts.observation, opts.rules, opts.cancel)
        elif opts.command == "observe":
            result = observe(opts.run, opts.after)
        else:
            options = {key: getattr(opts, key) for key in OPTION_FIELDS if getattr(opts, key) is not None}
            result = submit(opts.run, opts.observation, opts.action, opts.target, opts.recipient,
                            opts.order, opts.duration, opts.stop, opts.until_radio, **options)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
