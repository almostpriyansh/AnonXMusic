# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio

from ntgcalls import (ConnectionNotFound, TelegramServerError,
                      RTMPStreamingUnsupported, ConnectionError,
                      TransportParseException)
from pyrogram.errors import (ChatSendMediaForbidden, ChatSendPhotosForbidden,
                             MessageIdInvalid)
from pyrogram.types import InputMediaPhoto, Message
from pytgcalls import PyTgCalls, exceptions, types
from pytgcalls.pytgcalls_session import PyTgCallsSession

from anony import (app, config, db, lang, logger,
                   queue, thumb, userbot, yt)
from anony.helpers import Media, Track, buttons, diskcache, utils


AUDIO_MAP = {
    "studio": types.AudioQuality.STUDIO,
    "high": types.AudioQuality.HIGH,
    "medium": types.AudioQuality.MEDIUM,
    "low": types.AudioQuality.LOW,
}
VIDEO_MAP = {
    "360": types.VideoQuality.SD_360p,
    "480": types.VideoQuality.SD_480p,
    "720": types.VideoQuality.HD_720p,
    "1080": types.VideoQuality.FHD_1080p,
}


def _atempo_chain(speed: float) -> str:
    speed = max(0.5, min(float(speed or 1.0), 2.0))
    if abs(speed - 1.0) < 0.01:
        return ""
    return f"atempo={speed:.2f}"


def build_ffmpeg_parameters(
    seek_time: int = 0,
    remote: bool = False,
    speed: float = 1.0,
) -> str | None:
    """Build py-tgcalls 3.0.1 ffmpeg_parameters.

    py-tgcalls splits on `--audio` / `--video` (`part[2:]`) and `---start` /
    `---mid` / `---end` (`part[3:]`). Filters such as `-af atempo=` must land
    in the audio mid section, after `-i`.
    """
    parts: list[str] = []
    if seek_time and seek_time > 1:
        parts.append(f"-ss {int(seek_time)}")
    if remote:
        parts.append("-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5")
    tempo = _atempo_chain(speed)
    if tempo:
        parts.append(f"--audio ---mid -af {tempo}")
    return " ".join(parts) if parts else None


