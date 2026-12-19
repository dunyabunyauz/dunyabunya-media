"""aiogram bot: mobilograflardan video qabul qiladi, zapasni sanaydi,
admin uchun panel beradi (bugun qaysi videoni qo'yish)."""
import logging
import uuid
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

from . import config, poster, reports, storage

log = logging.getLogger("bot")
router = Router()

# Telegram Bot API faqat 20MB gacha fayl yuklab olishga ruxsat beradi.
TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024


def _is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


def _short_id() -> str:
    return uuid.uuid4().hex[:8]


def _uploader(msg: Message) -> str:
    u = msg.from_user
    return u.full_name + (f" (@{u.username})" if u.username else "")


# ---------------- VIDEO QABUL ----------------

@router.message(F.video)
async def on_video(message: Message, bot: Bot):
    video = message.video
    vid = _short_id()
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    r2_key = f"videos/{today}/{vid}.mp4"
    public_url = None
    telegram_only = False

    # 20MB gacha bo'lsa R2'ga yuklaymiz (IG/FB/YT uchun kerak)
    if video.file_size and video.file_size <= TG_DOWNLOAD_LIMIT:
        try:
            tg_file = await bot.get_file(video.file_id)
            buf = await bot.download_file(tg_file.file_path)
            public_url = await storage.upload_bytes(r2_key, buf.read(), "video/mp4")
        except Exception:
            log.exception("R2'ga yuklashda xato")
            telegram_only = True
    else:
        telegram_only = True  # 20MB dan katta — faqat Telegram kanalga chiqadi

    record = {
        "id": vid,
        "r2_key": r2_key if public_url else None,
        "public_url": public_url,
        "telegram_file_id": video.file_id,
        "telegram_only": telegram_only,
        "caption": message.caption or "",
        "status": "reserve",
        "montaj": True,
        "uploaded_by": _uploader(message),
        "uploaded_at": datetime.now(config.TZ).isoformat(),
        "scheduled_date": None,
        "slot": None,
        "posted_at": None,
        "results": {},
    }

    def _add(s):
        s["videos"][vid] = record
        return sum(1 for v in s["videos"].values() if v.get("status") == "reserve")
    reserve_count = await storage.mutate(_add)

    note = ""
    if telegram_only:
        note = "\n⚠️ Video 20MB dan katta — hozircha faqat Telegram kanalga chiqadi (IG/FB/YT uchun kichikroq yuboring)."
    await message.reply(
        f"✅ Qabul qilindi! Zapasda endi <b>{reserve_count}</b> ta video.{note}\n"
        f"Admin /panel orqali bugungi postni tanlaydi."
    )


# ---------------- ADMIN: PANEL ----------------

def _reserve_keyboard(state: dict) -> InlineKeyboardMarkup:
    rows = []
    reserve = [(vid, v) for vid, v in state["videos"].items() if v.get("status") == "reserve"]
    reserve.sort(key=lambda x: x[1].get("uploaded_at", ""))
    for vid, v in reserve[:20]:
        label = (v.get("caption") or v.get("uploaded_by") or vid)[:30]
        flag = "📹" if v.get("telegram_only") else "🎬"
        rows.append([InlineKeyboardButton(text=f"{flag} {label}", callback_data=f"pick:{vid}")])
    rows.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data="refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def cmd_start(message: Message):
    if not _is_admin(message.from_user.id):
        await message.answer("Salom! Tayyor videolaringizni shu yerga tashlang — zapasga qo'shiladi.")
        return
    await _send_panel(message)


@router.message(Command("panel"))
async def cmd_panel(message: Message):
    if not _is_admin(message.from_user.id):
        return
    await _send_panel(message)


@router.message(Command("hisobot"))
async def cmd_report(message: Message):
    if not _is_admin(message.from_user.id):
        return
    await message.answer(await reports.build_daily())


async def _send_panel(message: Message):
    state = await storage.get_state()
    text = await reports.build_daily()
    text += "\n\n👇 Bugun qaysi videoni joylaymiz? Tanlang:"
    await message.answer(text, reply_markup=_reserve_keyboard(state))


@router.callback_query(F.data == "refresh")
async def cb_refresh(cq: CallbackQuery):
    state = await storage.get_state()
    text = await reports.build_daily()
    text += "\n\n👇 Bugun qaysi videoni joylaymiz? Tanlang:"
    try:
        await cq.message.edit_text(text, reply_markup=_reserve_keyboard(state))
    except Exception:
        pass
    await cq.answer()


@router.callback_query(F.data.startswith("pick:"))
async def cb_pick(cq: CallbackQuery):
    vid = cq.data.split(":", 1)[1]
    state = await storage.get_state()
    v = state["videos"].get(vid)
    if not v:
        await cq.answer("Video topilmadi", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=f"🕒 {slot} da", callback_data=f"slot:{vid}:{slot}")]
            for slot in config.POST_TIMES]
    rows.append([InlineKeyboardButton(text="⚡ Hoziroq joylash", callback_data=f"now:{vid}")])
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="refresh")])
    cap = (v.get("caption") or v.get("uploaded_by") or vid)[:60]
    await cq.message.edit_text(
        f"Tanlangan: <b>{cap}</b>\n\nQachon joylaymiz?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await cq.answer()


@router.callback_query(F.data.startswith("slot:"))
async def cb_slot(cq: CallbackQuery):
    _, vid, slot = cq.data.split(":", 2)
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")

    def _sched(s):
        v = s["videos"].get(vid)
        if v:
            v["status"] = "scheduled"
            v["scheduled_date"] = today
            v["slot"] = slot
            return True
        return False
    ok = await storage.mutate(_sched)
    if ok:
        await cq.message.edit_text(f"✅ Rejalashtirildi: bugun soat <b>{slot}</b> da avtomatik chiqadi.")
    else:
        await cq.answer("Xato", show_alert=True)
    await cq.answer()


@router.callback_query(F.data.startswith("now:"))
async def cb_now(cq: CallbackQuery, bot: Bot):
    vid = cq.data.split(":", 1)[1]
    await cq.message.edit_text("⏳ Joylanyapti... (bir necha daqiqa olishi mumkin)")
    res = await poster.publish_video(bot, vid)
    await cq.message.answer(f"📤 Natija:\n{poster.summarize(res['results'])}")
    await cq.answer()


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    return dp
