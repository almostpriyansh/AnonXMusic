# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pyrogram import filters, types

from anony import anon, app, config, db, lang, queue, yt
from anony.helpers import Track, utils
from anony.helpers._play import checkUB


def _enqueue_limited(chat_id: int, tracks: list) -> list:
    added = []
    for track in tracks:
        if len(queue.get_queue(chat_id)) >= config.QUEUE_LIMIT:
            break
        queue.add(chat_id, track)
        added.append(track)
    return added


def _pack(track) -> dict:
    return {
        "id": track.id,
        "title": track.title,
        "duration": track.duration,
        "duration_sec": track.duration_sec,
        "url": track.url,
        "thumbnail": getattr(track, "thumbnail", None),
        "channel_name": getattr(track, "channel_name", None),
        "video": bool(getattr(track, "video", False)),
    }


def _unpack(data: dict, user: str, video: bool = False) -> Track:
    return Track(
        id=data.get("id"),
        title=data.get("title"),
        duration=data.get("duration") or "0:00",
        duration_sec=int(data.get("duration_sec") or 0),
        url=data.get("url"),
        thumbnail=data.get("thumbnail"),
        channel_name=data.get("channel_name"),
        user=user,
        video=video or bool(data.get("video")),
    )


@app.on_message(filters.command(["fav", "favorite"]) & ~app.bl_users)
@lang.language()
async def _fav(_, m: types.Message):
    if not m.from_user:
        return
    current = queue.get_current(m.chat.id) if m.chat else None
    if not current or not getattr(current, "id", None):
        return await m.reply_text(m.lang["fav_need_play"])
    await db.add_favorite(m.from_user.id, _pack(current))
    await m.reply_text(m.lang["fav_added"].format(utils.escape_html(current.title)))


@app.on_message(filters.command(["unfav"]) & ~app.bl_users)
@lang.language()
async def _unfav(_, m: types.Message):
    if not m.from_user:
        return
    current = queue.get_current(m.chat.id) if m.chat else None
    item_id = current.id if current else (m.command[1] if len(m.command) > 1 else None)
    if not item_id:
        return await m.reply_text(m.lang["fav_need_play"])
    await db.remove_favorite(m.from_user.id, item_id)
    await m.reply_text(m.lang["fav_removed"])


@app.on_message(filters.command(["favorites", "myfav"]) & filters.group & ~app.bl_users)
@lang.language()
@checkUB
async def _favorites(_, m: types.Message, force=False, stream=False, video=False, url=None):
    items = await db.get_favorites(m.from_user.id)
    if not items:
        return await m.reply_text(m.lang["fav_empty"])
    mention = m.from_user.mention
    tracks = [_unpack(item, mention, video) for item in items if item.get("id")]
    if not tracks:
        return await m.reply_text(m.lang["fav_empty"])
    already = await db.get_call(m.chat.id)
    added = _enqueue_limited(m.chat.id, tracks)
    if not added:
        return await m.reply_text(m.lang["play_queue_full"].format(config.QUEUE_LIMIT))
    if already:
        return await m.reply_text(m.lang["plist_queued"].format(len(added)))
    start = queue.get_current(m.chat.id) or added[0]
    sent = await m.reply_text(m.lang["play_downloading"])
    if not start.file_path:
        start.file_path = await yt.download(start.id, video=start.video)
    start.message_id = sent.id
    await anon.play_media(m.chat.id, sent, start)


@app.on_message(filters.command(["playlist"]) & ~app.bl_users)
@lang.language()
async def _playlist(_, m: types.Message):
    if not m.from_user:
        return
    if len(m.command) < 2:
        names = await db.list_playlists(m.from_user.id)
        if not names:
            return await m.reply_text(m.lang["plist_empty"])
        listing = "\n".join(f"• <code>{utils.escape_html(name)}</code>" for name in names)
        return await m.reply_text(m.lang["plist_list"].format(listing))

    action = m.command[1].lower()
    if action == "create" and len(m.command) >= 3:
        name = m.command[2]
        await db.save_playlist(m.from_user.id, name, [])
        return await m.reply_text(m.lang["plist_created"].format(utils.escape_html(name)))
    if action == "delete" and len(m.command) >= 3:
        await db.delete_playlist(m.from_user.id, m.command[2])
        return await m.reply_text(m.lang["plist_deleted"].format(utils.escape_html(m.command[2])))
    if action == "add" and len(m.command) >= 3:
        name = m.command[2]
        current = queue.get_current(m.chat.id) if m.chat else None
        if not current:
            return await m.reply_text(m.lang["fav_need_play"])
        items = await db.get_playlist(m.from_user.id, name)
        packed = _pack(current)
        if packed["id"] not in {i.get("id") for i in items}:
            items.append(packed)
        await db.save_playlist(m.from_user.id, name, items)
        return await m.reply_text(
            m.lang["plist_added"].format(
                utils.escape_html(current.title),
                utils.escape_html(name),
            )
        )
    if action == "play" and len(m.command) >= 3:
        # Handled by playplaylist for group checks.
        return await m.reply_text(m.lang["plist_play_group"])
    await m.reply_text(m.lang["plist_usage"])


@app.on_message(filters.command(["playplist", "playlistplay"]) & filters.group & ~app.bl_users)
@lang.language()
@checkUB
async def _playplist(_, m: types.Message, force=False, stream=False, video=False, url=None):
    if len(m.command) < 2:
        return await m.reply_text(m.lang["plist_usage"])
    name = m.command[1]
    items = await db.get_playlist(m.from_user.id, name)
    if not items:
        return await m.reply_text(m.lang["plist_missing"].format(utils.escape_html(name)))
    mention = m.from_user.mention
    tracks = [_unpack(item, mention, video) for item in items if item.get("id")]
    if not tracks:
        return await m.reply_text(m.lang["plist_missing"].format(utils.escape_html(name)))
    already = await db.get_call(m.chat.id)
    added = _enqueue_limited(m.chat.id, tracks)
    if not added:
        return await m.reply_text(m.lang["play_queue_full"].format(config.QUEUE_LIMIT))
    if already:
        return await m.reply_text(m.lang["plist_queued"].format(len(added)))
    start = queue.get_current(m.chat.id) or added[0]
    sent = await m.reply_text(m.lang["play_downloading"])
    start.file_path = await yt.download(start.id, video=start.video)
    start.message_id = sent.id
    await anon.play_media(m.chat.id, sent, start)
