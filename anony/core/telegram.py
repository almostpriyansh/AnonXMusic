# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio
import os
import time

from pyrogram import types

from anony import config
from anony.helpers import Media, buttons, diskcache, utils


def _media_ext(media) -> str:
    name = getattr(media, "file_name", None) or ""
    if "." in name:
        ext = name.rsplit(".", 1)[-1].strip().lower()
        if ext.isalnum() and 1 <= len(ext) <= 5:
            return ext
    mime = (getattr(media, "mime_type", None) or "").lower()
    mapping = {
        "audio/ogg": "ogg",
        "audio/mpeg": "mp3",
        "audio/mp4": "m4a",
        "audio/flac": "flac",
        "video/mp4": "mp4",
        "video/webm": "webm",
    }
    if mime in mapping:
        return mapping[mime]
    if mime.startswith("video/"):
        return "mp4"
    if mime.startswith("audio/"):
        return "mp3"
    return "bin"


class Telegram:
    def __init__(self):
        self.active = []
        self.events = {}
        self.last_edit = {}
        self.active_tasks = {}
        self.sleep = 5

    def get_media(self, msg: types.Message) -> bool:
        if not msg:
            return False
        return any([msg.video, msg.audio, msg.document, msg.voice])

    async def cancel(self, query: types.CallbackQuery):
        event = self.events.get(query.message.id)
        task = self.active_tasks.pop(query.message.id, None)
        if event:
            event.set()

        if task and not task.done():
            task.cancel()
        if event or task:
            await query.edit_message_text(
                query.lang["dl_cancel"].format(query.from_user.mention)
            )
        else:
            await query.answer(query.lang["dl_not_found"], show_alert=True)

    async def download(self, msg: types.Message, sent: types.Message) -> Media | None:
        msg_id = sent.id
        event = asyncio.Event()
        self.events[msg_id] = event
        self.last_edit[msg_id] = 0
        start_time = time.time()

        media = msg.audio or msg.voice or msg.video or msg.document
        if not media:
            await sent.edit_text(sent.lang["play_usage"])
            return None

        file_id = getattr(media, "file_unique_id", None) or str(msg.id)
        file_ext = _media_ext(media)
        file_size = getattr(media, "file_size", 0) or 0
        file_title = getattr(media, "title", None) or getattr(media, "file_name", None) or "Telegram File"
        duration = getattr(media, "duration", 0) or 0
        mime = getattr(media, "mime_type", None) or ""
        video = bool(msg.video) or mime.startswith("video/")

        if duration and duration > config.DURATION_LIMIT:
            await sent.edit_text(sent.lang["play_duration_limit"].format(config.DURATION_LIMIT // 60))
            return None

        if file_size > 200 * 1024 * 1024:
            await sent.edit_text(sent.lang["dl_limit"])
            return None

        async def progress(current, total):
            if event.is_set():
                return

            now = time.time()
            if now - self.last_edit.get(msg_id, 0) < self.sleep:
                return

            self.last_edit[msg_id] = now
            total = total or 1
            percent = current * 100 / total
            speed = current / (now - start_time or 1e-6)
            eta = utils.format_eta(int((total - current) / speed)) if speed else "…"
            text = sent.lang["dl_progress"].format(
                utils.format_size(current),
                utils.format_size(total),
                percent,
                utils.format_size(speed),
                eta,
            )

            try:
                await sent.edit_text(
                    text, reply_markup=buttons.cancel_dl(sent.lang["cancel"])
                )
            except Exception:
                pass

        try:
            file_path = f"downloads/{file_id}.{file_ext}"
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                diskcache.touch(file_path)
            else:
                if file_id in self.active:
                    await sent.edit_text(sent.lang["dl_active"])
                    return None

                self.active.append(file_id)
                task = asyncio.create_task(
                    msg.download(file_name=file_path, progress=progress)
                )
                self.active_tasks[msg_id] = task
                await task
                if file_id in self.active:
                    self.active.remove(file_id)
                self.active_tasks.pop(msg_id, None)
                await sent.edit_text(
                    sent.lang["dl_complete"].format(round(time.time() - start_time, 2))
                )

            return Media(
                id=file_id,
                duration=utils.format_duration(duration),
                duration_sec=int(duration or 0),
                file_path=file_path,
                message_id=sent.id,
                url=msg.link,
                title=str(file_title)[:64],
                video=video,
            )
        except asyncio.CancelledError:
            return None
        finally:
            self.events.pop(msg_id, None)
            self.last_edit.pop(msg_id, None)
            if file_id in self.active:
                self.active.remove(file_id)

    async def process_m3u8(self, url: str, msg_id: int, video: bool) -> Media | None:
        if not utils.is_safe_stream_url(url):
            return None
        return Media(
            id=str(msg_id),
            file_path=url,
            message_id=msg_id,
            url=url,
            title="Direct Stream",
            video=video,
        )
