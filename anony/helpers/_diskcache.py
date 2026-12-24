# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import time
from pathlib import Path

from anony import config, logger


class DiskCache:
    """TTL + size-capped cache that never deletes a file currently being played."""

    def __init__(self):
        self.playing: set[str] = set()
        self.dirs = (Path("downloads"), Path("cache"))

    def mark_playing(self, path: str | None) -> None:
        if path:
            self.playing.add(os.path.abspath(path))

    def unmark_playing(self, path: str | None) -> None:
        if path:
            self.playing.discard(os.path.abspath(path))

    def is_protected(self, path: str) -> bool:
        return os.path.abspath(path) in self.playing

    def touch(self, path: str | None) -> None:
        if path and os.path.exists(path):
            now = time.time()
            os.utime(path, (now, now))

    def cleanup(self) -> int:
        removed = 0
        now = time.time()
        files: list[tuple[float, int, Path]] = []
        total = 0
        for folder in self.dirs:
            if not folder.exists():
                continue
            for item in folder.iterdir():
                if not item.is_file():
                    continue
                try:
                    stat = item.stat()
                except OSError:
                    continue
                files.append((stat.st_mtime, stat.st_size, item))
                total += stat.st_size

        max_bytes = config.CACHE_MAX_MB * 1024 * 1024
        files.sort()  # oldest first

        for mtime, size, item in files:
            path = str(item)
            if self.is_protected(path):
                continue
            expired = (now - mtime) > config.CACHE_TTL
            over_cap = total > max_bytes
            if not expired and not over_cap:
                continue
            try:
                item.unlink()
                total -= size
                removed += 1
            except OSError:
                continue
        if removed:
            logger.info("Cache cleanup removed %s file(s).", removed)
        return removed


diskcache = DiskCache()
