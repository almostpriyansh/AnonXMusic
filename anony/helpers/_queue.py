# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import random
from collections import defaultdict, deque
from typing import Union

from ._dataclass import Media, Track

MediaItem = Union[Media, Track]


class Queue:
    def __init__(self):
        self.queues: dict[int, deque[MediaItem]] = defaultdict(deque)
        self._persist = None

    def set_persister(self, callback) -> None:
        self._persist = callback

    def _changed(self, chat_id: int) -> None:
        if self._persist:
            self._persist(chat_id)

    def add(self, chat_id: int, item: MediaItem) -> int:
        """Add an item to the queue and return its position (1-based)."""
        self.queues[chat_id].append(item)
        self._changed(chat_id)
        return len(self.queues[chat_id]) - 1

    def check_item(self, chat_id: int, item_id: str) -> tuple[int, MediaItem | None]:
        """Check if an item with the given ID exists in the queue."""
        pos, track = next(
            (
                (i, track)
                for i, track in enumerate(list(self.queues[chat_id]))
                if track.id == item_id
            ),
            (-1, None),
        )
        return pos, track

    def force_add(
        self, chat_id: int, item: MediaItem, remove: int | bool = False
    ) -> None:
        """Replace the currently playing item with a new one."""
        self.remove_current(chat_id)
        self.queues[chat_id].appendleft(item)
        if remove:
            self.queues[chat_id].rotate(-remove)
            self.queues[chat_id].popleft()
            self.queues[chat_id].rotate(remove)
        self._changed(chat_id)

    def get_current(self, chat_id: int) -> MediaItem | None:
        """Return the currently playing item (first in queue), if any."""
        return self.queues[chat_id][0] if self.queues[chat_id] else None

    def get_next(self, chat_id: int, check: bool = False) -> MediaItem | None:
        """Remove current item and return the next one, or None if empty."""
        if not self.queues[chat_id]:
            return None
        if check:
            return self.queues[chat_id][1] if len(self.queues[chat_id]) > 1 else None

        self.queues[chat_id].popleft()
        self._changed(chat_id)
        return self.queues[chat_id][0] if self.queues[chat_id] else None

    def get_queue(self, chat_id: int) -> list[MediaItem]:
        """Return the full queue including the currently playing item."""
        return list(self.queues[chat_id])

    def remove_current(self, chat_id: int) -> MediaItem | None:
        """Remove the currently playing item only (if exists)."""
        item = None
        if self.queues[chat_id]:
            item = self.queues[chat_id].popleft()
            self._changed(chat_id)
        return item

    def clear(self, chat_id: int) -> None:
        """Clear the entire queue."""
        self.queues[chat_id].clear()
        self._changed(chat_id)

    def clear_waiting(self, chat_id: int) -> int:
        """Keep the current track and drop everything after it."""
        q = self.queues[chat_id]
        if not q:
            return 0
        current = q[0]
        removed = max(len(q) - 1, 0)
        q.clear()
        q.append(current)
        self._changed(chat_id)
        return removed

    def shuffle(self, chat_id: int) -> int:
        q = self.queues[chat_id]
        if len(q) < 3:
            return 0
        current = q.popleft()
        rest = list(q)
        random.shuffle(rest)
        q.clear()
        q.append(current)
        q.extend(rest)
        self._changed(chat_id)
        return len(rest)

    def remove_at(self, chat_id: int, index: int) -> MediaItem | None:
        """Remove a waiting item. Index is 1-based among waiting tracks (queue position)."""
        q = self.queues[chat_id]
        # User-facing index: 1 is current, 2 is first waiting, matching /queue display.
        real = index - 1
        if real <= 0 or real >= len(q):
            return None
        items = list(q)
        item = items.pop(real)
        q.clear()
        q.extend(items)
        self._changed(chat_id)
        return item

    def move(self, chat_id: int, src: int, dst: int) -> bool:
        q = self.queues[chat_id]
        items = list(q)
        src_i, dst_i = src - 1, dst - 1
        if (
            src_i <= 0
            or dst_i <= 0
            or src_i >= len(items)
            or dst_i >= len(items)
            or src_i == dst_i
        ):
            return False
        item = items.pop(src_i)
        items.insert(dst_i, item)
        q.clear()
        q.extend(items)
        self._changed(chat_id)
        return True

    def restore(self, chat_id: int, items: list[MediaItem]) -> None:
        self.queues[chat_id] = deque(items)
