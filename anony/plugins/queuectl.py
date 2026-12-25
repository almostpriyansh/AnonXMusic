# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pyrogram import filters, types

from anony import app, db, lang, queue
from anony.helpers import can_manage_vc, utils


@app.on_message(filters.command(["shuffle"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _shuffle(_, m: types.Message):
    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    count = queue.shuffle(m.chat.id)
    if not count:
        return await m.reply_text(m.lang["queue_shuffle_short"])
    await m.reply_text(m.lang["queue_shuffled"].format(count))


@app.on_message(filters.command(["clear", "clearqueue"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _clear(_, m: types.Message):
    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    removed = queue.clear_waiting(m.chat.id)
    await m.reply_text(m.lang["queue_cleared"].format(removed))


@app.on_message(filters.command(["remove"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _remove(_, m: types.Message):
    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    if len(m.command) < 2 or not m.command[1].isdigit():
        return await m.reply_text(m.lang["queue_remove_usage"])
    item = queue.remove_at(m.chat.id, int(m.command[1]))
    if not item:
        return await m.reply_text(m.lang["queue_bad_index"])
    await m.reply_text(m.lang["queue_removed"].format(utils.escape_html(item.title)))


@app.on_message(filters.command(["move"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _move(_, m: types.Message):
    if not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    if len(m.command) < 3 or not m.command[1].isdigit() or not m.command[2].isdigit():
        return await m.reply_text(m.lang["queue_move_usage"])
    ok = queue.move(m.chat.id, int(m.command[1]), int(m.command[2]))
    if not ok:
        return await m.reply_text(m.lang["queue_bad_index"])
    await m.reply_text(m.lang["queue_moved"].format(m.command[1], m.command[2]))
