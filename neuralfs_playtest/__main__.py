from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .protocol import ACTIONS, observe, submit
from .runner import run_case


def main(argv=None):
    parser = argparse.ArgumentParser(prog="neuralfs-playtest", description="Fly and verify a mission in FreeSpace Open.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Stage, fly and assess an isolated mission")
    run.add_argument("mission", type=Path)
    run.add_argument("--case", required=True)
    run.add_argument("--scenario", help="YAML sidecar, defaults to MISSION.playtest.yaml")
    run.add_argument("--profile", default="fsport25", help="fsport25 or a profile YAML with binary, fs2_root and mods")
    run.add_argument("--binary")
    run.add_argument("--fs2-root")
    run.add_argument("--campaign", help="Start a fresh authored FCIF and check its first handoff")
    run.add_argument("--variant", help="Convert a proposed FSIF repair under the original in-game filename")
    run.add_argument("--campaign-variant", help="Stage a proposed FCIF repair in its original mission context")
    saved = run.add_mutually_exclusive_group()
    saved.add_argument("--pilot", help="Use a disposable copy of this FSO pilot JSON")
    saved.add_argument("--resume-run", help="Reopen the campaign from a completed run's saved test pilot and check the loadout")
    run.add_argument("--output", help="New run directory, defaults to .neuralfs-playtests/<run ID>")
    policy = run.add_mutually_exclusive_group()
    policy.add_argument("--policy", choices=("scripted", "live"), default="scripted")
    policy.add_argument("--replay", help="Replay decisions from a prior run directory at matching cockpit cues")
    run.add_argument("--timeout", type=int, default=540, help="Wall-clock deadline in seconds")
    run.add_argument("--stall-timeout", type=int, default=75)
    run.add_argument("--speed", type=int, choices=(1, 2, 4), default=1, help="In-game time compression")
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
    serve = sub.add_parser("tools", help="Serve the agent's flight and post-flight tools over MCP stdio")
    serve.add_argument("--run", type=Path, help="Attach to this live run (or NEURALFS_PLAYTEST_RUN)")
    serve.add_argument("--static-catalog", action="store_true", help="Advertise stable schemas for clients that cache tools")
    opts = parser.parse_args(argv)
    try:
        if opts.command == "run":
            if opts.timeout < 1 or opts.stall_timeout < 1:
                parser.error("timeouts must be positive")
            if (opts.resume_run or opts.campaign_variant) and not opts.campaign:
                parser.error("--resume-run and --campaign-variant require --campaign")
            return run_case(opts)
        if opts.command == "tools":
            from .tools import serve_stdio
            return serve_stdio(opts.run, static_catalog=opts.static_catalog)
        if opts.command == "observe":
            result = observe(opts.run, opts.after)
        else:
            result = submit(opts.run, opts.observation, opts.action, opts.target, opts.recipient,
                            opts.order, opts.duration, opts.stop, opts.until_radio)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
