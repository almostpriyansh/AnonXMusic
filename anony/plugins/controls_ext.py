# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pyrogram import filters, types

from anony import anon, app, db, lang, queue
from anony.helpers import can_manage_vc


@app.on_message(filters.command(["volume"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _volume(_, m: types.Message):
    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    if len(m.command) < 2 or not m.command[1].isdigit():
        current = await db.get_setting(m.chat.id, "volume")
        return await m.reply_text(m.lang["volume_usage"].format(current))
    volume = int(m.command[1])
    if volume < 1 or volume > 200:
        return await m.reply_text(m.lang["volume_range"])
    try:
        await anon.change_volume(m.chat.id, volume)
    except Exception:
        await db.set_setting(m.chat.id, "volume", volume)
    await m.reply_text(m.lang["volume_set"].format(volume))


@app.on_message(filters.command(["speed"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _speed(_, m: types.Message):
    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    if len(m.command) < 2:
        current = await db.get_setting(m.chat.id, "speed")
        return await m.reply_text(m.lang["speed_usage"].format(current))
    try:
        speed = float(m.command[1])
    except ValueError:
        return await m.reply_text(m.lang["speed_usage"].format(1.0))
    if speed < 0.5 or speed > 2.0:
        return await m.reply_text(m.lang["speed_range"])
    await db.set_setting(m.chat.id, "speed", speed)
    media = queue.get_current(m.chat.id)
    if media:
        sent = await m.reply_text(m.lang["speed_applying"])
        async with anon.lock_for(m.chat.id):
            current = queue.get_current(m.chat.id)
            if current:
                await anon._play_media_locked(
                    m.chat.id, sent, current, int(current.time or 1)
                )
        return await sent.edit_text(m.lang["speed_set"].format(speed))
    await m.reply_text(m.lang["speed_set"].format(speed))


@app.on_message(filters.command(["quality"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _quality(_, m: types.Message):
    if len(m.command) < 2:
        video = await db.get_setting(m.chat.id, "video_quality")
        audio = await db.get_setting(m.chat.id, "audio_quality")
        return await m.reply_text(m.lang["quality_usage"].format(video, audio))
    value = m.command[1].lower().replace("p", "")
    if value in {"360", "480", "720", "1080"}:
        await db.set_setting(m.chat.id, "video_quality", value)
        return await m.reply_text(m.lang["quality_video"].format(value))
    if value in {"low", "medium", "high", "studio"}:
        await db.set_setting(m.chat.id, "audio_quality", value)
        return await m.reply_text(m.lang["quality_audio"].format(value))
    await m.reply_text(m.lang["quality_usage"].format(
        await db.get_setting(m.chat.id, "video_quality"),
        await db.get_setting(m.chat.id, "audio_quality"),
    ))


@app.on_message(filters.command(["autoplay"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _autoplay(_, m: types.Message):
    current = bool(await db.get_setting(m.chat.id, "autoplay"))
    if len(m.command) > 1 and m.command[1].lower() in {"on", "off"}:
        enabled = m.command[1].lower() == "on"
    else:
        enabled = not current
    await db.set_setting(m.chat.id, "autoplay", enabled)
    await m.reply_text(m.lang["autoplay_on" if enabled else "autoplay_off"])


@app.on_message(filters.command(["cleanmode", "clean"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _clean(_, m: types.Message):
    current = bool(await db.get_setting(m.chat.id, "clean_mode"))
    if len(m.command) > 1 and m.command[1].lower() in {"on", "off"}:
        enabled = m.command[1].lower() == "on"
    else:
        enabled = not current
    await db.set_setting(m.chat.id, "clean_mode", enabled)
    await m.reply_text(m.lang["clean_on" if enabled else "clean_off"])
