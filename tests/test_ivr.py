import os
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime

os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["SUPERVISOR_PHONE"] = "+919000000001"
os.environ["TTS_PREFETCH"] = "0"  # no network calls from tests
os.environ["VOICE_MODE"] = "builtin"  # TwiML text assertions; voice tests switch to neural

import pytest
from fastapi.testclient import TestClient

from backend import app as app_module
from backend import db
from backend.ivr_engine import IST, IVREngine

KNOWN = "+919848011111"      # Sri Lakshmi Kirana, order 4821
KNOWN_2 = "+919848022222"    # Balaji Super Mart, order 5104
UNKNOWN = "+919000000000"

DAY = lambda: datetime(2026, 12, 28, 11, 0, tzinfo=IST)     # 11:00 IST, inside 08:00-20:00
NIGHT = lambda: datetime(2026, 12, 28, 22, 30, tzinfo=IST)  # 22:30 IST


@pytest.fixture(autouse=True)
def fresh_db():
    db.init_db(reset=True)
    yield


@pytest.fixture
def client():
    with TestClient(app_module.app) as c:
        yield c


@pytest.fixture
def day_engine():
    return IVREngine(clock=DAY, supervisor_phone="+919000000001")


def run(engine, phone, *keys, sid="T1", source="simulator"):
    r = engine.start_call(sid, phone, source)
    for k in keys:
        r = engine.handle_input(sid, k)
    return r


def tickets():
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM tickets ORDER BY id")]


def session(sid):
    with db.get_conn() as conn:
        return dict(conn.execute("SELECT * FROM call_sessions WHERE call_sid=?", (sid,)).fetchone())


# 1. Caller ID recognition ------------------------------------------------------------
def test_known_caller_greeted_by_name(day_engine):
    r = run(day_engine, KNOWN, "1")
    assert r.state == "MAIN_MENU"
    assert "Welcome back, Sri Lakshmi Kirana" in r.spoken_text
    assert "4 8 2 1" in r.spoken_text


def test_phone_formats_are_normalised(day_engine):
    for i, fmt in enumerate(["09848011111", "919848011111", "+91 98480-11111", "9848011111"]):
        r = run(day_engine, fmt, "1", sid=f"F{i}")
        assert r.metadata["matched_retailer"] == "Sri Lakshmi Kirana", fmt


def test_unknown_caller_gets_generic_menu(day_engine):
    r = run(day_engine, UNKNOWN, "1")
    assert r.metadata["matched_retailer"] is None
    assert "4-digit order number" in r.spoken_text


def test_known_caller_press_1_reads_latest_order_directly(day_engine):
    r = run(day_engine, KNOWN, "1", "1")
    assert r.state == "ORDER_READBACK"
    assert "out for delivery" in r.spoken_text and "Today 4:30 PM" in r.spoken_text


# 2. Languages ------------------------------------------------------------------------
def test_language_menu_has_three_voices(day_engine):
    r = day_engine.start_call("L0", KNOWN, "simulator")
    assert r.state == "LANGUAGE_MENU"
    assert [s["lang"] for s in r.segments] == ["en", "te", "hi"]


@pytest.mark.parametrize("key,lang,word", [("1", "en", "Welcome back"), ("2", "te", "స్వాగతం"), ("3", "hi", "स्वागत")])
def test_language_selection(day_engine, key, lang, word):
    r = run(day_engine, KNOWN, key, sid=f"L{key}")
    assert r.language == lang and word in r.spoken_text
    assert "Welcome back" in r.english_translation  # English subtitle always present


def test_telugu_readback_translates_status_and_hub(day_engine):
    r = run(day_engine, KNOWN, "2", "1")
    assert "డెలివరీ కోసం బయలుదేరింది" in r.spoken_text and "హైదరాబాద్" in r.spoken_text
    assert "out for delivery" in r.english_translation


