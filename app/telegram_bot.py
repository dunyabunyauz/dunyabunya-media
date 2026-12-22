"""aiogram bot — dunyabunya media.

Ishlash tartibi (guruhда, "Tayyor videolar" topicда):
  1. Mobilograf tayyor videoni tashlaydi -> bot qabul qiladi, R2'ga saqlaydi.
  2. Bot ketma-ket so'raydi: OPISANIYA (tavsif) -> OBLOZHKA (cover, /skip bilan o'tkazsa bo'ladi).
  3. Video zapasга tushadi. Kimdir unga reply qilib VAQT yozadi (masalan "20:00").
  4. Bot ADMIN lichkasiga tasdiq so'rovi yuboradi (video havolasi + [✅ Ha][❌ Yo'q]).
  5. Admin ✅ bossa -> o'sha vaqtda avtomatik barcha platformaga joylaydi. Bosmasa -> qo'yilmaydi.
"""
import asyncio
import logging
import uuid
from datetime import datetime
from io import BytesIO

try:
    from PIL import Image
except Exception:  # Pillow bo'lmasa, konvertsiz davom etadi
    Image = None

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

from . import config, reports, storage, timeparse, userbot

log = logging.getLogger("bot")
router = Router()

VERSION = "v8-debug"

# Diagnostika: oxirgi kelgan xabarlar (bot qaysi topikdan oldi?)
_recent: list[dict] = []


class _LogMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        try:
            m = event
            mtype = ("photo" if m.photo else "video" if m.video
                     else "doc" if m.document else "text")
            _recent.append({
                "thread_id": m.message_thread_id,
                "type": mtype,
                "text": (m.text or m.caption or "")[:30],
                "from": (m.from_user.id if m.from_user else None),
            })
            del _recent[:-25]
            log.info("MSG thread=%s type=%s text=%r", m.message_thread_id, mtype, (m.text or "")[:30])
        except Exception:
            pass
        return await handler(event, data)


def recent_updates() -> list[dict]:
    return list(_recent)

TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024
COVER_LIMIT = 15 * 1024 * 1024
PHOTO_LIMIT = 15 * 1024 * 1024

# Albom (carusel) rasmlari media_group_id bo'yicha vaqtincha yig'iladi
_albums: dict[str, dict] = {}


class UploadFlow(StatesGroup):
    caption = State()
    cover = State()


def _to_jpeg(data: bytes) -> bytes:
    """Rasmни JPEG'ga aylantiradi (IG faqat JPEG qabul qiladi). Pillow bo'lmasa — o'zini qaytaradi."""
    if Image is None:
        return data
    try:
        im = Image.open(BytesIO(data))
        if im.mode not in ("RGB",):
            im = im.convert("RGB")
        out = BytesIO()
        im.save(out, format="JPEG", quality=90)
        return out.getvalue()
    except Exception:
        return data


def _topic_kind(thread_id) -> str:
    """thread_id -> qaysi format: 'video' | 'story' | 'carousel'. Noma'lum bo'lsa 'video'."""
    if thread_id == config.TOPIC_STORIES and config.TOPIC_STORIES:
        return "story"
    if thread_id == config.TOPIC_CAROUSEL and config.TOPIC_CAROUSEL:
        return "carousel"
    return "video"


def _route_targets(thread_id) -> tuple[str, str]:
    """thread_id -> (telegram_channel_id, ig_user_id). Tools topik -> boshqa TG kanal."""
    if config.TOPIC_TOOLS and thread_id == config.TOPIC_TOOLS:
        return (config.TOOLS_CHANNEL_ID or config.TELEGRAM_CHANNEL_ID,
                config.TOOLS_IG_USER_ID or config.IG_USER_ID)
    return (config.TELEGRAM_CHANNEL_ID, config.IG_USER_ID)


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


