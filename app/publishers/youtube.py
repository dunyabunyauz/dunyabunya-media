"""YouTube'ga video yuklash — Data API v3 (OAuth refresh token).
YouTube URL'dan olmaydi, shuning uchun R2'dan yuklab, bytes bilan uploads qilamiz."""
import asyncio
import io
import logging
import os
import tempfile

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .. import config, storage

log = logging.getLogger("pub.youtube")

_TOKEN_URI = "https://oauth2.googleapis.com/token"


def _service():
    creds = Credentials(
        token=None,
        refresh_token=config.YOUTUBE_REFRESH_TOKEN,
        token_uri=_TOKEN_URI,
        client_id=config.YOUTUBE_CLIENT_ID,
        client_secret=config.YOUTUBE_CLIENT_SECRET,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _upload_sync(path: str, title: str, description: str) -> str:
    youtube = _service()
    body = {
        "snippet": {"title": title[:95] or "dunyabunya", "description": description, "categoryId": "26"},
        "status": {"privacyStatus": config.YOUTUBE_PRIVACY, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(path, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]


async def post(video: dict) -> dict:
    tmp_path = None
    try:
        data = await storage.download_bytes(video["r2_key"])
        fd, tmp_path = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        caption = video.get("caption") or "dunyabunya"
        title = caption.split("\n")[0][:95] or "dunyabunya"
        vid = await asyncio.to_thread(_upload_sync, tmp_path, title, caption)
        return {"ok": True, "video_id": vid, "url": f"https://youtu.be/{vid}"}
    except Exception as e:
        log.exception("YouTube post xato")
        return {"ok": False, "error": str(e)}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
