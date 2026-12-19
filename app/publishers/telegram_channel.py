"""Telegram kanalga post. Mobilograf botga yuborganida file_id saqlanadi,
shuning uchun kanalga qayta yuklamay, o'sha file_id bilan yuboramiz (trafik = 0)."""
import logging

from aiogram import Bot
from aiogram.types import FSInputFile, URLInputFile

from .. import config

log = logging.getLogger("pub.telegram")


async def post(bot: Bot, video: dict) -> dict:
    caption = video.get("caption") or ""
    file_id = video.get("telegram_file_id")
    try:
        if file_id:
            msg = await bot.send_video(config.TELEGRAM_CHANNEL_ID, file_id, caption=caption)
        else:
            # file_id yo'q bo'lsa R2 public URL orqali
            src = URLInputFile(video["public_url"])
            msg = await bot.send_video(config.TELEGRAM_CHANNEL_ID, src, caption=caption)
        return {"ok": True, "message_id": msg.message_id}
    except Exception as e:
        log.exception("Telegram kanalga post xato")
        return {"ok": False, "error": str(e)}
