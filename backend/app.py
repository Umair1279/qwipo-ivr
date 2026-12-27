"""FastAPI entrypoint: telephony webhooks, ops API and the Ops Control Room UI, on one origin."""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db, order_service, tts
from .adapters import exotel, simulator, twilio
from .ivr_engine import ISSUE_LABELS, IVREngine
from .localization import LANGUAGE_MENU_SEGMENTS, LANGS, STATUS_LABEL, t

def _load_dotenv(path: str = os.path.join(os.path.dirname(__file__), "..", ".env")) -> None:
    """Local development only: read KEY=VALUE lines from .env (never committed, never in the image)."""
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


if os.environ.get("TTS_PREFETCH") != "0":  # tests set this and must not pick up local keys
    _load_dotenv()

engine = IVREngine()
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")


def _prewarm(order_ids=None) -> None:
    """Generate audio for every predictable prompt so callers never wait for speech synthesis."""
    from concurrent.futures import ThreadPoolExecutor

    def one(item):
        try:
            tts.get_audio(tts.register(item[0], item[1], prefetch=False))
        except Exception:
            pass
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one, engine.warmup_texts(order_ids)))


def _prewarm_async(order_ids=None) -> None:
    if tts.server_voice_enabled() and os.environ.get("TTS_PREFETCH", "1") != "0":
        threading.Thread(target=_prewarm, args=(order_ids,), daemon=True).start()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    _prewarm_async()
    yield


app = FastAPI(title="Qwipo Support IVR (prototype)", version="1.0.0", lifespan=lifespan)


# ---------------------------------------------------------------------------- helpers
async def _params(request: Request) -> dict:
    """Merge query string and form body: providers use either, depending on GET/POST config."""
    params = dict(request.query_params)
    if request.method == "POST":
        ctype = request.headers.get("content-type", "")
        if "form" in ctype:
            params.update({k: str(v) for k, v in (await request.form()).items()})
        elif "json" in ctype:
            try:
                params.update(await request.json())
            except json.JSONDecodeError:
                pass
    return params


def _base_url(request: Request) -> str:
    """Public https origin (PUBLIC_BASE_URL wins; otherwise from proxy headers)."""
    return (os.environ.get("PUBLIC_BASE_URL") or str(request.base_url)).rstrip("/")


def _caller(p: dict) -> str:
    return p.get("CallFrom") or p.get("From") or ""


def _log(provider, request, p, status, ctype, body):
    db.log_webhook(provider, request.url.path, request.method, p, status, ctype, body)


# ---------------------------------------------------------------------------- Exotel
@app.api_route("/api/exotel/gather", methods=["GET", "POST", "HEAD"])
async def exotel_gather(request: Request):
    """Gather applet dynamic URL: returns the prompt for the caller's current step as JSON."""
    if request.method == "HEAD":
        return Response(status_code=200, media_type="application/json")
    p = await _params(request)
    sid = p.get("CallSid") or f"EXO-{uuid.uuid4().hex[:10]}"
    resp = engine.current_response(sid) or engine.start_call(sid, _caller(p), "exotel")
    body = json.dumps(exotel.gather_json(resp), ensure_ascii=False)
    _log("exotel", request, p, 200, "application/json", body)
    return Response(content=body, media_type="application/json")


@app.api_route("/api/exotel/passthru", methods=["GET", "POST", "HEAD"])
async def exotel_passthru(request: Request):
    """Passthru applet: advances the IVR with the caller's digits. 200 = stay in IVR, 302 = finishing."""
    if request.method == "HEAD":
        return Response(status_code=200, media_type="text/plain")
    p = await _params(request)
    sid = p.get("CallSid") or f"EXO-{uuid.uuid4().hex[:10]}"
    resp = engine.handle_input(sid, exotel.clean_digits(p.get("digits")), _caller(p), "exotel")
    status = exotel.passthru_status(resp)
    spoken = tts.speech_text(resp.spoken_text)
    _log("exotel", request, p, status, "text/plain", spoken)
    return PlainTextResponse(spoken, status_code=status)