def test_invalid_language_twice_defaults_to_english(day_engine):
    r = run(day_engine, KNOWN, "7")
    assert r.state == "LANGUAGE_MENU" and r.spoken_text.startswith("Sorry")
    r = day_engine.handle_input("T1", "9")
    assert r.state == "MAIN_MENU" and r.language == "en"


def test_skip_language_menu(day_engine):
    db.update_settings({"skip_language_menu": "true"})
    r = day_engine.start_call("S1", KNOWN, "simulator")
    assert r.state == "MAIN_MENU"
    assert r.spoken_text.startswith("Thank you for calling Qwipo DigiDukaan support. Welcome back")


# 3. Order tracking -------------------------------------------------------------------
def test_manual_order_lookup(day_engine):
    r = run(day_engine, UNKNOWN, "1", "1", "7312#")
    assert r.state == "ORDER_READBACK"
    assert "Deccan Provision Store" in r.spoken_text and "packed" in r.spoken_text


def test_distributor_closure_is_announced(day_engine):
    r = run(day_engine, UNKNOWN, "1", "1", "6290")
    assert "distributor is closed today" in r.spoken_text and "Tomorrow 9 AM" in r.spoken_text


def test_readback_marks_auto_resolved_and_whatsapp(day_engine):
    run(day_engine, KNOWN, "1", "1")
    s = session("T1")
    assert s["outcome"] == "auto_resolved" and s["whatsapp_logged"] == 1
    assert "QWP-HYD-8821" in s["whatsapp_preview"]


def test_order_edit_is_reflected_on_next_readback(client):
    sid = client.post("/api/sim/start", json={"caller_phone": KNOWN}).json()["call_sid"]
    client.post("/api/sim/input", json={"call_sid": sid, "digits": "1"})
    r = client.post("/api/sim/input", json={"call_sid": sid, "digits": "1"}).json()
    assert "out for delivery" in r["spoken_text"]
    res = client.put("/api/orders/4821", json={"status": "delayed", "eta": "Today 6:15 PM"})
    assert res.status_code == 200
    r = client.post("/api/sim/input", json={"call_sid": sid, "digits": "1"}).json()  # "hear again"
    assert "delayed" in r["spoken_text"] and "Today 6:15 PM" in r["spoken_text"]


# 4. Disputes -------------------------------------------------------------------------
@pytest.mark.parametrize("key,issue", [("1", "marked_delivered_not_received"), ("2", "quantity_mismatch")])
def test_dispute_creates_ticket(day_engine, key, issue):
    r = run(day_engine, KNOWN_2, "1", "2", key)
    assert r.state == "TICKET_CREATED"
    t = tickets()[-1]
    assert t["issue_type"] == issue and t["order_id"] == "5104" and t["retailer_name"] == "Balaji Super Mart"
    assert t["ticket_id"] == r.metadata["ticket_id"] and t["ticket_id"].startswith("QWP-")
    assert "Q W P" in r.spoken_text
    assert session("T1")["outcome"] == "ticket_created"


def test_dispute_after_readback_uses_selected_order(day_engine):
    run(day_engine, UNKNOWN, "1", "1", "6290", "2", "2")
    assert tickets()[-1]["order_id"] == "6290"
    assert tickets()[-1]["retailer_name"] == "Sai Ganesh Traders"


def test_unknown_caller_partner_support_logs_ticket(day_engine):
    r = run(day_engine, UNKNOWN, "1", "3")
    assert r.state == "PARTNER_SUPPORT" and tickets()[-1]["issue_type"] == "partner_query"


# 5. Retries --------------------------------------------------------------------------
def test_order_not_found_then_retry_then_found(day_engine):
    r = run(day_engine, UNKNOWN, "1", "1", "1234")
    assert r.state == "ORDER_NOT_FOUND" and "1 2 3 4" in r.spoken_text
    r = day_engine.handle_input("T1", "1")
    assert r.state == "AWAIT_ORDER_ID"
    r = day_engine.handle_input("T1", "4821")
    assert r.state == "ORDER_READBACK"


