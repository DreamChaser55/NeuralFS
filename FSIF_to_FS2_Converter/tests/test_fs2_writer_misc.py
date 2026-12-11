"""Miscellaneous FS2 writer output tests.

Covers:
- Weapon pool secondary bank sizes are computed correctly.
- The writer always emits fixed fog-near/far multipliers (1.0).
- pack_ambient_light_rgb() helper converts RGB to the correct integer.
- The writer emits the packed integer for ambient_light_level in FS2 output.
"""

import tempfile
import unittest
from pathlib import Path

from FSIF_to_FS2_Converter.data_models import (
    Environment,
    Mission,
    MissionInfo,
    PlayerSetup,
    Ship,
    ShipChoice,
    Weapons,
    Wing,
    pack_ambient_light_rgb,
)
from FSIF_to_FS2_Converter.fs2_writer import FS2Writer
from _fsif_test_helpers import SilencedTestCase, make_valid_mission


class FS2WriterMiscTesting(SilencedTestCase):

    def test_writer_emits_escort_priority_before_docking_fields(self):
        mission = make_valid_mission()
        mission.ships.append(Ship.model_validate({
            "name": "Escort",
            "class": "GTF Ulysses",
            "team": "Friendly",
            "respawn_priority": 2,
            "escort_list_priority": 7,
            "docked_with": "Alpha 1",
            "docker_point": "dock A",
            "dockee_point": "dock B",
            "destroyed_before_mission_seconds": 5,
        }))

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "mission.fs2"
            FS2Writer(mission, str(output_path)).write_mission()
            content = output_path.read_text(encoding="utf-8")

        self.assertIn(
            "+Respawn priority: 2\n+Escort priority: 7\n+Docked With: Alpha 1\n"
            "$Docker Point: dock B\n$Dockee Point: dock A\n+Destroy At: 5\n",
            content,
        )

    def test_music_section_includes_both_required_tracks(self):
        for event, briefing in ((None, None), ("Battle", None), (None, "Planning"), ("Battle", "Planning")):
            with self.subTest(event=event, briefing=briefing), tempfile.TemporaryDirectory() as tmpdir:
                mission = make_valid_mission()
                mission.audio.mission_music = event
                mission.audio.briefing_music = briefing
                output_path = Path(tmpdir) / "mission.fs2"
                FS2Writer(mission, str(output_path)).write_mission()
                content = output_path.read_text(encoding="utf-8")

                if event is None and briefing is None:
                    self.assertNotIn("#Music", content)
                else:
                    self.assertIn(
                        f'#Music\n\n$Event Music: {event or "None"}\n$Briefing Music: {briefing or "None"}\n',
                        content,
                    )

    def test_writer_weapon_pool_secondary_sizes(self):
        mission = make_valid_mission()

        ship1 = Ship.model_validate(
            {
                "name": "Alpha 1",
                "class": "GTF Ulysses",
                "team": "Friendly",
                "position": [0.0, 0.0, 0.0],
                "arrival_cue": "( true )",
                "weapons": Weapons(
                    primary=["Avenger", "Avenger"],
                    secondary=["Harbinger"],
                ),
            }
        )
        ship2 = Ship.model_validate(
            {
                "name": "Alpha 2",
                "class": "GTF Ulysses",
                "team": "Friendly",
                "position": [0.0, 0.0, 0.0],
                "arrival_cue": "( true )",
                "weapons": Weapons(
                    primary=["Avenger", "Avenger"],
                    secondary=["Harbinger"],
                ),
            }
        )

        mission.wings = [
            Wing(
                name="Alpha",
                count=2,
                ships=[ship1, ship2],
                position=[0.0, 0.0, 0.0],
                arrival_cue="( true )",
            )
        ]
        mission.player_setup.additional_weapons = ["Tsunami"]

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "mission.fs2"
            writer = FS2Writer(mission, str(output_path))
            writer.write_mission()
            content = output_path.read_text(encoding="utf-8")

        self.assertIn('"Harbinger"\t3', content)
        self.assertIn('"Tsunami"\t5', content)

    def test_additional_weapons_use_optional_ships_and_default_hardpoints(self):
        mission = make_valid_mission()
        starting_ship = mission.wings[0].ships[0]
        starting_ship.ship_class = "GTF Loki"
        starting_ship.weapons = Weapons()
        mission.player_setup.additional_weapons = ["Harbinger", "Avenger"]

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "mission.fs2"
            writer = FS2Writer(mission, str(output_path))
            writer.write_mission()
            starting_pool = output_path.read_text(encoding="utf-8")
            mission.player_setup.additional_ship_choices = [ShipChoice(**{"class": "GTB Medusa", "count": 2})]
            writer.write_mission()
            replacement_pool = output_path.read_text(encoding="utf-8")

        self.assertIn('"Harbinger"\t1\n', starting_pool)
        self.assertIn('"Avenger"\t3\n', starting_pool)
        self.assertIn('"Harbinger"\t13\n', replacement_pool)
        self.assertIn('"Avenger"\t5\n', replacement_pool)

    def test_writer_always_emits_fixed_fog_multipliers(self):
        mission = make_valid_mission()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "mission.fs2"
            writer = FS2Writer(mission, str(output_path))
            writer.write_mission()
            content = output_path.read_text(encoding="utf-8")

        self.assertIn("+Fog Near Mult: 1.000000", content)
        self.assertIn("+Fog Far Mult: 1.000000", content)

    def test_pack_ambient_light_rgb_helper(self):
        self.assertEqual(pack_ambient_light_rgb([0, 0, 0]), 0)
        self.assertEqual(pack_ambient_light_rgb([10, 10, 10]), 657930)
        self.assertEqual(pack_ambient_light_rgb([255, 255, 255]), 16777215)

    def test_writer_packs_rgb_ambient_light_into_fs2_integer(self):
        mission = make_valid_mission()
        mission.environment = Environment(ambient_light_level=[10, 10, 10])

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "mission.fs2"
            writer = FS2Writer(mission, str(output_path))
            writer.write_mission()
            content = output_path.read_text(encoding="utf-8")

        self.assertIn("$Ambient light level: 657930", content)


if __name__ == "__main__":
    unittest.main()