def _time_kb(vid: str) -> InlineKeyboardMarkup:
    """Har bir post uchun default vaqt tugmalari (POST_TIMES) + boshqa vaqt reply orqali + bekor."""
    rows = []
    row = [InlineKeyboardButton(text=f"⏰ {t}", callback_data=f"deft:{vid}:{t}")
           for t in config.POST_TIMES]
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🗑 Bekor qilish", callback_data=f"cancel:{vid}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _msg_link(chat_id, message_id, thread_id=None) -> str | None:
    cid = str(chat_id)
    if cid.startswith("-100"):
        internal = cid[4:]
        if thread_id:
            return f"https://t.me/c/{internal}/{thread_id}/{message_id}"
        return f"https://t.me/c/{internal}/{message_id}"
    return None


# ---------------- 1) VIDEO QABUL ----------------

@router.message(F.video)
@router.message(F.document)
async def on_video(message: Message, bot: Bot, state: FSMContext):
    # Video/rasm "video/photo" yoki "fayl (document)" ko'rinishida kelishi mumkin
    kind = _topic_kind(message.message_thread_id)
    doc = message.document
    mt = (doc.mime_type or "").lower() if doc else ""
    fn = (doc.file_name or "").lower() if doc else ""
    is_image_doc = bool(doc and (mt.startswith("image") or fn.endswith((".jpg", ".jpeg", ".png", ".webp", ".heic"))))
    is_video_doc = bool(doc and not message.video and (
        mt.startswith("video") or fn.endswith((".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"))))

    # ---------- CARUSEL topik: rasm (fayl yoki photo) ----------
    if kind == "carousel":
        if is_image_doc:
            await _collect_carousel_photo(message, bot, doc.file_id)
        elif message.video or is_video_doc:
            await message.reply("🖼 Carusel topikда faqat <b>rasm</b> tashlang (4-5 ta), video emas.")
        return

    # ---------- STORIES topik: video yoki rasm ----------
    if kind == "story":
        if message.video:
            await _handle_story_media(message, bot, "video", message.video)
        elif is_video_doc:
            await _handle_story_media(message, bot, "video", doc)
        elif is_image_doc:
            await _handle_story_media(message, bot, "photo", doc)
        return

    # ---------- VIDEO POST topik: faqat video ----------
    media = message.video or message.document
    if media is None:
        return
    if message.document and not message.video and not is_video_doc:
        return  # video bo'lmagan fayl — e'tiborsiz
    vid = _short_id()
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    r2_key = f"videos/{today}/{vid}.mp4"
    public_url = None
    telegram_only = False

    if media.file_size and media.file_size <= TG_DOWNLOAD_LIMIT:
        try:
            tg_file = await bot.get_file(media.file_id)
            buf = await bot.download_file(tg_file.file_path)
            public_url = await storage.upload_bytes(r2_key, buf.read(), "video/mp4")
        except Exception:
            log.exception("R2'ga yuklashda xato")
            telegram_only = True
    elif userbot.enabled():
        # 20MB dan katta — userbot (akkaunt) orqali yuklaymiz
        data = await userbot.download_large(message.chat.id, message.message_id)
        if data:
            try:
                public_url = await storage.upload_bytes(r2_key, data, "video/mp4")
            except Exception:
                log.exception("R2'ga yuklashda xato (userbot)")
                telegram_only = True
        else:
            telegram_only = True
    else:
        telegram_only = True

    channel_id, ig_user_id = _route_targets(message.message_thread_id)
    record = {
        "id": vid,
        "kind": "video",
        "channel_id": channel_id,
        "ig_user_id": ig_user_id,
        "r2_key": r2_key if public_url else None,
        "public_url": public_url,
        "telegram_file_id": media.file_id,
        "telegram_only": telegram_only,
        "caption": "",
        "cover_key": None,
        "cover_url": None,
        "status": "reserve",
        "uploaded_by": _uploader(message),
        "uploaded_at": datetime.now(config.TZ).isoformat(),
        "chat_id": message.chat.id,
        "message_id": message.message_id,
        "thread_id": message.message_thread_id,
        "status_msg_id": None,
        "scheduled_at": None,
        "posted_at": None,
        "results": {},
    }

    def _add(s):
        s["videos"][vid] = record
    await storage.mutate(_add)

    note = "\n⚠️ 20MB dan katta — faqat Telegram kanalга chiqadi." if telegram_only else ""
    await state.set_state(UploadFlow.caption)
    await state.update_data(vid=vid)
    await message.reply(f"📥 Video qabul qilindi.{note}\n\n📝 Endi <b>opisaniya (tavsif)</b> yozing:")


