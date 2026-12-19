"""Facebook Page'ga video post — Graph API. Meta videoni R2 URL'dan o'zi oladi."""
import logging

import httpx

from .. import config

log = logging.getLogger("pub.facebook")


async def post(video: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
            r = await client.post(
                f"{config.META_BASE}/{config.FB_PAGE_ID}/videos",
                data={
                    "file_url": video["public_url"],
                    "description": video.get("caption") or "",
                    "access_token": config.META_PAGE_ACCESS_TOKEN,
                },
            )
            r.raise_for_status()
            return {"ok": True, "video_id": r.json().get("id")}
    except httpx.HTTPStatusError as e:
        log.exception("FB post xato")
        try:
            return {"ok": False, "error": str(e.response.json())}
        except Exception:
            return {"ok": False, "error": e.response.text}
    except Exception as e:
        log.exception("FB post xato")
        return {"ok": False, "error": str(e)}
