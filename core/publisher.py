"""Publishing a finished video on TikTok through Zernio (its TikTok app is approved, a personal app may only post in
private). The account is linked by the person on zernio.com; only the key is known here, from ZERNIO_API_KEY.

Another service only needs the same four methods: account, publish, look, stats.
Docs: https://docs.zernio.com/platforms/tiktok/posts, /posts/get-post, /guides/media-uploads, /analytics/get-analytics
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CAPTION_MAX = 2200
FILE_MAX = 287_600_000                  # bytes, TikTok's limit through this service
KINDS = {".mp4": "video/mp4", ".mov": "video/quicktime"}
NO_USE = {"auth_expired", "user_content", "user_abuse", "account_issue"}      # another try would fail the same way


class PublishError(Exception):
    def __init__(self, text: str, again: bool = True):
        super().__init__(text)
        self.again = again


def caption_of(caption: str, comment: str) -> str:
    """The text of the post. The sources go with it when they fit: nobody is there to pin a comment."""
    caption = re.sub(r"[^.!?\n]*commentaire épinglé[^.!?\n]*[.!?]?", "", caption.strip()).strip()
    comment = comment.strip()
    if comment and not re.search(r"\bsources?\s*:", caption, re.I) and len(caption) + len(comment) + 2 <= CAPTION_MAX:
        tags = re.search(r"(\s*#[\wÀ-ÿ]+)+\s*$", caption)     # the hashtags stay at the end
        cut = tags.start() if tags else len(caption)
        caption = "\n\n".join(p for p in (caption[:cut].strip(), comment, caption[cut:].strip()) if p)
    return caption


class Zernio:
    name = "Zernio"
    base = "https://zernio.com/api/v1"

    def __init__(self, key: str):
        self.key = key

    def _call(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        req = urllib.request.Request(f"{self.base}/{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                                              "User-Agent": "Eterland", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as err:
            try:
                data = json.loads(err.read())
            except ValueError:
                data = {}
            known = (data.get("details") or {}).get("existingPostId") if isinstance(data.get("details"), dict) else None
            if err.code == 409 and known:               # already received: this is the same post
                return {"post": {"_id": known}}
            why = str(data.get("error") or data.get("message") or f"erreur {err.code}")[:160]
            if err.code == 401:
                why = "la clé du service est refusée"
            raise PublishError(f"{self.name} : {why}", err.code >= 500 or err.code in (408, 409, 429)) from None
        except (OSError, ValueError) as exc:
            raise PublishError(f"{self.name} ne répond pas ({type(exc).__name__})") from None
        return data if isinstance(data, dict) else {}

    def account(self) -> dict | None:
        """The TikTok account linked over there: {"id", "name", "followers"}."""
        found = self._call("GET", "accounts?platform=tiktok").get("accounts") or []
        a = next((a for a in found if a.get("platform") == "tiktok" and a.get("isActive") is not False), None)
        return a and {"id": str(a.get("_id") or a.get("id")), "name": str(a.get("username") or a.get("displayName") or ""),
                      "followers": a.get("followersCount")}

    def publish(self, video: Path, caption: str, key: str) -> str:
        """Sends the file, then asks for the public post. The same key never makes two posts."""
        account = self.account()
        if not account:
            raise PublishError("aucun compte TikTok n'est relié à Zernio", False)
        size, kind = video.stat().st_size, KINDS[video.suffix.lower()]
        if size > FILE_MAX:
            raise PublishError(f"vidéo trop lourde ({size // 1_000_000} Mo, 287 au plus)", False)
        place = self._call("POST", "media/presign", {"filename": video.name, "contentType": kind, "size": size})
        try:
            with video.open("rb") as f:
                put = urllib.request.Request(place["uploadUrl"], data=f, method="PUT",
                                             headers={"Content-Type": kind, "Content-Length": str(size)})
                with urllib.request.urlopen(put, timeout=900):
                    pass
        except (OSError, KeyError) as exc:
            raise PublishError(f"envoi du fichier interrompu ({type(exc).__name__})") from None
        post = self._call("POST", "posts", {
            "content": caption, "mediaItems": [{"type": "video", "url": place["publicUrl"]}],
            "platforms": [{"platform": "tiktok", "accountId": account["id"]}], "publishNow": True,
            # the last two are the person's agreement: given by the switch of the Studio
            "tiktokSettings": {"privacy_level": "PUBLIC_TO_EVERYONE", "allow_comment": True, "allow_duet": True,
                               "allow_stitch": True, "video_cover_timestamp_ms": 0, "content_preview_confirmed": True,
                               "express_consent_given": True}}, {"Idempotency-Key": key}).get("post") or {}
        found = post.get("_id") or post.get("id")
        if not found:
            raise PublishError("réponse sans numéro de publication")
        return str(found)

    def look(self, remote_id: str) -> dict:
        """{"state": waiting | published | failed, "url", "text", "again"}"""
        post = self._call("GET", f"posts/{urllib.parse.quote(remote_id)}")
        post = post.get("post") or post
        one = next((p for p in post.get("platforms") or [] if p.get("platform") == "tiktok"), {})
        state = one.get("status") or post.get("status")
        if state == "published":
            return {"state": "published", "url": str(one.get("platformPostUrl") or "")}
        if state in ("failed", "cancelled"):
            return {"state": "failed", "text": str(one.get("errorMessage") or "TikTok a refusé la vidéo")[:200],
                    "again": one.get("errorCategory") not in NO_USE}
        return {"state": "waiting"}

    def stats(self, remote_id: str) -> dict:
        data = self._call("GET", f"analytics?postId={urllib.parse.quote(remote_id)}")
        a = data.get("analytics") or next((p.get("analytics") for p in data.get("platformAnalytics") or []), None) or {}
        watched = a.get("igReelsAvgWatchTime")          # their name for TikTok too, in milliseconds
        return {**{k: a.get(k) for k in ("views", "likes", "comments", "shares", "saves", "follows")},
                "avg_s": round(watched / 1000, 1) if watched else None, "full": a.get("completionRate")}


def from_env() -> Zernio | None:
    key = os.environ.get("ZERNIO_API_KEY", "").strip()
    return Zernio(key) if key else None
