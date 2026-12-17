# AI orders in FSIF

Use the same goal in `initial_orders` or in an event with `add-goal`, `add-ship-goal` or `add-wing-goal`. The loader supplies the `goals` wrapper for initial orders. A `remove-goal` expression identifies an order to remove. The validator still checks its syntax, names and dockpoints, but skips assignment checks.

## Orders reserved for fighters and bombers

NeuralFS deliberately restricts some orders more tightly than FSO. In play, ships outside the fighter and bomber classes have behaved erratically when given these orders, especially cruisers and destroyers. FSO can accept an order even when the ship executes it unreliably. For that reason, assigning any of the following orders to a different ship type **blocks conversion**, including assignments to a whole wing.

| Purpose | Fighter and bomber orders |
|---|---|
| Guard and formation | `ai-guard`, `ai-guard-wing`, `ai-form-on-wing` |
| Movement and avoidance | `ai-fly-to-ship`, `ai-evade-ship`, `ai-ignore`, `ai-ignore-new` |
| Chase | `ai-chase-wing`, `ai-chase-any`, `ai-chase-ship-class`, `ai-chase-ship-type` |
| Disable, disarm and attack subsystems | `ai-disable-ship`, `ai-disable-ship-tactical`, `ai-disarm-ship`, `ai-disarm-ship-tactical`, `ai-destroy-subsystem` |

The restriction applies to the **recipient**. A fighter can guard a cruiser. To keep a cruiser near a convoy, give the cruiser `ai-stay-near-ship` or a waypoint route and assign `ai-guard` to its fighter escort. For a specific enemy ship, use `ai-chase`.

The validator always uses the ship class or wing template authored in FSIF. This applies to initial orders and event assignments. Even if an event runs `change-ship-class` first, a ship authored as a cruiser still cannot receive `ai-guard`.

## Formation leaders

Give each follower its own order when the leader belongs to the same wing. In [Nebula Patrol](../../missions/Demo_missions/nebula_demo.fsif), Alpha wing has four ships. This event would leave Alpha 1 free to lead.

```lisp
(when (true)
  (add-ship-goal "Alpha 2" (ai-form-on-wing "Alpha 1"))
  (add-ship-goal "Alpha 3" (ai-form-on-wing "Alpha 1"))
  (add-ship-goal "Alpha 4" (ai-form-on-wing "Alpha 1")))
```

Ordering the whole wing to form on Alpha 1 would tell the leader to follow itself. This can stop FSO 25.0.0 FastDebug at [aicode.cpp line 3663](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/ai/aicode.cpp#L3649-L3672). The validator checks the loader's wing membership, including the player. A different wing can form on Alpha 1. FSO also ignores formation orders given to ships outside the fighter and bomber types.

When a formation order uses `<argument>`, the validator checks the literal choices together. If Alpha is ordered to form on a random choice of Alpha 1 or Alpha 2, both choices give a member an order to form on itself. The check allows a choice that could select a leader outside Alpha.

Using the same `<argument>` for an order's recipient and its ship or wing target always selects the same unit. For example, `(add-ship-goal "<argument>" (ai-guard "<argument>" 80))` tells each ship to guard itself. The validator rejects this even when the selection happens at runtime. Choose a separate target for the guard order.

## Recipient and target reference

The [NeuralFS restrictions above](#orders-reserved-for-fighters-and-bombers) take precedence over the FRED column. In particular, FRED lists `ai-fly-to-ship` and `ai-chase-wing` for capital ships, while NeuralFS reserves both for fighters and bombers. A FRED compatibility warning alone still allows conversion.

The table follows the [FSO 25.0.0 goal mapping](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/parse/sexp.cpp#L911-L941) and [object type defaults](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/def_files/data/tables/objecttypes.tbl) used by FRED. The groups below use FreeSpace Port ship flags.

* **Fighters** includes bombers and fighter-class training drones.
* **Transports** includes freighters, cruisers, science vessels, escape pods, probes and freighter-class training drones.
* **Capital** includes FSP installations whose final type flag is capital.
* **Support** covers repair and rearm ships.
* **All four** covers these four groups. FRED lists no goals for cargo, navbuoys or sentry guns.

| Operator | FRED recipient groups | Target argument | When a wing order names a member |
|---|---|---|---|
| `ai-form-on-wing` | Fighters | 1, ship | Error. Give the order to followers individually. |
| `ai-fly-to-ship`, `ai-stay-near-ship` | All four | 1, ship | Stored order makes the target follow itself. |
| `ai-evade-ship`, `ai-ignore`, `ai-ignore-new` | Fighters | 1, ship | Stored order reaches an invalid self-target in the AI routine. |
| `ai-guard`, `ai-guard-wing` | Fighters | 1, ship or wing for guard, wing for guard-wing | Guard skips the member being guarded. |
| `ai-chase`, `ai-chase-wing` | Fighters, Transports, Capital | 1, ship or wing for chase, wing for chase-wing | FSO skips a direct self-attack. Check team permission separately. |
| `ai-disable-ship`, `ai-disarm-ship`, their `-tactical` variants, `ai-destroy-subsystem` | Fighters | 1, ship | Same self-attack check. The subsystem name is argument 2 for `ai-destroy-subsystem`. |
| `ai-chase-ship-class`, `ai-chase-ship-type`, `ai-chase-any` | Fighters | 1, class or type, none for chase-any | No named member. |
| `ai-dock`, `ai-undock` | Transports, Support | Dock uses 1, ship. Undock uses optional 2, ship. | Prefer individual dock orders to avoid contention. |
| `ai-rearm-repair` | Support | 1, ship | Assign one support ship to an arrived target. Stored wing orders can lack a docker. |
| `ai-stay-still` | All four | 1, ship or point | The movement routine ignores the reference. |
| `ai-waypoints`, `ai-waypoints-once` | All four | 1, path | No member. Optional argument 4 starts at 1. FSO substitutes a route endpoint for an invalid index. |
| `ai-warp`, `ai-warp-out` | Fighters, Transports, Capital | 1, path for legacy warp. None for warp-out. | No member. |
| `ai-keep-safe-distance` | Fighters, Support | None | No member. |
| `ai-play-dead`, `ai-play-dead-persistent` | All four | None | No member. |

[Direct assignments](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/ai/aigoals.cpp#L1296-L1342) to oneself are discarded. [Wing assignments](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/ai/aigoals.cpp#L1621-L1643) check ships already present individually. Arriving ships [copy the stored order](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/ai/aigoals.cpp#L1721-L1736) without that check. For the unsafe movement, evade and ignore orders, the validator blocks a conflicting initial order and warns about event assignments whose effect depends on arrival timing. Formation conflicts are blocked in both places.

## Teams and guard orders

NeuralFS rejects `ai-guard` and `ai-guard-wing` between Friendly and Hostile units in either direction. A same-team attack requires explicit permission. Set the target-own-team flag to `(true)` in argument 3, or argument 4 for `ai-destroy-subsystem`. A runtime expression and the following afterburner flag cannot grant that permission during validation.

Initial orders use the teams authored in FSIF. For an event order, the validator applies explicit `change-iff` actions that precede the order in the same action sequence. It checks each wing member separately. A later action, a separate event or a change inside a conditional branch that the order can skip cannot override the team check.

FSO keeps [five orders per recipient](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/ai/ai.h#L98). Use events to give later orders when the mission reaches the next phase.
