"""Bitta videoni barcha yoqilgan platformalarga joylaydi va natijani state'ga yozadi."""
import logging
from datetime import datetime

from aiogram import Bot

from . import config, storage
from .publishers import facebook, instagram, telegram_channel, youtube

log = logging.getLogger("poster")


async def publish_video(bot: Bot, video_id: str) -> dict:
    state = await storage.get_state()
    video = state["videos"].get(video_id)
    if not video:
        return {"ok": False, "error": "video topilmadi"}

    results: dict[str, dict] = {}

    if config.POST_TO_TELEGRAM and config.TELEGRAM_CHANNEL_ID:
        results["telegram"] = await telegram_channel.post(bot, video)
    if config.POST_TO_INSTAGRAM_REELS and config.IG_USER_ID:
        results["instagram_reel"] = await instagram.post_reel(video)
    if config.POST_TO_INSTAGRAM_STORY and config.IG_USER_ID:
        results["instagram_story"] = await instagram.post_story(video)
    if config.POST_TO_FACEBOOK and config.FB_PAGE_ID:
        results["facebook"] = await facebook.post(video)
    if config.POST_TO_YOUTUBE and config.YOUTUBE_REFRESH_TOKEN:
        results["youtube"] = await youtube.post(video)

    ok_all = all(r.get("ok") for r in results.values()) if results else False

    def _upd(s):
        v = s["videos"].get(video_id)
        if v:
            v["status"] = "posted" if ok_all else "failed"
            v["posted_at"] = datetime.now(config.TZ).isoformat()
            v["results"] = results
    await storage.mutate(_upd)

    return {"ok": ok_all, "results": results}


def summarize(results: dict) -> str:
    """Natijani admin uchun qisqa matn qiladi."""
    names = {
        "telegram": "Telegram",
        "instagram_reel": "IG Reels",
        "instagram_story": "IG Story",
        "facebook": "Facebook",
        "youtube": "YouTube",
    }
    lines = []
    for key, res in results.items():
        mark = "✅" if res.get("ok") else "❌"
        line = f"{mark} {names.get(key, key)}"
        if not res.get("ok"):
            line += f" — {str(res.get('error'))[:120]}"
        lines.append(line)
    return "\n".join(lines) if lines else "Hech qaysi platforma yoqilmagan."
