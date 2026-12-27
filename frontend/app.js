/* Qwipo Support Ops — Automated IVR Control Room (prototype). No build step, no dependencies. */
(() => {
  "use strict";

  // ------------------------------------------------------------------ utilities
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const timeIST = (iso) => iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }) : "";
  const dateIST = (iso) => iso ? new Date(iso).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }) : "";
  const fmtPhone = (p) => { const m = String(p || "").match(/^\+91(\d{5})(\d{5})$/); return m ? `+91 ${m[1]} ${m[2]}` : esc(p); };
  const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");

  async function api(path, opts = {}) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts, body: opts.body ? JSON.stringify(opts.body) : undefined });
    const text = await res.text();
    let data; try { data = text ? JSON.parse(text) : null; } catch { data = text; }
    if (!res.ok) throw new Error((data && data.detail) || `Request failed (${res.status})`);
    return data;
  }

  function toast(msg, ms = 3200) {
    const el = document.createElement("div");
    el.className = "toast"; el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), ms);
  }

  const OUTCOME = {
    in_progress: ["b-green", "● In call"],
    auto_resolved: ["b-green", "Resolved by IVR"],
    ticket_created: ["b-blue", "Ticket created"],
    transferred_to_human: ["b-violet", "Sent to supervisor"],
    callback_scheduled: ["b-amber", "Callback booked"],
    abandoned: ["b-gray", "Caller hung up"],
  };
  const SOURCE = { exotel: ["b-green", "Exotel live"], twilio: ["b-blue", "Twilio"], simulator: ["b-gray", "Simulator"] };
  const ISSUE_CLASS = { marked_delivered_not_received: "b-red", quantity_mismatch: "b-red", after_hours_callback: "b-amber", supervisor_busy_callback: "b-amber", partner_query: "b-blue" };
  const STATUS_CLASS = { confirmed: "b-gray", packed: "b-blue", out_for_delivery: "b-green", delayed: "b-amber", delivered: "b-violet" };
  const LANG = { en: "EN", te: "TE", hi: "HI" };
  const badge = (cls, txt) => `<span class="badge ${cls}">${esc(txt)}</span>`;

  // ------------------------------------------------------------------ dashboard state
  const ui = { tab: "calls", expanded: new Set(), seen: null, statuses: {}, hubs: [], orders: [], inspector: "simulator", togglePending: 0, offline: false };

  // ------------------------------------------------------------------ tabs
  $$(".tab").forEach((b) => b.addEventListener("click", () => {
    ui.tab = b.dataset.tab;
    $$(".tab").forEach((x) => x.classList.toggle("active", x === b));
    $$(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${ui.tab}`));
    refresh();
  }));

  // ------------------------------------------------------------------ KPIs + settings
  function renderSummary(s) {
    $("#k-total").textContent = s.total_calls;
    const live = (s.outcomes.in_progress || 0);
    $("#k-total-sub").textContent = s.total_calls ? `${live} in progress · ${Object.entries(s.languages).map(([k, v]) => `${LANG[k] || k} ${v}`).join(" · ")}` : "No calls yet";
    $("#k-rate").textContent = s.auto_deflection_rate + "%";
    $("#k-rate-sub").textContent = s.handled_without_agent ? `${s.handled_without_agent} calls · ≈${s.est_agent_minutes_saved} agent-min saved` : "Calls resolved by the IVR or auto-ticketed";
    $("#k-rate-sub").title = s.assumption;
    $("#k-tickets").textContent = s.open_tickets;
    $("#k-wa").textContent = s.whatsapp_summaries_sent;
    if (Date.now() > ui.togglePending) {
      $("#tg-skip").checked = s.settings.skip_language_menu === "true";
      $("#tg-busy").checked = s.settings.simulate_after_hours === "true";
    }
    ui.supervisorConfigured = s.supervisor_configured;
    ui.premiumVoice = s.premium_voice;
    $("#voice-provider").textContent = "Voice: " + s.voice_provider;
    $("#ring-card").classList.toggle("hidden", !s.call_me_enabled);
  }

  [["#tg-skip", "skip_language_menu"], ["#tg-busy", "simulate_after_hours"]].forEach(([sel, key]) => {
    $(sel).addEventListener("change", async (e) => {
      ui.togglePending = Date.now() + 4000;
      try {
        await api("/api/dashboard/settings", { method: "PATCH", body: { [key]: e.target.checked } });
        toast(key === "skip_language_menu"
          ? (e.target.checked ? "New calls go straight to the English main menu" : "New calls start with the language menu")
          : (e.target.checked ? "Pressing 0 now books a callback ticket (supervisor busy)" : "Pressing 0 now transfers to a supervisor during 8 AM–8 PM IST"));
      } catch (err) { e.target.checked = !e.target.checked; toast(err.message); }
    });
  });

  // ------------------------------------------------------------------ calls
  function renderCalls(calls) {
    $("#c-calls").textContent = calls.length;
    const body = $("#calls-body");
    if (!calls.length) {
      body.innerHTML = `<tr><td colspan="6"><div class="empty"><div class="big">No calls yet</div>Open the <b>Test call simulator</b> or try a scenario above. Live Exotel and Twilio calls also appear here.</div></td></tr>`;
      ui.seen = new Set();
      return;
    }
    const firstLoad = ui.seen === null;
    ui.seen = ui.seen || new Set();
    body.innerHTML = calls.map((c) => {
      const isNew = !firstLoad && !ui.seen.has(c.call_sid);
      ui.seen.add(c.call_sid);
      const [oc, ot] = OUTCOME[c.outcome] || ["b-gray", c.outcome];
      const [sc, st] = SOURCE[c.source] || ["b-gray", c.source];
      const path = c.path_history.filter((p) => !p.startsWith("Caller ID")).map((p) => `<span>${esc(p)}</span>`).join("") || `<span>Language menu</span>`;
      const row = `<tr class="call-row${isNew ? " new" : ""}" data-sid="${esc(c.call_sid)}">
        <td class="nowrap">${timeIST(c.created_at)}<div class="small muted">${dateIST(c.created_at)}</div></td>
        <td>${c.matched_retailer ? `<b>${esc(c.matched_retailer)}</b>` : `<span class="muted">Unregistered</span>`}<div class="small muted nowrap">${fmtPhone(c.caller_phone)}</div></td>
        <td>${badge(sc, st)}</td>
        <td><span class="badge b-gray">${LANG[c.language] || esc(c.language)}</span></td>
        <td><div class="path">${path}</div></td>
        <td>${badge(oc, ot)}</td></tr>`;
      return row + (ui.expanded.has(c.call_sid) ? detailRow(c) : "");
    }).join("");
  }

  function detailRow(c) {
    const lines = c.transcript.map((t) => t.role === "ivr"
      ? `<div class="tline ivr"><div class="who">IVR · ${esc(t.state)}${t.action !== "gather" ? " · " + esc(t.action) : ""}</div><div>${esc(t.text)}</div>${t.lang !== "en" ? `<div class="en">${esc(t.en)}</div>` : ""}</div>`
      : `<div class="tline"><div class="who">Caller</div><div>Pressed <b class="mono">${esc(t.digits)}</b></div></div>`).join("");
    const wa = c.whatsapp_logged && c.whatsapp_preview
      ? `<h4>WhatsApp summary (queued)</h4><div class="wa"><div class="wa-h">To ${fmtPhone((c.context && c.context.whatsapp_to) || c.caller_phone)} (registered number) · not sent: no WhatsApp provider connected in the prototype</div>${esc(c.whatsapp_preview)}</div>`
      : `<h4>WhatsApp summary</h4><div class="small muted">None: no order status was read out on this call.</div>`;
    return `<tr class="detail"><td colspan="6"><div class="detail-grid">
      <div><h4>Transcript</h4>${lines}</div>
      <div>${wa}
        <h4 style="margin-top:16px">Call details</h4>
        <div class="small"><span class="muted">Call SID</span> <span class="mono">${esc(c.call_sid)}</span></div>
        <div class="small"><span class="muted">Order discussed</span> ${esc(c.selected_order_id || c.latest_order_id || "—")}</div>
        <div class="small"><span class="muted">Started</span> ${timeIST(c.created_at)} · <span class="muted">Ended</span> ${c.ended_at ? timeIST(c.ended_at) : "—"}</div>
      </div></div></td></tr>`;
  }

  $("#calls-body").addEventListener("click", (e) => {
    const row = e.target.closest("tr.call-row");
    if (!row) return;
    const sid = row.dataset.sid;
    ui.expanded.has(sid) ? ui.expanded.delete(sid) : ui.expanded.add(sid);
    refresh();
  });

  // ------------------------------------------------------------------ tickets
  function renderTickets(tickets) {
    const open = tickets.filter((t) => t.status === "open").length;
    $("#tickets-hint").textContent = tickets.length ? `${open} open` : "";
    const el = $("#tickets-list");
    if (!tickets.length) {
      el.innerHTML = `<div class="empty"><div class="big">No tickets</div>Disputes, partner queries and after-hours callbacks are logged here automatically.</div>`;
      return;
    }
    el.innerHTML = tickets.map((t) => `<div class="ticket${t.status === "resolved" ? " resolved" : ""}">
      <div><span class="tid">${esc(t.ticket_id)}</span> ${badge(ISSUE_CLASS[t.issue_type] || "b-gray", t.issue_label)}</div>
      <div>${t.status === "open" ? `<button class="btn sm" data-resolve="${esc(t.ticket_id)}">Mark resolved</button>` : `<span class="badge b-green">Resolved ✓</span>`}</div>
      <div class="meta">${esc(t.retailer_name || "Unregistered caller")}${t.order_id ? ` · Order ${esc(t.order_id)}` : ""} · ${fmtPhone(t.caller_phone)} · ${timeIST(t.created_at)}</div>
    </div>`).join("");
  }

  $("#tickets-list").addEventListener("click", async (e) => {
    const id = e.target.dataset.resolve;
    if (!id) return;
    e.target.disabled = true;
    try { await api(`/api/tickets/${encodeURIComponent(id)}`, { method: "PATCH", body: { status: "resolved" } }); toast(`${id} marked resolved`); }
    catch (err) { toast(err.message); }
    refresh();
  });

  // two-click confirm, no browser dialogs
  function confirmClick(btn, label, action) {
    let armed = false, timer;
    const original = btn.textContent;
    btn.addEventListener("click", async () => {
      if (!armed) { armed = true; btn.textContent = label; timer = setTimeout(() => { armed = false; btn.textContent = original; }, 3000); return; }
      clearTimeout(timer); armed = false; btn.textContent = original;
      await action();
    });
  }
  confirmClick($("#reset-demo"), "Click again to reset", async () => {
    await api("/api/demo/reset", { method: "POST" });
    ui.expanded.clear(); ui.seen = null;
    toast("Demo reset: calls and tickets cleared, sample orders restored");
    refresh(true);
  });
  confirmClick($("#reset-orders"), "Click again to confirm", async () => {
    await api("/api/orders/reset", { method: "POST" });
    toast("Sample orders restored");
    refresh(true);
  });

  // ------------------------------------------------------------------ orders
  function renderOrders(data) {
    ui.orders = data.orders; ui.statuses = data.statuses; ui.hubs = data.hubs;
    $("#c-orders").textContent = data.orders.length;
    $("#orders-body").innerHTML = data.orders.map((o) => `<tr>
      <td class="mono"><b>${esc(o.order_id)}</b><div class="small muted">${esc(o.tracking_number)}</div></td>
      <td><b>${esc(o.retailer_name)}</b></td>
      <td class="nowrap small">${fmtPhone(o.retailer_phone)}</td>
      <td>${esc(o.hub_city)} <span class="small muted">(sample hub)</span></td>
      <td>${badge(STATUS_CLASS[o.status] || "b-gray", data.statuses[o.status] || o.status)}</td>
      <td class="small">${esc(o.eta)}</td>
      <td class="small">${o.distributor_open ? badge("b-green", "Open") : badge("b-red", "Closed today") + `<div class="muted">Next: ${esc(o.next_delivery_date || "TBC")}</div>`}</td>
      <td class="small muted" style="max-width:220px">${esc(o.items_summary)}</td>
      <td class="nowrap">${inr(o.amount_inr)}</td>
      <td class="small muted">${esc(o.test_scenario)}</td>
      <td><button class="btn sm" data-edit="${esc(o.order_id)}">Edit</button></td></tr>`).join("");
  }

  $("#orders-body").addEventListener("click", (e) => {
    const id = e.target.dataset.edit;
    if (id) openOrderModal(ui.orders.find((o) => o.order_id === id));
  });
  $("#add-order").addEventListener("click", () => openOrderModal(null));

  function openOrderModal(order) {
    const isNew = !order;
    const o = order || { order_id: "", retailer_name: "", retailer_phone: "", hub_city: "Hyderabad", status: "confirmed", eta: "Tomorrow 11:00 AM", distributor_open: true, next_delivery_date: "", items_summary: "", amount_inr: 0 };
    const opts = (obj, sel) => Object.entries(obj).map(([v, l]) => `<option value="${esc(v)}"${v === sel ? " selected" : ""}>${esc(l)}</option>`).join("");
    const hubOpts = ui.hubs.map((h) => `<option${h === o.hub_city ? " selected" : ""}>${esc(h)}</option>`).join("");
    $("#modal-root").innerHTML = `<div class="modal-bg" id="modal-bg"><div class="modal" role="dialog" aria-modal="true">
      <div class="card-h"><h2>${isNew ? "Add sample order" : `Edit order ${esc(o.order_id)} · ${esc(o.retailer_name)}`}</h2><div class="actions"><button class="btn ghost sm" data-close>✕</button></div></div>
      <form class="card-b" id="order-form">
        ${isNew ? `<div class="row-2"><div class="field"><label>Order ID (4 digits)</label><input name="order_id" maxlength="4" inputmode="numeric" required placeholder="e.g. 3456"></div>
          <div class="field"><label>Retailer phone</label><input name="retailer_phone" required placeholder="+91 98480 77777"></div></div>
          <div class="field"><label>Retailer name</label><input name="retailer_name" required placeholder="e.g. Sri Venkateswara Stores"></div>` : ""}
        <div class="row-2">
          <div class="field"><label>Status</label><select name="status">${opts(ui.statuses, o.status)}</select></div>
          <div class="field"><label>Sample hub</label><select name="hub_city">${hubOpts}</select></div>
        </div>
        <div class="field"><label>ETA / delivery time (spoken as written)</label><input name="eta" value="${esc(o.eta)}" required></div>
        <label class="check"><input type="checkbox" name="distributor_open"${o.distributor_open ? " checked" : ""}> Distributor open today</label>
        <div class="field"><label>Next available delivery (read out when distributor is closed)</label><input name="next_delivery_date" value="${esc(o.next_delivery_date)}" placeholder="e.g. Tomorrow 9 AM"></div>
        <div class="row-2">
          <div class="field"><label>Items</label><input name="items_summary" value="${esc(o.items_summary)}"></div>
          <div class="field"><label>Amount (₹)</label><input name="amount_inr" type="number" min="0" value="${esc(o.amount_inr)}"></div>
        </div>
        <div class="form-error" id="form-error"></div>
        <div style="display:flex; gap:8px; justify-content:flex-end"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary" type="submit">${isNew ? "Add order" : "Save changes"}</button></div>
      </form></div></div>`;
    const close = () => { $("#modal-root").innerHTML = ""; };
    $$("[data-close]").forEach((b) => b.addEventListener("click", close));
    $("#modal-bg").addEventListener("click", (e) => { if (e.target.id === "modal-bg") close(); });
    $("#order-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      const body = Object.fromEntries(f.entries());
      body.distributor_open = f.get("distributor_open") === "on";
      try {
        const saved = isNew ? await api("/api/orders", { method: "POST", body }) : await api(`/api/orders/${o.order_id}`, { method: "PUT", body });
        close();
        toast(isNew ? `Order ${saved.order_id} added` : `Order ${saved.order_id} saved. The next call hears: ${ui.statuses[saved.status]} · ${saved.eta}`, 4500);
        refresh(true);
      } catch (err) { $("#form-error").textContent = err.message; }
    });
    const first = $("#order-form input, #order-form select"); if (first) first.focus();
  }

  // ------------------------------------------------------------------ telephony tab
  function urlRow(label, sub, path) {
    const url = location.origin + path;
    return `<div class="url-row"><div class="what">${esc(label)}<small>${esc(sub)}</small></div><code>${esc(url)}</code><button class="btn sm" data-copy="${esc(url)}">Copy</button></div>`;
  }
  function renderUrls() {
    const local = /^(localhost|127\.|0\.0\.0\.0)/.test(location.hostname);
    $("#exotel-urls").innerHTML = (local ? `<div class="small" style="color:var(--amber);margin-bottom:6px">Phone providers can't reach localhost: use the deployed URL for these.</div>` : "") +
      urlRow("Gather applet", "Dynamic URL (JSON)", "/api/exotel/gather") +
      urlRow("Passthru applet", "After Gather · 200 / 302", "/api/exotel/passthru") +
      urlRow("Greeting applet", "Dynamic URL (text/plain)", "/api/exotel/greeting") +
      urlRow("Passthru (route)", "302 Connect · 200 Hangup", "/api/exotel/route") +
      urlRow("Status callback", "Optional", "/api/exotel/status");
    $("#twilio-urls").innerHTML =
      urlRow("A call comes in", "Webhook · HTTP POST", "/api/twilio/voice") +
      urlRow("Call status changes", "Optional · HTTP POST", "/api/twilio/status");
  }
  document.addEventListener("click", async (e) => {
    const url = e.target.dataset && e.target.dataset.copy;
    if (!url) return;
    try { await navigator.clipboard.writeText(url); e.target.textContent = "Copied"; setTimeout(() => (e.target.textContent = "Copy"), 1200); }
    catch { toast("Copy failed: select the URL and copy it manually"); }
  });
  $$("#insp-seg button").forEach((b) => b.addEventListener("click", () => {
    ui.inspector = b.dataset.p;
    $$("#insp-seg button").forEach((x) => x.classList.toggle("active", x === b));
    refresh();
  }));
  const pretty = (s) => { try { return JSON.stringify(typeof s === "string" ? JSON.parse(s) : s, null, 2); } catch { return s; } };
  function renderInspector(data) {
    const rows = data[ui.inspector] || [];
    if (!rows.length) {
      $("#inspector").innerHTML = `<div class="empty"><div class="big">Nothing yet from ${esc(ui.inspector)}</div>${ui.inspector === "simulator" ? "Place a test call to see the exact payloads." : "Requests appear here as soon as the provider calls the webhook URLs above."}</div>`;
      return;
    }
    const r = rows[0];
    const statusCls = r.status_code === 302 ? "b-amber" : "b-green";
    let response = r.response_body;
    if (ui.inspector === "simulator") {
      const p = JSON.parse(r.response_body);
      response = `// Twilio TwiML\n${p.twilio_twiml_preview.replace(/></g, ">\n<")}\n\n// Exotel\n${pretty(p.exotel_preview)}`;
    } else if (r.content_type.includes("json")) response = pretty(response);
    else if (r.content_type.includes("xml")) response = response.replace(/></g, ">\n<");
    $("#inspector").innerHTML = `
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
        <span class="mono"><b>${esc(r.method)}</b> ${esc(r.endpoint)}</span>${badge(statusCls, "HTTP " + r.status_code)}${badge("b-gray", r.content_type)}<span class="small muted">${timeIST(r.created_at)}</span>
      </div>
      <div class="tel-grid"><div><div class="small muted" style="margin-bottom:4px">Request parameters</div><pre class="code">${esc(pretty(r.request))}</pre></div>
      <div><div class="small muted" style="margin-bottom:4px">Response</div><pre class="code">${esc(response)}</pre></div></div>
      ${rows.length > 1 ? `<div class="small muted" style="margin-top:10px">Earlier: ${rows.slice(1).map((x) => `<span class="mono">${esc(x.method)} ${esc(x.endpoint)} → ${x.status_code}</span>`).join(" · ")}</div>` : ""}`;
  }

  // ------------------------------------------------------------------ polling
  let inflight = false;
  async function refresh(force) {
    if (inflight && !force) return;
    inflight = true;
    try {
      const jobs = [api("/api/dashboard/summary"), api("/api/calls"), api("/api/tickets")];
      if (ui.tab === "orders" || !ui.orders.length) jobs.push(api("/api/orders")); else jobs.push(null);
      if (ui.tab === "telephony") jobs.push(api("/api/webhooks/latest")); else jobs.push(null);
      const [s, calls, tickets, orders, hooks] = await Promise.all(jobs);
      renderSummary(s); renderCalls(calls); renderTickets(tickets);
      if (orders) renderOrders(orders);
      if (hooks) renderInspector(hooks);
      if (ui.offline) { ui.offline = false; toast("Reconnected"); }
    } catch (err) {
      if (!ui.offline) { ui.offline = true; toast("Can't reach the server: retrying…"); }
    } finally { inflight = false; }
  }
  setInterval(() => { if (!document.hidden) refresh(); }, 3000);
  renderUrls();
  refresh();

  // ================================================================== SIMULATOR
  const PERSONAS = {
    known: { label: "Sri Lakshmi Kirana · Hyderabad (order 4821)", phone: "+919848011111", hint: "Recognised by caller ID. Try 1 (English) → 1 (track latest order). Then edit order 4821 in the Orders tab and press 1 to hear it again." },
    dispute: { label: "Balaji Super Mart · Secunderabad (order 5104, dispute)", phone: "+919848022222", hint: "Try 1 → 2 (report a problem) → 1 (marked delivered, not received). A priority ticket appears on the dashboard." },
    qty: { label: "Sai Ganesh Traders · Vijayawada (order 6290, quantity + closure)", phone: "+919848033333", hint: "Try 2 (Telugu) → 1 (hear status + distributor closure) → 2 → 2 (quantity mismatch). English subtitles show under each prompt." },
    unknown: { label: "Unregistered caller (+91 90000 00000)", phone: "+919000000000", hint: "Not in the system. Try 1 → 1 → type 7312 then #. Or press 0 for a supervisor." },
    custom: { label: "Custom number…", phone: "", hint: "Enter any number. Sample retailers use +91 98480 11111 … 66666." },
  };
  $("#persona").innerHTML = Object.entries(PERSONAS).map(([k, p]) => `<option value="${k}">${esc(p.label)}</option>`).join("");
  const updatePersonaHint = () => {
    const k = $("#persona").value;
    $("#persona-hint").textContent = PERSONAS[k].hint;
    $("#custom-phone").classList.toggle("hidden", k !== "custom");
  };
  $("#persona").addEventListener("change", updatePersonaHint);
  updatePersonaHint();

  // ---------- drawer
  const openDrawer = () => { $("#drawer").classList.add("open"); $("#drawer-bg").classList.add("open"); };
  const closeDrawer = () => { $("#drawer").classList.remove("open"); $("#drawer-bg").classList.remove("open"); };
  $("#open-sim").addEventListener("click", openDrawer);
  $("#close-sim").addEventListener("click", closeDrawer);
  $("#drawer-bg").addEventListener("click", closeDrawer);
  $$(".tour .step").forEach((b) => b.addEventListener("click", async () => {
    $("#persona").value = b.dataset.persona; updatePersonaHint();
    openDrawer();
    if (call.active) await hangUp(true);
    startCall();
  }));

  // ---------- DTMF tones (Web Audio)
  let audioCtx = null;
  const DTMF = { "1": [697, 1209], "2": [697, 1336], "3": [697, 1477], "4": [770, 1209], "5": [770, 1336], "6": [770, 1477], "7": [852, 1209], "8": [852, 1336], "9": [852, 1477], "*": [941, 1209], "0": [941, 1336], "#": [941, 1477] };
  function tone(key) {
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      const t0 = audioCtx.currentTime, gain = audioCtx.createGain();
      gain.gain.setValueAtTime(0.0001, t0); gain.gain.exponentialRampToValueAtTime(0.08, t0 + 0.01); gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.16);
      gain.connect(audioCtx.destination);
      DTMF[key].forEach((f) => { const o = audioCtx.createOscillator(); o.frequency.value = f; o.connect(gain); o.start(t0); o.stop(t0 + 0.17); });
    } catch { /* audio unavailable: silent keypad */ }
  }

  // ---------- speech: browser voice first, server audio fallback, transcript always
  const LOCALE = { en: "en-IN", te: "te-IN", hi: "hi-IN" };
  const Speech = {
    token: 0, muted: false, audio: null, warned: {},
    voices() { return ("speechSynthesis" in window) ? speechSynthesis.getVoices() : []; },
    pick(lang) {
      const vs = this.voices().map((v) => ({ v, l: v.lang.replace("_", "-").toLowerCase() }));
      const loc = LOCALE[lang].toLowerCase();
      const exact = vs.filter((x) => x.l === loc);
      if (exact.length) return (exact.find((x) => /google|natural|neural/i.test(x.v.name)) || exact[0]).v;
      const pre = vs.filter((x) => x.l.startsWith(lang + "-"));
      if (lang === "en" && pre.length) return (pre.find((x) => x.l === "en-gb") || pre.find((x) => x.l === "en-us") || pre[0]).v;
      return pre.length ? pre[0].v : null;
    },
    stop() {
      this.token++;
      if ("speechSynthesis" in window) speechSynthesis.cancel();
      if (this.audio) { this.audio.pause(); this.audio = null; }
      (this.sources || []).forEach((x) => { try { x.onended = null; x.stop(); } catch { /* already stopped */ } });
      this.sources = [];
      speaking(false);
    },
    sayBrowser(text, voice, my) {
      return new Promise((resolve) => {
        const u = new SpeechSynthesisUtterance(text);
        u.voice = voice; u.lang = voice.lang; u.rate = 1.0;
        const guard = setTimeout(resolve, Math.max(4000, text.length * 110)); // Chrome sometimes never fires onend
        u.onend = u.onerror = () => { clearTimeout(guard); resolve(); };
        if (my === this.token) speechSynthesis.speak(u); else resolve();
      });
    },
    sayServer(key, my) {
      return new Promise((resolve, reject) => {
        if (!key) return reject(new Error("no clip"));
        const a = new Audio(`/api/audio/${key}.mp3`);
        this.audio = a;
        a.onended = resolve; a.onerror = reject;
        if (my !== this.token) return resolve();
        a.play().catch(reject);
      });
    },
    // Plays all server clips of a turn back to back through Web Audio, trimming each clip's leading and
    // trailing silence so there is no dead air between them (the <audio> element adds 0.5-1 s per clip).
    ctx: null,
    async playClips(keys, my) {
      if (!keys.length) throw new Error("no clips");
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) throw new Error("no web audio");
      this.ctx = this.ctx || new AC();
      if (this.ctx.state === "suspended") await this.ctx.resume();
      const ctx = this.ctx;
      const buffers = await Promise.all(keys.map(async (k) => {
        const r = await fetch(`/api/audio/${k}.mp3`);
        if (!r.ok) throw new Error("clip " + r.status);
        return ctx.decodeAudioData(await r.arrayBuffer());
      }));
      if (my !== this.token) return;
      let t = ctx.currentTime + 0.05;
      let last = null;
      this.sources = [];
      buffers.forEach((b, i) => {
        const d = b.getChannelData(0), sr = b.sampleRate, thr = 0.015;
        let s0 = 0, s1 = d.length - 1;
        while (s0 < d.length && Math.abs(d[s0]) < thr) s0++;
        while (s1 > s0 && Math.abs(d[s1]) < thr) s1--;
        const start = Math.max(0, s0 / sr - 0.04), end = Math.min(b.duration, s1 / sr + 0.12);
        const src = ctx.createBufferSource();
        src.buffer = b; src.connect(ctx.destination);
        src.start(t, start, end - start);
        this.sources.push(src);
        t += (end - start) + (i < buffers.length - 1 ? 0.28 : 0);
        last = src;
      });
      await new Promise((resolve) => { last.onended = resolve; });
    },
    async speak(segments) {
      const my = ++this.token;
      if (this.muted) return;
      speaking(true);
      if (ui.premiumVoice && segments.every((x) => (x.clips || []).length)) {
        try {
          await this.playClips(segments.flatMap((x) => x.clips), my);
          if (my === this.token) speaking(false);
          return;
        } catch { /* fall back to playing clip by clip below */ }
        if (my !== this.token) return;
      }
      for (const seg of segments) {
        if (my !== this.token) return;
        const voice = this.pick(seg.lang);
        const sentences = seg.text.split(/(?<=[.!?।])\s+/).filter(Boolean);
        // Natural Sarvam voice from the server when configured; otherwise the browser's own voice.
        const serverFirst = ui.premiumVoice || !voice;
        try {
          if (serverFirst) { for (const key of (seg.clips || [])) { if (my !== this.token) return; await this.sayServer(key, my); } }
          else { for (const s of sentences) { if (my !== this.token) return; await this.sayBrowser(s, voice, my); } }
        } catch {
          try {
            if (my !== this.token) return;
            if (serverFirst && voice) { for (const s of sentences) { if (my !== this.token) return; await this.sayBrowser(s, voice, my); } }
            else if (!serverFirst) { for (const key of (seg.clips || [])) { if (my !== this.token) return; await this.sayServer(key, my); } }
            else throw new Error("no voice");
          } catch {
            if (!this.warned[seg.lang]) { this.warned[seg.lang] = true; sysBubble(`No ${seg.lang === "te" ? "Telugu" : seg.lang === "hi" ? "Hindi" : "English"} voice available in this browser: follow the transcript.`); }
          }
        }
      }
      if (my === this.token) speaking(false);
    },
  };
  if ("speechSynthesis" in window) { speechSynthesis.getVoices(); speechSynthesis.onvoiceschanged = () => speechSynthesis.getVoices(); }
  function speaking(on) { $("#speaking").classList.toggle("hidden", !on); }

  // ---------- keypad
  const KEYS = [["1", ""], ["2", "ABC"], ["3", "DEF"], ["4", "GHI"], ["5", "JKL"], ["6", "MNO"], ["7", "PQRS"], ["8", "TUV"], ["9", "WXYZ"], ["*", ""], ["0", "+"], ["#", ""]];
  $("#keypad").innerHTML = KEYS.map(([k, s]) => `<button class="key" data-key="${k}" disabled>${k}<small>${s || "&nbsp;"}</small></button>`).join("");
  $("#keypad").addEventListener("click", (e) => { const b = e.target.closest(".key"); if (b) press(b.dataset.key); });
  document.addEventListener("keydown", (e) => {
    if (!$("#drawer").classList.contains("open") || /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
    if (e.key === "Escape") return closeDrawer();
    if (DTMF[e.key] && call.active) { e.preventDefault(); const b = $(`.key[data-key="${CSS.escape(e.key)}"]`); b.classList.add("pressed"); setTimeout(() => b.classList.remove("pressed"), 120); press(e.key); }
  });

  // ---------- call
  const call = { sid: null, active: false, busy: false, expected: {}, buffer: "", last: null, started: 0, timer: null };

  function bubble(html, cls) { const el = document.createElement("div"); el.className = "bubble " + cls; el.innerHTML = html; $("#transcript").appendChild(el); $("#transcript").scrollTop = 1e9; return el; }
  function sysBubble(text) { bubble(esc(text), "sys"); }
  function setKeys(on) { $$(".key").forEach((k) => (k.disabled = !on)); }
  function setCallButton(active) {
    const b = $("#call-btn"); b.classList.toggle("end", active);
    $("span", b).textContent = active ? "Hang up" : "Call";
  }
  function tick() { const s = Math.floor((Date.now() - call.started) / 1000); $("#timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`; }
  function showExpect() {
    const ex = call.expected || {};
    if (!call.active) { $("#expect").innerHTML = ""; return; }
    $("#expect").innerHTML = ex.max_digits > 1
      ? `Type the ${ex.max_digits}-digit order number then # &nbsp; <b>${esc(call.buffer.padEnd(ex.max_digits, "_"))}</b>`
      : "Press a key to choose";
  }

  async function startCall() {
    const k = $("#persona").value;
    const phone = k === "custom" ? $("#custom-phone").value.trim() : PERSONAS[k].phone;
    if (k === "custom" && !phone) { toast("Enter a caller number first"); return; }
    Speech.stop();
    $("#transcript").innerHTML = "";
    sysBubble(`Calling Qwipo support from ${phone || "unknown number"}…`);
    call.active = true; call.busy = true; call.buffer = ""; call.started = Date.now();
    clearInterval(call.timer); call.timer = setInterval(tick, 500); tick();
    setCallButton(true); $("#call-status").textContent = "Connected";
    try {
      const r = await api("/api/sim/start", { method: "POST", body: { caller_phone: phone } });
      call.sid = r.call_sid;
      handle(r);
    } catch (err) { sysBubble("Could not start the call: " + err.message); endUI(); }
    finally { call.busy = false; }
    refresh(true);
  }

  async function press(key) {
    if (!call.active || call.busy) return;
    tone(key); Speech.stop();
    const ex = call.expected || {};
    if (ex.max_digits > 1) {
      if (key === "#") return send(call.buffer, call.buffer + "#");
      if (key === "*") { call.buffer = ""; return showExpect(); }
      call.buffer += key; showExpect();
      if (call.buffer.length >= ex.max_digits) return send(call.buffer, call.buffer);
      return;
    }
    send(key, key);
  }

  async function send(digits, shown) {
    call.busy = true; call.buffer = "";
    bubble(`Pressed <span class="mono">${esc(shown || "#")}</span>`, "me");
    try { handle(await api("/api/sim/input", { method: "POST", body: { call_sid: call.sid, digits } })); }
    catch (err) { sysBubble("Error: " + err.message); }
    finally { call.busy = false; }
    refresh(true);
  }

  const STATE_LABEL = { LANGUAGE_MENU: "Language menu", MAIN_MENU: "Main menu", AWAIT_ORDER_ID: "Order number entry", ORDER_NOT_FOUND: "Order not found", ORDER_READBACK: "Order status", DISPUTE_MENU: "Report a problem", TICKET_CREATED: "Ticket created", PARTNER_SUPPORT: "Partner support", ENDED: "Ended" };

  function handle(r) {
    call.last = r; call.expected = r.expected_input || {};
    const tag = r.segments.length > 1 ? "IVR · EN / TE / HI" : `IVR · ${LANG[r.language]}`;
    const sub = r.language !== "en" || r.segments.length > 1 ? `<span class="en">${esc(r.english_translation)}</span>` : "";
    bubble(`<span class="tag">${esc(tag)}</span>${esc(r.spoken_text)}${sub}`, "ivr");
    $("#call-state").textContent = STATE_LABEL[r.state] || r.state; $("#call-state").classList.remove("hidden");
    $("#pv-twilio").textContent = r.twilio_twiml_preview.replace(/></g, ">\n<");
    $("#pv-exotel").textContent = JSON.stringify(r.exotel_preview, null, 2);
    if (r.metadata.ticket_id && (r.state === "TICKET_CREATED" || r.state === "PARTNER_SUPPORT" || r.action === "hangup")) {
      // ticket bubble only once per ticket
      if (call.lastTicket !== r.metadata.ticket_id) { call.lastTicket = r.metadata.ticket_id; sysBubble(`Ticket ${r.metadata.ticket_id} created: see the tickets panel`); }
    }
    if (r.action === "gather") { setKeys(true); showExpect(); Speech.speak(r.segments); return; }
    // call is finishing
    setKeys(false); $("#expect").innerHTML = "";
    Speech.speak(r.segments).then(() => {
      if (!call.active || call.sid !== r.call_sid) return; // caller hung up during the final message
      if (r.action === "dial") sysBubble(r.target ? `Transferring to the supervisor line ${r.target}…` : "Transferred to the supervisor on duty. On a live Exotel or Twilio line this rings the supervisor's phone.");
      else sysBubble("The IVR ended the call. The callback ticket is on the dashboard.");
      endUI();
    });
  }

  function endUI() {
    call.active = false; clearInterval(call.timer); setCallButton(false); setKeys(false);
    $("#call-status").textContent = "Call ended"; $("#expect").innerHTML = "";
  }

  async function hangUp(silent) {
    Speech.stop();
    const sid = call.sid; const wasActive = call.active;
    endUI();
    if (wasActive && sid) { try { await api("/api/sim/end", { method: "POST", body: { call_sid: sid } }); } catch { /* already ended */ } }
    if (!silent) sysBubble("You hung up.");
    refresh(true);
  }

  $("#ring-btn").addEventListener("click", async () => {
    const btn = $("#ring-btn"), phone = $("#ring-phone").value.trim();
    if (!phone) { toast("Enter your mobile number"); return; }
    btn.disabled = true; btn.textContent = "Calling…";
    try {
      await api("/api/call-me", { method: "POST", body: { phone, persona: $("#ring-persona").value } });
      toast("Your phone will ring in a few seconds. Answer and use your keypad.", 6000);
    } catch (err) { toast(err.message, 5000); }
    finally { setTimeout(() => { btn.disabled = false; btn.textContent = "Ring my phone"; }, 4000); }
  });

  $("#call-btn").addEventListener("click", () => (call.active ? hangUp() : startCall()));
  $("#mute").addEventListener("click", () => {
    Speech.muted = !Speech.muted; $("#mute").classList.toggle("on", Speech.muted);
    if (Speech.muted) Speech.stop();
  });
  $("#replay").addEventListener("click", () => { if (call.last) { Speech.stop(); Speech.speak(call.last.segments); } });
})();
