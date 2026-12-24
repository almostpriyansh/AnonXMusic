# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pathlib import Path

from pyrogram import filters, types

from anony import anon, app, config, db, lang, queue, tg, yt
from anony.core.platforms import platforms
from anony.helpers import buttons, utils
from anony.helpers._play import checkUB


def playlist_to_queue(chat_id: int, tracks: list) -> str:
    text = "<blockquote expandable>"
    for track in tracks:
        pos = queue.add(chat_id, track)
        text += f"<b>{pos}.</b> {track.title}\n"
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
    if force:
        queue.force_add(chat_id, file)
    else:
        position = queue.add(chat_id, file)

        if position != 0 or await db.get_call(chat_id):
            await sent.edit_text(
                m.lang["play_queued"].format(
                    position,
                    file.url or "",
                    file.title,
                    file.duration,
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

    if not file.file_path:
        fname_guess = None
        if file.id:
            for ext in (("mp4",) if video else ("webm", "m4a", "opus", "mp3")):
                candidate = Path(f"downloads/{file.id}.{ext}")
                if candidate.exists():
                    fname_guess = str(candidate)
                    break
        if fname_guess:
            file.file_path = fname_guess
        else:
            await sent.edit_text(m.lang["play_downloading"])
            file.file_path = await yt.download(file.id, video=video)

    await anon.play_media(chat_id=chat_id, message=sent, media=file)
    asyncio_prefetch(chat_id)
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
