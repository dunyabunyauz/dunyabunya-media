"""Userbot (Pyrogram) — Telegram bot API 20MB chegarasini aylanib o'tish uchun.
Sening Telegram akkaunting orqali 2GB gacha fayllarni yuklab oladi.
TG_API_ID, TG_API_HASH, TG_SESSION_STRING bo'lmasa — o'chiq turadi."""
import logging

from . import config

log = logging.getLogger("userbot")

_client = None


def enabled() -> bool:
    return bool(config.TG_API_ID and config.TG_API_HASH and config.TG_SESSION_STRING)


async def start():
    global _client
    if not enabled():
        log.info("Userbot o'chiq (TG_API_ID/HASH/SESSION yo'q) — katta fayllar faqat Telegramga chiqadi.")
        return None
    try:
        from pyrogram import Client
        _client = Client(
            "ub",
            api_id=int(config.TG_API_ID),
            api_hash=config.TG_API_HASH,
            session_string=config.TG_SESSION_STRING,
            in_memory=True,
        )
        await _client.start()
        me = await _client.get_me()
        log.info("Userbot ishga tushdi: %s", me.first_name)
    except Exception:
        log.exception("Userbot ishga tushmadi")
        _client = None
    return _client


async def stop():
    global _client
    if _client:
        try:
            await _client.stop()
        except Exception:
            pass
        _client = None


async def download_large(chat_id: int, message_id: int) -> bytes | None:
    """Guruhдаги xabardan katta videoни yuklab oladi (userbot guruhда bo'lishi shart)."""
    if not _client:
        return None
    try:
        msg = await _client.get_messages(chat_id, message_id)
        bio = await _client.download_media(msg, in_memory=True)
        if bio is None:
            return None
        bio.seek(0)
        return bio.read()
    except Exception:
        log.exception("Userbot download xato (chat=%s msg=%s)", chat_id, message_id)
        return None
