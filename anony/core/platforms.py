# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import re
from urllib.parse import quote, urlparse

import aiohttp

from anony import config, logger

SPOTIFY_RE = re.compile(r"https?://open\.spotify\.com/(?:intl-[a-z]+/)?(track|album|playlist)/([A-Za-z0-9]+)")
APPLE_RE = re.compile(r"https?://(?:music|itunes)\.apple\.com/.+")
SOUNDCLOUD_RE = re.compile(r"https?://(?:www\.)?(?:soundcloud\.com|snd\.sc)/.+")
RESSO_RE = re.compile(r"https?://(?:www\.)?resso\.com/.+")


class Platforms:
    def matches(self, url: str) -> bool:
        if not url:
            return False
        return bool(
            SPOTIFY_RE.search(url)
            or APPLE_RE.search(url)
            or SOUNDCLOUD_RE.search(url)
            or RESSO_RE.search(url)
        )

    async def resolve(self, url: str) -> str | None:
        """Return a YouTube search query built from public metadata."""
        try:
            if SPOTIFY_RE.search(url):
                return await self._spotify(url)
            if APPLE_RE.search(url):
                return await self._apple(url)
            if SOUNDCLOUD_RE.search(url):
                return await self._soundcloud(url)
            if RESSO_RE.search(url):
                return await self._oembed_query(url, "https://www.resso.com/oembed")
        except Exception as ex:
            logger.warning("Platform resolve failed for %s: %s", url, ex)
        return None

    async def _get_json(self, url: str, headers: dict | None = None) -> dict | None:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                return await resp.json(content_type=None)

    async def _oembed_query(self, page_url: str, endpoint: str) -> str | None:
        data = await self._get_json(f"{endpoint}?url={quote(page_url, safe='')}&format=json")
        if not data:
            return None
        title = data.get("title") or ""
        author = data.get("author_name") or ""
        query = f"{author} {title}".strip()
        return query or None

    async def _spotify_token(self) -> str | None:
        if not (config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET):
            return None
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                "https://accounts.spotify.com/api/token",
                data={"grant_type": "client_credentials"},
                auth=aiohttp.BasicAuth(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET),
            ) as resp:
                if resp.status != 200:
                    return None
                payload = await resp.json()
                return payload.get("access_token")

    async def _spotify(self, url: str) -> str | None:
        match = SPOTIFY_RE.search(url)
        kind, sid = match.group(1), match.group(2)
        token = await self._spotify_token()
        if token and kind == "track":
            data = await self._get_json(
                f"https://api.spotify.com/v1/tracks/{sid}",
                headers={"Authorization": f"Bearer {token}"},
            )
            if data:
                artists = ", ".join(a.get("name", "") for a in data.get("artists") or [])
                return f"{artists} {data.get('name', '')}".strip()
        return await self._oembed_query(url, "https://open.spotify.com/oembed")

    async def _apple(self, url: str) -> str | None:
        parsed = urlparse(url)
        # music.apple.com/<cc>/album/<name>/<id>?i=<track>
        parts = [p for p in parsed.path.split("/") if p]
        track_id = None
        if "i=" in (parsed.query or ""):
            for item in parsed.query.split("&"):
                if item.startswith("i="):
                    track_id = item.split("=", 1)[1]
        lookup_id = track_id or (parts[-1] if parts else None)
        if lookup_id and lookup_id.isdigit():
            data = await self._get_json(f"https://itunes.apple.com/lookup?id={lookup_id}")
            results = (data or {}).get("results") or []
            if results:
                item = results[0]
                artist = item.get("artistName") or ""
                title = item.get("trackName") or item.get("collectionName") or ""
                query = f"{artist} {title}".strip()
                if query:
                    return query
        # Fallback: last path segments often contain the song name.
        if parts:
            return parts[-1].replace("-", " ")
        return None

    async def _soundcloud(self, url: str) -> str | None:
        query = await self._oembed_query(url, "https://soundcloud.com/oembed")
        if query:
            return query
        path = urlparse(url).path.strip("/").replace("/", " ").replace("-", " ")
        return path or None


platforms = Platforms()
