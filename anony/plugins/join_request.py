# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio
import html

from pyrogram import errors, types

from anony import app, logger

_FLOOD_WAIT_RETRY_LIMIT = 60
_UNREACHABLE = (
    errors.UserIsBlocked,
    errors.PeerIdInvalid,
    errors.InputUserDeactivated,
)


def _welcome_text(user: types.User, chat: types.Chat | None) -> str:
    name = html.escape(user.first_name or user.username or "there")
    chat_title = html.escape((chat.title if chat else None) or "the group")
    return (
        f"Hey {name}! Thanks for requesting to join <b>{chat_title}</b>. "
        "Your join request has been received — an admin will review it shortly."
    )


async def _send_welcome(user_id: int, text: str) -> None:
    await app.send_message(user_id, text)


@app.on_chat_join_request()
async def welcome_join_request(_, req: types.ChatJoinRequest):
    user = req.from_user
    if user is None or user.is_bot:
        return

    text = _welcome_text(user, req.chat)
    try:
        await _send_welcome(user.id, text)
    except errors.FloodWait as e:
        wait_for = e.value if isinstance(e.value, int) else None
        if wait_for is None or wait_for > _FLOOD_WAIT_RETRY_LIMIT:
            logger.debug(
                "Skipping join-request DM for %s due to FloodWait of %ss",
                user.id,
                e.value,
            )
            return
        await asyncio.sleep(wait_for)
        try:
            await _send_welcome(user.id, text)
        except _UNREACHABLE:
            return
        except Exception as ex:
            logger.warning(
                "Failed to DM join requester %s after FloodWait: %s",
                user.id,
                ex,
            )
    except _UNREACHABLE:
        return
    except Exception as ex:
        logger.warning("Failed to DM join requester %s: %s", user.id, ex)
