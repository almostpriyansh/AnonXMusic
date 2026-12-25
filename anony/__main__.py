# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio
import signal
import importlib

from anony import (anon, app, config, db, logger,
                   queue, stop, thumb, userbot, yt)
from anony.helpers import Media, Track
from anony.plugins import all_modules


async def idle():
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop_event.set)
    except NotImplementedError:
        def handler(sig, frame):
            loop.call_soon_threadsafe(stop_event.set)

        signal.signal(signal.SIGINT, handler)
        signal.signal(signal.SIGTERM, handler)

    await stop_event.wait()


def _item_from_dict(data: dict):
    if data.get("kind") == "media":
        return Media(
            id=data.get("id"),
            duration=data.get("duration", "00:00"),
            duration_sec=int(data.get("duration_sec") or 0),
            file_path=data.get("file_path"),
            title=data.get("title"),
            url=data.get("url"),
            user=data.get("user"),
            video=bool(data.get("video")),
        )
    return Track(
        id=data.get("id"),
        channel_name=data.get("channel_name"),
        duration=data.get("duration", "00:00"),
        duration_sec=int(data.get("duration_sec") or 0),
        title=data.get("title"),
        url=data.get("url"),
        file_path=data.get("file_path"),
        thumbnail=data.get("thumbnail"),
        user=data.get("user"),
        view_count=data.get("view_count"),
        video=bool(data.get("video")),
    )


def _item_to_dict(item) -> dict:
    kind = "media" if isinstance(item, Media) else "track"
    return {
        "kind": kind,
        "id": item.id,
        "duration": item.duration,
        "duration_sec": item.duration_sec,
        "file_path": item.file_path,
        "title": item.title,
        "url": item.url,
        "user": item.user,
        "video": item.video,
        "channel_name": getattr(item, "channel_name", None),
        "thumbnail": getattr(item, "thumbnail", None),
        "view_count": getattr(item, "view_count", None),
    }


_persist_tasks: set[asyncio.Task] = set()


async def persist_queue(chat_id: int) -> None:
    items = [_item_to_dict(item) for item in queue.get_queue(chat_id)]
    await db.save_queue(chat_id, items)


def _schedule_persist(chat_id: int) -> None:
    if not config.PERSIST_QUEUE:
        return
    try:
        loop = asyncio.get_running_loop()
        task = loop.create_task(persist_queue(chat_id))
        _persist_tasks.add(task)
        task.add_done_callback(_persist_tasks.discard)
    except RuntimeError:
        pass


async def flush_persist_tasks(timeout: float = 10.0) -> None:
    pending = [task for task in list(_persist_tasks) if not task.done()]
    if pending:
        _, still = await asyncio.wait(pending, timeout=timeout)
        for task in still:
            task.cancel()
        if still:
            await asyncio.gather(*still, return_exceptions=True)
    if config.PERSIST_QUEUE:
        for chat_id in list(queue.queues):
            try:
                await persist_queue(chat_id)
            except Exception:
                pass


async def restore_queues() -> None:
    if not config.PERSIST_QUEUE:
        return
    stored = await db.load_all_queues()
    for chat_id, items in stored.items():
        restored = [_item_from_dict(item) for item in items if item.get("id")]
        if restored:
            queue.restore(chat_id, restored)
    logger.info("Restored %s persisted queue(s).", len(stored))


async def main():
    await db.connect()
    await app.boot()
    await userbot.boot()
    await anon.boot()
    await thumb.start()

    if config.COOKIES_FILE or config.COOKIES_URL:
        if config.COOKIES_URL:
            await yt.save_cookies(config.COOKIES_URL)
        yt.refresh_cookies()

    for module in all_modules:
        importlib.import_module(f"anony.plugins.{module}")
    logger.info(f"Loaded {len(all_modules)} modules.")

    from anony.plugins.misc import start_background_tasks
    start_background_tasks()

    queue.set_persister(_schedule_persist)
    await restore_queues()

    sudoers = await db.get_sudoers()
    app.sudoers.update(sudoers)
    app.bl_users.update(await db.get_blacklisted())
    logger.info(f"Loaded {len(app.sudoers)} sudo users.")

    await idle()
    await flush_persist_tasks()
    await stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as ex:
        raise SystemExit(ex)
