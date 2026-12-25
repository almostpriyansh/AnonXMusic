# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio
import os
from pathlib import Path

import aiohttp
from PIL import (Image, ImageDraw, ImageEnhance,
                 ImageFilter, ImageFont, ImageOps)

from anony import config
from anony.helpers import Track

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except Exception:  # pragma: no cover - optional at runtime if deps missing
    arabic_reshaper = None
    get_display = None


_FONT_CANDIDATES = {
    "arabic": [
        "anony/helpers/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    ],
    "indic": [
        "anony/helpers/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Regular.ttf",
    ],
}


def _has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" or "\u0750" <= ch <= "\u077F" for ch in text)


def _has_indic(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in text)


def _shape(text: str) -> str:
    if not text:
        return ""
    if _has_arabic(text) and arabic_reshaper and get_display:
        try:
            return get_display(arabic_reshaper.reshape(text))
        except Exception:
            return text
    return text


def _load_font(paths: list[str], size: int, fallback: ImageFont.FreeTypeFont):
    for path in paths:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return fallback


class Thumbnail:
    def __init__(self):
        self.rect = (914, 514)
        self.fill = (255, 255, 255)
        self.mask = Image.new("L", self.rect, 0)
        self.font1 = ImageFont.truetype("anony/helpers/Raleway-Bold.ttf", 30)
        self.font2 = ImageFont.truetype("anony/helpers/Inter-Light.ttf", 30)
        self.font_ar = _load_font(_FONT_CANDIDATES["arabic"], 30, self.font1)
        self.font_hi = _load_font(_FONT_CANDIDATES["indic"], 30, self.font1)
        self.session: aiohttp.ClientSession | None = None

    def font_for(self, text: str, bold: bool = True):
        if _has_arabic(text):
            return self.font_ar
        if _has_indic(text):
            return self.font_hi
        return self.font1 if bold else self.font2

    async def start(self) -> None:
        timeout = aiohttp.ClientTimeout(total=20, connect=10)
        self.session = aiohttp.ClientSession(timeout=timeout)

    async def close(self) -> None:
        if self.session:
            await self.session.close()

    async def save_thumb(self, output_path: str, url: str) -> str:
        if not url:
            raise ValueError("missing thumbnail url")
        async with self.session.get(url) as resp:
            resp.raise_for_status()
            data = await resp.read()
        await asyncio.to_thread(Path(output_path).write_bytes, data)
        return output_path

    def _render(self, song: Track, temp: str, output: str, size=(1280, 720)) -> str:
        thumb = Image.open(temp).convert("RGBA").resize(
            size, Image.Resampling.LANCZOS,
        )
        blur = thumb.filter(ImageFilter.GaussianBlur(25))
        image = ImageEnhance.Brightness(blur).enhance(.40)

        _rect = ImageOps.fit(
            thumb, self.rect,
            method=Image.Resampling.LANCZOS, centering=(0.5, 0.5),
        )
        ImageDraw.Draw(self.mask).rounded_rectangle(
            (0, 0, self.rect[0], self.rect[1]),
            radius=15,
            fill=255,
        )
        _rect.putalpha(self.mask)
        image.paste(_rect, (183, 30), _rect)

        channel = _shape(str(song.channel_name or "")[:25])
        views = str(song.view_count or "")
        title = _shape(str(song.title or "")[:50])
        duration = str(song.duration or "0:00")

        draw = ImageDraw.Draw(image)
        draw.text(
            xy=(50, 560),
            text=f"{channel} | {views}",
            font=self.font_for(channel, bold=False), fill=self.fill,
        )
        draw.text((50, 600), title, font=self.font_for(title), fill=self.fill)
        draw.text((40, 650), "0:01", font=self.font1, fill=self.fill)
        draw.line([(140, 670), (1160, 670)], fill=self.fill, width=5, joint="curve")
        draw.text((1185, 650), duration, font=self.font1, fill=self.fill)

        image.save(output)
        try:
            os.remove(temp)
        except Exception:
            pass
        return output

    async def generate(self, song: Track, size=(1280, 720)) -> str:
        try:
            temp = f"cache/temp_{song.id}.jpg"
            output = f"cache/{song.id}.png"
            if os.path.exists(output):
                return output

            await self.save_thumb(temp, song.thumbnail)
            return await asyncio.to_thread(self._render, song, temp, output, size)
        except Exception:
            return config.DEFAULT_THUMB
