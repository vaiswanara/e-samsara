(function initBalanceSheet() {
  const byId = id => document.getElementById(id);
  const screen = byId("screen-balance-sheet");
  if (!screen) return;

  const asOfInput = byId("bs-as-of");
  const refreshBtn = byId("bs-btn-refresh");
  const toggleBtn = byId("bs-btn-toggle-detail");
  const csvBtn = byId("bs-btn-csv");
  const pdfBtn = byId("bs-btn-pdf");
  const statusEl = byId("bs-status");
  const subtitleEl = byId("bs-subtitle");

  let detailed = false;
  let lastData = null;

  const inr = val => {
    const num = Number(val || 0);
    const sign = num < 0 ? "-" : "";
    return `${sign}₹${Math.abs(num).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  function defaultAsOf() {
    return localStorage.getItem("esamsara.period.to") || new Date().toISOString().slice(0, 10);
  }

  function renderSide(tbody, items) {
    tbody.replaceChildren();
    if (!items.length) {
      const tr = tbody.insertRow();
      const td = tr.insertCell();
      td.colSpan = 2;
      td.textContent = "No balances found.";
      td.style.color = "var(--text-muted)";
      return;
    }

    for (const item of items) {
      const hasChildren = (item.children || []).length > 0;
      const tr = tbody.insertRow();
      tr.style.fontWeight = "700";
      if (item.is_pnl) tr.style.color = "#16a34a";
      if (item.is_diff) tr.style.color = "#d97706";

      const nameTd = tr.insertCell();
      nameTd.textContent = (hasChildren ? (detailed ? "▾ " : "▸ ") : "") + item.name;
      if (hasChildren) nameTd.style.cursor = "pointer";

      const amtTd = tr.insertCell();
      amtTd.style.textAlign = "right";
      amtTd.textContent = inr(item.amount);

      const childRows = [];
      for (const sub of item.children || []) {
        const str = tbody.insertRow();
        str.style.display = detailed ? "" : "none";
        str.style.background = "rgba(148, 163, 184, 0.06)";
        const sn = str.insertCell();
        sn.textContent = sub.name;
        sn.style.paddingLeft = "24px";
        sn.style.fontWeight = "600";
        const sa = str.insertCell();
        sa.style.textAlign = "right";
        sa.textContent = inr(sub.amount);
        childRows.push(str);

        for (const led of sub.ledgers || []) {
          const ltr = tbody.insertRow();
          ltr.style.display = detailed ? "" : "none";
          ltr.style.fontSize = "12.5px";
          ltr.style.color = "var(--text-muted)";
          const ln = ltr.insertCell();
          ln.textContent = led.name;
          ln.style.paddingLeft = "44px";
          const la = ltr.insertCell();
          la.style.textAlign = "right";
          la.textContent = inr(led.amount);
          childRows.push(ltr);
        }
      }

      if (hasChildren) {
        let expanded = detailed;
        nameTd.onclick = () => {
          expanded = !expanded;
          nameTd.textContent = (expanded ? "▾ " : "▸ ") + item.name;
          for (const cr of childRows) cr.style.display = expanded ? "" : "none";
        };
      }
    }
  }

  function render(data) {
    lastData = data;
    byId("bs-kpi-liab").textContent = inr(data.liabilities_total);
    byId("bs-kpi-asset").textContent = inr(data.assets_total);
    const pnlEl = byId("bs-kpi-pnl");
    pnlEl.textContent = inr(data.current_pnl);
    pnlEl.style.color = data.current_pnl >= 0 ? "#16a34a" : "#ef4444";
    const diffEl = byId("bs-kpi-diff");
    diffEl.textContent = inr(Math.abs(data.difference || 0));
    diffEl.style.color = Math.abs(data.difference || 0) < 0.01 ? "#16a34a" : "#d97706";

    if (subtitleEl) {
      subtitleEl.textContent = `As of ${data.as_of} • Income: ${inr(data.total_income)} · Expenditure: ${inr(data.total_expense)}`;
    }
    renderSide(byId("bs-liab-tbody"), data.liabilities || []);
    renderSide(byId("bs-asset-tbody"), data.assets || []);
    byId("bs-liab-total").textContent = inr(data.liabilities_total);
    byId("bs-asset-total").textContent = inr(data.assets_total);
    if (toggleBtn) toggleBtn.textContent = detailed ? "F1: Condensed" : "F1: Detailed";
    if (statusEl) {
      statusEl.textContent = Math.abs(data.difference || 0) < 0.01
        ? "✓ Balance Sheet tallied exactly."
        : `Note: Opening Balance difference of ${inr(Math.abs(data.difference))} shown to balance both sides.`;
    }
  }

  async function loadBalanceSheet() {
    if (!asOfInput.value) asOfInput.value = defaultAsOf();
    if (statusEl) statusEl.textContent = "Loading Balance Sheet…";
    try {
      const resp = await fetch(`/api/balance-sheet?to_date=${encodeURIComponent(asOfInput.value)}`);
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Could not load Balance Sheet.");
      render(data);
    } catch (err) {
      if (statusEl) statusEl.textContent = err.message;
    }
  }

  function openScreen() {
    document.querySelectorAll(".screen").forEach(s => s.classList.remove("active"));
    screen.classList.add("active");
    document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
    const nav = document.querySelector('.nav-item[data-action="open-balance-sheet"]');
    if (nav) nav.classList.add("active");
    const heading = byId("page-heading");
    if (heading) heading.textContent = "Balance Sheet";
    asOfInput.value = asOfInput.value || defaultAsOf();
    loadBalanceSheet();
  }

  function exportCsv() {
    if (!lastData) return;
    const esc = v => {
      const s = String(v ?? "");
      return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const rows = [["Side", "Group", "Sub-Group", "Ledger", "Amount (INR)"]];
    for (const [side, list] of [["Liabilities", lastData.liabilities || []], ["Assets", lastData.assets || []]]) {
      for (const item of list) {
        rows.push([side, item.name, "", "", item.amount.toFixed(2)]);
        for (const sub of item.children || []) {
          rows.push([side, item.name, sub.name, "", sub.amount.toFixed(2)]);
          for (const led of sub.ledgers || []) {
            rows.push([side, item.name, sub.name, led.name, led.amount.toFixed(2)]);
          }
        }
      }
    }
    rows.push(["Total Liabilities", "", "", "", lastData.liabilities_total.toFixed(2)]);
    rows.push(["Total Assets", "", "", "", lastData.assets_total.toFixed(2)]);
    const company = (byId("company-name")?.textContent || "").replace(/[^a-zA-Z0-9_-]+/g, "_");
    const blob = new Blob(["\uFEFF" + rows.map(r => r.map(esc).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Balance_Sheet_${company}_${lastData.as_of}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  document.addEventListener("click", event => {
    const nav = event.target.closest?.('.nav-item[data-action="open-balance-sheet"]');
    if (nav) {
      event.preventDefault();
      openScreen();
    }
  });
  window.addEventListener("keydown", event => {
    const tag = (event.target?.tagName || "").toLowerCase();
    const typing = tag === "input" || tag === "textarea" || tag === "select" || event.target?.isContentEditable;
    if (!typing && !event.ctrlKey && !event.metaKey && !event.altKey && (event.key === "b" || event.key === "B")) {
      event.preventDefault();
      event.stopPropagation();
      openScreen();
    } else if (event.key === "F1" && screen.classList.contains("active")) {
      event.preventDefault();
      detailed = !detailed;
      if (lastData) render(lastData);
    }
  }, true);

  if (asOfInput) asOfInput.onchange = loadBalanceSheet;
  if (refreshBtn) refreshBtn.onclick = loadBalanceSheet;
  if (toggleBtn) {
    toggleBtn.onclick = () => {
      detailed = !detailed;
      if (lastData) render(lastData);
    };
  }
  if (csvBtn) csvBtn.onclick = exportCsv;
  if (pdfBtn) pdfBtn.onclick = () => window.print();
})();
