# Wiring an Indian number with Exotel (App Bazaar)

Exotel has no single "send everything to my webhook" mode like Twilio. A call flow is built from applets. This flow uses only Exotel's standard applets and keeps all the logic in the IVR engine.

```
Call Start
  └─► Gather            dynamic URL: https://<your-app>/api/exotel/gather
        └─► Passthru     URL:         https://<your-app>/api/exotel/passthru
              ├─ 200 ─► back to Gather          (the next prompt is fetched dynamically)
              └─ 302 ─► Greeting                dynamic URL: https://<your-app>/api/exotel/greeting
                          └─► Passthru          URL: https://<your-app>/api/exotel/route
                                ├─ 302 ─► Connect   (dial the supervisor number)
                                └─ 200 ─► Hangup    (callback ticket already booked)
```

What each endpoint returns
- `/api/exotel/gather` → `application/json` for the Gather applet: `gather_prompt.text`, `max_input_digits` (1 for menus, 4 for order numbers), `finish_on_key` `#` when typing an order number, `input_timeout`, `repeat_menu`.
- `/api/exotel/passthru` → reads `CallSid`, `CallFrom`, `digits` (Exotel wraps digits in double quotes, e.g. `"4821"`; they are stripped). **200** = stay in the IVR, **302** = the call is finishing.
- `/api/exotel/greeting` → `text/plain`, the final message (transfer notice or callback confirmation).
- `/api/exotel/route` → **302** = connect to supervisor, **200** = hang up.
- All endpoints also answer `HEAD` and both `GET` and `POST`.
- Optional: set the flow's status callback to `/api/exotel/status` so finished calls are marked ended.

Every request is logged in the **Webhook inspector** (Telephony tab, *Exotel*) and calls show live with the **Exotel live** badge.

Account notes (check Exotel's current terms)
- A trial account comes with one test ExoPhone. Exotel's docs say trial outbound calls only go to verified numbers, and KYC is needed to buy production numbers and go live.
- Exotel's text-to-speech language is set on the account. For Telugu and Hindi on live calls, pre-recorded audio per prompt (Gather supports `gather_prompt.audio_url`) sounds best. All prompts are already written in `backend/localization.py`.
