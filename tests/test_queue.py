from anony.helpers._dataclass import Track
from anony.helpers._queue import Queue


def _track(n: int) -> Track:
    return Track(id=str(n), title=f"t{n}", duration="1:00", duration_sec=60)


def test_queue_add_and_next():
    q = Queue()
    assert q.add(1, _track(1)) == 0
    assert q.add(1, _track(2)) == 1
    nxt = q.get_next(1)
    assert nxt.id == "2"
    assert q.get_current(1).id == "2"


def test_shuffle_keeps_current():
    q = Queue()
    for i in range(1, 5):
        q.add(7, _track(i))
    assert q.shuffle(7) == 3
    assert q.get_current(7).id == "1"
    ids = [item.id for item in q.get_queue(7)]
    assert ids[0] == "1"
    assert sorted(ids) == ["1", "2", "3", "4"]


def test_remove_and_move_skip_current():
    q = Queue()
    for i in range(1, 5):
        q.add(3, _track(i))
    assert q.remove_at(3, 1) is None
    removed = q.remove_at(3, 3)
    assert removed.id == "3"
    assert [i.id for i in q.get_queue(3)] == ["1", "2", "4"]
    assert q.move(3, 3, 2) is True
    assert [i.id for i in q.get_queue(3)] == ["1", "4", "2"]


def test_clear_waiting():
    q = Queue()
    for i in range(1, 4):
        q.add(9, _track(i))
    assert q.clear_waiting(9) == 2
    assert [i.id for i in q.get_queue(9)] == ["1"]
