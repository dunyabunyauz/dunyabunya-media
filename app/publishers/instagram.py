"""Instagram Reels va Story — Meta Graph API orqali.
Meta videoni R2 public URL'dan o'zi yuklab oladi, shuning uchun bizning trafik ~0."""
import asyncio
import logging

import httpx

from .. import config

log = logging.getLogger("pub.instagram")

_TIMEOUT = httpx.Timeout(60.0)


async def _create_container(client: httpx.AsyncClient, ig: str, params: dict) -> str:
    r = await client.post(f"{config.META_BASE}/{ig}/media", data=params)
    r.raise_for_status()
    return r.json()["id"]


async def _wait_ready(client: httpx.AsyncClient, container_id: str, tries: int = 30) -> None:
    """Video qayta ishlanishini kutamiz (FINISHED bo'lguncha)."""
    for _ in range(tries):
        r = await client.get(
            f"{config.META_BASE}/{container_id}",
            params={"fields": "status_code,status", "access_token": config.META_PAGE_ACCESS_TOKEN},
        )
        r.raise_for_status()
        status = r.json().get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"IG container ERROR: {r.json().get('status')}")
        await asyncio.sleep(5)
    raise TimeoutError("IG video qayta ishlanmadi (timeout)")


async def _publish(client: httpx.AsyncClient, ig: str, creation_id: str) -> str:
    r = await client.post(
        f"{config.META_BASE}/{ig}/media_publish",
        data={"creation_id": creation_id, "access_token": config.META_PAGE_ACCESS_TOKEN},
    )
    r.raise_for_status()
    return r.json()["id"]


async def post_reel(video: dict) -> dict:
    ig = video.get("ig_user_id") or config.IG_USER_ID
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            params = {
                "media_type": "REELS",
                "video_url": video["public_url"],
                "caption": video.get("caption") or "",
                "access_token": config.META_PAGE_ACCESS_TOKEN,
            }
            if video.get("cover_url"):
                params["cover_url"] = video["cover_url"]
            container = await _create_container(client, ig, params)
            await _wait_ready(client, container)
            media_id = await _publish(client, ig, container)
            return {"ok": True, "media_id": media_id}
    except Exception as e:
        log.exception("IG Reels post xato")
        return {"ok": False, "error": _err(e)}


async def post_story(item: dict) -> dict:
    if not item.get("public_url"):
        return {"ok": False, "error": "IG Story uchun public_url yo'q (fayl katta edi)"}
    ig = item.get("ig_user_id") or config.IG_USER_ID
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            params = {"media_type": "STORIES", "access_token": config.META_PAGE_ACCESS_TOKEN}
            if item.get("media_kind") == "photo":
                params["image_url"] = item["public_url"]
            else:
                params["video_url"] = item["public_url"]
            container = await _create_container(client, ig, params)
            await _wait_ready(client, container)
            media_id = await _publish(client, ig, container)
            return {"ok": True, "media_id": media_id}
    except Exception as e:
        log.exception("IG Story post xato")
        return {"ok": False, "error": _err(e)}


async def post_carousel(item: dict) -> dict:
    """Carusel: bir nechta rasmdan bitta IG post (2-10 ta)."""
    images = [img for img in (item.get("images") or []) if img.get("public_url")]
    if len(images) < 2:
        return {"ok": False, "error": "IG carusel uchun kamida 2 ta (public_url'li) rasm kerak"}
    ig = item.get("ig_user_id") or config.IG_USER_ID
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            children = []
            for img in images[:10]:
                cid = await _create_container(client, ig, {
                    "image_url": img["public_url"],
                    "is_carousel_item": "true",
                    "access_token": config.META_PAGE_ACCESS_TOKEN,
                })
                children.append(cid)
            container = await _create_container(client, ig, {
                "media_type": "CAROUSEL",
                "children": ",".join(children),
                "caption": item.get("caption") or "",
                "access_token": config.META_PAGE_ACCESS_TOKEN,
            })
            await _wait_ready(client, container)
            media_id = await _publish(client, ig, container)
            return {"ok": True, "media_id": media_id}
    except Exception as e:
        log.exception("IG Carousel post xato")
        return {"ok": False, "error": _err(e)}


def _err(e: Exception) -> str:
    if isinstance(e, httpx.HTTPStatusError):
        try:
            return str(e.response.json())
        except Exception:
            return e.response.text
    return str(e)
