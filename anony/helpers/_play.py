# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio

from pyrogram import enums, errors, types

from anony import app, config, db, logger, queue, yt
from anony.core.platforms import platforms
from anony.helpers import utils


def _flag(command: list[str], flag: str) -> bool:
    return any(part == flag for part in command[1:])


def checkUB(play):
    async def wrapper(_, m: types.Message):
        if not m.from_user:
            return await m.reply_text(m.lang["play_user_invalid"])

        chat_id = m.chat.id
        target_id = getattr(m, "play_chat_id", None) or chat_id
        if m.chat.type != enums.ChatType.SUPERGROUP:
            await m.reply_text(m.lang["play_chat_invalid"])
            return await app.leave_chat(chat_id)

        needs_query = m.command[0] not in {
            "favorites", "myfav", "playplist", "playlistplay"
        }
        if needs_query and not m.reply_to_message and (
            len(m.command) < 2 or (len(m.command) == 2 and m.command[1] in {"-f", "-v"})
        ):
            return await m.reply_text(m.lang["play_usage"])

        if len(queue.get_queue(target_id)) >= config.QUEUE_LIMIT:
            return await m.reply_text(m.lang["play_queue_full"].format(config.QUEUE_LIMIT))

        force = m.command[0].endswith("force") or _flag(m.command, "-f")
        video = (
            (m.command[0][0] == "v" or m.command[0].startswith("cv") or _flag(m.command, "-v"))
            and config.VIDEO_PLAY
        )
        url = utils.get_url(m)
        if url and yt.invalid(url):
            return await m.reply_text(m.lang["play_not_found"].format(config.SUPPORT_CHAT))

        stream = False
        if url and not yt.valid(url) and not platforms.matches(url):
            if not utils.is_safe_stream_url(url):
                return await m.reply_text(m.lang["play_not_found"].format(config.SUPPORT_CHAT))
            stream = True

        play_mode = await db.get_play_mode(chat_id)
        if play_mode or force:
            adminlist = await db.get_admins(chat_id)
            if (
                m.from_user.id not in adminlist
                and not await db.is_auth(chat_id, m.from_user.id)
                and not m.from_user.id in app.sudoers
            ):
                return await m.reply_text(m.lang["play_admin"])

        if target_id not in db.active_calls:
            client = await db.get_client(target_id)
            if client is None:
                return await m.reply_text(m.lang["play_invite_error"].format("NoAssistant"))
            try:
                member = await app.get_chat_member(target_id, client.id)
                if member.status in [
                    enums.ChatMemberStatus.BANNED,
                    enums.ChatMemberStatus.RESTRICTED,
                ]:
                    try:
                        await app.unban_chat_member(
                            chat_id=target_id, user_id=client.id
                        )
                    except Exception:
                        return await m.reply_text(
                            m.lang["play_banned"].format(
                                app.name,
                                client.id,
                                client.mention,
                                f"@{client.username}" if client.username else None,
                            )
                        )
            except errors.ChatAdminRequired:
                return await m.reply_text(m.lang["admin_required"])
            except errors.UserNotParticipant:
                invite_link = None
                try:
                    chat = await app.get_chat(target_id)
                    invite_link = chat.username or chat.invite_link
                    if not invite_link:
                        invite_link = await app.export_chat_invite_link(target_id)
                except errors.ChatAdminRequired:
                    return await m.reply_text(m.lang["admin_required"])
                except Exception as ex:
                    return await m.reply_text(
                        m.lang["play_invite_error"].format(type(ex).__name__)
                    )

                umm = await m.reply_text(m.lang["play_invite"].format(app.name))
                await asyncio.sleep(2)
                try:
                    await client.join_chat(invite_link)
                except errors.UserAlreadyParticipant:
                    pass
                except errors.InviteRequestSent:
                    await asyncio.sleep(2)
                    try:
                        await app.approve_chat_join_request(target_id, client.id)
                    except errors.HideRequesterMissing:
                        pass
                    except Exception as ex:
                        return await umm.edit_text(
                            m.lang["play_invite_error"].format(type(ex).__name__)
                        )
                except Exception as ex:
                    logger.error(f"Error joining chat - {target_id}: {ex}")
                    return await umm.edit_text(
                        m.lang["play_invite_error"].format(type(ex).__name__)
                    )

                await umm.delete()

        if await db.get_cmd_delete(chat_id):
            try:
                await m.delete()
            except Exception:
                pass

        return await play(_, m, force, stream, video, url)

    return wrapper