# ---------------- 2) OPISANIYA ----------------

@router.message(UploadFlow.caption, F.text & ~F.text.startswith("/"))
async def on_caption(message: Message, state: FSMContext):
    data = await state.get_data()
    vid = data.get("vid")

    def _cap(s):
        v = s["videos"].get(vid)
        if v:
            v["caption"] = message.text
    await storage.mutate(_cap)
    await state.set_state(UploadFlow.cover)
    await message.reply("🖼 Endi <b>oblozhka (cover rasm)</b> tashlang.\nYoki /skip bosing — oblozhkasiz davom etadi.")


# ---------------- 3) RASM (oblozhka / carusel / story) ----------------

@router.message(F.photo)
async def on_photo(message: Message, bot: Bot, state: FSMContext):
    """Barcha rasmlar shu yerga keladi:
    - Video topikда oblozhka kutilsa -> oblozhka
    - Carusel topikда -> albomga yig'ilib, carusel bo'ladi
    - Stories topikда -> story (rasm)"""
    cur = await state.get_state()
    kind = _topic_kind(message.message_thread_id)

    # 1) Video oqimida oblozhka kutilyapti (faqat video/general topikда)
    if cur == UploadFlow.cover.state and kind == "video":
        await _apply_cover(message, bot, state)
        return
    # 2) Carusel topik -> albom
    if kind == "carousel":
        await _collect_carousel_photo(message, bot, message.photo[-1].file_id)
        return
    # 3) Stories topik -> rasm story
    if kind == "story":
        await _handle_story_media(message, bot, "photo", message.photo[-1])
        return
    # Aks holda e'tiborsiz


async def _apply_cover(message: Message, bot: Bot, state: FSMContext):
    data = await state.get_data()
    vid = data.get("vid")
    photo = message.photo[-1]
    cover_key = f"covers/{vid}.jpg"
    cover_url = None
    if not photo.file_size or photo.file_size <= COVER_LIMIT:
        try:
            tg_file = await bot.get_file(photo.file_id)
            buf = await bot.download_file(tg_file.file_path)
            cover_url = await storage.upload_bytes(cover_key, buf.read(), "image/jpeg")
        except Exception:
            log.exception("Oblozhka yuklanmadi")

    def _cov(s):
        v = s["videos"].get(vid)
        if v and cover_url:
            v["cover_key"] = cover_key
            v["cover_url"] = cover_url
    await storage.mutate(_cov)
    await state.clear()
    await _finish_upload(bot, vid)


@router.message(UploadFlow.cover, Command("skip"))
async def on_cover_skip(message: Message, bot: Bot, state: FSMContext):
    data = await state.get_data()
    vid = data.get("vid")
    await state.clear()
    await _finish_upload(bot, vid)


async def _finish_upload(bot: Bot, vid: str):
    """Video oqimi (opisaniya/oblozhka) tugadi -> vaqt tanlash xabari."""
    await _finish_item(bot, vid, "📦 Zapasда.")


