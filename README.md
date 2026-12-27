# Qwipo Support IVR + Ops Control Room (prototype)

A phone IVR that answers Qwipo DigiDukaan retailer calls **before they reach a person**, plus the internal dashboard ops would use to watch it live.

**▶ Live demo: https://qwipo-ivr.onrender.com** (click a scenario in the dark bar to place a test call in your browser)

Retailers call a normal phone number from any keypad phone. The IVR:

- **recognises the retailer by caller ID** and offers their latest order straight away
- **reads out live order status**, ETA and **distributor closure / next delivery date** in **English, Telugu or Hindi**
- **turns the two most common complaints into priority tickets** automatically: *marked delivered but not received* and *delivered quantity differs from the app*
- **queues a WhatsApp summary** of the order status to the registered number
- **transfers to a supervisor** on 0 (or after repeated invalid input), and **after hours books a callback ticket** instead of letting the call go unanswered

> Built as an independent proof of work. Not an official Qwipo product. All retailers, orders, hubs and phone numbers are **sample data**.

**Why these flows:** recent DigiDukaan reviews mention unanswered calls, orders marked delivered that never arrived (with support unable to find the order under the retailer's number), and quantity mismatches. The prototype targets exactly those three.

---

## Try it (60 seconds, no phone needed)

Open the app and click a scenario in the dark **"Try it in 60 seconds"** bar. A browser softphone opens as that retailer: you hear the IVR, answer with the on-screen keypad (or your keyboard), and the call and any ticket appear on the dashboard in real time.

| Scenario | Caller | Keys | What you see |
|---|---|---|---|
| Where is my order? | Sri Lakshmi Kirana | `1` `1` | Recognised by caller ID, order 4821 read out, WhatsApp summary queued |
| Live edit | same | edit order 4821 in **Sample orders DB**, then press `1` again | IVR reads the new status on the very next prompt |
| Marked delivered, not received | Balaji Super Mart | `1` `2` `1` | Priority ticket `QWP-xxxx` appears in the tickets panel |
| Wrong quantity, in Telugu | Sai Ganesh Traders | `2` `1` `2` `2` | Telugu prompts with English subtitles, distributor-closed notice, ticket |
| New caller | Unregistered number | `1` `1` `7312#` | Manual order lookup |
| Supervisor | any | `0` | 8 AM–8 PM IST: transfer. Toggle **Simulate after-hours** → callback ticket |

## Real phone calls and natural voices

- **Ring my phone:** with Twilio configured, a visitor types their Indian mobile number on the dashboard and the IVR calls them within seconds. They answer and press keys on their real phone, and the call shows live on the dashboard ([setup](docs/TWILIO_SETUP.md)).
- **Natural Indian voices:** prompts are spoken by **Sarvam AI Bulbul** (voice "Priya": Indian English, Telugu, Hindi), in the simulator and on real calls. Prompts are written to be spoken (natural times like "आज शाम 4:30 बजे तक"), split into sentence clips, and every predictable prompt ships **pre-generated** in `backend/voice_cache/`, so playback starts instantly and deploys cost nothing. New sentences (ticket numbers, edited orders) are generated on the fly while earlier sentences play, under a daily character cap (`SARVAM_DAILY_CHARS`). Without a Sarvam key, free Microsoft neural voices (Neerja, Shruti, Swara) are used; gTTS is the last resort so the demo never goes silent. Regenerate the bundle after changing prompts with `scripts/bundle_voice.py`.

## What's inside

```
backend/
  ivr_engine.py      provider-agnostic state machine (no HTTP, no XML inside)
  order_service.py   the only module that reads orders → swap for Qwipo's order API
  localization.py    every prompt in en-IN / te-IN / hi-IN
  tts.py             Sarvam Bulbul voice (Microsoft neural / gTTS fallbacks), clip cache, daily cap
  voice_cache/       pre-generated Sarvam audio for every predictable prompt, cached audio clips for simulator + phone
  adapters/exotel.py Exotel App Bazaar: Gather JSON, Passthru 200/302, Greeting text/plain
  adapters/twilio.py TwiML (<Gather>, <Say> per language, <Dial>)
  adapters/simulator.py  browser softphone + provider payload previews
  app.py             FastAPI: webhooks + ops API + serves the dashboard
  db.py              SQLite schema + sample data
frontend/            Ops Control Room (plain HTML/CSS/JS, no build step)
tests/test_ivr.py    62 pytest cases
docs/                demo script, Exotel and Twilio setup
```

```
 Caller ─► Exotel / Twilio ─► adapter ─┐
 Browser softphone ─► simulator ───────┼─► IVR engine ─► order_service ─► (SQLite now, Qwipo API later)
                                       │        │
                                       │        └─► tickets, call log, WhatsApp queue ─► Ops dashboard (3 s refresh)
```

**Design choices**
- **Keypad (DTMF) input, not speech recognition:** reliable in noisy shops and warehouses, works on any phone, costs nothing per call. Voice AI can be added later behind the same engine.
- **One engine, thin adapters:** the flow is written once. Exotel and Twilio are ~50-line adapters; any provider Qwipo already uses is one more file.
- **One service, one origin:** FastAPI serves the webhooks and the dashboard. One Docker image, no CORS, deploys anywhere.

## Run locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn backend.app:app --reload        # http://localhost:8000
.venv/bin/python -m pytest tests -q               # 62 passed
```

or `docker build -t qwipo-ivr . && docker run -p 8000:8000 qwipo-ivr`.

Environment variables (see `.env.example`): `SARVAM_API_KEY` (natural voices), `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM_NUMBER` (Ring my phone), `SUPERVISOR_PHONE` (number that 0 rings; empty = demo mode), `DATABASE_PATH`, `PORT`.

## Deploy

Deployed on **Render's free tier** as one Docker service (`render.yaml`, Singapore region, `/api/health` check). Free instances sleep after 15 idle minutes; a GitHub Actions job pings the app every 10 minutes so a visitor doesn't wait for a cold start. Data is sample data and resets on redeploy.

Any Docker host works (Railway, Fly.io, Cloud Run).

## Live phone calls

- **Twilio** (fastest to wire): [docs/TWILIO_SETUP.md](docs/TWILIO_SETUP.md)
- **Exotel** (Indian numbers): [docs/EXOTEL_SETUP.md](docs/EXOTEL_SETUP.md). Note: Exotel trial accounts only connect verified numbers and need KYC to go live, so for a demo to someone else the browser simulator is the reliable path.

## Going to production

| Piece | Prototype | Production |
|---|---|---|
| Orders | SQLite sample table | `order_service.py` calls Qwipo's order API (same function signatures) |
| Telephony | Exotel / Twilio adapters | whichever provider Qwipo uses; Telugu/Hindi audio as pre-recorded or neural TTS files |
| WhatsApp | summary text queued and shown | sent through the WhatsApp Business API provider in use |
| Tickets | SQLite table + dashboard | pushed to the existing helpdesk / sheet / Kafka topic |
| Security | open demo | auth on the dashboard, provider signature checks on webhooks |

## Questions this prototype can't answer yet

1. Which phone, helpdesk and WhatsApp tools does support run on today?
2. Roughly how many support calls a day, and what share are "where is my order"?
