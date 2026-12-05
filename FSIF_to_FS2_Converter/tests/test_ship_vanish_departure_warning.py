"""Tests for the validator advisory warning on ship-vanish vs. departure checks.

Covers:
- Direct ship match: ship-vanish + has-departed-delay across events, goals,
  ship/wing arrival_cue and departure_cue, and debriefing display_condition.
- Other departure-tracking SEXPs: has-departed, destroyed-or-departed-delay,
  percent-ships-departed, depart-node-delay, time-ship-departed, and
  time-wing-departed.
- Multi-argument ship-vanish and multi-argument departure checks.
- Wing-member vanished + wing-level departure check.
- Deduplication when the same field checks the same vanished ship repeatedly.
- Negative cases (no false positives): different ships, no ship-vanish in
  mission, ship-vanish without departure checks, and malformed SEXP resilience.
"""

import unittest
from FSIF_to_FS2_Converter.data_models import (
    Debriefing,
    DebriefingStage,
    Event,
    Goal,
    JumpNode,
    Ship,
    Weapons,
    Wing,
)
from _fsif_test_helpers import SilencedTestCase, make_valid_mission, make_validator


def _make_cruiser(name: str, position=None, arrival_cue="( true )", departure_cue="( false )") -> Ship:
    return Ship.model_validate(
        {
            "name": name,
            "class": "GTC Fenris",
            "team": "Friendly",
            "position": position or [1000.0, 200.0, 1000.0],
            "arrival_cue": arrival_cue,
            "departure_cue": departure_cue,
            "flags": ["escort"],
        }
    )


def _add_beta_wing(mission, arrival_cue="( true )", departure_cue="( false )"):
    beta_1 = Ship.model_validate(
        {
            "name": "Beta 1",
            "class": "GTF Ulysses",
            "team": "Friendly",
            "position": [500.0, 100.0, 500.0],
            "arrival_cue": "( false )",
            "weapons": Weapons(
                primary=["Avenger", "Avenger"],
                secondary=["MX-50"],
            ),
        }
    )
    beta_2 = Ship.model_validate(
        {
            "name": "Beta 2",
            "class": "GTF Ulysses",
            "team": "Friendly",
            "position": [550.0, 100.0, 500.0],
            "arrival_cue": "( false )",
            "weapons": Weapons(
                primary=["Avenger", "Avenger"],
                secondary=["MX-50"],
            ),
        }
    )
    mission.ships.extend([beta_1, beta_2])
    mission.wings.append(
        Wing(
            name="Beta",
            count=2,
            ships=[beta_1, beta_2],
            position=[525.0, 100.0, 500.0],
            arrival_cue=arrival_cue,
            departure_cue=departure_cue,
            initial_orders="( ai-chase-any 89 )",
        )
    )


