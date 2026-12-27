"""Twilio adapter: IVRResponse -> TwiML.

Webhooks (set the number's "A call comes in" webhook to /api/twilio/voice, HTTP POST):
  POST /api/twilio/voice   -> new call: first prompt inside <Gather>
  POST /api/twilio/gather  -> digits from <Gather action>; also hit by <Redirect> on timeout (no Digits)
"""
from __future__ import annotations

from xml.sax.saxutils import escape, quoteattr

from ..ivr_engine import IVRResponse
from .. import tts
from ..localization import SPEECH_LOCALE

GATHER_PATH = "/api/twilio/gather"

# Polly.Aditi speaks Indian English and Hindi; Telugu uses a Google voice available in Twilio <Say>.
VOICES = {"en": "Polly.Aditi", "hi": "Polly.Aditi", "te": "Google.te-IN-Standard-A"}


def _say(segments: list, base_url: str = "") -> str:
    if tts.server_voice_enabled() and all(seg.get("clips") for seg in segments):
        # natural neural voice, synthesised and cached by our server, fetched by Twilio clip by clip
        return "".join(f"<Play>{escape(base_url)}/api/audio/{key}.mp3</Play>"
                       for seg in segments for key in seg["clips"])
    return "".join(
        f"<Say voice={quoteattr(VOICES.get(seg['lang'], 'Polly.Aditi'))} "
        f"language={quoteattr(SPEECH_LOCALE.get(seg['lang'], 'en-IN'))}>{escape(tts.speech_text(seg['text']))}</Say>"
        for seg in segments
    )


def to_twiml(resp: IVRResponse, base_url: str = "") -> str:
    say = _say(resp.segments, base_url.rstrip("/"))
    if resp.action == "gather":
        exp = resp.expected_input or {}
        attrs = f'input="dtmf" action="{GATHER_PATH}" method="POST" timeout="6" numDigits="{exp.get("max_digits", 1)}"'
        if exp.get("finish_on_key"):
            attrs += f' finishOnKey="{exp["finish_on_key"]}"'
        body = f"<Gather {attrs}>{say}</Gather><Redirect method=\"POST\">{GATHER_PATH}</Redirect>"
    elif resp.action == "dial" and resp.target:
        body = f"{say}<Dial timeout=\"25\">{escape(resp.target)}</Dial>"
    else:  # hangup, or dial with no supervisor number configured (demo mode)
        body = f"{say}<Hangup/>"
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
