// --- e-Samsara Modern Controller ---

const state = {
  currentScreen: "screen-live-tally",
  ledgers: [],
  groups: [],
  activeVoucherType: "Payment",
  selectedParticularLedger: null,
  selectedAccountLedger: null,
  activeDropdown: null,
  activeDropdownIndex: -1,
  bulkRows: 5,
  editingVoucherId: null,
  editingLedgerId: null,
  editingGroupId: null,
  statementSortOrder: "asc", // "asc" (Oldest first) | "desc" (Newest first)
  lastStatementData: null,
  statementViewMode: "monthly",
  lastMonthlySummaryData: null,
  statementYearRange: null,
  activeDrillDownMonth: null,
  daybookSortOrder: "asc",
  lastDaybookVouchers: [],
};

const CASH_DENOMINATIONS = [
  { val: 500, label: "₹ 500 Note", isNote: true },
  { val: 200, label: "₹ 200 Note", isNote: true },
  { val: 100, label: "₹ 100 Note", isNote: true },
  { val: 50, label: "₹ 50 Note", isNote: true },
  { val: 20, label: "₹ 20 Note", isNote: true },
  { val: 10, label: "₹ 10 Note", isNote: true },
  { val: 5, label: "₹ 5 Note", isNote: true },
  { val: 2, label: "₹ 2 Note", isNote: true },
  { val: 1, label: "₹ 1 Note", isNote: true },
  { val: "coins", label: "🪙 Coins / Other", isNote: false }
];

// Initialize
document.addEventListener("DOMContentLoaded", async () => {
  try { setupTheme(); } catch (e) { console.error("setupTheme error:", e); }
  try { setupSpotlightSearch(); } catch (e) { console.error("setupSpotlightSearch error:", e); }
  try { setupInvestmentsEvents(); } catch (e) { console.error("setupInvestmentsEvents error:", e); }
  try { setupBudgetsEvents(); } catch (e) { console.error("setupBudgetsEvents error:", e); }
  try { setupRecurringEvents(); } catch (e) { console.error("setupRecurringEvents error:", e); }
  try { setupAutoAndManualBackup(); } catch (e) { console.error("setupAutoAndManualBackup error:", e); }
  try { setupProjectionsEvents(); } catch (e) { console.error("setupProjectionsEvents error:", e); }
  try { setupCurrentDate(); } catch (e) { console.error("setupCurrentDate error:", e); }
  try { setupKeyboardShortcuts(); } catch (e) { console.error("setupKeyboardShortcuts error:", e); }
  try { setupSidebarAndActions(); } catch (e) { console.error("setupSidebarAndActions error:", e); }
  try { setupVoucherEvents(); } catch (e) { console.error("setupVoucherEvents error:", e); }
  try { setupBulkEvents(); } catch (e) { console.error("setupBulkEvents error:", e); }
  try { setupModalEvents(); } catch (e) { console.error("setupModalEvents error:", e); }
  try { setupBottomKeyBar(); } catch (e) { console.error("setupBottomKeyBar error:", e); }
  try { setupGeneralSettingsHandlers(); } catch (e) { console.error("setupGeneralSettingsHandlers error:", e); }
  try { openLiveTallyScreen(); } catch (e) { console.error("openLiveTallyScreen error:", e); }
  try { await loadInitialData(); } catch (e) { console.error("loadInitialData error:", e); }
});

function setupTheme() {
  const savedTheme = localStorage.getItem("esamsara_theme") || "dark";
  applyTheme(savedTheme);

  const toggleBtn = document.getElementById("theme-toggle-btn");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      const next = current === "dark" ? "light" : "dark";
      applyTheme(next);
      localStorage.setItem("esamsara_theme", next);
    });
  }
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const iconEl = document.getElementById("theme-icon");
  const labelEl = document.getElementById("theme-label");
  if (iconEl && labelEl) {
    if (theme === "dark") {
      iconEl.textContent = "☀️";
      labelEl.textContent = "Light Mode";
    } else {
      iconEl.textContent = "🌙";
      labelEl.textContent = "Dark Mode";
    }
  }
}

function setupCurrentDate() {
  const today = new Date().toISOString().split("T")[0];
  document.getElementById("current-date-display").textContent = formatDate(today);
  document.getElementById("vch-date").value = today;
  document.getElementById("bulk-date").value = today;
  document.getElementById("daybook-date").value = today;
  document.getElementById("stmt-to-date").value = today;
}

function formatDate(isoStr) {
  if (!isoStr) return "--";
  const parts = isoStr.split("-");
  if (parts.length === 3) {
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return `${parts[2]}-${months[parseInt(parts[1], 10) - 1]}-${parts[0]}`;
  }
  return isoStr;
}

async function loadInitialData() {
  try {
    const includeOpening = localStorage.getItem("esamsara_include_opening_balances") === "true";
    
    // Fetch summary safely
    let summaryRes = null;
    try {
      const sResp = await fetch(`/api/summary?include_opening=${includeOpening}`);
      if (sResp.ok) summaryRes = await sResp.json();
    } catch (e) {
      console.error("Failed to fetch summary:", e);
    }

    // Fetch ledgers safely
    try {
      const lResp = await fetch("/api/ledgers");
      if (lResp.ok) state.ledgers = await lResp.json();
    } catch (e) {
      console.error("Failed to fetch ledgers:", e);
    }

    // Fetch groups safely
    try {
      const gResp = await fetch("/api/groups");
      if (gResp.ok) state.groups = await gResp.json();
    } catch (e) {
      console.error("Failed to fetch groups:", e);
    }

    // Update Dashboard Cards
    if (summaryRes) {
      const elLiq = document.getElementById("dash-liquid");
      if (elLiq) elLiq.textContent = `₹ ${(summaryRes.total_liquid || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      
      const elBank = document.getElementById("dash-bank");
      if (elBank) elBank.textContent = `₹ ${(summaryRes.bank_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      
      const elCash = document.getElementById("dash-cash");
      if (elCash) elCash.textContent = `₹ ${(summaryRes.cash_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      
      const elDep = document.getElementById("dash-deposits");
      if (elDep) elDep.textContent = `₹ ${(summaryRes.deposit_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

      // Monthly Cashflow Card
      if (summaryRes.latest_month) {
        const mParts = summaryRes.latest_month.split("-");
        const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
        const mLabel = `${monthNames[parseInt(mParts[1], 10) - 1]} ${mParts[0]}`;
        const elMonth = document.getElementById("dash-month-name");
        if (elMonth) elMonth.textContent = mLabel;
      }
      
      const elInc = document.getElementById("dash-month-income");
      if (elInc) elInc.textContent = `₹ ${(summaryRes.month_income || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      
      const elExp = document.getElementById("dash-month-expense");
      if (elExp) elExp.textContent = `₹ ${(summaryRes.month_expense || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      
      const elSav = document.getElementById("dash-month-savings");
      if (elSav) elSav.textContent = `₹ ${(summaryRes.month_savings || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

      // Render Recent Transactions
      renderRecentTransactions(summaryRes.recent_vouchers || []);

      // Render Top Banks list
      renderTopBanksList(summaryRes.top_banks || []);

      // Render Dashboard Recurring Bills Widget
      loadDashboardRecurring();
    }

    // Populate Modal groups dropdown safely
    const groupSelect = document.getElementById("modal-ledger-group");
    if (groupSelect && state.groups && Array.isArray(state.groups)) {
      groupSelect.innerHTML = "";
      state.groups.forEach(g => {
        const opt = document.createElement("option");
        opt.value = g.id;
        opt.textContent = `${g.name} (${g.nature})`;
        groupSelect.appendChild(opt);
      });
    }

  } catch (err) {
    console.error("Failed to load initial data:", err);
  }
}

function renderRecentTransactions(vouchers) {
  const tbody = document.getElementById("recent-vouchers-body");
  tbody.innerHTML = "";

  if (vouchers.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 20px;">No recent transactions.</td></tr>`;
    return;
  }

  vouchers.forEach(v => {
    const tr = document.createElement("tr");
    tr.style.cursor = "pointer";
    tr.title = "Click to Alter / Modify or Delete (Alt+D)";
    tr.onclick = () => openVoucherAlterationScreen(v.id);

    tr.innerHTML = `
      <td style="color: var(--text-muted);">${htmlEscapeText(v.date)}</td>
      <td><span class="type-pill ${htmlEscapeText(v.voucher_type)}">${htmlEscapeText(v.voucher_type)}</span></td>
      <td style="font-family: var(--font-mono); font-weight: 600; color: var(--text-secondary);">#${htmlEscapeText(v.voucher_number)}</td>
      <td>
        <strong style="color: var(--text-main);">${htmlEscapeText(v.party_ledger_name || "--")}</strong>
        <div style="font-size: 11px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 260px;">${htmlEscapeText(v.narration || "")}</div>
      </td>
      <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); color: var(--text-main);">₹ ${v.total_amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
    `;
    tbody.appendChild(tr);
  });
}

function renderTopBanksList(banks) {
  const listEl = document.getElementById("dash-banks-list");
  listEl.innerHTML = "";

  if (banks.length === 0) {
    listEl.innerHTML = `<div style="color: var(--text-muted); font-size: 12px; padding: 10px;">No bank accounts found.</div>`;
    return;
  }

  banks.forEach(b => {
    const item = document.createElement("div");
    item.className = "bank-row-item";
    item.title = `View Statement for ${b.name}`;
    item.onclick = () => {
      openStatementScreen();
      const input = document.getElementById("stmt-ledger-input");
      input.value = b.name;
      input.dataset.ledgerId = b.id;
      loadLedgerMonthlySummary();
    };

    const color = b.balance >= 0 ? "var(--amt-pos)" : "var(--amt-neg)";
    item.innerHTML = `
      <span class="bank-name-label">${htmlEscapeText(b.name)}</span>
      <span class="bank-bal-val" style="color: ${color};">₹ ${b.abs_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${b.balance_type}</span>
    `;
    listEl.appendChild(item);
  });
}

// Navigation & Screen Switching
function switchScreen(screenId, title = "Financial Dashboard") {
  closeAllDropdowns();
  document.querySelectorAll(".screen").forEach(s => s.classList.remove("active"));
  const target = document.getElementById(screenId);
  if (target) {
    target.classList.add("active");
    state.currentScreen = screenId;
    document.getElementById("page-heading").textContent = title;
  }

  // Highlight active sidebar item
  document.querySelectorAll(".nav-item").forEach(item => {
    item.classList.remove("active");
    if (screenId === "screen-dashboard" && item.dataset.action === "open-dashboard") {
      item.classList.add("active");
    } else if (screenId === "screen-live-tally" && item.dataset.action === "open-live-tally") {
      item.classList.add("active");
    } else if (screenId === "screen-bulk" && item.dataset.action === "open-bulk") {
      item.classList.add("active");
    } else if (screenId === "screen-daybook" && item.dataset.action === "open-daybook") {
      item.classList.add("active");
    } else if (screenId === "screen-cashbank" && item.dataset.action === "open-cashbank") {
      item.classList.add("active");
    } else if (screenId === "screen-statement" && item.dataset.action === "open-statement") {
      item.classList.add("active");
    } else if (screenId === "screen-group-summary" && item.dataset.action === "open-group-summary") {
      item.classList.add("active");
    } else if (screenId === "screen-pnl" && item.dataset.action === "open-pnl") {
      item.classList.add("active");
    } else if (screenId === "screen-ledgers" && item.dataset.action === "open-ledgers") {
      item.classList.add("active");
    } else if (screenId === "screen-settings" && item.dataset.action === "open-settings") {
      item.classList.add("active");
    } else if (screenId === "screen-investments" && item.dataset.action === "open-investments") {
      item.classList.add("active");
    } else if (screenId === "screen-budgets" && item.dataset.action === "open-budgets") {
      item.classList.add("active");
    } else if (screenId === "screen-recurring" && item.dataset.action === "open-recurring") {
      item.classList.add("active");
    } else if (screenId === "screen-projections" && item.dataset.action === "open-projections") {
      item.classList.add("active");
    } else if (screenId === "screen-voucher" && item.dataset.type === state.activeVoucherType) {
      item.classList.add("active");
    }
  });
}

// Global Keyboard Handler (Full Tally 7.2 Experience Preserved)
function setupKeyboardShortcuts() {
  window.addEventListener("keydown", (e) => {
    // Spotlight Search shortcut: Ctrl+K or Cmd+K
    if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) {
      e.preventDefault();
      openSpotlightModal();
      return;
    }

    // If Spotlight modal is open
    const spotModal = document.getElementById("modal-spotlight-search");
    if (spotModal && spotModal.classList.contains("active")) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeSpotlightModal();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        navigateSpotlight(1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        navigateSpotlight(-1);
      } else if (e.key === "Enter") {
        e.preventDefault();
        selectActiveSpotlightItem();
      }
      return;
    }

    // If Cash Verification modal is active
    const cashModal = document.getElementById("modal-cash-verification");
    if (cashModal && cashModal.classList.contains("active")) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeCashVerificationModal();
      }
      return;
    }

    // If Sync XML modal is active
    const syncModal = document.getElementById("modal-sync-xml");
    if (syncModal && syncModal.classList.contains("active")) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeSyncXmlModal();
      }
      return;
    }

    // If Group modal is active
    const groupModal = document.getElementById("modal-quick-group");
    if (groupModal && groupModal.classList.contains("active")) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeGroupModal();
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        saveModalGroup();
      }
      return;
    }

    // If Ledger modal is active
    const modal = document.getElementById("modal-quick-ledger");
    if (modal && modal.classList.contains("active")) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeModal();
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        saveModalLedger();
      }
      return;
    }

    // F2: Date focus
    if (e.key === "F2") {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher") {
        document.getElementById("vch-date").focus();
      } else if (state.currentScreen === "screen-bulk") {
        document.getElementById("bulk-date").focus();
      } else if (state.currentScreen === "screen-daybook") {
        document.getElementById("daybook-date").focus();
      }
      return;
    }

    // F4: Contra
    if (e.key === "F4") {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Contra");
      else openVoucherScreen("Contra");
      return;
    }

    // F5: Payment
    if (e.key === "F5") {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Payment");
      else openVoucherScreen("Payment");
      return;
    }

    // F6: Receipt
    if (e.key === "F6") {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Receipt");
      else openVoucherScreen("Receipt");
      return;
    }

    // F7: Journal
    if (e.key === "F7") {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Journal");
      else openVoucherScreen("Journal");
      return;
    }

    // Alt + G: Instant Group creation modal
    if (e.altKey && (e.key === "g" || e.key === "G")) {
      e.preventDefault();
      openGroupModal();
      return;
    }

    // Alt + C: Instant Ledger creation modal
    if (e.altKey && (e.key === "c" || e.key === "C")) {
      e.preventDefault();
      openModal();
      return;
    }

    // Alt + D: Delete Voucher (in alteration mode)
    if (e.altKey && (e.key === "d" || e.key === "D")) {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher" && state.editingVoucherId) {
        deleteVoucher();
      }
      return;
    }

    // Ctrl + A: Save / Accept Voucher or Bulk Master
    if (e.ctrlKey && (e.key === "a" || e.key === "A")) {
      e.preventDefault();
      if (state.currentScreen === "screen-voucher") {
        saveVoucher();
      } else if (state.currentScreen === "screen-bulk") {
        saveBulkEntries();
      } else if (state.currentScreen === "screen-ledgers") {
        const activeTab = document.querySelector(".master-tab-content.active");
        if (activeTab && activeTab.id === "tab-bulk-ledgers") {
          saveBulkLedgers();
        } else if (activeTab && activeTab.id === "tab-bulk-groups") {
          saveBulkGroups();
        }
      }
      return;
    }

    // Escape: Back to Dashboard
    if (e.key === "Escape") {
      e.preventDefault();
      if (state.currentScreen !== "screen-dashboard") {
        switchScreen("screen-dashboard", "Financial Dashboard");
        loadInitialData();
      }
      return;
    }

    // In Dashboard Screen Hotkeys
    if (state.currentScreen === "screen-dashboard" && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) {
      const key = e.key.toUpperCase();
      if (key === "I") { openInvestmentsScreen(); } else if (key === "Y") { openProjectionsScreen(); }
      else if (key === "U") { openBudgetsScreen(); }
      else if (key === "R") { openRecurringScreen(); }
      else if (key === "E") { openBulkScreen(); }
      else if (key === "D") { openDayBookScreen(); }
      else if (key === "C") { openCashBankScreen(); }
      else if (key === "L") { openStatementScreen(); }
      else if (key === "G") { openGroupSummaryScreen(); }
      else if (key === "M") { openPnlScreen(); }
      else if (key === "A") { openLedgersScreen(); }
      else if (key === "S") { openSettingsScreen(); }
    }
  });
}

function setupBottomKeyBar() {
  document.querySelectorAll(".key-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const k = btn.dataset.key;
      if (k === "F2") {
        if (state.currentScreen === "screen-voucher") document.getElementById("vch-date").focus();
        else if (state.currentScreen === "screen-daybook") document.getElementById("daybook-date").focus();
      }
      else if (k === "F4") {
        if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Contra");
        else openVoucherScreen("Contra");
      }
      else if (k === "F5") {
        if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Payment");
        else openVoucherScreen("Payment");
      }
      else if (k === "F6") {
        if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Receipt");
        else openVoucherScreen("Receipt");
      }
      else if (k === "F7") {
        if (state.currentScreen === "screen-voucher") switchActiveVoucherType("Journal");
        else openVoucherScreen("Journal");
      }
      else if (k === "AltC") openModal();
      else if (k === "AltD") {
        if (state.currentScreen === "screen-voucher" && state.editingVoucherId) {
          deleteVoucher();
        }
      }
      else if (k === "CtrlA") {
        if (state.currentScreen === "screen-voucher") saveVoucher();
        else if (state.currentScreen === "screen-bulk") saveBulkEntries();
      }
      else if (k === "Esc") {
        switchScreen("screen-dashboard", "Financial Dashboard");
        loadInitialData();
      }
    });
  });
}

// Sidebar Navigation & Action Buttons
function setupSidebarAndActions() {
  const appShell = document.getElementById("app-shell");
  const btnToggleSidebar = document.getElementById("btn-sidebar-toggle");
  const SIDEBAR_PREF_KEY = "esamsara_sidebar_hidden";
  const applySidebarState = (hidden) => {
    if (!appShell) return;
    appShell.classList.toggle("sidebar-hidden", hidden);
    if (btnToggleSidebar) {
      btnToggleSidebar.setAttribute("aria-expanded", String(!hidden));
      btnToggleSidebar.title = hidden ? "Show Sidebar" : "Hide Sidebar";
    }
  };
  let savedHidden = false;
  try {
    savedHidden = localStorage.getItem(SIDEBAR_PREF_KEY) === "1";
  } catch (e) {}
  applySidebarState(savedHidden);
  if (btnToggleSidebar) {
    btnToggleSidebar.addEventListener("click", () => {
      const nextHidden = !appShell?.classList.contains("sidebar-hidden");
      applySidebarState(nextHidden);
      try {
        localStorage.setItem(SIDEBAR_PREF_KEY, nextHidden ? "1" : "0");
      } catch (e) {}
    });
  }
  // All elements with [data-action]
  document.querySelectorAll("[data-action]").forEach(item => {
    item.addEventListener("click", () => {
      const action = item.dataset.action;
      if (action === "open-dashboard") {
        switchScreen("screen-dashboard", "Financial Dashboard");
        loadInitialData();
      } else if (action === "open-live-tally") {
        openLiveTallyScreen();
      } else if (action === "open-voucher") {
        openVoucherScreen(item.dataset.type);
      } else if (action === "open-bulk") {
        openBulkScreen();
      } else if (action === "open-daybook") {
        openDayBookScreen();
      } else if (action === "open-cashbank") {
        openCashBankScreen();
      } else if (action === "open-statement") {
        openStatementScreen();
      } else if (action === "open-group-summary") {
        openGroupSummaryScreen();
      } else if (action === "open-pnl") {
        openPnlScreen();
      } else if (action === "open-ledgers") {
        openLedgersScreen();
      } else if (action === "open-settings") {
        openSettingsScreen();
      } else if (action === "open-investments") {
        openInvestmentsScreen();
      } else if (action === "open-budgets") {
        openBudgetsScreen();
      } else if (action === "open-recurring") {
        openRecurringScreen();
      } else if (action === "open-projections") {
        openProjectionsScreen();
      }
    });
  });

  const btnSidebarQuick = document.getElementById("sidebar-btn-quick-ledger");
  if (btnSidebarQuick) btnSidebarQuick.onclick = openModal;

  const btnSidebarGroup = document.getElementById("sidebar-btn-quick-group");
  if (btnSidebarGroup) btnSidebarGroup.onclick = () => openGroupModal();

  const btnDashQuick = document.getElementById("dash-btn-quick-ledger");
  if (btnDashQuick) btnDashQuick.onclick = openModal;

  const btnDashGroup = document.getElementById("dash-btn-quick-group");
  if (btnDashGroup) btnDashGroup.onclick = () => openGroupModal();

  const btnDashSync = document.getElementById("dash-btn-sync-xml");
  if (btnDashSync) btnDashSync.onclick = openSyncXmlModal;

  const btnMastersSync = document.getElementById("masters-btn-sync-xml");
  if (btnMastersSync) btnMastersSync.onclick = openSyncXmlModal;

  const btnCreateGroupPage = document.getElementById("btn-create-group-page");
  if (btnCreateGroupPage) btnCreateGroupPage.onclick = () => openGroupModal();

  const btnLedgerNewGroup = document.getElementById("btn-ledger-new-group");
  if (btnLedgerNewGroup) btnLedgerNewGroup.onclick = () => openGroupModal();

  // Screen close buttons to dashboard
  const btnCloseVch = document.getElementById("btn-close-voucher-screen");
  if (btnCloseVch) {
    btnCloseVch.onclick = () => {
      switchScreen("screen-dashboard", "Financial Dashboard");
      loadInitialData();
    };
  }

  const btnCloseBulk = document.getElementById("btn-close-bulk-screen");
  if (btnCloseBulk) {
    btnCloseBulk.onclick = () => {
      switchScreen("screen-dashboard", "Financial Dashboard");
      loadInitialData();
    };
  }

  document.querySelectorAll('[data-action="close-to-dashboard"]').forEach(btn => {
    btn.onclick = () => {
      switchScreen("screen-dashboard", "Financial Dashboard");
      loadInitialData();
    };
  });
}

// --- Screen 2: Single Entry Voucher (Particulars First -> Amount -> Split Payment Accounts) ---

async function updateVoucherNumber() {
  const type = state.activeVoucherType;
  const dateStr = document.getElementById("vch-date").value;
  try {
    const res = await fetch(`/api/next-voucher-number?type=${encodeURIComponent(type)}&date=${encodeURIComponent(dateStr)}`);
    const data = await res.json();
    if (data && data.next_number !== undefined) {
      document.getElementById("vch-number").textContent = data.next_number;
    }
  } catch (err) {
    console.error("Failed to fetch next voucher number:", err);
  }
}

function openVoucherScreen(type) {
  state.editingVoucherId = null;
  state.activeVoucherType = type;
  document.getElementById("voucher-title").textContent = `${type} Voucher Creation`;
  document.getElementById("vch-mode-pill").textContent = "New Voucher";
  document.getElementById("btn-delete-voucher").style.display = "none";
  const keyBarAltD = document.getElementById("key-bar-altd");
  if (keyBarAltD) keyBarAltD.style.display = "none";

  switchScreen("screen-voucher", `${type} Voucher`);
  document.querySelectorAll(".vch-type-switch-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.vtype === type);
  });

  const pSecTitle = document.getElementById("particulars-section-title");
  const paySecTitle = document.getElementById("payment-section-title");

  if (type === "Payment") {
    pSecTitle.textContent = "1. Particulars (Expense / Party Ledgers):";
    paySecTitle.textContent = "2. Paid From (Cash / Bank Accounts) — Split Payment:";
  } else if (type === "Receipt") {
    pSecTitle.textContent = "1. Particulars (Income / Received From Ledgers):";
    paySecTitle.textContent = "2. Received Into (Cash / Bank Accounts) — Split Deposit:";
  } else if (type === "Contra") {
    pSecTitle.textContent = "1. Transfer To (Destination Bank / Cash Account):";
    paySecTitle.textContent = "2. Transfer From (Source Bank / Cash Account):";
  } else {
    pSecTitle.textContent = "1. Debit Ledgers (By / Dr):";
    paySecTitle.textContent = "2. Credit Ledgers (To / Cr):";
  }

  // Clear fields
  document.getElementById("vch-total-amount-input").value = "";
  document.getElementById("vch-narration").value = "";

  closeAllDropdowns();
  updateVoucherNumber();

  // Reset particulars and payment tables
  const pBody = document.getElementById("vch-particulars-body");
  if (pBody) pBody.innerHTML = "";
  addParticularRow("", "", false);

  const tbody = document.getElementById("vch-payment-accounts-body");
  if (tbody) tbody.innerHTML = "";
  addPaymentAccountRow("", "", false);

  calculateVoucherAllocation();

  // Focus first Particular ledger after transition
  setTimeout(() => {
    closeAllDropdowns();
    const firstPartInput = document.querySelector("#vch-particulars-body .vch-part-ledger-input");
    if (firstPartInput) firstPartInput.focus();
  }, 100);
}

async function openVoucherAlterationScreen(voucherId) {
  try {
    const res = await fetch(`/api/voucher?id=${voucherId}`);
    const data = await res.json();
    if (!data || data.error) {
      alert("Error loading voucher: " + (data ? data.error : "Not found"));
      return;
    }

    state.editingVoucherId = data.id;
    state.activeVoucherType = data.voucher_type;

    document.getElementById("voucher-title").textContent = `${data.voucher_type} Voucher Alteration`;
    document.getElementById("vch-mode-pill").textContent = "Alteration Mode";
    document.getElementById("vch-number").textContent = data.voucher_number;
    document.getElementById("btn-delete-voucher").style.display = "inline-flex";
    const keyBarAltD = document.getElementById("key-bar-altd");
    if (keyBarAltD) keyBarAltD.style.display = "inline-flex";

    switchScreen("screen-voucher", `${data.voucher_type} Voucher Alteration`);
    document.querySelectorAll(".vch-type-switch-btn").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.vtype === data.voucher_type);
    });

    const pSecTitle = document.getElementById("particulars-section-title");
    const paySecTitle = document.getElementById("payment-section-title");

    if (data.voucher_type === "Payment") {
      pSecTitle.textContent = "1. Particulars (Expense / Party Ledgers):";
      paySecTitle.textContent = "2. Paid From (Cash / Bank Accounts) — Split Payment:";
    } else if (data.voucher_type === "Receipt") {
      pSecTitle.textContent = "1. Particulars (Income / Received From Ledgers):";
      paySecTitle.textContent = "2. Received Into (Cash / Bank Accounts) — Split Deposit:";
    } else if (data.voucher_type === "Contra") {
      pSecTitle.textContent = "1. Transfer To (Destination Bank / Cash Account):";
      paySecTitle.textContent = "2. Transfer From (Source Bank / Cash Account):";
    } else {
      pSecTitle.textContent = "1. Debit Ledgers (By / Dr):";
      paySecTitle.textContent = "2. Credit Ledgers (To / Cr):";
    }

    document.getElementById("vch-date").value = data.date;
    document.getElementById("vch-total-amount-input").value = data.total_amount || "";
    document.getElementById("vch-narration").value = data.narration || "";

    // Separate entries into Particulars and Payment accounts based on double entry Dr / Cr
    let particularEntries = [];
    let paymentEntries = [];

    if (data.voucher_type === "Payment") {
      particularEntries = data.entries.filter(e => e.entry_type === "Dr");
      paymentEntries = data.entries.filter(e => e.entry_type === "Cr");
    } else if (data.voucher_type === "Receipt") {
      particularEntries = data.entries.filter(e => e.entry_type === "Cr");
      paymentEntries = data.entries.filter(e => e.entry_type === "Dr");
    } else if (data.voucher_type === "Contra") {
      particularEntries = data.entries.filter(e => e.entry_type === "Dr");
      paymentEntries = data.entries.filter(e => e.entry_type === "Cr");
    } else {
      particularEntries = data.entries.filter(e => e.entry_type === "Dr");
      paymentEntries = data.entries.filter(e => e.entry_type === "Cr");
      if (particularEntries.length === 0 && paymentEntries.length === 0) {
        particularEntries = [data.entries[0]];
        paymentEntries = data.entries.slice(1);
      }
    }

    // Populate Section 1: Particulars table (All debits for Payment)
    const pBody = document.getElementById("vch-particulars-body");
    pBody.innerHTML = "";
    if (particularEntries.length > 0) {
      particularEntries.forEach(pe => {
        addParticularRow(pe.ledger_name, pe.amount, false, pe.ledger_id, pe.current_balance);
      });
    } else {
      addParticularRow("", "", false);
    }

    // Populate Section 2: Payment Accounts table (All credits for Payment)
    const tbody = document.getElementById("vch-payment-accounts-body");
    tbody.innerHTML = "";
    if (paymentEntries.length > 0) {
      paymentEntries.forEach(pe => {
        addPaymentAccountRow(pe.ledger_name, pe.amount, false, pe.ledger_id, pe.current_balance);
      });
    } else {
      addPaymentAccountRow("", "", false);
    }

    calculateVoucherAllocation();

    setTimeout(() => {
      closeAllDropdowns();
      const firstPartInput = document.querySelector("#vch-particulars-body .vch-part-ledger-input");
      if (firstPartInput) firstPartInput.focus();
    }, 100);

  } catch (err) {
    alert("Failed to load voucher: " + err.message);
  }
}

async function switchActiveVoucherType(newType) {
  if (!newType) return;
  state.activeVoucherType = newType;

  const isEditing = Boolean(state.editingVoucherId);
  document.getElementById("voucher-title").textContent = `${newType} Voucher ${isEditing ? 'Alteration' : 'Creation'}`;
  switchScreen("screen-voucher", `${newType} Voucher`);

  // Update switcher buttons
  document.querySelectorAll(".vch-type-switch-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.vtype === newType);
  });

  // Update Section Titles
  const pSecTitle = document.getElementById("particulars-section-title");
  const paySecTitle = document.getElementById("payment-section-title");

  if (newType === "Payment") {
    pSecTitle.textContent = "1. Particulars (Expense / Party Ledgers):";
    paySecTitle.textContent = "2. Paid From (Cash / Bank Accounts) — Split Payment:";
  } else if (newType === "Receipt") {
    pSecTitle.textContent = "1. Particulars (Income / Received From Ledgers):";
    paySecTitle.textContent = "2. Received Into (Cash / Bank Accounts) — Split Deposit:";
  } else if (newType === "Contra") {
    pSecTitle.textContent = "1. Transfer To (Destination Bank / Cash Account):";
    paySecTitle.textContent = "2. Transfer From (Source Bank / Cash Account):";
  } else {
    pSecTitle.textContent = "1. Debit Ledgers (By / Dr):";
    paySecTitle.textContent = "2. Credit Ledgers (To / Cr):";
  }

  // Update sequential voucher number for this new type
  const dateStr = document.getElementById("vch-date").value || new Date().toISOString().split("T")[0];
  try {
    const res = await fetch(`/api/next-voucher-number?type=${newType}&date=${dateStr}`);
    const data = await res.json();
    if (data.next_number) {
      document.getElementById("vch-number").textContent = data.next_number;
    }
  } catch (err) {
    console.error("Failed to fetch next number for voucher type switch:", err);
  }

  calculateVoucherAllocation();
}

function swapVoucherSections() {
  const pRows = document.querySelectorAll("#vch-particulars-body tr");
  const aRows = document.querySelectorAll("#vch-payment-accounts-body tr");

  const pData = [];
  pRows.forEach(tr => {
    const input = tr.querySelector(".vch-part-ledger-input");
    const amt = tr.querySelector(".vch-part-amount");
    if (input && input.value) {
      pData.push({ name: input.value, id: input.dataset.ledgerId, amt: amt ? amt.value : "" });
    }
  });

  const aData = [];
  aRows.forEach(tr => {
    const input = tr.querySelector(".vch-pay-account-input");
    const amt = tr.querySelector(".vch-pay-amount");
    if (input && input.value) {
      aData.push({ name: input.value, id: input.dataset.ledgerId, amt: amt ? amt.value : "" });
    }
  });

  const pBody = document.getElementById("vch-particulars-body");
  const aBody = document.getElementById("vch-payment-accounts-body");
  pBody.innerHTML = "";
  aBody.innerHTML = "";

  if (aData.length > 0) {
    aData.forEach(d => addParticularRow(d.name, d.amt, false, d.id));
  } else {
    addParticularRow("", "", false);
  }

  if (pData.length > 0) {
    pData.forEach(d => addPaymentAccountRow(d.name, d.amt, false, d.id));
  } else {
    addPaymentAccountRow("", "", false);
  }

  calculateVoucherAllocation();
}

function setupVoucherEvents() {
  document.getElementById("vch-date").addEventListener("change", updateVoucherNumber);

  document.querySelectorAll(".vch-type-switch-btn").forEach(btn => {
    btn.onclick = () => {
      switchActiveVoucherType(btn.dataset.vtype);
    };
  });

  const btnSwap = document.getElementById("btn-swap-voucher-sections");
  if (btnSwap) {
    btnSwap.onclick = swapVoucherSections;
  }

  document.getElementById("btn-add-particular-row").addEventListener("click", () => {
    addParticularRow("", "", true);
  });

  document.getElementById("btn-quick-ledger-particular").addEventListener("click", () => {
    openModal();
  });

  document.getElementById("btn-add-payment-mode").addEventListener("click", () => {
    addPaymentAccountRow("", "", true);
  });

  document.getElementById("btn-quick-ledger").addEventListener("click", () => {
    openModal();
  });

  document.getElementById("btn-delete-voucher").addEventListener("click", () => {
    deleteVoucher();
  });

  document.getElementById("btn-save-voucher").addEventListener("click", () => {
    saveVoucher();
  });

  document.getElementById("btn-cancel-voucher").addEventListener("click", () => {
    switchScreen("screen-dashboard", "Financial Dashboard");
  });

  const totalAmtInput = document.getElementById("vch-total-amount-input");
  totalAmtInput.addEventListener("input", () => {
    const val = parseFloat(totalAmtInput.value) || 0;
    const partRows = document.querySelectorAll("#vch-particulars-body tr");
    if (partRows.length === 1) {
      const partAmt = partRows[0].querySelector(".vch-part-amount");
      if (partAmt && (!partAmt.value || partAmt.dataset.autoFilled === "true")) {
        partAmt.value = val > 0 ? val : "";
        partAmt.dataset.autoFilled = "true";
      }
    }
    const payRows = document.querySelectorAll("#vch-payment-accounts-body tr");
    if (payRows.length === 1) {
      const payAmt = payRows[0].querySelector(".vch-pay-amount");
      if (payAmt && (!payAmt.value || payAmt.dataset.autoFilled === "true")) {
        payAmt.value = val > 0 ? val : "";
        payAmt.dataset.autoFilled = "true";
      }
    }
    calculateVoucherAllocation();
  });
}

function getTableAmountsSum(selector) {
  let sum = 0;
  document.querySelectorAll(selector).forEach(inp => {
    sum += parseFloat(inp.value) || 0;
  });
  return Math.round(sum * 100) / 100;
}

