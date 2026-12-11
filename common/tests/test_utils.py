import os
import stat

import pytest

from common import utils


@pytest.mark.parametrize("given", ['""', "  ", "'  '"])
def test_empty_path_stays_empty(given):
    assert utils.sanitize_path(given) == ""


@pytest.mark.parametrize("value", [None, float("nan"), float("inf")])
def test_missing_filename_values_use_normal_defaults(value):
    assert utils.slugify_filename(value) == "line"
    assert utils.ensure_wav_extension(value) == "voice.wav"


@pytest.mark.parametrize("position", [None, [1, 2], [1, 0, float("nan")], [0, float("inf"), 1]])
def test_invalid_facing_positions_raise_value_error(position):
    with pytest.raises(ValueError):
        utils.compute_facing_orientation(position, [1, 1, 1])


def test_atomic_write_retries_a_transient_replacement_error(tmp_path, monkeypatch):
    output = tmp_path / "nested" / "objective.txt"
    utils.atomic_write(output, "previous")
    replace = os.replace
    calls = []

    def retry_once(source, destination):
        calls.append(destination)
        assert output.read_text(encoding="utf-8") == "previous"
        if len(calls) == 1:
            raise PermissionError("open in FSO")
        replace(source, destination)

    monkeypatch.setattr(utils, "_REPLACE_ATTEMPTS", 2)
    monkeypatch.setattr(os, "replace", retry_once)
    utils.atomic_write(output, "updated\n")

    assert len(calls) == 2
    assert output.read_bytes() == b"updated\n"
    assert list(output.parent.iterdir()) == [output]


@pytest.mark.skipif(os.name == "nt", reason="requires POSIX file modes")
def test_atomic_write_respects_umask_and_preserves_existing_mode(tmp_path):
    ordinary = tmp_path / "ordinary"
    ordinary.write_text("ordinary", encoding="utf-8")
    output = tmp_path / "atomic"

    utils.atomic_write(output, "first")
    assert stat.S_IMODE(output.stat().st_mode) == stat.S_IMODE(ordinary.stat().st_mode)

    output.chmod(0o640)
    utils.atomic_write(output, "updated")
    assert stat.S_IMODE(output.stat().st_mode) == 0o640
