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
    alertsBtn.onclick = () => document.querySelector('.nav-item[data-action="open-investments"]')?.click();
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
        const dueItems = (data.reminders || []).filter(r => r.reminderDue || (r.daysUntil >= 0 && r.daysUntil <= 7));
        const due7 = dueItems.length;
        invEl.textContent = due7 > 0 ? `${due7} alert(s)` : "0";
        invEl.style.color = due7 > 0 ? "#ef4444" : "var(--text-main)";
        if (due7 > 0) hasAttention = true;

        // Also surface due Investment Alerts inside the Dashboard "Due Bills & Reminders" card.
        const dashList = document.getElementById("dash-recurring-list");
        if (dashList) {
          dashList.querySelectorAll(".dash-inv-alert-item").forEach(el => el.remove());
          if (dueItems.length > 0) {
            const emptyNode = Array.from(dashList.children).find(
              el => /no recurring bills/i.test((el.textContent || "").trim())
            );
            if (emptyNode) emptyNode.remove();
            for (const r of dueItems.slice(0, 5)) {
              const row = document.createElement("div");
              row.className = "dash-inv-alert-item";
              row.style.cssText =
                "display:flex; justify-content:space-between; align-items:center; gap:8px; padding:8px 10px; border-radius:8px; border:1px solid rgba(239,68,68,0.25); background:rgba(239,68,68,0.06); cursor:pointer; font-size:12px;";
              row.title = "Open Investments & FDs Alerts";
              row.onclick = () => document.querySelector('.nav-item[data-action="open-investments"]')?.click();

              const left = document.createElement("div");
              const title = document.createElement("strong");
              title.textContent = r.investmentId;
              const sub = document.createElement("span");
              sub.style.cssText = "color:var(--text-muted); margin-left:6px;";
              sub.textContent = `${r.eventType} · ${r.dueDate}`;
              left.append(title, sub);

              const right = document.createElement("span");
              right.style.cssText = "font-weight:700; color:#ef4444; white-space:nowrap;";
              right.textContent = `${r.daysUntil}d`;

              row.append(left, right);
              dashList.appendChild(row);
            }
          }
        }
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
