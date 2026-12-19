"""Kunlik/umumiy hisobot matnlari."""
from datetime import datetime

from aiogram import Bot

from . import config, storage


def _today() -> str:
    return datetime.now(config.TZ).strftime("%Y-%m-%d")


async def counts() -> dict:
    state = await storage.get_state()
    today = _today()
    videos = state["videos"].values()
    filmed_today = sum(1 for v in videos if (v.get("uploaded_at", "")[:10] == today))
    montaj_done = sum(1 for v in videos if v.get("montaj") and v.get("status") in ("reserve", "scheduled"))
    reserve = sum(1 for v in videos if v.get("status") == "reserve")
    scheduled_today = sum(1 for v in videos if v.get("status") == "scheduled" and v.get("scheduled_date") == today)
    posted_today = sum(1 for v in videos if v.get("status") == "posted" and (v.get("posted_at", "")[:10] == today))
    return {
        "filmed_today": filmed_today,
        "montaj_done": montaj_done,
        "reserve": reserve,
        "scheduled_today": scheduled_today,
        "posted_today": posted_today,
    }


async def build_daily(bot: Bot | None = None) -> str:
    c = await counts()
    return (
        f"📊 <b>Media hisobot — {_today()}</b>\n\n"
        f"🎬 Bugun olingan video: <b>{c['filmed_today']}</b>\n"
        f"✂️ Montaji tayyor (zapasda): <b>{c['montaj_done']}</b>\n"
        f"📦 Zapasdagi jami: <b>{c['reserve']}</b>\n"
        f"🗓 Bugunga rejalashtirilgan: <b>{c['scheduled_today']}</b>\n"
        f"✅ Bugun joylangan: <b>{c['posted_today']}</b>\n\n"
        f"Maqsad: kuniga kamida 2 Reels."
    )
