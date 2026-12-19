"""APScheduler — belgilangan vaqtlarda avtopost + kunlik hisobot/eslatma."""
import logging
from datetime import datetime

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from . import config, poster, reports, storage

log = logging.getLogger("scheduler")

_scheduler: AsyncIOScheduler | None = None


def today_str() -> str:
    return datetime.now(config.TZ).strftime("%Y-%m-%d")


async def _run_slot(bot: Bot, slot: str) -> None:
    """Shu vaqtga (slotga) bugun rejalashtirilgan videolarni joylaydi."""
    state = await storage.get_state()
    today = today_str()
    pending = [
        (vid, v) for vid, v in state["videos"].items()
        if v.get("status") == "scheduled" and v.get("scheduled_date") == today and v.get("slot") == slot
    ]
    if not pending:
        log.info("Slot %s: rejalashtirilgan video yo'q", slot)
        return

    for vid, v in pending:
        log.info("Slot %s: %s joylanyapti", slot, vid)
        res = await poster.publish_video(bot, vid)
        text = f"📤 <b>{slot}</b> posti:\n{poster.summarize(res['results'])}"
        await _notify_admins(bot, text)


async def _daily_report(bot: Bot) -> None:
    text = await reports.build_daily(bot)
    if config.REPORT_GROUP_ID:
        try:
            await bot.send_message(config.REPORT_GROUP_ID, text)
        except Exception:
            log.exception("Hisobot guruhga yuborilmadi")
    await _notify_admins(bot, text)


async def _evening_reminder(bot: Bot) -> None:
    """Agar bugunga hech narsa rejalashtirilmagan bo'lsa, adminni ogohlantiradi."""
    state = await storage.get_state()
    today = today_str()
    scheduled = [v for v in state["videos"].values()
                 if v.get("status") == "scheduled" and v.get("scheduled_date") == today]
    if not scheduled:
        reserve = sum(1 for v in state["videos"].values() if v.get("status") == "reserve")
        await _notify_admins(
            bot,
            f"⏰ Eslatma: bugunga hali post tanlanmagan!\n"
            f"Zapasda {reserve} ta video bor. /panel bosib tanlab qo'ying.",
        )


async def _notify_admins(bot: Bot, text: str) -> None:
    for admin_id in config.ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            log.warning("Admin %s ga xabar yuborilmadi", admin_id)


def setup(bot: Bot) -> AsyncIOScheduler:
    global _scheduler
    _scheduler = AsyncIOScheduler(timezone=config.TIMEZONE_NAME)

    for slot in config.POST_TIMES:
        try:
            hh, mm = slot.split(":")
        except ValueError:
            log.warning("Noto'g'ri POST_TIME: %s", slot)
            continue
        _scheduler.add_job(
            _run_slot, CronTrigger(hour=int(hh), minute=int(mm), timezone=config.TIMEZONE_NAME),
            args=[bot, slot], id=f"slot_{slot}", replace_existing=True,
        )
        log.info("Slot qo'shildi: %s", slot)

    # Kunlik hisobot — ertalab 09:10
    _scheduler.add_job(_daily_report, CronTrigger(hour=9, minute=10, timezone=config.TIMEZONE_NAME),
                       args=[bot], id="daily_report", replace_existing=True)
    # Kechki eslatma — 17:00 (post tanlanmagan bo'lsa)
    _scheduler.add_job(_evening_reminder, CronTrigger(hour=17, minute=0, timezone=config.TIMEZONE_NAME),
                       args=[bot], id="evening_reminder", replace_existing=True)

    _scheduler.start()
    return _scheduler
