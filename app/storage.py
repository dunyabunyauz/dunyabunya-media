"""Cloudflare R2 bilan ishlash: video yuklash + holat (state.json).

Render tekin servisda disk doimiy emas, shuning uchun hamma narsa R2'da saqlanadi:
  - videolar:  videos/<sana>/<id>.mp4
  - oblojkalar: covers/<id>.jpg
  - holat:      state.json   (zapasdagi videolar, rejalashtirilgan postlar, sanoqlar)
"""
import asyncio
import json
import logging
from datetime import datetime

import boto3
from botocore.config import Config

from . import config

log = logging.getLogger("storage")

STATE_KEY = "state.json"
_EMPTY_STATE = {"videos": {}, "version": 1}

_s3 = None
_lock = asyncio.Lock()
_state_cache: dict | None = None


def _client():
    global _s3
    if _s3 is None:
        _s3 = boto3.client(
            "s3",
            endpoint_url=config.R2_ENDPOINT,
            aws_access_key_id=config.R2_ACCESS_KEY_ID,
            aws_secret_access_key=config.R2_SECRET_ACCESS_KEY,
            config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
            region_name="auto",
        )
    return _s3


# ---------------- Video / fayl ----------------

async def upload_bytes(key: str, data: bytes, content_type: str) -> str:
    """Faylni R2'ga yuklaydi va public URL qaytaradi."""
    def _put():
        _client().put_object(Bucket=config.R2_BUCKET, Key=key, Body=data, ContentType=content_type)
    await asyncio.to_thread(_put)
    return public_url(key)


async def download_bytes(key: str) -> bytes:
    def _get():
        obj = _client().get_object(Bucket=config.R2_BUCKET, Key=key)
        return obj["Body"].read()
    return await asyncio.to_thread(_get)


def public_url(key: str) -> str:
    if config.R2_PUBLIC_BASE_URL:
        return f"{config.R2_PUBLIC_BASE_URL}/{key}"
    return key  # public URL sozlanmagan bo'lsa, faqat key


# ---------------- Holat (state.json) ----------------

async def _load_state() -> dict:
    global _state_cache
    if _state_cache is not None:
        return _state_cache
    def _get():
        try:
            obj = _client().get_object(Bucket=config.R2_BUCKET, Key=STATE_KEY)
            return json.loads(obj["Body"].read())
        except _client().exceptions.NoSuchKey:
            return dict(_EMPTY_STATE)
        except Exception as e:  # birinchi ishga tushishda bucket bo'sh bo'lishi mumkin
            log.warning("state.json o'qilmadi (%s), bo'sh holat ishlatiladi", e)
            return dict(_EMPTY_STATE)
    _state_cache = await asyncio.to_thread(_get)
    _state_cache.setdefault("videos", {})
    return _state_cache


async def _save_state() -> None:
    def _put():
        _client().put_object(
            Bucket=config.R2_BUCKET,
            Key=STATE_KEY,
            Body=json.dumps(_state_cache, ensure_ascii=False, indent=2).encode(),
            ContentType="application/json",
        )
    await asyncio.to_thread(_put)


async def get_state() -> dict:
    async with _lock:
        return await _load_state()


async def mutate(fn):
    """fn(state) -> natija. O'zgarish R2'ga saqlanadi."""
    async with _lock:
        state = await _load_state()
        result = fn(state)
        await _save_state()
        return result
