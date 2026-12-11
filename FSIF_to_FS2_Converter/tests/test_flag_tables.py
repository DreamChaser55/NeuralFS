import re
from pathlib import Path

from FSIF_to_FS2_Converter.fs_flags_constants import (
    MISSION_FLAG_BITS,
    MISSION_FLAGS_ORDER,
    SHIP_FLAGS_BUCKET,
    WING_FLAGS_BUCKET,
)


def test_flag_tables_match_bundled_fso_parser():
    converter = Path(__file__).resolve().parents[1]
    parser = converter / "Advanced_SEXP_Validator" / "FSO code excerpts" / "missionparse.cpp"
    source = parser.read_text(encoding="utf-8")

    for kind, flags in (("object", SHIP_FLAGS_BUCKET), ("wing", WING_FLAGS_BUCKET)):
        table = source.split(f"Parse_{kind}_flags[] = {{", 1)[1].split("\n};", 1)[0]
        assert set(flags) == set(re.findall(r'\{\s*"([^"]+)"', table))

    table = source.split("Parse_mission_flags[] = {", 1)[1].split("\n};", 1)[0]
    mission_flags = [flag.lower() for flag in re.findall(r"Mission::Mission_Flags::(\w+)", table)]
    assert mission_flags == MISSION_FLAGS_ORDER
    assert MISSION_FLAG_BITS == {
        flag: 1 << idx for idx, flag in enumerate(mission_flags) if not flag.startswith("unused_")
    }
