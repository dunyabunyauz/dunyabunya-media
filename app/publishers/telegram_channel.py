"""Telegram kanalga post. Mobilograf botga yuborganida file_id saqlanadi,
shuning uchun kanalga qayta yuklamay, o'sha file_id bilan yuboramiz (trafik = 0)."""
import logging

from aiogram import Bot
from aiogram.types import InputMediaPhoto, URLInputFile

from .. import config

log = logging.getLogger("pub.telegram")


def _src(file_id, public_url):
    """file_id bo'lsa o'shani (trafiksiz), bo'lmasa R2 URL."""
    if file_id:
        return file_id
    if public_url:
        return URLInputFile(public_url)
    return None


def _chan(item: dict) -> str:
    """Post qaysi kanalga ketadi (tools topik -> boshqa kanal)."""
    return item.get("channel_id") or config.TELEGRAM_CHANNEL_ID


async def post(bot: Bot, video: dict) -> dict:
    caption = video.get("caption") or ""
    public_url = video.get("public_url")
    file_id = video.get("telegram_file_id")
    try:
        # Avval R2 URL'dan VIDEO qilib yuboramiz (file emas, streaming video).
        # Fayl (document) sifatida kelgan videoning file_id'si kanalda ham file bo'lib chiqadi,
        # shuning uchun URL bo'lsa o'shani ishlatamiz.
        if public_url:
            src = URLInputFile(public_url)
            msg = await bot.send_video(_chan(video), src,
                                       caption=caption, supports_streaming=True)
        elif file_id:
            msg = await bot.send_video(_chan(video), file_id,
                                       caption=caption, supports_streaming=True)
        else:
            return {"ok": False, "error": "manba yo'q (public_url ham, file_id ham)"}
        return {"ok": True, "message_id": msg.message_id}
    except Exception as e:
        log.exception("Telegram kanalga post xato")
        return {"ok": False, "error": str(e)}


async def post_album(bot: Bot, item: dict) -> dict:
    """Carusel -> Telegram kanalга albom (aylantiriladigan rasmlar)."""
    images = item.get("images") or []
    caption = item.get("caption") or ""
    media = []
    for i, img in enumerate(images):
        src = _src(img.get("file_id"), img.get("public_url"))
        if src is None:
            continue
        if i == 0 and caption:
            media.append(InputMediaPhoto(media=src, caption=caption))
        else:
            media.append(InputMediaPhoto(media=src))
    if not media:
        return {"ok": False, "error": "rasm yo'q"}
    try:
        msgs = await bot.send_media_group(_chan(item), media)
        return {"ok": True, "message_id": msgs[0].message_id if msgs else None}
    except Exception as e:
        log.exception("Telegram albom post xato")
        return {"ok": False, "error": str(e)}


async def post_story_media(bot: Bot, item: dict) -> dict:
    """Story -> Telegram kanalга oddiy post (video yoki rasm)."""
    caption = item.get("caption") or ""
    public_url = item.get("public_url")
    file_id = item.get("telegram_file_id")
    try:
        if item.get("media_kind") == "photo":
            # document-rasm file_id photo bo'lib ishlamaydi -> URL afzal
            src = URLInputFile(public_url) if public_url else file_id
            if src is None:
                return {"ok": False, "error": "manba yo'q"}
            msg = await bot.send_photo(_chan(item), src, caption=caption)
        else:
            # video uchun avval URL (file bo'lib chiqmasligi uchun)
            src = URLInputFile(public_url) if public_url else file_id
            if src is None:
                return {"ok": False, "error": "manba yo'q"}
            msg = await bot.send_video(_chan(item), src,
                                       caption=caption, supports_streaming=True)
        return {"ok": True, "message_id": msg.message_id}
    except Exception as e:
        log.exception("Telegram story post xato")
        return {"ok": False, "error": str(e)}
