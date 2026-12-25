import asyncio
import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pytgcalls.ffmpeg import _get_stream_params

from anony.core.calls import TgCall, build_ffmpeg_parameters
from anony.core.youtube import YouTube
from anony.helpers._dataclass import Track
from anony.helpers._play import checkUB
from anony.helpers._queue import Queue
from anony.helpers._utilities import Utilities
from anony.plugins.play import should_queue_track
from anony.plugins.queue import format_queue_title
from anony.plugins.seek import clamp_seek_start


LANG = {
    "error_no_file": "missing {0}",
    "error_no_audio": "no audio",
    "error_no_call": "no call",
    "error_tg_server": "tg",
    "error_rtmp": "rtmp",
    "play_media": "{0} {1} {2} {3}",
    "play_next": "next",
    "play_again": "again",
}


class DummyMessage:
    def __init__(self, msg_id: int = 1):
        self.id = msg_id

    async def edit_text(self, *args, **kwargs):
        return self

    async def edit_media(self, *args, **kwargs):
        return self


class FailingClient:
    async def play(self, **kwargs):
        raise FileNotFoundError("missing media")

    async def leave_call(self, *args, **kwargs):
        return None

    async def change_volume_call(self, *args, **kwargs):
        return None


def test_speed_ffmpeg_args_are_parsed_by_pytgcalls():
    params = build_ffmpeg_parameters(speed=1.25)
    assert params == "--audio ---mid -af atempo=1.25"
    parsed = _get_stream_params(params)
    assert parsed["audio"]["mid"] == ["-af", "atempo=1.25"]
    assert parsed["video"]["mid"] == []

    seek_params = build_ffmpeg_parameters(seek_time=12, remote=True, speed=1.5)
    parsed_seek = _get_stream_params(seek_params)
    assert parsed_seek["audio"]["start"][:2] == ["-ss", "12"]
    assert parsed_seek["audio"]["mid"] == ["-af", "atempo=1.50"]


def test_legacy_audio_prefix_is_not_used():
    parsed = _get_stream_params("audio:-af atempo=1.25")
    assert parsed["audio"]["mid"] == []
    assert "audio:-af" in parsed["audio"]["start"]


@pytest.mark.asyncio
async def test_play_next_does_not_deadlock_when_play_media_fails(monkeypatch):
    import anony.core.calls as calls_mod

    chat_id = -100123
    call = TgCall()
    calls_mod.queue.queues.pop(chat_id, None)
    calls_mod.queue.add(
        chat_id,
        Track(id="cur", title="Current", file_path="downloads/cur.webm", video=False),
    )
    calls_mod.queue.add(
        chat_id,
        Track(id="bad", title="Broken", file_path="downloads/missing.webm", video=False),
    )

    monkeypatch.setattr(calls_mod.config, "THUMB_GEN", False)
    monkeypatch.setattr(calls_mod.db, "get_loop", AsyncMock(return_value=0))
    monkeypatch.setattr(calls_mod.db, "get_setting", AsyncMock(return_value=None))
    monkeypatch.setattr(calls_mod.db, "get_assistant", AsyncMock(return_value=FailingClient()))
    monkeypatch.setattr(calls_mod.db, "get_call", AsyncMock(return_value=True))
    monkeypatch.setattr(calls_mod.db, "add_call", AsyncMock())
    monkeypatch.setattr(calls_mod.db, "remove_call", AsyncMock())
    monkeypatch.setattr(calls_mod.db, "set_loop", AsyncMock())
    monkeypatch.setattr(calls_mod.lang, "get_lang", AsyncMock(return_value=LANG))
    monkeypatch.setattr(calls_mod.app, "send_message", AsyncMock(return_value=DummyMessage(7)))
    monkeypatch.setattr(calls_mod.app, "delete_messages", AsyncMock())
    monkeypatch.setattr(calls_mod.yt, "download", AsyncMock(return_value=None))
    monkeypatch.setattr(calls_mod.diskcache, "mark_playing", lambda path: None)
    monkeypatch.setattr(calls_mod.diskcache, "unmark_playing", lambda path: None)

    await asyncio.wait_for(call.play_next(chat_id), timeout=2)
    assert calls_mod.queue.get_current(chat_id) is None


