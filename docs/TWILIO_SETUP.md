# Wiring a real phone number with Twilio (about 10 minutes)

1. Create a Twilio account (free trial credit). Verify your own mobile number when asked: trial accounts only accept calls from verified numbers and play a short trial message first.
2. **Phone Numbers → Buy a number** (a US number with Voice is the quickest; Indian numbers need regulatory documents).
3. Open the number → **Voice configuration**:
   - *A call comes in*: **Webhook**, `https://<your-app>/api/twilio/voice`, **HTTP POST**
   - *Call status changes* (optional): `https://<your-app>/api/twilio/status`, **HTTP POST**
4. Save, then call the number from your verified phone. The call appears on the dashboard with the **Twilio** badge, and the **Webhook inspector** shows each TwiML response.

Notes
- Calling a US number from India is an international call for the caller.
- To make 0 ring a real person, set `SUPERVISOR_PHONE` (E.164, e.g. `+9198xxxxxxxx`) on the host. On a trial account that number must also be verified.
- Voices: Polly.Aditi for English and Hindi, Google te-IN for Telugu (set in `backend/adapters/twilio.py`).
