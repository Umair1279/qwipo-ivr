"""Provider-agnostic IVR state machine.

Input:  (call_sid, caller_phone, digits, source)
Output: IVRResponse — what to say, in which language, and what to do next
        (gather more digits, dial a supervisor, or hang up).

Nothing in this module knows about HTTP, TwiML or Exotel. Adapters translate
IVRResponse into each provider's format, so adding a provider never touches the flow.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from . import db, order_service, tts
from .localization import (LANG_NAMES, LANGS, LANGUAGE_MENU_ENGLISH, LANGUAGE_MENU_SEGMENTS, HUB_TEXT,
                           STATUS_LABEL, STATUS_TEXT, format_hour, humanize_time, spell_digits, spoken_ticket, t)

IST = timezone(timedelta(hours=5, minutes=30))  # India has no daylight saving time
MAX_RETRIES = 2

# States that wait for caller input
LANGUAGE_MENU = "LANGUAGE_MENU"
MAIN_MENU = "MAIN_MENU"
AWAIT_ORDER_ID = "AWAIT_ORDER_ID"
ORDER_NOT_FOUND = "ORDER_NOT_FOUND"
ORDER_READBACK = "ORDER_READBACK"
DISPUTE_MENU = "DISPUTE_MENU"
TICKET_CREATED = "TICKET_CREATED"
PARTNER_SUPPORT = "PARTNER_SUPPORT"
ENDED = "ENDED"

ISSUE_LABELS = {
    "marked_delivered_not_received": "Marked delivered, not received",
    "quantity_mismatch": "Quantity differs from app",
    "after_hours_callback": "After-hours callback",
    "supervisor_busy_callback": "Supervisor busy callback",
    "partner_query": "Distributor / wholesaler query",
}

OUTCOMES = ("in_progress", "auto_resolved", "ticket_created", "transferred_to_human", "callback_scheduled",
            "abandoned")


@dataclass
class IVRResponse:
    call_sid: str
    spoken_text: str
    english_translation: str
    language: str
    state: str
    action: str  # "gather" | "dial" | "hangup"
    segments: list = field(default_factory=list)  # [{"lang": "te", "text": "..."}] for multi-voice playback
    expected_input: dict = field(default_factory=dict)  # {"max_digits": 1, "finish_on_key": "#"}
    target: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def P(key: str, **kw) -> Callable[[str], str]:
    """A prompt part rendered per language. kw values may be {lang: text} dicts."""
    def render(lang: str) -> str:
        return t(key, lang, **{k: (v[lang] if isinstance(v, dict) else v) for k, v in kw.items()})
    return render


class IVREngine:
    def __init__(self, clock: Optional[Callable[[], datetime]] = None, supervisor_phone: Optional[str] = None):
        self._clock = clock or (lambda: datetime.now(IST))
        self._supervisor_phone = supervisor_phone

    @property
    def supervisor_phone(self) -> str:
        return self._supervisor_phone if self._supervisor_phone is not None else os.environ.get("SUPERVISOR_PHONE", "")

    # ------------------------------------------------------------------ public API
    def start_call(self, call_sid: str, caller_phone: str, source: str) -> IVRResponse:
        """Create the session and return the first prompt. Idempotent: a repeat call returns the current prompt."""
        existing = self._load(call_sid)
        if existing:
            return self._response_from_session(existing)

        match = order_service.find_retailer_by_phone(caller_phone)
        settings = db.get_settings()
        s = {
            "call_sid": call_sid,
            "caller_phone": order_service.normalize_phone(caller_phone) or (caller_phone or "unknown"),
            "source": source,
            "language": "en",
            "current_state": LANGUAGE_MENU,
            "retry_count": 0,
            "matched_retailer": match["retailer_name"] if match else None,
            "latest_order_id": match["latest_order"]["order_id"] if match else None,
            "selected_order_id": None,
            "path_history": [],
            "transcript": [],
            "outcome": "in_progress",
            "whatsapp_logged": 0,
            "whatsapp_preview": None,
            "last_response": None,
            "context": {},
            "created_at": db.now_iso(),
            "ended_at": None,
        }
        s["path_history"].append(f"Caller ID matched: {match['retailer_name']}" if match else "Caller ID not registered")
        if settings["skip_language_menu"] == "true":
            s["path_history"].append("Language menu skipped (English)")
            s["current_state"] = MAIN_MENU
            s["context"]["welcome"] = True
        return self._emit(s, insert=True)

    def handle_input(self, call_sid: str, digits: Optional[str], caller_phone: str = "", source: str = "unknown"
                     ) -> IVRResponse:
        s = self._load(call_sid)
        if not s:
            self.start_call(call_sid, caller_phone, source)
            s = self._load(call_sid)
        digits = "".join(ch for ch in str(digits or "") if ch.isdigit() or ch in "*#")
        if s["current_state"] == ENDED:
            return self._response_from_session(s)
        s["transcript"].append({"role": "caller", "digits": digits or "(no input)", "at": db.now_iso()})
        s["context"].pop("welcome", None)
        handler = getattr(self, f"_on_{s['current_state'].lower()}")
        prefix = handler(s, digits)
        return self._emit(s, prefix=prefix)

    def warmup_texts(self, order_ids: Optional[list] = None) -> list[tuple[str, str]]:
        """Every predictable prompt (menus, order status per order) as (lang, clip text), so audio can be
        generated before anyone calls. Uses the same rendering path as live calls, so the text matches exactly."""
        orders = order_service.list_orders()
        if order_ids is not None:
            orders = [o for o in orders if o["order_id"] in order_ids]
        out: list[tuple[str, str]] = []

        def add(lang, state, **extra):
            s = {"current_state": state, "context": extra.pop("context", {}), "matched_retailer": None,
                 "latest_order_id": None, "selected_order_id": None, **extra}
            parts, _ = self._state_prompt(s)
            text = " ".join(p(lang) for p in parts)
            out.extend((lang, chunk) for chunk in tts.split_for_speech(text))

        out.extend(LANGUAGE_MENU_SEGMENTS)
        for lang in LANGS:
            if order_ids is None:
                for welcome in (False, True):
                    add(lang, MAIN_MENU, context={"welcome": True} if welcome else {})
                add(lang, AWAIT_ORDER_ID)
                add(lang, DISPUTE_MENU)
            for o in orders:
                add(lang, ORDER_READBACK, selected_order_id=o["order_id"])
                add(lang, MAIN_MENU, matched_retailer=o["retailer_name"], latest_order_id=o["order_id"])
        return list(dict.fromkeys(out))

    def current_response(self, call_sid: str) -> Optional[IVRResponse]:
        s = self._load(call_sid)
        return self._response_from_session(s) if s else None

    def end_call(self, call_sid: str) -> Optional[dict]:
        s = self._load(call_sid)
        if not s:
            return None
        if s["outcome"] == "in_progress":
            s["outcome"] = "abandoned"
            s["path_history"].append("Caller hung up")
        if not s["ended_at"]:
            s["ended_at"] = db.now_iso()
        s["current_state"] = ENDED
        self._save(s)
        return s

    # ------------------------------------------------------------------ state handlers
    # Each handler mutates the session (state, outcome, path) and returns prompt parts to
    # say BEFORE the prompt of the new state (e.g. "Sorry, that is not a valid option.").

    def _on_language_menu(self, s, d):
        choice = {"1": "en", "2": "te", "3": "hi"}.get(d[:1])
        if choice:
            s["language"] = choice
            s["path_history"].append(f"Language: {LANG_NAMES[choice]}")
            return self._goto(s, MAIN_MENU)
        s["retry_count"] += 1
        if s["retry_count"] >= MAX_RETRIES:
            s["language"] = "en"
            s["path_history"].append("Language: English (default after invalid input)")
            return self._goto(s, MAIN_MENU, [P("invalid")])
        return [P("invalid")]

    def _on_main_menu(self, s, d):
        key = d[:1]
        known = bool(s["matched_retailer"] and s["latest_order_id"])
        if key == "1":
            if known:
                s["selected_order_id"] = s["latest_order_id"]
                s["path_history"].append(f"Track latest order {s['latest_order_id']}")
                return self._readback(s)
            s["path_history"].append("Track order by number")
            return self._goto(s, AWAIT_ORDER_ID)
        if key == "2":
            s["path_history"].append("Report a problem")
            return self._goto(s, DISPUTE_MENU)
        if key == "3":
            if known:
                s["path_history"].append("Track a different order")
                return self._goto(s, AWAIT_ORDER_ID)
            s["path_history"].append("Distributor / wholesaler support")
            ticket = self._create_ticket(s, "partner_query", None)
            s["context"]["ticket_id"] = ticket
            if s["outcome"] == "in_progress":
                s["outcome"] = "ticket_created"
            return self._goto(s, PARTNER_SUPPORT)
        if key == "0":
            s["path_history"].append("Pressed 0 for supervisor")
            return self._escalate(s)
        return self._invalid(s)

    def _on_await_order_id(self, s, d):
        entered = "".join(ch for ch in d if ch.isdigit())
        order = order_service.get_order_by_id(entered) if len(entered) == 4 else None
        if order:
            s["selected_order_id"] = order["order_id"]
            s["path_history"].append(f"Entered order {entered}: found")
            return self._readback(s)
        if not entered:
            return self._invalid(s)
        s["retry_count"] += 1
        s["path_history"].append(f"Entered order {entered}: not found")
        if s["retry_count"] >= MAX_RETRIES:
            return self._escalate(s, [P("transfer_after_retries")])
        s["context"]["last_lookup"] = entered
        s["current_state"] = ORDER_NOT_FOUND  # keep retry_count: repeated failures lead to a human
        return []

    def _on_order_not_found(self, s, d):
        key = d[:1]
        if key == "1":
            s["current_state"] = AWAIT_ORDER_ID
            return []
        if key == "0":
            s["path_history"].append("Pressed 0 for supervisor")
            return self._escalate(s)
        return self._invalid(s)

    def _on_order_readback(self, s, d):
        key = d[:1]
        if key == "1":
            s["path_history"].append("Repeat order status")
            return self._readback(s)
        if key == "2":
            s["path_history"].append("Report a problem with this order")
            return self._goto(s, DISPUTE_MENU)
        if key == "0":
            s["path_history"].append("Pressed 0 for supervisor")
            return self._escalate(s)
        return self._invalid(s)

    def _on_dispute_menu(self, s, d):
        key = d[:1]
        issue = {"1": "marked_delivered_not_received", "2": "quantity_mismatch"}.get(key)
        if issue:
            order_id = s["selected_order_id"] or s["latest_order_id"]
            ticket = self._create_ticket(s, issue, order_id)
            s["context"]["ticket_id"] = ticket
            s["outcome"] = "ticket_created"
            s["path_history"].append(f"{ISSUE_LABELS[issue]}: ticket {ticket}")
            return self._goto(s, TICKET_CREATED)
        if key == "0":
            s["path_history"].append("Pressed 0 for supervisor")
            return self._escalate(s)
        return self._invalid(s)

    def _on_ticket_created(self, s, d):
        if d[:1] == "0":
            s["path_history"].append("Pressed 0 for supervisor")
            return self._escalate(s)
        return self._invalid(s)

    _on_partner_support = _on_ticket_created

    # ------------------------------------------------------------------ transitions
    def _goto(self, s, state, prefix=None):
        s["current_state"] = state
        s["retry_count"] = 0
        return prefix or []

    def _invalid(self, s):
        s["retry_count"] += 1
        if s["retry_count"] >= MAX_RETRIES:
            s["path_history"].append("Invalid input twice: transfer")
            return self._escalate(s, [P("invalid"), P("transfer_after_retries")])
        return [P("invalid")]

    def _readback(self, s):
        s["current_state"] = ORDER_READBACK
        s["retry_count"] = 0
        order = order_service.get_order_by_id(s["selected_order_id"])
        if order:
            s["whatsapp_logged"] = 1
            s["context"]["whatsapp_to"] = order["retailer_phone"]  # the order's registered number, not the caller
            s["whatsapp_preview"] = (
                f"Qwipo DigiDukaan: Order #{order['order_id']} ({order['tracking_number']}) is "
                f"{STATUS_LABEL[order['status']]}. "
                + ("Delivered: " if order["status"] == "delivered" else "ETA: ") + order["eta"] + ". "
                + ("" if order["distributor_open"] else f"Distributor closed today; next delivery {order['next_delivery_date']}. ")
                + "Reply HELP to reach support."
            )
            if s["outcome"] == "in_progress":
                s["outcome"] = "auto_resolved"
        return []

    def _business_hours_open(self, settings) -> bool:
        now = self._clock().astimezone(IST)
        start = datetime.strptime(settings["business_hours_start"], "%H:%M").time()
        end = datetime.strptime(settings["business_hours_end"], "%H:%M").time()
        return start <= now.time().replace(tzinfo=None) < end

    def _escalate(self, s, prefix=None):
        prefix = list(prefix or [])
        settings = db.get_settings()
        in_hours = self._business_hours_open(settings)
        busy = settings["simulate_after_hours"] == "true"
        s["current_state"] = ENDED
        s["ended_at"] = db.now_iso()
        if in_hours and not busy:
            s["outcome"] = "transferred_to_human"
            s["context"]["final_action"] = "dial"
            s["path_history"].append("Transferred to supervisor")
            return prefix + [P("dial")]
        issue = "supervisor_busy_callback" if in_hours else "after_hours_callback"
        ticket = self._create_ticket(s, issue, s["selected_order_id"] or s["latest_order_id"])
        s["context"]["ticket_id"] = ticket
        s["context"]["final_action"] = "hangup"
        s["outcome"] = "callback_scheduled"
        s["path_history"].append(f"{ISSUE_LABELS[issue]}: ticket {ticket}")
        return prefix + [P("callback", ticket=spoken_ticket(ticket),
                           start={l: format_hour(settings["business_hours_start"], l) for l in LANGS},
                           end={l: format_hour(settings["business_hours_end"], l) for l in LANGS})]

    def _create_ticket(self, s, issue_type: str, order_id: Optional[str]) -> str:
        retailer = s["matched_retailer"]
        if order_id and not retailer:
            o = order_service.get_order_by_id(order_id)
            retailer = o["retailer_name"] if o else None
        with db.get_conn() as conn:
            cur = conn.execute(
                """INSERT INTO tickets (call_sid, caller_phone, retailer_name, order_id, issue_type, status, created_at)
                   VALUES (?,?,?,?,?, 'open', ?)""",
                (s["call_sid"], s["caller_phone"], retailer, order_id, issue_type, db.now_iso()),
            )
            ticket_id = f"QWP-{1000 + cur.lastrowid}"
            conn.execute("UPDATE tickets SET ticket_id = ? WHERE id = ?", (ticket_id, cur.lastrowid))
        return ticket_id

    # ------------------------------------------------------------------ prompts
    def _state_prompt(self, s) -> tuple[list, dict]:
        """Prompt parts for the current state, plus the expected input."""
        state = s["current_state"]
        one = {"max_digits": 1, "finish_on_key": ""}
        if state == MAIN_MENU:
            parts = [P("welcome")] if s["context"].get("welcome") else []
            if s["matched_retailer"] and s["latest_order_id"]:
                parts.append(P("menu_known", name=s["matched_retailer"], order=spell_digits(s["latest_order_id"])))
            else:
                parts.append(P("menu_unknown"))
            return parts, one
        if state == AWAIT_ORDER_ID:
            return [P("ask_order")], {"max_digits": 4, "finish_on_key": "#"}
        if state == ORDER_NOT_FOUND:
            return [P("not_found", digits=spell_digits(s["context"].get("last_lookup", "")))], one
        if state == ORDER_READBACK:
            order = order_service.get_order_by_id(s["selected_order_id"])
            if not order:  # deleted between calls: fall back to manual entry
                s["current_state"] = AWAIT_ORDER_ID
                return self._state_prompt(s)
            delivered = order["status"] == "delivered"
            parts = [P("readback", order=spell_digits(order["order_id"]), name=order["retailer_name"],
                       status=STATUS_TEXT[order["status"]], hub=HUB_TEXT[order["hub_city"]]),
                     P("eta_delivered" if delivered else "eta_expected",
                       eta={l: humanize_time(order["eta"], l, "at" if delivered else "by") for l in LANGS})]
            if not order["distributor_open"]:
                nxt = order["next_delivery_date"]
                parts.append(P("distributor_closed", next={
                    l: humanize_time(nxt, l, "at") if nxt else {"en": "yet to be confirmed", "hi": "अभी तय नहीं",
                                                                "te": "ఇంకా ఖరారు కాలేదు"}[l] for l in LANGS}))
            parts += [P("whatsapp"), P("readback_options")]
            return parts, one
        if state == DISPUTE_MENU:
            return [P("dispute_menu")], one
        if state == TICKET_CREATED:
            return [P("ticket_created", ticket=spoken_ticket(s["context"]["ticket_id"]))], one
        if state == PARTNER_SUPPORT:
            return [P("partner_support", ticket=spoken_ticket(s["context"]["ticket_id"]))], one
        return [], {}

    def _emit(self, s, prefix=None, insert=False) -> IVRResponse:
        lang = s["language"]
        if s["current_state"] == LANGUAGE_MENU:
            # Multilingual menu: each sentence in its own voice
            segs = [{"lang": "en", "text": t("invalid", "en")}] if prefix else []
            segs += [{"lang": l, "text": txt} for l, txt in LANGUAGE_MENU_SEGMENTS]
            english = ((t("invalid", "en") + " ") if prefix else "") + LANGUAGE_MENU_ENGLISH
            expected = {"max_digits": 1, "finish_on_key": ""}
            action, target = "gather", None
        else:
            parts, expected = self._state_prompt(s)
            parts = list(prefix or []) + parts
            local_text = " ".join(p(lang) for p in parts)
            english = " ".join(p("en") for p in parts)
            segs = [{"lang": lang, "text": local_text}]
            action = s["context"].get("final_action", "gather") if s["current_state"] == ENDED else "gather"
            target = self.supervisor_phone or None if action == "dial" else None
            if action != "gather":
                expected = {}

        prefetch = os.environ.get("TTS_PREFETCH", "1") != "0"
        for seg in segs:  # sentence-sized audio clips: first one is ready fast, shared ones are reused
            seg["clips"] = [tts.register(seg["lang"], chunk, prefetch=prefetch) for chunk in tts.split_for_speech(seg["text"])]
        spoken = " ".join(x["text"] for x in segs)
        resp = IVRResponse(
            call_sid=s["call_sid"], spoken_text=spoken, english_translation=english, language=lang,
            state=s["current_state"], action=action, segments=segs, expected_input=expected, target=target,
            metadata={
                "matched_retailer": s["matched_retailer"],
                "selected_order_id": s["selected_order_id"],
                "outcome": s["outcome"],
                "ticket_id": s["context"].get("ticket_id"),
                "whatsapp_preview": s["whatsapp_preview"] if s["whatsapp_logged"] else None,
                "supervisor_configured": bool(self.supervisor_phone),
            },
        )
        s["transcript"].append({"role": "ivr", "text": spoken, "en": english, "lang": lang,
                                "state": s["current_state"], "action": action, "at": db.now_iso()})
        s["last_response"] = resp.to_dict()
        self._save(s, insert=insert)
        return resp

    def _response_from_session(self, s) -> IVRResponse:
        return IVRResponse(**s["last_response"])

    # ------------------------------------------------------------------ persistence
    _JSON = ("path_history", "transcript", "last_response", "context")
    _COLS = ("call_sid", "caller_phone", "source", "language", "current_state", "retry_count", "matched_retailer",
             "latest_order_id", "selected_order_id", "path_history", "transcript", "outcome", "whatsapp_logged",
             "whatsapp_preview", "last_response", "context", "created_at", "ended_at")

    def _load(self, call_sid: str) -> Optional[dict]:
        with db.get_conn() as conn:
            r = conn.execute("SELECT * FROM call_sessions WHERE call_sid = ?", (call_sid,)).fetchone()
        if not r:
            return None
        s = dict(r)
        for k in self._JSON:
            s[k] = json.loads(s[k]) if s[k] else ({} if k == "context" else [] if k != "last_response" else None)
        return s

    def _save(self, s, insert=False) -> None:
        vals = [json.dumps(s[c], ensure_ascii=False) if c in self._JSON else s[c] for c in self._COLS]
        with db.get_conn() as conn:
            if insert:
                conn.execute(f"INSERT INTO call_sessions ({', '.join(self._COLS)}) VALUES ({', '.join('?' * len(self._COLS))})", vals)
            else:
                sets = ", ".join(f"{c} = ?" for c in self._COLS[1:])
                conn.execute(f"UPDATE call_sessions SET {sets} WHERE call_sid = ?", (*vals[1:], s["call_sid"]))
