"""Tests for deterministic self-criticism advisory checks in the FSIF Validator.

Covers:
1. Player-ship outcome SEXPs (is-destroyed, is-destroyed-delay, has-departed,
   has-departed-delay) referencing player_setup.start_ship.
2. Unused messages and references from message-sending and HUD operators.
3. Pre-destroyed ships (destroyed_before_mission_seconds > 0) used as senders
   in send-message, send-message-list, or send-random-message.
4. Single-stage debriefing coverage advisory when Primary goal(s) exist.
"""

import unittest
from _fsif_test_helpers import SilencedTestCase, make_valid_mission, make_validator
from FSIF_to_FS2_Converter.data_models import (
    Debriefing,
    DebriefingStage,
    Event,
    Goal,
    Message,
    Ship,
)


def _make_wreck(name: str, seconds: int = 30) -> Ship:
    return Ship.model_validate(
        {
            "name": name,
            "class": "GTT Elysium",
            "team": "Friendly",
            "position": [1000.0, 200.0, 1000.0],
            "destroyed_before_mission_seconds": seconds,
            "flags": ["cargo-known"],
            "cargo": "Supplies",
        }
    )


class PlayerShipOutcomeSexpWarningTests(SilencedTestCase):
    def _player_warnings(self, validator):
        return [w for w in validator.warnings if "player ship" in w]

    def test_warns_on_is_destroyed_delay_checking_player_ship(self):
        mission = make_valid_mission()
        mission.events = [
            Event(
                name="PlayerDied",
                formula='( when ( is-destroyed-delay 0 "Alpha 1" ) ( do-nothing ) )',
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._player_warnings(validator)
        self.assertEqual(len(warnings), 1, validator.warnings)
        self.assertIn("is-destroyed-delay", warnings[0])
        self.assertIn("Alpha 1", warnings[0])

    def test_warns_on_has_departed_delay_checking_player_ship_in_goal(self):
        mission = make_valid_mission()
        mission.goals = [
            Goal(
                name="Escape",
                type="Primary",
                objective_text="Jump out.",
                formula='( has-departed-delay 0 "Alpha 1" )',
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._player_warnings(validator)
        self.assertEqual(len(warnings), 1, validator.warnings)
        self.assertIn("Goal 'Escape' formula", warnings[0])
        self.assertIn("has-departed-delay", warnings[0])

    def test_warns_deduplicated_within_same_field(self):
        mission = make_valid_mission()
        mission.events = [
            Event(
                name="DoubleCheck",
                formula=(
                    '( when ( or ( is-destroyed-delay 0 "Alpha 1" ) '
                    '( is-destroyed-delay 5 "Alpha 1" ) ) ( do-nothing ) )'
                ),
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(len(self._player_warnings(validator)), 1, validator.warnings)

    def test_no_warning_for_non_player_ship(self):
        mission = make_valid_mission()
        mission.events = [
            Event(
                name="WingmanDied",
                formula='( when ( is-destroyed-delay 0 "Alpha 2" ) ( do-nothing ) )',
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._player_warnings(validator), [])


class MessageUsageAndSpeakerWarningTests(SilencedTestCase):
    def _unused_msg_warnings(self, validator):
        return [w for w in validator.warnings if "never referenced by any message-sending SEXP" in w]

    def _dead_speaker_warnings(self, validator):
        return [w for w in validator.warnings if "pre-destroyed ship" in w]

    def test_warns_on_unused_message(self):
        mission = make_valid_mission()
        mission.messages = [
            Message(name="UsedMsg", text="Copy that."),
            Message(name="OrphanMsg", text="Never sent."),
        ]
        mission.events = [
            Event(
                name="SendUsed",
                formula='( when ( has-time-elapsed 5 ) ( send-message "#Command" "Normal" "UsedMsg" ) )',
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._unused_msg_warnings(validator)
        self.assertEqual(len(warnings), 1, validator.warnings)
        self.assertIn("OrphanMsg", warnings[0])

    def test_recognizes_send_message_list_random_and_training(self):
        mission = make_valid_mission()
        mission.messages = [
            Message(name="M1", text="One."),
            Message(name="M2", text="Two."),
            Message(name="MRand1", text="Rand one."),
            Message(name="MRand2", text="Rand two."),
            Message(name="MTrain", text="Train."),
        ]
        mission.events = [
            Event(
                name="SendAll",
                formula=(
                    '( when ( has-time-elapsed 2 ) '
                    '( send-message-list "#Command" "Normal" "M1" 0 "#Command" "Normal" "M2" 2000 ) '
                    '( send-random-message "#Command" "Low" "MRand1" "MRand2" ) '
                    '( training-msg "MTrain" ) )'
                ),
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._unused_msg_warnings(validator), [])

    def test_recognizes_chain_hud_both_training_messages_and_scoped_argument(self):
        mission = make_valid_mission()
        names = ("Chain", "TrainingStart", "TrainingRepeat", "HUD", "Each1", "Each2", "Unused")
        mission.messages = [Message(name=name, text=f"Message {name}.") for name in names]
        mission.events = [
            Event(name="Gate", formula="( when ( true ) ( do-nothing ) )"),
            Event(name="Send", formula="""
                ( when ( true )
                  ( send-message-chain "Gate" "#Command" "Normal" "Chain" 0 )
                  ( training-msg "TrainingStart" "TrainingRepeat" )
                  ( hud-set-message "Training Gauge" "HUD" )
                  ( every-time-argument ( number-of 1 "Each1" "Each2" ) ( true )
                    ( when-argument ( any-of "<argument>" ) ( true )
                      ( send-message "#Command" "Normal" "<argument>" ) ) )
                )
            """),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(len(self._unused_msg_warnings(validator)), 1, validator.warnings)
        self.assertIn("Unused", self._unused_msg_warnings(validator)[0])

    def test_warns_on_pre_destroyed_ship_as_sender(self):
        mission = make_valid_mission()
        mission.ships.append(_make_wreck("GTT Meridian", seconds=15))
        mission.messages = [
            Message(name="GhostMsg", text="Mayday!"),
            Message(name="GhostListMsg", text="Still talking?"),
        ]
        mission.events = [
            Event(
                name="GhostCall",
                formula='( when ( has-time-elapsed 3 ) ( send-message "GTT Meridian" "High" "GhostMsg" ) )',
            ),
            Event(
                name="GhostListCall",
                formula='( when ( has-time-elapsed 6 ) ( send-message-list "#Command" "Normal" "GhostMsg" 0 "GTT Meridian" "High" "GhostListMsg" 2000 ) )',
            ),
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        warnings = self._dead_speaker_warnings(validator)
        self.assertEqual(len(warnings), 2, validator.warnings)
        self.assertTrue(all("GTT Meridian" in w for w in warnings))

    def test_no_warning_for_alive_ship_sender(self):
        mission = make_valid_mission()
        mission.ships.append(
            Ship.model_validate(
                {
                    "name": "GTC Fenris 1",
                    "class": "GTC Fenris",
                    "team": "Friendly",
                    "position": [1000.0, 200.0, 1000.0],
                    "flags": ["escort"],
                }
            )
        )
        mission.messages = [Message(name="LiveMsg", text="All systems nominal.")]
        mission.events = [
            Event(
                name="LiveCall",
                formula='( when ( has-time-elapsed 3 ) ( send-message "GTC Fenris 1" "Normal" "LiveMsg" ) )',
            )
        ]
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._dead_speaker_warnings(validator), [])


class DebriefingCoverageAdvisoryTests(SilencedTestCase):
    def _coverage_warnings(self, validator):
        return [w for w in validator.warnings if "only 1 debriefing stage" in w]

    def test_warns_when_primary_goal_has_only_one_debriefing_stage(self):
        mission = make_valid_mission()
        mission.goals = [
            Goal(
                name="ProtectConvoy",
                type="Primary",
                objective_text="Protect the convoy.",
                formula='( has-departed-delay 0 "GTC Fenris 1" )',
            )
        ]
        mission.debriefing = Debriefing(
            stages=[
                DebriefingStage(
                    display_condition='( is-goal-true-delay "ProtectConvoy" 0 )',
                    text="Well done protecting the $f{ GTC Fenris 1 $}.",
                )
            ]
        )
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(len(self._coverage_warnings(validator)), 1, validator.warnings)

    def test_no_warning_when_multiple_debriefing_stages_exist(self):
        mission = make_valid_mission()
        mission.goals = [
            Goal(
                name="ProtectConvoy",
                type="Primary",
                objective_text="Protect the convoy.",
                formula='( has-departed-delay 0 "GTC Fenris 1" )',
            )
        ]
        mission.debriefing = Debriefing(
            stages=[
                DebriefingStage(
                    display_condition='( is-goal-true-delay "ProtectConvoy" 0 )',
                    text="Well done protecting the $f{ GTC Fenris 1 $}.",
                ),
                DebriefingStage(
                    display_condition='( not ( is-goal-true-delay "ProtectConvoy" 0 ) )',
                    text="The mission was not completed.",
                ),
            ]
        )
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._coverage_warnings(validator), [])

    def test_no_warning_when_no_primary_goals_exist(self):
        mission = make_valid_mission()
        mission.goals = [
            Goal(
                name="OptionalScan",
                type="Bonus",
                objective_text="Scan the buoy.",
                formula='( is-event-true-delay "Scanned" 0 )',
            )
        ]
        mission.debriefing = Debriefing(
            stages=[
                DebriefingStage(
                    display_condition='( is-goal-true-delay "OptionalScan" 0 )',
                    text="Bonus achieved on $f{ Alpha $}.",
                )
            ]
        )
        validator = make_validator(mission)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(self._coverage_warnings(validator), [])


if __name__ == "__main__":
    unittest.main()