def test_two_unknown_orders_transfer_to_supervisor(day_engine):
    r = run(day_engine, UNKNOWN, "1", "1", "1234", "1", "5555")
    assert r.action == "dial" and r.target == "+919000000001"
    assert session("T1")["outcome"] == "transferred_to_human"


def test_two_invalid_menu_keys_transfer(day_engine):
    r = run(day_engine, KNOWN, "1", "9")
    assert r.state == "MAIN_MENU" and r.spoken_text.startswith("Sorry")
    r = day_engine.handle_input("T1", "8")
    assert r.action == "dial"


def test_input_after_call_ended_is_ignored(day_engine):
    r = run(day_engine, KNOWN, "1", "0")
    again = day_engine.handle_input("T1", "1")
    assert again.action == r.action == "dial"


# 6. Business hours -------------------------------------------------------------------
def test_business_hours_transfer(day_engine):
    r = run(day_engine, KNOWN, "1", "0")
    assert r.action == "dial" and "Connecting you" in r.spoken_text and tickets() == []


def test_after_hours_books_callback():
    eng = IVREngine(clock=NIGHT, supervisor_phone="+919000000001")
    r = run(eng, KNOWN, "1", "0")
    assert r.action == "hangup" and "8 AM to 8 PM" in r.spoken_text
    assert tickets()[-1]["issue_type"] == "after_hours_callback"
    assert session("T1")["outcome"] == "callback_scheduled"


def test_simulated_busy_books_callback(day_engine):
    db.update_settings({"simulate_after_hours": "true"})
    r = run(day_engine, KNOWN, "1", "0")
    assert r.action == "hangup" and tickets()[-1]["issue_type"] == "supervisor_busy_callback"


# 7. Exotel ---------------------------------------------------------------------------
def test_exotel_head_requests(client):
    for path in ("/api/exotel/gather", "/api/exotel/greeting", "/api/exotel/passthru"):
        assert client.head(path).status_code == 200


def test_exotel_greeting_is_text_plain(client):
    r = client.get("/api/exotel/greeting", params={"CallSid": "E1", "CallFrom": "09848011111"})
    assert r.headers["content-type"].startswith("text/plain")
    assert "Qwipo DigiDukaan" in r.text


def test_exotel_gather_returns_applet_json(client):
    r = client.get("/api/exotel/gather", params={"CallSid": "E2", "CallFrom": "09848011111"})
    assert r.headers["content-type"].startswith("application/json")
    body = r.json()
    assert "gather_prompt" in body and body["max_input_digits"] == 1


def test_exotel_strips_quotes_and_routes(client):
    client.get("/api/exotel/gather", params={"CallSid": "E3", "CallFrom": "09000000000"})
    r = client.get("/api/exotel/passthru", params={"CallSid": "E3", "digits": '"1"'})
    assert r.status_code == 200
    r = client.post("/api/exotel/passthru", data={"CallSid": "E3", "digits": '"1"'})  # form body
    assert r.status_code == 200
    g = client.get("/api/exotel/gather", params={"CallSid": "E3"}).json()
    assert g["max_input_digits"] == 4 and g["finish_on_key"] == "#"
    r = client.get("/api/exotel/passthru", params={"CallSid": "E3", "digits": '"4821"'})
    assert r.status_code == 200 and "Sri Lakshmi Kirana" in r.text  # quotes stripped -> order found


def test_exotel_passthru_302_on_transfer_and_route(client, monkeypatch):
    monkeypatch.setattr(app_module.engine, "_clock", DAY)
    client.get("/api/exotel/gather", params={"CallSid": "E4", "CallFrom": "09848011111"})
    client.get("/api/exotel/passthru", params={"CallSid": "E4", "digits": '"1"'})
    r = client.get("/api/exotel/passthru", params={"CallSid": "E4", "digits": '"0"'}, follow_redirects=False)
    assert r.status_code == 302
    assert client.get("/api/exotel/route", params={"CallSid": "E4"}, follow_redirects=False).status_code == 302


