# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import time
from pathlib import Path

from pyrogram import filters, types

from anony import app, config, lang, yt
from anony.core.platforms import platforms
from anony.helpers import utils

_SONG_COOLDOWN = 20
_song_last: dict[int, float] = {}


def _cooldown_ok(user_id: int) -> bool:
    now = time.time()
    last = _song_last.get(user_id, 0)
    if now - last < _SONG_COOLDOWN:
        return False
    _song_last[user_id] = now
    return True


async def _resolve_query(m: types.Message) -> str | None:
    url = utils.get_url(m)
    if url and platforms.matches(url):
        return await platforms.resolve(url)
    if url and yt.valid(url):
        return url
    if len(m.command) >= 2:
        return " ".join(m.command[1:])
    if m.reply_to_message and (m.reply_to_message.text or m.reply_to_message.caption):
        return m.reply_to_message.text or m.reply_to_message.caption
    return None


async def _download_and_send(m: types.Message, video: bool):
    query = await _resolve_query(m)
    if not query:
        return await m.reply_text(m.lang["song_usage"].format("video" if video else "song"))
    sent = await m.reply_text(m.lang["play_searching"])
    track = await yt.search(query, sent.id, video=video)
    if not track:
        return await sent.edit_text(m.lang["play_not_found"].format(config.SUPPORT_CHAT))
    if track.duration_sec and track.duration_sec > config.DURATION_LIMIT:
        return await sent.edit_text(
            m.lang["play_duration_limit"].format(config.DURATION_LIMIT // 60)
        )
    await sent.edit_text(m.lang["play_downloading"])
    path = await yt.download(track.id, video=video)
    if not path or not Path(path).exists():
        return await sent.edit_text(m.lang["error_no_file"].format(config.SUPPORT_CHAT))
    caption = m.lang["song_done"].format(
        utils.escape_html(track.title),
        utils.escape_html(track.duration, fallback="0:00"),
    )
    try:
        if video:
            await m.reply_video(path, caption=caption, duration=track.duration_sec or 0)
        else:
            await m.reply_audio(
                path,
                caption=caption,
                title=(track.title or "Unknown")[:64],
                performer=track.channel_name or "",
                duration=track.duration_sec or 0,
            )
        await sent.delete()
    except Exception:
        await sent.edit_text(m.lang["song_upload_fail"])


@app.on_message(filters.command(["song"]) & ~app.bl_users)
@lang.language()
async def _song(_, m: types.Message):
    if m.from_user and not _cooldown_ok(m.from_user.id):
        return await m.reply_text(m.lang["song_cooldown"].format(_SONG_COOLDOWN))
    await _download_and_send(m, video=False)


@app.on_message(filters.command(["video"]) & ~app.bl_users)
@lang.language()
async def _video(_, m: types.Message):
    if m.from_user and not _cooldown_ok(m.from_user.id):
        return await m.reply_text(m.lang["song_cooldown"].format(_SONG_COOLDOWN))
    await _download_and_send(m, video=True)
