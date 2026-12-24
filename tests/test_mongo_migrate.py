import inspect

from anony.core.mongo import MongoDB


def test_migrate_source_never_drops_collections():
    source = inspect.getsource(MongoDB.migrate_coll)
    assert ".drop(" not in source
    assert "drop()" not in source