def test_exotel_after_hours_route_hangs_up(client, monkeypatch):
    monkeypatch.setattr(app_module.engine, "_clock", NIGHT)
    client.get("/api/exotel/gather", params={"CallSid": "E5", "CallFrom": "09848011111"})
    client.get("/api/exotel/passthru", params={"CallSid": "E5", "digits": '"1"'})
    r = client.get("/api/exotel/passthru", params={"CallSid": "E5", "digits": '"0"'}, follow_redirects=False)
    assert r.status_code == 302  # finishing: play goodbye
    assert client.get("/api/exotel/route", params={"CallSid": "E5"}, follow_redirects=False).status_code == 200


def test_exotel_calls_show_on_dashboard(client):
    client.get("/api/exotel/gather", params={"CallSid": "E6", "CallFrom": "09848011111"})
    calls = client.get("/api/calls").json()
    assert calls[0]["call_sid"] == "E6" and calls[0]["source"] == "exotel"


# 8. Twilio ---------------------------------------------------------------------------
def test_twilio_voice_returns_valid_twiml(client):
    r = client.post("/api/twilio/voice", data={"CallSid": "TW1", "From": KNOWN})
    assert r.headers["content-type"].startswith("application/xml")
    root = ET.fromstring(r.text)
    gather = root.find("Gather")
    assert gather is not None and gather.get("action") == "/api/twilio/gather"
    assert [s.get("language") for s in gather.findall("Say")] == ["en-IN", "te-IN", "hi-IN"]


def test_twilio_order_entry_and_dial(client, monkeypatch):
    monkeypatch.setattr(app_module.engine, "_clock", DAY)
    client.post("/api/twilio/voice", data={"CallSid": "TW2", "From": UNKNOWN})
    client.post("/api/twilio/gather", data={"CallSid": "TW2", "Digits": "1"})
    r = client.post("/api/twilio/gather", data={"CallSid": "TW2", "Digits": "1"})
    g = ET.fromstring(r.text).find("Gather")
    assert g.get("numDigits") == "4" and g.get("finishOnKey") == "#"
    r = client.post("/api/twilio/gather", data={"CallSid": "TW2", "Digits": "7312"})
    assert "Deccan Provision Store" in r.text
    r = client.post("/api/twilio/gather", data={"CallSid": "TW2", "Digits": "0"})
    assert ET.fromstring(r.text).find("Dial").text == "+919000000001"


def test_twilio_timeout_without_digits_reprompts(client):
    client.post("/api/twilio/voice", data={"CallSid": "TW3", "From": KNOWN})
    r = client.post("/api/twilio/gather", data={"CallSid": "TW3"})
    assert "Sorry" in ET.fromstring(r.text).find("Gather").find("Say").text


def test_twilio_escapes_xml(client):
    client.put("/api/orders/4821", json={"eta": "Today <5 PM> & later"})
    client.post("/api/twilio/voice", data={"CallSid": "TW4", "From": KNOWN})
    client.post("/api/twilio/gather", data={"CallSid": "TW4", "Digits": "1"})
    r = client.post("/api/twilio/gather", data={"CallSid": "TW4", "Digits": "1"})
    ET.fromstring(r.text)  # raises if invalid XML
    assert "&lt;5 PM&gt; &amp; later" in r.text


# Ops API -----------------------------------------------------------------------------
def test_summary_kpis(client, monkeypatch):
    monkeypatch.setattr(app_module.engine, "_clock", DAY)
    for sid, keys in (("A", ["1", "1"]), ("B", ["1", "2", "1"]), ("C", ["1", "0"])):
        s = client.post("/api/sim/start", json={"caller_phone": KNOWN}).json()["call_sid"]
        for k in keys:
            client.post("/api/sim/input", json={"call_sid": s, "digits": k})
    k = client.get("/api/dashboard/summary").json()
    assert k["total_calls"] == 3 and k["auto_deflection_rate"] == 67
    assert k["open_tickets"] == 1 and k["whatsapp_summaries_sent"] == 1