async def _finish_item(bot: Bot, vid: str, header: str):
    """Har qanday element (video/carusel/story) uchun vaqt tanlash xabarini yuboradi."""
    state = await storage.get_state()
    v = state["videos"].get(vid)
    if not v:
        return
    kind = v.get("kind", "video")
    # Carusel/story uchun opisaniyani reply orqali olish mumkin
    cap_hint = ""
    if kind in ("carousel", "story"):
        cap_hint = "\n📝 Opisaniya uchun shu xabарга <b>reply</b> qilib yozing (ixtiyoriy)."
    text = (
        f"{header} Qaysi vaqtда qo'yilsin?\n"
        "⏰ Pastdagi tugмadan default vaqtни tanlang, "
        "yoki boshqa vaqt uchun shu xabарга <b>reply</b> qilib vaqt yozing "
        "(masalan <code>21:30</code> yoki <code>21.12 21:30</code>)."
        f"{cap_hint}"
    )
    try:
        sent = await bot.send_message(
            v["chat_id"], text,
            reply_to_message_id=v["message_id"],
            message_thread_id=v.get("thread_id"),
            reply_markup=_time_kb(vid),
        )

        def _sm(s):
            s["videos"][vid]["status_msg_id"] = sent.message_id
        await storage.mutate(_sm)
    except Exception:
        log.exception("Holat xabari yuborilmadi")


# ---------------- CARUSEL (albom) ----------------

async def _collect_carousel_photo(message: Message, bot: Bot, file_id: str):
    """Carusel topikдаги rasmlarni media_group_id bo'yicha yig'adi (debounce).
    Rasm photo yoki fayl (document) ko'rinishida kelishi mumkin — file_id uzatiladi."""
    mgid = message.media_group_id or f"solo-{message.message_id}"
    buf = _albums.get(mgid)
    if buf is None:
        buf = {"photos": [], "first": message, "task": None}
        _albums[mgid] = buf
    buf["photos"].append(file_id)
    if buf["task"]:
        buf["task"].cancel()
    buf["task"] = asyncio.create_task(_finalize_carousel(mgid, bot))


async def _finalize_carousel(mgid: str, bot: Bot):
    try:
        await asyncio.sleep(2.0)  # albom to'liq kelishini kutamiz
    except asyncio.CancelledError:
        return
    buf = _albums.pop(mgid, None)
    if not buf or not buf["photos"]:
        return
    first = buf["first"]
    file_ids = buf["photos"]
    vid = _short_id()
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    images = []
    for i, fid in enumerate(file_ids):
        url = None
        try:
            f = await bot.get_file(fid)
            b = await bot.download_file(f.file_path)
            jpg = _to_jpeg(b.read())  # IG faqat JPEG; PNG/webp -> JPEG
            key = f"carousel/{today}/{vid}_{i}.jpg"
            url = await storage.upload_bytes(key, jpg, "image/jpeg")
        except Exception:
            log.exception("Carusel rasm yuklanmadi")
        if url:
            # Document file_id photo sifatida ishlamaydi -> albomда URL ishlatamiz
            images.append({"public_url": url})

    channel_id, ig_user_id = _route_targets(first.message_thread_id)
    record = {
        "id": vid,
        "kind": "carousel",
        "channel_id": channel_id,
        "ig_user_id": ig_user_id,
        "images": images,
        "caption": "",
        "status": "reserve",
        "uploaded_by": _uploader(first),
        "uploaded_at": datetime.now(config.TZ).isoformat(),
        "chat_id": first.chat.id,
        "message_id": first.message_id,
        "thread_id": first.message_thread_id,
        "status_msg_id": None,
        "scheduled_at": None,
        "posted_at": None,
        "results": {},
    }

    def _add(s):
        s["videos"][vid] = record
    await storage.mutate(_add)
    await _finish_item(bot, vid, f"🖼 Carusel qabul qilindi — {len(images)} ta rasm.")


# ---------------- STORIES ----------------

