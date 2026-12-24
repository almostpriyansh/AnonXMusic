# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from collections import Counter
from time import time

from pymongo import AsyncMongoClient

from anony import config, logger, userbot


class MongoDB:
    def __init__(self):
        """
        Initialize the MongoDB connection.
        """
        self.mongo = AsyncMongoClient(config.MONGO_URL, serverSelectionTimeoutMS=12500)
        self.db = self.mongo.Anon

        self.admin_list = {}
        self.active_calls = {}
        self.admin_play = []
        self.blacklisted = []
        self.cmd_delete = []
        self.loop = {}
        self.notified = []
        self.cache = self.db.cache
        self.logger = False

        self.assistant = {}
        self.assistantdb = self.db.assistant

        self.auth = {}
        self.authdb = self.db.auth

        self.settings = {}
        self.settingsdb = self.db.settings
        self.queuesdb = self.db.queues
        self.favdb = self.db.favorites
        self.playlistdb = self.db.playlists

        self.chats = []
        self.chatsdb = self.db.chats

        self.lang = {}
        self.langdb = self.db.lang

        self.users = []
        self.usersdb = self.db.users

    async def connect(self) -> None:
        """Check if we can connect to the database.

        Raises:
            SystemExit: If the connection to the database fails.
        """
        try:
            start = time()
            await self.mongo.admin.command("ping")
            logger.info(f"Database connection successful. ({time() - start:.2f}s)")
            await self.load_cache()
        except Exception as e:
            raise SystemExit(f"Database connection failed: {type(e).__name__}") from e

    async def close(self) -> None:
        """Close the connection to the database."""
        await self.mongo.close()
        logger.info("Database connection closed.")

    # CACHE
    async def get_call(self, chat_id: int) -> bool:
        return chat_id in self.active_calls

    async def add_call(self, chat_id: int) -> None:
        self.active_calls[chat_id] = 1

    async def remove_call(self, chat_id: int) -> None:
        self.active_calls.pop(chat_id, None)

    async def playing(self, chat_id: int, paused: bool = None) -> bool | None:
        if paused is not None:
            self.active_calls[chat_id] = int(not paused)
        return bool(self.active_calls.get(chat_id, 0))

    async def get_admins(self, chat_id: int, reload: bool = False) -> list[int]:
        from anony.helpers._admins import reload_admins

        if chat_id not in self.admin_list or reload:
            self.admin_list[chat_id] = await reload_admins(chat_id)
        return self.admin_list[chat_id]

    async def get_loop(self, chat_id: int) -> int:
        return self.loop.get(chat_id, 0)

    async def set_loop(self, chat_id: int, count: int) -> None:
        self.loop[chat_id] = count

    # AUTH METHODS
    async def _get_auth(self, chat_id: int) -> set[int]:
        if chat_id not in self.auth:
            doc = await self.authdb.find_one({"_id": chat_id}) or {}
            self.auth[chat_id] = set(doc.get("user_ids", []))
        return self.auth[chat_id]

    async def is_auth(self, chat_id: int, user_id: int) -> bool:
        return user_id in await self._get_auth(chat_id)

    async def add_auth(self, chat_id: int, user_id: int) -> None:
        users = await self._get_auth(chat_id)
        if user_id not in users:
            users.add(user_id)
            await self.authdb.update_one(
                {"_id": chat_id}, {"$addToSet": {"user_ids": user_id}}, upsert=True
            )

    async def rm_auth(self, chat_id: int, user_id: int) -> None:
        users = await self._get_auth(chat_id)
        if user_id in users:
            users.discard(user_id)
            await self.authdb.update_one(
                {"_id": chat_id}, {"$pull": {"user_ids": user_id}}
            )

    # ASSISTANT METHODS
    def _least_loaded_assistant(self) -> int:
        count = max(len(userbot.clients), 1)
        load = Counter(self.assistant.values())
        ranked = sorted(range(1, count + 1), key=lambda n: (load.get(n, 0), n))
        return ranked[0]

    async def set_assistant(self, chat_id: int) -> int:
        num = self._least_loaded_assistant()
        await self.assistantdb.update_one(
            {"_id": chat_id},
            {"$set": {"num": num}},
            upsert=True,
        )
        self.assistant[chat_id] = num
        return num

    async def get_assistant(self, chat_id: int):
        from anony import anon

        if chat_id not in self.assistant:
            doc = await self.assistantdb.find_one({"_id": chat_id})
            num = doc["num"] if doc else None

            if not num or num > len(anon.clients):
                num = await self.set_assistant(chat_id)
            self.assistant[chat_id] = num

        return anon.clients[self.assistant[chat_id] - 1]

    async def get_client(self, chat_id: int):
        if chat_id not in self.assistant:
            await self.get_assistant(chat_id)

        num = self.assistant[chat_id]
        if num > len(userbot.clients):
            num = await self.set_assistant(chat_id)
            self.assistant[chat_id] = num

        client = {1: userbot.one, 2: userbot.two, 3: userbot.three}.get(num)
        if client is None and userbot.clients:
            return userbot.clients[0]
        return client

    # BLACKLIST METHODS
    async def add_blacklist(self, chat_id: int) -> None:
        if str(chat_id).startswith("-"):
            self.blacklisted.append(chat_id)
            return await self.cache.update_one(
                {"_id": "bl_chats"},
                {"$addToSet": {"chat_ids": chat_id}},
                upsert=True,
            )
        await self.cache.update_one(
            {"_id": "bl_users"},
            {"$addToSet": {"user_ids": chat_id}},
            upsert=True,
        )

    async def del_blacklist(self, chat_id: int) -> None:
        if str(chat_id).startswith("-"):
            if chat_id in self.blacklisted:
                self.blacklisted.remove(chat_id)
            return await self.cache.update_one(
                {"_id": "bl_chats"},
                {"$pull": {"chat_ids": chat_id}},
            )
        await self.cache.update_one(
            {"_id": "bl_users"},
            {"$pull": {"user_ids": chat_id}},
        )

    async def get_blacklisted(self, chat: bool = False) -> list[int]:
        if chat:
            if not self.blacklisted:
                doc = await self.cache.find_one({"_id": "bl_chats"})
                self.blacklisted.extend(doc.get("chat_ids", []) if doc else [])
            return self.blacklisted
        doc = await self.cache.find_one({"_id": "bl_users"})
        return doc.get("user_ids", []) if doc else []

    # CHAT METHODS
    async def is_chat(self, chat_id: int) -> bool:
        return chat_id in self.chats

    async def add_chat(self, chat_id: int) -> None:
        if not await self.is_chat(chat_id):
            self.chats.append(chat_id)
            await self.chatsdb.update_one(
                {"_id": chat_id}, {"$setOnInsert": {"_id": chat_id}}, upsert=True
            )

    async def rm_chat(self, chat_id: int) -> None:
        if await self.is_chat(chat_id):
            self.chats.remove(chat_id)
            await self.chatsdb.delete_one({"_id": chat_id})

    async def get_chats(self) -> list:
        if not self.chats:
            self.chats.extend([chat["_id"] async for chat in self.chatsdb.find()])
        return self.chats

    # COMMAND DELETE
    async def get_cmd_delete(self, chat_id: int) -> bool:
        if chat_id not in self.cmd_delete:
            doc = await self.chatsdb.find_one({"_id": chat_id})
            if doc and doc.get("cmd_delete"):
                self.cmd_delete.append(chat_id)
        return chat_id in self.cmd_delete

    async def set_cmd_delete(self, chat_id: int, delete: bool = False) -> None:
        if delete:
            if chat_id not in self.cmd_delete:
                self.cmd_delete.append(chat_id)
        elif chat_id in self.cmd_delete:
            self.cmd_delete.remove(chat_id)
        await self.chatsdb.update_one(
            {"_id": chat_id},
            {"$set": {"cmd_delete": delete}},
            upsert=True,
        )

    # LANGUAGE METHODS
    async def set_lang(self, chat_id: int, lang_code: str):
        await self.langdb.update_one(
            {"_id": chat_id},
            {"$set": {"lang": lang_code}},
            upsert=True,
        )
        self.lang[chat_id] = lang_code

    async def get_lang(self, chat_id: int) -> str:
        if chat_id not in self.lang:
            doc = await self.langdb.find_one({"_id": chat_id})
            code = doc["lang"] if doc and doc.get("lang") else config.LANG_CODE
            self.lang[chat_id] = code or "en"
        return self.lang[chat_id]

    # LOGGER METHODS
    async def is_logger(self) -> bool:
        return self.logger

    async def get_logger(self) -> bool:
        doc = await self.cache.find_one({"_id": "logger"})
        if doc:
            self.logger = doc["status"]
        return self.logger

    async def set_logger(self, status: bool) -> None:
        self.logger = status
        await self.cache.update_one(
            {"_id": "logger"},
            {"$set": {"status": status}},
            upsert=True,
        )

    # PLAY MODE METHODS
    async def get_play_mode(self, chat_id: int) -> bool:
        if chat_id not in self.admin_play:
            doc = await self.chatsdb.find_one({"_id": chat_id})
            if doc and doc.get("admin_play"):
                self.admin_play.append(chat_id)
        return chat_id in self.admin_play

    async def set_play_mode(self, chat_id: int, remove: bool = False) -> None:
        if remove:
            if chat_id in self.admin_play:
                self.admin_play.remove(chat_id)
        elif chat_id not in self.admin_play:
            self.admin_play.append(chat_id)
        await self.chatsdb.update_one(
            {"_id": chat_id},
            {"$set": {"admin_play": not remove}},
            upsert=True,
        )

    # SUDO METHODS
    async def add_sudo(self, user_id: int) -> None:
        await self.cache.update_one(
            {"_id": "sudoers"}, {"$addToSet": {"user_ids": user_id}}, upsert=True
        )

    async def del_sudo(self, user_id: int) -> None:
        await self.cache.update_one(
            {"_id": "sudoers"}, {"$pull": {"user_ids": user_id}}
        )

    async def get_sudoers(self) -> list[int]:
        doc = await self.cache.find_one({"_id": "sudoers"})
        return doc.get("user_ids", []) if doc else []

    # USER METHODS
    async def is_user(self, user_id: int) -> bool:
        return user_id in self.users

    async def add_user(self, user_id: int) -> None:
        if not await self.is_user(user_id):
            self.users.append(user_id)
            await self.usersdb.update_one(
                {"_id": user_id}, {"$setOnInsert": {"_id": user_id}}, upsert=True
            )

    async def rm_user(self, user_id: int) -> None:
        if await self.is_user(user_id):
            self.users.remove(user_id)
            await self.usersdb.delete_one({"_id": user_id})

    async def get_users(self) -> list:
        if not self.users:
            self.users.extend([user["_id"] async for user in self.usersdb.find()])
        return self.users


    async def migrate_coll(self) -> None:
        """Copy legacy documents into the current schema without dropping collections."""
        logger.info("Migrating users and chats from old collections...")

        seen_users = set()
        async for user in self.usersdb.find():
            _id = user.get("_id")
            if isinstance(_id, int):
                seen_users.add(_id)
            elif user.get("user_id") is not None:
                try:
                    seen_users.add(int(user.get("user_id")))
                except (TypeError, ValueError):
                    continue

        async for user in self.db.tgusersdb.find():
            raw = user.get("_id") if isinstance(user.get("_id"), int) else user.get("user_id")
            try:
                user_id = int(raw)
            except (TypeError, ValueError):
                continue
            if user_id not in seen_users:
                await self.usersdb.update_one(
                    {"_id": user_id}, {"$setOnInsert": {"_id": user_id}}, upsert=True
                )
                seen_users.add(user_id)

        async for user in self.usersdb.find({"_id": {"$not": {"$type": "int"}}}):
            raw = user.get("user_id")
            try:
                user_id = int(raw)
            except (TypeError, ValueError):
                continue
            await self.usersdb.update_one(
                {"_id": user_id}, {"$setOnInsert": {"_id": user_id}}, upsert=True
            )

        async for chat in self.chatsdb.find():
            _id = chat.get("_id")
            if isinstance(_id, int):
                continue
            raw = chat.get("chat_id")
            try:
                chat_id = int(raw)
            except (TypeError, ValueError):
                continue
            payload = {k: v for k, v in chat.items() if k != "_id"}
            payload["_id"] = chat_id
            await self.chatsdb.update_one(
                {"_id": chat_id}, {"$setOnInsert": payload}, upsert=True
            )

        await self.cache.update_one(
            {"_id": "migrated"}, {"$set": {"status": True}}, upsert=True
        )
        logger.info("Migration completed successfully.")

    async def _settings(self, chat_id: int) -> dict:
        if chat_id not in self.settings:
            doc = await self.settingsdb.find_one({"_id": chat_id}) or {}
            self.settings[chat_id] = {
                "video_quality": doc.get("video_quality", config.VIDEO_QUALITY),
                "audio_quality": doc.get("audio_quality", config.AUDIO_QUALITY),
                "volume": int(doc.get("volume", 100)),
                "speed": float(doc.get("speed", 1.0)),
                "autoplay": bool(doc.get("autoplay", False)),
                "clean_mode": bool(doc.get("clean_mode", False)),
                "channel_play": doc.get("channel_play"),
            }
        return self.settings[chat_id]

    async def get_setting(self, chat_id: int, key: str):
        data = await self._settings(chat_id)
        return data.get(key)

    async def set_setting(self, chat_id: int, key: str, value) -> None:
        data = await self._settings(chat_id)
        data[key] = value
        await self.settingsdb.update_one(
            {"_id": chat_id}, {"$set": {key: value}}, upsert=True
        )

    async def save_queue(self, chat_id: int, items: list[dict]) -> None:
        if not config.PERSIST_QUEUE:
            return
        await self.queuesdb.update_one(
            {"_id": chat_id}, {"$set": {"items": items}}, upsert=True
        )

    async def load_queue(self, chat_id: int) -> list[dict]:
        if not config.PERSIST_QUEUE:
            return []
        doc = await self.queuesdb.find_one({"_id": chat_id}) or {}
        return doc.get("items") or []

    async def load_all_queues(self) -> dict[int, list[dict]]:
        if not config.PERSIST_QUEUE:
            return {}
        out = {}
        async for doc in self.queuesdb.find():
            out[int(doc["_id"])] = doc.get("items") or []
        return out

    async def add_favorite(self, user_id: int, item: dict) -> None:
        await self.favdb.update_one(
            {"_id": user_id},
            {"$addToSet": {"items": item}},
            upsert=True,
        )

    async def get_favorites(self, user_id: int) -> list[dict]:
        doc = await self.favdb.find_one({"_id": user_id}) or {}
        return doc.get("items") or []

    async def remove_favorite(self, user_id: int, item_id: str) -> None:
        await self.favdb.update_one(
            {"_id": user_id}, {"$pull": {"items": {"id": item_id}}}
        )

    async def save_playlist(self, user_id: int, name: str, items: list[dict]) -> None:
        await self.playlistdb.update_one(
            {"_id": f"{user_id}:{name.lower()}"},
            {"$set": {"user_id": user_id, "name": name, "items": items}},
            upsert=True,
        )

    async def get_playlist(self, user_id: int, name: str) -> list[dict]:
        doc = await self.playlistdb.find_one({"_id": f"{user_id}:{name.lower()}"}) or {}
        return doc.get("items") or []

    async def list_playlists(self, user_id: int) -> list[str]:
        names = []
        async for doc in self.playlistdb.find({"user_id": user_id}):
            names.append(doc.get("name") or "")
        return [n for n in names if n]

    async def delete_playlist(self, user_id: int, name: str) -> None:
        await self.playlistdb.delete_one({"_id": f"{user_id}:{name.lower()}"})

    async def load_cache(self) -> None:
        doc = await self.cache.find_one({"_id": "migrated"})
        if not doc:
            await self.migrate_coll()

        await self.get_chats()
        await self.get_users()
        await self.get_blacklisted(True)
        await self.get_logger()
        logger.info("Database cache loaded.")