@app.api_route("/api/exotel/greeting", methods=["GET", "POST", "HEAD"])
async def exotel_greeting(request: Request):
    """Greeting applet dynamic URL: the current prompt as plain text for Exotel's TTS."""
    if request.method == "HEAD":
        return Response(status_code=200, media_type="text/plain")
    p = await _params(request)
    sid = p.get("CallSid") or f"EXO-{uuid.uuid4().hex[:10]}"
    resp = engine.current_response(sid) or engine.start_call(sid, _caller(p), "exotel")
    spoken = tts.speech_text(resp.spoken_text)
    _log("exotel", request, p, 200, "text/plain", spoken)
    return PlainTextResponse(spoken)


@app.api_route("/api/exotel/route", methods=["GET", "POST", "HEAD"])
async def exotel_route(request: Request):
    """Second Passthru after the final message: 302 = ring supervisor (Connect), 200 = hang up."""
    if request.method == "HEAD":
        return Response(status_code=200, media_type="text/plain")
    p = await _params(request)
    resp = engine.current_response(p.get("CallSid", ""))
    status = exotel.route_status(resp) if resp else 200
    body = "connect" if status == 302 else "hangup"
    _log("exotel", request, p, status, "text/plain", body)
    return PlainTextResponse(body, status_code=status)


@app.api_route("/api/exotel/status", methods=["GET", "POST"])
async def exotel_status(request: Request):
    """Optional status callback: marks the call as ended on the dashboard."""
    p = await _params(request)
    if p.get("CallSid"):
        engine.end_call(p["CallSid"])
    return PlainTextResponse("ok")


# ---------------------------------------------------------------------------- Twilio
def _twiml(request, p, resp):
    xml = twilio.to_twiml(resp, _base_url(request))
    _log("twilio", request, p, 200, "application/xml", xml)
    return Response(content=xml, media_type="application/xml")


@app.post("/api/twilio/voice")
async def twilio_voice(request: Request):
    p = await _params(request)
    sid = p.get("CallSid") or f"TW-{uuid.uuid4().hex[:10]}"
    caller = p.get("From", "")
    if p.get("Direction", "").startswith("outbound"):
        # "Ring my phone" demo call: the person answering is p["To"]; they may act as a sample retailer
        caller = PERSONA_PHONES.get(p.get("persona", "")) or p.get("To", "")
    return _twiml(request, p, engine.start_call(sid, caller, "twilio"))


@app.post("/api/twilio/gather")
async def twilio_gather(request: Request):
    p = await _params(request)
    sid = p.get("CallSid") or f"TW-{uuid.uuid4().hex[:10]}"
    return _twiml(request, p, engine.handle_input(sid, p.get("Digits", ""), p.get("From", ""), "twilio"))


@app.post("/api/twilio/status")
async def twilio_status(request: Request):
    p = await _params(request)
    if p.get("CallSid") and p.get("CallStatus") in ("completed", "busy", "failed", "no-answer", "canceled"):
        engine.end_call(p["CallSid"])
    return PlainTextResponse("ok")


# ---------------------------------------------------------------------------- Simulator
@app.post("/api/sim/start")
def sim_start(body: dict = Body(default={})):
    phone = str(body.get("caller_phone", "")).strip()
    sid = f"SIM-{uuid.uuid4().hex[:10].upper()}"
    return simulator.payload(engine.start_call(sid, phone, "simulator"), {"CallSid": sid, "From": phone}, "/api/sim/start")


@app.post("/api/sim/input")
def sim_input(body: dict = Body(...)):
    sid = body.get("call_sid")
    if not sid or not engine.current_response(sid):
        raise HTTPException(404, "unknown call_sid")
    digits = str(body.get("digits", ""))
    return simulator.payload(engine.handle_input(sid, digits), {"CallSid": sid, "Digits": digits}, "/api/sim/input")


@app.post("/api/sim/end")
def sim_end(body: dict = Body(...)):
    s = engine.end_call(body.get("call_sid", ""))
    if not s:
        raise HTTPException(404, "unknown call_sid")
    return {"call_sid": s["call_sid"], "outcome": s["outcome"]}


