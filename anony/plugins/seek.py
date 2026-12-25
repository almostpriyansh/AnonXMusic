# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pyrogram import filters, types

from anony import anon, app, db, lang, queue
from anony.helpers import buttons, can_manage_vc


def clamp_seek_start(duration_sec: int, start_from: int) -> int | None:
    """Return a safe seek offset, or None when the track is too short to seek."""
    duration_sec = int(duration_sec or 0)
    if duration_sec <= 5:
        return None
    start_from = int(start_from)
    if start_from < 1:
        start_from = 1
    if start_from + 10 > duration_sec or start_from >= duration_sec:
        start_from = max(1, duration_sec - 5)
    return start_from


@app.on_message(filters.command(["seek", "seekback"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _seek(_, m: types.Message):
    if len(m.command) < 2:
        return await m.reply_text(m.lang["play_seek_usage"].format(m.command[0]))

    try:
        to_seek = int(m.command[1])
    except ValueError:
        return await m.reply_text(m.lang["play_seek_usage"].format(m.command[0]))
    if to_seek < 10:
        return await m.reply_text(m.lang["play_seek_min"])

    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])

    if not await db.playing(m.chat.id):
        return await m.reply_text(m.lang["play_already_paused"])

    media = queue.get_current(m.chat.id)
    if not media or not media.duration_sec:
        return await m.reply_text(m.lang["play_seek_no_dur"])

    if m.command[0] == "seekback":
        stype = m.lang["backward"]
        raw_start = int(media.time) - to_seek
    else:
        stype = m.lang["forward"]
        raw_start = int(media.time) + to_seek

    start_from = clamp_seek_start(media.duration_sec, raw_start)
    if start_from is None:
        return await m.reply_text(m.lang["play_seek_no_dur"])

    sent = await m.reply_text(m.lang["play_seeking"])
    async with anon.lock_for(m.chat.id):
        current = queue.get_current(m.chat.id)
        if current is not media:
            return await sent.edit_text(m.lang["not_playing"])
        await anon._play_media_locked(m.chat.id, sent, media, start_from)
        media.time = start_from
    await sent.edit_text(
        m.lang["play_seeked"].format(stype, start_from, m.from_user.mention)
    )
    if media.message_id:
        try:
            await app.edit_message_reply_markup(
                chat_id=m.chat.id,
                message_id=media.message_id,
                reply_markup=buttons.controls(m.chat.id),
            )
        except Exception:
            pass
