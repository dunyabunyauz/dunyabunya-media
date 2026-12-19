"""APScheduler — har daqiqa tekshiradi: vaqti kelgan, tasdiqlangan videolarni joylaydi.
Kunlik hisobot ham yuboradi."""
import logging
from datetime import datetime

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from . import config, poster, reports, storage

log = logging.getLogger("scheduler")

_scheduler: AsyncIOScheduler | None = None


async def _check_due(bot: Bot) -> None:
    """Vaqti kelgan va tasdiqlangan (scheduled) videolarni joylaydi."""
    now = datetime.now(config.TZ)
    state = await storage.get_state()
    due = []
    for vid, v in state["videos"].items():
        if v.get("status") != "scheduled" or not v.get("scheduled_at"):
            continue
        try:
            when = datetime.fromisoformat(v["scheduled_at"])
        except Exception:
            continue
        if when <= now:
            due.append(vid)

    for vid in due:
        v = state["videos"][vid]
        await _edit_status(bot, v, "⏳ Joylanyapti...")
        res = await poster.publish_video(bot, vid)
        time_str = ""
        try:
            time_str = datetime.fromisoformat(v["scheduled_at"]).strftime("%H:%M")
        except Exception:
            pass
        if res.get("ok"):
            await _edit_status(bot, v, f"✅ Joylandi ({time_str}):\n{poster.summarize(res['results'])}")
        else:
            await _edit_status(bot, v, f"⚠️ Qisman/xato ({time_str}):\n{poster.summarize(res['results'])}")


async def _edit_status(bot: Bot, v: dict, text: str) -> None:
    if not v.get("status_msg_id") or not v.get("chat_id"):
        return
    try:
        await bot.edit_message_text(chat_id=v["chat_id"], message_id=v["status_msg_id"], text=text)
    except Exception:
        log.debug("holat xabarini yangilab bo'lmadi")


async def _daily_report(bot: Bot) -> None:
    text = await reports.build_daily()
    if config.REPORT_GROUP_ID:
        try:
            await bot.send_message(config.REPORT_GROUP_ID, text)
        except Exception:
            log.exception("Hisobot guruhga yuborilmadi")


def setup(bot: Bot) -> AsyncIOScheduler:
    global _scheduler
    _scheduler = AsyncIOScheduler(timezone=config.TIMEZONE_NAME)
    # Har daqiqa vaqti kelganlarni tekshiradi
    _scheduler.add_job(_check_due, IntervalTrigger(seconds=60), args=[bot],
                       id="check_due", replace_existing=True, max_instances=1)
    # Kunlik hisobot 09:10
    _scheduler.add_job(_daily_report, CronTrigger(hour=9, minute=10, timezone=config.TIMEZONE_NAME),
                       args=[bot], id="daily_report", replace_existing=True)
    _scheduler.start()
    log.info("Scheduler ishga tushdi (har 60s tekshiradi).")
    return _scheduler
