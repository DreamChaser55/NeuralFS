# Ships in Company verification

Tests used FreeSpace Open 25.0.0, the fsport25 profile and difficulty 2 on Windows. The [runtime guide](runtime-playtesting.md) describes the isolated pilots and how to repeat the checks. The [converter CLI](fsif/converter/cli.md) covers the optional diagnostics and offline reports. Machine-specific traces, pilots and game files stay outside version control.

## Converter compatibility

The 30 example missions and three campaigns converted successfully twice. Both runs matched the working tree before these changes. The comparison strips only the generated creation and modification headers inside the FS2 mission information section. It compares all other bytes, including complete FC2 files.

The same comparison against `30cadf5` showed only a source line-ending difference in the campaign. Against `608d53a`, five source files had changed in the intervening revisions. They were the campaign, mission 1.4 and all three Act III missions. The changes to their outputs predate this work.

Use `python scripts/example_manifest.py baseline.json` before editing, then `python scripts/example_manifest.py updated.json --compare baseline.json`. The example audit checks the exact warning subjects. The finale has seven expected warnings and no errors. The Act II debrief fixtures cover 80 assignments across 37 stages.

## Standalone and campaign flights

| Flight | Observed result |
| --- | --- |
| 32 standalone cases at 4× | 31 passed on the first attempt. Pilot loss interrupted Leave Watch. Its two checks were inconclusive and the other 160 passed. An unchanged repeat passed both checks. |
| 12 Act II cases | All 78 authored checks and six additional trace checks passed. The first Lower Light and Upper Light readings were 1,975 m and 1,981 m. Only one contact report played. One scout was present at the survivor call. Both sampled Rally holds stayed within 500 m. |
| Complete campaign at 1× | Ten advancing debriefs, nine transitions, 22 credited primary goals and 103 passing checks at the native ending. This run began before the new equipment probes were installed. |
| Complete campaign at 4× | A warp request during mission 3.1 went unconfirmed. The run stopped at the mission deadline. A separate continuation from the verified 3.1 briefing reached the native ending with ten advancing debriefs, nine transitions, 22 credited primary goals and 103 passing checks. The reopened ship, weapon and slot inventories matched. |
| Forced opening replay at 4× | The unauthorized departure repeated the opening briefing. Ten subsequent advances reached the native ending. All 107 selected checks and 95 inventory checks passed. |
| Saved briefing | All six inventory checks passed after reopening an isolated copy of the second briefing. The Medusa was unlocked with zero spares and unavailable to Alpha. The probe stopped before launch. |
| Recovery | The original carrier missions passed in campaign. Separate disposable variants of missions 1.4 and 3.3 completed using the visible approach and centerline references without the escort-list workaround. The range fixture also verified a wave-off and a fresh crossing. |

A live cue queued through the cockpit tools and replayed from its decision log passed both flights. A separate speed probe measured 1.98×, 3.96× and 1.06× for requests of 2×, 4× and 1×. The ordinary Python suite passed 1,262 tests with 15 skips and two dependency warnings. Native tests require the configured installation and run separately.

The full route uses `complete-campaign` and the deliberate replay uses `replay-opening` in the [campaign scenario](../Ships_in_Company/Ships_in_Company.playtest.yaml). Each advancing route selects 99 mission checks and four campaign checks. The verifier records primary goals, native progress and inventory separately.

## Timing

| By Hand bearing | Positive identification at 1× | Positive identification at 4× |
| --- | ---: | ---: |
| Original last-minute call | 230.80 s | 234.94 s |
| Earlier two-minute call | 169.87 s | 170.43 s |

All four observations included a cargo scan and the Positive ID event before the original 240-second deadline. Only the approach cue changed for the earlier flights. The [fixed-stream tests](../tests/test_bearing_replay.py) vary polling delays separately. These observations do not establish a guaranteed combat outcome.

The 1× run recorded 70 non-launch commands with a median observation-to-receipt delay of 0.21 simulation seconds. The 4× replay recorded 79 with a median of 0.46 seconds. The successful warp starts in these two runs occurred 3.26–5.71 simulation seconds after input. The separate 2× control test observed 4.75 seconds. The default unconfirmed warning remains 15 simulation seconds.

## Variation and retained evidence

Other 4× attempts showed pilot loss, an expired watch before patrol clearance and unconfirmed warp requests. A resumed flight reached the ending with three confirmed failures. Last Rocks took 75.11 seconds against a 62-second limit. A False Bearing retry missed the final count and expected report. The later successful sortie did not erase those failures. A separate cockpit test missed its departure after the drive was restored and passed on an unchanged repeat. A missing warp start alone does not establish a cause.

The shipping mission and campaign sources, scenario assertions and deadlines were preserved. Use a fresh output directory for each repeat. A checkpoint continuation preserves the closed sorties and references the original run for the interrupted attempt.
