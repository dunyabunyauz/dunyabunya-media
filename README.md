# dunyabunya-media

dunyabunya SMM avtopost boti. Mobilograflardan video qabul qiladi, zapasni sanaydi,
admin tanlagan videoni belgilangan vaqtda **Telegram kanal, Instagram Reels, Instagram Story,
Facebook Page va YouTube**'ga avtomatik joylaydi. AI ishlatmaydi — Render tekin serverda 24/7.

## Qanday ishlaydi

1. Mobilograflar tayyor videolarni botga (yoki media guruhga) tashlaydi → zapasga tushadi.
2. Admin `/panel` bosadi → bugungi sanoqlarni ko'radi, qaysi videoni qo'yishni tanlaydi, vaqt beradi.
3. Belgilangan soatda bot videoni 4 platformaga o'zi joylaydi.
4. Har kuni ertalab 09:10 da "Media Dunyabunya" guruhiga hisobot chiqadi.

## Texnologiya

- Python + FastAPI (web service) + aiogram (bot) + APScheduler (vaqt)
- Cloudflare R2 — videolar va holat (`state.json`) saqlanadi (Render diski doimiy emas)
- Meta Graph API (IG/FB), YouTube Data API (YT), Telegram Bot API
- `/ping` endpoint — ping robot uyg'oq tutadi

## Render'ga deploy

1. **Render → New → Web Service** → shu GitHub reposini ulang.
2. Sozlamalar (yoki `render.yaml` o'zi oladi):
   - Runtime: Python
   - Build: `pip install -r requirements.txt`
   - Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - Plan: **Free**
3. **Environment** bo'limiga `.env.example` dagi kalitlarni kiriting (qiymatlarini real qiymat bilan).
4. Deploy tugagach URL chiqadi: `https://dunyabunya-media.onrender.com`

## Uxlamasligi uchun (ping robot)

Render tekin servis 15 daqiqa jim tursa uxlaydi. Shuni oldini olish uchun:

- [cron-job.org](https://cron-job.org) yoki [UptimeRobot](https://uptimerobot.com) (tekin) ga kiring
- Har **10 daqiqada** shu manzilga so'rov yuboradigan qiling:
  `https://dunyabunya-media.onrender.com/ping`

## Kalitlarni qayerdan olish

| Kalit | Qayerdan |
|---|---|
| `TELEGRAM_BOT_TOKEN` | @BotFather |
| `ADMIN_IDS` | @userinfobot (sizning Telegram ID) |
| `TELEGRAM_CHANNEL_ID`, `MEDIA_GROUP_ID`, `REPORT_GROUP_ID` | kanal/guruh ID (botni admin qiling) |
| `R2_*` | Cloudflare → R2 → bucket + API token |
| `IG_USER_ID`, `FB_PAGE_ID`, `META_PAGE_ACCESS_TOKEN` | Meta Graph API (dunyabunya bot app) |
| `YOUTUBE_*` | Google Cloud → YouTube Data API v3 → OAuth |

## Eslatma

- Telegram Bot API faqat **20MB** gacha fayl yuklab oladi. Undan katta video hozircha
  faqat Telegram kanalga chiqadi. Keyingi versiyada katta fayllar uchun to'g'ridan-to'g'ri
  yuklash (userbot yoki web-upload) qo'shamiz.
- IG/FB uchun videolar R2 **public URL** orqali olinadi — `R2_PUBLIC_BASE_URL` sozlangan bo'lsin.