def test_ticket_resolve(client, day_engine):
    run(day_engine, KNOWN_2, "1", "2", "1")
    tid = tickets()[-1]["ticket_id"]
    assert client.patch(f"/api/tickets/{tid}", json={"status": "resolved"}).json()["status"] == "resolved"
    assert client.get("/api/dashboard/summary").json()["open_tickets"] == 0


def test_order_crud_and_validation(client):
    assert client.post("/api/orders", json={"order_id": "12", "retailer_name": "X", "retailer_phone": KNOWN}).status_code == 422
    r = client.post("/api/orders", json={"order_id": "3333", "retailer_name": "New Kirana",
                                         "retailer_phone": "98765 43210", "hub_city": "Vijayawada"})
    assert r.status_code == 201 and r.json()["tracking_number"] == "QWP-VJA-3333"
    assert r.json()["retailer_phone"] == "+919876543210"
    assert client.put("/api/orders/3333", json={"status": "teleported"}).status_code == 422
    assert client.put("/api/orders/0000", json={"eta": "x"}).status_code == 404
    assert len(client.post("/api/orders/reset").json()) == 6


def test_settings_toggle(client):
    s = client.patch("/api/dashboard/settings", json={"skip_language_menu": True}).json()
    assert s["skip_language_menu"] == "true"
    assert client.patch("/api/dashboard/settings", json={"business_hours_start": "8am"}).status_code == 422


def test_sim_end_marks_abandoned(client):
    sid = client.post("/api/sim/start", json={"caller_phone": UNKNOWN}).json()["call_sid"]
    assert client.post("/api/sim/end", json={"call_sid": sid}).json()["outcome"] == "abandoned"


def test_sim_response_includes_provider_previews(client):
    r = client.post("/api/sim/start", json={"caller_phone": KNOWN}).json()
    assert "<Response>" in r["twilio_twiml_preview"]
    assert r["exotel_preview"]["passthru"]["status_code"] == 200


def test_ui_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Control Room" in r.text


def test_whatsapp_goes_to_order_registered_number_not_caller(client):
    sid = client.post("/api/sim/start", json={"caller_phone": UNKNOWN}).json()["call_sid"]
    for k in ("1", "1", "7312"):
        client.post("/api/sim/input", json={"call_sid": sid, "digits": k})
    call = client.get("/api/calls").json()[0]
    assert call["context"]["whatsapp_to"] == "+919848044444"



# Voice (Sarvam) -----------------------------------------------------------------------
from backend import tts
import shutil


def clear_audio_cache():
    tts._mem.clear()
    shutil.rmtree(tts._cache_dir(), ignore_errors=True)


@pytest.fixture
def fake_sarvam(monkeypatch):
    calls = []
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setenv("VOICE_MODE", "neural")
    monkeypatch.setattr(tts, "_sarvam", lambda lang, text: calls.append((lang, text)) or b"ID3-fake-mp3")
    clear_audio_cache()
    return calls


def test_twilio_plays_sarvam_audio_with_absolute_urls(client, fake_sarvam):
    r = client.post("/api/twilio/voice", data={"CallSid": "V1", "From": KNOWN})
    plays = [p.text for p in ET.fromstring(r.text).iter("Play")]
    assert len(plays) == 3 and all(p.startswith("http://testserver/api/audio/") for p in plays)
    audio = client.get(plays[1].replace("http://testserver", ""))
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/mpeg"
    assert fake_sarvam[-1][0] == "te"  # Telugu sentence synthesised by Sarvam


def test_twilio_uses_builtin_say_when_configured(client, monkeypatch):
    monkeypatch.setenv("VOICE_MODE", "builtin")
    r = client.post("/api/twilio/voice", data={"CallSid": "V2", "From": KNOWN})
    assert "<Play>" not in r.text and "<Say" in r.text


