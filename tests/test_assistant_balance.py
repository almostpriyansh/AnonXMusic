from collections import Counter

from anony.core.mongo import MongoDB


def test_least_loaded_prefers_idle_assistant(monkeypatch):
    db = MongoDB.__new__(MongoDB)
    db.assistant = {1: 1, 2: 1, 3: 2}

    class UB:
        clients = [object(), object(), object()]

    monkeypatch.setattr("anony.core.mongo.userbot", UB)
    assert db._least_loaded_assistant() == 3
    load = Counter(db.assistant.values())
    assert load[1] == 2
