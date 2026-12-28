function createLiveTallyView() {
  const byId = id => document.getElementById(id);
  const port = byId("live-tally-port");
  const company = byId("live-tally-company");
  const connect = byId("live-tally-connect");
  const status = byId("live-tally-status");
  const exePath = byId("live-tally-exe-path");
  const saveConfigBtn = byId("live-tally-save-config");
  const launchBtn = byId("live-tally-launch");
  const topLaunchBtn = byId("top-btn-tally-launch");
  const configStatus = byId("live-tally-config-status");
  const syncStatus = byId("live-tally-sync-status");
  const hubPullBtn = byId("live-tally-hub-pull");
  const hubPushBtn = byId("live-tally-hub-push");
  const openXml = byId("live-tally-open-xml");
  const xmlInput = byId("live-tally-xml");
  const xmlStatus = byId("live-tally-xml-status");

  const ltTabCompare = byId("lt-tab-compare");
  const ltTabHistory = byId("lt-tab-history");
  const ltPaneCompare = byId("lt-pane-compare");
  const ltPaneHistory = byId("lt-pane-history");
  const ltCompareBtn = byId("lt-btn-compare");
  const ltCompareStatus = byId("lt-compare-status");
  const ltCompareCounts = byId("lt-compare-counts");
  const ltCompareTbody = byId("lt-compare-tbody");
  const ltHistoryBtn = byId("lt-btn-refresh-history");
  const ltExportHistoryBtn = byId("lt-btn-export-history");
  const ltHistoryStatus = byId("lt-history-status");
  const ltHistoryList = byId("lt-history-list");
  const autoPullCheckbox = byId("settings-auto-pull");
  let lastPushHistory = [];
  let autoPulledOnce = false;

  const topPullBtn = byId("top-btn-tally-pull");
  const topPullLabel = byId("top-tally-pull-label");
  const topPushBtn = byId("top-btn-tally-push");
  const topPushLabel = byId("top-tally-push-label");
  const topSyncDot = byId("top-tally-dot");
  const companyBadge = byId("company-name");

  const globalFrom = byId("global-period-from");
  const globalTo = byId("global-period-to");
  const globalPeriodBtn = byId("global-period-btn");
  const globalPeriodLabel = byId("global-period-label");
  const globalPeriodDialog = byId("global-period-dialog");
  const globalPeriodForm = byId("global-period-form");
  const globalPeriodCancel = byId("global-period-cancel");
  const globalPeriodError = byId("global-period-error");
  const settingsPeriod = byId("settings-active-period");
  const pnlYear = byId("pnl-year");

  let busy = false;
  let started = false;

  const now = new Date();
  const fyStartYear = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
  const defaultFrom = localStorage.getItem("esamsara.period.from") || `${fyStartYear}-04-01`;
  const defaultTo = localStorage.getItem("esamsara.period.to") || `${fyStartYear + 1}-03-31`;
  port.value = localStorage.getItem("esamsara.tally.port") || "9000";

  function formatPeriodLabel(fromVal, toVal) {
    const startYear = fromVal.slice(0, 4);
    const endYear = toVal.slice(0, 4);
    return startYear === endYear ? startYear : `${startYear}-${endYear.slice(2)}`;
  }

  function activePeriod() {
    return {
      from_date: localStorage.getItem("esamsara.period.from") || defaultFrom,
      to_date: localStorage.getItem("esamsara.period.to") || defaultTo,
    };
  }

  function applyGlobalPeriod(fromVal, toVal) {
    if (!fromVal || !toVal) return;
    localStorage.setItem("esamsara.period.from", fromVal);
    localStorage.setItem("esamsara.period.to", toVal);
    if (globalFrom) globalFrom.value = fromVal;
    if (globalTo) globalTo.value = toVal;
    if (globalPeriodLabel) globalPeriodLabel.textContent = formatPeriodLabel(fromVal, toVal);
    if (globalPeriodBtn) globalPeriodBtn.title = `Period: ${fromVal} to ${toVal} (Alt+F2)`;
    if (settingsPeriod) settingsPeriod.value = `${fromVal} to ${toVal}`;
    const startYear = fromVal.slice(0, 4);
    if (pnlYear && [...pnlYear.options].some(o => o.value === startYear)) {
      pnlYear.value = startYear;
    }
  }

  function openPeriodDialog() {
    if (!globalPeriodDialog) return;
    const p = activePeriod();
    if (globalPeriodError) globalPeriodError.textContent = "";
    if (globalFrom) globalFrom.value = p.from_date;
    if (globalTo) globalTo.value = p.to_date;
    if (typeof globalPeriodDialog.showModal === "function") globalPeriodDialog.showModal();
    else globalPeriodDialog.setAttribute("open", "");
    if (globalFrom) globalFrom.focus();
  }

  function formatSyncStamp(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function updateHeaderSyncBadge(state, detail = "") {
    if (!topSyncDot || !topPullLabel) return;
    if (state === "connected") {
      topSyncDot.style.color = "#22c55e";
      const last = formatSyncStamp(localStorage.getItem("esamsara.tally.lastSync"));
      topPullLabel.textContent = last ? `⬇ Pull · ${last}` : "⬇ Pull";
      if (topPullBtn) topPullBtn.title = `Connected to ${detail || "Tally"}. Click to pull latest data.`;
    } else if (state === "syncing") {
      topSyncDot.style.color = "#f59e0b";
      topPullLabel.textContent = detail || "Working…";
    } else {
      topSyncDot.style.color = "#ef4444";
      topPullLabel.textContent = "⬇ Pull";
      if (topPullBtn) topPullBtn.title = detail || "Open Tally 7.2 and click Pull to connect & import.";
    }
  }

  function syncControls() {
    port.disabled = busy;
    company.disabled = busy || company.options.length < 2;
    connect.disabled = busy;
    if (hubPullBtn) hubPullBtn.disabled = busy || !company.value;
    if (hubPushBtn) hubPushBtn.disabled = busy || !company.value;
    if (saveConfigBtn) saveConfigBtn.disabled = busy;
    if (launchBtn) launchBtn.disabled = busy;
    if (openXml) openXml.disabled = busy;
  }

  async function request(endpoint, payload, isXml = false) {
    const response = await fetch(`/api/tally-live/${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": isXml ? "application/xml" : "application/json" },
      body: isXml ? payload : JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Tally data could not be read.");
    return result;
  }

  async function refreshPendingCount() {
    if (!topPushLabel || !topPushBtn) return;
    try {
      const response = await fetch("/api/tally-live/pending");
      if (!response.ok) return;
      const counts = await response.json();
      const total = counts.total || 0;
      topPushLabel.textContent = total > 0 ? `⬆ Push (${total})` : "⬆ Push";
      topPushBtn.title = total > 0
        ? `Pending changes → Tally: ${counts.groups} group(s), ${counts.ledgers} ledger(s), ${counts.vouchers} voucher(s).`
        : "No pending local changes to push to Tally.";
      topPushBtn.style.outline = total > 0 ? "2px solid #f59e0b" : "";
    } catch {
      // Ignore transient network errors when refreshing badge.
    }
  }

  async function loadConfig() {
    try {
      const response = await fetch("/api/tally-live/config");
      if (!response.ok) return;
      const cfg = await response.json();
      if (exePath && cfg.tally_exe_path) exePath.value = cfg.tally_exe_path;
      if (cfg.tally_port && !localStorage.getItem("esamsara.tally.port")) {
        port.value = String(cfg.tally_port);
      }
      if (configStatus && cfg.tally_exe_path) {
        configStatus.textContent = cfg.exists
          ? `Configured: ${cfg.tally_exe_path}`
          : `Path not found on disk: ${cfg.tally_exe_path}`;
      }
    } catch {
      // Ignore config load failures during startup.
    }
  }

  async function run(action) {
    if (busy) return;
    busy = true;
    syncControls();
    try {
      await action();
    } catch (error) {
      status.textContent = error.message;
      updateHeaderSyncBadge("offline", error.message);
    } finally {
      busy = false;
      syncControls();
    }
  }

  async function loadCompany() {
    if (!company.value) return;
    localStorage.setItem("esamsara.tally.company", company.value);
    if (companyBadge) companyBadge.textContent = company.value;
    try {
      const switched = await request("select-company", { company: company.value });
      status.textContent = `Connected: ${company.value} · Local DB: companies/${switched.db_file}`;
      await refreshPendingCount();
      if (typeof loadInitialData === "function") await loadInitialData();
    } catch (error) {
      status.textContent = `Connected: ${company.value} (${error.message})`;
    }
  }

  function connectToTally() {
    if (!port.reportValidity()) return;
    const saved = company.value || localStorage.getItem("esamsara.tally.company");
    company.replaceChildren(new Option("Select a company", ""));
    status.textContent = "Reading open Tally companies…";
    run(async () => {
      const data = await request("companies", { port: port.value });
      for (const name of data.companies) company.add(new Option(name, name));
      if (data.companies.includes(saved)) company.value = saved;
      else if (data.companies.length === 1) company.value = data.companies[0];
      localStorage.setItem("esamsara.tally.port", port.value);
      updateHeaderSyncBadge(company.value ? "connected" : "offline", company.value || "No company open");
      if (company.value) {
        await loadCompany();
        if (!autoPulledOnce && localStorage.getItem("esamsara.tally.autoPullOnConnect") === "1") {
          autoPulledOnce = true;
          runPullFromTally();
        }
      } else {
        status.textContent = data.companies.length
          ? "Choose a company to link its local database."
          : "Open a company in Tally and connect again.";
      }
    });
  }

  function runPullFromTally() {
    if (busy) return;
    if (!company.value) {
      connectToTally();
      return;
    }
    const p = activePeriod();
    updateHeaderSyncBadge("syncing", "Pulling…");
    if (syncStatus) syncStatus.textContent = `Pulling ${company.value} (${p.from_date} to ${p.to_date}) from Tally…`;
    run(async () => {
      const res = await request("sync", {
        port: port.value,
        company: company.value,
        from_date: p.from_date,
        to_date: p.to_date,
        sync_masters: true,
        sync_vouchers: true,
      });
      const m = res.masters || {};
      const v = res.vouchers || {};
      const msg = `Pulled ${res.company} (${p.from_date} → ${p.to_date}): Groups ${m.groups_total ?? 0} (+${m.groups_created ?? 0}, ~${m.groups_updated ?? 0}) · Ledgers ${m.ledgers_total ?? 0} (+${m.ledgers_created ?? 0}, ~${m.ledgers_updated ?? 0}) · Vouchers ${v.vouchers_total ?? 0} (+${v.vouchers_inserted ?? 0}, ~${v.vouchers_updated ?? 0}, -${v.vouchers_deleted ?? 0})`;
      if (syncStatus) syncStatus.textContent = msg;
      status.textContent = `Local DB updated: companies/${res.db_file || ""}`;
      localStorage.setItem("esamsara.tally.lastSync", new Date().toISOString());
      updateHeaderSyncBadge("connected", res.company);
      await refreshPendingCount();
      await loadPushHistory();
      if (typeof loadInitialData === "function") await loadInitialData();
    });
  }

  function runPushToTally() {
    if (busy) return;
    if (!company.value) {
      status.textContent = "Connect to Tally first before pushing.";
      connectToTally();
      return;
    }
    updateHeaderSyncBadge("syncing", "Pushing…");
    if (syncStatus) syncStatus.textContent = `Pushing local changes to ${company.value} in Tally…`;
    run(async () => {
      const res = await request("push", { port: port.value, company: company.value });
      const msg = `Pushed to ${res.company}: ${res.groups_pushed} group(s), ${res.ledgers_pushed} ledger(s), ${res.vouchers_pushed} voucher(s)` +
        (res.errors?.length ? ` · Errors: ${res.errors.join("; ")}` : "");
      if (syncStatus) syncStatus.textContent = msg;
      status.textContent = msg;
      updateHeaderSyncBadge("connected", res.company);
      await refreshPendingCount();
      await loadPushHistory();
      if (typeof loadInitialData === "function") await loadInitialData();
    });
  }

  function showHubTab(tab) {
    const isCompare = tab === "compare";
    if (ltPaneCompare) ltPaneCompare.style.display = isCompare ? "" : "none";
    if (ltPaneHistory) ltPaneHistory.style.display = isCompare ? "none" : "";
    if (ltTabCompare) ltTabCompare.className = isCompare ? "btn-primary" : "btn-secondary";
    if (ltTabHistory) ltTabHistory.className = isCompare ? "btn-secondary" : "btn-primary";
    if (!isCompare) loadPushHistory();
  }

  function renderCompareCounts(counts, inSync) {
    if (!ltCompareCounts) return;
    ltCompareCounts.replaceChildren();
    const cards = [
      ["Groups (Local / Tally)", `${counts.local_groups} / ${counts.tally_groups}`, counts.local_groups === counts.tally_groups ? "#16a34a" : "#d97706"],
      ["Ledgers (Local / Tally)", `${counts.local_ledgers} / ${counts.tally_ledgers}`, counts.local_ledgers === counts.tally_ledgers ? "#16a34a" : "#d97706"],
      ["Vouchers (Local / Tally)", `${counts.local_vouchers} / ${counts.tally_vouchers}`, counts.local_vouchers === counts.tally_vouchers ? "#16a34a" : "#d97706"],
      ["Overall Status", inSync ? "✓ In Sync" : "Differences", inSync ? "#16a34a" : "#ef4444"],
    ];
    for (const [label, val, color] of cards) {
      const box = document.createElement("div");
      box.style.cssText = `background:var(--bg-sidebar); border:1px solid var(--border-subtle); border-left:4px solid ${color}; border-radius:10px; padding:10px 14px;`;
      const l = document.createElement("div");
      l.style.cssText = "font-size:11px; color:var(--text-muted); font-weight:600; text-transform:uppercase;";
      l.textContent = label;
      const v = document.createElement("div");
      v.style.cssText = `font-size:17px; font-weight:800; color:${color}; margin-top:3px;`;
      v.textContent = val;
      box.appendChild(l);
      box.appendChild(v);
      ltCompareCounts.appendChild(box);
    }
  }

  function runCompareWithTally() {
    if (busy) return;
    if (!company.value) {
      if (ltCompareStatus) ltCompareStatus.textContent = "Connect to Tally first to compare.";
      connectToTally();
      return;
    }
    const p = activePeriod();
    if (ltCompareStatus) ltCompareStatus.textContent = `Comparing Local DB vs Live Tally (${p.from_date} → ${p.to_date})…`;
    run(async () => {
      const res = await request("compare", {
        port: port.value,
        company: company.value,
        from_date: p.from_date,
        to_date: p.to_date,
      });
      renderCompareCounts(res.counts, res.in_sync);
      if (ltCompareStatus) {
        ltCompareStatus.textContent = res.in_sync
          ? `✓ Local DB and Live Tally (${res.company}) are 100% EQUAL for ${p.from_date} → ${p.to_date}!`
          : `Differences found between Local DB and Live Tally (${res.company}) for ${p.from_date} → ${p.to_date}.`;
      }
      if (!ltCompareTbody) return;
      ltCompareTbody.replaceChildren();
      const addDiffRow = (cat, kind, detail, color) => {
        const tr = ltCompareTbody.insertRow();
        tr.insertCell().textContent = cat;
        const k = tr.insertCell();
        k.textContent = kind;
        k.style.color = color;
        k.style.fontWeight = "600";
        tr.insertCell().textContent = detail;
      };
      for (const name of res.local_only_groups || []) addDiffRow("Group", "Only in Local DB", name, "#d97706");
      for (const name of res.tally_only_groups || []) addDiffRow("Group", "Only in Tally", name, "#0ea5e9");
      for (const name of res.local_only_ledgers || []) addDiffRow("Ledger", "Only in Local DB", name, "#d97706");
      for (const name of res.tally_only_ledgers || []) addDiffRow("Ledger", "Only in Tally", name, "#0ea5e9");
      for (const v of res.local_only_vouchers || []) addDiffRow("Voucher", "Only in Local DB", `${v.date} ${v.type} #${v.number} ₹${v.amount.toFixed(2)} ${v.narration}`, "#d97706");
      for (const v of res.tally_only_vouchers || []) addDiffRow("Voucher", "Only in Tally", `${v.date} ${v.type} #${v.number} ₹${v.amount.toFixed(2)} ${v.narration}`, "#0ea5e9");
      for (const m of res.modified_vouchers || []) addDiffRow("Voucher", "Modified", `Local: ${m.local.date} ${m.local.type} #${m.local.number} ₹${m.local.amount.toFixed(2)} | Tally: ${m.tally.date} ${m.tally.type} #${m.tally.number} ₹${m.tally.amount.toFixed(2)}`, "#ef4444");
      if (res.in_sync) addDiffRow("All", "✓ Matched", "Groups, Ledgers & Vouchers match 100%.", "#16a34a");
    });
  }

  async function loadPushHistory() {
    if (!ltHistoryList) return;
    try {
      const resp = await fetch("/api/tally-live/push-history");
      if (!resp.ok) return;
      const data = await resp.json();
      const history = data.history || [];
      lastPushHistory = history;
      if (ltHistoryStatus) {
        ltHistoryStatus.textContent = history.length
          ? `${history.length} push record(s) saved for ${data.company || "active company"}.`
          : "No push history yet. Records appear automatically whenever you click ⬆ Push.";
      }
      ltHistoryList.replaceChildren();
      for (const entry of history) {
        const card = document.createElement("details");
        card.style.cssText = `background:var(--bg-sidebar); border:1px solid var(--border-subtle); border-left:4px solid ${entry.success ? "#16a34a" : "#ef4444"}; border-radius:10px; padding:10px 14px;`;
        const sum = document.createElement("summary");
        sum.style.cssText = "cursor:pointer; font-size:13px; font-weight:700; color:var(--text-main);";
        const errCount = (entry.errors || []).length;
        sum.textContent = `${entry.timestamp} · ${entry.company} · G:${entry.groups_pushed} L:${entry.ledgers_pushed} V:${entry.vouchers_pushed}` + (errCount ? ` · ${errCount} error(s)` : " · ✓ OK");
        card.appendChild(sum);
        const list = document.createElement("ul");
        list.style.cssText = "margin:8px 0 0 18px; font-size:12.5px; line-height:1.6;";
        for (const it of entry.items || []) {
          const li = document.createElement("li");
          li.style.color = it.status === "ok" ? "var(--text-main)" : "#ef4444";
          li.textContent = `${it.status === "ok" ? "✓" : "✗"} ${it.kind} (${it.action}): ${it.label}` + (it.error ? ` — ${it.error}` : "");
          list.appendChild(li);
        }
        if (!(entry.items || []).length && (entry.errors || []).length) {
          for (const e of entry.errors) {
            const li = document.createElement("li");
            li.style.color = "#ef4444";
            li.textContent = `✗ ${e}`;
            list.appendChild(li);
          }
        }
        if (!list.children.length) {
          const li = document.createElement("li");
          li.textContent = "No pending items were changed.";
          list.appendChild(li);
        }
        card.appendChild(list);
        ltHistoryList.appendChild(card);
      }
    } catch {
      // Ignore transient history load failures.
    }
  }

  function saveTallyConfig() {
    if (!port.reportValidity()) return;
    run(async () => {
      const res = await request("config", {
        tally_exe_path: exePath ? exePath.value.trim() : "",
        tally_port: port.value,
      });
      localStorage.setItem("esamsara.tally.port", String(res.tally_port));
      if (configStatus) {
        configStatus.textContent = res.tally_exe_path
          ? `Saved Tally path: ${res.tally_exe_path}`
          : "Cleared Tally path restriction.";
      }
    });
  }

  function launchConfiguredTally() {
    run(async () => {
      const res = await request("launch", {});
      if (configStatus) configStatus.textContent = `Launched: ${res.tally_exe_path}`;
      status.textContent = "Tally launched. Click Connect or refresh once Tally is open.";
    });
  }

  function openReports(files) {
    run(async () => {
      const summary = [];
      for (const file of files) {
        try {
          const data = await request("open-xml", file, true);
          summary.push(`${file.name}: ${data.vouchers.length} vouchers, ${data.ledgers.length} ledgers, ${data.groups.length} groups`);
        } catch (error) {
          summary.push(`${file.name}: ${error.message}`);
        }
      }
      if (xmlStatus) xmlStatus.textContent = summary.join(" · ");
    });
  }

  applyGlobalPeriod(defaultFrom, defaultTo);
  if (globalPeriodBtn) globalPeriodBtn.onclick = openPeriodDialog;
  if (globalPeriodCancel) {
    globalPeriodCancel.onclick = () => {
      if (globalPeriodDialog && typeof globalPeriodDialog.close === "function") globalPeriodDialog.close();
    };
  }
  if (globalPeriodForm) {
    globalPeriodForm.onsubmit = event => {
      event.preventDefault();
      if (!globalFrom.value || !globalTo.value || globalFrom.value > globalTo.value) {
        if (globalPeriodError) globalPeriodError.textContent = "From date must be on or before To date.";
        return;
      }
      applyGlobalPeriod(globalFrom.value, globalTo.value);
      if (globalPeriodDialog && typeof globalPeriodDialog.close === "function") globalPeriodDialog.close();
    };
  }
  window.addEventListener("keydown", event => {
    if (event.altKey && event.key === "F2") {
      event.preventDefault();
      openPeriodDialog();
    }
  });

  connect.onclick = connectToTally;
  company.onchange = () => run(loadCompany);
  port.oninput = () => {
    company.replaceChildren(new Option("Connect to Tally", ""));
    status.textContent = "Connect to the selected Tally port.";
    syncControls();
  };
  if (saveConfigBtn) saveConfigBtn.onclick = saveTallyConfig;
  if (launchBtn) launchBtn.onclick = launchConfiguredTally;
  if (topLaunchBtn) topLaunchBtn.onclick = launchConfiguredTally;
  if (topPullBtn) topPullBtn.onclick = runPullFromTally;
  if (hubPullBtn) hubPullBtn.onclick = runPullFromTally;
  if (topPushBtn) topPushBtn.onclick = runPushToTally;
  if (hubPushBtn) hubPushBtn.onclick = runPushToTally;
  if (openXml) openXml.onclick = () => xmlInput.click();
  if (xmlInput) {
    xmlInput.onchange = () => {
      const files = [...xmlInput.files];
      xmlInput.value = "";
      if (files.length) openReports(files);
    };
  }

  function exportPushHistoryCsv() {
    if (!lastPushHistory.length) {
      if (ltHistoryStatus) ltHistoryStatus.textContent = "No push history to export yet.";
      return;
    }
    const esc = v => {
      const s = String(v ?? "");
      return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const rows = [["Timestamp", "Company", "Kind", "Action", "Label", "Status", "Error"]];
    for (const entry of lastPushHistory) {
      const items = entry.items || [];
      if (!items.length) {
        rows.push([entry.timestamp, entry.company, "Summary", "Push", `G:${entry.groups_pushed} L:${entry.ledgers_pushed} V:${entry.vouchers_pushed}`, entry.success ? "ok" : "error", (entry.errors || []).join("; ")]);
      } else {
        for (const it of items) {
          rows.push([entry.timestamp, entry.company, it.kind, it.action, it.label, it.status, it.error || ""]);
        }
      }
    }
    const blob = new Blob(["\uFEFF" + rows.map(r => r.map(esc).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Push_History_${(company.value || "Tally").replace(/[^a-zA-Z0-9_-]+/g, "_")}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (autoPullCheckbox) {
    autoPullCheckbox.checked = localStorage.getItem("esamsara.tally.autoPullOnConnect") === "1";
    autoPullCheckbox.onchange = () => {
      localStorage.setItem("esamsara.tally.autoPullOnConnect", autoPullCheckbox.checked ? "1" : "0");
    };
  }
  if (ltTabCompare) ltTabCompare.onclick = () => showHubTab("compare");
  if (ltTabHistory) ltTabHistory.onclick = () => showHubTab("history");
  if (ltCompareBtn) ltCompareBtn.onclick = runCompareWithTally;
  if (ltHistoryBtn) ltHistoryBtn.onclick = loadPushHistory;
  if (ltExportHistoryBtn) ltExportHistoryBtn.onclick = exportPushHistoryCsv;
  updateHeaderSyncBadge("offline", "Click Pull to connect to Tally 7.2");
  loadConfig();
  refreshPendingCount();
  loadPushHistory();
  window.addEventListener("focus", refreshPendingCount);
  setInterval(refreshPendingCount, 15000);
  syncControls();

  // Remember the active screen across hard refreshes (Ctrl+Shift+R / F5).
  document.addEventListener("click", event => {
    const nav = event.target.closest?.(".nav-item[data-action]");
    if (!nav) return;
    const action = nav.dataset.action;
    if (action && action !== "open-voucher") {
      localStorage.setItem("esamsara.lastScreenAction", action);
    }
  });
  const lastAction = localStorage.getItem("esamsara.lastScreenAction");
  if (lastAction && lastAction !== "open-live-tally") {
    setTimeout(() => {
      const target = document.querySelector(`.nav-item[data-action="${lastAction}"]`);
      if (target) target.click();
    }, 60);
  }

  return { open() { if (!started) { started = true; connectToTally(); } } };
}