def test_audio_only_serves_registered_clips(client):
    assert client.get("/api/audio/" + "0" * 24 + ".mp3").status_code == 404
    assert client.get("/api/audio/not-a-key.mp3").status_code == 404


def test_voice_fallback_chain(monkeypatch):
    boom = lambda l, t: (_ for _ in ()).throw(RuntimeError("down"))
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setattr(tts, "_sarvam", boom)
    monkeypatch.setattr(tts, "_edge", lambda l, t: b"neural")
    assert tts.synthesize("hi", "नमस्ते") == b"neural"
    monkeypatch.setattr(tts, "_edge", boom)
    monkeypatch.setattr(tts, "_gtts", lambda l, t: b"fallback")
    assert tts.synthesize("hi", "नमस्ते") == b"fallback"


def test_neural_voice_is_default_without_sarvam(client, monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("VOICE_MODE", raising=False)  # the default mode
    monkeypatch.setattr(tts, "_edge", lambda l, t: b"neural-" + l.encode())
    clear_audio_cache()
    r = client.post("/api/twilio/voice", data={"CallSid": "V3", "From": KNOWN})
    plays = [p.text for p in ET.fromstring(r.text).iter("Play")]
    assert len(plays) == 3
    assert client.get(plays[1].replace("http://testserver", "")).content == b"neural-te"


def test_sim_segments_carry_audio_keys(client):
    r = client.post("/api/sim/start", json={"caller_phone": KNOWN}).json()
    assert all(len(seg["audio_key"]) == 24 for seg in r["segments"])


# Ring my phone ------------------------------------------------------------------------
@pytest.fixture
def twilio_env(monkeypatch):
    for k, v in {"TWILIO_ACCOUNT_SID": "AC123", "TWILIO_AUTH_TOKEN": "tok", "TWILIO_FROM_NUMBER": "+15550001111"}.items():
        monkeypatch.setenv(k, v)
    app_module._call_log.clear()
    sent = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b'{"sid": "CA999"}'

    def fake_urlopen(req, timeout=0):
        sent.append(req)
        return Resp()
    monkeypatch.setattr(app_module.urllib.request, "urlopen", fake_urlopen)
    return sent


def test_call_me_disabled_without_credentials(client, monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    assert client.post("/api/call-me", json={"phone": "9876543210"}).status_code == 503


def test_call_me_places_twilio_call(client, twilio_env):
    r = client.post("/api/call-me", json={"phone": "98765 43210", "persona": "qty"})
    assert r.status_code == 200 and r.json()["call_sid"] == "CA999"
    req = twilio_env[0]
    assert req.full_url.endswith("/Accounts/AC123/Calls.json")
    body = req.data.decode()
    assert "To=%2B919876543210" in body and "persona%3Dqty" in body


def test_call_me_validates_and_rate_limits(client, twilio_env):
    assert client.post("/api/call-me", json={"phone": "12345"}).status_code == 422
    assert client.post("/api/call-me", json={"phone": "+15551234567"}).status_code == 422
    for _ in range(3):
        assert client.post("/api/call-me", json={"phone": "9876543210"}).status_code == 200
    assert client.post("/api/call-me", json={"phone": "9876543210"}).status_code == 429


def test_outbound_call_acts_as_persona(client):
    r = client.post("/api/twilio/voice?persona=qty",
                    data={"CallSid": "OB1", "From": "+15550001111", "To": "+919876543210", "Direction": "outbound-api"})
    assert r.status_code == 200
    assert client.get("/api/calls").json()[0]["matched_retailer"] == "Sai Ganesh Traders"


def test_outbound_call_as_self_is_unregistered(client):
    client.post("/api/twilio/voice?persona=unknown",
                data={"CallSid": "OB2", "From": "+15550001111", "To": "+919876543210", "Direction": "outbound-api"})
    call = client.get("/api/calls").json()[0]
    assert call["matched_retailer"] is None and call["caller_phone"] == "+919876543210"