async def _handle_story_media(message: Message, bot: Bot, media_kind: str, media):
    """Stories topik: video yoki rasm -> story (IG Story + TG)."""
    vid = _short_id()
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    ext = "mp4" if media_kind == "video" else "jpg"
    ctype = "video/mp4" if media_kind == "video" else "image/jpeg"
    key = f"stories/{today}/{vid}.{ext}"
    public_url = None
    telegram_only = False
    size = getattr(media, "file_size", 0) or 0

    if size and size <= TG_DOWNLOAD_LIMIT:
        try:
            f = await bot.get_file(media.file_id)
            b = await bot.download_file(f.file_path)
            raw = b.read()
            if media_kind == "photo":
                raw = _to_jpeg(raw)  # IG Story faqat JPEG
            public_url = await storage.upload_bytes(key, raw, ctype)
        except Exception:
            log.exception("Story R2'ga yuklanmadi")
            telegram_only = True
    elif media_kind == "video" and userbot.enabled():
        data = await userbot.download_large(message.chat.id, message.message_id)
        if data:
            try:
                public_url = await storage.upload_bytes(key, data, ctype)
            except Exception:
                telegram_only = True
        else:
            telegram_only = True
    else:
        telegram_only = True

    channel_id, ig_user_id = _route_targets(message.message_thread_id)
    record = {
        "id": vid,
        "kind": "story",
        "channel_id": channel_id,
        "ig_user_id": ig_user_id,
        "media_kind": media_kind,  # 'video' | 'photo'
        "public_url": public_url,
        "telegram_file_id": media.file_id,
        "telegram_only": telegram_only,
        "caption": "",
        "status": "reserve",
        "uploaded_by": _uploader(message),
        "uploaded_at": datetime.now(config.TZ).isoformat(),
        "chat_id": message.chat.id,
        "message_id": message.message_id,
        "thread_id": message.message_thread_id,
        "status_msg_id": None,
        "scheduled_at": None,
        "posted_at": None,
        "results": {},
    }

    def _add(s):
        s["videos"][vid] = record
    await storage.mutate(_add)
    note = "\n⚠️ 20MB dan katta — IG Story'ga chiqmaydi." if telegram_only else ""
    await _finish_item(bot, vid, f"📸 Story qabul qilindi ({media_kind}).{note}")


# ---------------- 4) VAQT BERISH (reply) ----------------

@router.message(StateFilter(None), F.reply_to_message & F.text)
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
        # Vaqt emas. Carusel/story bo'lsa — opisaniya deb qabul qilamiz.
        if target.get("kind") in ("carousel", "story") and target.get("status") == "reserve":
            vid = target["id"]

            def _cap(s):
                v = s["videos"].get(vid)
                if v:
                    v["caption"] = message.text
            await storage.mutate(_cap)
            await message.reply("📝 Opisaniya saqlandi. Endi vaqtни tanlang (⏰ tugма yoki reply).")
        return

    await _schedule_and_confirm(bot, target, dt)


_KIND_LABEL = {"video": "📹 Video", "carousel": "🖼 Carusel", "story": "📸 Story"}


async def _schedule_and_confirm(bot: Bot, target: dict, dt: datetime):
    """Tanlangan vaqtни yozib, adminга tasdiqга yuboradi. Tugma ham, reply ham ishlatadi."""
    vid = target["id"]
    time_str = dt.strftime("%d.%m %H:%M")
    link = _msg_link(target["chat_id"], target["message_id"], target.get("thread_id"))
    label = _KIND_LABEL.get(target.get("kind", "video"), "📹 Post")

    confirm_refs = []
    text = (f"{label} tasdiqга:\n"
            f"👤 {target.get('uploaded_by') or '—'}\n"
            f"📝 {(target.get('caption') or '—')[:120]}\n"
            f"🕒 <b>{time_str}</b> da qo'yilmoqchi.\n\n"
            f"Qo'yilsinmi? (bosmasangiz qo'yilmaydi)")
    for admin_id in config.ADMIN_IDS:
        try:
            m = await bot.send_message(admin_id, text, reply_markup=_confirm_kb(vid, link))
            confirm_refs.append({"chat_id": m.chat.id, "message_id": m.message_id})
        except Exception:
            log.warning("Admin %s lichkasiga yuborilmadi (botга /start bosmagan)", admin_id)

    def _sched(s):
        v = s["videos"].get(vid)
        if v:
            v["scheduled_at"] = dt.isoformat()
            v["status"] = "pending"
            v["confirm_refs"] = confirm_refs
    await storage.mutate(_sched)

    try:
        if confirm_refs:
            await bot.edit_message_text(chat_id=target["chat_id"], message_id=target["status_msg_id"],
                                        text=f"🕒 <b>{time_str}</b> — adminга tasdiqга yuborildi.")
        else:
            await bot.edit_message_text(chat_id=target["chat_id"], message_id=target["status_msg_id"],
                                        text=f"🕒 <b>{time_str}</b> da qo'yilsinmi?", reply_markup=_confirm_kb(vid))
    except Exception:
        pass


