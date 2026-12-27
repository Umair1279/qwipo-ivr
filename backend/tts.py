"""Speech synthesis shared by the browser simulator and real phone calls.

Provider order:
  1. Sarvam AI Bulbul, if SARVAM_API_KEY is set
  2. Microsoft neural voices via edge-tts (free, no key): Neerja (en-IN), Shruti (te-IN), Swara (hi-IN)
  3. gTTS as a last resort so the demo never goes silent

Every prompt the IVR speaks is registered as a clip (hash of language + text). Phone
providers fetch clips by URL (/api/audio/<key>.mp3); results are cached in memory and on
disk, and synthesis starts in the background as soon as the prompt is created so the audio
is usually ready before Twilio asks for it.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import threading
import urllib.error
import urllib.request
from collections import OrderedDict
from typing import Optional

from . import db

log = logging.getLogger("tts")

SARVAM_URL = "https://api.sarvam.ai/text-to-speech"
LOCALE = {"en": "en-IN", "te": "te-IN", "hi": "hi-IN"}

_mem: "OrderedDict[str, bytes]" = OrderedDict()
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_last_provider: dict[str, str] = {}


def sarvam_enabled() -> bool:
    return bool(os.environ.get("SARVAM_API_KEY"))


EDGE_VOICES = {
    "en": os.environ.get("EDGE_VOICE_EN", "en-IN-NeerjaNeural"),
    "te": os.environ.get("EDGE_VOICE_TE", "te-IN-ShrutiNeural"),
    "hi": os.environ.get("EDGE_VOICE_HI", "hi-IN-SwaraNeural"),
}


def server_voice_enabled() -> bool:
    """Phone calls and the simulator use our own neural audio unless VOICE_MODE=builtin."""
    return os.environ.get("VOICE_MODE", "neural") != "builtin"


def provider_name() -> str:
    return "Sarvam AI Bulbul" if sarvam_enabled() else "Microsoft neural (Neerja · Shruti · Swara)"


def clip_key(lang: str, text: str) -> str:
    return hashlib.sha256(f"{lang}|{text}".encode()).hexdigest()[:24]


def _cache_dir() -> str:
    d = os.path.join(os.path.dirname(os.path.abspath(db.DATABASE_PATH)), "tts_cache")
    os.makedirs(d, exist_ok=True)
    return d


def register(lang: str, text: str, prefetch: bool = True) -> str:
    """Remember a clip so it can be fetched by key; optionally synthesise it in the background."""
    key = clip_key(lang, text)
    with db.get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO tts_clips (key, lang, text, created_at) VALUES (?,?,?,?)",
                     (key, lang, text, db.now_iso()))
    if prefetch and key not in _mem:
        threading.Thread(target=_safe_get, args=(key,), daemon=True).start()
    return key


def lookup(key: str) -> Optional[tuple[str, str]]:
    with db.get_conn() as conn:
        r = conn.execute("SELECT lang, text FROM tts_clips WHERE key = ?", (key,)).fetchone()
    return (r["lang"], r["text"]) if r else None


def _safe_get(key: str) -> None:
    try:
        get_audio(key)
    except Exception as e:  # background prefetch must never crash anything
        log.warning("prefetch failed for %s: %s", key, e)


def get_audio(key: str) -> Optional[bytes]:
    """MP3 bytes for a registered clip, synthesising once and caching."""
    if key in _mem:
        _mem.move_to_end(key)
        return _mem[key]
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:  # concurrent requests for the same clip synthesise it only once
        if key in _mem:
            return _mem[key]
        path = os.path.join(_cache_dir(), f"{key}.mp3")
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
        else:
            found = lookup(key)
            if not found:
                return None
            data = synthesize(*found)
            # only persist high-quality audio, so adding a Sarvam key later replaces fallback clips
            if _last_provider.get(key) in ("sarvam", "edge"):
                with open(path, "wb") as f:
                    f.write(data)
        _mem[key] = data
        while len(_mem) > 400:
            _mem.popitem(last=False)
        return data


def synthesize(lang: str, text: str) -> bytes:
    key = clip_key(lang, text)
    if sarvam_enabled():
        try:
            data = _sarvam(lang, text)
            _last_provider[key] = "sarvam"
            return data
        except Exception as e:
            log.warning("Sarvam TTS failed (%s); trying neural fallback", e)
    try:
        data = _edge(lang, text)
        _last_provider[key] = "edge"
        return data
    except Exception as e:
        log.warning("edge-tts failed (%s); falling back to gTTS", e)
    data = _gtts(lang, text)
    _last_provider[key] = "gtts"
    return data


def _sarvam(lang: str, text: str) -> bytes:
    body = {
        "text": text[:2500],
        "language_code": LOCALE.get(lang, "en-IN"),
        "model": os.environ.get("SARVAM_MODEL", "bulbul:v3"),
        "speaker": os.environ.get("SARVAM_SPEAKER", "priya"),
        "pace": float(os.environ.get("SARVAM_PACE", "1.0")),
        "speech_sample_rate": 22050,
        "output_audio_codec": "mp3",
    }
    req = urllib.request.Request(
        SARVAM_URL, data=json.dumps(body).encode(), method="POST",
        headers={"api-subscription-key": os.environ["SARVAM_API_KEY"], "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from None
    audios = payload.get("audios") or []
    if not audios:
        raise RuntimeError("no audio in response")
    return b"".join(base64.b64decode(a) for a in audios)


def _edge(lang: str, text: str) -> bytes:
    import edge_tts

    async def run() -> bytes:
        out = bytearray()
        async for chunk in edge_tts.Communicate(text, EDGE_VOICES.get(lang, EDGE_VOICES["en"])).stream():
            if chunk["type"] == "audio":
                out.extend(chunk["data"])
        return bytes(out)

    data = asyncio.run(asyncio.wait_for(run(), timeout=20))
    if len(data) < 1000:
        raise RuntimeError("empty audio")
    return data


def _gtts(lang: str, text: str) -> bytes:
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(text=text, lang=lang, tld="co.in").write_to_fp(buf)
    return buf.getvalue()