def test_checkub_wrapper_accepts_client_and_message_only():
    async def inner(_, m, force=False, stream=False, video=False, url=None):
        return "ok"

    wrapped = checkUB(inner)
    params = list(inspect.signature(wrapped).parameters)
    assert params == ["_", "m"]


@pytest.mark.asyncio
async def test_cplay_calls_play_handler_with_two_arguments(monkeypatch):
    import anony.plugins.channelplay as channelplay

    seen = {}

    async def fake_play(client, message):
        seen["client"] = client
        seen["message"] = message
        seen["chat_id"] = message.play_chat_id

    monkeypatch.setattr(channelplay, "play_hndlr", fake_play)
    monkeypatch.setattr(channelplay.db, "get_setting", AsyncMock(return_value=-100555))

    message = SimpleNamespace(
        chat=SimpleNamespace(id=-100111),
        lang={"cplay_missing": "missing"},
        reply_text=AsyncMock(),
    )
    handler = inspect.unwrap(channelplay._cplay)
    await handler(None, message)
    assert seen["chat_id"] == -100555
    assert seen["message"] is message


@pytest.mark.asyncio
async def test_checkub_wrapper_rejects_six_positional_args():
    async def inner(_, m, force=False, stream=False, video=False, url=None):
        return "ok"

    wrapped = checkUB(inner)
    with pytest.raises(TypeError):
        await wrapped(None, SimpleNamespace(), False, False, False, None)


def test_persist_restore_starts_head_when_no_active_call():
    restored = Queue()
    restored.restore(
        42,
        [
            Track(id="head", title="Head", duration="1:00", duration_sec=60),
            Track(id="next", title="Next", duration="1:00", duration_sec=60),
        ],
    )
    position = restored.add(42, Track(id="new", title="New", duration="1:00", duration_sec=60))
    assert position != 0
    assert should_queue_track(force=False, has_active_call=False) is False
    assert should_queue_track(force=False, has_active_call=True) is True
    assert restored.get_current(42).id == "head"


def test_title_none_guard_and_html_escape():
    utils = Utilities()
    assert utils.escape_html(None) == "Unknown"
    assert format_queue_title(SimpleNamespace(title=None)) == "Unknown"
    escaped = format_queue_title(SimpleNamespace(title='A <b>hit</b> & "more"'))
    assert "<b>" not in escaped
    assert "&lt;b&gt;hit&lt;/b&gt;" in escaped
    assert "&amp;" in escaped
    assert "&quot;more&quot;" in escaped


def test_seek_rejects_short_duration_and_clamps_negative_offsets():
    assert clamp_seek_start(5, 1) is None
    assert clamp_seek_start(4, 20) is None
    assert clamp_seek_start(0, 10) is None
    assert clamp_seek_start(60, -12) == 1
    assert clamp_seek_start(60, 58) == 55
    assert clamp_seek_start(8, 7) == 3


def test_audio_video_cache_do_not_collide(tmp_path, monkeypatch):
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    (downloads / "abc123.webm").write_bytes(b"audio")
    (downloads / "abc123.mp4").write_bytes(b"video")
    monkeypatch.chdir(tmp_path)

    yt = YouTube()
    audio = yt._existing_file("abc123", video=False)
    video = yt._existing_file("abc123", video=True)
    assert audio.endswith("abc123.webm")
    assert video.endswith("abc123.mp4")

    (downloads / "abc123.mp4").unlink()
    assert yt._existing_file("abc123", video=True) is None
    assert yt._existing_file("abc123", video=False).endswith("abc123.webm")


def test_stream_url_requires_media_extension():
    utils = Utilities()
    assert utils.is_stream_url("https://1.1.1.1/live.m3u8") is True
    assert utils.is_stream_url("https://1.1.1.1/page.html") is False
    assert utils.is_safe_stream_url("https://1.1.1.1/page.html") is True


def test_video_chat_started_does_not_clear_queue():
    from anony.plugins import misc

    source = inspect.getsource(misc)
    assert "filters.video_chat_started" not in source
    assert "filters.video_chat_ended" in source