class ShipVanishDepartureWarningTests(SilencedTestCase):

    def _vanish_warnings(self, validator):
        return [w for w in validator.warnings if "ship-vanish" in w]

    # ------------------------------------------------------------------
    # Direct ship matches across SEXP-bearing fields
    # ------------------------------------------------------------------

    def test_event_has_departed_delay_warns_for_vanished_ship(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
            Event(
                name="After Departure",
                formula='( when ( has-departed-delay 0 "GTC Fenris 1" ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 1, validator.warnings)
        self.assertIn("Event 'After Departure' formula", warnings[0])
        self.assertIn("'has-departed-delay'", warnings[0])
        self.assertIn("'GTC Fenris 1'", warnings[0])
        self.assertIn("'Vanish Fenris'", warnings[0])

    def test_goal_formula_warns_for_vanished_ship(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
        ]
        mission.goals = [
            Goal(
                name="Escort Fenris",
                objective_text="Escort GTC Fenris 1",
                formula='( has-departed-delay 0 "GTC Fenris 1" )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 1, validator.warnings)
        self.assertIn("Goal 'Escort Fenris' formula", warnings[0])
        self.assertIn("'has-departed-delay'", warnings[0])

    def test_ship_and_wing_cues_warn_for_vanished_ship(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.ships.append(
            _make_cruiser(
                "GTC Leviathan 1",
                position=[-1000.0, 200.0, 1000.0],
                arrival_cue='( has-departed-delay 0 "GTC Fenris 1" )',
                departure_cue='( destroyed-or-departed-delay 0 "GTC Fenris 1" )',
            )
        )
        _add_beta_wing(
            mission,
            arrival_cue='( has-departed-delay 5 "GTC Fenris 1" )',
            departure_cue='( percent-ships-departed 100 "GTC Fenris 1" )',
        )
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 4, warnings)
        joined = "\n".join(warnings)
        self.assertIn("Ship 'GTC Leviathan 1' arrival_cue", joined)
        self.assertIn("Ship 'GTC Leviathan 1' departure_cue", joined)
        self.assertIn("Wing 'Beta' arrival_cue", joined)
        self.assertIn("Wing 'Beta' departure_cue", joined)

    def test_debriefing_display_condition_warns_for_vanished_ship(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
        ]
        mission.debriefing = Debriefing(
            stages=[
                DebriefingStage(
                    text="The cruiser escaped.",
                    display_condition='( has-departed-delay 0 "GTC Fenris 1" )',
                ),
            ]
        )
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 1, validator.warnings)
        self.assertIn("Debriefing stage 1 display_condition", warnings[0])

    # ------------------------------------------------------------------
    # Additional departure-tracking operators
    # ------------------------------------------------------------------

    def test_other_departure_operators_warn_for_vanished_ship(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.jump_nodes = [JumpNode(name="Alpha Node", position=[0.0, 500.0, 2000.0])]
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
            Event(
                name="Check Has Departed",
                formula='( when ( has-departed "GTC Fenris 1" ) ( do-nothing ) )',
            ),
            Event(
                name="Check Destroyed Or Departed",
                formula='( when ( destroyed-or-departed-delay 0 "GTC Fenris 1" ) ( do-nothing ) )',
            ),
            Event(
                name="Check Percent Departed",
                formula='( when ( percent-ships-departed 100 "GTC Fenris 1" ) ( do-nothing ) )',
            ),
            Event(
                name="Check Depart Node",
                formula='( when ( depart-node-delay 0 "Alpha Node" "GTC Fenris 1" ) ( do-nothing ) )',
            ),
            Event(
                name="Check Time Ship Departed",
                formula='( when ( > ( time-ship-departed "GTC Fenris 1" ) 0 ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 5, warnings)
        joined = "\n".join(warnings)
        for op in (
            "'has-departed'",
            "'destroyed-or-departed-delay'",
            "'percent-ships-departed'",
            "'depart-node-delay'",
            "'time-ship-departed'",
        ):
            self.assertIn(op, joined)

    def test_multi_arg_ship_vanish_and_multi_arg_departure_check(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1", position=[1000.0, 200.0, 1000.0]))
        mission.ships.append(_make_cruiser("GTC Fenris 2", position=[-1000.0, 200.0, 1000.0]))
        mission.ships.append(_make_cruiser("GTC Fenris 3", position=[0.0, 200.0, 1500.0]))
        mission.events = [
            Event(
                name="Vanish Pair",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" "GTC Fenris 2" ) )',
            ),
            Event(
                name="Check Escape",
                formula='( when ( has-departed-delay 0 "GTC Fenris 3" "GTC Fenris 2" ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("'GTC Fenris 2'", warnings[0])
        self.assertNotIn("'GTC Fenris 3'", warnings[0])

    # ------------------------------------------------------------------
    # Wing-level departure checks when a wing member vanishes
    # ------------------------------------------------------------------

    def test_wing_departure_check_warns_when_wing_member_vanishes(self):
        mission = make_valid_mission()
        _add_beta_wing(mission)
        mission.events = [
            Event(
                name="Vanish Beta Leader",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "Beta 1" ) )',
            ),
            Event(
                name="Beta Departed",
                formula='( when ( has-departed-delay 0 "Beta" ) ( do-nothing ) )',
            ),
            Event(
                name="Beta Time Departed",
                formula='( when ( > ( time-wing-departed "Beta" ) 0 ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 2, warnings)
        joined = "\n".join(warnings)
        self.assertIn("wing 'Beta'", joined)
        self.assertIn("'Beta 1'", joined)
        self.assertIn("'has-departed-delay'", joined)
        self.assertIn("'time-wing-departed'", joined)

    # ------------------------------------------------------------------
    # Deduplication
    # ------------------------------------------------------------------

    def test_duplicate_checks_in_same_formula_emit_single_warning(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
            Event(
                name="Repeated Check",
                formula=(
                    '( when ( or ( has-departed-delay 0 "GTC Fenris 1" ) '
                    '( has-departed-delay 5 "GTC Fenris 1" ) ) ( do-nothing ) )'
                ),
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._vanish_warnings(validator)
        self.assertEqual(len(warnings), 1, warnings)

    # ------------------------------------------------------------------
    # Negative cases (no false positives, malformed SEXP resilience)
    # ------------------------------------------------------------------

    def test_different_ship_vanished_does_not_warn(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1", position=[1000.0, 200.0, 1000.0]))
        mission.ships.append(_make_cruiser("GTC Fenris 2", position=[-1000.0, 200.0, 1000.0]))
        mission.events = [
            Event(
                name="Vanish One",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
            Event(
                name="Check Two",
                formula='( when ( has-departed-delay 0 "GTC Fenris 2" ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._vanish_warnings(validator), [])

    def test_no_ship_vanish_in_mission_does_not_warn(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Check Departure",
                formula='( when ( has-departed-delay 0 "GTC Fenris 1" ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._vanish_warnings(validator), [])

    def test_ship_vanish_without_departure_check_does_not_warn(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
            Event(
                name="Chain On Event",
                formula='( when ( is-event-true-delay "Vanish Fenris" 0 ) ( do-nothing ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._vanish_warnings(validator), [])

    def test_malformed_sexp_does_not_crash_ship_vanish_check(self):
        mission = make_valid_mission()
        mission.ships.append(_make_cruiser("GTC Fenris 1"))
        mission.events = [
            Event(
                name="Vanish Fenris",
                formula='( when ( has-time-elapsed 10 ) ( ship-vanish "GTC Fenris 1" ) )',
            ),
            Event(
                name="Broken Formula",
                formula='( when ( has-departed-delay 0 "GTC Fenris 1" ',
            ),
        ]
        validator = make_validator(mission)
        # Mismatched parens cause a standard validation error, not an unhandled crash.
        self.assertFalse(validator.validate())
        self.assertTrue(
            any("Mismatched parentheses" in e for e in validator.errors),
            validator.errors,
        )


if __name__ == "__main__":
    unittest.main()
