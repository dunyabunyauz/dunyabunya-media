"""aiogram bot — dunyabunya media.

Ishlash tartibi (guruhда, bitta "Tayyor videolar" topicда):
  1. Mobilograf tayyor videoni tashlaydi -> bot uni zapasга oladi, R2'ga saqlaydi,
     video ostiga holat xabarini yozadi.
  2. Kimdir o'sha videoга reply qilib vaqt yozadi (masalan "20:00" yoki "21.12 21:30").
  3. Bot ADMINдан tasdiq so'raydi: "🕒 20:00 da qo'yilsinmi? [✅ Ha] [❌ Yo'q]".
  4. Admin ✅ bossa -> o'sha vaqtda avtomatik barcha platformaga joylaydi, "✅ Joylandi".
     ❌ bossa -> bekor, zapasга qaytadi.
"""
import logging
import uuid
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

from . import config, reports, storage, timeparse

log = logging.getLogger("bot")
router = Router()

TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024  # Bot API 20MB gacha yuklab oladi


def _is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


def _short_id() -> str:
    return uuid.uuid4().hex[:8]


def _uploader(msg: Message) -> str:
    u = msg.from_user
    return (u.full_name or "") + (f" (@{u.username})" if u.username else "")


def _confirm_kb(vid: str, link: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    if link:
        rows.append([InlineKeyboardButton(text="🎬 Videoni ko'rish", url=link)])
    rows.append([
        InlineKeyboardButton(text="✅ Ha", callback_data=f"ok:{vid}"),
        InlineKeyboardButton(text="❌ Yo'q", callback_data=f"no:{vid}"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _msg_link(chat_id, message_id, thread_id=None) -> str | None:
    """Guruhдаги videoга havola (a'zolar uchun ochiladi)."""
    cid = str(chat_id)
    if cid.startswith("-100"):
        internal = cid[4:]
        if thread_id:
            return f"https://t.me/c/{internal}/{thread_id}/{message_id}"
        return f"https://t.me/c/{internal}/{message_id}"
    return None


# ---------------- VIDEO QABUL ----------------

@router.message(F.video)
async def on_video(message: Message, bot: Bot):
    video = message.video
    vid = _short_id()
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    r2_key = f"videos/{today}/{vid}.mp4"
    public_url = None
    telegram_only = False

    if video.file_size and video.file_size <= TG_DOWNLOAD_LIMIT:
        try:
            tg_file = await bot.get_file(video.file_id)
            buf = await bot.download_file(tg_file.file_path)
            public_url = await storage.upload_bytes(r2_key, buf.read(), "video/mp4")
        except Exception:
            log.exception("R2'ga yuklashda xato")
            telegram_only = True
    else:
        telegram_only = True

    # Video ostiga holat xabari
    note = "\n⚠️ 20MB dan katta — faqat Telegram kanalga chiqadi." if telegram_only else ""
    status = await message.reply(
        f"📥 Zapasга qo'shildi.\nVaqt berish uchun shu videoга <b>reply</b> qilib vaqt yozing "
        f"(masalan <code>20:00</code> yoki <code>21.12 21:30</code>).{note}"
    )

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
        "chat_id": message.chat.id,
        "message_id": message.message_id,
        "thread_id": message.message_thread_id,
        "status_msg_id": status.message_id,
        "scheduled_at": None,
        "posted_at": None,
        "results": {},
    }

    def _add(s):
        s["videos"][vid] = record
    await storage.mutate(_add)


# ---------------- VAQT BERISH (reply) ----------------

@router.message(F.reply_to_message & F.text)
async def on_reply_time(message: Message, bot: Bot):
    reply_id = message.reply_to_message.message_id
    state = await storage.get_state()
    target = None
    for v in state["videos"].values():
        if v.get("message_id") == reply_id or v.get("status_msg_id") == reply_id:
            target = v
            break
    if not target:
        return

    dt = timeparse.parse_schedule(message.text, datetime.now(config.TZ))
    if not dt:
        await message.reply("⏰ Vaqtni tushunmadim. Masalan: <code>20:00</code> yoki <code>21.12 21:30</code>")
        return

    vid = target["id"]
    time_str = dt.strftime("%d.%m %H:%M")
    link = _msg_link(target["chat_id"], target["message_id"], target.get("thread_id"))

    # Adminlarга lichkaga tasdiq so'rovi (video havolasi bilan)
    confirm_refs = []
    text = (f"📹 Video tasdiqга:\n"
            f"👤 {target.get('uploaded_by') or '—'}\n"
            f"🕒 <b>{time_str}</b> da qo'yilmoqchi.\n\n"
            f"Qo'yilsinmi? (bosmasangiz qo'yilmaydi)")
    for admin_id in config.ADMIN_IDS:
        try:
            m = await bot.send_message(admin_id, text, reply_markup=_confirm_kb(vid, link))
            confirm_refs.append({"chat_id": m.chat.id, "message_id": m.message_id})
        except Exception:
            log.warning("Admin %s lichkasiga yuborilmadi (botга /start bosmagan bo'lishi mumkin)", admin_id)

    def _sched(s):
        v = s["videos"].get(vid)
        if v:
            v["scheduled_at"] = dt.isoformat()
            v["status"] = "pending"
            v["confirm_refs"] = confirm_refs
    await storage.mutate(_sched)

    # Guruhдаги holat xabari
    if confirm_refs:
        try:
            await bot.edit_message_text(chat_id=target["chat_id"], message_id=target["status_msg_id"],
                                        text=f"🕒 <b>{time_str}</b> — adminга tasdiqга yuborildi.")
        except Exception:
            pass
    else:
        # Lichka yopiq bo'lsa, shu yerда tasdiq so'raymiz
        try:
            await bot.edit_message_text(chat_id=target["chat_id"], message_id=target["status_msg_id"],
                                        text=f"🕒 <b>{time_str}</b> da qo'yilsinmi?", reply_markup=_confirm_kb(vid))
        except Exception:
            pass


# ---------------- TASDIQ ----------------

async def _finish_confirm(bot: Bot, vid: str, approved: bool, cq: CallbackQuery):
    state = await storage.get_state()
    v = state["videos"].get(vid)
    if not v:
        await cq.answer("Topilmadi", show_alert=True)
        return
    time_str = ""
    if v.get("scheduled_at"):
        try:
            time_str = datetime.fromisoformat(v["scheduled_at"]).strftime("%d.%m %H:%M")
        except Exception:
            pass

    def _apply(s):
        vv = s["videos"].get(vid)
        if vv:
            if approved:
                vv["status"] = "scheduled"
            else:
                vv["status"] = "reserve"
                vv["scheduled_at"] = None
    await storage.mutate(_apply)

    private_text = (f"✅ Tasdiqlandi — {time_str} da chiqadi." if approved
                    else "❌ Bekor qilindi. Video zapasда qoldi.")
    group_text = (f"✅ Tasdiqlandi — <b>{time_str}</b> da chiqadi." if approved
                  else "❌ Bekor qilindi. Zapasда qoldi.")
    for ref in v.get("confirm_refs", []):
        try:
            await bot.edit_message_text(chat_id=ref["chat_id"], message_id=ref["message_id"], text=private_text)
        except Exception:
            pass
    if v.get("status_msg_id") and v.get("chat_id"):
        try:
            await bot.edit_message_text(chat_id=v["chat_id"], message_id=v["status_msg_id"], text=group_text)
        except Exception:
            pass
    await cq.answer("Tasdiqlandi ✅" if approved else "Bekor qilindi")


@router.callback_query(F.data.startswith("ok:"))
async def cb_ok(cq: CallbackQuery, bot: Bot):
    if not _is_admin(cq.from_user.id):
        await cq.answer("Faqat admin tasdiqlaydi", show_alert=True)
        return
    await _finish_confirm(bot, cq.data.split(":", 1)[1], True, cq)


@router.callback_query(F.data.startswith("no:"))
async def cb_no(cq: CallbackQuery, bot: Bot):
    if not _is_admin(cq.from_user.id):
        await cq.answer("Faqat admin", show_alert=True)
        return
    await _finish_confirm(bot, cq.data.split(":", 1)[1], False, cq)


# ---------------- ADMIN buyruqlar ----------------

@router.message(CommandStart())
async def cmd_start(message: Message):
    if _is_admin(message.from_user.id):
        await message.answer(await reports.build_daily())
    else:
        await message.answer("Salom! Tayyor videolarni shu yerга tashlang — zapasга qo'shiladi.")


@router.message(Command("hisobot"))
async def cmd_report(message: Message):
    if _is_admin(message.from_user.id):
        await message.answer(await reports.build_daily())


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    return dp
