# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pyrogram import enums, filters, types

from anony import app, db, lang
from anony.helpers import admin_check
from anony.plugins.play import play_hndlr


@app.on_message(filters.command(["channelplay", "setcplay"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _set_channel(_, m: types.Message):
    if len(m.command) < 2:
        current = await db.get_setting(m.chat.id, "channel_play")
        return await m.reply_text(m.lang["cplay_usage"].format(current or "off"))
    target = m.command[1]
    if target.lower() in {"off", "disable", "none"}:
        await db.set_setting(m.chat.id, "channel_play", None)
        return await m.reply_text(m.lang["cplay_off"])
    try:
        chat = await app.get_chat(target)
    except Exception:
        return await m.reply_text(m.lang["cplay_invalid"])
    if chat.type not in {enums.ChatType.CHANNEL, enums.ChatType.SUPERGROUP}:
        return await m.reply_text(m.lang["cplay_invalid"])
    await db.set_setting(m.chat.id, "channel_play", chat.id)
    await m.reply_text(m.lang["cplay_set"].format(chat.title or chat.id))


@app.on_message(
    filters.command(["cplay", "cvplay", "cplayforce"])
    & filters.group
    & ~app.bl_users
)
@lang.language()
async def _cplay(_, m: types.Message):
    channel_id = await db.get_setting(m.chat.id, "channel_play")
    if not channel_id:
        return await m.reply_text(m.lang["cplay_missing"])
    m.play_chat_id = int(channel_id)
    # Reuse the normal play pipeline; checkUB reads play_chat_id.
    from anony.helpers._play import checkUB

    @checkUB
    async def _inner(_, msg, force=False, stream=False, video=False, url=None):
        return await play_hndlr(_, msg, force, stream, video, url)

    await _inner(_, m)
