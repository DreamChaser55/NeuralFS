import json

from neuralfs_playtest.protocol import PublicReader, records, flight_phase


def test_incremental_campaign_stream(tmp_path):
    path = tmp_path / "cockpit.jsonl"
    reader = PublicReader(path)
    for attempt in range(1, 12):
        with path.open("ab") as stream:
            for i in range(1, 1007):
                kind = {1: "briefing_ready", 2: "sortie_started", 1006: "mission_debrief",
                        10: "radio", 21: "objective"}.get(i, "cockpit")
                stream.write((json.dumps(dict(attempt=attempt, kind=kind, id=1006*(attempt-1)+i,
                                              run="a", time=i, label="č"))+"\n").encode())
                if i in (1, 2, 1006):
                    stream.flush()
                    reader.refresh()
                    reference = records(path)[0]
                    assert reader.phase == flight_phase(reference)
                    for cursor in (0, 7, reader.last_id-10):
                        assert reader.after(cursor) == [r for r in reference if r["id"] > cursor]
                    reader.refresh()
                    assert reader.parsed == reader.bytes_read == 0
    assert reader.last_id == 11066
    path.write_text('{"run":"b","kind":"radio","time":0,"id":1}\n', encoding="utf-8")
    assert reader.refresh().last_id == reader.fallbacks == 1
    assert not reader.latest


def test_utf8_split_and_malformed_public_rows(tmp_path):
    path = tmp_path / "cockpit.jsonl"
    data = ('{"id":1,"kind":"radio","time":0,"text":"Brána"}\nbroken\n'
            '{"id":2,"kind":"cockpit","time":1}\n').encode()
    for i in range(len(data)+1):
        path.write_bytes(data[:i])
        reader = PublicReader(path).refresh()
        assert reader.after(0) == records(path)[0]
        with path.open("ab") as stream:
            stream.write(data[i:])
        assert reader.refresh().after(0) == records(path)[0]
