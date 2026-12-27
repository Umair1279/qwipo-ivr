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
import re
import threading
import time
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


_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")
_sarvam_slots = threading.BoundedSemaphore(int(os.environ.get("SARVAM_CONCURRENCY", "3")))


def split_for_speech(text: str, max_len: int = 600) -> list[str]:
    """Keep a whole prompt as one clip so the voice flows from sentence to sentence.

    Separate clips each start and end in silence with a falling "full stop" tone, which sounds choppy.
    Only very long text is split, at sentence ends, into pieces of at most max_len characters.
    """
    text = (text or "").strip()
    if len(text) <= max_len:
        return [text] if text else [""]
    out: list[str] = []
    buf = ""
    for sentence in (x.strip() for x in _SENTENCE_END.split(text)):
        if not sentence:
            continue
        if buf and len(buf) + 1 + len(sentence) > max_len:
            out.append(buf)
            buf = sentence
        else:
            buf = f"{buf} {sentence}".strip()
    if buf:
        out.append(buf)
    return out


# How words are written for the voice, when the on-screen spelling would be mispronounced.
# The transcript keeps the real spelling; only the text sent to the voice changes.
PRONUNCIATIONS = [
    (re.compile(r"\bQwipo\b", re.I), "Qwippo"),  # say "qui-po", not "quai-po"
]


def speech_text(text: str) -> str:
    for pattern, spoken in PRONUNCIATIONS:
        text = pattern.sub(spoken, text)
    return text


def clip_key(lang: str, text: str) -> str:
    """Key of the audio for this sentence; based on the spoken form, so a pronunciation fix makes new audio."""
    return hashlib.sha256(f"{lang}|{speech_text(text)}".encode()).hexdigest()[:24]


BUNDLED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_cache")
SARVAM_DAILY_CHARS = int(os.environ.get("SARVAM_DAILY_CHARS", "6000"))  # ~Rs 18/day at Rs 3 per 1k chars
_budget = {"day": "", "chars": 0}
_budget_lock = threading.Lock()


def voice_signature(provider: str) -> str:
    """Folder name for cached audio, so clips from different voices are never mixed."""
    if provider == "sarvam":
        model = os.environ.get("SARVAM_MODEL", "bulbul:v3").replace(":", "_")
        return f"sarvam-{model}-{os.environ.get('SARVAM_SPEAKER', 'priya')}"
    return provider


def preferred_provider() -> str:
    return "sarvam" if sarvam_enabled() else "edge"


def _cache_dir(provider: Optional[str] = None) -> str:
    d = os.path.join(os.path.dirname(os.path.abspath(db.DATABASE_PATH)), "tts_cache",
                     voice_signature(provider or preferred_provider()))
    os.makedirs(d, exist_ok=True)
    return d


def _within_budget(text: str) -> bool:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with _budget_lock:
        if _budget["day"] != today:
            _budget.update(day=today, chars=0)
        if _budget["chars"] + len(text) > SARVAM_DAILY_CHARS:
            return False
        _budget["chars"] += len(text)
        return True


def register(lang: str, text: str, prefetch: bool = True) -> str:
    """Remember a clip so it can be fetched by key; optionally synthesise it in the background."""
    key = clip_key(lang, text)
    with db.get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO tts_clips (key, lang, text, created_at) VALUES (?,?,?,?)",
                     (key, lang, speech_text(text), db.now_iso()))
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
    """MP3 bytes for a registered clip: memory, then audio shipped with the app, then disk cache, then synthesis."""
    if key in _mem:
        _mem.move_to_end(key)
        return _mem[key]
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:  # concurrent requests for the same clip synthesise it only once
        if key in _mem:
            return _mem[key]
        sig = voice_signature(preferred_provider())
        data = None
        for path in (os.path.join(BUNDLED_DIR, sig, f"{key}.mp3"), os.path.join(_cache_dir(), f"{key}.mp3")):
            if os.path.exists(path):
                with open(path, "rb") as f:
                    data = f.read()
                break
        if data is None:
            found = lookup(key)
            if not found:
                return None
            data = synthesize(*found)
            used = _last_provider.get(key)
            if used in ("sarvam", "edge"):
                with open(os.path.join(_cache_dir(used), f"{key}.mp3"), "wb") as f:
                    f.write(data)
            if used != preferred_provider():
                return data  # a fallback voice: serve it, but let the preferred voice be tried next time
        _mem[key] = data
        while len(_mem) > 400:
            _mem.popitem(last=False)
        return data


def synthesize(lang: str, text: str) -> bytes:
    key = clip_key(lang, text)
    if sarvam_enabled() and _within_budget(text):
        for attempt in range(2):  # one retry (e.g. a brief rate limit) before switching voices
            try:
                with _sarvam_slots:
                    data = _sarvam(lang, text)
                _last_provider[key] = "sarvam"
                return data
            except Exception as e:
                log.warning("Sarvam TTS failed (attempt %d): %s", attempt + 1, e)
                time.sleep(0.8)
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
        "speech_sample_rate": 24000,
        "output_audio_codec": "mp3",
        "enable_preprocessing": True,  # reads times like 4:30 PM and mixed Hindi/English naturally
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
