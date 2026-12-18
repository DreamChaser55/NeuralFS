"""Check the exported camera against FSO's projection, including the whole icon."""
import math
import re

import pytest
import yaml

from _fsif_test_helpers import REPO_ROOT
from FSIF_to_FS2_Converter.briefing_camera import ICON_SIZES, briefing_camera_position
from FSIF_to_FS2_Converter.briefing_icon_types import ICON_TYPE_ID_BY_NAME
from FSIF_to_FS2_Converter.data_models import BriefingIcon
from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission


FIXTURES = REPO_ROOT / "tests" / "fixtures"


def test_every_briefing_icon_has_dimensions():
    assert ICON_SIZES.keys() == ICON_TYPE_ID_BY_NAME.keys()


def test_camera_keeps_existing_framing_when_icons_already_fit():
    def icon(kind, x):
        return BriefingIcon(icon_type=kind, type_id=ICON_TYPE_ID_BY_NAME[kind],
                            team="Friendly", map_position=[x, -500])

    center = icon("Installation", 100)
    assert briefing_camera_position([]) == [0, 2000, 0]
    assert briefing_camera_position([center]) == [100, 1000, -500]
    icons = [icon("Waypoint", -900), center, icon("Waypoint", 1100)]
    assert briefing_camera_position(icons) == [100, 2300, -500]


@pytest.mark.parametrize("mission", ["briefing_edges", "briefing_corners"])
def test_briefing_icons_fit_inside_map(mission, tmp_path):
    source = FIXTURES / f"{mission}.fsif"
    output = tmp_path / f"{mission}.fs2"
    assert process_mission(source, output)
    stages = yaml.safe_load(source.read_text(encoding="utf-8"))["mission_flow"]["briefing"]["stages"]
    cameras = re.findall(r"^\$camera_pos: (.+)$", output.read_text(encoding="utf-8"), re.MULTILINE)
    assert len(cameras) == len(stages)

    # FSPort draws these bitmaps at the same size in both native UI layouts.
    sizes = {
        "Installation": (130, 91),
        "Capital Ship": (97, 29),
        "Freighter Wing (has cargo)": (129, 67),
        "Asteroid Field": (117, 123),
        "Planet": (128, 130),
    }
    for stage, camera in zip(stages, cameras):
        cx, height, cz = map(float, camera.split(","))
        for width, map_height in [(554, 230), (887, 369)]:
            # FSO's default briefing zoom is 0.29375 times an 80-degree field of view.
            scale = map_height / (2 * height * math.tan(math.radians(0.29375 * 80) / 2))
            for icon in stage["icons"]:
                x, z = icon["map_position"]
                w, h = sizes[icon["icon_type"]]
                # FSO rounds the bitmap's top left corner to a pixel and
                # draws a 10-pixel line of text directly above it.
                left = round((width - w) / 2 + (x - cx) * scale)
                top = round((map_height - h) / 2 - (z - cz) * scale)
                assert 0 <= left <= width - w, icon["label"]
                assert 10 <= top <= map_height - h, icon["label"]
