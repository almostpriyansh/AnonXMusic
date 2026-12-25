# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pathlib import Path

from pyrogram import filters, types

from anony import anon, app, config, db, lang, queue, tg, yt
from anony.core.platforms import platforms
from anony.helpers import buttons, utils
from anony.helpers._play import checkUB


def should_queue_track(*, force: bool, has_active_call: bool) -> bool:
    """Queue without starting playback only when a call is already active."""
    if force:
        return False
    return has_active_call


def playlist_to_queue(chat_id: int, tracks: list) -> str:
    text = "<blockquote expandable>"
    for track in tracks:
        if len(queue.get_queue(chat_id)) >= config.QUEUE_LIMIT:
            break
        pos = queue.add(chat_id, track)
        text += f"<b>{pos}.</b> {utils.escape_html(track.title)}\n"
    text = text[:1948] + "</blockquote>"
    return text


async def resolve_file(m, sent, force, stream, video, url, chat_id):
    file = None
    mention = m.from_user.mention
    media = tg.get_media(m.reply_to_message) if m.reply_to_message else None
    tracks = []

    if media:
        setattr(sent, "lang", m.lang)
        file = await tg.download(m.reply_to_message, sent)

    elif url and platforms.matches(url):
        query = await platforms.resolve(url)
        if not query:
            return None, []
        file = await yt.search(query, sent.id, video=video)

    elif stream:
        file = await tg.process_m3u8(url, sent.id, video)

    elif url:
        if "playlist" in url or "list=" in url:
            await sent.edit_text(m.lang["playlist_fetch"])
            tracks = await yt.playlist(
                config.PLAYLIST_LIMIT, mention, url, video
            )

            if not tracks:
                return None, []

            file = tracks[0]
            tracks.remove(file)
            file.message_id = sent.id
        else:
            file = await yt.search(url, sent.id, video=video)

    elif len(m.command) >= 2:
        query = " ".join(
            part for part in m.command[1:] if part not in {"-f", "-v"}
        )
        file = await yt.search(query, sent.id, video=video)

    return file, tracks


@app.on_message(
    filters.command(["play", "playforce", "vplay", "vplayforce"])
    & filters.group
    & ~app.bl_users
)
@lang.language()
@checkUB
async def play_hndlr(
    _,
    m: types.Message,
    force: bool = False,
    stream: bool = False,
    video: bool = False,
    url: str = None,
) -> None:
    chat_id = getattr(m, "play_chat_id", None) or m.chat.id
    sent = await m.reply_text(m.lang["play_searching"])
    mention = m.from_user.mention

    file, tracks = await resolve_file(m, sent, force, stream, video, url, chat_id)

    if url and "playlist" in (url or "") and not file:
        return await sent.edit_text(m.lang["playlist_error"])

    if not file:
        if len(m.command) < 2 and not m.reply_to_message:
            return await sent.edit_text(m.lang["play_usage"])
        return await sent.edit_text(
            m.lang["play_not_found"].format(config.SUPPORT_CHAT)
        )

    if file.duration_sec and file.duration_sec > config.DURATION_LIMIT:
        return await sent.edit_text(
            m.lang["play_duration_limit"].format(config.DURATION_LIMIT // 60)
        )

    if await db.is_logger():
        await utils.play_log(m, sent.link, file.title, file.duration)

    file.user = mention
    queued_only = False
    position = 0
    play_item = file
    async with anon.lock_for(chat_id):
        if force:
            queue.force_add(chat_id, file)
        else:
            position = queue.add(chat_id, file)
            queued_only = should_queue_track(
                force=False,
                has_active_call=await db.get_call(chat_id),
            )
            if not queued_only:
                play_item = queue.get_current(chat_id) or file

        if not queued_only:
            if not play_item.file_path:
                fname_guess = None
                if play_item.id:
                    for ext in (("mp4",) if play_item.video else ("webm", "m4a", "opus", "mp3")):
                        candidate = Path(f"downloads/{play_item.id}.{ext}")
                        if candidate.exists():
                            fname_guess = str(candidate)
                            break
                if fname_guess:
                    play_item.file_path = fname_guess
                else:
                    await sent.edit_text(m.lang["play_downloading"])
                    play_item.file_path = await yt.download(
                        play_item.id, video=play_item.video
                    )

            await anon._play_media_locked(chat_id=chat_id, message=sent, media=play_item)

    if queued_only:
        await sent.edit_text(
            m.lang["play_queued"].format(
                position,
                utils.escape_html(file.url, fallback=""),
                utils.escape_html(file.title),
                utils.escape_html(file.duration, fallback="0:00"),
                m.from_user.mention,
            ),
            reply_markup=buttons.play_queued(
                chat_id, file.id, m.lang["play_now"]
            ),
        )
        if tracks:
            added = playlist_to_queue(chat_id, tracks)
            await app.send_message(
                chat_id=m.chat.id,
                text=m.lang["playlist_queued"].format(len(tracks)) + added,
            )
        asyncio_prefetch(chat_id)
        return

    asyncio_prefetch(chat_id)
    if play_item is not file:
        await app.send_message(
            chat_id=m.chat.id,
            text=m.lang["play_queued"].format(
                position,
                utils.escape_html(file.url, fallback=""),
                utils.escape_html(file.title),
                utils.escape_html(file.duration, fallback="0:00"),
                m.from_user.mention,
            ),
            reply_markup=buttons.play_queued(
                chat_id, file.id, m.lang["play_now"]
            ),
        )
    if not tracks:
        return
    added = playlist_to_queue(chat_id, tracks)
    await app.send_message(
        chat_id=m.chat.id,
        text=m.lang["playlist_queued"].format(len(tracks)) + added,
    )


def asyncio_prefetch(chat_id: int) -> None:
    import asyncio
    asyncio.create_task(anon.prefetch(chat_id))