class TgCall(PyTgCalls):
    def __init__(self):
        self.clients = []
        self._locks: dict[int, asyncio.Lock] = {}
        self._prefetching: set[int] = set()

    def lock_for(self, chat_id: int) -> asyncio.Lock:
        lock = self._locks.get(chat_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[chat_id] = lock
        return lock

    async def pause(self, chat_id: int) -> bool:
        async with self.lock_for(chat_id):
            return await self._pause_locked(chat_id)

    async def _pause_locked(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=True)
        try:
            return await client.pause(chat_id)
        except (ConnectionNotFound, exceptions.NotInCallError):
            await self._stop_locked(chat_id)
            return False

    async def resume(self, chat_id: int) -> bool:
        async with self.lock_for(chat_id):
            return await self._resume_locked(chat_id)

    async def _resume_locked(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=False)
        try:
            return await client.resume(chat_id)
        except (ConnectionNotFound, exceptions.NotInCallError):
            await self._stop_locked(chat_id)
            return False

    async def change_volume(self, chat_id: int, volume: int) -> None:
        client = await db.get_assistant(chat_id)
        volume = max(1, min(int(volume), 200))
        await db.set_setting(chat_id, "volume", volume)
        await client.change_volume_call(chat_id, volume)

    async def stop(self, chat_id: int) -> None:
        async with self.lock_for(chat_id):
            await self._stop_locked(chat_id)

    async def _stop_locked(self, chat_id: int) -> None:
        current = queue.get_current(chat_id)
        if current and current.file_path:
            diskcache.unmark_playing(current.file_path)
        try:
            client = await db.get_assistant(chat_id)
        except Exception:
            client = None
        queue.clear(chat_id)
        await db.remove_call(chat_id)
        await db.set_loop(chat_id, 0)

        if client:
            try:
                await client.leave_call(chat_id, close=False)
            except Exception:
                pass

    async def _stream_for(self, chat_id: int, media: Media | Track, seek_time: int = 0):
        audio_name = str(await db.get_setting(chat_id, "audio_quality") or config.AUDIO_QUALITY).lower()
        video_name = str(await db.get_setting(chat_id, "video_quality") or config.VIDEO_QUALITY)
        speed = float(await db.get_setting(chat_id, "speed") or 1.0)
        audio_q = AUDIO_MAP.get(audio_name, types.AudioQuality.HIGH)
        video_q = VIDEO_MAP.get(str(video_name), types.VideoQuality.SD_480p)

        path = str(media.file_path or "")
        remote = path.startswith("http://") or path.startswith("https://")
        ffmpeg_parameters = build_ffmpeg_parameters(seek_time, remote, speed)

        return types.MediaStream(
            media_path=media.file_path,
            audio_parameters=audio_q,
            video_parameters=video_q,
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=(
                types.MediaStream.Flags.AUTO_DETECT
                if media.video
                else types.MediaStream.Flags.IGNORE
            ),
            ffmpeg_parameters=ffmpeg_parameters,
        )

    async def play_media(
        self,
        chat_id: int,
        message: Message,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        async with self.lock_for(chat_id):
            await self._play_media_locked(chat_id, message, media, seek_time)

    async def _play_media_locked(
        self,
        chat_id: int,
        message: Message,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        client = await db.get_assistant(chat_id)
        _lang = await lang.get_lang(chat_id)
        _thumb = (
            await thumb.generate(media)
            if isinstance(media, Track)
            else config.DEFAULT_THUMB
        ) if config.THUMB_GEN else None

        if not media.file_path:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            return await self._play_next_locked(chat_id)

        diskcache.mark_playing(media.file_path)
        stream = await self._stream_for(chat_id, media, seek_time)
        try:
            await client.play(
                chat_id=chat_id,
                stream=stream,
                config=types.GroupCallConfig(auto_start=False),
            )
            volume = int(await db.get_setting(chat_id, "volume") or 100)
            if volume != 100:
                try:
                    await client.change_volume_call(chat_id, volume)
                except Exception:
                    pass
            if not seek_time:
                media.time = 1
                await db.add_call(chat_id)
                text = _lang["play_media"].format(
                    utils.escape_html(media.url, fallback=""),
                    utils.escape_html(media.title),
                    utils.escape_html(media.duration, fallback="0:00"),
                    media.user or "",
                )
                keyboard = buttons.controls(chat_id)
                try:
                    if _thumb:
                        await message.edit_media(
                            media=InputMediaPhoto(
                                media=_thumb,
                                caption=text,
                            ),
                            reply_markup=keyboard,
                        )
                    else:
                        await message.edit_text(text, reply_markup=keyboard)
                except (ChatSendMediaForbidden, ChatSendPhotosForbidden, MessageIdInvalid):
                    if _thumb:
                        sent = await app.send_photo(
                            chat_id=chat_id,
                            photo=_thumb,
                            caption=text,
                            reply_markup=keyboard,
                        )
                    else:
                        sent = await app.send_message(
                            chat_id=chat_id,
                            text=text,
                            reply_markup=keyboard,
                        )
                    media.message_id = sent.id
            else:
                media.time = seek_time
        except FileNotFoundError:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            await self._play_next_locked(chat_id)
        except exceptions.NoActiveGroupCall:
            await self._stop_locked(chat_id)
            await message.edit_text(_lang["error_no_call"])
        except exceptions.NoAudioSourceFound:
            await message.edit_text(_lang["error_no_audio"])
            await self._play_next_locked(chat_id)
        except getattr(exceptions, "NoVideoSourceFound", tuple()):
            await message.edit_text(_lang["error_no_audio"])
            await self._play_next_locked(chat_id)
        except (ConnectionError, ConnectionNotFound, TelegramServerError,
                TransportParseException, TimeoutError):
            await self._stop_locked(chat_id)
            await message.edit_text(_lang["error_tg_server"])
        except RTMPStreamingUnsupported:
            await self._stop_locked(chat_id)
            await message.edit_text(_lang["error_rtmp"])
        except Exception as ex:
            logger.exception("play_media failed in %s: %s", chat_id, ex)
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            await self._play_next_locked(chat_id)

    async def replay(self, chat_id: int) -> None:
        async with self.lock_for(chat_id):
            await self._replay_locked(chat_id)

    async def _replay_locked(self, chat_id: int) -> None:
        if not await db.get_call(chat_id):
            return

        media = queue.get_current(chat_id)
        if not media:
            return await self._stop_locked(chat_id)
        _lang = await lang.get_lang(chat_id)
        old_id = media.message_id
        msg = await app.send_message(chat_id=chat_id, text=_lang["play_again"])
        media.message_id = msg.id
        if old_id and await db.get_setting(chat_id, "clean_mode"):
            try:
                await app.delete_messages(chat_id, old_id)
            except Exception:
                pass
        await self._play_media_locked(chat_id, msg, media)

    async def prefetch(self, chat_id: int) -> None:
        if chat_id in self._prefetching:
            return
        nxt = queue.get_next(chat_id, check=True)
        if not nxt or nxt.file_path or not nxt.id:
            return
        self._prefetching.add(chat_id)
        try:
            path = await yt.download(nxt.id, video=nxt.video)
            if path and queue.get_next(chat_id, check=True) is nxt:
                nxt.file_path = path
        except Exception as ex:
            logger.warning("Prefetch failed for %s: %s", chat_id, ex)
        finally:
            self._prefetching.discard(chat_id)

    async def play_next(self, chat_id: int, depth: int = 0) -> None:
        async with self.lock_for(chat_id):
            await self._play_next_locked(chat_id, depth)

    async def _play_next_locked(self, chat_id: int, depth: int = 0) -> None:
        if depth > 8:
            return await self._stop_locked(chat_id)

        if loop := await db.get_loop(chat_id):
            await db.set_loop(chat_id, loop - 1)
            return await self._replay_locked(chat_id)

        current = queue.get_current(chat_id)
        if current:
            if current.file_path:
                diskcache.unmark_playing(current.file_path)
            if current.message_id:
                try:
                    await app.delete_messages(
                        chat_id=chat_id,
                        message_ids=current.message_id,
                        revoke=True,
                    )
                except Exception:
                    pass
                current.message_id = 0

        media = queue.get_next(chat_id)
        if not media:
            if await db.get_setting(chat_id, "autoplay") and current:
                related = await yt.search(
                    f"{current.title or ''} audio", 0, video=bool(current.video)
                )
                if related and related.id != getattr(current, "id", None):
                    related.user = current.user
                    queue.add(chat_id, related)
                    media = related
            if not media:
                return await self._stop_locked(chat_id)

        _lang = await lang.get_lang(chat_id)
        msg = await app.send_message(chat_id=chat_id, text=_lang["play_next"])
        if not media.file_path:
            media.file_path = await yt.download(media.id, video=media.video)
            if not media.file_path:
                try:
                    await msg.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
                except Exception:
                    pass
                return await self._play_next_locked(chat_id, depth + 1)

        media.message_id = msg.id
        await self._play_media_locked(chat_id, msg, media)
        asyncio.create_task(self.prefetch(chat_id))

    async def ping(self) -> float:
        if not self.clients:
            return 0.0
        pings = [getattr(client, "ping", 0) or 0 for client in self.clients]
        return round(sum(pings) / len(pings), 2)

    async def decorators(self, client: PyTgCalls) -> None:
        @client.on_update()
        async def update_handler(_, update: types.Update) -> None:
            if isinstance(update, types.StreamEnded):
                if update.stream_type == types.StreamEnded.Type.AUDIO:
                    await self.play_next(update.chat_id)
            elif isinstance(update, types.ChatUpdate):
                if update.status in [
                    types.ChatUpdate.Status.KICKED,
                    types.ChatUpdate.Status.LEFT_GROUP,
                    types.ChatUpdate.Status.CLOSED_VOICE_CHAT,
                ]:
                    await self.stop(update.chat_id)

    async def boot(self) -> None:
        PyTgCallsSession.notice_displayed = True
        for ub in userbot.clients:
            client = PyTgCalls(ub)
            await client.start()
            self.clients.append(client)
            await self.decorators(client)
        logger.info("PyTgCalls client(s) started.")

    async def exit(self) -> None:
        for chat_id in list(db.active_calls):
            try:
                await self.stop(chat_id)
            except Exception:
                pass
        logger.info("PyTgCalls calls stopped.")