function addParticularRow(partName = "", amt = "", autoFocus = true, ledgerId = null, curBal = null) {
  const tbody = document.getElementById("vch-particulars-body");
  const tr = document.createElement("tr");

  tr.innerHTML = `
    <td>
      <div class="custom-select-wrapper">
        <input type="text" class="table-input search-input vch-part-ledger-input" placeholder="Type Ledger name..." value="${htmlEscapeText(partName)}" autocomplete="off" />
        <div class="dropdown-list row-dropdown"></div>
      </div>
    </td>
    <td class="row-bal" style="font-family: var(--font-mono); color: var(--amt-warn); font-size: 12.5px; font-weight: 600;">₹ 0.00</td>
    <td>
      <input type="number" class="table-input text-right vch-part-amount" style="font-family: var(--font-mono); font-weight: 700;" value="${amt || ''}" placeholder="0.00" step="0.01" />
    </td>
    <td style="text-align: center;">
      <button type="button" class="btn-remove-row" title="Remove Particular">✕</button>
    </td>
  `;

  tbody.appendChild(tr);

  const input = tr.querySelector(".vch-part-ledger-input");
  const dropdown = tr.querySelector(".row-dropdown");
  const balTd = tr.querySelector(".row-bal");
  const amtInput = tr.querySelector(".vch-part-amount");
  const btnRemove = tr.querySelector(".btn-remove-row");

  if (ledgerId) {
    input.dataset.ledgerId = ledgerId;
    if (curBal !== null && curBal !== undefined) {
      balTd.textContent = `₹ ${Math.abs(curBal).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${curBal >= 0 ? 'Dr' : 'Cr'}`;
    }
  }

  setupAutocomplete(input, dropdown, () => {
    if (state.activeVoucherType === "Contra") {
      return state.ledgers.filter(l => l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand");
    }
    return state.ledgers.filter(l => {
      if (l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand") return false;
      const nm = (l.name || "").trim().toLowerCase();
      if (nm === "profit & loss a/c" || nm === "profit and loss a/c") return false;
      return true;
    });
  }, (ledger) => {
    input.value = ledger.name;
    input.dataset.ledgerId = ledger.id;
    balTd.textContent = `₹ ${ledger.abs_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${ledger.balance_type}`;
    dropdown.style.display = "none";

    const paySum = getTableAmountsSum("#vch-payment-accounts-body .vch-pay-amount");
    const partSum = getTableAmountsSum("#vch-particulars-body .vch-part-amount");
    if (!amtInput.value && paySum > partSum) {
      amtInput.value = (paySum - partSum).toFixed(2);
      amtInput.dataset.autoFilled = "true";
    }

    calculateVoucherAllocation();

    setTimeout(() => {
      amtInput.focus();
      amtInput.select();
    }, 50);
  });

  amtInput.addEventListener("input", () => {
    amtInput.dataset.autoFilled = "false";
    calculateVoucherAllocation();
  });

  amtInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === "Tab") {
      const allRows = tbody.querySelectorAll("tr");
      if (tr === allRows[allRows.length - 1] && e.key === "Enter") {
        e.preventDefault();
        const firstPayInput = document.querySelector("#vch-payment-accounts-body .vch-pay-account-input");
        if (firstPayInput && !firstPayInput.value) {
          firstPayInput.focus();
        } else {
          addParticularRow("", "", true);
        }
      }
    }
  });

  btnRemove.addEventListener("click", () => {
    const rows = tbody.querySelectorAll("tr");
    if (rows.length > 1) {
      tr.remove();
      calculateVoucherAllocation();
    } else {
      input.value = "";
      input.dataset.ledgerId = "";
      balTd.textContent = "₹ 0.00";
      amtInput.value = "";
      calculateVoucherAllocation();
    }
  });

  if (autoFocus) {
    setTimeout(() => input.focus(), 50);
  }
}

function addPaymentAccountRow(accName = "", amt = "", autoFocus = true, ledgerId = null, curBal = null) {
  const tbody = document.getElementById("vch-payment-accounts-body");
  const tr = document.createElement("tr");

  tr.innerHTML = `
    <td>
      <div class="custom-select-wrapper">
        <input type="text" class="table-input search-input vch-pay-account-input" placeholder="Type Bank or Cash..." value="${htmlEscapeText(accName)}" autocomplete="off" />
        <div class="dropdown-list row-dropdown"></div>
      </div>
    </td>
    <td class="row-bal" style="font-family: var(--font-mono); color: var(--amt-warn); font-size: 12.5px; font-weight: 600;">₹ 0.00</td>
    <td>
      <input type="number" class="table-input text-right vch-pay-amount" style="font-family: var(--font-mono); font-weight: 700;" value="${amt || ''}" placeholder="0.00" step="0.01" />
    </td>
    <td style="text-align: center;">
      <button type="button" class="btn-remove-row" title="Remove Account">✕</button>
    </td>
  `;

  tbody.appendChild(tr);

  const input = tr.querySelector(".vch-pay-account-input");
  const dropdown = tr.querySelector(".row-dropdown");
  const balTd = tr.querySelector(".row-bal");
  const amtInput = tr.querySelector(".vch-pay-amount");
  const btnRemove = tr.querySelector(".btn-remove-row");

  if (ledgerId) {
    input.dataset.ledgerId = ledgerId;
    if (curBal !== null && curBal !== undefined) {
      balTd.textContent = `₹ ${Math.abs(curBal).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${curBal >= 0 ? 'Dr' : 'Cr'}`;
    }
  }

  // Pre-fill remaining amount if row is added empty
  if (!amt) {
    const partSum = getTableAmountsSum("#vch-particulars-body .vch-part-amount");
    const paySum = getTableAmountsSum("#vch-payment-accounts-body .vch-pay-amount");
    const diff = Math.round((partSum - paySum) * 100) / 100;
    if (diff > 0) {
      amtInput.value = diff;
      amtInput.dataset.autoFilled = "true";
    }
  }

  setupAutocomplete(input, dropdown, () => {
    const isContra = state.activeVoucherType === "Contra";
    const isJournal = state.activeVoucherType === "Journal";
    if (isJournal) return state.ledgers;
    return state.ledgers.filter(l => {
      const isBankOrCash = l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand";
      if (!isBankOrCash) return false;
      return true;
    });
  }, (ledger) => {
    input.value = ledger.name;
    input.dataset.ledgerId = ledger.id;
    balTd.textContent = `₹ ${ledger.abs_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${ledger.balance_type}`;
    dropdown.style.display = "none";

    const partSum = getTableAmountsSum("#vch-particulars-body .vch-part-amount");
    const paySum = getTableAmountsSum("#vch-payment-accounts-body .vch-pay-amount");
    const diff = Math.round((partSum - paySum) * 100) / 100;
    if (!amtInput.value && diff > 0) {
      amtInput.value = diff;
      amtInput.dataset.autoFilled = "true";
    }

    calculateVoucherAllocation();

    setTimeout(() => {
      amtInput.focus();
      amtInput.select();
    }, 50);
  });

  amtInput.addEventListener("input", () => {
    amtInput.dataset.autoFilled = "false";
    calculateVoucherAllocation();
  });

  amtInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === "Tab") {
      const partSum = getTableAmountsSum("#vch-particulars-body .vch-part-amount");
      const paySum = getTableAmountsSum("#vch-payment-accounts-body .vch-pay-amount");
      const diff = Math.round((partSum - paySum) * 100) / 100;
      const allRows = tbody.querySelectorAll("tr");
      if (tr === allRows[allRows.length - 1] && diff > 0 && e.key === "Enter") {
        e.preventDefault();
        addPaymentAccountRow("", "", true);
      } else if (e.key === "Enter") {
        e.preventDefault();
        document.getElementById("vch-narration").focus();
      }
    }
  });

  btnRemove.addEventListener("click", () => {
    const rows = tbody.querySelectorAll("tr");
    if (rows.length > 1) {
      tr.remove();
      calculateVoucherAllocation();
    } else {
      input.value = "";
      input.dataset.ledgerId = "";
      balTd.textContent = "₹ 0.00";
      amtInput.value = "";
      calculateVoucherAllocation();
    }
  });

  if (autoFocus) {
    setTimeout(() => input.focus(), 50);
  }
}

function calculateVoucherAllocation() {
  const partSum = getTableAmountsSum("#vch-particulars-body .vch-part-amount");
  const paySum = getTableAmountsSum("#vch-payment-accounts-body .vch-pay-amount");

  const partTotalEl = document.getElementById("vch-particulars-total-display");
  if (partTotalEl) partTotalEl.textContent = `₹ ${partSum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

  const partBadge = document.getElementById("particulars-alloc-status");
  if (partBadge) partBadge.textContent = `Total Particulars: ₹ ${partSum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

  const payTotalEl = document.getElementById("vch-payment-total-display");
  if (payTotalEl) payTotalEl.textContent = `₹ ${paySum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

  const totalInput = document.getElementById("vch-total-amount-input");
  if (partSum > 0) {
    totalInput.value = partSum;
  } else if (paySum > 0 && !totalInput.value) {
    totalInput.value = paySum;
  }

  const statusBadge = document.getElementById("payment-alloc-status");
  const diff = Math.round(Math.abs(partSum - paySum) * 100) / 100;

  if (statusBadge) {
    if (partSum > 0 && paySum > 0 && diff < 0.01) {
      statusBadge.className = "alloc-badge success";
      statusBadge.textContent = `✓ Balanced: ₹ ${partSum.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
    } else if (partSum === 0 && paySum === 0) {
      statusBadge.className = "alloc-badge warning";
      statusBadge.textContent = "Enter Ledger Amounts";
    } else if (partSum > paySum) {
      statusBadge.className = "alloc-badge warning";
      statusBadge.textContent = `⚠️ Unallocated: ₹ ${diff.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
    } else {
      statusBadge.className = "alloc-badge danger";
      statusBadge.textContent = `⚠️ Accounts Excess: ₹ ${diff.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
    }
  }

  return { partSum, paySum, diff, isBalanced: partSum > 0 && diff < 0.01 };
}

async function saveVoucher() {
  const vtype = state.activeVoucherType;
  const dateStr = document.getElementById("vch-date").value;
  const narr = document.getElementById("vch-narration").value;

  const partRows = document.querySelectorAll("#vch-particulars-body tr");
  const particularList = [];
  partRows.forEach(tr => {
    const input = tr.querySelector(".vch-part-ledger-input");
    const amtInput = tr.querySelector(".vch-part-amount");
    const lid = parseInt(input.dataset.ledgerId, 10);
    const amt = parseFloat(amtInput.value) || 0;
    if (lid && amt > 0) {
      particularList.push({ ledger_id: lid, amount: amt, name: input.value });
    }
  });

  const payRows = document.querySelectorAll("#vch-payment-accounts-body tr");
  const paymentList = [];
  payRows.forEach(tr => {
    const input = tr.querySelector(".vch-pay-account-input");
    const amtInput = tr.querySelector(".vch-pay-amount");
    const lid = parseInt(input.dataset.ledgerId, 10);
    const amt = parseFloat(amtInput.value) || 0;
    if (lid && amt > 0) {
      paymentList.push({ ledger_id: lid, amount: amt, name: input.value });
    }
  });

  if (particularList.length === 0) {
    alert("Please select at least one Particular Ledger with an amount!");
    const firstInput = document.querySelector("#vch-particulars-body .vch-part-ledger-input");
    if (firstInput) firstInput.focus();
    return;
  }

  if (paymentList.length === 0) {
    alert("Please select at least one Payment / Bank / Cash Account with an amount!");
    const firstPayInput = document.querySelector("#vch-payment-accounts-body .vch-pay-account-input");
    if (firstPayInput) firstPayInput.focus();
    return;
  }

  const alloc = calculateVoucherAllocation();
  if (!alloc.isBalanced) {
    alert("Balance the debit and credit totals before saving. Difference: ₹" + alloc.diff.toFixed(2));
    return;
  }

  const entries = [];
  if (vtype === "Payment") {
    // Particulars = Dr (Expenses), Payment Accounts = Cr (Bank/Cash)
    particularList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Dr" }));
    paymentList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Cr" }));
  } else if (vtype === "Receipt") {
    // Payment Accounts = Dr (Received into Bank/Cash), Particulars = Cr (Income/Payer)
    paymentList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Dr" }));
    particularList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Cr" }));
  } else if (vtype === "Contra") {
    // Particulars = Dr (Destination Bank/Cash), Payment Accounts = Cr (Source Bank/Cash)
    particularList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Dr" }));
    paymentList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Cr" }));
  } else {
    // Journal
    particularList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Dr" }));
    paymentList.forEach(p => entries.push({ ledger_id: p.ledger_id, amount: p.amount, entry_type: "Cr" }));
  }

  const partyLid = paymentList.length > 0 ? paymentList[0].ledger_id : particularList[0].ledger_id;

  const vnum = document.getElementById("vch-number").textContent.trim();
  const payload = {
    voucher_type: vtype,
    voucher_number: vnum,
    date: dateStr,
    party_ledger_id: partyLid,
    narration: narr,
    entries: entries,
  };

  const isEditing = Boolean(state.editingVoucherId);
  const url = isEditing ? "/api/vouchers/update" : "/api/vouchers";
  if (isEditing) {
    payload.id = state.editingVoucherId;
  }

  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await res.json();
    if (result.success) {
      if (isEditing) {
        alert("Voucher Altered / Updated Successfully!");
        await loadInitialData();
        openDayBookScreen();
      } else {
        alert(`Voucher Saved Successfully! Voucher No: ${result.voucher_number}`);
        await loadInitialData();
        openVoucherScreen(vtype);
      }
    } else {
      alert(`Error saving voucher: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to save voucher: ${err.message}`);
  }
}

async function deleteVoucher() {
  if (!state.editingVoucherId) return;
  const vnum = document.getElementById("vch-number").textContent;
  const vtype = state.activeVoucherType;

  const confirmed = confirm(`Are you sure you want to DELETE ${vtype} Voucher No. ${vnum}?\n\nThis will remove the transaction from your accounts.`);
  if (!confirmed) return;

  try {
    const res = await fetch("/api/vouchers/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: state.editingVoucherId }),
    });
    const result = await res.json();
    if (result.success) {
      alert(`${vtype} Voucher No. ${vnum} DELETED successfully!`);
      await loadInitialData();
      openDayBookScreen();
    } else {
      alert("Error deleting voucher: " + result.error);
    }
  } catch (err) {
    alert("Failed to delete voucher: " + err.message);
  }
}

// --- Screen 3: Enhanced Bulk Multi-Mode Transaction Grid ---

function openBulkScreen() {
  switchScreen("screen-bulk", "Bulk Multi-Mode Grid");

  // Populate quick-mode select with Bank Accounts & Cash
  const quickSelect = document.getElementById("bulk-quick-mode-select");
  quickSelect.innerHTML = `<option value="">-- Apply to All Rows --</option>`;
  const bankAndCash = state.ledgers.filter(l => l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand");
  bankAndCash.forEach(l => {
    const opt = document.createElement("option");
    opt.value = l.id;
    opt.textContent = `${l.name} (${l.group_name === 'Bank Accounts' ? 'Bank' : 'Cash'})`;
    quickSelect.appendChild(opt);
  });

  const tbody = document.getElementById("bulk-grid-body");
  tbody.innerHTML = "";
  for (let i = 1; i <= state.bulkRows; i++) {
    addBulkGridRow("Payment");
  }
  calculateBulkTotal();

  setTimeout(() => {
    const firstInput = document.querySelector("#bulk-grid-body .bulk-particulars-input");
    if (firstInput) firstInput.focus();
  }, 100);
}

function setupBulkEvents() {
  const quickSelect = document.getElementById("bulk-quick-mode-select");
  quickSelect.addEventListener("change", () => {
    const chosenVal = quickSelect.value;
    if (chosenVal) {
      document.querySelectorAll("#bulk-grid-body .bulk-payment-select").forEach(sel => {
        sel.value = chosenVal;
      });
    }
  });

  document.getElementById("btn-bulk-add-row").addEventListener("click", () => {
    addBulkGridRow();
  });

  document.getElementById("btn-bulk-quick-ledger").addEventListener("click", () => {
    openModal();
  });

  const csvFileInput = document.getElementById("bulk-csv-file-input");
  const btnLoadCsv = document.getElementById("btn-bulk-load-csv");
  const btnLoadCsvBottom = document.getElementById("btn-bulk-load-csv-bottom");

  if (btnLoadCsv && csvFileInput) {
    btnLoadCsv.addEventListener("click", () => csvFileInput.click());
  }
  if (btnLoadCsvBottom && csvFileInput) {
    btnLoadCsvBottom.addEventListener("click", () => csvFileInput.click());
  }
  if (csvFileInput) {
    csvFileInput.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (file) {
        loadCSVIntoBulkGrid(file);
        csvFileInput.value = "";
      }
    });
  }

  document.getElementById("btn-save-bulk").addEventListener("click", saveBulkEntries);
  document.getElementById("btn-cancel-bulk").addEventListener("click", () => {
    switchScreen("screen-dashboard", "Financial Dashboard");
  });
}

function loadCSVIntoBulkGrid(file) {
  const reader = new FileReader();
  reader.onload = (e) => {
    const text = e.target.result;
    if (!text || !text.trim()) {
      alert("Selected CSV file is empty!");
      return;
    }

    function parseCSV(content) {
      const cleaned = content.replace(/^\uFEFF/, "");
      const parsedRows = [];
      let row = [];
      let cur = "";
      let inQuotes = false;

      for (let i = 0; i < cleaned.length; i++) {
        const c = cleaned[i];
        const next = cleaned[i + 1];

        if (c === '"') {
          if (inQuotes && next === '"') {
            cur += '"';
            i++;
          } else {
            inQuotes = !inQuotes;
          }
        } else if (c === "," && !inQuotes) {
          row.push(cur.trim());
          cur = "";
        } else if ((c === "\r" || c === "\n") && !inQuotes) {
          if (c === "\r" && next === "\n") i++;
          row.push(cur.trim());
          cur = "";
          if (row.some(cell => cell.length > 0)) {
            parsedRows.push(row);
          }
          row = [];
        } else if (c === "\r" || c === "\n") {
          if (c === "\r" && next === "\n") i++;
          cur += " ";
        } else {
          cur += c;
        }
      }

      row.push(cur.trim());
      if (row.some(cell => cell.length > 0)) {
        parsedRows.push(row);
      }

      return parsedRows;
    }

    const rows = parseCSV(text);
    if (rows.length === 0) return;

    const header = rows[0];
    let dateIdx = -1;
    let narrIdx = -1;
    let drIdx = -1;
    let crIdx = -1;
    let amtIdx = -1;
    let typeIdx = -1;
    let ledgerIdx = -1;
    let accountIdx = -1;
    let mobileIdIdx = -1;
    let revisionIdx = -1;
    let previousIdx = -1;

    header.forEach((col, idx) => {
      const c = col.toLowerCase().replace(/[^a-z0-9]/g, "");
      if (c === "entryid") mobileIdIdx = idx;
      else if (c === "revision") revisionIdx = idx;
      else if (c === "previousentry") previousIdx = idx;
      else if (c.includes("date") || c.includes("txndate") || c.includes("valuedate")) dateIdx = idx;
      else if (c.includes("narration") || c.includes("description") || c.includes("remark") || c.includes("detail") || c.includes("particular")) narrIdx = idx;
      else if ((c.includes("debit") || c.includes("withdrawal") || c.includes("dr") || c.includes("paid")) && !c.includes("running") && !c.includes("balance")) drIdx = idx;
      else if ((c.includes("credit") || c.includes("deposit") || c.includes("cr") || c.includes("rcvd") || c.includes("received")) && !c.includes("running") && !c.includes("balance")) crIdx = idx;
      else if (c.includes("amount") || c.includes("total")) amtIdx = idx;
      else if (c === "type" || c.includes("vouchertype") || c.includes("drcr")) typeIdx = idx;
      else if (c === "account" || c === "mode" || c === "paymentmode" || c === "bankcash") accountIdx = idx;
      else if (c.includes("ledger") || c.includes("account")) ledgerIdx = idx;
    });

    let startRow = 1;
    if (dateIdx === -1 && drIdx === -1 && crIdx === -1 && amtIdx === -1) {
      dateIdx = 0;
      narrIdx = 1;
      amtIdx = 2;
      startRow = 0;
    } else if (dateIdx === -1) {
      dateIdx = 0;
    }

    function parseDateToISO(raw) {
      const parts = raw.trim().match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$/);
      const dayFirst = raw.trim().match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
      const fields = parts ? parts.slice(1) : dayFirst ? dayFirst.slice(1).reverse() : null;
      if (!fields || fields[0] === "0000") return null;
      const iso = [fields[0], fields[1].padStart(2, "0"), fields[2].padStart(2, "0")].join("-");
      const date = new Date(iso + "T00:00:00Z");
      return Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== iso ? null : iso;
    }

    function suggestLedgerFromNarration(narr) {
      if (!narr || !state.ledgers) return { name: "", id: null };
      const nLower = narr.toLowerCase();

      // 1. Exact or substring match of ledger name in narration
      const sorted = [...state.ledgers].sort((a, b) => b.name.length - a.name.length);
      for (const l of sorted) {
        if (["cash", "unknown"].includes(l.name.toLowerCase())) continue;
        const lNameLower = l.name.toLowerCase();
        if (nLower.includes(lNameLower)) {
          return { name: l.name, id: l.id };
        }
      }

      // 2. Smart banking narration patterns (Post Office / Bank Statements)
      // MIS / TD Interest
      if (nLower.includes("mis") || nLower.includes("tdips") || (nLower.includes("interest") && (nLower.includes("td") || nLower.includes("post") || nLower.includes("dep")))) {
        const found = state.ledgers.find(l => l.name.toLowerCase().includes("mis") || l.name.toLowerCase().includes("interest"));
        if (found) return { name: found.name, id: found.id };
      }

      // RD / Recurring Deposit
      if (nLower.includes("rd") || nLower.includes("recurring")) {
        const found = state.ledgers.find(l => l.name.toLowerCase().startsWith("rd") || l.name.toLowerCase().includes("recurring"));
        if (found) return { name: found.name, id: found.id };
      }

      // LIC / Insurance
      if (nLower.includes("lic") || nLower.includes("insurance") || nLower.includes("bhima") || nLower.includes("shanthi") || nLower.includes("umang")) {
        const found = state.ledgers.find(l => l.name.toLowerCase().includes("lic") || l.name.toLowerCase().includes("insurance"));
        if (found) return { name: found.name, id: found.id };
      }

      // SGB / Gold Bonds
      if (nLower.includes("sgb") || nLower.includes("gold bond")) {
        const found = state.ledgers.find(l => l.name.toLowerCase().includes("gold"));
        if (found) return { name: found.name, id: found.id };
      }

      // APY (Atal Pension Yojana)
      if (nLower.includes("apy") || nLower.includes("atal")) {
        const found = state.ledgers.find(l => l.name.toLowerCase().includes("apy"));
        if (found) return { name: found.name, id: found.id };
      }

      return { name: "", id: null };
    }

    const records = rows.slice(startRow);
    const hasMobileMetadata = mobileIdIdx !== -1 || revisionIdx !== -1;
    if (hasMobileMetadata && records.some(row => !row[mobileIdIdx] || !/^[1-9]\d*$/.test(row[revisionIdx] || ""))) {
      alert("The mobile CSV has a missing entry ID or revision. Export the entries again from the mobile app.");
      return;
    }
    const dates = records.map(row => parseDateToISO(row[dateIdx] || ""));
    const invalidDates = dates.flatMap((date, i) => date ? [] : [startRow + i + 1]);
    if (invalidDates.length) {
      alert("Invalid or missing date in CSV record(s) " + invalidDates.join(", ") +
        ". Correct the file using YYYY-MM-DD or DD/MM/YYYY and import it again.");
      return;
    }
    if (!records.length) {
      alert("The selected CSV has no transactions.");
      return;
    }

    const quickModeVal = document.getElementById("bulk-quick-mode-select").value;

    const tbody = document.getElementById("bulk-grid-body");
    tbody.innerHTML = "";

    let loadedCount = 0;
    for (let i = startRow; i < rows.length; i++) {
      const row = rows[i];
      if (row.length === 0 || !row.some(c => c)) continue;

      const rawNarr = narrIdx !== -1 && narrIdx < row.length ? row[narrIdx] : "";

      let drAmt = "";
      let crAmt = "";
      let vtype = "Payment";

      if (drIdx !== -1 && crIdx !== -1) {
        const rawDr = drIdx < row.length ? Math.abs(parseFloat(row[drIdx].replace(/[^0-9.-]/g, "")) || 0) : 0;
        const rawCr = crIdx < row.length ? Math.abs(parseFloat(row[crIdx].replace(/[^0-9.-]/g, "")) || 0) : 0;
        if (rawDr > 0) {
          drAmt = rawDr;
          crAmt = "";
          vtype = "Payment";
        } else if (rawCr > 0) {
          drAmt = "";
          crAmt = rawCr;
          vtype = "Receipt";
        }
      } else if (drIdx !== -1) {
        const rawDr = Math.abs(parseFloat(row[drIdx].replace(/[^0-9.-]/g, "")) || 0);
        if (rawDr > 0) { drAmt = rawDr; vtype = "Payment"; }
      } else if (crIdx !== -1) {
        const rawCr = Math.abs(parseFloat(row[crIdx].replace(/[^0-9.-]/g, "")) || 0);
        if (rawCr > 0) { crAmt = rawCr; vtype = "Receipt"; }
      } else if (amtIdx !== -1 && amtIdx < row.length) {
        const rawAmt = parseFloat(row[amtIdx].replace(/[^0-9.-]/g, "")) || 0;
        let isCr = false;
        if (typeIdx !== -1 && typeIdx < row.length) {
          const tStr = row[typeIdx].toLowerCase();
          if (tStr.includes("cr") || tStr.includes("receipt") || tStr.includes("credit")) isCr = true;
        }
        if (rawAmt < 0) {
          drAmt = Math.abs(rawAmt);
          vtype = "Payment";
        } else if (isCr) {
          crAmt = rawAmt;
          vtype = "Receipt";
        } else {
          drAmt = rawAmt;
          vtype = "Payment";
        }
      }

      if (typeIdx !== -1 && typeIdx < row.length && row[typeIdx]) {
        const tStr = row[typeIdx].trim().toLowerCase();
        if (tStr.includes("contra") || tStr.includes("transfer")) vtype = "Contra";
        else if (tStr.includes("receipt")) vtype = "Receipt";
        else if (tStr.includes("payment")) vtype = "Payment";
      }

      const rowDate = dates[i - startRow];
      const narration = rawNarr;

      let matchedLedger = { name: "", id: null };
      if (ledgerIdx !== -1 && ledgerIdx < row.length && row[ledgerIdx]) {
        const found = state.ledgers.find(l => l.name.toLowerCase() === row[ledgerIdx].trim().toLowerCase());
        if (found) matchedLedger = { name: found.name, id: found.id };
        else matchedLedger = { name: row[ledgerIdx].trim(), id: null };
      } else {
        matchedLedger = suggestLedgerFromNarration(narration);
      }

      let rowAccountId = quickModeVal;
      if (accountIdx !== -1 && accountIdx < row.length && row[accountIdx]) {
        const acctName = row[accountIdx].trim().toLowerCase();
        const acctMatch = state.ledgers.find(
          l => (l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand") && l.name.toLowerCase() === acctName
        );
        if (acctMatch) rowAccountId = String(acctMatch.id);
      }

      const mobileImport = hasMobileMetadata ? {
        mobile_entry_id: row[mobileIdIdx],
        mobile_revision: row[revisionIdx],
        previous_entry: row[previousIdx] || ""
      } : null;
      addBulkGridRow(vtype, matchedLedger.name, drAmt, crAmt, rowAccountId, narration, matchedLedger.id, rowDate,
        mobileImport);
      loadedCount++;
    }

    calculateBulkTotal();

    alert(`✓ Successfully loaded ${loadedCount} entries from CSV!\n\nWithdrawals are in Debit (Dr) and Deposits in Credit (Cr). You can now select Ledgers via autocomplete dropdowns and click "Save All Entries (Ctrl+A)".`);

    setTimeout(() => {
      const firstInput = document.querySelector("#bulk-grid-body .bulk-particulars-input");
      if (firstInput) firstInput.focus();
    }, 100);
  };

  reader.readAsText(file, "UTF-8");
}

function addBulkGridRow(defaultType = "Payment", particularsName = "", drAmt = "", crAmt = "", paymentLedgerId = "", narration = "", particularsLedgerId = null, rowDate = "", mobileImport = null) {
  const tbody = document.getElementById("bulk-grid-body");
  const rowCount = tbody.querySelectorAll("tr").length + 1;
  const tr = document.createElement("tr");
  tr.mobileImport = mobileImport;

  const bankAndCash = state.ledgers.filter(l => l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand");
  let paymentOptionsHtml = `<option value="">Select Mode...</option>`;
  bankAndCash.forEach(l => {
    const selected = (paymentLedgerId && l.id === parseInt(paymentLedgerId, 10)) || (!paymentLedgerId && l.name === "Cash") ? "selected" : "";
    paymentOptionsHtml += `<option value="${l.id}" ${selected}>${htmlEscapeText(l.name)}</option>`;
  });

  const defaultDateVal = rowDate || document.getElementById("bulk-date").value || new Date().toISOString().split("T")[0];

  tr.innerHTML = `
    <td style="color: var(--text-muted); text-align: center; font-weight: 600;">${rowCount}</td>
    <td>
      <input type="date" class="table-input bulk-row-date" value="${defaultDateVal}" style="padding: 4px 6px; font-size: 12px; font-family: var(--font-mono);" />
    </td>
    <td>
      <select class="table-input bulk-type-select">
        <option value="Payment" ${defaultType === 'Payment' ? 'selected' : ''}>💸 Payment</option>
        <option value="Receipt" ${defaultType === 'Receipt' ? 'selected' : ''}>💰 Receipt</option>
        <option value="Contra" ${defaultType === 'Contra' ? 'selected' : ''}>🔄 Contra</option>
      </select>
    </td>
    <td>
      <div class="custom-select-wrapper">
        <input type="text" class="table-input search-input bulk-particulars-input" placeholder="Type expense or ledger..." value="${htmlEscapeText(particularsName)}" autocomplete="off" />
        <div class="dropdown-list row-dropdown"></div>
      </div>
    </td>
    <td>
      <input type="number" class="table-input text-right bulk-amount-dr" style="font-family: var(--font-mono); font-weight: 700; color: var(--amt-neg);" placeholder="0.00" step="0.01" value="${drAmt || ''}" />
    </td>
    <td>
      <input type="number" class="table-input text-right bulk-amount-cr" style="font-family: var(--font-mono); font-weight: 700; color: var(--amt-pos);" placeholder="0.00" step="0.01" value="${crAmt || ''}" />
    </td>
    <td>
      <select class="table-input bulk-payment-select">
        ${paymentOptionsHtml}
      </select>
    </td>
    <td>
      <input type="text" class="table-input bulk-narr" style="width: 100%;" placeholder="Narration..." value="${htmlEscapeText(narration || '')}" />
    </td>
    <td style="text-align: center;">
      <button type="button" class="btn-remove-row" title="Delete Row">✕</button>
    </td>
  `;

  tbody.appendChild(tr);

  const typeSelect = tr.querySelector(".bulk-type-select");
  const partInput = tr.querySelector(".bulk-particulars-input");
  const dropdown = tr.querySelector(".row-dropdown");
  const drInput = tr.querySelector(".bulk-amount-dr");
  const crInput = tr.querySelector(".bulk-amount-cr");
  const paySelect = tr.querySelector(".bulk-payment-select");
  const narrInput = tr.querySelector(".bulk-narr");
  const btnRemove = tr.querySelector(".btn-remove-row");

  if (particularsLedgerId) {
    partInput.dataset.ledgerId = particularsLedgerId;
  }

  // Auto-resolve typed ledger name on blur or change without requiring manual dropdown click
  const resolveLedgerInput = () => {
    const val = partInput.value.trim();
    if (!val || !state.ledgers) return;
    const valClean = val.toLowerCase().replace(/[^a-z0-9]/g, "");
    const match = state.ledgers.find(l => l.name.toLowerCase() === val.toLowerCase()) ||
                  state.ledgers.find(l => l.name.toLowerCase().replace(/[^a-z0-9]/g, "") === valClean) ||
                  state.ledgers.find(l => l.name.toLowerCase().includes(val.toLowerCase()) || val.toLowerCase().includes(l.name.toLowerCase()));
    if (match) {
      partInput.dataset.ledgerId = match.id;
      partInput.value = match.name;
      partInput.style.borderColor = "";
      partInput.style.backgroundColor = "";
    }
  };

  partInput.addEventListener("blur", resolveLedgerInput);
  partInput.addEventListener("change", resolveLedgerInput);

  drInput.addEventListener("input", () => {
    const v = parseFloat(drInput.value) || 0;
    if (v > 0) {
      crInput.value = "";
      if (typeSelect.value !== "Contra") {
        typeSelect.value = "Payment";
        partInput.placeholder = "Type expense name...";
      }
    }
    calculateBulkTotal();
  });

  crInput.addEventListener("input", () => {
    const v = parseFloat(crInput.value) || 0;
    if (v > 0) {
      drInput.value = "";
      if (typeSelect.value !== "Contra") {
        typeSelect.value = "Receipt";
        partInput.placeholder = "Type income source...";
      }
    }
    calculateBulkTotal();
  });

  typeSelect.addEventListener("change", () => {
    const t = typeSelect.value;
    if (t === "Payment") {
      partInput.placeholder = "Type expense name...";
      if (!drInput.value && crInput.value) {
        drInput.value = crInput.value;
        crInput.value = "";
      }
    } else if (t === "Receipt") {
      partInput.placeholder = "Type income source...";
      if (!crInput.value && drInput.value) {
        crInput.value = drInput.value;
        drInput.value = "";
      }
    } else if (t === "Contra") {
      partInput.placeholder = "Destination Bank/Cash...";
    }
    calculateBulkTotal();
  });

  setupAutocomplete(partInput, dropdown, () => {
    const t = typeSelect.value;
    if (t === "Contra") {
      return state.ledgers.filter(l => l.group_name === "Bank Accounts" || l.group_name === "Cash-in-hand");
    }
    return state.ledgers;
  }, (ledger) => {
    partInput.value = ledger.name;
    partInput.dataset.ledgerId = ledger.id;
    dropdown.style.display = "none";
    setTimeout(() => {
      if (typeSelect.value === "Receipt") {
        crInput.focus();
        crInput.select();
      } else {
        drInput.focus();
        drInput.select();
      }
    }, 50);
  });

  drInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === "Tab") {
      if (e.key === "Enter") {
        e.preventDefault();
        if (!drInput.value && !crInput.value) {
          crInput.focus();
        } else {
          paySelect.focus();
        }
      }
    }
  });

  crInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      paySelect.focus();
    }
  });

  paySelect.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      narrInput.focus();
    }
  });

  narrInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const allRows = tbody.querySelectorAll("tr");
      if (tr === allRows[allRows.length - 1]) {
        addBulkGridRow();
        setTimeout(() => {
          const newRows = tbody.querySelectorAll("tr");
          const nextInput = newRows[newRows.length - 1].querySelector(".bulk-particulars-input");
          if (nextInput) nextInput.focus();
        }, 50);
      } else {
        const nextInput = tr.nextElementSibling.querySelector(".bulk-particulars-input");
        if (nextInput) nextInput.focus();
      }
    }
  });

  btnRemove.addEventListener("click", () => {
    const allRows = tbody.querySelectorAll("tr");
    if (allRows.length > 1) {
      tr.remove();
      tbody.querySelectorAll("tr").forEach((r, idx) => {
        r.querySelector("td:first-child").textContent = idx + 1;
      });
      calculateBulkTotal();
    } else {
      partInput.value = "";
      partInput.dataset.ledgerId = "";
      drInput.value = "";
      crInput.value = "";
      narrInput.value = "";
      tr.mobileImport = null;
      calculateBulkTotal();
    }
  });
}

