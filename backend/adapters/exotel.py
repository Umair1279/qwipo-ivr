"""Exotel adapter (App Bazaar flow).

Recommended flow, built from Exotel's documented applets:

  [Call Start] -> [Gather applet, dynamic URL = /api/exotel/gather]
                     | caller presses keys (Exotel passes them on as `digits`, wrapped in double quotes)
                     v
                  [Passthru applet, URL = /api/exotel/passthru]  (synchronous)
                     |-- HTTP 200 -> back to the Gather applet (it fetches the next prompt)
                     |-- HTTP 302 -> call is finishing:
                           [Greeting applet, dynamic URL = /api/exotel/greeting]  (final message, text/plain)
                              v
                           [Passthru applet, URL = /api/exotel/route]
                              |-- HTTP 302 -> [Connect applet] rings the supervisor
                              |-- HTTP 200 -> [Hangup applet] (callback ticket already booked)
"""
from __future__ import annotations

from typing import Optional

from .. import tts
from ..ivr_engine import IVRResponse


def clean_digits(raw: Optional[str]) -> str:
    """Exotel sends digits as '"4821"' (with double quotes). Strip quotes, spaces and the # key."""
    if raw is None:
        return ""
    return str(raw).strip().strip('"').strip("'").replace("#", "").strip()


def gather_json(resp: IVRResponse) -> dict:
    """Response body for the Gather applet's dynamic URL (Content-Type: application/json)."""
    exp = resp.expected_input or {"max_digits": 1}
    body = {
        "gather_prompt": {"text": tts.speech_text(resp.spoken_text)},
        "max_input_digits": exp.get("max_digits", 1),
        "input_timeout": 6,
        "repeat_menu": 2,
        "repeat_gather_prompt": {"text": tts.speech_text(resp.spoken_text)},
    }
    if exp.get("finish_on_key"):
        body["finish_on_key"] = exp["finish_on_key"]
    return body


def passthru_status(resp: IVRResponse) -> int:
    """200 keeps the caller in the IVR loop; 302 means the call is finishing (transfer or goodbye)."""
    return 200 if resp.action == "gather" else 302


def route_status(resp: IVRResponse) -> int:
    """After the final message: 302 -> Connect applet (human supervisor), 200 -> Hangup."""
    return 302 if resp.action == "dial" else 200
