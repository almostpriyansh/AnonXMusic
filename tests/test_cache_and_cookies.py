import os
import time
from pathlib import Path

from anony.helpers._diskcache import DiskCache
from anony.core.youtube import YouTube


def test_disk_cache_never_deletes_playing(tmp_path, monkeypatch):
    downloads = tmp_path / "downloads"
    cache = tmp_path / "cache"
    downloads.mkdir()
    cache.mkdir()
    playing = downloads / "keep.webm"
    stale = downloads / "old.webm"
    playing.write_bytes(b"abc")
    stale.write_bytes(b"xyz")
    old = time.time() - 100_000
    os.utime(playing, (old, old))
    os.utime(stale, (old, old))

    disk = DiskCache()
    disk.dirs = (downloads, cache)
    disk.mark_playing(str(playing))
    removed = disk.cleanup()
    assert removed >= 1
    assert playing.exists()
    assert not stale.exists()


def test_cookie_health(tmp_path):
    yt = YouTube()
    good = tmp_path / "good.txt"
    bad = tmp_path / "bad.txt"
    good.write_text("# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc\n")
    bad.write_text("nope")
    assert yt.cookie_healthy(str(good)) is True
    assert yt.cookie_healthy(str(bad)) is False
