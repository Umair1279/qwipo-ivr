"""Browser call simulator: JSON responses plus a preview of what Exotel and Twilio would receive."""
from __future__ import annotations

import json

from .. import db
from ..ivr_engine import IVRResponse
from . import exotel, twilio


def previews(resp: IVRResponse) -> dict:
    return {
        "exotel_preview": {
            "gather_applet": {"content_type": "application/json", "body": exotel.gather_json(resp)},
            "passthru": {"status_code": exotel.passthru_status(resp),
                         "meaning": "stay in IVR loop" if resp.action == "gather" else "call finishing"},
            "route": {"status_code": exotel.route_status(resp),
                      "meaning": "Connect applet (supervisor)" if resp.action == "dial" else "Hangup / continue"},
            "greeting_text_plain": resp.spoken_text,
        },
        "twilio_twiml_preview": twilio.to_twiml(resp),
    }


def payload(resp: IVRResponse, request: dict, endpoint: str) -> dict:
    p = previews(resp)
    db.log_webhook("simulator", endpoint, "POST", request, 200, "application/json",
                   json.dumps(p, ensure_ascii=False))
    return {**resp.to_dict(), **p}