@app.get("/api/audio/{key}.mp3")
def audio(key: str):
    """Audio for a prompt the IVR actually spoke (no free-text endpoint, so credits can't be abused)."""
    if not re.fullmatch(r"[0-9a-f]{24}", key):
        raise HTTPException(404)
    try:
        data = tts.get_audio(key)
    except Exception:
        raise HTTPException(503, "speech service unavailable")
    if data is None:
        raise HTTPException(404)
    return Response(data, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------------------- Ring my phone (Twilio outbound)
PERSONA_PHONES = {"known": "+919848011111", "dispute": "+919848022222", "qty": "+919848033333", "unknown": ""}
_call_log: list[tuple[float, str]] = []
_call_lock = threading.Lock()
CALLS_PER_NUMBER_PER_HOUR = 3
CALLS_PER_DAY = 40


def call_me_enabled() -> bool:
    return all(os.environ.get(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER"))


@app.post("/api/call-me")
def call_me(request: Request, body: dict = Body(...)):
    """Dashboard button: Twilio rings the given Indian mobile and connects it to this IVR."""
    if not call_me_enabled():
        raise HTTPException(503, "Phone calls are not configured on this deployment")
    phone = order_service.normalize_phone(body.get("phone"))
    if not phone or not re.fullmatch(r"\+91[6-9]\d{9}", phone):
        raise HTTPException(422, "Enter a 10-digit Indian mobile number")
    persona = body.get("persona", "unknown")
    if persona not in PERSONA_PHONES:
        raise HTTPException(422, "unknown persona")
    now = time.time()
    with _call_lock:
        _call_log[:] = [(ts, n) for ts, n in _call_log if now - ts < 86400]
        if len(_call_log) >= CALLS_PER_DAY:
            raise HTTPException(429, "Daily demo call limit reached")
        if sum(1 for ts, n in _call_log if n == phone and now - ts < 3600) >= CALLS_PER_NUMBER_PER_HOUR:
            raise HTTPException(429, "This number was called 3 times in the last hour; try again later")
        _call_log.append((now, phone))
    base = _base_url(request)
    sid, token = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
    form = urllib.parse.urlencode({
        "To": phone, "From": os.environ["TWILIO_FROM_NUMBER"],
        "Url": f"{base}/api/twilio/voice?persona={persona}", "Method": "POST",
        "StatusCallback": f"{base}/api/twilio/status", "StatusCallbackMethod": "POST",
    }).encode()
    req = urllib.request.Request(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", data=form, method="POST")
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            result = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("message", "")
        except Exception:
            msg = ""
        raise HTTPException(502, f"Twilio refused the call: {msg or e.code}")
    except urllib.error.URLError:
        raise HTTPException(502, "Could not reach Twilio")
    return {"ok": True, "call_sid": result.get("sid"), "to": phone}


# ---------------------------------------------------------------------------- Ops API
def _session_out(r) -> dict:
    d = dict(r)
    for k in ("path_history", "transcript", "context"):
        d[k] = json.loads(d[k]) if d[k] else []
    d.pop("last_response", None)
    d["whatsapp_logged"] = bool(d["whatsapp_logged"])
    return d


def _ticket_out(r) -> dict:
    d = dict(r)
    d["issue_label"] = ISSUE_LABELS.get(d["issue_type"], d["issue_type"])
    return d


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/dashboard/summary")
def summary():
    with db.get_conn() as conn:
        rows = conn.execute("SELECT outcome, language, COUNT(*) c FROM call_sessions GROUP BY outcome, language").fetchall()
        open_tickets = conn.execute("SELECT COUNT(*) FROM tickets WHERE status='open'").fetchone()[0]
        wa = conn.execute("SELECT COUNT(*) FROM call_sessions WHERE whatsapp_logged=1").fetchone()[0]
    outcomes, languages = {}, {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + r["c"]
        languages[r["language"]] = languages.get(r["language"], 0) + r["c"]
    total = sum(outcomes.values())
    handled = outcomes.get("auto_resolved", 0) + outcomes.get("ticket_created", 0)
    decided = handled + outcomes.get("transferred_to_human", 0) + outcomes.get("callback_scheduled", 0)
    return {
        "total_calls": total,
        "handled_without_agent": handled,
        "auto_deflection_rate": round(100 * handled / decided) if decided else 0,
        "open_tickets": open_tickets,
        "whatsapp_summaries_sent": wa,
        "est_agent_minutes_saved": handled * 3,
        "assumption": "3 agent-minutes per call handled without an agent; abandoned and in-progress calls are excluded from the rate",
        "outcomes": outcomes,
        "languages": languages,
        "settings": db.get_settings(),
        "supervisor_configured": bool(engine.supervisor_phone),
        "voice_provider": tts.provider_name(),
        "premium_voice": tts.server_voice_enabled(),
        "call_me_enabled": call_me_enabled(),
    }


@app.patch("/api/dashboard/settings")
def patch_settings(body: dict = Body(...)):
    changes = {}
    for k in ("skip_language_menu", "simulate_after_hours"):
        if k in body:
            changes[k] = "true" if body[k] in (True, "true", 1, "1") else "false"
    for k in ("business_hours_start", "business_hours_end"):
        if k in body:
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(body[k])):
                raise HTTPException(422, f"{k} must be HH:MM (24h)")
            changes[k] = body[k]
    return db.update_settings(changes)


@app.get("/api/calls")
def calls(limit: int = 50):
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM call_sessions ORDER BY created_at DESC, rowid DESC LIMIT ?",
                            (max(1, min(limit, 200)),)).fetchall()
    return [_session_out(r) for r in rows]


@app.get("/api/tickets")
def tickets():
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM tickets ORDER BY status = 'resolved', id DESC LIMIT 100").fetchall()
    return [_ticket_out(r) for r in rows]


@app.patch("/api/tickets/{ticket_id}")
def patch_ticket(ticket_id: str, body: dict = Body(...)):
    status = body.get("status")
    if status not in ("open", "resolved"):
        raise HTTPException(422, "status must be 'open' or 'resolved'")
    with db.get_conn() as conn:
        cur = conn.execute("UPDATE tickets SET status = ?, resolved_at = ? WHERE ticket_id = ?",
                           (status, db.now_iso() if status == "resolved" else None, ticket_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "ticket not found")
        row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
    return _ticket_out(row)


@app.get("/api/orders")
def orders():
    return {"orders": order_service.list_orders(), "statuses": STATUS_LABEL, "hubs": order_service.HUBS}


@app.post("/api/orders", status_code=201)
def create_order(body: dict = Body(...)):
    try:
        o = order_service.create_order(body)
    except order_service.OrderValidationError as e:
        raise HTTPException(422, str(e))
    _prewarm_async([o["order_id"]])
    return o


@app.put("/api/orders/{order_id}")
def update_order(order_id: str, body: dict = Body(...)):
    try:
        o = order_service.update_order(order_id, body)
    except order_service.OrderValidationError as e:
        raise HTTPException(422, str(e))
    if not o:
        raise HTTPException(404, "order not found")
    _prewarm_async([order_id])  # the next caller hears the new status without waiting
    return o


@app.post("/api/orders/reset")
def reset_orders():
    return order_service.reset_sample_orders()


@app.post("/api/demo/reset")
def reset_demo():
    db.init_db(reset=True)
    return {"ok": True}


@app.get("/api/webhooks/latest")
def webhooks_latest():
    out = {}
    with db.get_conn() as conn:
        for provider in ("exotel", "twilio", "simulator"):
            rows = conn.execute("SELECT * FROM webhook_log WHERE provider = ? ORDER BY id DESC LIMIT 6",
                                (provider,)).fetchall()
            out[provider] = [{**dict(r), "request": json.loads(r["request_json"])} for r in rows]
    return out


# ---------------------------------------------------------------------------- UI
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
