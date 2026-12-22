"""Render Web Service kirish nuqtasi.

FastAPI ichida:
  - aiogram bot (polling) fonda ishlaydi
  - APScheduler belgilangan vaqtlarda avtopost qiladi
  - /ping endpoint — ping robot (UptimeRobot/cron-job.org) har ~10 daqiqada uradi,
    shunda Render tekin servis uxlab qolmaydi (15 daqiqalik jimlikdan keyin uxlardi).
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from fastapi import FastAPI

from app import config, scheduler, userbot
from app.telegram_bot import build_dispatcher

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")

_bot: Bot | None = None
_polling_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _bot, _polling_task
    missing = config.missing_required()
    if missing:
        log.warning("⚠️ Yetishmayotgan kalitlar: %s — bot ishga tushmaydi!", ", ".join(missing))
        yield
        return

    _bot = Bot(token=config.TELEGRAM_BOT_TOKEN,
               default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher()

    # Userbot (katta fayllar uchun) — bo'lsa ishga tushadi
    await userbot.start()

    # Scheduler
    scheduler.setup(_bot)
    log.info("Scheduler ishga tushdi. Post vaqtlari: %s", config.POST_TIMES)

    # Botni fonda polling rejimida ishga tushiramiz
    _polling_task = asyncio.create_task(dp.start_polling(_bot, handle_signals=False))
    log.info("Bot polling boshlandi ✅")

    yield

    if _polling_task:
        _polling_task.cancel()
    await userbot.stop()
    if _bot:
        await _bot.session.close()


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def root():
    return {"service": "dunyabunya-media", "status": "running"}


@app.get("/ping")
async def ping():
    """Ping robot shu manzilga uradi — servis uyg'oq qoladi."""
    return {"pong": True}


@app.get("/health")
async def health():
    from app import telegram_bot
    return {"ok": True, "bot": _bot is not None, "post_times": config.POST_TIMES,
            "version": telegram_bot.VERSION,
            "topics": {"video": config.TOPIC_VIDEO, "stories": config.TOPIC_STORIES,
                       "carousel": config.TOPIC_CAROUSEL, "tools": config.TOPIC_TOOLS}}


@app.get("/debug")
async def debug():
    """Bot oxirgi qaysi topiklardan xabar olganини ko'rsatadi (diagnostika)."""
    from app import telegram_bot
    return {"version": telegram_bot.VERSION, "recent": telegram_bot.recent_updates()}