function calculateBulkTotal() {
  let totalDr = 0;
  let totalCr = 0;
  document.querySelectorAll("#bulk-grid-body .bulk-amount-dr").forEach(inp => {
    totalDr += parseFloat(inp.value) || 0;
  });
  document.querySelectorAll("#bulk-grid-body .bulk-amount-cr").forEach(inp => {
    totalCr += parseFloat(inp.value) || 0;
  });

  totalDr = Math.round(totalDr * 100) / 100;
  totalCr = Math.round(totalCr * 100) / 100;

  const elDr = document.getElementById("bulk-total-dr");
  if (elDr) elDr.textContent = `₹ ${totalDr.toLocaleString("en-IN", { minimumFractionDigits: 2 })} Dr`;

  const elCr = document.getElementById("bulk-total-cr");
  if (elCr) elCr.textContent = `₹ ${totalCr.toLocaleString("en-IN", { minimumFractionDigits: 2 })} Cr`;

  const netEl = document.getElementById("bulk-net-display");
  if (netEl) {
    const net = Math.round((totalCr - totalDr) * 100) / 100;
    if (totalDr > 0 || totalCr > 0) {
      const flowLabel = net >= 0 ? "Net Inflow" : "Net Outflow";
      netEl.textContent = `Net: ₹ ${Math.abs(net).toLocaleString("en-IN", { minimumFractionDigits: 2 })} (${flowLabel})`;
    } else {
      netEl.textContent = "";
    }
  }

  return { totalDr, totalCr };
}

async function saveBulkEntries() {
  const fallbackDate = document.getElementById("bulk-date").value || new Date().toISOString().split("T")[0];
  const rows = document.querySelectorAll("#bulk-grid-body tr");
  const items = [];
  const validTrs = [];
  const invalidRows = [];

  rows.forEach((tr, idx) => {
    const rowDateInput = tr.querySelector(".bulk-row-date");
    const itemDate = (rowDateInput ? rowDateInput.value : "") || fallbackDate;
    const type = tr.querySelector(".bulk-type-select").value;
    const partInput = tr.querySelector(".bulk-particulars-input");
    const drInput = tr.querySelector(".bulk-amount-dr");
    const crInput = tr.querySelector(".bulk-amount-cr");
    const paySelect = tr.querySelector(".bulk-payment-select");
    const narrInput = tr.querySelector(".bulk-narr");

    const drAmt = parseFloat(drInput.value) || 0;
    const crAmt = parseFloat(crInput.value) || 0;
    const amt = drAmt > 0 ? drAmt : (crAmt > 0 ? crAmt : 0);
    const payId = parseInt(paySelect.value, 10);
    const narr = narrInput.value.trim();

    // Auto-resolve partId from typed name if dataset.ledgerId is missing
    let partId = parseInt(partInput.dataset.ledgerId, 10);
    const typedName = (partInput.value || "").trim();
    if (!partId && typedName && state.ledgers) {
      const cleanTyped = typedName.toLowerCase().replace(/[^a-z0-9]/g, "");
      const match = state.ledgers.find(l => l.name.toLowerCase() === typedName.toLowerCase()) ||
                    state.ledgers.find(l => l.name.toLowerCase().replace(/[^a-z0-9]/g, "") === cleanTyped) ||
                    state.ledgers.find(l => l.name.toLowerCase().includes(typedName.toLowerCase()) || typedName.toLowerCase().includes(l.name.toLowerCase()));
      if (match) {
        partId = match.id;
        partInput.dataset.ledgerId = match.id;
        partInput.value = match.name;
        partInput.style.borderColor = "";
        partInput.style.backgroundColor = "";
      }
    }

    // Check if row has active data (amount or particulars typed)
    if (amt > 0 || typedName) {
      if (!partId || amt <= 0 || !payId) {
        // Missing required fields
        const missing = [];
        if (!partId) {
          missing.push("Particulars/Ledger");
          partInput.style.borderColor = "#ef4444";
          partInput.style.backgroundColor = "rgba(239, 68, 68, 0.08)";
        } else {
          partInput.style.borderColor = "";
          partInput.style.backgroundColor = "";
        }
        if (!payId) {
          missing.push("Bank/Cash Account");
          paySelect.style.borderColor = "#ef4444";
        } else {
          paySelect.style.borderColor = "";
        }
        if (amt <= 0) {
          missing.push("Amount");
        }
        invalidRows.push({ rowNum: idx + 1, tr, missing: missing.join(", ") });
      } else {
        // Valid row
        partInput.style.borderColor = "";
        partInput.style.backgroundColor = "";
        paySelect.style.borderColor = "";

        if (type === "Contra" && partId === payId) {
          alert(`Row #${idx + 1}: In Contra transfer, Destination and Source cannot be the same account!`);
          return;
        }

        let finalType = type;
        if (type !== "Contra") {
          if (drAmt > 0) finalType = "Payment";
          else if (crAmt > 0) finalType = "Receipt";
        }

        items.push({
          date: itemDate,
          voucher_type: finalType,
          particulars_ledger_id: partId,
          payment_ledger_id: payId,
          amount: amt,
          narration: narr,
          ...tr.mobileImport,
        });
        validTrs.push(tr);
      }
    }
  });

  // Handle incomplete rows
  if (invalidRows.length > 0) {
    if (items.length === 0) {
      alert(`⚠️ Cannot save!

Found ${invalidRows.length} rows with amounts that are missing a valid Ledger account (highlighted in red).

Please select or type the Ledger name for these rows before saving.`);
      const firstInvalid = invalidRows[0].tr.querySelector(".bulk-particulars-input");
      if (firstInvalid) firstInvalid.focus();
      return;
    }

    const rowSamples = invalidRows.slice(0, 5).map(r => `Row #${r.rowNum} (${r.missing})`).join("\n");
    const proceed = confirm(`⚠️ Incomplete Rows Notice:\n\nOut of ${items.length + invalidRows.length} total rows:\n- ${items.length} rows are ready to save.\n- ${invalidRows.length} rows are missing a Ledger account (highlighted in red):\n${rowSamples}${invalidRows.length > 5 ? '\n...' : ''}\n\nClick OK to save the ${items.length} valid rows and KEEP the remaining ${invalidRows.length} rows in the grid to finish editing.\nClick Cancel to go back and select ledgers for all rows.`);
    if (!proceed) return;
  }

  if (items.length === 0) {
    alert("Please fill in at least one valid entry with Particulars, Amount, and Account!");
    return;
  }

  const saveBtn = document.getElementById("btn-save-bulk");
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";
  }

  try {
    const res = await fetch("/api/vouchers/bulk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        date: fallbackDate,
        items: items,
      }),
    });
    const result = await res.json();
    if (result.success) {
      // Remove ONLY the saved rows from grid, KEEP the remaining invalid rows
      validTrs.forEach(tr => tr.remove());

      const summary = "Created " + result.created_count + ", updated " + result.updated_count +
        ", skipped " + result.skipped_count + ".";
      const remainingRows = document.querySelectorAll("#bulk-grid-body tr");
      if (remainingRows.length > 0) {
        // Renumber remaining rows
        remainingRows.forEach((tr, i) => {
          const snoTd = tr.querySelector("td:first-child");
          if (snoTd) snoTd.textContent = i + 1;
        });
        calculateBulkTotal();
        alert(summary + "\n\n" + remainingRows.length + " incomplete rows are still in the grid.");
        const firstInvalid = document.querySelector("#bulk-grid-body .bulk-particulars-input[style*='ef4444']");
        if (firstInvalid) firstInvalid.focus();
      } else {
        alert(summary);
        openBulkScreen();
      }

      await loadInitialData();
    } else {
      alert(`Error: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to save bulk entries: ${err.message}`);
  } finally {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save All Entries";
    }
  }
}

// --- Screen 4: Day Book ---

async function openDayBookScreen() {
  switchScreen("screen-daybook", "Day Book");
  await loadDayBook();

  const dateInput = document.getElementById("daybook-date");
  dateInput.onchange = () => loadDayBook();

  const prevBtn = document.getElementById("btn-prev-day");
  if (prevBtn) {
    prevBtn.onclick = () => {
      changeDayBookDate(-1);
    };
  }

  const nextBtn = document.getElementById("btn-next-day");
  if (nextBtn) {
    nextBtn.onclick = () => {
      changeDayBookDate(1);
    };
  }

  const sortBtn = document.getElementById("btn-daybook-sort-order");
  if (sortBtn) {
    sortBtn.onclick = () => {
      state.daybookSortOrder = state.daybookSortOrder === "asc" ? "desc" : "asc";
      renderDayBookTransactions();
    };
  }

  document.getElementById("daybook-search").oninput = (e) => {
    filterTableRows("#daybook-body tr", e.target.value);
  };
}

function changeDayBookDate(offset) {
  const dateInput = document.getElementById("daybook-date");
  const cur = new Date(dateInput.value || new Date());
  cur.setDate(cur.getDate() + offset);
  dateInput.value = cur.toISOString().split("T")[0];
  loadDayBook();
}

async function executeBulkDeleteVouchers(ids, onSuccess) {
  const uniqueIds = [...new Set(ids.map(id => parseInt(id, 10)).filter(id => id > 0))];
  if (uniqueIds.length === 0) return;

  const confirmed = confirm(
    `Are you sure you want to permanently delete ${uniqueIds.length} selected voucher(s)?\n\nThis action cannot be undone. (Tip: Take a Backup first if unsure.)`
  );
  if (!confirmed) return;

  try {
    const res = await fetch("/api/vouchers/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids: uniqueIds })
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      throw new Error(data.error || "Bulk delete failed");
    }
    alert(`✓ Successfully deleted ${data.deleted_count} voucher(s)!`);
    if (typeof onSuccess === "function") await onSuccess();
  } catch (err) {
    alert(`Bulk delete error: ${err.message}`);
  }
}

function updateDaybookBulkDeleteUI() {
  const checked = Array.from(document.querySelectorAll("#daybook-body .daybook-row-cb:checked"));
  const all = Array.from(document.querySelectorAll("#daybook-body .daybook-row-cb"));
  const btn = document.getElementById("btn-daybook-bulk-delete");
  const selectAll = document.getElementById("daybook-select-all");

  if (btn) {
    if (checked.length > 0) {
      btn.style.display = "inline-flex";
      btn.textContent = `🗑 Delete Selected (${checked.length})`;
    } else {
      btn.style.display = "none";
      btn.textContent = "🗑 Delete Selected (0)";
    }
  }
  if (selectAll) {
    selectAll.checked = all.length > 0 && checked.length === all.length;
    selectAll.indeterminate = checked.length > 0 && checked.length < all.length;
  }
}

function updateStmtBulkDeleteUI() {
  const checked = Array.from(document.querySelectorAll("#stmt-body .stmt-row-cb:checked"));
  const all = Array.from(document.querySelectorAll("#stmt-body .stmt-row-cb"));
  const btn = document.getElementById("btn-stmt-bulk-delete");
  const xmlBtn = document.getElementById("btn-stmt-export-tally-xml");
  const selectAll = document.getElementById("stmt-select-all");

  const inDetailed = state.statementViewMode === "detailed";
  if (btn) {
    if (inDetailed && checked.length > 0) {
      btn.style.display = "inline-flex";
      btn.textContent = `🗑 Delete Selected (${checked.length})`;
    } else {
      btn.style.display = "none";
      btn.textContent = "🗑 Delete Selected (0)";
    }
  }
  if (xmlBtn) {
    if (inDetailed && all.length > 0) {
      xmlBtn.style.display = "inline-flex";
      xmlBtn.textContent = checked.length > 0 ? `📤 Tally XML (${checked.length})` : "📤 Tally XML";
    } else {
      xmlBtn.style.display = "none";
      xmlBtn.textContent = "📤 Tally XML";
    }
  }
  if (selectAll) {
    selectAll.checked = all.length > 0 && checked.length === all.length;
    selectAll.indeterminate = checked.length > 0 && checked.length < all.length;
  }
}

function isTimestampVisible() {
  const saved = localStorage.getItem("esamsara_show_timestamps");
  return saved === null ? true : saved === "true";
}

function setTimestampVisible(val) {
  localStorage.setItem("esamsara_show_timestamps", String(Boolean(val)));
  const dbCb = document.getElementById("daybook-show-ts");
  const stCb = document.getElementById("stmt-show-ts");
  if (dbCb) dbCb.checked = Boolean(val);
  if (stCb) stCb.checked = Boolean(val);
  if (state.lastDaybookVouchers && state.lastDaybookVouchers.length > 0) {
    renderDayBookTransactions();
  }
  if (state.lastStatementData) {
    renderStatementTransactions();
  }
}

function formatEntryTimestamp(ts) {
  if (!ts || !isTimestampVisible()) return "";
  const iso = ts.includes("T") ? ts : ts.replace(" ", "T");
  const d = new Date(iso);
  if (isNaN(d.getTime())) return ts;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true
  });
}

async function openActivityLogsModal() {
  const modal = document.getElementById("modal-activity-logs");
  if (!modal) return;
  modal.classList.add("active");
  await loadActivityLogs();
}

async function loadActivityLogs() {
  const listEl = document.getElementById("activity-logs-list");
  const subEl = document.getElementById("logs-modal-subtitle");
  if (!listEl) return;
  listEl.innerHTML = `<div style="text-align: center; padding: 20px; color: var(--text-muted);">Loading logs...</div>`;
  try {
    const res = await fetch("/api/logs");
    const data = await res.json();
    state.cachedActivityLogs = data.logs || [];
    if (subEl) subEl.textContent = `${data.count || 0} log entries in ${data.file || "activity_logs.json"}`;
    renderActivityLogsList();
  } catch (err) {
    listEl.innerHTML = `<div style="color: var(--amt-neg); padding: 14px;">Error loading logs: ${htmlEscapeText(err.message)}</div>`;
  }
}

function renderActivityLogsList() {
  const listEl = document.getElementById("activity-logs-list");
  if (!listEl) return;
  const q = (document.getElementById("logs-search-input")?.value || "").trim().toLowerCase();
  const logs = (state.cachedActivityLogs || []).filter(item => {
    if (!q) return true;
    return (
      (item.action || "").toLowerCase().includes(q) ||
      (item.details || "").toLowerCase().includes(q) ||
      (item.timestamp || "").toLowerCase().includes(q)
    );
  });

  if (logs.length === 0) {
    listEl.innerHTML = `<div style="text-align: center; padding: 24px; color: var(--text-muted);">No activity logs recorded yet.</div>`;
    return;
  }

  listEl.innerHTML = logs.map(l => {
    const cat = l.category || "info";
    const badgeColor = cat === "delete" ? "var(--amt-neg)" : cat === "create" ? "var(--amt-pos)" : cat === "export" ? "#6366f1" : "var(--text-muted)";
    return `
      <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 8px 6px; border-bottom: 1px solid var(--border-subtle);">
        <div style="min-width: 0; flex: 1;">
          <span style="font-weight: 700; color: ${badgeColor}; font-size: 11.5px;">${htmlEscapeText(l.action || "")}</span>
          <div style="color: var(--text-main); margin-top: 2px; word-break: break-word;">${htmlEscapeText(l.details || "")}</div>
        </div>
        <div style="font-family: var(--font-mono); font-size: 11px; color: var(--text-muted); white-space: nowrap;">${htmlEscapeText(l.timestamp || "")}</div>
      </div>
    `;
  }).join("");
}

