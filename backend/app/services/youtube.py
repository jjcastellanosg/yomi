"""Fetch a YouTube video's caption track as plain text.

This is the one feature that reaches the network: it pulls a video's existing
captions (creator-uploaded or auto-generated) from YouTube's public transcript
endpoint via `youtube-transcript-api`. No video/audio is downloaded, no API key
is used, and the transcript is analyzed locally like any other pasted text.

`transcript(url)` returns a dict with the joined text and some metadata, or
`{"error": "..."}` with a human-readable reason the caller can surface.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import (
    CouldNotRetrieveTranscript,
    InvalidVideoId,
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

# A YouTube video id is exactly 11 chars from this alphabet.
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

_WATCH_PREFIXES = ("/embed/", "/shorts/", "/v/", "/live/")
_YT_HOSTS = {"youtube.com", "m.youtube.com", "music.youtube.com"}


def extract_video_id(url_or_id: str | None) -> str | None:
    """Pull the 11-char video id from a YouTube URL (or a bare id)."""
    s = (url_or_id or "").strip()
    if not s:
        return None
    if _ID_RE.match(s):
        return s
    try:
        u = urlparse(s if "//" in s else f"https://{s}")
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    if host == "youtu.be":
        seg = u.path.lstrip("/").split("/", 1)[0]
        return seg if _ID_RE.match(seg) else None
    if host in _YT_HOSTS:
        if u.path == "/watch":
            v = parse_qs(u.query).get("v", [None])[0]
            return v if v and _ID_RE.match(v) else None
        for prefix in _WATCH_PREFIXES:
            if u.path.startswith(prefix):
                seg = u.path[len(prefix) :].split("/", 1)[0]
                return seg if _ID_RE.match(seg) else None
    return None


def _is_english(code: str) -> bool:
    return code == "en" or code.startswith("en-")


def _auto_rank(track) -> tuple[int, int]:
    """Sort key for auto-selection: non-English first, then human-made first.

    A learner usually imports a foreign video to study *that* language, and when
    YouTube offers an English track alongside it, the English one is almost always
    the machine translation — so prefer the non-English track by default.
    """
    return (1 if _is_english(track.language_code) else 0, 1 if track.is_generated else 0)


def transcript(url: str, languages: list[str] | None = None) -> dict:
    """Fetch a video's caption track as cleaned plain text.

    If `languages` is given (an explicit user choice), that language wins.
    Otherwise a non-English track is preferred (see `_auto_rank`). The result
    includes every available language so the caller can offer a picker.

    Returns {"video_id", "text", "language", "generated", "segments", "available"}
    on success, or {"error": "<reason>"} on any failure.
    """
    vid = extract_video_id(url)
    if not vid:
        return {"error": "That doesn't look like a YouTube URL."}

    api = YouTubeTranscriptApi()
    try:
        tl = api.list(vid)
        tracks = list(tl)
        if not tracks:
            return {"error": "This video has no captions available."}

        track = None
        if languages:  # explicit user choice: honour it exactly if present
            wanted = [str(c) for c in languages if c]
            track = next((t for t in tracks if t.language_code in wanted), None)
        if track is None:  # auto: non-English, human-made first
            track = sorted(tracks, key=_auto_rank)[0]

        available = [
            {
                "code": t.language_code,
                "name": t.language,
                "generated": bool(t.is_generated),
            }
            for t in tracks
        ]
        fetched = track.fetch()
    except (TranscriptsDisabled, NoTranscriptFound):
        return {"error": "This video has no captions, or transcripts are disabled."}
    except (VideoUnavailable, InvalidVideoId):
        return {"error": "That video could not be found or is unavailable."}
    except (RequestBlocked, IpBlocked):
        return {
            "error": "YouTube is rate-limiting transcript requests right now. "
            "Try again in a little while."
        }
    except CouldNotRetrieveTranscript as exc:
        return {"error": f"Could not fetch the transcript: {exc}"}
    except Exception as exc:  # network error, parsing change, etc.
        return {"error": f"Transcript fetch failed: {exc}"}

    snippets = list(fetched)
    text = " ".join(s.text.replace("\n", " ") for s in snippets if s.text.strip())
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return {"error": "The caption track for this video is empty."}
    return {
        "video_id": vid,
        "text": text,
        "language": getattr(track, "language_code", None),
        "generated": bool(getattr(track, "is_generated", False)),
        "segments": len(snippets),
        "available": available,
    }
