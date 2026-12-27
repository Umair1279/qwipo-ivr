# Real phone calls with Twilio

There are two ways to hear the IVR on a real phone. Both use the same Twilio account.

## A. "Ring my phone" (best for a founder demo)
The visitor types their Indian mobile number on the dashboard and the IVR **calls them** within seconds. They answer and use their keypad. Receiving the call is free for them, and they need no app, PIN or international dialling.

1. Create a Twilio account and **upgrade it** (add the minimum top-up). Trial accounts can only call numbers you have verified yourself, so the founder's phone wouldn't ring.
2. Buy a number with Voice (a US number is fine for outbound).
3. **Voice → Settings → Geo permissions:** enable **India**. Without this Twilio refuses calls to +91 numbers.
4. On Railway, set the service variables `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` (Console → Account info) and `TWILIO_FROM_NUMBER` (the number you bought, e.g. `+1415…`).
5. Redeploy. A green **"Hear it on a real phone"** bar appears on the dashboard.

Safety: only Indian mobile numbers (+91 6–9xxxxxxxxx), at most 3 calls per number per hour and 40 a day per deployment, so a shared link can't run up the bill.

## B. Dial in
Open the Twilio number → **Voice configuration**:
- *A call comes in*: Webhook, `https://<your-app>/api/twilio/voice`, HTTP POST
- *Call status changes* (optional): `https://<your-app>/api/twilio/status`, HTTP POST

Note: dialling a US number from India is an international call for the caller, so A is the better demo.

## Voice
With `SARVAM_API_KEY` set, calls play Sarvam AI Bulbul audio (natural Indian English, Telugu and Hindi) generated and cached by this server (`<Play>`). Without it Twilio's built-in voices are used (`<Say>`, Polly.Aditi / Google te-IN).

To make 0 ring a real person, set `SUPERVISOR_PHONE` (E.164).