async function loadDayBook() {
  const dateStr = document.getElementById("daybook-date").value;
  const tbody = document.getElementById("daybook-body");
  tbody.innerHTML = "<tr><td colspan='6' style='text-align: center;'>Loading day transactions...</td></tr>";

  try {
    const res = await fetch(`/api/daybook?date=${dateStr}`);
    const data = await res.json();
    state.lastDaybookVouchers = data.vouchers || [];
    renderDayBookTransactions();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan='6' style='color: var(--amt-neg);'>Error loading: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function renderDayBookTransactions() {
  const tbody = document.getElementById("daybook-body");
  tbody.innerHTML = "";

  const selectAll = document.getElementById("daybook-select-all");
  if (selectAll) {
    selectAll.checked = false;
    selectAll.indeterminate = false;
    selectAll.onchange = () => {
      document.querySelectorAll("#daybook-body .daybook-row-cb").forEach(cb => {
        const tr = cb.closest("tr");
        if (!tr || tr.style.display !== "none") {
          cb.checked = selectAll.checked;
        }
      });
      updateDaybookBulkDeleteUI();
    };
  }

  const bulkDeleteBtn = document.getElementById("btn-daybook-bulk-delete");
  if (bulkDeleteBtn) {
    bulkDeleteBtn.onclick = async () => {
      const ids = Array.from(document.querySelectorAll("#daybook-body .daybook-row-cb:checked"))
        .map(cb => cb.dataset.voucherId);
      await executeBulkDeleteVouchers(ids, () => loadDayBook());
    };
  }

  const vouchers = [...(state.lastDaybookVouchers || [])];

  if (state.daybookSortOrder === "desc") {
    vouchers.sort((a, b) => (parseInt(b.voucher_number) || b.id) - (parseInt(a.voucher_number) || a.id));
  } else {
    vouchers.sort((a, b) => (parseInt(a.voucher_number) || a.id) - (parseInt(b.voucher_number) || b.id));
  }

  const sortBtn = document.getElementById("btn-daybook-sort-order");
  if (sortBtn) {
    sortBtn.textContent = state.daybookSortOrder === "asc" ? "⇅ Sort: Vch No (Asc)" : "⇅ Sort: Vch No (Desc)";
  }

  let total = 0;
  if (vouchers.length > 0) {
    vouchers.forEach(v => {
      total += v.total_amount;
      const tr = document.createElement("tr");
      tr.style.cursor = "pointer";
      tr.title = "Click to Alter / Modify or Delete (Alt+D)";
      tr.onclick = () => openVoucherAlterationScreen(v.id);

      const entriesSummary = v.entries
        ? v.entries.map(e => `${e.ledger_name} (₹ ${e.amount.toLocaleString("en-IN")})`).join(", ")
        : "";

      const tsLabel = formatEntryTimestamp(v.created_at);
      tr.innerHTML = `
        <td style="text-align: center;" onclick="event.stopPropagation();">
          <input type="checkbox" class="daybook-row-cb" data-voucher-id="${v.id}" style="cursor: pointer;" />
        </td>
        <td style="color: var(--text-muted); font-family: var(--font-mono); font-weight: 600;">
          #${v.voucher_number}
          ${tsLabel ? `<div style="font-size: 10px; font-weight: 400; color: var(--text-muted); margin-top: 2px;">🕒 ${tsLabel}</div>` : ""}
        </td>
        <td><span class="type-pill ${htmlEscapeText(v.voucher_type)}">${htmlEscapeText(v.voucher_type)}</span></td>
        <td><strong style="color: var(--text-main);">${htmlEscapeText(v.party_ledger_name || "--")}</strong></td>
        <td>
          <div style="color: var(--text-secondary);">${htmlEscapeText(entriesSummary)}</div>
          <div style="font-size: 11px; color: var(--text-muted);">${htmlEscapeText(v.narration || "")}</div>
        </td>
        <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); color: var(--text-main);">₹ ${v.total_amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
      `;
      const cb = tr.querySelector(".daybook-row-cb");
      if (cb) cb.onchange = updateDaybookBulkDeleteUI;
      tbody.appendChild(tr);
    });
  } else {
    tbody.innerHTML = "<tr><td colspan='6' style='text-align: center; color: var(--text-muted);'>No transactions recorded on this date.</td></tr>";
  }

  document.getElementById("daybook-total").textContent = `₹ ${total.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
  updateDaybookBulkDeleteUI();
}

// --- Screen 5: Cash & Bank Summary ---

async function openCashBankScreen() {
  switchScreen("screen-cashbank", "Cash & Bank Summary");
  await loadCashBankSummary();
  document.getElementById("btn-refresh-cashbank").onclick = () => loadCashBankSummary();
}

async function loadCashBankSummary() {
  const tbody = document.getElementById("cashbank-body");
  tbody.innerHTML = "<tr><td colspan='3' style='text-align: center;'>Loading balances...</td></tr>";

  try {
    const res = await fetch("/api/cash-bank-summary");
    const rows = await res.json();
    tbody.innerHTML = "";

    let totalLiquid = 0;
    rows.forEach(r => {
      if (r.group_name === "Bank Accounts" || r.group_name === "Cash-in-hand") {
        totalLiquid += r.balance;
      }

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong style="color: var(--text-main);">${htmlEscapeText(r.name)}</strong></td>
        <td><span class="sub-tag">${htmlEscapeText(r.group_name)}</span></td>
        <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); color: ${r.balance >= 0 ? 'var(--amt-pos)' : 'var(--amt-neg)'};">
          ₹ ${r.abs_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${r.balance_type}
        </td>
      `;
      tbody.appendChild(tr);
    });

    document.getElementById("cashbank-total").textContent = `₹ ${Math.abs(totalLiquid).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${totalLiquid >= 0 ? "Dr" : "Cr"}`;
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan='3' style='color: var(--amt-neg);'>Error: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

// --- Screen 6: Ledger Statement & Monthly Summary ---

function openStatementScreen(preselectedLedgerId = null) {
  switchScreen("screen-statement", "Ledger Statement");
  const input = document.getElementById("stmt-ledger-input");
  const dropdown = document.getElementById("stmt-ledger-dropdown");

  input.value = "";
  input.dataset.ledgerId = "";

  setupAutocomplete(input, dropdown, () => state.ledgers, (ledger) => {
    input.value = ledger.name;
    input.dataset.ledgerId = ledger.id;
    // By default in Tally style, load Monthly Summary first
    loadLedgerMonthlySummary();
  });

  if (preselectedLedgerId) {
    const l = (state.ledgers || []).find(x => x.id === preselectedLedgerId || x.id == preselectedLedgerId);
    if (l) {
      input.value = l.name;
      input.dataset.ledgerId = l.id;
      loadLedgerMonthlySummary();
    }
  }

  // Action buttons
  document.getElementById("btn-load-stmt").onclick = () => {
    if (state.statementViewMode === "detailed") {
      loadLedgerStatement();
    } else {
      loadLedgerMonthlySummary();
    }
  };

  const btnMonthly = document.getElementById("btn-view-monthly-summary");
  if (btnMonthly) {
    btnMonthly.onclick = () => switchStatementView("monthly");
  }

  const btnDetailed = document.getElementById("btn-view-detailed-register");
  if (btnDetailed) {
    btnDetailed.onclick = () => {
      switchStatementView("detailed");
      if (!state.lastStatementData) {
        loadLedgerStatement();
      }
    };
  }

  const btnBack = document.getElementById("btn-stmt-back-to-summary");
  if (btnBack) {
    btnBack.onclick = () => {
      // Restore year range when returning from drill-down
      if (state.statementYearRange) {
        document.getElementById("stmt-from-date").value = state.statementYearRange.from;
        document.getElementById("stmt-to-date").value = state.statementYearRange.to;
      }
      switchStatementView("monthly");
    };
  }

  const btnExportCsv = document.getElementById("btn-stmt-export-csv");
  if (btnExportCsv) {
    btnExportCsv.onclick = () => exportLedgerStatementCSV();
  }

  const btnExportPdf = document.getElementById("btn-stmt-export-pdf");
  if (btnExportPdf) {
    btnExportPdf.onclick = () => exportLedgerStatementPDF();
  }

  const btnExportTallyXml = document.getElementById("btn-stmt-export-tally-xml");
  if (btnExportTallyXml) {
    btnExportTallyXml.onclick = () => exportSelectedStatementTallyXML();
  }

  const sortBtn = document.getElementById("btn-stmt-sort-order");
  if (sortBtn) {
    sortBtn.onclick = toggleStatementSort;
  }
  const thDate = document.getElementById("th-stmt-date");
  if (thDate) {
    thDate.onclick = toggleStatementSort;
  }

  // Initial view is monthly
  switchStatementView("monthly");
}

function switchStatementView(mode) {
  state.statementViewMode = mode;
  const monthlyView = document.getElementById("stmt-monthly-view");
  const detailedView = document.getElementById("stmt-detailed-view");
  const btnMonthly = document.getElementById("btn-view-monthly-summary");
  const btnDetailed = document.getElementById("btn-view-detailed-register");
  const btnBack = document.getElementById("btn-stmt-back-to-summary");
  const sortBtn = document.getElementById("btn-stmt-sort-order");
  const breadcrumb = document.getElementById("stmt-breadcrumb-text");
  const ledgerName = document.getElementById("stmt-ledger-input") ? document.getElementById("stmt-ledger-input").value : "";

  if (mode === "monthly") {
    if (monthlyView) monthlyView.style.display = "block";
    if (detailedView) detailedView.style.display = "none";
    if (btnMonthly) btnMonthly.classList.add("active");
    if (btnDetailed) btnDetailed.classList.remove("active");
    if (btnBack) btnBack.style.display = "none";
    if (sortBtn) sortBtn.style.display = "none";
    const bulkBtn = document.getElementById("btn-stmt-bulk-delete");
    if (bulkBtn) bulkBtn.style.display = "none";
    const xmlBtn = document.getElementById("btn-stmt-export-tally-xml");
    if (xmlBtn) xmlBtn.style.display = "none";
    if (breadcrumb) {
      breadcrumb.innerHTML = ledgerName 
        ? `📊 Ledger Monthly Summary: <span style="color: #60a5fa; margin-left: 4px;">${htmlEscapeText(ledgerName)}</span>` 
        : `📊 Ledger Monthly Summary`;
    }
    if (state.lastMonthlySummaryData) {
      const data = state.lastMonthlySummaryData;
      document.getElementById("stmt-op-bal").textContent = `₹ ${data.abs_opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.opening_balance_type}`;
      document.getElementById("stmt-cl-bal").textContent = `₹ ${data.totals.abs_closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.totals.closing_balance_type}`;
    }
  } else {
    if (monthlyView) monthlyView.style.display = "none";
    if (detailedView) detailedView.style.display = "block";
    if (btnMonthly) btnMonthly.classList.remove("active");
    if (btnDetailed) btnDetailed.classList.add("active");
    updateStmtBulkDeleteUI();
    if (btnBack) btnBack.style.display = "inline-flex";
    if (sortBtn) sortBtn.style.display = "inline-flex";
    if (breadcrumb) {
      const monthPart = state.activeDrillDownMonth ? ` › ${state.activeDrillDownMonth}` : "";
      breadcrumb.innerHTML = ledgerName 
        ? `📋 Detailed Register: <span style="color: #60a5fa; margin-left: 4px;">${htmlEscapeText(ledgerName)}${htmlEscapeText(monthPart)}</span>` 
        : `📋 Detailed Register`;
    }
    if (state.lastStatementData) {
      const data = state.lastStatementData;
      document.getElementById("stmt-op-bal").textContent = `₹ ${data.abs_opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.opening_balance_type}`;
      document.getElementById("stmt-cl-bal").textContent = `₹ ${data.abs_closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.closing_balance_type}`;
    }
  }
}

async function loadLedgerMonthlySummary(targetLid) {
  const input = document.getElementById("stmt-ledger-input");
  const lid = targetLid || parseInt(input.dataset.ledgerId, 10);
  if (!lid) {
    alert("Please select a Ledger to view monthly summary!");
    return;
  }

  const fromDate = document.getElementById("stmt-from-date").value || "2026-01-01";
  const toDate = document.getElementById("stmt-to-date").value || "2026-12-31";
  
  // Store the active year range for easy return from drill-down
  state.statementYearRange = { from: fromDate, to: toDate };
  state.activeDrillDownMonth = null;

  const tbody = document.getElementById("stmt-monthly-body");
  tbody.innerHTML = "<tr><td colspan='4' style='text-align: center; padding: 25px;'>Loading monthly summary...</td></tr>";

  try {
    const res = await fetch(`/api/ledger-monthly-summary?ledger_id=${lid}&from_date=${fromDate}&to_date=${toDate}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    state.lastMonthlySummaryData = data;
    renderLedgerMonthlySummary(data);
    switchStatementView("monthly");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan='4' style='color: var(--amt-neg); text-align: center; padding: 20px;'>Error: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function renderLedgerMonthlySummary(data) {
  if (!data) return;

  document.getElementById("stmt-op-bal").textContent = `₹ ${data.abs_opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.opening_balance_type}`;
  document.getElementById("stmt-cl-bal").textContent = `₹ ${data.totals.abs_closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.totals.closing_balance_type}`;

  const tbody = document.getElementById("stmt-monthly-body");
  tbody.innerHTML = "";

  // 1. Opening Balance Row (Just like Tally)
  const opTr = document.createElement("tr");
  opTr.style.background = "var(--bg-table-header)";
  opTr.style.fontWeight = "600";
  opTr.innerHTML = `
    <td><strong style="color: var(--text-main);">Opening Balance</strong></td>
    <td style="text-align: right; color: var(--text-muted); font-family: var(--font-mono);">—</td>
    <td style="text-align: right; color: var(--text-muted); font-family: var(--font-mono);">—</td>
    <td style="text-align: right; font-family: var(--font-mono); color: #fbbf24; font-weight: 700;">
      ₹ ${data.abs_opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.opening_balance_type}
    </td>
  `;
  tbody.appendChild(opTr);

  // 2. Month-by-month Rows
  (data.months || []).forEach(m => {
    const tr = document.createElement("tr");
    tr.className = "stmt-month-row";
    tr.title = `Click to drill down into Detailed Transactions for ${m.month_name} ${m.year}`;

    const drText = m.debit > 0 ? `₹ ${m.debit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : `<span style="color: var(--text-muted);">—</span>`;
    const crText = m.credit > 0 ? `₹ ${m.credit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : `<span style="color: var(--text-muted);">—</span>`;
    const clColor = m.closing_balance >= 0 ? "var(--amt-pos)" : "var(--amt-neg)";

    const vchCountBadge = m.voucher_count > 0 
      ? `<span style="background: rgba(99, 102, 241, 0.15); color: #818cf8; font-size: 11px; padding: 2px 7px; border-radius: 10px; margin-left: 8px; font-weight: 600;">${m.voucher_count} ${m.voucher_count === 1 ? 'vch' : 'vchs'} ›</span>`
      : "";

    tr.innerHTML = `
      <td>
        <span style="font-weight: 600; color: var(--text-main); font-size: 13.5px;">${m.month_name}</span>
        ${vchCountBadge}
      </td>
      <td style="text-align: right; font-family: var(--font-mono); font-weight: 600; color: var(--amt-neg);">${drText}</td>
      <td style="text-align: right; font-family: var(--font-mono); font-weight: 600; color: var(--amt-pos);">${crText}</td>
      <td style="text-align: right; font-family: var(--font-mono); font-weight: 700; color: ${clColor};">
        ₹ ${m.abs_closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${m.closing_balance_type}
      </td>
    `;

    tr.onclick = () => drillDownToMonth(m);
    tbody.appendChild(tr);
  });

  // 3. Grand Total Row
  const foot = document.getElementById("stmt-monthly-foot");
  if (foot) {
    foot.style.display = "";
    document.getElementById("stmt-monthly-total-dr").textContent = `₹ ${data.totals.debit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
    document.getElementById("stmt-monthly-total-cr").textContent = `₹ ${data.totals.credit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
    const clTotalEl = document.getElementById("stmt-monthly-total-cl");
    clTotalEl.textContent = `₹ ${data.totals.abs_closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.totals.closing_balance_type}`;
    clTotalEl.style.color = data.totals.closing_balance >= 0 ? "var(--amt-pos)" : "var(--amt-neg)";
  }
}

async function drillDownToMonth(m) {
  // Set date pickers to this specific month
  document.getElementById("stmt-from-date").value = m.from_date;
  document.getElementById("stmt-to-date").value = m.to_date;
  state.activeDrillDownMonth = `${m.month_name} ${m.year}`;

  switchStatementView("detailed");
  await loadLedgerStatement();
}

function csvEscapeCell(val) {
  const s = val === null || val === undefined ? "" : String(val);
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function htmlEscapeText(val) {
  const s = val === null || val === undefined ? "" : String(val);
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function exportLedgerStatementCSV() {
  const mode = state.statementViewMode || "detailed";
  const ledgerName = (document.getElementById("stmt-ledger-input")?.value || "Ledger").trim();
  const fromDate = document.getElementById("stmt-from-date")?.value || "";
  const toDate = document.getElementById("stmt-to-date")?.value || "";
  const safeName = ledgerName.replace(/[^a-zA-Z0-9_-]+/g, "_");
  const rows = [];

  if (mode === "monthly") {
    const data = state.lastMonthlySummaryData;
    if (!data) {
      alert("Please load a Ledger Monthly Summary first!");
      return;
    }
    rows.push(["Ledger Account Statement (Monthly Summary)", ledgerName]);
    rows.push(["Period", `${fromDate} to ${toDate}`]);
    rows.push(["Opening Balance", `${data.abs_opening_balance.toFixed(2)} ${data.opening_balance_type}`]);
    rows.push(["Closing Balance", `${data.totals.abs_closing_balance.toFixed(2)} ${data.totals.closing_balance_type}`]);
    rows.push([]);
    rows.push(["Month", "Year", "Vouchers", "Debit", "Credit", "Closing Balance", "Dr/Cr"]);
    (data.months || []).forEach(m => {
      rows.push([
        m.month_name,
        m.year,
        m.voucher_count || 0,
        (m.debit || 0).toFixed(2),
        (m.credit || 0).toFixed(2),
        (m.abs_closing_balance || 0).toFixed(2),
        m.balance_type || ""
      ]);
    });
    rows.push([
      "Grand Total",
      "",
      "",
      (data.totals.debit || 0).toFixed(2),
      (data.totals.credit || 0).toFixed(2),
      (data.totals.abs_closing_balance || 0).toFixed(2),
      data.totals.closing_balance_type || ""
    ]);
  } else {
    const data = state.lastStatementData;
    if (!data) {
      alert("Please click 'View Statement' to load transactions first!");
      return;
    }
    const txns = [...(data.transactions || [])];
    if (state.statementSortOrder === "desc") {
      txns.sort((a, b) => new Date(b.date) - new Date(a.date) || b.voucher_id - a.voucher_id);
    } else {
      txns.sort((a, b) => new Date(a.date) - new Date(b.date) || a.voucher_id - b.voucher_id);
    }

    let totalDr = 0;
    let totalCr = 0;
    rows.push(["Ledger Account Statement", ledgerName]);
    rows.push(["Period", `${fromDate} to ${toDate}`]);
    rows.push(["Opening Balance", `${data.abs_opening_balance.toFixed(2)} ${data.opening_balance_type}`]);
    rows.push(["Closing Balance", `${data.abs_closing_balance.toFixed(2)} ${data.closing_balance_type}`]);
    rows.push([]);
    rows.push(["Date", "Particulars", "Narration", "Voucher Type", "Voucher No", "Debit / In", "Credit / Out", "Running Balance", "Dr/Cr"]);
    txns.forEach(t => {
      const dr = t.entry_type === "Dr" ? Number(t.amount || 0) : 0;
      const cr = t.entry_type === "Cr" ? Number(t.amount || 0) : 0;
      totalDr += dr;
      totalCr += cr;
      rows.push([
        t.date || "",
        t.particulars || "",
        t.narration || "",
        t.voucher_type || "",
        t.voucher_number || "",
        dr > 0 ? dr.toFixed(2) : "",
        cr > 0 ? cr.toFixed(2) : "",
        (t.abs_running_balance || 0).toFixed(2),
        t.balance_type || ""
      ]);
    });
    rows.push(["Totals", "", "", "", "", totalDr.toFixed(2), totalCr.toFixed(2), data.abs_closing_balance.toFixed(2), data.closing_balance_type]);
  }

  const csvContent = "\uFEFF" + rows.map(r => r.map(csvEscapeCell).join(",")).join("\r\n");
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${safeName}_${mode === "monthly" ? "MonthlySummary" : "Statement"}_${fromDate || "Start"}_to_${toDate || "End"}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function exportLedgerStatementPDF() {
  const mode = state.statementViewMode || "detailed";
  const ledgerName = (document.getElementById("stmt-ledger-input")?.value || "Ledger").trim();
  const fromDate = document.getElementById("stmt-from-date")?.value || "";
  const toDate = document.getElementById("stmt-to-date")?.value || "";
  const fmt = (n) => `₹ ${Number(n || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  let opBalText = "";
  let clBalText = "";
  let theadHtml = "";
  let tbodyHtml = "";
  let subtitle = "";

  if (mode === "monthly") {
    const data = state.lastMonthlySummaryData;
    if (!data) {
      alert("Please load a Ledger Monthly Summary first!");
      return;
    }
    subtitle = "Monthly Summary";
    opBalText = `${fmt(data.abs_opening_balance)} ${data.opening_balance_type}`;
    clBalText = `${fmt(data.totals.abs_closing_balance)} ${data.totals.closing_balance_type}`;
    theadHtml = `
      <tr>
        <th>Month</th>
        <th class="num">Vouchers</th>
        <th class="num">Debit (₹)</th>
        <th class="num">Credit (₹)</th>
        <th class="num">Closing Balance (₹)</th>
      </tr>`;
    tbodyHtml = (data.months || []).map(m => `
      <tr>
        <td>${htmlEscapeText(`${m.month_name} ${m.year}`)}</td>
        <td class="num">${m.voucher_count || 0}</td>
        <td class="num dr">${m.debit > 0 ? fmt(m.debit) : "—"}</td>
        <td class="num cr">${m.credit > 0 ? fmt(m.credit) : "—"}</td>
        <td class="num">${fmt(m.abs_closing_balance)} ${htmlEscapeText(m.balance_type || "")}</td>
      </tr>`).join("");
    tbodyHtml += `
      <tr class="total-row">
        <td colspan="2">Grand Total</td>
        <td class="num dr">${fmt(data.totals.debit)}</td>
        <td class="num cr">${fmt(data.totals.credit)}</td>
        <td class="num">${htmlEscapeText(clBalText)}</td>
      </tr>`;
  } else {
    const data = state.lastStatementData;
    if (!data) {
      alert("Please click 'View Statement' to load transactions first!");
      return;
    }
    subtitle = "Detailed Account Statement";
    opBalText = `${fmt(data.abs_opening_balance)} ${data.opening_balance_type}`;
    clBalText = `${fmt(data.abs_closing_balance)} ${data.closing_balance_type}`;

    const isBankOrCash = Boolean(data.ledger && (data.ledger.nature === "Assets" || data.ledger.group_name === "Bank Accounts" || data.ledger.group_name === "Cash-in-hand"));
    const txns = [...(data.transactions || [])];
    if (state.statementSortOrder === "desc") {
      txns.sort((a, b) => new Date(b.date) - new Date(a.date) || b.voucher_id - a.voucher_id);
    } else {
      txns.sort((a, b) => new Date(a.date) - new Date(b.date) || a.voucher_id - b.voucher_id);
    }

    let totalDr = 0;
    let totalCr = 0;
    theadHtml = `
      <tr>
        <th>Date</th>
        <th>Particulars &amp; Narration</th>
        <th>Type</th>
        <th>No.</th>
        <th class="num">Debit / In (₹)</th>
        <th class="num">Credit / Out (₹)</th>
        <th class="num">Running Bal (₹)</th>
      </tr>`;
    tbodyHtml = txns.map(t => {
      const dr = t.entry_type === "Dr" ? Number(t.amount || 0) : 0;
      const cr = t.entry_type === "Cr" ? Number(t.amount || 0) : 0;
      totalDr += dr;
      totalCr += cr;
      const drCls = isBankOrCash ? "pos" : "neg";
      const crCls = isBankOrCash ? "neg" : "pos";
      return `
        <tr>
          <td class="mono">${htmlEscapeText(t.date || "")}</td>
          <td>
            <div class="part">${htmlEscapeText(t.particulars || "—")}</div>
            ${t.narration ? `<div class="narr">${htmlEscapeText(t.narration)}</div>` : ""}
          </td>
          <td>${htmlEscapeText(t.voucher_type || "")}</td>
          <td class="mono">#${htmlEscapeText(t.voucher_number || "")}</td>
          <td class="num ${drCls}">${dr > 0 ? fmt(dr) : ""}</td>
          <td class="num ${crCls}">${cr > 0 ? fmt(cr) : ""}</td>
          <td class="num mono">${fmt(t.abs_running_balance)} ${htmlEscapeText(t.balance_type || "")}</td>
        </tr>`;
    }).join("");
    tbodyHtml += `
      <tr class="total-row">
        <td colspan="4">Totals</td>
        <td class="num">${fmt(totalDr)}</td>
        <td class="num">${fmt(totalCr)}</td>
        <td class="num">${htmlEscapeText(clBalText)}</td>
      </tr>`;
  }

  const win = window.open("", "_blank", "width=1024,height=768");
  if (!win) {
    alert("Pop-up blocked! Please allow pop-ups for this app to export/print PDF.");
    return;
  }

  const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>${htmlEscapeText(ledgerName)} - ${htmlEscapeText(subtitle)}</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: "Segoe UI", Arial, sans-serif; color: #1e293b; margin: 20px; font-size: 12px; }
  .header { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #334155; padding-bottom: 10px; margin-bottom: 14px; }
  .title { font-size: 20px; font-weight: 700; color: #0f172a; }
  .sub { font-size: 12px; color: #475569; margin-top: 3px; }
  .meta { text-align: right; font-size: 11.5px; color: #475569; }
  .summary { display: flex; gap: 16px; margin-bottom: 14px; }
  .box { border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 14px; background: #f8fafc; min-width: 190px; }
  .box .lbl { font-size: 11px; color: #64748b; }
  .box .val { font-size: 14px; font-weight: 700; color: #0f172a; margin-top: 2px; font-family: Consolas, monospace; }
  table { width: 100%; border-collapse: collapse; margin-top: 6px; }
  th { background: #f1f5f9; color: #334155; font-size: 11px; text-transform: uppercase; letter-spacing: 0.03em; padding: 8px 6px; border: 1px solid #cbd5e1; text-align: left; }
  td { padding: 6px; border: 1px solid #e2e8f0; vertical-align: top; }
  tr:nth-child(even) td { background: #f8fafc; }
  .num { text-align: right; white-space: nowrap; font-family: Consolas, monospace; }
  .mono { font-family: Consolas, monospace; white-space: nowrap; }
  .part { font-weight: 600; color: #0f172a; }
  .narr { font-size: 10.5px; color: #64748b; font-style: italic; margin-top: 2px; }
  .pos { color: #059669; font-weight: 600; }
  .neg { color: #dc2626; font-weight: 600; }
  .dr { color: #dc2626; }
  .cr { color: #059669; }
  .total-row td { background: #e2e8f0 !important; font-weight: 700; border-top: 2px solid #475569; }
  @media print {
    body { margin: 10mm; }
    .no-print { display: none; }
  }
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="title">e-Samsara — ${htmlEscapeText(ledgerName)}</div>
      <div class="sub">${htmlEscapeText(subtitle)} | Period: ${htmlEscapeText(fromDate)} to ${htmlEscapeText(toDate)}</div>
    </div>
    <div class="meta">
      <div>Generated: ${new Date().toLocaleString("en-IN")}</div>
    </div>
  </div>
  <div class="summary">
    <div class="box">
      <div class="lbl">Opening Balance</div>
      <div class="val">${htmlEscapeText(opBalText)}</div>
    </div>
    <div class="box">
      <div class="lbl">Closing Balance</div>
      <div class="val">${htmlEscapeText(clBalText)}</div>
    </div>
  </div>
  <table>
    <thead>${theadHtml}</thead>
    <tbody>${tbodyHtml}</tbody>
  </table>
  <script>
    window.addEventListener("load", function() {
      setTimeout(function() { window.print(); }, 250);
    });
  </script>
</body>
</html>`;

  win.document.open();
  win.document.write(html);
  win.document.close();
}

async function exportSelectedStatementTallyXML() {
  const checkedIds = Array.from(document.querySelectorAll("#stmt-body .stmt-row-cb:checked"))
    .map(cb => parseInt(cb.dataset.voucherId, 10))
    .filter(id => id > 0);
  const allIds = Array.from(document.querySelectorAll("#stmt-body .stmt-row-cb"))
    .map(cb => parseInt(cb.dataset.voucherId, 10))
    .filter(id => id > 0);
  const targetIds = checkedIds.length > 0 ? checkedIds : allIds;
  const uniqueIds = [...new Set(targetIds)];

  if (uniqueIds.length === 0) {
    alert("No vouchers available to export!");
    return;
  }

  const ledgerName = (document.getElementById("stmt-ledger-input")?.value || "Selected").trim();
  const company = (document.getElementById("export-xml-company")?.value || "Srikanth(2023-26)").trim();

  try {
    const res = await fetch("/api/backup/export/tally-xml-selected", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ids: uniqueIds,
        company,
        ledger_name: ledgerName
      })
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.error || "Tally XML export failed");
    }
    const blob = await res.blob();
    const safeName = ledgerName.replace(/[^a-zA-Z0-9_-]+/g, "_");
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `eSamsara_Tally_${safeName}_${uniqueIds.length}_vouchers.xml`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (err) {
    alert(`Tally XML export error: ${err.message}`);
  }
}

function toggleStatementSort() {
  state.statementSortOrder = state.statementSortOrder === "asc" ? "desc" : "asc";
  renderStatementTransactions();
}

async function loadLedgerStatement() {
  const input = document.getElementById("stmt-ledger-input");
  const lid = parseInt(input.dataset.ledgerId, 10);
  if (!lid) {
    alert("Please select a Ledger to view statement!");
    return;
  }

  const fromDate = document.getElementById("stmt-from-date").value;
  const toDate = document.getElementById("stmt-to-date").value;
  const tbody = document.getElementById("stmt-body");
  tbody.innerHTML = "<tr><td colspan='8' style='text-align: center; padding: 25px;'>Loading detailed transactions...</td></tr>";

  try {
    const res = await fetch(`/api/ledger-statement?ledger_id=${lid}&from_date=${fromDate}&to_date=${toDate}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    state.lastStatementData = data;
    renderStatementTransactions();
    switchStatementView("detailed");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan='8' style='color: var(--amt-neg); text-align: center; padding: 20px;'>Error: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function renderStatementTransactions() {
  const data = state.lastStatementData;
  if (!data) return;

  document.getElementById("stmt-op-bal").textContent = `₹ ${data.abs_opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.opening_balance_type}`;
  document.getElementById("stmt-cl-bal").textContent = `₹ ${data.abs_closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.closing_balance_type}`;

  const tbody = document.getElementById("stmt-body");
  tbody.innerHTML = "";

  const selectAll = document.getElementById("stmt-select-all");
  if (selectAll) {
    selectAll.checked = false;
    selectAll.indeterminate = false;
    selectAll.onchange = () => {
      document.querySelectorAll("#stmt-body .stmt-row-cb").forEach(cb => {
        cb.checked = selectAll.checked;
      });
      updateStmtBulkDeleteUI();
    };
  }

  const bulkDeleteBtn = document.getElementById("btn-stmt-bulk-delete");
  if (bulkDeleteBtn) {
    bulkDeleteBtn.onclick = async () => {
      const ids = Array.from(document.querySelectorAll("#stmt-body .stmt-row-cb:checked"))
        .map(cb => cb.dataset.voucherId);
      await executeBulkDeleteVouchers(ids, () => loadLedgerStatement());
    };
  }

  const txns = [...(data.transactions || [])];

  if (state.statementSortOrder === "desc") {
    // Newest first (Descending)
    txns.sort((a, b) => new Date(b.date) - new Date(a.date) || b.voucher_id - a.voucher_id);
  } else {
    // Oldest first (Ascending)
    txns.sort((a, b) => new Date(a.date) - new Date(b.date) || a.voucher_id - b.voucher_id);
  }

  const sortBtn = document.getElementById("btn-stmt-sort-order");
  if (sortBtn) {
    sortBtn.textContent = state.statementSortOrder === "asc" ? "⇅ Date: Oldest First (Asc)" : "⇅ Date: Newest First (Desc)";
  }

  const sortIcon = document.getElementById("stmt-sort-icon");
  if (sortIcon) {
    sortIcon.textContent = state.statementSortOrder === "asc" ? "▲" : "▼";
  }

  if (txns.length > 0) {
    const isBankOrCash = Boolean(data.ledger && (data.ledger.nature === "Assets" || data.ledger.group_name === "Bank Accounts" || data.ledger.group_name === "Cash-in-hand"));

    txns.forEach(t => {
      const tr = document.createElement("tr");
      tr.style.cursor = "pointer";
      tr.title = "Click to Alter / Modify or Delete (Alt+D)";
      tr.onclick = () => openVoucherAlterationScreen(t.voucher_id);

      // Passbook style colors:
      // For Bank/Cash: Dr is Deposit/Inflow (Green), Cr is Payment/Withdrawal (Red)
      const drColor = isBankOrCash ? "var(--amt-pos)" : "var(--amt-neg)";
      const crColor = isBankOrCash ? "var(--amt-neg)" : "var(--amt-pos)";

      const drAmt = t.entry_type === "Dr" ? `₹ ${t.amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "";
      const crAmt = t.entry_type === "Cr" ? `₹ ${t.amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "";

      const opposingName = t.particulars || "—";
      const narrationHtml = t.narration ? `<div style="font-size: 11px; color: var(--text-muted); margin-top: 2px; font-style: italic;">${htmlEscapeText(t.narration)}</div>` : "";

      const tsLabel = formatEntryTimestamp(t.created_at);
      tr.innerHTML = `
        <td style="text-align: center;" onclick="event.stopPropagation();">
          <input type="checkbox" class="stmt-row-cb" data-voucher-id="${t.voucher_id}" style="cursor: pointer;" />
        </td>
        <td style="color: var(--text-muted); font-family: var(--font-mono); font-size: 12.5px;">
          ${t.date}
          ${tsLabel ? `<div style="font-size: 10px; color: var(--text-muted); margin-top: 2px;">🕒 ${tsLabel}</div>` : ""}
        </td>
        <td>
          <div style="font-weight: 600; color: var(--text-main); font-size: 13px;">${htmlEscapeText(opposingName)}</div>
          ${narrationHtml}
        </td>
        <td><span class="type-pill ${htmlEscapeText(t.voucher_type)}">${htmlEscapeText(t.voucher_type)}</span></td>
        <td style="font-family: var(--font-mono); color: var(--text-secondary);">#${htmlEscapeText(t.voucher_number || "")}</td>
        <td style="text-align: right; font-family: var(--font-mono); font-weight: 700; color: ${drColor};">${drAmt}</td>
        <td style="text-align: right; font-family: var(--font-mono); font-weight: 700; color: ${crColor};">${crAmt}</td>
        <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); color: ${t.running_balance >= 0 ? 'var(--amt-pos)' : 'var(--amt-neg)'};">
          ₹ ${t.abs_running_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${t.balance_type}
        </td>
      `;
      const cb = tr.querySelector(".stmt-row-cb");
      if (cb) cb.onchange = updateStmtBulkDeleteUI;
      tbody.appendChild(tr);
    });
  } else {
    tbody.innerHTML = "<tr><td colspan='8' style='text-align: center; color: var(--text-muted);'>No transactions found in this date range.</td></tr>";
  }
  updateStmtBulkDeleteUI();
}


// --- Screen 6B: Group Summary (Tally Style) ---

let currentSummaryGroupId = null;
let groupSummaryDetailed = false;
let groupNavHistory = [];

function openGroupSummaryScreen(targetGroupId = undefined) {
  switchScreen("screen-group-summary", "Group Summary");
  if (targetGroupId !== undefined) {
    currentSummaryGroupId = targetGroupId;
  }

  const input = document.getElementById("grp-select-input");
  const dropdown = document.getElementById("grp-select-dropdown");

  // Populate groups list with a "Primary (All Groups)" option at top
  const getGroupOptions = () => {
    const primaryOption = { id: 0, name: "Primary (All Groups)", nature: "All" };
    return [primaryOption, ...(state.groups || [])];
  };

  setupAutocomplete(input, dropdown, getGroupOptions, (selected) => {
    if (selected.id === 0) {
      input.value = "Primary (All Groups)";
      currentSummaryGroupId = null;
    } else {
      input.value = selected.name;
      currentSummaryGroupId = selected.id;
    }
    loadGroupSummary();
  });

  // Set initial input value if targetGroupId is specified
  if (currentSummaryGroupId) {
    const g = (state.groups || []).find(x => x.id === currentSummaryGroupId || x.id == currentSummaryGroupId);
    if (g) input.value = g.name;
  } else {
    input.value = "Primary (All Groups)";
  }

  // Load summary button
  const btnLoad = document.getElementById("btn-load-group-summary");
  if (btnLoad) {
    btnLoad.onclick = () => loadGroupSummary();
  }

  // Toggle detailed view
  const btnDetailed = document.getElementById("btn-toggle-grp-detailed");
  if (btnDetailed) {
    btnDetailed.onclick = () => {
      groupSummaryDetailed = !groupSummaryDetailed;
      const textSpan = document.getElementById("grp-detailed-text");
      if (textSpan) {
        textSpan.textContent = groupSummaryDetailed ? "📁 Condensed View" : "📑 Detailed View";
      }
      loadGroupSummary();
    };
  }

  // Back button
  const btnBack = document.getElementById("btn-grp-back");
  if (btnBack) {
    btnBack.onclick = () => {
      if (groupNavHistory.length > 0) {
        const prevGid = groupNavHistory.pop();
        currentSummaryGroupId = prevGid;
        const g = (state.groups || []).find(x => x.id === currentSummaryGroupId || x.id == currentSummaryGroupId);
        input.value = g ? g.name : "Primary (All Groups)";
        loadGroupSummary(false);
      }
    };
  }

  loadGroupSummary(false);
}

async function loadGroupSummary(recordHistory = false) {
  const fromDate = document.getElementById("grp-from-date").value || "2026-01-01";
  const toDate = document.getElementById("grp-to-date").value || "2026-12-31";
  const tbody = document.getElementById("grp-summary-body");
  const tfoot = document.getElementById("grp-summary-foot");

  tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 30px;">Loading group summary...</td></tr>`;

  try {
    const gidParam = (currentSummaryGroupId && currentSummaryGroupId !== 0) ? `group_id=${currentSummaryGroupId}&` : "";
    const detailedParam = groupSummaryDetailed ? "detailed=1&" : "";
    const res = await fetch(`/api/group-summary?${gidParam}${detailedParam}from_date=${fromDate}&to_date=${toDate}`);
    const data = await res.json();

    if (data.error) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--amt-neg); padding: 25px;">${htmlEscapeText(data.error)}</td></tr>`;
      return;
    }

    renderGroupSummary(data);
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--amt-neg); padding: 25px;">Failed to load group summary: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function renderGroupSummary(data) {
  const tbody = document.getElementById("grp-summary-body");
  const tfoot = document.getElementById("grp-summary-foot");
  const breadcrumbsEl = document.getElementById("grp-breadcrumbs");
  const btnBack = document.getElementById("btn-grp-back");
  const itemCountEl = document.getElementById("grp-item-count");
  const input = document.getElementById("grp-select-input");

  // Render Breadcrumbs
  breadcrumbsEl.innerHTML = "";
  if (data.breadcrumbs && data.breadcrumbs.length > 0) {
    data.breadcrumbs.forEach((bc, idx) => {
      const isLast = idx === data.breadcrumbs.length - 1;
      const span = document.createElement("span");
      span.style.cursor = isLast ? "default" : "pointer";
      span.style.color = isLast ? "var(--primary-color, #38bdf8)" : "var(--text-muted)";
      span.style.fontWeight = isLast ? "700" : "500";
      span.textContent = bc.name;
      if (!isLast) {
        span.onmouseover = () => span.style.textDecoration = "underline";
        span.onmouseout = () => span.style.textDecoration = "none";
        span.onclick = () => {
          if (currentSummaryGroupId !== null) groupNavHistory.push(currentSummaryGroupId);
          currentSummaryGroupId = bc.id === 0 ? null : bc.id;
          input.value = bc.name;
          loadGroupSummary();
        };
      }
      breadcrumbsEl.appendChild(span);
      if (!isLast) {
        const sep = document.createElement("span");
        sep.textContent = " › ";
        sep.style.color = "var(--text-muted)";
        sep.style.margin = "0 4px";
        breadcrumbsEl.appendChild(sep);
      }
    });
  }

  // Back button visibility
  if (btnBack) {
    btnBack.style.display = (data.breadcrumbs && data.breadcrumbs.length > 1) ? "inline-block" : "none";
  }

  // Summary Ribbon
  const tot = data.totals || {};
  document.getElementById("grp-ribbon-op").textContent = `₹ ${(tot.opening_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${tot.opening_balance_type || 'Dr'}`;
  document.getElementById("grp-ribbon-dr").textContent = `₹ ${(tot.debit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
  document.getElementById("grp-ribbon-cr").textContent = `₹ ${(tot.credit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
  document.getElementById("grp-ribbon-cl").textContent = `₹ ${(tot.closing_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${tot.closing_balance_type || 'Dr'}`;

  // Grand Total in Footer
  document.getElementById("grp-total-op").textContent = `₹ ${(tot.opening_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${tot.opening_balance_type || 'Dr'}`;
  document.getElementById("grp-total-dr").textContent = `₹ ${(tot.debit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
  document.getElementById("grp-total-cr").textContent = `₹ ${(tot.credit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
  document.getElementById("grp-total-cl").textContent = `₹ ${(tot.closing_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${tot.closing_balance_type || 'Dr'}`;
  if (tfoot) tfoot.style.display = "table-footer-group";

  // Render Table Rows
  tbody.innerHTML = "";
  const items = data.items || [];
  itemCountEl.textContent = `${items.length} ${items.length === 1 ? "item" : "items"}`;

  if (items.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 30px;">No child groups or ledgers found under this group.</td></tr>`;
    return;
  }

  items.forEach(item => {
    const tr = document.createElement("tr");
    tr.className = "group-summary-row";
    tr.style.cursor = "pointer";

    const isGroup = item.type === "group";
    const icon = isGroup ? "📁" : "📄";
    const typeBadge = isGroup 
      ? `<span class="badge" style="background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3); font-size: 11px; padding: 2px 7px; border-radius: 4px; margin-left: 8px;">Group</span>` 
      : `<span class="badge" style="background: rgba(148, 163, 184, 0.15); color: #94a3b8; border: 1px solid rgba(148, 163, 184, 0.3); font-size: 11px; padding: 2px 7px; border-radius: 4px; margin-left: 8px;">Ledger</span>`;

    const opBalFormatted = item.opening_balance > 0 
      ? `₹ ${item.opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${item.opening_balance_type}`
      : "—";

    const drFormatted = item.debit > 0
      ? `₹ ${item.debit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
      : "—";

    const crFormatted = item.credit > 0
      ? `₹ ${item.credit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
      : "—";

    const clBalFormatted = item.closing_balance > 0
      ? `₹ ${item.closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${item.closing_balance_type}`
      : "₹ 0.00";

    tr.innerHTML = `
      <td>
        <div style="display: flex; align-items: center; gap: 8px;">
          <span style="font-size: 16px;">${icon}</span>
          <strong style="color: ${isGroup ? 'var(--primary-color, #38bdf8)' : 'var(--text-main)'}; font-size: 13.5px;">${htmlEscapeText(item.name)}</strong>
          ${typeBadge}
        </div>
      </td>
      <td style="text-align: right; font-family: var(--font-mono); color: var(--text-muted); font-size: 13px;">${opBalFormatted}</td>
      <td style="text-align: right; font-family: var(--font-mono); color: var(--amt-neg); font-size: 13px;">${drFormatted}</td>
      <td style="text-align: right; font-family: var(--font-mono); color: var(--amt-pos); font-size: 13px;">${crFormatted}</td>
      <td style="text-align: right; font-family: var(--font-mono); font-weight: 700; color: ${item.closing_balance_type === 'Dr' ? 'var(--amt-pos)' : 'var(--amt-neg)'}; font-size: 13.5px;">
        ${clBalFormatted}
      </td>
    `;

    // Row Click Handler (Drill-down)
    tr.onclick = (e) => {
      if (isGroup) {
        // Drill down into child group
        if (currentSummaryGroupId !== null) groupNavHistory.push(currentSummaryGroupId);
        currentSummaryGroupId = item.id;
        input.value = item.name;
        loadGroupSummary();
      } else {
        // Drill down into ledger statement!
        openStatementScreen(item.id);
      }
    };

    tbody.appendChild(tr);

    // If detailed view and group has nested ledgers
    if (isGroup && item.ledgers && item.ledgers.length > 0) {
      item.ledgers.forEach(subLedger => {
        const subTr = document.createElement("tr");
        subTr.className = "group-summary-subrow";
        subTr.style.background = "rgba(0,0,0,0.12)";
        subTr.style.cursor = "pointer";

        const subOp = subLedger.opening_balance > 0 
          ? `₹ ${subLedger.opening_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${subLedger.opening_balance_type}`
          : "—";
        const subDr = subLedger.debit > 0
          ? `₹ ${subLedger.debit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
          : "—";
        const subCr = subLedger.credit > 0
          ? `₹ ${subLedger.credit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
          : "—";
        const subCl = subLedger.closing_balance > 0
          ? `₹ ${subLedger.closing_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${subLedger.closing_balance_type}`
          : "₹ 0.00";

        subTr.innerHTML = `
          <td style="padding-left: 36px;">
            <div style="display: flex; align-items: center; gap: 8px;">
              <span style="font-size: 14px; opacity: 0.7;">↳ 📄</span>
              <span style="color: var(--text-main); font-size: 13px;">${htmlEscapeText(subLedger.name)}</span>
            </div>
          </td>
          <td style="text-align: right; font-family: var(--font-mono); color: var(--text-muted); font-size: 12.5px;">${subOp}</td>
          <td style="text-align: right; font-family: var(--font-mono); color: var(--amt-neg); font-size: 12.5px;">${subDr}</td>
          <td style="text-align: right; font-family: var(--font-mono); color: var(--amt-pos); font-size: 12.5px;">${subCr}</td>
          <td style="text-align: right; font-family: var(--font-mono); color: ${subLedger.closing_balance_type === 'Dr' ? 'var(--amt-pos)' : 'var(--amt-neg)'}; font-size: 12.5px;">
            ${subCl}
          </td>
        `;

        subTr.onclick = (e) => {
          e.stopPropagation();
          openStatementScreen(subLedger.id);
        };

        tbody.appendChild(subTr);
      });
    }
  });
}


// --- Screen 7: Income & Expenditure Statement ---

async function openPnlScreen() {
  switchScreen("screen-pnl", "Income & Expenditure Statement");
  const yearSelect = document.getElementById("pnl-year");
  await loadMonthlyPnl(yearSelect.value);
  yearSelect.onchange = () => loadMonthlyPnl(yearSelect.value);
}

async function loadMonthlyPnl(year) {
  const tbody = document.getElementById("pnl-body");
  const foot = document.getElementById("pnl-foot");
  tbody.innerHTML = "<tr><td colspan='4' style='text-align: center; color: var(--text-muted); padding: 25px;'>Loading Income & Expenditure summary...</td></tr>";
  if (foot) foot.style.display = "none";

  try {
    const res = await fetch(`/api/monthly-pnl?year=${year}`);
    const data = await res.json();
    tbody.innerHTML = "";

    if (data.months && data.months.length > 0) {
      data.months.forEach(m => {
        const tr = document.createElement("tr");
        tr.style.cursor = "pointer";
        tr.title = `Click to view vouchers for ${m.month_name || m.month}`;
        tr.onclick = () => {
          // Drill down into Day Book for this month
          const daybookDate = document.getElementById("daybook-date");
          if (daybookDate) {
            daybookDate.value = `${m.month}-01`;
          }
          openDaybookScreen();
        };

        const savColor = m.net_savings >= 0 ? "var(--amt-pos)" : "var(--amt-neg)";
        const incText = m.total_income > 0 ? `₹ ${m.total_income.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : `<span style="color: var(--text-muted);">—</span>`;
        const expText = m.total_expense > 0 ? `₹ ${m.total_expense.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : `<span style="color: var(--text-muted);">—</span>`;
        const savText = `₹ ${m.net_savings.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

        tr.innerHTML = `
          <td>
            <strong style="color: var(--text-main); font-size: 13.5px;">${m.month_name || m.month}</strong>
            <span style="font-size: 11px; color: var(--text-muted); font-family: var(--font-mono); margin-left: 6px;">(${m.month})</span>
          </td>
          <td style="text-align: right; color: var(--amt-pos); font-family: var(--font-mono); font-weight: 700;">${incText}</td>
          <td style="text-align: right; color: var(--amt-neg); font-family: var(--font-mono); font-weight: 700;">${expText}</td>
          <td style="text-align: right; color: ${savColor}; font-family: var(--font-mono); font-weight: 700;">
            ${savText}
          </td>
        `;
        tbody.appendChild(tr);
      });

      // Render Grand Totals in Footer
      if (foot && data.totals) {
        foot.style.display = "";
        document.getElementById("pnl-total-inc").textContent = `₹ ${data.totals.total_income.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
        document.getElementById("pnl-total-exp").textContent = `₹ ${data.totals.total_expense.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
        const savEl = document.getElementById("pnl-total-sav");
        savEl.textContent = `₹ ${data.totals.net_savings.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
        savEl.style.color = data.totals.net_savings >= 0 ? "var(--amt-pos)" : "var(--amt-neg)";
      }
    } else {
      tbody.innerHTML = "<tr><td colspan='4' style='text-align: center; color: var(--text-muted); padding: 25px;'>No transactions recorded for this year.</td></tr>";
    }
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan='4' style='color: var(--amt-neg); text-align: center; padding: 20px;'>Error: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

// --- Screen 8: Masters Management (Ledgers & Groups) ---

function openLedgersScreen(activeTabId = "tab-ledgers") {
  switchScreen("screen-ledgers", "Masters & Accounts Management");

  // Update badges
  const lBadge = document.getElementById("badge-ledger-count");
  if (lBadge) lBadge.textContent = state.ledgers.length;
  const gBadge = document.getElementById("badge-group-count");
  if (gBadge) gBadge.textContent = state.groups.length;

  setupMasterTabs(activeTabId);
  populateMasterFilterDropdowns();

  // Search input
  const searchInput = document.getElementById("masters-search");
  if (searchInput) {
    searchInput.value = "";
    searchInput.oninput = () => {
      const activeTab = document.querySelector(".master-tab-content.active");
      if (activeTab && activeTab.id === "tab-ledgers") {
        renderMastersLedgersTab();
      } else if (activeTab && activeTab.id === "tab-groups") {
        renderMastersGroupsTab();
      }
    };
  }

  // Switch buttons
  const btnSwitchBulkL = document.getElementById("btn-switch-bulk-ledgers");
  if (btnSwitchBulkL) {
    btnSwitchBulkL.onclick = () => switchMasterTab("tab-bulk-ledgers");
  }
  const btnSwitchBulkG = document.getElementById("btn-switch-bulk-groups");
  if (btnSwitchBulkG) {
    btnSwitchBulkG.onclick = () => switchMasterTab("tab-bulk-groups");
  }

  const btnCreateL = document.getElementById("btn-create-ledger-page");
  if (btnCreateL) btnCreateL.onclick = () => openModal();

  const btnCreateG = document.getElementById("btn-create-group-page");
  if (btnCreateG) btnCreateG.onclick = () => openGroupModal();

  // Initial renders
  renderMastersLedgersTab();
  renderMastersGroupsTab();
  setupBulkLedgersTab();
  setupBulkGroupsTab();
}

function setupMasterTabs(activeTabId) {
  document.querySelectorAll(".master-tab-btn").forEach(btn => {
    btn.onclick = () => {
      const tabId = btn.dataset.tab;
      switchMasterTab(tabId);
    };
  });
  switchMasterTab(activeTabId);
}

function switchMasterTab(tabId) {
  document.querySelectorAll(".master-tab-btn").forEach(b => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  document.querySelectorAll(".master-tab-content").forEach(c => {
    c.classList.toggle("active", c.id === tabId);
  });

  if (tabId === "tab-ledgers") {
    renderMastersLedgersTab();
  } else if (tabId === "tab-groups") {
    renderMastersGroupsTab();
  } else if (tabId === "tab-bulk-ledgers") {
    const sel = document.getElementById("bulk-ledger-load-group");
    loadBulkLedgersRows(sel ? sel.value : "");
  } else if (tabId === "tab-bulk-groups") {
    loadBulkGroupsRows();
  }
}

function populateMasterFilterDropdowns() {
  // Ledger Group filter
  const filterLG = document.getElementById("filter-ledger-group");
  if (filterLG) {
    filterLG.innerHTML = '<option value="">-- All Groups --</option>';
    state.groups.forEach(g => {
      const opt = document.createElement("option");
      opt.value = g.id;
      opt.textContent = `${g.name} (${g.nature})`;
      filterLG.appendChild(opt);
    });
    filterLG.onchange = () => renderMastersLedgersTab();
  }

  // Group Nature filter
  const filterGN = document.getElementById("filter-group-nature");
  if (filterGN) {
    filterGN.onchange = () => renderMastersGroupsTab();
  }

  // Bulk Ledger load and apply dropdowns
  const bulkLoadG = document.getElementById("bulk-ledger-load-group");
  const bulkApplyG = document.getElementById("bulk-ledger-apply-group");
  if (bulkLoadG) {
    bulkLoadG.innerHTML = '<option value="">-- Load Blank Rows --</option><option value="ALL">-- Load All Existing Ledgers --</option>';
    state.groups.forEach(g => {
      const opt = document.createElement("option");
      opt.value = g.id;
      opt.textContent = `${g.name} (${g.nature})`;
      bulkLoadG.appendChild(opt);
    });
    bulkLoadG.onchange = () => loadBulkLedgersRows(bulkLoadG.value);
  }

  if (bulkApplyG) {
    bulkApplyG.innerHTML = '<option value="">-- Select Group --</option>';
    state.groups.forEach(g => {
      const opt = document.createElement("option");
      opt.value = g.id;
      opt.textContent = `${g.name} (${g.nature})`;
      bulkApplyG.appendChild(opt);
    });
    bulkApplyG.onchange = () => {
      const gid = bulkApplyG.value;
      if (gid) {
        document.querySelectorAll(".bulk-ledger-row-group").forEach(sel => {
          sel.value = gid;
        });
      }
    };
  }
}

// TAB 1: Ledgers Single Management Table
function renderMastersLedgersTab() {
  const tbody = document.getElementById("ledgers-list-body");
  if (!tbody) return;
  tbody.innerHTML = "";

  const q = (document.getElementById("masters-search")?.value || "").toLowerCase().trim();
  const filterGroupId = document.getElementById("filter-ledger-group")?.value;

  let filtered = state.ledgers;
  if (filterGroupId) {
    filtered = filtered.filter(l => String(l.group_id) === String(filterGroupId));
  }
  if (q) {
    filtered = filtered.filter(l =>
      l.name.toLowerCase().includes(q) ||
      (l.group_name && l.group_name.toLowerCase().includes(q)) ||
      (l.nature && l.nature.toLowerCase().includes(q))
    );
  }

  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 24px;">No ledgers found matching criteria.</td></tr>';
    return;
  }

  filtered.forEach(l => {
    const tr = document.createElement("tr");

    const opBalStr = `₹ ${(l.opening_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${l.opening_balance_type || 'Dr'}`;
    const curBalColor = l.balance >= 0 ? "var(--amt-pos)" : "var(--amt-neg)";
    const curBalStr = `₹ ${l.abs_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${l.balance_type}`;

    const vchCount = l.voucher_count || 0;
    const vchBadge = vchCount > 0
      ? `<span class="badge" style="background: rgba(56, 189, 248, 0.15); color: #38bdf8; font-weight: 600; font-size: 11px; padding: 2px 7px; border-radius: 4px;">${vchCount}</span>`
      : `<span class="badge" style="background: rgba(148, 163, 184, 0.15); color: #94a3b8; font-weight: 500; font-size: 11px; padding: 2px 7px; border-radius: 4px;">0</span>`;

    const canDelete = vchCount === 0;
    const deleteBtnStyle = canDelete ? "" : "opacity: 0.35; filter: grayscale(1); cursor: not-allowed;";
    const deleteBtnTitle = canDelete ? "Delete Ledger" : `Cannot delete: ${vchCount} vouchers linked (Tally Rule)`;

    tr.innerHTML = `
      <td>
        <strong style="color: var(--text-main); font-size: 13.5px;">${htmlEscapeText(l.name)}</strong>
      </td>
      <td>
        <span class="sub-tag">${htmlEscapeText(l.group_name || "--")}</span>
      </td>
      <td>
        <span class="nature-badge ${htmlEscapeText(l.nature || 'Expenses')}">${htmlEscapeText(l.nature || 'Expenses')}</span>
      </td>
      <td style="text-align: center;">
        ${vchBadge}
      </td>
      <td style="text-align: right; font-family: var(--font-mono); color: var(--text-muted); font-size: 12.5px;">
        ${opBalStr}
      </td>
      <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); color: ${curBalColor};">
        ${curBalStr}
      </td>
      <td style="text-align: center; white-space: nowrap;">
        <button type="button" class="btn-action-icon edit" title="Edit Ledger" data-lid="${l.id}">✏️</button>
        <button type="button" class="btn-action-icon statement" title="View Statement" data-lid="${l.id}">📊</button>
        <button type="button" class="btn-action-icon delete" title="${deleteBtnTitle}" data-lid="${l.id}" style="${deleteBtnStyle}">🗑️</button>
      </td>
    `;

    // Hook actions
    tr.querySelector(".btn-action-icon.edit").onclick = (e) => {
      e.stopPropagation();
      openModal(l);
    };
    tr.querySelector(".btn-action-icon.statement").onclick = (e) => {
      e.stopPropagation();
      openStatementScreen(l.id);
    };
    tr.querySelector(".btn-action-icon.delete").onclick = (e) => {
      e.stopPropagation();
      if (l.voucher_count > 0) {
        alert(`⚠️ Cannot Delete Ledger "${l.name}"!\n\nఈ లెడ్జర్‌తో ${l.voucher_count} లావాదేవీలు (వోచర్లు) ముడిపడి ఉన్నాయి.\nటాలీ నిబంధనల ప్రకారం (Tally Accounting Rules) వోచర్లు ఉన్న లెడ్జర్‌ను డిలీట్ చేయడం వీలుకాదు.\n\nమీరు ఈ లెడ్జర్‌ను తొలగించాలనుకుంటే, ముందుగా దీనికి సంబంధించిన వోచర్లను డిలీట్ చేయాలి లేదా వేరే లెడ్జర్‌కు మార్చాలి.`);
        return;
      }
      deleteLedger(l);
    };

    tbody.appendChild(tr);
  });
}

// TAB 2: Groups Single Management Table
function renderMastersGroupsTab() {
  const tbody = document.getElementById("groups-list-body");
  if (!tbody) return;
  tbody.innerHTML = "";

  const q = (document.getElementById("masters-search")?.value || "").toLowerCase().trim();
  const filterNature = document.getElementById("filter-group-nature")?.value;

  let filtered = state.groups;
  if (filterNature) {
    filtered = filtered.filter(g => g.nature === filterNature);
  }
  if (q) {
    filtered = filtered.filter(g =>
      g.name.toLowerCase().includes(q) ||
      (g.nature && g.nature.toLowerCase().includes(q)) ||
      (g.parent_name && g.parent_name.toLowerCase().includes(q))
    );
  }

  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 24px;">No groups found.</td></tr>';
    return;
  }

  filtered.forEach(g => {
    const tr = document.createElement("tr");

    const lCount = g.ledger_count || 0;
    const cgCount = g.child_group_count || 0;
    const canDelete = (lCount === 0 && cgCount === 0);
    const deleteBtnStyle = canDelete ? "" : "opacity: 0.35; filter: grayscale(1); cursor: not-allowed;";
    const deleteBtnTitle = canDelete ? "Delete Group" : `Cannot delete: Contains ${lCount} ledgers & ${cgCount} sub-groups`;

    tr.innerHTML = `
      <td>
        <strong style="color: var(--text-main); font-size: 13.5px;">${htmlEscapeText(g.name)}</strong>
      </td>
      <td>
        <span class="nature-badge ${htmlEscapeText(g.nature || 'Expenses')}">${htmlEscapeText(g.nature || 'Expenses')}</span>
      </td>
      <td>
        <span style="color: var(--text-secondary); font-size: 12.5px;">${htmlEscapeText(g.parent_name || 'Primary (Top Level)')}</span>
      </td>
      <td style="text-align: center;">
        <span class="tab-badge" style="font-weight: 700;">${lCount}</span>
      </td>
      <td style="text-align: center; white-space: nowrap;">
        <button type="button" class="btn-action-icon edit" title="Edit Group" data-gid="${g.id}">✏️</button>
        <button type="button" class="btn-action-icon delete" title="${deleteBtnTitle}" data-gid="${g.id}" style="${deleteBtnStyle}">🗑️</button>
      </td>
    `;

    tr.querySelector(".btn-action-icon.edit").onclick = (e) => {
      e.stopPropagation();
      openGroupModal(g);
    };
    tr.querySelector(".btn-action-icon.delete").onclick = (e) => {
      e.stopPropagation();
      if (g.ledger_count > 0 || g.child_group_count > 0) {
        const parts = [];
        if (g.ledger_count > 0) parts.push(`${g.ledger_count} లెడ్జర్లు`);
        if (g.child_group_count > 0) parts.push(`${g.child_group_count} సబ్-గ్రూప్‌లు`);
        alert(`⚠️ Cannot Delete Group "${g.name}"!\n\nఈ గ్రూప్‌లో ${parts.join(" మరియు ")} ఉన్నాయి.\nటాలీ నిబంధనల ప్రకారం (Tally Accounting Rules) గ్రూప్ పూర్తిగా ఖాళీగా (0 Ledgers & 0 Sub-groups) ఉన్నప్పుడు మాత్రమే డిలీట్ చేయడం వీలవుతుంది.\n\nముందుగా ఆ లెడ్జర్లను లేదా సబ్-గ్రూప్‌లను వేరే గ్రూప్‌కు మార్చండి లేదా తొలగించండి.`);
        return;
      }
      deleteGroup(g);
    };

    tbody.appendChild(tr);
  });
}

// TAB 3: Bulk Ledgers Grid
function setupBulkLedgersTab() {
  const btnAdd = document.getElementById("btn-bulk-ledger-add-row");
  if (btnAdd) {
    btnAdd.onclick = () => addBulkLedgerRow();
  }
  const btnSave = document.getElementById("btn-bulk-ledger-save");
  if (btnSave) {
    btnSave.onclick = () => saveBulkLedgers();
  }
}

function loadBulkLedgersRows(selectedGroupId) {
  const tbody = document.getElementById("bulk-ledgers-tbody");
  if (!tbody) return;
  tbody.innerHTML = "";

  let rowsToLoad = [];
  if (selectedGroupId === "ALL") {
    rowsToLoad = state.ledgers;
  } else if (selectedGroupId) {
    rowsToLoad = state.ledgers.filter(l => String(l.group_id) === String(selectedGroupId));
  }

  if (rowsToLoad.length > 0) {
    rowsToLoad.forEach(l => addBulkLedgerRow(l));
  }
  // Add 3 blank rows for quick addition
  for (let i = 0; i < 3; i++) {
    addBulkLedgerRow(null, selectedGroupId && selectedGroupId !== "ALL" ? selectedGroupId : null);
  }
}

function addBulkLedgerRow(data = null, defaultGroupId = null) {
  const tbody = document.getElementById("bulk-ledgers-tbody");
  if (!tbody) return;

  const rowIdx = tbody.children.length + 1;
  const tr = document.createElement("tr");
  tr.dataset.lid = data ? data.id : "";

  const nameVal = data ? data.name : "";
  const gidVal = data ? data.group_id : (defaultGroupId || (state.groups[0] ? state.groups[0].id : 1));
  const opBalVal = data ? (data.opening_balance || 0) : "0.00";
  const opTypeVal = data ? (data.opening_balance_type || "Dr") : "Dr";

  let groupOptions = "";
  state.groups.forEach(g => {
    groupOptions += `<option value="${g.id}" ${String(g.id) === String(gidVal) ? 'selected' : ''}>${htmlEscapeText(g.name)} (${htmlEscapeText(g.nature)})</option>`;
  });

  tr.innerHTML = `
    <td style="text-align: center; color: var(--text-muted); font-size: 11px;">${rowIdx}</td>
    <td>
      <input type="text" class="grid-input bulk-ledger-row-name" value="${htmlEscapeText(nameVal)}" placeholder="Ledger name..." autocomplete="off" />
    </td>
    <td>
      <select class="grid-input bulk-ledger-row-group">
        ${groupOptions}
      </select>
    </td>
    <td>
      <input type="number" step="0.01" class="grid-input bulk-ledger-row-opbal text-right" value="${opBalVal}" />
    </td>
    <td>
      <select class="grid-input bulk-ledger-row-optype">
        <option value="Dr" ${opTypeVal === 'Dr' ? 'selected' : ''}>Dr</option>
        <option value="Cr" ${opTypeVal === 'Cr' ? 'selected' : ''}>Cr</option>
      </select>
    </td>
    <td style="text-align: center;">
      <button type="button" class="grid-row-remove" title="Remove Row">&times;</button>
    </td>
  `;

  tr.querySelector(".grid-row-remove").onclick = () => tr.remove();
  tbody.appendChild(tr);
}

async function saveBulkLedgers() {
  const tbody = document.getElementById("bulk-ledgers-tbody");
  if (!tbody) return;

  const items = [];
  tbody.querySelectorAll("tr").forEach(tr => {
    const name = tr.querySelector(".bulk-ledger-row-name").value.trim();
    if (!name) return;
    const lid = tr.dataset.lid ? parseInt(tr.dataset.lid, 10) : null;
    const groupId = parseInt(tr.querySelector(".bulk-ledger-row-group").value, 10);
    const opBal = parseFloat(tr.querySelector(".bulk-ledger-row-opbal").value) || 0.0;
    const opType = tr.querySelector(".bulk-ledger-row-optype").value;

    items.push({
      id: lid,
      name: name,
      group_id: groupId,
      opening_balance: opBal,
      opening_balance_type: opType
    });
  });

  if (items.length === 0) {
    alert("No ledgers entered to save!");
    return;
  }

  try {
    const res = await fetch("/api/ledgers/bulk-manage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: items })
    });
    const result = await res.json();
    if (result.success) {
      alert(`Bulk Ledger Save Successful!\nCreated: ${result.created}, Updated: ${result.updated}`);
      await loadInitialData();
      renderMastersLedgersTab();
      switchMasterTab("tab-ledgers");
    } else {
      alert(`Error saving bulk ledgers: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to save bulk ledgers: ${err.message}`);
  }
}

// TAB 4: Bulk Groups Grid
function setupBulkGroupsTab() {
  const btnAdd = document.getElementById("btn-bulk-group-add-row");
  if (btnAdd) {
    btnAdd.onclick = () => addBulkGroupRow();
  }
  const btnSave = document.getElementById("btn-bulk-group-save");
  if (btnSave) {
    btnSave.onclick = () => saveBulkGroups();
  }
}

function loadBulkGroupsRows() {
  const tbody = document.getElementById("bulk-groups-tbody");
  if (!tbody) return;
  tbody.innerHTML = "";

  // Load existing groups
  state.groups.forEach(g => addBulkGroupRow(g));

  // Add 3 blank rows
  for (let i = 0; i < 3; i++) {
    addBulkGroupRow();
  }
}

function addBulkGroupRow(data = null) {
  const tbody = document.getElementById("bulk-groups-tbody");
  if (!tbody) return;

  const rowIdx = tbody.children.length + 1;
  const tr = document.createElement("tr");
  tr.dataset.gid = data ? data.id : "";

  const nameVal = data ? data.name : "";
  const natureVal = data ? data.nature : "Expenses";
  const parentIdVal = data ? (data.parent_id || "") : "";

  let parentOptions = '<option value="">-- Primary (Top Level) --</option>';
  state.groups.forEach(g => {
    if (!data || g.id !== data.id) {
      parentOptions += `<option value="${g.id}" ${String(g.id) === String(parentIdVal) ? 'selected' : ''}>${htmlEscapeText(g.name)} (${htmlEscapeText(g.nature)})</option>`;
    }
  });

  tr.innerHTML = `
    <td style="text-align: center; color: var(--text-muted); font-size: 11px;">${rowIdx}</td>
    <td>
      <input type="text" class="grid-input bulk-group-row-name" value="${htmlEscapeText(nameVal)}" placeholder="Group name..." autocomplete="off" />
    </td>
    <td>
      <select class="grid-input bulk-group-row-nature">
        <option value="Expenses" ${natureVal === 'Expenses' ? 'selected' : ''}>Expenses</option>
        <option value="Income" ${natureVal === 'Income' ? 'selected' : ''}>Income</option>
        <option value="Assets" ${natureVal === 'Assets' ? 'selected' : ''}>Assets</option>
        <option value="Liabilities" ${natureVal === 'Liabilities' ? 'selected' : ''}>Liabilities</option>
      </select>
    </td>
    <td>
      <select class="grid-input bulk-group-row-parent">
        ${parentOptions}
      </select>
    </td>
    <td style="text-align: center;">
      <button type="button" class="grid-row-remove" title="Remove Row">&times;</button>
    </td>
  `;

  tr.querySelector(".grid-row-remove").onclick = () => tr.remove();
  tbody.appendChild(tr);
}

async function saveBulkGroups() {
  const tbody = document.getElementById("bulk-groups-tbody");
  if (!tbody) return;

  const items = [];
  tbody.querySelectorAll("tr").forEach(tr => {
    const name = tr.querySelector(".bulk-group-row-name").value.trim();
    if (!name) return;
    const gid = tr.dataset.gid ? parseInt(tr.dataset.gid, 10) : null;
    const nature = tr.querySelector(".bulk-group-row-nature").value;
    const parentVal = tr.querySelector(".bulk-group-row-parent").value;
    const parentId = parentVal ? parseInt(parentVal, 10) : null;

    items.push({
      id: gid,
      name: name,
      nature: nature,
      parent_id: parentId
    });
  });

  if (items.length === 0) {
    alert("No groups entered to save!");
    return;
  }

  try {
    const res = await fetch("/api/groups/bulk-manage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: items })
    });
    const result = await res.json();
    if (result.success) {
      alert(`Bulk Group Save Successful!\nCreated: ${result.created}, Updated: ${result.updated}`);
      await loadInitialData();
      renderMastersGroupsTab();
      switchMasterTab("tab-groups");
    } else {
      alert(`Error saving bulk groups: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to save bulk groups: ${err.message}`);
  }
}

// --- Delete Handlers ---

async function deleteLedger(ledger) {
  if (ledger.voucher_count > 0) {
    alert(`Cannot delete ledger "${ledger.name}":\n${ledger.voucher_count} transaction entries are linked to this ledger.\n\nPlease delete the associated vouchers first before deleting this ledger.`);
    return;
  }

  if (!confirm(`Are you sure you want to delete ledger "${ledger.name}"?\nThis cannot be undone.`)) {
    return;
  }

  try {
    const res = await fetch("/api/ledgers/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: ledger.id })
    });
    const result = await res.json();
    if (result.success) {
      alert(`Ledger "${ledger.name}" was successfully deleted!`);
      await loadInitialData();
      renderMastersLedgersTab();
    } else {
      alert(`Error: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to delete ledger: ${err.message}`);
  }
}

async function deleteGroup(group) {
  if (group.ledger_count > 0) {
    alert(`Cannot delete group "${group.name}":\n${group.ledger_count} ledgers are currently classified under this group.\n\nPlease reclassify those ledgers to another group first.`);
    return;
  }

  if (group.child_group_count > 0) {
    alert(`Cannot delete group "${group.name}":\n${group.child_group_count} sub-groups are defined under this parent group.`);
    return;
  }

  if (!confirm(`Are you sure you want to delete group "${group.name}"?`)) {
    return;
  }

  try {
    const res = await fetch("/api/groups/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: group.id })
    });
    const result = await res.json();
    if (result.success) {
      alert(`Group "${group.name}" was successfully deleted!`);
      await loadInitialData();
      renderMastersGroupsTab();
    } else {
      alert(`Error: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to delete group: ${err.message}`);
  }
}

// --- Instant Ledger Creation & Edit Modal (Alt+C) ---

function openModal(editLedger = null) {
  const modal = document.getElementById("modal-quick-ledger");
  modal.classList.add("active");

  const titleEl = modal.querySelector(".modal-title-group h3");
  const subEl = modal.querySelector(".modal-subtitle");
  const saveBtn = document.getElementById("btn-modal-save");

  if (editLedger) {
    state.editingLedgerId = editLedger.id;
    if (titleEl) titleEl.textContent = `Edit Ledger: ${editLedger.name}`;
    if (subEl) subEl.textContent = "Modify Master Configuration";
    if (saveBtn) saveBtn.textContent = "Update Ledger (Enter)";

    document.getElementById("modal-ledger-name").value = editLedger.name;
    document.getElementById("modal-ledger-group").value = editLedger.group_id;
    document.getElementById("modal-ledger-opbal").value = editLedger.opening_balance || 0;
    document.getElementById("modal-ledger-optype").value = editLedger.opening_balance_type || "Dr";
  } else {
    state.editingLedgerId = null;
    if (titleEl) titleEl.textContent = "Create New Ledger";
    if (subEl) subEl.textContent = "Instant Master Creation (Alt+C)";
    if (saveBtn) saveBtn.textContent = "Create Ledger (Enter)";

    document.getElementById("modal-ledger-name").value = "";
    document.getElementById("modal-ledger-opbal").value = "0.00";
    document.getElementById("modal-ledger-optype").value = "Dr";
  }

  setTimeout(() => document.getElementById("modal-ledger-name").focus(), 100);
}

function closeModal() {
  document.getElementById("modal-quick-ledger").classList.remove("active");
  state.editingLedgerId = null;
}

function setupModalEvents() {
  document.getElementById("btn-close-modal").onclick = closeModal;
  document.getElementById("btn-modal-cancel").onclick = closeModal;
  document.getElementById("btn-modal-save").onclick = saveModalLedger;

  const btnCloseGroup = document.getElementById("btn-close-group-modal");
  if (btnCloseGroup) btnCloseGroup.onclick = closeGroupModal;

  const btnCancelGroup = document.getElementById("btn-group-modal-cancel");
  if (btnCancelGroup) btnCancelGroup.onclick = closeGroupModal;

  const btnSaveGroup = document.getElementById("btn-group-modal-save");
  if (btnSaveGroup) btnSaveGroup.onclick = saveModalGroup;

  // Header Top Buttons & Triggers
  const btnTopCash = document.getElementById("top-btn-cash-verification");
  if (btnTopCash) btnTopCash.onclick = openCashVerificationModal;

  const btnTopSync = document.getElementById("top-btn-sync-xml");
  if (btnTopSync) btnTopSync.onclick = openSyncXmlModal;

  const btnTopLogs = document.getElementById("top-btn-logs");
  if (btnTopLogs) btnTopLogs.onclick = openActivityLogsModal;

  const showTs = isTimestampVisible();
  const dbTsCb = document.getElementById("daybook-show-ts");
  const stTsCb = document.getElementById("stmt-show-ts");
  if (dbTsCb) {
    dbTsCb.checked = showTs;
    dbTsCb.onchange = () => setTimestampVisible(dbTsCb.checked);
  }
  if (stTsCb) {
    stTsCb.checked = showTs;
    stTsCb.onchange = () => setTimestampVisible(stTsCb.checked);
  }

  const btnCloseLogs = document.getElementById("btn-close-logs-modal");
  if (btnCloseLogs) btnCloseLogs.onclick = () => document.getElementById("modal-activity-logs").classList.remove("active");

  const logsSearch = document.getElementById("logs-search-input");
  if (logsSearch) logsSearch.oninput = renderActivityLogsList;

  const btnLogsExport = document.getElementById("btn-logs-export-json");
  if (btnLogsExport) btnLogsExport.onclick = () => { window.location.href = "/api/logs/export"; };

  const btnLogsClear = document.getElementById("btn-logs-archive-clear");
  if (btnLogsClear) {
    btnLogsClear.onclick = async () => {
      if (!confirm("Archive current logs to a timestamped JSON file and clear active logs?")) return;
      const res = await fetch("/api/logs/clear", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ archive: true })
      });
      const data = await res.json();
      if (data.success) {
        alert(`✓ Archived ${data.archived_count} logs${data.archive_file ? ` to ${data.archive_file}` : ""}!`);
        await loadActivityLogs();
      }
    };
  }

  const btnOpenCashVerif = document.getElementById("btn-open-cash-verification");
  if (btnOpenCashVerif) btnOpenCashVerif.onclick = openCashVerificationModal;
}

async function saveModalLedger() {
  const name = document.getElementById("modal-ledger-name").value.trim();
  const groupId = parseInt(document.getElementById("modal-ledger-group").value, 10);
  const opBal = parseFloat(document.getElementById("modal-ledger-opbal").value) || 0;
  const opType = document.getElementById("modal-ledger-optype").value;

  if (!name) {
    alert("Please enter a ledger name!");
    document.getElementById("modal-ledger-name").focus();
    return;
  }

  const endpoint = state.editingLedgerId ? "/api/ledgers/update" : "/api/ledgers";
  const payload = {
    name: name,
    group_id: groupId,
    opening_balance: opBal,
    opening_balance_type: opType
  };
  if (state.editingLedgerId) {
    payload.id = state.editingLedgerId;
  }

  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await res.json();
    if (result.success) {
      alert(`Ledger "${name}" ${state.editingLedgerId ? 'updated' : 'created'} successfully!`);
      closeModal();
      await loadInitialData();

      if (state.currentScreen === "screen-ledgers") {
        renderMastersLedgersTab();
      }
    } else {
      alert(`Error saving ledger: ${result.error}`);
    }
  } catch (err) {
    alert(`Failed to save ledger: ${err.message}`);
  }
}

// --- Instant Group Creation & Edit Modal (Alt+G) ---

function openGroupModal(editGroup = null, parentSuggestedId = null) {
  const modal = document.getElementById("modal-quick-group");
  if (!modal) return;
  modal.classList.add("active");

  const titleEl = modal.querySelector(".modal-title-group h3");
  const subEl = modal.querySelector(".modal-subtitle");
  const saveBtn = document.getElementById("btn-group-modal-save");

  if (editGroup && editGroup.name) {
    state.editingGroupId = editGroup.id;
    if (titleEl) titleEl.textContent = `Edit Group: ${editGroup.name}`;
    if (subEl) subEl.textContent = "Modify Group Master";
    if (saveBtn) saveBtn.textContent = "Update Group (Enter)";

    document.getElementById("modal-group-name").value = editGroup.name;
    document.getElementById("modal-group-nature").value = editGroup.nature || "Expenses";
    populateGroupParentDropdown(editGroup.parent_id, editGroup.id);
  } else {
    state.editingGroupId = null;
    if (titleEl) titleEl.textContent = "Create New Group";
    if (subEl) subEl.textContent = "Master Classification (Alt+G)";
    if (saveBtn) saveBtn.textContent = "Create Group (Enter)";

    document.getElementById("modal-group-name").value = "";
    document.getElementById("modal-group-nature").value = "Expenses";
    populateGroupParentDropdown(parentSuggestedId);
  }

  setTimeout(() => document.getElementById("modal-group-name").focus(), 100);
}

function closeGroupModal() {
  const modal = document.getElementById("modal-quick-group");
  if (modal) modal.classList.remove("active");
  state.editingGroupId = null;
}

function populateGroupParentDropdown(selectedId = null, excludeGroupId = null) {
  const sel = document.getElementById("modal-group-parent");
  if (!sel) return;
  sel.innerHTML = `<option value="">-- Primary (Top Level) --</option>`;
  const groups = state.groups || [];
  const excluded = new Set();
  if (excludeGroupId != null) {
    const parents = [excludeGroupId];
    excluded.add(excludeGroupId);
    for (const parent of parents) {
      groups.forEach(group => {
        if (group.parent_id === parent && !excluded.has(group.id)) {
          excluded.add(group.id);
          parents.push(group.id);
        }
      });
    }
  }
  groups.forEach(g => {
    if (!excluded.has(g.id)) {
      const opt = document.createElement("option");
      opt.value = g.id;
      opt.textContent = `${g.name} (${g.nature})`;
      if (selectedId && g.id === selectedId) opt.selected = true;
      sel.appendChild(opt);
    }
  });
}

async function saveModalGroup() {
  const name = document.getElementById("modal-group-name").value.trim();
  const nature = document.getElementById("modal-group-nature").value;
  const parentVal = document.getElementById("modal-group-parent").value;
  const parentId = parentVal ? parseInt(parentVal, 10) : null;

  if (!name) {
    alert("Please enter a group name!");
    document.getElementById("modal-group-name").focus();
    return;
  }

  const endpoint = state.editingGroupId ? "/api/groups/update" : "/api/groups";
  const payload = {
    name: name,
    nature: nature,
    parent_id: parentId
  };
  if (state.editingGroupId) {
    payload.id = state.editingGroupId;
  }

  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await res.json();
    if (result.success) {
      alert(`Group "${name}" ${state.editingGroupId ? 'updated' : 'created'} successfully!`);
      closeGroupModal();
      await loadInitialData();

      if (state.currentScreen === "screen-ledgers") {
        renderMastersGroupsTab();
      }
    } else {
      alert(`Error saving group: ${result.error || "Unknown error"}`);
    }
  } catch (err) {
    alert(`Failed to save group: ${err.message}`);
  }
}

// --- Smart Tally XML Sync Modal ---

function openSyncXmlModal() {
  const modal = document.getElementById("modal-sync-xml");
  if (!modal) return;
  modal.classList.add("active");

  const card = document.getElementById("sync-result-card");
  if (card) card.style.display = "none";
  const customInput = document.getElementById("sync-custom-filename");
  if (customInput) customInput.value = "";

  loadAvailableXmlFiles();

  const closeBtn = document.getElementById("btn-close-sync-modal");
  if (closeBtn) closeBtn.onclick = closeSyncXmlModal;
  const footerCloseBtn = document.getElementById("btn-close-sync-footer");
  if (footerCloseBtn) footerCloseBtn.onclick = closeSyncXmlModal;

  const startCustomBtn = document.getElementById("btn-start-sync-custom");
  if (startCustomBtn) {
    startCustomBtn.onclick = () => {
      const fn = document.getElementById("sync-custom-filename").value.trim();
      if (fn) triggerXmlSync(fn);
    };
  }
}

function closeSyncXmlModal() {
  const modal = document.getElementById("modal-sync-xml");
  if (modal) modal.classList.remove("active");
}

async function loadAvailableXmlFiles() {
  const listEl = document.getElementById("sync-xml-files-list");
  if (!listEl) return;
  listEl.innerHTML = `<div style="color: var(--text-muted); font-size: 12px; padding: 6px;">Scanning project files...</div>`;

  try {
    const res = await fetch("/api/available-xml-files");
    const files = await res.json();
    listEl.innerHTML = "";

    if (!files || files.length === 0) {
      listEl.innerHTML = `<div style="color: var(--text-muted); font-size: 12px; padding: 6px;">No .xml files found in project root. Place your Tally XML file into the project folder.</div>`;
      return;
    }

    files.forEach(f => {
      const item = document.createElement("div");
      item.style.cssText = "display: flex; justify-content: space-between; align-items: center; background: var(--bg-card); border: 1px solid var(--border-subtle); border-radius: 8px; padding: 8px 12px;";
      item.innerHTML = `
        <div>
          <strong style="color: var(--text-main); font-size: 13px;">${htmlEscapeText(f.name)}</strong>
          <span style="font-size: 11px; color: var(--text-muted); margin-left: 8px;">(${f.size_kb} KB, modified: ${f.modified})</span>
        </div>
        <button type="button" class="btn-primary" style="padding: 4px 12px; font-size: 12px;">Sync This</button>
      `;
      item.querySelector("button").onclick = () => triggerXmlSync(f.name);
      listEl.appendChild(item);
    });
  } catch (err) {
    listEl.innerHTML = `<div style="color: var(--amt-neg); font-size: 12px;">Failed to list XML files: ${htmlEscapeText(err.message)}</div>`;
  }
}

async function triggerXmlSync(filename) {
  const card = document.getElementById("sync-result-card");
  const titleEl = document.getElementById("sync-result-title");
  if (card && titleEl) {
    card.style.display = "block";
    titleEl.textContent = `Syncing "${filename}"... Please wait.`;
  }

  try {
    const res = await fetch("/api/sync-xml", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: filename })
    });
    const result = await res.json();

    if (result.success) {
      if (titleEl) titleEl.textContent = `✓ Sync Complete: ${result.file}`;
      document.getElementById("sync-count-inserted").textContent = result.inserted;
      document.getElementById("sync-count-updated").textContent = result.updated;
      document.getElementById("sync-count-skipped").textContent = result.skipped_duplicates;
      document.getElementById("sync-result-meta").textContent = `Processed ${result.total_read} vouchers spanning ${result.date_range}.`;

      // Refresh global app data
      await loadInitialData();
    } else {
      if (titleEl) titleEl.textContent = `Error: ${result.error || 'Failed to sync'}`;
    }
  } catch (err) {
    if (titleEl) titleEl.textContent = `Error: ${err.message}`;
  }
}

// --- Screen 9: Settings & Data Management (Export / Import / Backup) ---

let currentSyncEntries = [];
let currentFilterStatus = "all";
let stagedFile = null;
let liveTallyView = null;

function openLiveTallyScreen() {
  switchScreen("screen-live-tally", "Live Tally");
  liveTallyView ||= createLiveTallyView();
  liveTallyView.open();
}

function openSettingsScreen(initialTab = "tab-settings-backup") {
  switchScreen("screen-settings", "Settings & Data Management");
  setupSettingsTabs(initialTab);
  setupGeneralSettingsHandlers();
  setupExportHandlers();
  setupImportFileHandlers();
  setupDbRestoreAndEraseHandlers();
}

function setupGeneralSettingsHandlers() {
  const chk = document.getElementById("setting-include-opening-balances");
  if (chk) {
    chk.checked = localStorage.getItem("esamsara_include_opening_balances") === "true";
    chk.onchange = async () => {
      localStorage.setItem("esamsara_include_opening_balances", chk.checked ? "true" : "false");
      await loadInitialData();
    };
  }
}

function setupSettingsTabs(initialTab) {
  document.querySelectorAll("#screen-settings .master-tab-btn").forEach(btn => {
    btn.onclick = () => {
      const tabId = btn.dataset.tab;
      document.querySelectorAll("#screen-settings .master-tab-btn").forEach(b => b.classList.toggle("active", b === btn));
      document.querySelectorAll("#screen-settings .master-tab-content").forEach(c => c.classList.toggle("active", c.id === tabId));
    };
  });
  const initBtnId = initialTab === "tab-settings-general"
    ? "tab-btn-settings-general"
    : (initialTab === "tab-settings-handover" ? "tab-btn-settings-handover" : "tab-btn-settings-backup");
  const initBtn = document.getElementById(initBtnId);
  if (initBtn) initBtn.click();
}

function maskAccountNumber(raw) {
  const s = String(raw || "").trim();
  if (!s || s.length <= 4) return s;
  return "XXXXX" + s.slice(-4);
}

function renderMaskedAccountHtml(raw) {
  const s = String(raw || "").trim();
  if (!s) return "—";
  if (s.length <= 4) return htmlEscapeText(s);
  const masked = maskAccountNumber(s);
  return `<span class="masked-acct-wrap" style="white-space:nowrap;">`
    + `<span class="masked-acct-val" data-full="${htmlEscapeText(s)}" data-masked="${htmlEscapeText(masked)}" data-revealed="0">${htmlEscapeText(masked)}</span>`
    + `<button type="button" class="btn-action-icon btn-toggle-acct" title="Show full account number" style="margin-left:5px; padding:1px 4px; font-size:11px; opacity:0.75; vertical-align:middle;">👁</button>`
    + `</span>`;
}

document.addEventListener("click", (e) => {
  const btn = e.target.closest(".btn-toggle-acct");
  if (!btn) return;
  e.stopPropagation();
  const wrap = btn.closest(".masked-acct-wrap");
  const valEl = wrap ? wrap.querySelector(".masked-acct-val") : null;
  if (!valEl) return;
  const revealed = valEl.dataset.revealed === "1";
  valEl.dataset.revealed = revealed ? "0" : "1";
  valEl.textContent = revealed ? valEl.dataset.masked : valEl.dataset.full;
  btn.textContent = revealed ? "👁" : "🙈";
  btn.title = revealed ? "Show full account number" : "Hide account number";
});

function setupExportHandlers() {
  const btnXml = document.getElementById("btn-export-tally-xml");
  if (btnXml) {
    btnXml.onclick = () => {
      const yr = document.getElementById("export-xml-year")?.value || "";
      const fromDate = document.getElementById("export-xml-from-date")?.value || "";
      const toDate = document.getElementById("export-xml-to-date")?.value || "";
      const company = document.getElementById("export-xml-company")?.value?.trim() || "Srikanth(2023-26)";
      const params = new URLSearchParams();
      if (yr) params.set("year", yr);
      if (fromDate) params.set("from_date", fromDate);
      if (toDate) params.set("to_date", toDate);
      if (company) params.set("company", company);
      window.location.href = `/api/backup/export/tally-xml?${params.toString()}`;
    };
  }

  const btnCsv = document.getElementById("btn-export-csv");
  if (btnCsv) {
    btnCsv.onclick = () => {
      window.location.href = "/api/backup/export/csv";
    };
  }

  const btnMobileMasters = document.getElementById("btn-export-mobile-masters");
  if (btnMobileMasters) {
    btnMobileMasters.onclick = () => {
      window.location.href = "/api/backup/export/mobile-masters";
    };
  }

  const btnDb = document.getElementById("btn-export-db");
  if (btnDb) {
    btnDb.onclick = () => {
      window.location.href = "/api/backup/export/db";
    };
  }
}

function setupImportFileHandlers() {
  const dropZone = document.getElementById("file-drop-zone");
  const fileInput = document.getElementById("file-input-tally");
  const browseBtn = document.getElementById("btn-browse-file");
  const runBtn = document.getElementById("btn-run-file-sync");

  if (!dropZone || !fileInput) return;

  if (browseBtn) browseBtn.onclick = (e) => { e.stopPropagation(); fileInput.click(); };
  dropZone.onclick = () => fileInput.click();

  dropZone.ondragover = (e) => { e.preventDefault(); dropZone.classList.add("dragover"); };
  dropZone.ondragleave = () => dropZone.classList.remove("dragover");
  dropZone.ondrop = (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleSelectedFile(e.dataTransfer.files[0]);
    }
  };

  fileInput.onchange = (e) => {
    if (fileInput.files && fileInput.files.length > 0) {
      handleSelectedFile(fileInput.files[0]);
    }
  };

  if (runBtn) {
    runBtn.onclick = () => processStagedFile();
  }

  document.querySelectorAll(".filter-pill").forEach(pill => {
    pill.onclick = () => {
      document.querySelectorAll(".filter-pill").forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      currentFilterStatus = pill.dataset.filter || "all";
      renderSyncEntriesTable();
    };
  });

  const searchInput = document.getElementById("sync-entries-search");
  if (searchInput) {
    searchInput.oninput = () => renderSyncEntriesTable();
  }
}

function renderSmartSyncReport(result) {
  document.getElementById("settings-sync-report").style.display = "block";
  document.getElementById("report-heading").textContent = `✓ Sync Complete: ${result.file}`;
  document.getElementById("stat-total-read").textContent = result.total_read;
  document.getElementById("stat-inserted").textContent = result.inserted;
  document.getElementById("stat-updated").textContent = result.updated;
  document.getElementById("stat-skipped").textContent = result.skipped_duplicates;
  document.getElementById("stat-date-range").textContent = result.date_range;
  currentSyncEntries = result.entries || [];
  document.getElementById("count-all").textContent = currentSyncEntries.length;
  document.getElementById("count-inserted").textContent = result.inserted;
  document.getElementById("count-updated").textContent = result.updated;
  document.getElementById("count-skipped").textContent = result.skipped_duplicates;
  renderSyncEntriesTable();
}

function handleSelectedFile(file) {
  stagedFile = file;
  const banner = document.getElementById("selected-file-banner");
  const nameEl = document.getElementById("selected-file-name");
  const sizeEl = document.getElementById("selected-file-size");

  if (banner && nameEl && sizeEl) {
    banner.style.display = "flex";
    nameEl.textContent = file.name;
    sizeEl.textContent = `${(file.size / 1024).toFixed(1)} KB`;
  }
}

async function processStagedFile() {
  if (!stagedFile) {
    alert("Please select an XML, CSV, or .db file first!");
    return;
  }

  const importFile = stagedFile;
  const fnLower = importFile.name.toLowerCase();
  if (fnLower.endsWith(".db") || fnLower.endsWith(".sqlite") || fnLower.endsWith(".sqlite3")) {
    openRestoreDbModal(stagedFile);
    return;
  }

  const runBtn = document.getElementById("btn-run-file-sync");
  const reportSection = document.getElementById("settings-sync-report");
  const headingEl = document.getElementById("report-heading");

  if (runBtn) {
    runBtn.disabled = true;
    runBtn.textContent = "Processing & Syncing...";
  }
  if (reportSection) reportSection.style.display = "block";
  if (headingEl) headingEl.textContent = `Processing "${stagedFile.name}"... Please wait.`;

  try {
    const fileReader = new FileReader();
    fileReader.onload = async () => {
      try {
        const res = await fetch("/api/backup/import-xml", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            filename: importFile.name,
            data_base64: fileReader.result.split(",", 2)[1]
          })
        });
        const result = await res.json();

        if (result.success) {
          renderSmartSyncReport(result);
          await loadInitialData();
        } else {
          if (headingEl) headingEl.textContent = `Error: ${result.error || "Sync failed"}`;
        }
      } catch (err) {
        if (headingEl) headingEl.textContent = `Error: ${err.message}`;
      } finally {
        if (runBtn) {
          runBtn.disabled = false;
          runBtn.textContent = "⚡ Start Smart Sync";
        }
      }
    };
    fileReader.onerror = () => {
      if (headingEl) headingEl.textContent = "Could not read " + importFile.name;
      if (runBtn) {
        runBtn.disabled = false;
        runBtn.textContent = "⚡ Start Smart Sync";
      }
    };
    fileReader.readAsDataURL(importFile);
  } catch (err) {
    if (headingEl) headingEl.textContent = `Failed to read file: ${err.message}`;
    if (runBtn) {
      runBtn.disabled = false;
      runBtn.textContent = "⚡ Start Smart Sync";
    }
  }
}

function renderSyncEntriesTable() {
  const tbody = document.getElementById("sync-entries-tbody");
  if (!tbody) return;
  tbody.innerHTML = "";

  const q = (document.getElementById("sync-entries-search")?.value || "").toLowerCase().trim();

  let filtered = currentSyncEntries;
  if (currentFilterStatus !== "all") {
    filtered = filtered.filter(e => e.status === currentFilterStatus);
  }
  if (q) {
    filtered = filtered.filter(e =>
      e.party.toLowerCase().includes(q) ||
      e.voucher_type.toLowerCase().includes(q) ||
      e.voucher_number.toLowerCase().includes(q) ||
      (e.narration && e.narration.toLowerCase().includes(q))
    );
  }

  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 18px;">No entries matching this filter.</td></tr>';
    return;
  }

  filtered.slice(0, 300).forEach(e => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="color: var(--text-muted); font-size: 12px;">${htmlEscapeText(e.date)}</td>
      <td><span class="type-pill ${htmlEscapeText(e.voucher_type)}">${htmlEscapeText(e.voucher_type)}</span></td>
      <td style="font-family: var(--font-mono); color: var(--text-secondary);">#${htmlEscapeText(e.voucher_number)}</td>
      <td>
        <strong style="color: var(--text-main); font-size: 13px;">${htmlEscapeText(e.party)}</strong>
        ${e.narration ? `<div style="font-size: 11px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 250px;">${htmlEscapeText(e.narration)}</div>` : ''}
      </td>
      <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); color: var(--text-main);">
        ₹ ${e.amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
      </td>
      <td style="text-align: center;">
        <span class="sync-status-badge ${htmlEscapeText(e.status)}" title="${htmlEscapeText(e.reason || e.status)}">${htmlEscapeText(e.status)}</span>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

// --- Dropdown & Autocomplete Helpers ---

function closeAllDropdowns() {
  document.querySelectorAll(".dropdown-list").forEach(d => {
    d.style.display = "none";
  });
}

function setupAutocomplete(inputEl, dropdownEl, getCandidates, onSelect) {
  let activeIndex = -1;

  function renderList() {
    closeAllDropdowns();
    const q = inputEl.value.trim().toLowerCase();
    const candidates = getCandidates().filter(c => c.name.toLowerCase().includes(q));

    dropdownEl.innerHTML = "";
    if (candidates.length === 0) {
      dropdownEl.style.display = "none";
      return;
    }

    candidates.slice(0, 15).forEach((c, idx) => {
      const item = document.createElement("div");
      item.className = "dropdown-item";
      if (idx === activeIndex) item.classList.add("selected");
      item.innerHTML = `
        <span class="d-name"><strong>${htmlEscapeText(c.name)}</strong></span>
        <span class="d-group">${htmlEscapeText(c.group_name || "")}</span>
      `;
      item.onmousedown = (e) => {
        e.preventDefault();
        onSelect(c);
        dropdownEl.style.display = "none";
      };
      dropdownEl.appendChild(item);
    });

    dropdownEl.style.display = "block";
  }

  inputEl.addEventListener("input", () => {
    activeIndex = 0;
    renderList();
  });

  inputEl.addEventListener("focus", () => {
    closeAllDropdowns();
    activeIndex = 0;
    renderList();
  });

  inputEl.addEventListener("blur", () => {
    setTimeout(() => {
      dropdownEl.style.display = "none";
    }, 150);
  });

  inputEl.addEventListener("keydown", (e) => {
    const items = dropdownEl.querySelectorAll(".dropdown-item");
    const isVisible = dropdownEl.style.display === "block" && items.length > 0;

    if (e.key === "ArrowDown") {
      if (!isVisible) {
        activeIndex = 0;
        renderList();
        return;
      }
      e.preventDefault();
      activeIndex = (activeIndex + 1) % items.length;
      highlightItem(items);
    } else if (e.key === "ArrowUp") {
      if (!isVisible) return;
      e.preventDefault();
      activeIndex = (activeIndex - 1 + items.length) % items.length;
      highlightItem(items);
    } else if (e.key === "Enter" || e.key === "Tab") {
      if (isVisible && activeIndex >= 0 && activeIndex < items.length) {
        e.preventDefault();
        const q = inputEl.value.trim().toLowerCase();
        const filtered = getCandidates().filter(c => c.name.toLowerCase().includes(q));
        if (filtered[activeIndex]) {
          onSelect(filtered[activeIndex]);
        }
        dropdownEl.style.display = "none";
      }
    } else if (e.key === "Escape") {
      if (isVisible) {
        e.preventDefault();
        e.stopPropagation();
        dropdownEl.style.display = "none";
      }
    }
  });

  function highlightItem(items) {
    items.forEach((it, i) => {
      it.classList.toggle("selected", i === activeIndex);
      if (i === activeIndex) it.scrollIntoView({ block: "nearest" });
    });
  }

  document.addEventListener("click", (e) => {
    if (!inputEl.contains(e.target) && !dropdownEl.contains(e.target)) {
      dropdownEl.style.display = "none";
    }
  });
}

function filterTableRows(rowSelector, query) {
  const q = query.trim().toLowerCase();
  document.querySelectorAll(rowSelector).forEach(tr => {
    const text = tr.textContent.toLowerCase();
    tr.style.display = text.includes(q) ? "" : "none";
  });
}




// --- Physical Cash Verification & Denomination Counter ---

// CASH_DENOMINATIONS moved to top

let cashVerifState = {
  date: "",
  systemBalance: 0.0,
  physicalTotal: 0.0,
  difference: 0.0,
  denominations: {}
};

function initCashVerificationModal() {
  const tbody = document.getElementById("denom-rows-body");
  if (!tbody) return;
  if (tbody.children.length > 0) return; // already initialized
  tbody.innerHTML = "";

  CASH_DENOMINATIONS.forEach(d => {
    const tr = document.createElement("tr");
    const isCoins = d.val === "coins";
    tr.innerHTML = `
      <td>
        <div style="display: flex; align-items: center; gap: 8px;">
          <span style="font-weight: 700; color: ${isCoins ? 'var(--text-muted)' : 'var(--primary-color)'}; font-size: 13.5px;">${d.label}</span>
        </div>
      </td>
      <td style="text-align: center;">
        <input type="number" min="0" ${isCoins ? 'step="0.5"' : 'step="1"'} 
               class="form-control denom-input" data-denom="${d.val}" 
               placeholder="0" style="width: 110px; margin: 0 auto;" />
      </td>
      <td style="text-align: right; font-family: var(--font-mono); font-weight: 700; color: var(--text-main);" id="denom-subtotal-${d.val}">
        ₹ 0.00
      </td>
    `;
    tbody.appendChild(tr);
  });

  // Attach live calculation to inputs
  tbody.querySelectorAll(".denom-input").forEach(input => {
    input.addEventListener("input", calculateCashVerification);
    input.addEventListener("keyup", (e) => {
      if (e.key === "Enter") {
        // Focus next denom input
        const all = Array.from(tbody.querySelectorAll(".denom-input"));
        const idx = all.indexOf(input);
        if (idx !== -1 && idx < all.length - 1) {
          all[idx + 1].focus();
          all[idx + 1].select();
        }
      }
    });
  });

  // Date change handler
  const dateInput = document.getElementById("cash-verif-date");
  if (dateInput) {
    dateInput.addEventListener("change", () => {
      loadCashBalanceForVerification(dateInput.value);
    });
  }

  // Modal Close
  const closeBtn = document.getElementById("btn-close-cash-verification-modal");
  if (closeBtn) closeBtn.onclick = closeCashVerificationModal;

  const modal = document.getElementById("modal-cash-verification");
  if (modal) {
    modal.onclick = (e) => {
      if (e.target === modal) closeCashVerificationModal();
    };
  }

  // Tab switching
  const tabCounter = document.getElementById("tab-btn-cash-counter");
  const tabHistory = document.getElementById("tab-btn-cash-history");
  const viewCounter = document.getElementById("view-cash-counter");
  const viewHistory = document.getElementById("view-cash-history");

  if (tabCounter && tabHistory) {
    tabCounter.onclick = () => {
      tabCounter.classList.add("active");
      tabHistory.classList.remove("active");
      viewCounter.style.display = "block";
      viewHistory.style.display = "none";
    };
    tabHistory.onclick = () => {
      tabHistory.classList.add("active");
      tabCounter.classList.remove("active");
      viewCounter.style.display = "none";
      viewHistory.style.display = "block";
      loadCashVerificationHistory();
    };
  }

  // Buttons
  const btnSave = document.getElementById("btn-save-cash-verif");
  if (btnSave) btnSave.onclick = saveCashVerificationRecord;

  const btnCopy = document.getElementById("btn-copy-cash-verif");
  if (btnCopy) btnCopy.onclick = copyCashVerificationSlip;

  const btnReset = document.getElementById("btn-reset-cash-verif");
  if (btnReset) btnReset.onclick = resetCashVerificationInputs;
}

async function openCashVerificationModal() {
  initCashVerificationModal();
  const modal = document.getElementById("modal-cash-verification");
  if (!modal) return;

  const dateInput = document.getElementById("cash-verif-date");
  const today = new Date().toISOString().split("T")[0];
  if (dateInput && !dateInput.value) {
    dateInput.value = today;
  }
  const curDate = dateInput ? dateInput.value : today;

  modal.classList.add("active");

  // Show Counter tab by default
  const tabCounter = document.getElementById("tab-btn-cash-counter");
  if (tabCounter) tabCounter.click();

  await loadCashBalanceForVerification(curDate);
}

function closeCashVerificationModal() {
  const modal = document.getElementById("modal-cash-verification");
  if (modal) modal.classList.remove("active");
}

async function loadCashBalanceForVerification(dateStr) {
  try {
    const res = await fetch(`/api/cash-balance?date=${dateStr}`);
    const data = await res.json();
    cashVerifState.date = dateStr;
    cashVerifState.systemBalance = data.balance || 0.0;

    const sysBalEl = document.getElementById("cash-verif-sys-bal");
    const compSysEl = document.getElementById("cash-verif-comp-sys");
    const formatted = `₹ ${Math.abs(data.balance).toLocaleString("en-IN", { minimumFractionDigits: 2 })} ${data.balance >= 0 ? "Dr" : "Cr"}`;

    if (sysBalEl) sysBalEl.textContent = formatted;
    if (compSysEl) compSysEl.textContent = formatted;

    calculateCashVerification();
  } catch (err) {
    console.error("Failed to fetch cash balance:", err);
  }
}

function calculateCashVerification() {
  let physicalTotal = 0.0;
  let totalNotes = 0;
  const denoms = {};

  CASH_DENOMINATIONS.forEach(d => {
    const input = document.querySelector(`.denom-input[data-denom="${d.val}"]`);
    const count = input ? parseFloat(input.value) || 0 : 0;
    denoms[d.val] = count;

    let lineAmt = 0.0;
    if (d.val === "coins") {
      lineAmt = count;
    } else {
      lineAmt = count * d.val;
      totalNotes += Math.floor(count);
    }
    physicalTotal += lineAmt;

    const subEl = document.getElementById(`denom-subtotal-${d.val}`);
    if (subEl) {
      subEl.textContent = lineAmt > 0 
        ? `₹ ${lineAmt.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
        : "₹ 0.00";
    }
  });

  cashVerifState.physicalTotal = physicalTotal;
  cashVerifState.denominations = denoms;

  const diff = Math.round((physicalTotal - cashVerifState.systemBalance) * 100) / 100;
  cashVerifState.difference = diff;

  // Update UI Elements
  const physTotalEl = document.getElementById("cash-verif-physical-total");
  const compPhysEl = document.getElementById("cash-verif-comp-phys");
  const notesSummaryEl = document.getElementById("cash-verif-notes-summary");
  const diffBox = document.getElementById("cash-verif-diff-box");

  const formattedPhys = `₹ ${physicalTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
  if (physTotalEl) physTotalEl.textContent = formattedPhys;
  if (compPhysEl) compPhysEl.textContent = formattedPhys;
  if (notesSummaryEl) notesSummaryEl.textContent = `${totalNotes} notes counted`;

  if (diffBox) {
    if (physicalTotal === 0 && cashVerifState.systemBalance !== 0) {
      diffBox.style.background = "rgba(56, 189, 248, 0.1)";
      diffBox.style.borderColor = "rgba(56, 189, 248, 0.3)";
      diffBox.style.color = "#38bdf8";
      diffBox.textContent = "₹ 0.00 (Ready to count / నోట్లు ఎంటర్ చేయండి)";
    } else if (Math.abs(diff) < 0.005) {
      diffBox.style.background = "rgba(16, 185, 129, 0.15)";
      diffBox.style.borderColor = "rgba(16, 185, 129, 0.4)";
      diffBox.style.color = "#10b981";
      diffBox.innerHTML = `✅ Perfect Match! ₹ 0.00<br><span style="font-size: 12px; font-weight: 500;">భౌతిక నగదు మరియు టాలీ లెడ్జర్ నిల్వ ఖచ్చితంగా సరిపోయాయి!</span>`;
    } else if (diff < 0) {
      diffBox.style.background = "rgba(239, 68, 68, 0.15)";
      diffBox.style.borderColor = "rgba(239, 68, 68, 0.4)";
      diffBox.style.color = "#ef4444";
      diffBox.innerHTML = `🔻 Shortage: ₹ ${Math.abs(diff).toLocaleString("en-IN", { minimumFractionDigits: 2 })}<br><span style="font-size: 12px; font-weight: 500;">భౌతిక నగదు తక్కువగా ఉంది (ఖర్చు వోచర్ రాయడం మర్చిపోయారా?)</span>`;
    } else {
      diffBox.style.background = "rgba(56, 189, 248, 0.15)";
      diffBox.style.borderColor = "rgba(56, 189, 248, 0.4)";
      diffBox.style.color = "#38bdf8";
      diffBox.innerHTML = `🟢 Surplus / Excess: ₹ ${diff.toLocaleString("en-IN", { minimumFractionDigits: 2 })}<br><span style="font-size: 12px; font-weight: 500;">భౌతిక నగదు ఎక్కువగా ఉంది (రసీదు వోచర్ రాయడం మర్చిపోయారా?)</span>`;
    }
  }
}

async function saveCashVerificationRecord() {
  const dateInput = document.getElementById("cash-verif-date");
  const dateStr = dateInput ? dateInput.value : new Date().toISOString().split("T")[0];
  const remarksInput = document.getElementById("cash-verif-remarks");
  const remarks = remarksInput ? remarksInput.value.trim() : "";

  if (cashVerifState.physicalTotal === 0 && !confirm("Total counted physical cash is ₹ 0.00. Do you still want to save this verification record?")) {
    return;
  }

  try {
    const res = await fetch("/api/cash-verifications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        date: dateStr,
        system_balance: cashVerifState.systemBalance,
        physical_total: cashVerifState.physicalTotal,
        difference: cashVerifState.difference,
        denominations: cashVerifState.denominations,
        remarks: remarks
      })
    });
    const result = await res.json();
    if (result.success) {
      alert("✅ Physical Cash Verification record saved successfully!\nరికార్డు విజయవంతంగా భద్రపరచబడింది.");
      // Switch to history tab to view
      const tabHistory = document.getElementById("tab-btn-cash-history");
      if (tabHistory) tabHistory.click();
    } else {
      alert("Error saving record: " + (result.error || "Unknown error"));
    }
  } catch (err) {
    alert("Failed to save record: " + err.message);
  }
}

async function loadCashVerificationHistory() {
  const tbody = document.getElementById("cash-history-body");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">Loading verification history...</td></tr>`;

  try {
    const res = await fetch("/api/cash-verifications");
    const records = await res.json();
    tbody.innerHTML = "";

    if (records.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">No verification records saved yet. Perform a cash count and click "Save Verification Record".</td></tr>`;
      return;
    }

    records.forEach(r => {
      const tr = document.createElement("tr");

      let statusBadge = "";
      if (Math.abs(r.difference) < 0.005) {
        statusBadge = `<span style="color: #10b981; font-weight: 700;">₹ 0.00 (Matched ✅)</span>`;
      } else if (r.difference < 0) {
        statusBadge = `<span style="color: #ef4444; font-weight: 700;">₹ ${Math.abs(r.difference).toLocaleString("en-IN", { minimumFractionDigits: 2 })} (Shortage 🔻)</span>`;
      } else {
        statusBadge = `<span style="color: #38bdf8; font-weight: 700;">+ ₹ ${r.difference.toLocaleString("en-IN", { minimumFractionDigits: 2 })} (Surplus 🟢)</span>`;
      }

      tr.innerHTML = `
        <td><strong style="color: var(--text-main); font-size: 13px;">${r.date}</strong></td>
        <td style="text-align: right; font-family: var(--font-mono); font-weight: 700; color: var(--text-main);">
          ₹ ${r.physical_total.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
        </td>
        <td style="text-align: right; font-family: var(--font-mono); color: var(--text-muted);">
          ₹ ${r.system_balance.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
        </td>
        <td style="text-align: right; font-family: var(--font-mono);">
          ${statusBadge}
        </td>
        <td style="font-size: 12.5px; color: var(--text-secondary); max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${htmlEscapeText(r.remarks || '')}">
          ${r.remarks || "—"}
        </td>
        <td style="text-align: center; white-space: nowrap;">
          <button type="button" class="btn-action-icon load-verif" title="Load into Counter" style="margin-right: 4px;">📥</button>
          <button type="button" class="btn-action-icon delete del-verif" title="Delete Record">🗑️</button>
        </td>
      `;

      tr.querySelector(".load-verif").onclick = () => {
        loadRecordIntoCounter(r);
      };
      tr.querySelector(".del-verif").onclick = () => {
        deleteCashVerificationRecord(r.id);
      };

      tbody.appendChild(tr);
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--amt-neg); padding: 25px;">Failed to load history: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function loadRecordIntoCounter(record) {
  const dateInput = document.getElementById("cash-verif-date");
  if (dateInput) dateInput.value = record.date;
  const remarksInput = document.getElementById("cash-verif-remarks");
  if (remarksInput) remarksInput.value = record.remarks || "";

  const denoms = record.denominations || {};
  CASH_DENOMINATIONS.forEach(d => {
    const input = document.querySelector(`.denom-input[data-denom="${d.val}"]`);
    if (input) {
      input.value = denoms[d.val] || "";
    }
  });

  const tabCounter = document.getElementById("tab-btn-cash-counter");
  if (tabCounter) tabCounter.click();

  loadCashBalanceForVerification(record.date);
}

async function deleteCashVerificationRecord(id) {
  if (!confirm("Are you sure you want to delete this physical cash verification record?")) {
    return;
  }
  try {
    const res = await fetch("/api/cash-verifications/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: id })
    });
    const result = await res.json();
    if (result.success) {
      loadCashVerificationHistory();
    } else {
      alert("Error: " + result.error);
    }
  } catch (err) {
    alert("Failed to delete record: " + err.message);
  }
}

function resetCashVerificationInputs() {
  document.querySelectorAll(".denom-input").forEach(i => i.value = "");
  const remarksInput = document.getElementById("cash-verif-remarks");
  if (remarksInput) remarksInput.value = "";
  calculateCashVerification();
}

function copyCashVerificationSlip() {
  const dateInput = document.getElementById("cash-verif-date");
  const dateStr = dateInput ? dateInput.value : "";
  const lines = [
    `=== PHYSICAL CASH VERIFICATION SLIP ===`,
    `Date: ${dateStr}`,
    `System Book Balance: ₹ ${cashVerifState.systemBalance.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`,
    `----------------------------------------`
  ];

  CASH_DENOMINATIONS.forEach(d => {
    const count = cashVerifState.denominations[d.val] || 0;
    if (count > 0) {
      const lineAmt = d.val === "coins" ? count : count * d.val;
      lines.push(`${d.label.padEnd(16)} : ${String(count).padStart(4)} = ₹ ${lineAmt.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`);
    }
  });

  lines.push(`----------------------------------------`);
  lines.push(`Total Physical Cash : ₹ ${cashVerifState.physicalTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`);
  lines.push(`Variance/Difference : ₹ ${cashVerifState.difference.toLocaleString("en-IN", { minimumFractionDigits: 2 })} (${cashVerifState.difference === 0 ? "Matched ✅" : (cashVerifState.difference < 0 ? "Shortage 🔻" : "Surplus 🟢")})`);
  lines.push(`========================================`);

  const text = lines.join("\n");
  navigator.clipboard.writeText(text).then(() => {
    alert("📋 Denomination slip copied to clipboard!\nస్లిప్ క్లిప్‌బోర్డుకు కాపీ చేయబడింది.");
  }).catch(() => {
    prompt("Copy Denomination Slip:", text);
  });
}


// ==========================================================================
// FEATURE 4: SPOTLIGHT UNIVERSAL SEARCH (Ctrl + K)
// ==========================================================================
let spotlightDebounceTimer = null;
let spotlightResultsData = [];
let spotlightSelectedIndex = 0;

function setupSpotlightSearch() {
  const btnTopSpot = document.getElementById("top-btn-spotlight");
  if (btnTopSpot) {
    btnTopSpot.addEventListener("click", () => openSpotlightModal());
  }

  const modal = document.getElementById("modal-spotlight-search");
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeSpotlightModal();
    });
  }

  const input = document.getElementById("spotlight-input");
  if (input) {
    input.addEventListener("input", (e) => {
      const q = e.target.value.trim();
      clearTimeout(spotlightDebounceTimer);
      if (!q) {
        renderSpotlightResults([]);
        return;
      }
      spotlightDebounceTimer = setTimeout(() => {
        executeSpotlightSearch(q);
      }, 150);
    });
  }
}

function openSpotlightModal() {
  const modal = document.getElementById("modal-spotlight-search");
  const input = document.getElementById("spotlight-input");
  if (!modal || !input) return;

  modal.classList.add("active");
  input.value = "";
  spotlightSelectedIndex = 0;
  renderSpotlightResults([]);
  setTimeout(() => input.focus(), 50);
}

function closeSpotlightModal() {
  const modal = document.getElementById("modal-spotlight-search");
  if (modal) modal.classList.remove("active");
}

async function executeSpotlightSearch(query) {
  const container = document.getElementById("spotlight-results");
  if (!container) return;

  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
    if (!res.ok) throw new Error("Search failed");
    const data = await res.json();
    spotlightResultsData = data.results || [];
    spotlightSelectedIndex = 0;
    renderSpotlightResults(spotlightResultsData);
  } catch (err) {
    container.innerHTML = `<div class="spotlight-empty" style="color:var(--amt-neg);">Error: ${htmlEscapeText(err.message)}</div>`;
  }
}

function renderSpotlightResults(results) {
  const container = document.getElementById("spotlight-results");
  if (!container) return;

  if (!results || results.length === 0) {
    container.innerHTML = `<div class="spotlight-empty">No matching vouchers, ledgers or commands found.</div>`;
    return;
  }

  container.innerHTML = "";
  results.forEach((item, idx) => {
    const div = document.createElement("div");
    div.className = `spotlight-item ${idx === spotlightSelectedIndex ? "selected" : ""}`;
    div.dataset.index = idx;
    div.innerHTML = `
      <div class="spotlight-item-icon">${htmlEscapeText(item.icon || "🔍")}</div>
      <div class="spotlight-item-info">
        <div class="spotlight-item-title">${htmlEscapeText(item.title)}</div>
        <div class="spotlight-item-sub">${htmlEscapeText(item.subtitle)}</div>
      </div>
      <span class="spotlight-item-cat">${htmlEscapeText(item.category)}</span>
    `;

    div.addEventListener("click", () => {
      executeSpotlightItemAction(item);
    });

    container.appendChild(div);
  });
}

function navigateSpotlight(delta) {
  if (!spotlightResultsData.length) return;
  spotlightSelectedIndex = (spotlightSelectedIndex + delta + spotlightResultsData.length) % spotlightResultsData.length;
  
  const items = document.querySelectorAll(".spotlight-item");
  items.forEach((el, idx) => {
    el.classList.toggle("selected", idx === spotlightSelectedIndex);
    if (idx === spotlightSelectedIndex) {
      el.scrollIntoView({ block: "nearest" });
    }
  });
}

function selectActiveSpotlightItem() {
  if (spotlightResultsData.length > 0 && spotlightResultsData[spotlightSelectedIndex]) {
    executeSpotlightItemAction(spotlightResultsData[spotlightSelectedIndex]);
  }
}

function executeSpotlightItemAction(item) {
  closeSpotlightModal();
  if (!item || !item.action) return;

  if (item.action === "open-ledger-statement") {
    openStatementScreen(item.ledger_id, item.ledger_name);
  } else if (item.action === "open-group-summary") {
    openGroupSummaryScreen(item.group_id);
  } else if (item.action === "edit-voucher") {
    openVoucherAlterationScreen(item.voucher_id, item.voucher_type);
  } else if (item.action === "open-investments") {
    openInvestmentsScreen();
  } else if (item.action === "open-cash-counter") {
    openCashVerificationModal();
  } else if (item.action === "open-budget-manager") {
    openBudgetsScreen();
  } else if (item.action === "open-recurring-bills") {
    openRecurringScreen();
  } else if (item.action === "open-pnl") {
    openPnlScreen();
  } else if (item.action === "open-daybook") {
    openDayBookScreen();
  } else if (item.action === "open-cash-bank") {
    openCashBankScreen();
  } else if (item.action === "open-sync-tally") {
    openSyncXmlModal();
  }
}


// ==========================================================================
// FEATURE 1: INVESTMENTS & FIXED DEPOSITS TRACKER
// ==========================================================================
let allInvestmentsData = [];

function setupInvestmentsEvents() {
  const btnAdd = document.getElementById("btn-add-investment");
  if (btnAdd) {
    btnAdd.addEventListener("click", () => openInvestmentModal(null));
  }

  const btnClose = document.getElementById("btn-close-inv-modal");
  if (btnClose) btnClose.addEventListener("click", closeInvestmentModal);

  const btnCancel = document.getElementById("btn-cancel-inv-modal");
  if (btnCancel) btnCancel.addEventListener("click", closeInvestmentModal);

  const form = document.getElementById("form-investment-edit");
  if (form) {
    form.addEventListener("submit", saveInvestmentModal);
  }

  const filterInst = document.getElementById("inv-filter-inst");
  if (filterInst) {
    filterInst.addEventListener("change", renderFilteredInvestments);
  }

  const searchInput = document.getElementById("inv-search-input");
  if (searchInput) {
    searchInput.addEventListener("input", renderFilteredInvestments);
  }

  // CSV Import & Export Events
  const btnImport = document.getElementById("btn-import-investment-csv");
  if (btnImport) btnImport.addEventListener("click", openInvestmentImportModal);

  const btnExport = document.getElementById("btn-export-investment-csv");
  if (btnExport) btnExport.addEventListener("click", exportInvestmentsCsv);

  const btnCloseImport = document.getElementById("btn-close-inv-import");
  if (btnCloseImport) btnCloseImport.addEventListener("click", closeInvestmentImportModal);

  const btnCancelImport = document.getElementById("btn-cancel-inv-import");
  if (btnCancelImport) btnCancelImport.addEventListener("click", closeInvestmentImportModal);

  const btnSubmitImport = document.getElementById("btn-submit-inv-import");
  if (btnSubmitImport) btnSubmitImport.addEventListener("click", submitInvestmentCsvImport);
}

async function openInvestmentsScreen() {
  switchScreen("screen-investments", "Investments & Fixed Deposits Tracker");
  await loadInvestmentsData();
}

async function loadInvestmentsData() {
  const tbody = document.getElementById("investments-tbody");
  if (tbody) tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:30px; color:var(--text-muted);">Loading investments portfolio...</td></tr>`;

  try {
    const res = await fetch("/api/investments");
    if (!res.ok) throw new Error("Failed to fetch investments");
    const data = await res.json();
    allInvestmentsData = data.investments || [];

    // Update banner metrics
    const elDep = document.getElementById("inv-total-deposit");
    if (elDep) elDep.textContent = `₹ ${(data.total_deposit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const elMat = document.getElementById("inv-total-maturity");
    if (elMat) elMat.textContent = `₹ ${(data.total_maturity || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const elCount = document.getElementById("inv-total-count");
    if (elCount) elCount.textContent = data.count || 0;

    const elSoon = document.getElementById("inv-maturing-soon-count");
    if (elSoon) elSoon.textContent = data.maturing_soon_count || 0;

    renderFilteredInvestments();
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:30px; color:var(--amt-neg);">Error loading investments: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function renderFilteredInvestments() {
  const tbody = document.getElementById("investments-tbody");
  if (!tbody) return;

  const instFilter = (document.getElementById("inv-filter-inst")?.value || "").toLowerCase();
  const search = (document.getElementById("inv-search-input")?.value || "").toLowerCase().trim();

  const filtered = allInvestmentsData.filter(inv => {
    const matchInst = !instFilter || (inv.institution || "").toLowerCase().includes(instFilter) || (inv.group_name || "").toLowerCase().includes(instFilter);
    const matchSearch = !search || 
      (inv.title || "").toLowerCase().includes(search) || 
      (inv.ledger_name || "").toLowerCase().includes(search) || 
      (inv.account_number || "").toLowerCase().includes(search) ||
      (inv.institution || "").toLowerCase().includes(search);
    return matchInst && matchSearch;
  });

  const countEl = document.getElementById("inv-showing-count");
  if (countEl) countEl.textContent = `Showing ${filtered.length} of ${allInvestmentsData.length} investments`;

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:30px; color:var(--text-muted);">No investments found matching filters.</td></tr>`;
    return;
  }

  tbody.innerHTML = "";
  filtered.forEach(inv => {
    const tr = document.createElement("tr");

    // Countdown Badge
    let countdownBadge = `<span class="badge-countdown active">Active</span>`;
    if (inv.days_remaining !== null) {
      if (inv.days_remaining < 0) {
        countdownBadge = `<span class="badge-countdown matured">Matured (${Math.abs(inv.days_remaining)}d ago)</span>`;
      } else if (inv.days_remaining <= 60) {
        countdownBadge = `<span class="badge-countdown maturing-soon">Due in ${inv.days_remaining}d ⚠️</span>`;
      } else {
        countdownBadge = `<span class="badge-countdown active">${inv.days_remaining} days left</span>`;
      }
    }

    tr.innerHTML = `
      <td>
        <strong style="color:var(--text-main); font-size:13.5px;">${htmlEscapeText(inv.title || inv.ledger_name)}</strong>
        <div style="font-size:11.5px; color:var(--text-muted);">${htmlEscapeText(inv.ledger_name)}</div>
      </td>
      <td><span class="badge-tag">${htmlEscapeText(inv.institution || inv.group_name || "—")}</span></td>
      <td style="font-family:var(--font-mono); font-size:12.5px;">${renderMaskedAccountHtml(inv.account_number)}</td>
      <td style="text-align:right; font-family:var(--font-mono); font-weight:700; color:var(--text-main);">
        ₹ ${(inv.principal_amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
      </td>
      <td style="text-align:center; font-family:var(--font-mono);">${inv.roi ? `${inv.roi}%` : "—"}</td>
      <td>${inv.maturity_date || "—"}</td>
      <td style="text-align:center;">${countdownBadge}</td>
      <td style="text-align:center; white-space:nowrap;">
        <button type="button" class="btn-action-icon edit-inv" title="Edit Investment Details" style="margin-right:4px;">✏️</button>
        <button type="button" class="btn-action-icon stmt-inv" title="View Ledger Statement">📜</button>
      </td>
    `;

    tr.querySelector(".edit-inv").onclick = () => openInvestmentModal(inv);
    tr.querySelector(".stmt-inv").onclick = () => openStatementScreen(inv.ledger_id, inv.ledger_name);

    tbody.appendChild(tr);
  });
}

function openInvestmentModal(inv) {
  const modal = document.getElementById("modal-investment-edit");
  if (!modal) return;

  document.getElementById("inv-edit-id").value = inv ? inv.id : "";
  document.getElementById("inv-edit-ledger-id").value = inv ? inv.ledger_id : "";
  document.getElementById("inv-edit-title").value = inv ? (inv.title || inv.ledger_name) : "";
  document.getElementById("inv-edit-inst").value = inv ? (inv.institution || "") : "";
  document.getElementById("inv-edit-accno").value = inv ? (inv.account_number || "") : "";
  document.getElementById("inv-edit-principal").value = inv ? inv.principal_amount : "";
  document.getElementById("inv-edit-roi").value = inv ? (inv.roi || "") : "";
  document.getElementById("inv-edit-start-date").value = inv ? (inv.start_date || "") : "";
  document.getElementById("inv-edit-maturity-date").value = inv ? (inv.maturity_date || "") : "";
  document.getElementById("inv-edit-maturity-amount").value = inv ? (inv.maturity_amount || "") : "";
  document.getElementById("inv-edit-status").value = inv ? (inv.status || "Active") : "Active";
  document.getElementById("inv-edit-notes").value = inv ? (inv.notes || "") : "";

  document.getElementById("inv-modal-title").textContent = inv ? "Edit Investment / FD Details" : "Add Investment / FD";
  modal.classList.add("active");
}

function closeInvestmentModal() {
  const modal = document.getElementById("modal-investment-edit");
  if (modal) modal.classList.remove("active");
}

async function saveInvestmentModal(e) {
  e.preventDefault();
  const id = document.getElementById("inv-edit-id").value;
  const ledgerId = document.getElementById("inv-edit-ledger-id").value;
  const title = document.getElementById("inv-edit-title").value;
  const inst = document.getElementById("inv-edit-inst").value;
  const accNo = document.getElementById("inv-edit-accno").value;
  const principal = parseFloat(document.getElementById("inv-edit-principal").value) || 0;
  const roi = parseFloat(document.getElementById("inv-edit-roi").value) || 0;
  const startDate = document.getElementById("inv-edit-start-date").value;
  const maturityDate = document.getElementById("inv-edit-maturity-date").value;
  const maturityAmount = parseFloat(document.getElementById("inv-edit-maturity-amount").value) || 0;
  const status = document.getElementById("inv-edit-status").value;
  const notes = document.getElementById("inv-edit-notes").value;

  const payload = {
    id: id ? parseInt(id, 10) : null,
    ledger_id: ledgerId ? parseInt(ledgerId, 10) : null,
    title: title,
    institution: inst,
    account_number: accNo,
    principal_amount: principal,
    roi: roi,
    start_date: startDate || null,
    maturity_date: maturityDate || null,
    maturity_amount: maturityAmount || null,
    status: status,
    notes: notes
  };

  try {
    const res = await fetch("/api/investments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (result.success) {
      closeInvestmentModal();
      loadInvestmentsData();
    } else {
      alert("Error saving investment: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

// ==========================================================================
// INVESTMENTS & FDS: CSV IMPORT & EXPORT HANDLERS
// ==========================================================================
function openInvestmentImportModal() {
  const modal = document.getElementById("modal-investment-import-csv");
  if (modal) {
    const pasteArea = document.getElementById("inv-csv-paste-area");
    if (pasteArea) pasteArea.value = "";
    const fileInput = document.getElementById("inv-csv-file-input");
    if (fileInput) fileInput.value = "";
    modal.classList.add("active");
  }
}

function closeInvestmentImportModal() {
  const modal = document.getElementById("modal-investment-import-csv");
  if (modal) modal.classList.remove("active");
}

function exportInvestmentsCsv() {
  window.location.href = "/api/investments/export-csv";
}

async function submitInvestmentCsvImport() {
  const fileInput = document.getElementById("inv-csv-file-input");
  const pasteArea = document.getElementById("inv-csv-paste-area");
  const modeRadio = document.querySelector("input[name='inv-import-mode']:checked");
  const updateMode = modeRadio ? modeRadio.value : "MERGE";

  let csvContent = "";
  if (fileInput && fileInput.files && fileInput.files.length > 0) {
    const file = fileInput.files[0];
    try {
      csvContent = await file.text();
    } catch (err) {
      alert("Failed to read CSV file: " + err.message);
      return;
    }
  } else if (pasteArea && pasteArea.value.trim()) {
    csvContent = pasteArea.value.trim();
  } else {
    alert("Please select a CSV file or paste spreadsheet data from Excel.");
    return;
  }

  try {
    const res = await fetch("/api/investments/import-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        csv_content: csvContent,
        update_mode: updateMode
      })
    });
    const result = await res.json();
    if (result.success) {
      alert(`✅ Investments Import Successful!\n\nUpdated Existing: ${result.updated_count}\nNew Added: ${result.inserted_count}\nTotal Processed: ${result.total_processed}`);
      closeInvestmentImportModal();
      loadInvestmentsData();
      if (typeof loadInitialData === "function") loadInitialData();
    } else {
      alert("Import failed: " + (result.error || "Unknown error"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}


// ==========================================================================
// FEATURE 2: MONTHLY BUDGETING & LIMITS (FLEXIBLE: ADD / EDIT / DELETE)
// ==========================================================================
let availableExpenseGroups = [];
let currentEditingBudget = null;

function setupBudgetsEvents() {
  const monthPicker = document.getElementById("budget-month-picker");
  if (monthPicker) {
    const today = new Date().toISOString().substring(0, 7);
    monthPicker.value = today;
    monthPicker.addEventListener("change", (e) => {
      loadBudgetsData(e.target.value);
    });
  }

  const btnAddCat = document.getElementById("btn-add-budget-category");
  if (btnAddCat) {
    btnAddCat.addEventListener("click", () => {
      const monthPicker = document.getElementById("budget-month-picker");
      const month = monthPicker ? monthPicker.value : new Date().toISOString().substring(0, 7);
      openBudgetModal(null, month);
    });
  }

  const btnClose = document.getElementById("btn-close-budget-modal");
  if (btnClose) btnClose.addEventListener("click", closeBudgetModal);

  const btnCancel = document.getElementById("btn-cancel-budget-modal");
  if (btnCancel) btnCancel.addEventListener("click", closeBudgetModal);

  const btnDelete = document.getElementById("btn-delete-budget-target");
  if (btnDelete) {
    btnDelete.addEventListener("click", () => {
      if (currentEditingBudget) {
        const monthPicker = document.getElementById("budget-month-picker");
        const month = monthPicker ? monthPicker.value : new Date().toISOString().substring(0, 7);
        deleteBudgetTarget(currentEditingBudget.group_id, currentEditingBudget.group_name, month);
      }
    });
  }

  const form = document.getElementById("form-budget-edit");
  if (form) form.addEventListener("submit", saveBudgetModal);
}

async function openBudgetsScreen() {
  switchScreen("screen-budgets", "Monthly Budgets & Expense Limits");
  const monthPicker = document.getElementById("budget-month-picker");
  const month = monthPicker ? monthPicker.value : new Date().toISOString().substring(0, 7);
  await loadBudgetsData(month);
}

async function loadBudgetsData(month) {
  const container = document.getElementById("budget-cards-grid");
  if (container) container.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:30px; color:var(--text-muted);">Loading budget utilization...</div>`;

  try {
    const res = await fetch(`/api/budgets?month=${month}`);
    if (!res.ok) throw new Error("Failed to load budgets");
    const data = await res.json();
    availableExpenseGroups = data.available_groups || [];

    const elTarget = document.getElementById("budget-total-target");
    if (elTarget) elTarget.textContent = `₹ ${(data.total_budget || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const elSpent = document.getElementById("budget-total-spent");
    if (elSpent) elSpent.textContent = `₹ ${(data.total_spent || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const elRem = document.getElementById("budget-total-remaining");
    if (elRem) {
      elRem.textContent = `₹ ${(data.total_remaining || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      elRem.style.color = (data.total_remaining < 0) ? "var(--amt-neg)" : "var(--amt-pos)";
    }

    renderBudgetsGrid(data.budgets || [], month);
  } catch (err) {
    if (container) container.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:30px; color:var(--amt-neg);">Error loading budgets: ${htmlEscapeText(err.message)}</div>`;
  }
}

function renderBudgetsGrid(budgets, month) {
  const container = document.getElementById("budget-cards-grid");
  if (!container) return;

  if (budgets.length === 0) {
    container.innerHTML = `
      <div style="grid-column:1/-1; text-align:center; padding:40px; color:var(--text-muted);">
        <div style="font-size:32px; margin-bottom:10px;">🎯</div>
        <div style="font-size:15px; font-weight:600; color:var(--text-main);">No budget limits set for ${month}</div>
        <p style="font-size:13px; margin-top:6px;">Click <b>"+ Add Budget Category"</b> above to set your first expense limit.</p>
      </div>`;
    return;
  }

  container.innerHTML = "";
  budgets.forEach(b => {
    const card = document.createElement("div");
    card.className = "budget-card";

    const pctDisplay = Math.min(100, b.percent_spent || 0);
    const badgeLabel = b.status === "exceeded" ? "EXCEEDED 🚨" : (b.status === "warning" ? "WARNING ⚠️" : (b.budget_amount > 0 ? "ON TRACK ✅" : "NO LIMIT"));
    const statusClass = b.status || "normal";

    const removeBtnHtml = `<button type="button" class="btn-action-icon del-b-target" title="Remove Category from Budget" style="font-size:12px; padding:4px 8px; width:auto; height:auto; border-radius:4px; border:1px solid rgba(239,68,68,0.35); color:var(--amt-neg); font-weight:600;">🗑️ Remove</button>`;

    card.innerHTML = `
      <div class="budget-card-header">
        <div>
          <div class="budget-card-title">${htmlEscapeText(b.group_name)}</div>
          <span style="font-size:12px; color:var(--text-muted);">${b.percent_spent}% of target used</span>
        </div>
        <span class="budget-badge ${statusClass}">${badgeLabel}</span>
      </div>

      <div class="budget-progress-track">
        <div class="budget-progress-fill ${statusClass}" style="width: ${pctDisplay}%;"></div>
      </div>

      <div class="budget-stats-row">
        <span class="spent">Spent: <b>₹ ${b.spent_amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</b></span>
        <span class="remaining" style="color: ${b.remaining < 0 ? 'var(--amt-neg)' : 'var(--text-main)'};">
          ${b.budget_amount > 0 ? `Remaining: ₹ ${b.remaining.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "—"}
        </span>
      </div>

      <div style="display:flex; justify-content:space-between; align-items:center; margin-top:4px; padding-top:10px; border-top:1px solid var(--border-subtle);">
        <span style="font-size:12px; color:var(--text-muted);">Target: <b>₹ ${b.budget_amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</b></span>
        <div style="display:flex; gap:6px;">
          <button type="button" class="btn-action-icon edit-b-target" title="Set Budget Target" style="font-size:12px; padding:4px 8px; width:auto; height:auto; border-radius:4px; border:1px solid var(--border-subtle);">✏️ Edit Limit</button>
          ${removeBtnHtml}
        </div>
      </div>
    `;

    card.querySelector(".edit-b-target").onclick = () => openBudgetModal(b, month);
    const delBtn = card.querySelector(".del-b-target");
    if (delBtn) {
      delBtn.onclick = () => deleteBudgetTarget(b.group_id, b.group_name, month);
    }

    container.appendChild(card);
  });
}

function openBudgetModal(b, month) {
  const modal = document.getElementById("modal-budget-edit");
  const grpSelect = document.getElementById("budget-edit-group-select");
  const delBtn = document.getElementById("btn-delete-budget-target");
  if (!modal || !grpSelect) return;

  currentEditingBudget = b;
  document.getElementById("budget-edit-month").value = month;

  // Populate groups dropdown
  grpSelect.innerHTML = "";
  const groupsToUse = (availableExpenseGroups && availableExpenseGroups.length > 0) 
    ? availableExpenseGroups 
    : (state.groups || []);

  groupsToUse.forEach(g => {
    const opt = document.createElement("option");
    opt.value = g.id;
    opt.textContent = g.name;
    grpSelect.appendChild(opt);
  });

  if (b) {
    grpSelect.value = b.group_id;
    document.getElementById("budget-edit-amount").value = b.budget_amount || "";
    if (delBtn) delBtn.style.display = "inline-block";
  } else {
    document.getElementById("budget-edit-amount").value = "";
    if (delBtn) delBtn.style.display = "none";
  }

  modal.classList.add("active");
  setTimeout(() => document.getElementById("budget-edit-amount")?.focus(), 50);
}

function closeBudgetModal() {
  const modal = document.getElementById("modal-budget-edit");
  if (modal) modal.classList.remove("active");
  currentEditingBudget = null;
}

async function saveBudgetModal(e) {
  e.preventDefault();
  const grpSelect = document.getElementById("budget-edit-group-select");
  const groupId = parseInt(grpSelect.value, 10);
  const month = document.getElementById("budget-edit-month").value;
  const amount = parseFloat(document.getElementById("budget-edit-amount").value) || 0;

  if (!groupId) {
    alert("Please select an Expense Category / Group.");
    return;
  }

  try {
    const res = await fetch("/api/budgets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        group_id: groupId,
        month_year: month,
        budget_amount: amount
      })
    });
    const result = await res.json();
    if (result.success) {
      closeBudgetModal();
      loadBudgetsData(month);
    } else {
      alert("Error saving budget: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

async function deleteBudgetTarget(groupId, groupName, month) {
  if (!confirm(`Are you sure you want to remove "${groupName}" from the ${month} budget?`)) {
    return;
  }
  try {
    const res = await fetch("/api/budgets/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        group_id: groupId,
        month_year: month
      })
    });
    const result = await res.json();
    if (result.success) {
      closeBudgetModal();
      loadBudgetsData(month);
    } else {
      alert("Error removing budget: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

// ==========================================================================
// FEATURE 3: RECURRING EXPENSES & BILL REMINDERS (ADD / EDIT / DELETE)
// ==========================================================================
let allRecurringRules = [];
let currentEditingRecurringRule = null;
let currentRecurringFilter = "ALL";
let currentRecurringFlowType = "OUTFLOW";

function setRecurringFlowType(type) {
  currentRecurringFlowType = type;
  const hiddenInput = document.getElementById("recurring-edit-flow-type");
  if (hiddenInput) hiddenInput.value = type;

  const btnInflow = document.getElementById("btn-flow-inflow");
  const btnOutflow = document.getElementById("btn-flow-outflow");
  if (btnInflow && btnOutflow) {
    if (type === "INFLOW") {
      btnInflow.classList.add("active");
      btnOutflow.classList.remove("active");
    } else {
      btnOutflow.classList.add("active");
      btnInflow.classList.remove("active");
    }
  }

  const lblBank = document.getElementById("lbl-recurring-bank");
  const lblCat = document.getElementById("lbl-recurring-category");
  const lblTitle = document.getElementById("lbl-recurring-title");
  if (type === "INFLOW") {
    if (lblTitle) lblTitle.textContent = "Investment / Inflow Description *";
    if (lblBank) lblBank.textContent = "Bank / Cash Account to Receive Funds (Dr) *";
    if (lblCat) lblCat.textContent = "Income / Deposit Source Ledger (Cr) *";
  } else {
    if (lblTitle) lblTitle.textContent = "Bill / Outflow Description *";
    if (lblBank) lblBank.textContent = "Payment Source (Bank or Cash Ledger) (Cr) *";
    if (lblCat) lblCat.textContent = "Expense / Policy Ledger (Dr) *";
  }
}

function setupRecurringEvents() {
  const btnAdd = document.getElementById("btn-add-recurring");
  if (btnAdd) btnAdd.addEventListener("click", () => openRecurringModal(null));

  const btnClose = document.getElementById("btn-close-recurring-modal");
  if (btnClose) btnClose.addEventListener("click", closeRecurringModal);

  const btnCancel = document.getElementById("btn-cancel-recurring-modal");
  if (btnCancel) btnCancel.addEventListener("click", closeRecurringModal);

  const btnDelete = document.getElementById("btn-delete-recurring-modal");
  if (btnDelete) {
    btnDelete.addEventListener("click", () => {
      if (currentEditingRecurringRule) {
        deleteRecurringBill(currentEditingRecurringRule.id, currentEditingRecurringRule.title);
      }
    });
  }

  const btnFlowInflow = document.getElementById("btn-flow-inflow");
  if (btnFlowInflow) btnFlowInflow.addEventListener("click", () => setRecurringFlowType("INFLOW"));

  const btnFlowOutflow = document.getElementById("btn-flow-outflow");
  if (btnFlowOutflow) btnFlowOutflow.addEventListener("click", () => setRecurringFlowType("OUTFLOW"));

  const form = document.getElementById("form-recurring-edit");
  if (form) form.addEventListener("submit", saveRecurringModal);

  // CSV Import Modal Events
  const btnImport = document.getElementById("btn-import-recurring-csv");
  if (btnImport) btnImport.addEventListener("click", openRecurringImportModal);

  const btnCloseImport = document.getElementById("btn-close-recurring-import");
  if (btnCloseImport) btnCloseImport.addEventListener("click", closeRecurringImportModal);

  const btnCancelImport = document.getElementById("btn-cancel-recurring-import");
  if (btnCancelImport) btnCancelImport.addEventListener("click", closeRecurringImportModal);

  const btnSubmitImport = document.getElementById("btn-submit-recurring-import");
  if (btnSubmitImport) btnSubmitImport.addEventListener("click", submitRecurringCsvImport);

  // CSV Export
  const btnExport = document.getElementById("btn-export-recurring-csv");
  if (btnExport) btnExport.addEventListener("click", exportRecurringCsv);

  // Filter Pills
  const filterPills = document.querySelectorAll(".recurring-filter-bar .filter-pill");
  filterPills.forEach(pill => {
    pill.addEventListener("click", () => {
      filterPills.forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      currentRecurringFilter = pill.getAttribute("data-filter") || "ALL";
      applyRecurringFilter();
    });
  });
}

async function openRecurringScreen() {
  switchScreen("screen-recurring", "Annual Schedule & Cashflow Calendar");
  await loadRecurringBillsData();
}

async function loadRecurringBillsData() {
  const tbody = document.getElementById("recurring-tbody");
  if (tbody) tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:30px; color:var(--text-muted);">Loading annual schedule & cashflow items...</td></tr>`;

  try {
    const res = await fetch("/api/recurring");
    if (!res.ok) throw new Error("Failed to load recurring schedule");
    const data = await res.json();
    allRecurringRules = data.rules || [];

    // Update KPI summary cards
    const kpiCr = document.getElementById("rec-kpi-credits");
    if (kpiCr) kpiCr.textContent = `₹ ${(data.total_credit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const kpiDr = document.getElementById("rec-kpi-debits");
    if (kpiDr) kpiDr.textContent = `₹ ${(data.total_debit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const kpiNet = document.getElementById("rec-kpi-net");
    if (kpiNet) {
      kpiNet.textContent = `₹ ${(data.net_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      kpiNet.style.color = (data.net_balance >= 0) ? "var(--amt-pos, #10b981)" : "var(--amt-neg, #ef4444)";
    }

    const kpiStat = document.getElementById("rec-kpi-status");
    if (kpiStat) kpiStat.textContent = `${data.completed_count || 0} Completed / ${data.due_count || 0} Due`;

    const kpiStatSub = document.getElementById("rec-kpi-status-sub");
    if (kpiStatSub) kpiStatSub.textContent = `Out of ${data.total_count || 0} total annual items`;

    // Update Footers
    const footCr = document.getElementById("rec-foot-credit");
    if (footCr) footCr.textContent = `₹ ${(data.total_credit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const footDr = document.getElementById("rec-foot-debit");
    if (footDr) footDr.textContent = `₹ ${(data.total_debit || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

    const footNet = document.getElementById("rec-foot-net");
    if (footNet) {
      footNet.textContent = `₹ ${(data.net_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
      footNet.style.color = (data.net_balance >= 0) ? "#10b981" : "#ef4444";
    }

    // Update Counts on filter pills
    const cntAll = document.getElementById("rec-count-all");
    if (cntAll) cntAll.textContent = allRecurringRules.length;

    const cntInflow = document.getElementById("rec-count-inflow");
    if (cntInflow) cntInflow.textContent = allRecurringRules.filter(r => r.flow_type === "INFLOW").length;

    const cntOutflow = document.getElementById("rec-count-outflow");
    if (cntOutflow) cntOutflow.textContent = allRecurringRules.filter(r => r.flow_type !== "INFLOW").length;

    const cntDue = document.getElementById("rec-count-due");
    if (cntDue) cntDue.textContent = data.due_count || allRecurringRules.filter(r => r.status !== "Completed").length;

    const cntComp = document.getElementById("rec-count-completed");
    if (cntComp) cntComp.textContent = data.completed_count || allRecurringRules.filter(r => r.status === "Completed").length;

    applyRecurringFilter();
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:30px; color:var(--amt-neg);">Error loading schedule: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function applyRecurringFilter() {
  let filtered = allRecurringRules;
  if (currentRecurringFilter === "INFLOW") {
    filtered = allRecurringRules.filter(r => r.flow_type === "INFLOW");
  } else if (currentRecurringFilter === "OUTFLOW") {
    filtered = allRecurringRules.filter(r => r.flow_type !== "INFLOW");
  } else if (currentRecurringFilter === "DUE") {
    filtered = allRecurringRules.filter(r => r.status !== "Completed");
  } else if (currentRecurringFilter === "COMPLETED") {
    filtered = allRecurringRules.filter(r => r.status === "Completed");
  }
  renderRecurringTable(filtered);
}

function renderRecurringTable(rules) {
  const tbody = document.getElementById("recurring-tbody");
  if (!tbody) return;

  if (rules.length === 0) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:30px; color:var(--text-muted);">No entries found matching filter "${currentRecurringFilter}".</td></tr>`;
    return;
  }

  tbody.innerHTML = "";
  rules.forEach((rule, idx) => {
    const tr = document.createElement("tr");

    // Format date DD-MM-YYYY
    let displayDate = rule.due_date || "";
    if (displayDate && displayDate.length >= 10) {
      const parts = displayDate.split("-");
      if (parts.length === 3 && parts[0].length === 4) {
        displayDate = `${parts[2]}-${parts[1]}-${parts[0]}`;
      }
    }

    const isInflow = (rule.flow_type === "INFLOW");
    const creditCell = isInflow
      ? `<span style="color:#10b981; font-weight:700; font-family:var(--font-mono);">₹ ${(rule.amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span>`
      : `<span style="color:var(--text-muted);">-</span>`;

    const debitCell = !isInflow
      ? `<span style="color:#ef4444; font-weight:700; font-family:var(--font-mono);">₹ ${(rule.amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span>`
      : `<span style="color:var(--text-muted);">-</span>`;

    const isCompleted = (rule.status === "Completed");
    const statusBtn = isCompleted
      ? `<button type="button" class="badge-completed-toggle toggle-status-btn" title="Click to toggle status to Due">✅ Completed</button>`
      : `<button type="button" class="badge-due-toggle toggle-status-btn" title="Click to toggle status to Completed">⏳ Due</button>`;

    const actionVoucherBtn = isInflow
      ? `<button type="button" class="btn-quick-record-vch rec-vch-btn" title="1-Click Record Receipt Voucher" style="color:#10b981; border-color:rgba(16,185,129,0.4); background:rgba(16,185,129,0.12);">⚡ Receipt</button>`
      : `<button type="button" class="btn-quick-record-vch rec-vch-btn" title="1-Click Record Payment Voucher">⚡ Payment</button>`;

    tr.innerHTML = `
      <td style="text-align:center; font-family:var(--font-mono); font-size:12px; color:var(--text-muted);">${idx + 1}</td>
      <td>
        <strong style="color:var(--text-main); font-size:13.5px;">${htmlEscapeText(rule.title)}</strong>
        ${rule.narration ? `<div style="font-size:11.5px; color:var(--text-muted);">${htmlEscapeText(rule.narration)}</div>` : ""}
      </td>
      <td style="text-align:center; font-family:var(--font-mono); font-size:12.5px; color:var(--text-secondary); white-space:nowrap;">
        ${htmlEscapeText(displayDate || '-')}
      </td>
      <td style="text-align:right;">${creditCell}</td>
      <td style="text-align:right;">${debitCell}</td>
      <td class="running-bal-cell" style="color:${rule.running_balance >= 0 ? 'var(--text-main)' : '#ef4444'};">
        ₹ ${(rule.running_balance || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
      </td>
      <td style="text-align:center;">
        <span class="badge-tag" style="font-size:11px;">${htmlEscapeText(rule.frequency || 'Yearly')}</span>
      </td>
      <td style="text-align:center; white-space:nowrap;">
        ${statusBtn}
      </td>
      <td style="text-align:center; white-space:nowrap;">
        ${actionVoucherBtn}
        <button type="button" class="btn-action-icon edit-rec" title="Edit Entry" style="margin-left:4px;">✏️</button>
        <button type="button" class="btn-action-icon del-rec" title="Delete Entry" style="margin-left:4px; color:var(--amt-neg);">🗑️</button>
      </td>
    `;

    // Status toggle click
    const stBtn = tr.querySelector(".toggle-status-btn");
    if (stBtn) {
      stBtn.onclick = () => toggleRecurringStatus(rule.id, isCompleted ? "Due" : "Completed");
    }

    // 1-Click Voucher click
    const vchBtn = tr.querySelector(".rec-vch-btn");
    if (vchBtn) {
      vchBtn.onclick = () => executeRecurringBill(rule);
    }

    // Edit and Delete
    tr.querySelector(".edit-rec").onclick = () => openRecurringModal(rule);
    tr.querySelector(".del-rec").onclick = () => deleteRecurringBill(rule.id, rule.title);

    tbody.appendChild(tr);
  });
}

async function toggleRecurringStatus(ruleId, newStatus) {
  try {
    const res = await fetch("/api/recurring/toggle-status", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: ruleId, status: newStatus })
    });
    const result = await res.json();
    if (result.success) {
      loadRecurringBillsData();
      loadDashboardRecurring();
    } else {
      alert("Failed to update status: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

async function executeRecurringBill(rule) {
  const isInflow = (rule.flow_type === "INFLOW");
  const actionName = isInflow ? "Receipt Voucher (రాబడి రసీదు)" : "Payment Voucher (చెల్లింపు రసీదు)";
  const confirmMsg = `Record ${actionName} for "${rule.title}"?

Amount: ₹ ${rule.amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
Date: ${rule.due_date || 'Today'}
Ledger: ${rule.debit_ledger_name} <-> ${rule.credit_ledger_name}

This will post a real voucher and mark this entry as Completed ✅. Proceed?`;
  
  if (!confirm(confirmMsg)) return;

  try {
    const today = rule.due_date || new Date().toISOString().substring(0, 10);
    const res = await fetch("/api/recurring/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: rule.id,
        amount: rule.amount,
        date: today
      })
    });
    const result = await res.json();
    if (result.success) {
      const label = result.voucher_type + " Voucher #" + result.voucher_number;
      alert(result.already_recorded ? label + " was already recorded for this date." :
        label + " recorded for ₹" + result.amount.toLocaleString("en-IN", { minimumFractionDigits: 2 }) +
        ". Status updated to Completed.");
      loadRecurringBillsData();
      loadDashboardRecurring();
      if (typeof loadInitialData === "function") loadInitialData();
    } else {
      alert("Failed to record voucher: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

async function loadDashboardRecurring() {
  const container = document.getElementById("dash-recurring-list");
  if (!container) return;

  try {
    const res = await fetch("/api/recurring");
    if (!res.ok) return;
    const data = await res.json();
    const rules = data.rules || [];

    if (rules.length === 0) {
      container.innerHTML = `<div style="font-size:12px; color:var(--text-muted); padding:6px 0;">No recurring bills configured.</div>`;
      return;
    }

    container.innerHTML = "";
    // Show first 4 pending or due bills, or first 4 rules
    const dueRules = rules.filter(r => r.status !== "Completed");
    const displayList = (dueRules.length > 0 ? dueRules : rules).slice(0, 4);

    displayList.forEach(r => {
      const item = document.createElement("div");
      item.style.cssText = "display:flex; justify-content:space-between; align-items:center; padding:6px 8px; border-radius:6px; background:var(--bg-surface); border:1px solid var(--border-subtle); font-size:12.5px;";
      
      const isInflow = (r.flow_type === "INFLOW");
      const badge = (r.status === "Completed")
        ? `<span style="color:#10b981; font-weight:600; font-size:11px;">✅ Done</span>`
        : `<button type="button" class="btn-quick-record-vch pay-dash" style="padding:3px 7px; font-size:11px; ${isInflow ? 'color:#10b981; border-color:rgba(16,185,129,0.4); background:rgba(16,185,129,0.12);' : ''}">${isInflow ? '⚡ Receipt' : '⚡ Pay'}</button>`;

      item.innerHTML = `
        <div style="min-width:0; flex:1;">
          <div style="font-weight:600; color:var(--text-main); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${htmlEscapeText(r.title)}</div>
          <div style="font-size:11px; color:var(--text-muted);">${r.due_date || ('Day ' + r.due_day)} • ₹ ${(r.amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</div>
        </div>
        <div>${badge}</div>
      `;

      const pBtn = item.querySelector(".pay-dash");
      if (pBtn) pBtn.onclick = () => executeRecurringBill(r);

      container.appendChild(item);
    });
  } catch (err) {
    console.error("Dashboard recurring load error:", err);
  }
}

function openRecurringModal(rule) {
  const modal = document.getElementById("modal-recurring-edit");
  const delBtn = document.getElementById("btn-delete-recurring-modal");
  if (!modal) return;

  currentEditingRecurringRule = rule;

  // Populate debit and credit dropdowns
  const debSelect = document.getElementById("recurring-edit-debit");
  const credSelect = document.getElementById("recurring-edit-credit");

  if (debSelect && state.ledgers) {
    debSelect.innerHTML = "";
    state.ledgers.forEach(l => {
      const opt = document.createElement("option");
      opt.value = l.id;
      opt.textContent = `${l.name} (${l.group_name || 'General'})`;
      debSelect.appendChild(opt);
    });
  }

  if (credSelect && state.ledgers) {
    credSelect.innerHTML = "";
    state.ledgers.forEach(l => {
      const opt = document.createElement("option");
      opt.value = l.id;
      opt.textContent = `${l.name} (${l.group_name || 'General'})`;
      credSelect.appendChild(opt);
    });
  }

  const flowType = (rule && rule.flow_type) ? rule.flow_type : "OUTFLOW";
  setRecurringFlowType(flowType);

  document.getElementById("recurring-edit-id").value = rule ? rule.id : "";
  document.getElementById("recurring-edit-title").value = rule ? rule.title : "";
  document.getElementById("recurring-edit-amount").value = rule ? rule.amount : "";
  
  // Format date YYYY-MM-DD for date input
  let dateVal = rule ? (rule.due_date || "") : "";
  if (!dateVal) {
    const today = new Date();
    dateVal = today.toISOString().substring(0, 10);
  }
  document.getElementById("recurring-edit-date").value = dateVal;

  const freqSelect = document.getElementById("recurring-edit-freq");
  if (freqSelect && rule && rule.frequency) {
    freqSelect.value = rule.frequency;
  } else if (freqSelect) {
    freqSelect.value = "Yearly";
  }

  const statSelect = document.getElementById("recurring-edit-status");
  if (statSelect && rule && rule.status) {
    statSelect.value = rule.status;
  } else if (statSelect) {
    statSelect.value = "Due";
  }

  document.getElementById("recurring-edit-narration").value = rule ? (rule.narration || "") : "";

  if (rule && rule.debit_ledger_id && debSelect) debSelect.value = rule.debit_ledger_id;
  if (rule && rule.credit_ledger_id && credSelect) credSelect.value = rule.credit_ledger_id;

  if (delBtn) {
    delBtn.style.display = rule ? "inline-block" : "none";
  }

  document.getElementById("recurring-modal-title").textContent = rule ? "Edit Scheduled Entry" : "Add Scheduled Cashflow Entry";
  modal.classList.add("active");
}

function closeRecurringModal() {
  const modal = document.getElementById("modal-recurring-edit");
  if (modal) modal.classList.remove("active");
  currentEditingRecurringRule = null;
}

async function saveRecurringModal(e) {
  e.preventDefault();
  const id = document.getElementById("recurring-edit-id").value;
  const title = document.getElementById("recurring-edit-title").value.trim();
  const flowType = document.getElementById("recurring-edit-flow-type").value || "OUTFLOW";
  const dueDate = document.getElementById("recurring-edit-date").value;
  const freq = document.getElementById("recurring-edit-freq").value || "Yearly";
  const amount = parseFloat(document.getElementById("recurring-edit-amount").value) || 0;
  const status = document.getElementById("recurring-edit-status").value || "Due";
  const debId = parseInt(document.getElementById("recurring-edit-debit").value, 10) || null;
  const credId = parseInt(document.getElementById("recurring-edit-credit").value, 10) || null;
  const narr = document.getElementById("recurring-edit-narration").value.trim();

  let dueDay = 1;
  if (dueDate && dueDate.length >= 10) {
    dueDay = parseInt(dueDate.substring(8, 10), 10) || 1;
  }

  const payload = {
    id: id ? parseInt(id, 10) : null,
    title: title,
    flow_type: flowType,
    due_date: dueDate,
    due_day: dueDay,
    frequency: freq,
    amount: amount,
    status: status,
    debit_ledger_id: debId,
    credit_ledger_id: credId,
    narration: narr
  };

  try {
    const res = await fetch("/api/recurring", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (result.success) {
      closeRecurringModal();
      loadRecurringBillsData();
      loadDashboardRecurring();
    } else {
      alert("Error saving scheduled entry: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

async function deleteRecurringBill(ruleId, ruleTitle) {
  if (!confirm(`Are you sure you want to delete the scheduled entry "${ruleTitle}"?`)) {
    return;
  }
  try {
    const res = await fetch("/api/recurring/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: ruleId })
    });
    const result = await res.json();
    if (result.success) {
      closeRecurringModal();
      loadRecurringBillsData();
      loadDashboardRecurring();
    } else {
      alert("Error deleting entry: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

// ==========================================
// CSV IMPORT & EXPORT HANDLERS
// ==========================================
function openRecurringImportModal() {
  const modal = document.getElementById("modal-recurring-import-csv");
  if (modal) {
    document.getElementById("recurring-csv-paste-area").value = "";
    document.getElementById("recurring-csv-file-input").value = "";
    modal.classList.add("active");
  }
}

function closeRecurringImportModal() {
  const modal = document.getElementById("modal-recurring-import-csv");
  if (modal) modal.classList.remove("active");
}

async function submitRecurringCsvImport() {
  const fileInput = document.getElementById("recurring-csv-file-input");
  const pasteArea = document.getElementById("recurring-csv-paste-area");
  const replaceAll = document.getElementById("recurring-csv-replace-all").checked;

  let csvContent = "";
  if (fileInput && fileInput.files && fileInput.files.length > 0) {
    const file = fileInput.files[0];
    try {
      csvContent = await file.text();
    } catch (err) {
      alert("Failed to read file: " + err.message);
      return;
    }
  } else if (pasteArea && pasteArea.value.trim()) {
    csvContent = pasteArea.value.trim();
  } else {
    alert("Please select a CSV file or paste spreadsheet data into the text box.");
    return;
  }

  try {
    const res = await fetch("/api/recurring/import-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        csv_content: csvContent,
        clear_existing: replaceAll
      })
    });
    const result = await res.json();
    if (result.success) {
      alert(`✅ Schedule Import Successful!
Imported ${result.inserted_count} cashflow entries.`);
      closeRecurringImportModal();
      loadRecurringBillsData();
      loadDashboardRecurring();
    } else {
      alert("Import failed: " + (result.error || "Unknown error"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

function exportRecurringCsv() {
  window.location.href = "/api/recurring/export-csv";
}


// ==========================================================================
// FEATURE 6: AUTO SAFETY BACKUP ON EXIT & QUICK MANUAL BACKUP
// ==========================================================================
function setupAutoAndManualBackup() {
  const triggerManualBackup = async (btn) => {
    if (btn) {
      btn.disabled = true;
      btn.style.opacity = "0.6";
    }
    try {
      const res = await fetch("/api/backup/auto", { method: "POST" });
      const data = await res.json();
      if (data.success) {
        alert(`✅ Database Backup Snapshot Successful!
File: ${data.backup_file}
Total Retained Backups: ${data.total_retained}`);
      } else {
        alert("❌ Backup failed: " + (data.error || "Unknown"));
      }
    } catch (err) {
      alert("❌ Backup network error: " + err.message);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.style.opacity = "1";
      }
    }
  };

  // Top navbar backup button
  const btnTopBackup = document.getElementById("top-btn-backup");
  if (btnTopBackup) {
    btnTopBackup.addEventListener("click", () => triggerManualBackup(btnTopBackup));
  }

  // Settings screen manual snapshot button
  const btnSettingsBackup = document.getElementById("btn-manual-instant-backup");
  if (btnSettingsBackup) {
    btnSettingsBackup.addEventListener("click", () => triggerManualBackup(btnSettingsBackup));
  }
}


// ==========================================================================
// FEATURE 7: MULTI-YEAR RETIREMENT & INCOME PROJECTION MATRIX (My_Deposits.csv)
// ==========================================================================
let allProjectionsData = [];
let allProjectionSummaries = {};
let currentProjWindow = "NEAR";
const PROJ_CURRENT_YEAR = new Date().getFullYear();
let currentSelectedProjYear = PROJ_CURRENT_YEAR;
let currentEditingProjItem = null;

// Exact Dates of Birth
const DOB_SRIKANTH = 1982; // 16-02-1982
const DOB_BHAVANA = 1986;  // 15-10-1986
const DOB_KRISHNA = 2013;  // 30-04-2013

function setupProjectionsEvents() {
  const btnAdd = document.getElementById("btn-add-projection");
  if (btnAdd) btnAdd.addEventListener("click", () => openProjectionModal(null));

  const btnImport = document.getElementById("btn-import-proj-csv");
  if (btnImport) btnImport.addEventListener("click", openProjectionImportModal);

  const btnExport = document.getElementById("btn-export-proj-csv");
  if (btnExport) btnExport.addEventListener("click", exportProjectionsCsv);

  const btnCloseImport = document.getElementById("btn-close-proj-import");
  if (btnCloseImport) btnCloseImport.addEventListener("click", closeProjectionImportModal);

  const btnCancelImport = document.getElementById("btn-cancel-proj-import");
  if (btnCancelImport) btnCancelImport.addEventListener("click", closeProjectionImportModal);

  const btnSubmitImport = document.getElementById("btn-submit-proj-import");
  if (btnSubmitImport) btnSubmitImport.addEventListener("click", submitProjectionCsvImport);

  const btnCloseEdit = document.getElementById("btn-close-proj-edit");
  if (btnCloseEdit) btnCloseEdit.addEventListener("click", closeProjectionModal);

  const btnCancelEdit = document.getElementById("btn-cancel-proj-edit");
  if (btnCancelEdit) btnCancelEdit.addEventListener("click", closeProjectionModal);

  const btnDeleteEdit = document.getElementById("btn-delete-proj-modal");
  if (btnDeleteEdit) {
    btnDeleteEdit.addEventListener("click", () => {
      if (currentEditingProjItem) {
        deleteProjectionItem(currentEditingProjItem.id, currentEditingProjItem.title);
      }
    });
  }

  const formEdit = document.getElementById("form-projection-edit");
  if (formEdit) formEdit.addEventListener("submit", saveProjectionModal);

  // Decade Window Filter Pills
  const winPills = document.querySelectorAll("#screen-projections .filter-pill");
  winPills.forEach(pill => {
    pill.addEventListener("click", () => {
      winPills.forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      currentProjWindow = pill.getAttribute("data-window") || "NEAR";
      renderProjectionsMatrix();
    });
  });

  // Search input
  const searchInput = document.getElementById("proj-search-input");
  if (searchInput) {
    searchInput.addEventListener("input", renderProjectionsMatrix);
  }

  // Sort dropdown
  const sortSelect = document.getElementById("proj-sort-select");
  if (sortSelect) {
    sortSelect.addEventListener("change", renderProjectionsMatrix);
  }

  // Target Year selector
  const yearSelect = document.getElementById("proj-year-selector");
  if (yearSelect) {
    yearSelect.addEventListener("change", (e) => {
      currentSelectedProjYear = parseInt(e.target.value, 10);
      updateProjectionKpi(currentSelectedProjYear);
    });
  }
}

async function openProjectionsScreen() {
  switchScreen("screen-projections", "Long-Term Income & Retirement Matrix");
  await loadProjectionsData();
}

async function loadProjectionsData() {
  const tbody = document.getElementById("proj-tbody");
  if (tbody) tbody.innerHTML = `<tr><td colspan="15" style="text-align:center; padding:30px; color:var(--text-muted);">Loading multi-year deposit projections...</td></tr>`;

  try {
    const res = await fetch("/api/projections");
    if (!res.ok) throw new Error("Failed to load projections");
    const data = await res.json();
    allProjectionsData = data.items || [];
    allProjectionSummaries = data.year_summaries || {};

    // Populate Year Selector (2024 to 2055) - Display Year Only as requested
    const yearSelect = document.getElementById("proj-year-selector");
    if (yearSelect) {
      yearSelect.innerHTML = "";
      for (let y = 2024; y <= 2055; y++) {
        const opt = document.createElement("option");
        opt.value = y;
        opt.textContent = `${y}`;
        if (y === currentSelectedProjYear) opt.selected = true;
        yearSelect.appendChild(opt);
      }
    }

    updateProjectionKpi(currentSelectedProjYear);
    renderProjectionsMatrix();
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="15" style="text-align:center; padding:30px; color:var(--amt-neg);">Error: ${htmlEscapeText(err.message)}</td></tr>`;
  }
}

function updateProjectionKpi(year) {
  const summary = allProjectionSummaries[String(year)];
  const sAge = year - DOB_SRIKANTH;
  const bAge = year - DOB_BHAVANA;
  const kAge = year - DOB_KRISHNA;

  const elAges = document.getElementById("proj-kpi-ages");
  if (elAges) elAges.textContent = `Srikanth: ${sAge} | Bhavana: ${bAge} | Krishna: ${kAge}`;

  const elAgeSub = document.getElementById("proj-kpi-age-sub");
  if (elAgeSub) elAgeSub.textContent = `Family age milestones in year ${year}`;

  const netAmt = summary ? summary.net_amount : 0;
  const moAvg = summary ? summary.monthly_average : 0;

  const elInflow = document.getElementById("proj-kpi-inflow");
  if (elInflow) elInflow.textContent = `₹ ${(netAmt || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

  const elMonthly = document.getElementById("proj-kpi-monthly");
  if (elMonthly) elMonthly.textContent = `₹ ${(moAvg || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })} / mo`;

  const elCount = document.getElementById("proj-kpi-count");
  if (elCount) elCount.textContent = `${allProjectionsData.length} Income Streams`;
}

function renderProjectionsMatrix() {
  const thead = document.getElementById("proj-thead");
  const tbody = document.getElementById("proj-tbody");
  const tfoot = document.getElementById("proj-tfoot");
  if (!thead || !tbody || !tfoot) return;

  // Update window pill labels dynamically from current year
  const pastBtn = document.getElementById("proj-win-past");
  const nearBtn = document.getElementById("proj-win-near");
  const futBtn = document.getElementById("proj-win-future");
  const allBtn = document.getElementById("proj-win-all");
  const pastEnd = Math.max(2020, PROJ_CURRENT_YEAR - 1);
  const nearEnd = Math.min(2082, PROJ_CURRENT_YEAR + 2);
  const futStart = Math.min(2082, nearEnd + 1);
  if (pastBtn) pastBtn.textContent = `Past (2020–${pastEnd})`;
  if (nearBtn) nearBtn.textContent = `Present + 2 Yrs (${PROJ_CURRENT_YEAR}–${nearEnd})`;
  if (futBtn) futBtn.textContent = `Future (${futStart}–2050)`;
  if (allBtn) allBtn.textContent = `All Years (2020–2082)`;

  // Determine which years to display
  let displayYears = [];
  if (currentProjWindow === "PAST") {
    displayYears = Array.from({ length: Math.max(1, pastEnd - 2020 + 1) }, (_, i) => 2020 + i);
  } else if (currentProjWindow === "NEAR") {
    displayYears = Array.from({ length: Math.max(1, nearEnd - PROJ_CURRENT_YEAR + 1) }, (_, i) => PROJ_CURRENT_YEAR + i);
  } else if (currentProjWindow === "FUTURE") {
    displayYears = Array.from({ length: Math.max(1, 2050 - futStart + 1) }, (_, i) => futStart + i);
  } else {
    displayYears = Array.from({ length: 63 }, (_, i) => 2020 + i); // 2020 to 2082
  }

  // Row 1: Srikanth Age (16-02-1982)
  let r1Html = `<tr class="proj-head-row-srikanth">
    <th class="proj-col-sno" style="font-size:11px;">👤</th>
    <th class="proj-col-title" style="text-align:left; padding-left:12px; font-weight:700;">Srikanth Age (16-02-1982):</th>
    <th colspan="5" style="text-align:left; padding-left:10px; font-size:11px; font-weight:normal; opacity:0.85;">Age Milestones:</th>`;

  // Row 2: Column Headers (Bhavana and Krishna hidden to save table height)
  let r4Html = `<tr class="proj-head-row-cols">
    <th class="proj-col-sno">#</th>
    <th class="proj-col-title" style="text-align:left; padding-left:12px;">Deposit / Policy &amp; A/C</th>
    <th style="width:110px; text-align:center;">Type / Interval</th>
    <th style="width:130px; text-align:left; padding-left:8px;">Bank &amp; Branch</th>
    <th style="width:90px; text-align:center;">Nominee</th>
    <th style="width:95px; text-align:center;">Maturity</th>
    <th style="width:115px; text-align:right;">Principal (₹)</th>`;

  displayYears.forEach(y => {
    const sAge = y - DOB_SRIKANTH;
    const isCurrent = (y === PROJ_CURRENT_YEAR);
    const bgHighlight = isCurrent ? "border-left:2px solid #6366f1; border-right:2px solid #6366f1;" : "";

    r1Html += `<th style="text-align:center; min-width:98px; font-weight:800; font-size:12px; ${bgHighlight}">${sAge}</th>`;
    r4Html += `<th style="text-align:center; min-width:98px; font-weight:800; font-size:12.5px; ${bgHighlight}">${y}${isCurrent ? ' 📍' : ''}</th>`;
  });

  r1Html += `<th></th></tr>`;
  r4Html += `<th style="width:65px; text-align:center;">Action</th></tr>`;

  thead.innerHTML = r1Html + r4Html;

  // Filter items
  const search = (document.getElementById("proj-search-input")?.value || "").toLowerCase().trim();
  const filtered = allProjectionsData.filter(item => {
    if (!search) return true;
    return (item.title || "").toLowerCase().includes(search) ||
           (item.account_number || "").toLowerCase().includes(search) ||
           (item.institution || "").toLowerCase().includes(search) ||
           (item.branch || "").toLowerCase().includes(search) ||
           (item.nominee || "").toLowerCase().includes(search) ||
           (item.policy_type || "").toLowerCase().includes(search) ||
           (item.interval || "").toLowerCase().includes(search);
  });

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="${displayYears.length + 8}" style="text-align:center; padding:30px; color:var(--text-muted);">No deposits found matching search filter.</td></tr>`;
    tfoot.innerHTML = "";
    return;
  }

  // Sort rows based on selected sort mode
  const sortMode = document.getElementById("proj-sort-select")?.value || "SNO";
  const extractMaturityParts = (raw) => {
    const s = (raw || "").trim();
    // Matches YYYY-MM-DD or YYYY/MM/DD
    let m = s.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$/);
    if (m) return { y: +m[1], m: +m[2], d: +m[3], md: m[2].padStart(2, "0") + "-" + m[3].padStart(2, "0"), full: m[1] + "-" + m[2].padStart(2, "0") + "-" + m[3].padStart(2, "0") };
    // Matches DD-MM-YYYY or DD/MM/YYYY
    m = s.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
    if (m) return { y: +m[3], m: +m[2], d: +m[1], md: m[2].padStart(2, "0") + "-" + m[1].padStart(2, "0"), full: m[3] + "-" + m[2].padStart(2, "0") + "-" + m[1].padStart(2, "0") };
    return null;
  };
  if (sortMode === "MATURITY_MD") {
    filtered.sort((a, b) => {
      const pa = extractMaturityParts(a.maturity_date);
      const pb = extractMaturityParts(b.maturity_date);
      if (!pa && !pb) return 0;
      if (!pa) return 1;
      if (!pb) return -1;
      return pa.md.localeCompare(pb.md) || (pa.y - pb.y);
    });
  } else if (sortMode === "MATURITY_FULL") {
    filtered.sort((a, b) => {
      const pa = extractMaturityParts(a.maturity_date);
      const pb = extractMaturityParts(b.maturity_date);
      if (!pa && !pb) return 0;
      if (!pa) return 1;
      if (!pb) return -1;
      return pa.full.localeCompare(pb.full);
    });
  } else if (sortMode === "PRINCIPAL_DESC") {
    filtered.sort((a, b) => (parseFloat(b.principal) || 0) - (parseFloat(a.principal) || 0));
  }

  tbody.innerHTML = "";
  filtered.forEach((item, idx) => {
    const tr = document.createElement("tr");

    let rowCells = `
      <td class="proj-col-sno" style="font-family:var(--font-mono); font-size:11px; color:var(--text-muted); font-weight:700;">${item.sno || (idx + 1)}</td>
      <td class="proj-col-title" style="padding-left:12px;">
        <strong style="color:var(--text-main); font-size:13px; display:block;">${htmlEscapeText(item.title)}</strong>
        ${item.account_number ? `<span style="font-family:var(--font-mono); font-size:11px; color:#6366f1; font-weight:700; display:block;">A/C: ${renderMaskedAccountHtml(item.account_number)}</span>` : ''}
        ${item.remarks ? `<span style="font-size:10.5px; color:var(--text-muted); display:block;">${htmlEscapeText(item.remarks)}</span>` : ''}
      </td>
      <td style="text-align:center;">
        <span class="badge-tag" style="font-size:11px; font-weight:700;">${htmlEscapeText(item.interval || '—')}</span>
        ${item.policy_type ? `<div style="font-size:10.5px; color:var(--text-muted);">${htmlEscapeText(item.policy_type)}</div>` : ''}
      </td>
      <td style="text-align:left; font-size:11.5px; color:var(--text-secondary); padding-left:8px;">
        <strong>${htmlEscapeText(item.institution || '—')}</strong>
        ${item.branch ? `<div style="font-size:10.5px; color:var(--text-muted);">${htmlEscapeText(item.branch)}</div>` : ''}
      </td>
      <td style="text-align:center; font-size:11px; color:var(--text-secondary);">${htmlEscapeText(item.nominee || '—')}</td>
      <td style="text-align:center; font-family:var(--font-mono); font-size:11px; color:var(--text-muted);">${htmlEscapeText(item.maturity_date || '—')}</td>
      <td style="text-align:right; font-family:var(--font-mono); font-size:12px; font-weight:700; color:var(--text-main);">
        ${item.principal ? `₹ ${item.principal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : '—'}
      </td>
    `;

    displayYears.forEach(y => {
      const yStr = String(y);
      const amt = item.cashflows ? parseFloat(item.cashflows[yStr] || 0) : 0;
      let cellContent = `<span class="cell-empty-val">-</span>`;

      if (amt !== 0) {
        if (Math.abs(amt) >= 100000) {
          cellContent = `<span class="cell-lump-val" title="Click to Edit (₹ ${amt.toLocaleString('en-IN')})">₹ ${amt.toLocaleString("en-IN")}</span>`;
        } else if (amt > 0) {
          cellContent = `<span class="cell-inflow-val" title="Click to Edit (₹ ${amt.toLocaleString('en-IN')})">₹ ${amt.toLocaleString("en-IN")}</span>`;
        } else {
          cellContent = `<span class="cell-outflow-val" title="Click to Edit (₹ ${amt.toLocaleString('en-IN')})">-₹ ${Math.abs(amt).toLocaleString("en-IN")}</span>`;
        }
      }

      rowCells += `<td style="text-align:right; cursor:pointer;" class="proj-cell" data-item-id="${item.id}" data-year="${y}" data-amt="${amt}" data-title="${htmlEscapeText(item.title)}">${cellContent}</td>`;
    });

    rowCells += `
      <td style="text-align:center; white-space:nowrap;">
        <button type="button" class="btn-action-icon edit-proj" title="Edit Item Details">✏️</button>
        <button type="button" class="btn-action-icon del-proj" title="Delete Item" style="color:var(--amt-neg);">🗑️</button>
      </td>
    `;

    tr.innerHTML = rowCells;

    // Attach inline edit on clicking a year cell
    tr.querySelectorAll(".proj-cell").forEach(cell => {
      cell.addEventListener("click", () => {
        const itemId = parseInt(cell.getAttribute("data-item-id"), 10);
        const year = cell.getAttribute("data-year");
        const curAmt = parseFloat(cell.getAttribute("data-amt") || 0);
        const itemTitle = cell.getAttribute("data-title");
        editProjectionCellInline(itemId, year, curAmt, itemTitle);
      });
    });

    tr.querySelector(".edit-proj").onclick = () => openProjectionModal(item);
    tr.querySelector(".del-proj").onclick = () => deleteProjectionItem(item.id, item.title);

    tbody.appendChild(tr);
  });

  // Sticky Footers: TOTAL ANNUAL INFLOW & MONTHLY AVERAGE
  let footTotHtml = `<tr>
    <td class="proj-col-sno" style="font-size:11px;">💰</td>
    <td class="proj-col-title" style="text-align:left; padding-left:12px; font-weight:800; font-family:var(--font-sans); color:var(--text-main); font-size:12px;">TOTAL ANNUAL INFLOW:</td>
    <td colspan="5" style="text-align:left; padding-left:10px; font-size:11.5px; color:var(--text-muted);">Annual Sum of Inflows:</td>`;

  let footAvgHtml = `<tr>
    <td class="proj-col-sno" style="font-size:11px;">🗓️</td>
    <td class="proj-col-title" style="text-align:left; padding-left:12px; font-weight:800; font-family:var(--font-sans); color:#f59e0b; font-size:12px;">MONTHLY AVERAGE:</td>
    <td colspan="5" style="text-align:left; padding-left:10px; font-size:11.5px; color:var(--text-muted);">Annual Net ÷ 12:</td>`;

  displayYears.forEach(y => {
    const sum = allProjectionSummaries[String(y)];
    const netAmt = sum ? sum.net_amount : 0;
    const moAvg = sum ? sum.monthly_average : 0;
    const isCurrent = (y === PROJ_CURRENT_YEAR);
    const bgCol = isCurrent ? "background-color:rgba(99,102,241,0.18) !important;" : "";

    footTotHtml += `<td style="text-align:right; font-family:var(--font-mono); font-size:12.5px; font-weight:800; color:#047857; ${bgCol}">
      ${netAmt !== 0 ? `₹ ${netAmt.toLocaleString("en-IN", { minimumFractionDigits: 0 })}` : '—'}
    </td>`;

    footAvgHtml += `<td style="text-align:right; font-family:var(--font-mono); font-size:12px; font-weight:700; color:#d97706; ${bgCol}">
      ${moAvg !== 0 ? `₹ ${moAvg.toLocaleString("en-IN", { minimumFractionDigits: 0 })}` : '—'}
    </td>`;
  });

  footTotHtml += `<td></td></tr>`;
  footAvgHtml += `<td></td></tr>`;

  tfoot.innerHTML = footTotHtml + footAvgHtml;
}

async function editProjectionCellInline(itemId, year, currentAmount, itemTitle) {
  const input = prompt(`Update cashflow for "${itemTitle}" in year ${year}:

Enter expected inflow amount in ₹ (e.g. 50000, 32000, or 0 to clear):`, currentAmount || "");
  if (input === null) return;

  const newAmt = parseFloat(input.replace(/[^0-9.-]/g, "")) || 0;
  try {
    const res = await fetch("/api/projections/update-cell", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: itemId, year: String(year), amount: newAmt })
    });
    const result = await res.json();
    if (result.success) {
      await loadProjectionsData();
    } else {
      alert("Error updating cashflow: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

function openProjectionModal(item) {
  const modal = document.getElementById("modal-projection-edit");
  const delBtn = document.getElementById("btn-delete-proj-modal");
  if (!modal) return;

  currentEditingProjItem = item;

  document.getElementById("proj-edit-id").value = item ? item.id : "";
  document.getElementById("proj-edit-title").value = item ? item.title : "";
  document.getElementById("proj-edit-accno").value = item ? (item.account_number || "") : "";
  document.getElementById("proj-edit-type").value = item ? (item.policy_type || "") : "";
  document.getElementById("proj-edit-interval").value = item ? (item.interval || "Yearly") : "Yearly";
  document.getElementById("proj-edit-inst").value = item ? (item.institution || "") : "";
  document.getElementById("proj-edit-branch").value = item ? (item.branch || "") : "";
  document.getElementById("proj-edit-nominee").value = item ? (item.nominee || "") : "";
  document.getElementById("proj-edit-principal").value = item ? item.principal : "";
  document.getElementById("proj-edit-roi").value = item ? (item.roi || "") : "";
  document.getElementById("proj-edit-expected-int").value = item ? (item.expected_interest || "") : "";
  document.getElementById("proj-edit-opened").value = item ? (item.opened_date || "") : "";
  document.getElementById("proj-edit-maturity").value = item ? (item.maturity_date || "") : "";
  document.getElementById("proj-edit-status").value = item ? (item.status || "ACTIVE") : "ACTIVE";
  document.getElementById("proj-edit-remarks").value = item ? (item.remarks || "") : "";

  if (delBtn) delBtn.style.display = item ? "inline-block" : "none";
  document.getElementById("proj-modal-title").textContent = item ? "Edit Projection Item" : "Add Projection Item";

  modal.classList.add("active");
}

function closeProjectionModal() {
  const modal = document.getElementById("modal-projection-edit");
  if (modal) modal.classList.remove("active");
  currentEditingProjItem = null;
}

async function saveProjectionModal(e) {
  e.preventDefault();
  const id = document.getElementById("proj-edit-id").value;
  const title = document.getElementById("proj-edit-title").value.trim();
  const accNo = document.getElementById("proj-edit-accno").value.trim();
  const policyType = document.getElementById("proj-edit-type").value.trim();
  const interval = document.getElementById("proj-edit-interval").value;
  const inst = document.getElementById("proj-edit-inst").value.trim();
  const branch = document.getElementById("proj-edit-branch").value.trim();
  const nominee = document.getElementById("proj-edit-nominee").value.trim();
  const principal = parseFloat(document.getElementById("proj-edit-principal").value) || 0;
  const roi = parseFloat(document.getElementById("proj-edit-roi").value) || 0;
  const expectedInt = parseFloat(document.getElementById("proj-edit-expected-int").value) || 0;
  const opened = document.getElementById("proj-edit-opened").value.trim();
  const maturity = document.getElementById("proj-edit-maturity").value.trim();
  const status = document.getElementById("proj-edit-status").value;
  const remarks = document.getElementById("proj-edit-remarks").value.trim();

  const payload = {
    id: id ? parseInt(id, 10) : null,
    title: title,
    account_number: accNo,
    policy_type: policyType,
    interval: interval,
    institution: inst,
    branch: branch,
    nominee: nominee,
    principal: principal,
    roi: roi,
    expected_interest: expectedInt,
    opened_date: opened,
    maturity_date: maturity,
    status: status,
    remarks: remarks,
    cashflows: currentEditingProjItem ? currentEditingProjItem.cashflows : {}
  };

  try {
    const res = await fetch("/api/projections/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (result.success) {
      closeProjectionModal();
      loadProjectionsData();
    } else {
      alert("Error saving projection: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

async function deleteProjectionItem(itemId, itemTitle) {
  if (!confirm(`Are you sure you want to delete the projection item "${itemTitle}"?`)) return;

  try {
    const res = await fetch("/api/projections/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: itemId })
    });
    const result = await res.json();
    if (result.success) {
      closeProjectionModal();
      loadProjectionsData();
    } else {
      alert("Error deleting item: " + (result.error || "Unknown"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

function openProjectionImportModal() {
  const modal = document.getElementById("modal-projection-import-csv");
  if (modal) {
    document.getElementById("proj-csv-paste-area").value = "";
    document.getElementById("proj-csv-file-input").value = "";
    modal.classList.add("active");
  }
}

function closeProjectionImportModal() {
  const modal = document.getElementById("modal-projection-import-csv");
  if (modal) modal.classList.remove("active");
}

async function submitProjectionCsvImport() {
  const fileInput = document.getElementById("proj-csv-file-input");
  const pasteArea = document.getElementById("proj-csv-paste-area");

  let csvContent = "";
  if (fileInput && fileInput.files && fileInput.files.length > 0) {
    const file = fileInput.files[0];
    try {
      csvContent = await file.text();
    } catch (err) {
      alert("Failed to read file: " + err.message);
      return;
    }
  } else if (pasteArea && pasteArea.value.trim()) {
    csvContent = pasteArea.value.trim();
  } else {
    alert("Please select a CSV file or paste data from My_Deposits.csv.");
    return;
  }

  try {
    const res = await fetch("/api/projections/import-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ csv_content: csvContent })
    });
    const result = await res.json();
    if (result.success) {
      alert(`✅ Projection Matrix Imported Successfully!\nImported ${result.imported_count} deposit items.`);
      closeProjectionImportModal();
      loadProjectionsData();
    } else {
      alert("Import failed: " + (result.error || "Unknown error"));
    }
  } catch (err) {
    alert("Network error: " + err.message);
  }
}

function exportProjectionsCsv() {
  window.location.href = "/api/projections/export-csv";
}

// --- Feature: Raw Database (.db) Restore & Erase Operations ---
let stagedDbFile = null;

function openRestoreDbModal(file) {
  if (!file) return;
  stagedDbFile = file;

  const modal = document.getElementById("modal-db-restore");
  const fnEl = document.getElementById("restore-db-filename");
  const szEl = document.getElementById("restore-db-filesize");

  if (fnEl) fnEl.textContent = file.name;
  if (szEl) szEl.textContent = `${(file.size / 1024).toFixed(1)} KB`;

  // Default to 'merge' mode
  const mergeRadio = document.querySelector('input[name="restore-db-mode"][value="merge"]');
  if (mergeRadio) mergeRadio.checked = true;

  if (modal) modal.classList.add("active");
}

function closeRestoreDbModal() {
  const modal = document.getElementById("modal-db-restore");
  if (modal) modal.classList.remove("active");
  stagedDbFile = null;
  const fileInput = document.getElementById("file-input-db");
  if (fileInput) fileInput.value = "";
}

function openEraseDbModal() {
  const modal = document.getElementById("modal-db-erase");
  const input = document.getElementById("erase-confirm-input");
  const confirmBtn = document.getElementById("btn-confirm-erase-db");

  if (input) input.value = "";
  if (confirmBtn) confirmBtn.disabled = true;
  if (modal) modal.classList.add("active");
}

function closeEraseDbModal() {
  const modal = document.getElementById("modal-db-erase");
  if (modal) modal.classList.remove("active");
}

function setupDbRestoreAndEraseHandlers() {
  // DB Restore triggers
  const btnOpenRestore = document.getElementById("btn-open-restore-db");
  const fileInputDb = document.getElementById("file-input-db");
  const btnCloseRestore = document.getElementById("btn-close-restore-db");
  const btnCancelRestore = document.getElementById("btn-cancel-restore-db");
  const btnConfirmRestore = document.getElementById("btn-confirm-restore-db");

  if (btnOpenRestore && fileInputDb) {
    btnOpenRestore.onclick = () => fileInputDb.click();
    fileInputDb.onchange = (e) => {
      if (e.target.files && e.target.files.length > 0) {
        openRestoreDbModal(e.target.files[0]);
      }
    };
  }

  if (btnCloseRestore) btnCloseRestore.onclick = closeRestoreDbModal;
  if (btnCancelRestore) btnCancelRestore.onclick = closeRestoreDbModal;

  if (btnConfirmRestore) {
    btnConfirmRestore.onclick = async () => {
      if (!stagedDbFile) {
        alert("Please select a .db file to restore.");
        return;
      }

      const modeRadio = document.querySelector('input[name="restore-db-mode"]:checked');
      const mode = modeRadio ? modeRadio.value : "merge";

      btnConfirmRestore.disabled = true;
      btnConfirmRestore.textContent = "Restoring Database... Please wait.";

      try {
        const reader = new FileReader();
        reader.onload = async () => {
          try {
            const base64Data = reader.result.split(",")[1];
            const res = await fetch("/api/backup/restore-db", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                filename: stagedDbFile.name,
                data_base64: base64Data,
                mode: mode
              })
            });

            const result = await res.json();
            if (result.success) {
              closeRestoreDbModal();
              alert(`✓ Success!

${result.message}`);
              await loadInitialData();
              if (typeof loadSummaryData === "function") await loadSummaryData();
              if (typeof openSettingsScreen === "function") openSettingsScreen("tab-settings-backup");
            } else {
              alert(`Database Restore Failed: ${result.error || "Unknown error"}`);
            }
          } catch (err) {
            alert(`Restore Error: ${err.message}`);
          } finally {
            btnConfirmRestore.disabled = false;
            btnConfirmRestore.textContent = "⚡ Proceed with Restore";
          }
        };
        reader.readAsDataURL(stagedDbFile);
      } catch (err) {
        alert(`Failed to read file: ${err.message}`);
        btnConfirmRestore.disabled = false;
        btnConfirmRestore.textContent = "⚡ Proceed with Restore";
      }
    };
  }

  // DB Erase triggers
  const btnOpenErase = document.getElementById("btn-open-erase-db");
  const btnCloseErase = document.getElementById("btn-close-erase-db");
  const btnCancelErase = document.getElementById("btn-cancel-erase-db");
  const btnConfirmErase = document.getElementById("btn-confirm-erase-db");
  const eraseInput = document.getElementById("erase-confirm-input");

  if (btnOpenErase) btnOpenErase.onclick = openEraseDbModal;
  if (btnCloseErase) btnCloseErase.onclick = closeEraseDbModal;
  if (btnCancelErase) btnCancelErase.onclick = closeEraseDbModal;

  if (eraseInput && btnConfirmErase) {
    eraseInput.oninput = () => {
      btnConfirmErase.disabled = (eraseInput.value.trim().toUpperCase() !== "RESET");
    };
  }

  if (btnConfirmErase) {
    btnConfirmErase.onclick = async () => {
      btnConfirmErase.disabled = true;
      btnConfirmErase.textContent = "Erasing Database...";

      try {
        const res = await fetch("/api/backup/erase-db", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ confirmation: eraseInput.value })
        });

        const result = await res.json();
        if (result.success) {
          closeEraseDbModal();
          alert(`✓ Database Erased Successfully!

${result.message}

A clean database has been prepared.`);
          await loadInitialData();
          if (typeof loadSummaryData === "function") await loadSummaryData();
          switchScreen("screen-dashboard", "Financial Dashboard");
        } else {
          alert(`Erase Failed: ${result.error || "Unknown error"}`);
        }
      } catch (err) {
        alert(`Erase Error: ${err.message}`);
      } finally {
        btnConfirmErase.disabled = false;
        btnConfirmErase.textContent = "🗑️ Yes, Erase All Data";
      }
    };
  }
}
