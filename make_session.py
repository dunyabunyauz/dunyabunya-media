"""Userbot uchun SESSION STRING yaratish (bir martalik, Mac'да ishga tushiriladi).

Ishga tushirish:
    pip install pyrogram tgcrypto
    python make_session.py

So'raydi: API ID, API HASH (my.telegram.org'dan), telefon raqam, va Telegram'ga kelgan kod.
Oxirida uzun SESSION STRING chiqadi — uni Render'ga TG_SESSION_STRING qilib qo'yasiz.
Bu string sizning akkauntingiz kaliti — hech kimga bermang, chatga yozmang!
"""
import asyncio

from pyrogram import Client


async def main():
    api_id = int(input("API ID: ").strip())
    api_hash = input("API HASH: ").strip()
    async with Client(":memory:", api_id=api_id, api_hash=api_hash) as app:
        s = await app.export_session_string()
        me = await app.get_me()
        print("\n==================== SESSION STRING ====================\n")
        print(s)
        print("\n=======================================================")
        print(f"Akkaunt: {me.first_name} (@{me.username})")
        print("Yuqoridagi stringni Render'ga TG_SESSION_STRING qilib qo'ying.")


if __name__ == "__main__":
    asyncio.run(main())
