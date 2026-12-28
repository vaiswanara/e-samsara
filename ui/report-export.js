(function initReportExports() {
  const TARGETS = [
    { id: "screen-daybook", name: "Day_Book" },
    { id: "screen-cashbank", name: "Cash_Bank_Balances" },
    { id: "screen-statement", name: "Ledger_Statement" },
    { id: "screen-group-summary", name: "Group_Summary" },
    { id: "screen-pnl", name: "Income_Expenditure" },
    { id: "screen-investments", name: "Investments_FDs", toolbarSelector: "#ir-root .btn-primary#ir-btn-import" },
  ];

  // Add clean print styles so PDF output shows only the active report card.
  const style = document.createElement("style");
  style.textContent = `
    @media print {
      #sidebar, #top-navbar, #shortcut-bar, .shortcuts-bar, .window-close-btn,
      .btn-report-export, #ir-lbl-inv, #ir-lbl-ev, #ir-btn-import, #ir-btn-sync-notes,
      #ir-btn-add-inv, details { display: none !important; }
      #app-shell, #main-area, .screen.active, .report-container, .report-card {
        display: block !important; width: 100% !important; max-width: 100% !important;
        margin: 0 !important; padding: 8px !important; border: none !important; box-shadow: none !important;
      }
      .screen:not(.active) { display: none !important; }
      table { width: 100% !important; border-collapse: collapse !important; font-size: 11px !important; }
      th, td { border: 1px solid #cbd5e1 !important; padding: 4px 6px !important; }
    }
  `;
  document.head.appendChild(style);

  function csvEscape(val) {
    const str = String(val ?? "").replace(/\s+/g, " ").trim();
    if (/[",\n\r]/.test(str)) return `"${str.replace(/"/g, '""')}"`;
    return str;
  }

  function findVisibleTable(section) {
    const tables = [...section.querySelectorAll("table")];
    for (const table of tables) {
      if (table.closest("[hidden]")) continue;
      const style = window.getComputedStyle(table);
      if (style.display === "none" || style.visibility === "hidden") continue;
      let parent = table.parentElement;
      let hidden = false;
      while (parent && parent !== section) {
        if (parent.hasAttribute("hidden") || window.getComputedStyle(parent).display === "none") {
          hidden = true;
          break;
        }
        parent = parent.parentElement;
      }
      if (!hidden) return table;
    }
    return null;
  }

  function exportTableCsv(section, baseName) {
    const table = findVisibleTable(section);
    if (!table) {
      alert("No visible table found to export on this screen.");
      return;
    }
    const rows = [];
    const trs = [...table.querySelectorAll("tr")];
    let skipActionIdx = -1;

    for (const tr of trs) {
      if (tr.closest("thead") && skipActionIdx === -1) {
        const headers = [...tr.querySelectorAll("th, td")];
        skipActionIdx = headers.findIndex(th => /^(action|actions)$/i.test((th.textContent || "").trim()));
      }
      const cells = [...tr.querySelectorAll("th, td")];
      if (!cells.length) continue;
      const values = cells
        .filter((_, idx) => idx !== skipActionIdx)
        .map(cell => csvEscape(cell.innerText || cell.textContent || ""));
      rows.push(values.join(","));
    }

    if (rows.length <= 1) {
      alert("No data rows available to export yet.");
      return;
    }
    const companyRaw = (document.getElementById("company-name")?.textContent || "").replace(/[^a-zA-Z0-9_-]+/g, "_").replace(/^_+|_+$/g, "");
    const today = new Date();
    const dateStamp = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    const filename = [baseName, companyRaw, dateStamp].filter(Boolean).join("_") + ".csv";

    const blob = new Blob(["\uFEFF" + rows.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function addButtons() {
    for (const cfg of TARGETS) {
      const section = document.getElementById(cfg.id);
      if (!section || section.dataset.exportReady === "1") continue;

      let container = null;
      if (cfg.toolbarSelector) {
        const anchor = section.querySelector(cfg.toolbarSelector);
        container = anchor?.parentElement || null;
      } else {
        container = section.querySelector(".toolbar-right");
      }
      if (!container) continue;

      const csvBtn = document.createElement("button");
      csvBtn.type = "button";
      csvBtn.className = "btn-secondary btn-report-export";
      csvBtn.style.cssText = "padding:6px 12px; font-size:12.5px; white-space:nowrap;";
      csvBtn.title = `Export ${cfg.name.replace(/_/g, " ")} as CSV`;
      csvBtn.textContent = "↓ CSV";
      csvBtn.onclick = () => exportTableCsv(section, cfg.name);

      const pdfBtn = document.createElement("button");
      pdfBtn.type = "button";
      pdfBtn.className = "btn-secondary btn-report-export";
      pdfBtn.style.cssText = "padding:6px 12px; font-size:12.5px; white-space:nowrap;";
      pdfBtn.title = `Print / Save ${cfg.name.replace(/_/g, " ")} as PDF`;
      pdfBtn.textContent = "🖨️ PDF";
      pdfBtn.onclick = () => window.print();

      const closeBtn = container.querySelector(".window-close-btn");
      if (closeBtn) {
        container.insertBefore(csvBtn, closeBtn);
        container.insertBefore(pdfBtn, closeBtn);
      } else {
        container.appendChild(csvBtn);
        container.appendChild(pdfBtn);
      }
      section.dataset.exportReady = "1";
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", addButtons);
  } else {
    addButtons();
  }
})();
