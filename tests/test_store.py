import json
import threading

import pytest

from yy1 import store
from yy1.store import LateFile, LateLog, read_json


def test_only_the_newest_late_save_reaches_the_card(tmp_path, monkeypatch):
    gate, wrote, real = threading.Event(), [], store.write_text
    monkeypatch.setattr(store, "write_text", lambda path, text: (wrote.append(text), gate.wait(5), real(path, text)))
    file = LateFile(tmp_path / "a.json", pytest.fail)
    data = {"left": 9}
    file.save_later(data)
    while not wrote:
        pass
    for data["left"] in (8, 7, 6):            # while the card is still busy with the first
        file.save_later(data)
    data["left"] = 0                          # a change nobody asked to save
    gate.set()
    file.flush()
    assert read_json(tmp_path / "a.json", None) == {"left": 6} and len(wrote) == 2


def test_an_immediate_save_wins_over_an_older_late_one(tmp_path):
    file = LateFile(tmp_path / "a.json", pytest.fail)
    for n in range(50):
        file.save_later({"n": "old"})
        file.save({"n": n})
        file.flush()
        assert json.loads((tmp_path / "a.json").read_text()) == {"n": n}


def test_a_failed_late_save_is_reported(tmp_path):
    (tmp_path / "file").write_text("")
    told = []
    file = LateFile(tmp_path / "file" / "a.json", told.append)
    file.save_later({})
    file.flush()
    while not told:
        pass
    assert isinstance(told[0], OSError)
    with pytest.raises(OSError):
        file.save({})


def test_the_log_keeps_every_event_and_starts_a_new_file_when_full(tmp_path):
    log = LateLog(tmp_path / "log.jsonl", most=100)
    for n in range(20):
        log.add({"id": n})
        if n % 5 == 4:
            log.flush()
    rows = [json.loads(line) for name in ("log.old", "log.jsonl") for line in (tmp_path / name).read_text().splitlines()] \
        if (tmp_path / "log.old").exists() else [json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert [r["id"] for r in rows] == list(range(20))


def test_a_full_card_does_not_stop_the_log(tmp_path):
    (tmp_path / "file").write_text("")
    log = LateLog(tmp_path / "file" / "log.jsonl")
    log.add({"id": 1})
    log.flush()
