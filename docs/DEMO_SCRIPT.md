# 5-minute demo script

Open the app URL with the **Live calls & tickets** tab visible. Click **Reset demo** twice first for a clean board.

1. **The problem (20 s).** "Retailers say calls go unanswered, orders show delivered but never arrive, and quantities don't match the app. With only a couple of people on support, every one of those calls lands on sales or ops."
2. **Where is my order (60 s).** Scenario **1**. Press `1` (English), `1` (track). Point out: it knew the shop from the caller ID, read the order from the database, mentioned the WhatsApp summary. Close the drawer: the call is on the board as *Resolved by IVR*.
3. **Live data (40 s).** **Sample orders DB** → Edit **4821** → status *Delayed*, ETA *Today 6:15 PM* → Save. Scenario 1 again, `1` `1`: the IVR says the new status.
4. **Dispute → ticket (40 s).** Scenario **2**: `1` `2` `1`. Ticket `QWP-xxxx` appears in the panel. Click **Mark resolved**.
5. **Telugu (40 s).** Scenario **3**: `2` `1`. Telugu prompt with English subtitles, plus *distributor closed today, next delivery tomorrow 9 AM*. Then `2` `2` for a quantity ticket.
6. **No missed calls (30 s).** Turn on **Simulate after-hours**. Any scenario, press `0`: callback ticket booked instead of an unanswered call.
7. **It's real telephony (40 s).** **Telephony setup** tab: webhook URLs for Exotel and Twilio and the inspector showing the exact TwiML / Exotel JSON for the last call. "Same engine for both; your order API plugs in at one file."
8. **Ask (20 s).** "What phone and WhatsApp setup does support use today, and roughly how many calls a day?"
