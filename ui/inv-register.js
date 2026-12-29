(function initInvestmentRegister() {
  const byId = id => document.getElementById(id);
  const statusEl = byId("ir-status");
  if (!statusEl) return;

  const invFile = byId("ir-file-investments");
  const evFile = byId("ir-file-events");
  const lblInv = byId("ir-lbl-inv");
  const lblEv = byId("ir-lbl-ev");
  const importBtn = byId("ir-btn-import");
  const syncNotesBtn = byId("ir-btn-sync-notes");
  const addInvBtn = byId("ir-btn-add-inv");
  const invDialog = byId("ir-inv-dialog");
  const invDialogTitle = byId("ir-inv-dialog-title");
  const invDialogClose = byId("ir-inv-dialog-close");
  const invDialogErr = byId("ir-inv-dialog-error");
  const invForm = byId("ir-inv-form");
  const saveEvBtn = byId("ir-btn-save-ev");
  const reconcilePill = byId("ir-reconcile-pill");
  const searchInput = byId("ir-search-input");
  let lastInvestments = [];
  let lastReconMap = new Map();

  function renderInstrumentRows() {
    const invBody = byId("ir-inv-tbody");
    if (!invBody) return;
    invBody.replaceChildren();
    const query = (searchInput?.value || "").trim().toLowerCase();
    const items = query
      ? lastInvestments.filter(item => {
          const haystack = [
            item.investment_id,
            item.type,
            item.provider,
            item.plan_or_series,
            item.holder_name,
            item.tally_ledger,
            item.account_ref,
            item.nominee,
            item.maturity_date,
            item.narration,
            item.status,
          ].join(" ").toLowerCase();
          return haystack.includes(query);
        })
      : lastInvestments;
    if (!items.length) {
      const tr = invBody.insertRow();
      const td = cell(
        tr,
        query
          ? `No instruments match "${searchInput.value.trim()}".`
          : "No instruments registered yet. Import your Investments CSV or click '+ Add / Edit Instrument'."
      );
      td.colSpan = 11;
      td.style.color = "var(--text-muted)";
      return;
    }
    function maskAccountRef(raw) {
      const s = String(raw || "").trim();
      if (!s || s.length <= 4) return s;
      return "XXXXX" + s.slice(-4);
    }

    function appendMaskedAccountCell(tr, rawVal) {
      const td = tr.insertCell();
      const s = String(rawVal || "").trim();
      if (!s) {
        td.textContent = "—";
        return td;
      }
      if (s.length <= 4) {
        td.textContent = s;
        td.style.fontFamily = "var(--font-mono, monospace)";
        return td;
      }
      const span = document.createElement("span");
      span.style.fontFamily = "var(--font-mono, monospace)";
      span.style.whiteSpace = "nowrap";
      const masked = maskAccountRef(s);
      span.textContent = masked;
      let revealed = false;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn-action-icon";
      btn.title = "Show full account number";
      btn.textContent = "👁";
      btn.style.cssText = "margin-left:5px; padding:1px 4px; font-size:11px; opacity:0.75; vertical-align:middle;";
      btn.onclick = (e) => {
        e.stopPropagation();
        revealed = !revealed;
        span.textContent = revealed ? s : masked;
        btn.textContent = revealed ? "🙈" : "👁";
        btn.title = revealed ? "Hide account number" : "Show full account number";
      };
      td.style.whiteSpace = "nowrap";
      td.append(span, btn);
      return td;
    }

    for (const item of items) {
      const tr = invBody.insertRow();
      cell(tr, item.investment_id);
      cell(tr, item.type);
      cell(tr, item.provider);
      cell(tr, item.holder_name || "—");
      cell(tr, item.tally_ledger);
      appendMaskedAccountCell(tr, item.account_ref);
      cell(tr, item.principal ? inr(item.principal) : "—", "right");
      cell(tr, item.rate_percent || "—", "center");
      cell(tr, item.maturity_date || "—");
      const rec = lastReconMap.get(item.investment_id);
      const recCell = cell(
        tr,
        rec ? (rec.status === "matched" ? "✓ Matched" : rec.status === "mismatch" ? `Δ ${rec.difference}` : "Missing") : "—"
      );
      recCell.style.fontWeight = "600";
      if (rec?.status === "matched") recCell.style.color = "#16a34a";
      else if (rec?.status === "mismatch") recCell.style.color = "#d97706";
      else if (rec?.status === "missing") recCell.style.color = "#ef4444";

      const act = tr.insertCell();
      act.style.textAlign = "center";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn-secondary";
      btn.style.padding = "4px 10px";
      btn.style.fontSize = "12px";
      btn.textContent = "Edit";
      btn.onclick = () => openInvDialog(item);
      act.appendChild(btn);
    }
  }

  if (searchInput) {
    searchInput.addEventListener("input", renderInstrumentRows);
  }

  let nomineeOptions = [];

  function populateMemberSelect(selectId, placeholder, selectedValue = "") {
    const sel = byId(selectId);
    if (!sel) return;
    sel.replaceChildren();
    const blank = document.createElement("option");
    blank.value = "";
    blank.textContent = placeholder;
    sel.appendChild(blank);
    const seen = new Set();
    for (const name of nomineeOptions) {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      sel.appendChild(opt);
      seen.add(name.toLowerCase());
    }
    const clean = (selectedValue || "").trim();
    if (clean && !seen.has(clean.toLowerCase())) {
      const extra = document.createElement("option");
      extra.value = clean;
      extra.textContent = clean;
      sel.appendChild(extra);
    }
    sel.value = clean;
  }

  let editingUnits = "";

  function openInvDialog(item = null) {
    if (invDialogErr) invDialogErr.textContent = "";
    if (invDialogTitle) invDialogTitle.textContent = item ? `Edit ${item.investment_id}` : "Add investment";
    byId("ir-in-id").value = item?.investment_id || "";
    byId("ir-in-type").value = item?.type || "";
    byId("ir-in-provider").value = item?.provider || "";
    byId("ir-in-plan").value = item?.plan_or_series || "";
    byId("ir-in-acref").value = item?.account_ref || "";
    byId("ir-in-company").value = item?.tally_company || (byId("company-name")?.textContent || "").replace("--", "").trim();
    byId("ir-in-ledger").value = item?.tally_ledger || "";
    byId("ir-in-term").value = item?.term_type || "FIXED";
    byId("ir-in-start").value = item?.start_date || "";
    byId("ir-in-maturity").value = item?.maturity_date || "";
    byId("ir-in-principal").value = item?.principal || "";
    editingUnits = item?.units || "";
    byId("ir-in-approx-int").value = item?.approx_interest || "";
    if (byId("ir-in-payout-freq")) byId("ir-in-payout-freq").value = item?.payout_frequency || "";
    byId("ir-in-rate").value = item?.rate_percent || "";
    byId("ir-in-ratetype").value = item?.rate_type || "FIXED";
    byId("ir-in-rateasof").value = item?.rate_as_of || "";
    populateMemberSelect("ir-in-holder", "-- Select holder --", item?.holder_name || "");
    populateMemberSelect("ir-in-nominee", "-- Select nominee --", item?.nominee || "");
    byId("ir-in-status").value = item?.status || "ACTIVE";
    if (byId("ir-in-narration")) byId("ir-in-narration").value = item?.narration || "";
    if (invDialog) {
      if (typeof invDialog.showModal === "function") invDialog.showModal();
      else invDialog.setAttribute("open", "");
    }
    byId("ir-in-id").focus();
  }

  function closeInvDialog() {
    if (invDialog && typeof invDialog.close === "function") invDialog.close();
  }
  if (addInvBtn) addInvBtn.onclick = () => openInvDialog(null);
  if (invDialogClose) invDialogClose.onclick = closeInvDialog;

  const tabs = [
    ["instruments", byId("ir-tab-instruments"), byId("ir-pane-instruments")],
    ["alerts", byId("ir-tab-alerts"), byId("ir-pane-alerts")],
    ["events", byId("ir-tab-events"), byId("ir-pane-events")],
  ];

  function showTab(name) {
    for (const [key, btn, pane] of tabs) {
      const active = key === name;
      if (pane) pane.style.display = active ? "" : "none";
      if (btn) btn.className = active ? "btn-primary" : "btn-secondary";
    }
  }
  for (const [key, btn] of tabs) {
    if (btn) btn.onclick = () => showTab(key);
  }

  document.querySelector('.nav-item[data-action="open-investments-alerts"]')?.addEventListener("click", () => {
    document.querySelector('.nav-item[data-action="open-investments"]')?.click();
    setTimeout(() => showTab("alerts"), 50);
  });

  const inr = val => {
    const num = Number(val || 0);
    return "₹" + (Number.isFinite(num) ? num.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "0");
  };

  function cell(tr, text, align) {
    const td = tr.insertCell();
    td.textContent = text ?? "";
    if (align) td.style.textAlign = align;
    return td;
  }

  function renderRegister(data) {
    if (Array.isArray(data.nominees)) {
      nomineeOptions = data.nominees;
      populateMemberSelect("ir-in-holder", "-- Select holder --", byId("ir-in-holder")?.value || "");
      populateMemberSelect("ir-in-nominee", "-- Select nominee --", byId("ir-in-nominee")?.value || "");
    }
    const s = data.summary || {};
    byId("ir-kpi-total").textContent = inr(s.grandTotal);
    byId("ir-kpi-count").textContent = `${s.activeCount ?? 0} / ${s.totalCount ?? 0}`;
    byId("ir-kpi-interest").textContent = inr(s.annualInterestEstimate);
    byId("ir-kpi-alerts").textContent = `${s.dueNowCount ?? 0} / ${s.upcoming30Count ?? 0}`;

    const recSummary = data.reconciliation || {};
    if (reconcilePill) {
      const totalChecked = (recSummary.matched || 0) + (recSummary.mismatched || 0) + (recSummary.missing || 0);
      reconcilePill.textContent = totalChecked
        ? `Tally Check: ✓ ${recSummary.matched || 0} matched · Δ ${recSummary.mismatched || 0} diff · ${recSummary.missing || 0} missing`
        : "";
    }

    const reminders = data.reminders || [];
    for (const [bodyEl, emptyMsg] of [
      [byId("ir-alerts-tbody"), "No upcoming date-based alerts yet."],
      [byId("rr-inv-alerts-tbody"), "No upcoming investment alerts yet."],
    ]) {
      if (!bodyEl) continue;
      bodyEl.replaceChildren();
      if (!reminders.length) {
        const tr = bodyEl.insertRow();
        const td = cell(tr, emptyMsg);
        td.colSpan = 6;
        td.style.color = "var(--text-muted)";
      } else {
        for (const r of reminders) {
          const tr = bodyEl.insertRow();
          cell(tr, r.eventId);
          cell(tr, r.investmentId);
          cell(tr, r.eventType);
          cell(tr, r.dueDate);
          cell(tr, `${r.daysUntil} day(s)`);
          const st = cell(tr, r.reminderDue ? "DUE / ALERT" : "Scheduled");
          if (r.reminderDue) {
            st.style.color = "#ef4444";
            st.style.fontWeight = "700";
          }
        }
      }
    }
    const rrPill = byId("rr-inv-alerts-pill");
    if (rrPill) {
      rrPill.textContent = `${s.dueNowCount ?? 0} due now · ${s.upcoming30Count ?? 0} in 30 days`;
      rrPill.style.color = (s.dueNowCount || 0) > 0 ? "#ef4444" : "var(--text-muted)";
    }

    const reconMap = new Map();
    for (const row of recSummary.rows || []) reconMap.set(row.investmentId, row);
    lastInvestments = data.investments || [];
    lastReconMap = reconMap;
    renderInstrumentRows();

    const evBody = byId("ir-ev-tbody");
    evBody.replaceChildren();
    const events = [...(data.events || [])].sort((a, b) => {
      const aDeath = (a.event_type || "").toUpperCase() === "DEATH_BENEFIT" ? 1 : 0;
      const bDeath = (b.event_type || "").toUpperCase() === "DEATH_BENEFIT" ? 1 : 0;
      if (aDeath !== bDeath) return aDeath - bDeath;
      const da = a.due_date || "9999-99-99";
      const db = b.due_date || "9999-99-99";
      if (da !== db) return da.localeCompare(db);
      return (a.event_id || "").localeCompare(b.event_id || "");
    });
    if (!events.length) {
      const tr = evBody.insertRow();
      const td = cell(tr, "No event rules yet. Import your Events CSV or click '+ Add / Edit Event Rule'.");
      td.colSpan = 9;
      td.style.color = "var(--text-muted)";
    }
    for (const ev of events) {
      const tr = evBody.insertRow();
      cell(tr, ev.event_id);
      cell(tr, ev.investment_id);
      cell(tr, ev.event_type);
      cell(tr, ev.trigger);
      cell(tr, ev.due_date || "—");
      cell(tr, ev.frequency || "ONCE");
      cell(tr, ev.amount ? inr(ev.amount) : "—", "right");
      cell(tr, ev.remind_days_before || "—");
      const act = tr.insertCell();
      act.style.textAlign = "center";
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn-secondary";
      del.style.padding = "4px 10px";
      del.style.fontSize = "12px";
      del.textContent = "Delete";
      del.onclick = async () => {
        try {
          const resp = await fetch("/api/inv-register/event/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ event_id: ev.event_id }),
          });
          const res = await resp.json();
          if (!resp.ok) throw new Error(res.error || "Could not delete event.");
          renderRegister(res);
          statusEl.textContent = `Deleted event ${ev.event_id}.`;
        } catch (err) {
          statusEl.textContent = err.message;
        }
      };
      act.appendChild(del);
    }
  }

  async function loadRegister() {
    try {
      const resp = await fetch("/api/inv-register");
      if (!resp.ok) return;
      renderRegister(await resp.json());
    } catch {
      // Ignore startup errors.
    }
  }

  let invCsvText = "";
  let evCsvText = "";
  if (invFile) {
    invFile.onchange = async () => {
      const f = invFile.files[0];
      if (!f) return;
      invCsvText = await f.text();
      if (lblInv) lblInv.textContent = `✓ ${f.name}`;
      statusEl.textContent = `Selected Investments CSV: ${f.name}`;
    };
  }
  if (evFile) {
    evFile.onchange = async () => {
      const f = evFile.files[0];
      if (!f) return;
      evCsvText = await f.text();
      if (lblEv) lblEv.textContent = `✓ ${f.name}`;
      statusEl.textContent = `Selected Events CSV: ${f.name}`;
    };
  }

  if (syncNotesBtn) {
    syncNotesBtn.onclick = async () => {
      syncNotesBtn.disabled = true;
      statusEl.textContent = "Syncing all Investment IDs to Tally ledger Notes…";
      try {
        const resp = await fetch("/api/inv-register/sync-notes", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Sync failed.");
        statusEl.textContent = `Tally Notes synced (${res.company}): ${res.updated} updated · ${res.skipped} already matched · ${res.missing} missing` +
          (res.errors?.length ? ` · Errors: ${res.errors.join("; ")}` : "");
      } catch (err) {
        statusEl.textContent = err.message;
      } finally {
        syncNotesBtn.disabled = false;
      }
    };
  }

  if (importBtn) {
    importBtn.onclick = async () => {
      if (!invCsvText && !evCsvText) {
        statusEl.textContent = "Choose Investments CSV and/or Events CSV first.";
        return;
      }
      statusEl.textContent = "Importing investment CSVs…";
      try {
        const resp = await fetch("/api/inv-register/import-csv", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ investments_csv: invCsvText, events_csv: evCsvText }),
        });
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Import failed.");
        renderRegister(res);
        statusEl.textContent = `Imported! ${res.summary?.totalCount ?? 0} instrument(s), ${res.events?.length ?? 0} event(s).`;
      } catch (err) {
        statusEl.textContent = err.message;
      }
    };
  }

  if (invForm) {
    invForm.onsubmit = async event => {
      event.preventDefault();
      if (invDialogErr) invDialogErr.textContent = "";
      const payload = {
        investment_id: byId("ir-in-id").value.trim(),
        type: byId("ir-in-type").value.trim(),
        provider: byId("ir-in-provider").value.trim(),
        plan_or_series: byId("ir-in-plan").value.trim(),
        account_ref: byId("ir-in-acref").value.trim(),
        tally_company: byId("ir-in-company").value.trim(),
        tally_ledger: byId("ir-in-ledger").value.trim(),
        term_type: byId("ir-in-term").value,
        start_date: byId("ir-in-start").value.trim(),
        maturity_date: byId("ir-in-maturity").value.trim(),
        principal: byId("ir-in-principal").value.trim(),
        units: editingUnits,
        approx_interest: byId("ir-in-approx-int").value.trim(),
        payout_frequency: byId("ir-in-payout-freq")?.value || "",
        rate_percent: byId("ir-in-rate").value.trim(),
        rate_type: byId("ir-in-ratetype").value,
        rate_as_of: byId("ir-in-rateasof").value.trim(),
        holder_name: byId("ir-in-holder").value.trim(),
        nominee: byId("ir-in-nominee").value.trim(),
        status: byId("ir-in-status").value,
        narration: byId("ir-in-narration")?.value.trim() || "",
      };
      try {
        const resp = await fetch("/api/inv-register/investment", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Could not save instrument.");
        renderRegister(res);
        closeInvDialog();
        statusEl.textContent = `Saved ${payload.investment_id}.` + (res.tally_note_status ? ` · ${res.tally_note_status}` : "");
      } catch (err) {
        if (invDialogErr) invDialogErr.textContent = err.message;
        else statusEl.textContent = err.message;
      }
    };
  }

  if (saveEvBtn) {
    saveEvBtn.onclick = async () => {
      const payload = {
        event_id: byId("ir-ev-id").value.trim(),
        investment_id: byId("ir-ev-inv").value.trim(),
        event_type: byId("ir-ev-type").value.trim(),
        trigger: byId("ir-ev-trigger").value,
        due_date: byId("ir-ev-due").value.trim(),
        frequency: byId("ir-ev-freq").value,
        amount: byId("ir-ev-amt").value.trim(),
        remind_days_before: byId("ir-ev-remind").value.trim(),
        status: "ACTIVE",
      };
      try {
        const resp = await fetch("/api/inv-register/event", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Could not save event.");
        renderRegister(res);
        statusEl.textContent = `Saved event ${payload.event_id}.`;
      } catch (err) {
        statusEl.textContent = err.message;
      }
    };
  }

  async function loadProjPva() {
    const yearSel = byId("proj-year-selector");
    const year = yearSel?.value || String(new Date().getFullYear());
    const yEl = byId("proj-pva-year");
    const pEl = byId("proj-pva-projected");
    const aEl = byId("proj-pva-actual");
    const vEl = byId("proj-pva-variance");
    const pctEl = byId("proj-pva-pct");
    if (!pEl || !aEl || !vEl) return;
    try {
      const resp = await fetch(`/api/projections/actual-vs-projected?year=${encodeURIComponent(year)}`);
      if (!resp.ok) return;
      const d = await resp.json();
      if (yEl) yEl.textContent = d.year;
      pEl.textContent = inr(d.projected_total);
      aEl.textContent = inr(d.actual_total);
      const sign = d.variance >= 0 ? "+" : "-";
      vEl.textContent = `${sign}${inr(Math.abs(d.variance))}`;
      vEl.style.color = d.variance >= 0 ? "#16a34a" : "#d97706";
      if (pctEl) pctEl.textContent = d.projected_total > 0 ? `${d.pct_achieved}% achieved` : "";
    } catch {
      // Ignore transient errors.
    }
  }

  const projYearSel = byId("proj-year-selector");
  if (projYearSel) projYearSel.addEventListener("change", loadProjPva);
  document.addEventListener("click", event => {
    if (event.target.closest?.('[data-action="open-projections"]')) {
      setTimeout(loadProjPva, 120);
    }
  });
  loadProjPva();

  const syncProjBtn = byId("ir-btn-sync-proj");
  if (syncProjBtn) {
    syncProjBtn.onclick = async () => {
      syncProjBtn.disabled = true;
      const orig = syncProjBtn.textContent;
      syncProjBtn.textContent = "Syncing…";
      try {
        const resp = await fetch("/api/projections/sync-from-investments", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Sync failed.");
        syncProjBtn.textContent = `✓ Synced ${res.total} (+${res.inserted}, ~${res.updated})`;
        if (typeof loadProjectionsData === "function") await loadProjectionsData();
        await loadProjPva();
        setTimeout(() => { syncProjBtn.textContent = orig; }, 3500);
      } catch (err) {
        alert(err.message);
        syncProjBtn.textContent = orig;
      } finally {
        syncProjBtn.disabled = false;
      }
    };
  }

  showTab("instruments");
  loadRegister();
  document.addEventListener("click", event => {
    if (event.target.closest?.('[data-action="open-investments"], [data-action="open-recurring"]')) {
      loadRegister();
    }
  });
})();
