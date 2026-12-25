from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pyrogram import errors

from anony.plugins import all_modules
from anony.plugins import join_request


def _request(*, user=None, title="Music Club"):
    approve = AsyncMock()
    decline = AsyncMock()
    req = SimpleNamespace(
        from_user=user,
        chat=SimpleNamespace(id=-100123, title=title),
        approve=approve,
        decline=decline,
    )
    return req


def _user(*, user_id=42, first_name="Ada", username="ada", is_bot=False):
    return SimpleNamespace(
        id=user_id,
        first_name=first_name,
        username=username,
        is_bot=is_bot,
    )


def test_join_request_plugin_is_auto_discovered():
    assert "join_request" in all_modules


@pytest.mark.asyncio
async def test_join_request_sends_escaped_dm_without_approving(monkeypatch):
    send_message = AsyncMock()
    monkeypatch.setattr(join_request.app, "send_message", send_message)

    req = _request(
        user=_user(first_name="A<b>"),
        title="Beats & <Bass>",
    )
    await join_request.welcome_join_request(None, req)

    send_message.assert_awaited_once()
    args, kwargs = send_message.await_args
    assert args[0] == 42
    text = args[1]
    assert "A&lt;b&gt;" in text
    assert "<b>Beats &amp; &lt;Bass&gt;</b>" in text
    assert "A<b>" not in text
    assert "reply_markup" not in kwargs
    req.approve.assert_not_called()
    req.decline.assert_not_called()


@pytest.mark.asyncio
async def test_join_request_ignores_bot_and_missing_user(monkeypatch):
    send_message = AsyncMock()
    monkeypatch.setattr(join_request.app, "send_message", send_message)

    await join_request.welcome_join_request(None, _request(user=None))
    await join_request.welcome_join_request(
        None, _request(user=_user(is_bot=True))
    )

    send_message.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [errors.UserIsBlocked(), errors.PeerIdInvalid()],
)
async def test_join_request_ignores_unreachable_users(monkeypatch, exc):
    send_message = AsyncMock(side_effect=exc)
    monkeypatch.setattr(join_request.app, "send_message", send_message)

    await join_request.welcome_join_request(None, _request(user=_user()))

    send_message.assert_awaited_once()
