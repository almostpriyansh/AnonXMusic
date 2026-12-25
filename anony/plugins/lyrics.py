# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import aiohttp
from pyrogram import filters, types

from anony import app, db, lang, queue
from anony.helpers import utils


async def _fetch_lyrics(query: str) -> str | None:
    timeout = aiohttp.ClientTimeout(total=15)
    url = "https://lrclib.net/api/search"
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url, params={"q": query}) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
    if not data:
        return None
    item = data[0]
    text = item.get("plainLyrics") or item.get("syncedLyrics")
    title = item.get("trackName") or query
    artist = item.get("artistName") or ""
    if not text:
        return None
    header = f"<b>{utils.escape_html(title)}</b>"
    if artist:
        header += f" — {utils.escape_html(artist)}"
    body = utils.escape_html(text.strip(), fallback="")
    if len(body) > 3500:
        body = body[:3500] + "…"
    return f"{header}\n\n{body}"


@app.on_message(filters.command(["lyrics"]) & ~app.bl_users)
@lang.language()
async def _lyrics(_, m: types.Message):
    query = None
    if len(m.command) >= 2:
        query = " ".join(m.command[1:])
    elif m.reply_to_message and (m.reply_to_message.text or m.reply_to_message.caption):
        query = m.reply_to_message.text or m.reply_to_message.caption
    elif m.chat and await db.get_call(m.chat.id):
        current = queue.get_current(m.chat.id)
        if current:
            query = current.title
    if not query:
        return await m.reply_text(m.lang["lyrics_usage"])
    sent = await m.reply_text(m.lang["lyrics_search"])
    try:
        text = await _fetch_lyrics(query)
    except Exception:
        text = None
    if not text:
        return await sent.edit_text(m.lang["lyrics_none"])
    await sent.edit_text(text)
