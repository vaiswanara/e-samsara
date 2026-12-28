(function initDashboardAlerts() {
  const pendingEl = document.getElementById("das-pending");
  const invEl = document.getElementById("das-inv-alerts");
  const recEl = document.getElementById("das-rec-alerts");
  const card = document.getElementById("dash-alert-summary");
  if (!pendingEl || !invEl || !recEl) return;

  const hubBtn = document.getElementById("das-btn-hub");
  const alertsBtn = document.getElementById("das-btn-alerts");
  if (hubBtn) {
    hubBtn.onclick = () => document.querySelector('.nav-item[data-action="open-live-tally"]')?.click();
  }
  if (alertsBtn) {
    alertsBtn.onclick = () => document.querySelector('.nav-item[data-action="open-recurring"]')?.click();
  }

  async function refreshSummary() {
    let hasAttention = false;

    try {
      const pResp = await fetch("/api/tally-live/pending");
      if (pResp.ok) {
        const p = await pResp.json();
        const total = p.total || 0;
        if (total > 0) {
          hasAttention = true;
          pendingEl.textContent = `⬆ ${total} pending (G:${p.groups} L:${p.ledgers} V:${p.vouchers})`;
          pendingEl.style.color = "#d97706";
        } else {
          pendingEl.textContent = "✓ All synced";
          pendingEl.style.color = "#16a34a";
        }
      }
    } catch {
      // Ignore transient errors.
    }

    try {
      const iResp = await fetch("/api/inv-register");
      if (iResp.ok) {
        const data = await iResp.json();
        const due7 = (data.reminders || []).filter(r => r.reminderDue || (r.daysUntil >= 0 && r.daysUntil <= 7)).length;
        invEl.textContent = due7 > 0 ? `${due7} alert(s)` : "0";
        invEl.style.color = due7 > 0 ? "#ef4444" : "var(--text-main)";
        if (due7 > 0) hasAttention = true;
      }
    } catch {
      // Ignore transient errors.
    }

    try {
      const rResp = await fetch("/api/recurring");
      if (rResp.ok) {
        const data = await rResp.json();
        const list = Array.isArray(data) ? data : (data.rules || []);
        const today = new Date();
        const day = today.getDate();
        const dueSoon = list.filter(r => {
          const st = (r.status || "Active").toLowerCase();
          if (st !== "active") return false;
          const dueDay = Number(r.due_day || 0);
          return dueDay >= day && dueDay <= day + 7;
        }).length;
        recEl.textContent = dueSoon > 0 ? `${dueSoon} due soon` : "0";
        recEl.style.color = dueSoon > 0 ? "#d97706" : "var(--text-main)";
        if (dueSoon > 0) hasAttention = true;
      }
    } catch {
      // Ignore transient errors.
    }

    if (card) {
      card.style.borderLeftColor = hasAttention ? "#f59e0b" : "#16a34a";
    }
  }

  refreshSummary();
  document.addEventListener("click", event => {
    if (event.target.closest?.('[data-action="open-dashboard"], [data-action="close-to-dashboard"], #top-btn-tally-pull, #top-btn-tally-push')) {
      setTimeout(refreshSummary, 400);
    }
  });
  window.addEventListener("focus", refreshSummary);
})();