# ------- Default vaqt tugmasi bosilganda -------
@router.callback_query(F.data.startswith("deft:"))
async def cb_deftime(cq: CallbackQuery, bot: Bot):
    try:
        _, vid, t = cq.data.split(":", 2)  # "deft:<vid>:HH:MM"
    except ValueError:
        await cq.answer()
        return
    state = await storage.get_state()
    target = state["videos"].get(vid)
    if not target:
        await cq.answer("Topilmadi", show_alert=True)
        return
    dt = timeparse.parse_schedule(t, datetime.now(config.TZ))
    if not dt:
        await cq.answer("Vaqt xato", show_alert=True)
        return
    await cq.answer(f"⏰ {dt.strftime('%d.%m %H:%M')} tanlandi")
    await _schedule_and_confirm(bot, target, dt)


# ---------------- 5) TASDIQ ----------------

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


# ------- Videoni butunlay bekor qilish (otmen) -------
@router.callback_query(F.data.startswith("cancel:"))
async def cb_cancel(cq: CallbackQuery, bot: Bot):
    vid = cq.data.split(":", 1)[1]
    state = await storage.get_state()
    v = state["videos"].get(vid)
    if not v:
        await cq.answer("Topilmadi", show_alert=True)
        return

    def _cancel(s):
        vv = s["videos"].get(vid)
        if vv:
            vv["status"] = "cancelled"
            vv["scheduled_at"] = None
    await storage.mutate(_cancel)

    # Adminга yuborilgan tasdiq xabarlarини tozalash
    for ref in v.get("confirm_refs", []):
        try:
            await bot.edit_message_text(chat_id=ref["chat_id"], message_id=ref["message_id"],
                                        text="🗑 Bekor qilindi.")
        except Exception:
            pass
    # Guruhдаги holat xabarини yangilash
    try:
        await cq.message.edit_text("🗑 Video bekor qilindi — joylanmaydi.")
    except Exception:
        pass
    await cq.answer("Bekor qilindi 🗑")


# ---------------- ADMIN buyruqlar ----------------

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    if _is_admin(message.from_user.id):
        await message.reply(await reports.build_daily())
    else:
        await message.reply("Salom! Tayyor kontentни shu topikга tashlang — bot qabul qiladi.")


@router.message(Command("hisobot"))
async def cmd_report(message: Message):
    if _is_admin(message.from_user.id):
        await message.reply(await reports.build_daily())


@router.message(Command("id"))
async def cmd_id(message: Message, bot: Bot):
    """Topik (thread) ID ni ko'rsatadi — har topikда yozib, ID larni bilib olish uchun."""
    tid = message.message_thread_id
    text = (
        "📍 <b>Topik ma'lumoti</b>\n"
        f"Chat ID: <code>{message.chat.id}</code>\n"
        f"Topik (thread) ID: <code>{tid if tid is not None else 'yo‘q (General)'}</code>\n\n"
        "Shu ID ni Claude'ga yuboring — topikni formatга bog'laymiz."
    )
    # Javobni aniq shu topikга yuboramiz (message_thread_id bilan)
    try:
        await bot.send_message(message.chat.id, text, message_thread_id=tid)
    except Exception:
        log.exception("/id javobi yuborilmadi (thread=%s)", tid)
        try:
            await message.answer(text)
        except Exception:
            log.exception("/id javobi butunlay yuborilmadi")


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    router.message.outer_middleware(_LogMiddleware())
    dp.include_router(router)
    return dp
