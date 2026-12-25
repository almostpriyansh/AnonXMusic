# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio
import os
import random
import re
import shutil
from pathlib import Path

import aiohttp
import yt_dlp
from py_yt import Playlist, VideosSearch

from anony import config, logger
from anony.helpers import Track, diskcache, utils


class CaptureLogger:
    def __init__(self):
        self.errors: list[str] = []

    def debug(self, msg):
        pass

    def warning(self, msg):
        logger.warning("yt-dlp: %s", msg)

    def error(self, msg):
        self.errors.append(str(msg))
        logger.error("yt-dlp: %s", msg)


class YouTube:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.cookies: list[str] = []
        self.bad_cookies: set[str] = set()
        self.checked = False
        self.cookie_dir = "anony/cookies"
        self.warned = False
        self._locks: dict[str, asyncio.Lock] = {}
        self.audio_exts = {".webm", ".m4a", ".opus", ".mp3", ".ogg", ".oga", ".aac", ".flac", ".wav"}
        self.video_exts = {".mp4", ".mkv", ".mov", ".m4v"}
        self.regex = re.compile(
            r"(https?://)?(www\.|m\.|music\.)?"
            r"(youtube\.com/(watch\?v=|shorts/|playlist\?list=)|youtu\.be/)"
            r"([A-Za-z0-9_-]{11}|PL[A-Za-z0-9_-]+)([&?][^\s]*)?"
        )
        self.iregex = re.compile(
            r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)"
            r"(?!/(watch\?v=[A-Za-z0-9_-]{11}|shorts/[A-Za-z0-9_-]{11}"
            r"|playlist\?list=PL[A-Za-z0-9_-]+|[A-Za-z0-9_-]{11}))\S*"
        )

    def _lock_for(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def cookie_healthy(self, path: str) -> bool:
        try:
            if not os.path.isfile(path) or os.path.getsize(path) < 20:
                return False
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                text = fh.read(8000).lower()
            return "youtube.com" in text or "# netscape" in text or "\t" in text
        except OSError:
            return False

    def refresh_cookies(self) -> None:
        found = []
        cookie_dir = Path(self.cookie_dir)
        cookie_dir.mkdir(parents=True, exist_ok=True)
        for file in cookie_dir.iterdir():
            if file.suffix == ".txt" and self.cookie_healthy(str(file)):
                found.append(str(file))
        if config.COOKIES_FILE and self.cookie_healthy(config.COOKIES_FILE):
            found.append(config.COOKIES_FILE)
        self.cookies = found
        self.checked = True

    def get_cookies(self):
        if not self.checked:
            self.refresh_cookies()
        healthy = [c for c in self.cookies if c not in self.bad_cookies and self.cookie_healthy(c)]
        if not healthy:
            if not self.warned:
                self.warned = True
                logger.warning("Cookies are missing or unhealthy; downloads might fail.")
            return None
        return random.choice(healthy)

    def mark_cookie_bad(self, path: str | None) -> None:
        if path:
            self.bad_cookies.add(path)
            logger.warning("Marked cookie file as unhealthy: %s", path)

    async def save_cookies(self, urls: list[str]) -> None:
        logger.info("Saving cookies from urls...")
        Path(self.cookie_dir).mkdir(parents=True, exist_ok=True)
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for url in urls:
                name = re.sub(r"[^A-Za-z0-9._-]", "_", url.rstrip("/").split("/")[-1]) or "cookies"
                fetch = url
                if "batbin.me" in url and "/raw/" not in url:
                    fetch = "https://batbin.me/raw/" + url.rstrip("/").split("/")[-1]
                try:
                    async with session.get(fetch) as resp:
                        resp.raise_for_status()
                        length = resp.content_length
                        if length is not None and length > 5 * 1024 * 1024:
                            logger.warning("Cookie download too large from %s", url)
                            continue
                        data = await resp.content.read(5 * 1024 * 1024 + 1)
                    if len(data) > 5 * 1024 * 1024:
                        logger.warning("Cookie download exceeded 5 MB from %s", url)
                        continue
                    dest = f"{self.cookie_dir}/{name}.txt"
                    with open(dest, "wb") as fw:
                        fw.write(data)
                    if not self.cookie_healthy(dest):
                        logger.warning("Downloaded cookie file looks unhealthy: %s", dest)
                except Exception as ex:
                    logger.error("Failed to download cookies from %s: %s", url, ex)
        self.refresh_cookies()
        logger.info("Cookies saved in %s (%s healthy).", self.cookie_dir, len(self.cookies))

    def valid(self, url: str) -> bool:
        return bool(re.match(self.regex, url))

    def invalid(self, url: str) -> bool:
        return bool(re.match(self.iregex, url))

    def _safe_text(self, value, limit: int = 25) -> str:
        text = "" if value is None else str(value)
        return text[:limit]

    async def search(self, query: str, m_id: int, video: bool = False) -> Track | None:
        try:
            _search = VideosSearch(query, limit=1, with_live=False)
            results = await _search.next()
        except Exception as ex:
            logger.warning("YouTube search failed: %s", ex)
            return None
        if results and results.get("result"):
            data = results["result"][0]
            thumbs = data.get("thumbnails") or [{}]
            thumb = (thumbs[-1] or {}).get("url") or ""
            duration = data.get("duration") or "0:00"
            return Track(
                id=data.get("id"),
                channel_name=self._safe_text((data.get("channel") or {}).get("name"), 40),
                duration=duration,
                duration_sec=utils.to_seconds(duration),
                message_id=m_id,
                title=self._safe_text(data.get("title"), 64),
                thumbnail=thumb.split("?")[0] if thumb else None,
                url=data.get("link"),
                view_count=((data.get("viewCount") or {}).get("short")) or "",
                video=video,
            )
        return None

    async def playlist(self, limit: int, user: str, url: str, video: bool) -> list[Track]:
        tracks = []
        try:
            plist = await Playlist.get(url)
            for data in (plist.get("videos") or [])[:limit]:
                thumbs = data.get("thumbnails") or [{}]
                thumb = (thumbs[-1] or {}).get("url") or ""
                duration = data.get("duration") or "0:00"
                link = data.get("link") or ""
                track = Track(
                    id=data.get("id"),
                    channel_name=self._safe_text((data.get("channel") or {}).get("name"), 40),
                    duration=duration,
                    duration_sec=utils.to_seconds(duration),
                    title=self._safe_text(data.get("title"), 64),
                    thumbnail=thumb.split("?")[0] if thumb else None,
                    url=link.split("&list=")[0],
                    user=user,
                    view_count="",
                    video=video,
                )
                if track.id:
                    tracks.append(track)
        except Exception as ex:
            logger.warning("Playlist fetch failed: %s", ex)
        return tracks

    def _allowed_exts(self, video: bool) -> set[str]:
        return self.video_exts if video else self.audio_exts

    def _existing_file(self, video_id: str, video: bool) -> str | None:
        preferred = Path(f"downloads/{video_id}.{'mp4' if video else 'webm'}")
        if preferred.exists() and preferred.stat().st_size > 0:
            diskcache.touch(str(preferred))
            return str(preferred)
        folder = Path("downloads")
        if not folder.exists():
            return None
        allowed = self._allowed_exts(video)
        matches = sorted(
            [
                p
                for p in folder.glob(f"{video_id}.*")
                if p.is_file() and p.stat().st_size > 0 and p.suffix.lower() in allowed
            ],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if matches:
            diskcache.touch(str(matches[0]))
            return str(matches[0])
        return None

    def _base_opts(self, cookie: str | None, capture: CaptureLogger, client: str | None) -> dict:
        opts = {
            "outtmpl": "downloads/%(id)s.%(ext)s",
            "quiet": True,
            "noplaylist": True,
            "geo_bypass": True,
            "no_warnings": False,
            "overwrites": False,
            "logger": capture,
            "cookiefile": cookie,
            "remote_components": ["ejs:github"],
            "concurrent_fragment_downloads": config.CONCURRENT_FRAGMENTS,
            "retries": 3,
            "fragment_retries": 3,
            "nocheckcertificate": False,
        }
        if config.PROXY:
            opts["proxy"] = config.PROXY
        if client and client != "default":
            opts["extractor_args"] = {"youtube": {"player_client": [client]}}
        if config.USE_ARIA2 and shutil.which("aria2c"):
            opts["external_downloader"] = "aria2c"
            opts["external_downloader_args"] = ["-x", "8", "-s", "8", "-k", "1M"]
        return opts

    def _format_chain(self, video: bool) -> list[str]:
        if video:
            return [
                "(bestvideo[height<=?720][width<=?1280][ext=mp4])+(bestaudio)",
                "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
                "best",
            ]
        return [
            "bestaudio[ext=webm][acodec=opus]/bestaudio[acodec=opus]",
            "bestaudio/best",
        ]

    async def download(self, video_id: str, video: bool = False) -> str | None:
        if not video_id:
            return None
        existing = self._existing_file(video_id, video)
        if existing:
            return existing

        async with self._lock_for(f"{video_id}:{'v' if video else 'a'}"):
            existing = self._existing_file(video_id, video)
            if existing:
                return existing

            url = self.base + video_id
            clients = config.YTDLP_PLAYER_CLIENTS or ["default"]
            last_error = None

            for client in clients:
                cookie = self.get_cookies()
                for fmt in self._format_chain(video):
                    capture = CaptureLogger()
                    opts = self._base_opts(cookie, capture, client)
                    opts["format"] = fmt
                    if video:
                        opts["merge_output_format"] = "mp4"

                    def _download(ydl_opts=opts):
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])

                    try:
                        await asyncio.wait_for(
                            asyncio.to_thread(_download),
                            timeout=600,
                        )
                    except Exception as ex:
                        last_error = ex
                        logger.warning(
                            "Download failed id=%s client=%s format=%s error=%s",
                            video_id,
                            client,
                            fmt,
                            ex,
                        )
                        if cookie and ("Sign in to confirm" in str(ex) or "cookies" in str(ex).lower()):
                            self.mark_cookie_bad(cookie)
                        continue

                    found = self._existing_file(video_id, video)
                    if found:
                        return found
                    last_error = RuntimeError("yt-dlp finished without an output file")

            if last_error:
                logger.error("All download fallbacks failed for %s: %s", video_id, last_error)
            return None
