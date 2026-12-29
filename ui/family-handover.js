/* family-handover.js - Client-side AES-256-GCM encrypted backup export for e-Samsara */
(function () {
  "use strict";

  const PBKDF2_ITERATIONS = 250000;

  function bytesToBase64(bytes) {
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }

  async function encryptSnapshot(snapshotObj, password) {
    if (!window.crypto || !window.crypto.subtle) {
      throw new Error("Web Crypto API is unavailable in this browser.");
    }
    const salt = crypto.getRandomValues(new Uint8Array(16));
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const enc = new TextEncoder();

    const keyMaterial = await crypto.subtle.importKey(
      "raw",
      enc.encode(password),
      { name: "PBKDF2" },
      false,
      ["deriveKey"]
    );
    const aesKey = await crypto.subtle.deriveKey(
      {
        name: "PBKDF2",
        salt,
        iterations: PBKDF2_ITERATIONS,
        hash: "SHA-256",
      },
      keyMaterial,
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt"]
    );
    const plaintext = enc.encode(JSON.stringify(snapshotObj));
    const cipherBuf = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, aesKey, plaintext);

    return {
      format: "esamsara-encrypted-handover",
      version: 1,
      created_at: new Date().toISOString(),
      company: snapshotObj.company || "e-Samsara",
      kdf: {
        name: "PBKDF2",
        hash: "SHA-256",
        iterations: PBKDF2_ITERATIONS,
        salt: bytesToBase64(salt),
      },
      cipher: "AES-256-GCM",
      iv: bytesToBase64(iv),
      ciphertext: bytesToBase64(new Uint8Array(cipherBuf)),
    };
  }

  function safeFilePart(name) {
    return String(name || "eSamsara").replace(/[^a-zA-Z0-9_-]+/g, "_").replace(/^_+|_+$/g, "") || "eSamsara";
  }

  function triggerDownload(text, filename, mimeType) {
    const blob = new Blob([text], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function escapeAttr(val) {
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/"/g, "&quot;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function initFamilyHandover() {
    const btnOpen = document.getElementById("btn-open-family-handover");
    const btnDownloadViewer = document.getElementById("btn-download-handover-viewer");
    const dialog = document.getElementById("dialog-family-handover");
    if (!dialog) return;

    const btnClose = document.getElementById("fh-btn-close");
    const form = document.getElementById("fh-form");
    const pwInput = document.getElementById("fh-password");
    const pwConfirm = document.getElementById("fh-password-confirm");
    const notesInput = document.getElementById("fh-notes");
    const folderInput = document.getElementById("fh-drive-folder");
    const exportPdfChk = document.getElementById("fh-export-pdf");
    const pdfMaskChk = document.getElementById("fh-pdf-mask-accounts");
    const saveLatestChk = document.getElementById("fh-save-latest");
    const includeViewerChk = document.getElementById("fh-include-viewer");
    const contactsContainer = document.getElementById("fh-contacts-list");
    const btnAddContact = document.getElementById("fh-btn-add-contact");
    const statusEl = document.getElementById("fh-status");
    const submitBtn = document.getElementById("fh-btn-export");
    const lastExportEl = document.getElementById("fh-last-exported");

    function setStatus(msg, kind) {
      if (!statusEl) return;
      statusEl.textContent = msg || "";
      statusEl.style.color = kind === "error" ? "#ef4444" : (kind === "ok" ? "#10b981" : "var(--text-muted)");
    }

    function addContactRow(contact) {
      const c = contact || {};
      const row = document.createElement("div");
      row.className = "fh-contact-row";
      row.style.cssText = "display:grid; grid-template-columns:1.1fr 0.9fr 1fr 1.1fr auto; gap:6px; align-items:center; margin-bottom:6px;";
      row.innerHTML = `
        <input type="text" class="form-control fh-c-name" placeholder="Name" value="${escapeAttr(c.name)}" style="font-size:12px; padding:6px 8px;" />
        <input type="text" class="form-control fh-c-role" placeholder="Role (e.g. CA)" value="${escapeAttr(c.role)}" style="font-size:12px; padding:6px 8px;" />
        <input type="text" class="form-control fh-c-phone" placeholder="Phone" value="${escapeAttr(c.phone)}" style="font-size:12px; padding:6px 8px;" />
        <input type="text" class="form-control fh-c-email" placeholder="Email / Note" value="${escapeAttr(c.email || c.notes)}" style="font-size:12px; padding:6px 8px;" />
        <button type="button" class="btn-secondary fh-c-remove" title="Remove contact" style="padding:5px 8px; font-size:12px;">✕</button>
      `;
      row.querySelector(".fh-c-remove").addEventListener("click", () => row.remove());
      contactsContainer.appendChild(row);
    }

    function collectContacts() {
      const rows = contactsContainer.querySelectorAll(".fh-contact-row");
      const list = [];
      rows.forEach((row) => {
        const name = row.querySelector(".fh-c-name").value.trim();
        const role = row.querySelector(".fh-c-role").value.trim();
        const phone = row.querySelector(".fh-c-phone").value.trim();
        const extra = row.querySelector(".fh-c-email").value.trim();
        if (!name && !role && !phone && !extra) return;
        const isEmail = extra.includes("@") && !extra.includes(" ");
        list.push({
          name,
          role,
          phone,
          email: isEmail ? extra : "",
          notes: isEmail ? "" : extra,
        });
      });
      return list;
    }

    async function loadMeta() {
      setStatus("Loading saved handover notes...", "info");
      try {
        const resp = await fetch("/api/backup/handover/meta");
        if (!resp.ok) throw new Error("Failed to load handover settings.");
        const meta = await resp.json();
        notesInput.value = meta.emergency_notes || "";
        folderInput.value = meta.drive_folder_path || "";
        contactsContainer.innerHTML = "";
        if (Array.isArray(meta.contacts) && meta.contacts.length) {
          meta.contacts.forEach((c) => addContactRow(c));
        } else {
          addContactRow({ role: "CA / Tax Advisor" });
        }
        if (lastExportEl) {
          lastExportEl.textContent = meta.last_exported_at
            ? `Last backup created: ${meta.last_exported_at.replace("T", " ")}`
            : "No Family Handover backup created yet.";
        }
        setStatus("", "info");
      } catch (err) {
        setStatus(err.message || "Could not load metadata.", "error");
      }
    }

    if (btnOpen) {
      btnOpen.addEventListener("click", async () => {
        pwInput.value = "";
        pwConfirm.value = "";
        if (typeof dialog.showModal === "function") dialog.showModal();
        else dialog.setAttribute("open", "open");
        await loadMeta();
        pwInput.focus();
      });
    }

    if (btnDownloadViewer) {
      btnDownloadViewer.addEventListener("click", () => {
        window.location.href = "/api/backup/export/handover-viewer";
      });
    }

    if (btnClose) {
      btnClose.addEventListener("click", () => dialog.close());
    }

    if (btnAddContact) {
      btnAddContact.addEventListener("click", () => addContactRow({}));
    }

    if (exportPdfChk && pdfMaskChk) {
      exportPdfChk.addEventListener("change", () => {
        pdfMaskChk.disabled = !exportPdfChk.checked;
      });
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const pw = pwInput.value;
      const pw2 = pwConfirm.value;
      if (!pw || pw.length < 8) {
        setStatus("Please use a master password of at least 8 characters.", "error");
        pwInput.focus();
        return;
      }
      if (pw !== pw2) {
        setStatus("Passwords do not match. Please re-enter.", "error");
        pwConfirm.focus();
        return;
      }

      submitBtn.disabled = true;
      setStatus("Building snapshot and encrypting with AES-256-GCM...", "info");
      try {
        const contacts = collectContacts();
        const driveFolder = folderInput.value.trim();
        const snapResp = await fetch("/api/backup/handover/snapshot", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            save_meta: true,
            emergency_notes: notesInput.value,
            contacts,
            drive_folder_path: driveFolder,
          }),
        });
        const snapshot = await snapResp.json();
        if (!snapResp.ok || snapshot.error) {
          throw new Error(snapshot.error || "Failed to generate snapshot.");
        }

        const envelope = await encryptSnapshot(snapshot, pw);
        const envelopeText = JSON.stringify(envelope, null, 2);
        const dateStamp = new Date().toISOString().slice(0, 10);
        const safeCo = safeFilePart(snapshot.company);
        const filename = `eSamsara_Family_Handover_${safeCo}_${dateStamp}.enc.json`;
        const pdfFilename = `eSamsara_Family_Handover_${safeCo}_${dateStamp}.pdf`;
        const saveLatest = !!(saveLatestChk && saveLatestChk.checked);
        const wantPdf = !!(exportPdfChk && exportPdfChk.checked);
        const maskPdf = !!(pdfMaskChk && pdfMaskChk.checked);
        const savedList = [];

        if (driveFolder) {
          const saveResp = await fetch("/api/backup/handover/save-to-folder", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              folder_path: driveFolder,
              filename,
              envelope,
              save_latest_copy: saveLatest,
              include_viewer: !!(includeViewerChk && includeViewerChk.checked),
            }),
          });
          const saveRes = await saveResp.json();
          if (!saveResp.ok || saveRes.error) {
            throw new Error(saveRes.error || "Could not save to the specified folder.");
          }
          savedList.push(...(saveRes.saved_files || []));

          if (wantPdf) {
            setStatus("Generating password-protected AES-256 PDF...", "info");
            const pdfResp = await fetch("/api/backup/handover/export-pdf", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                password: pw,
                folder_path: driveFolder,
                filename: pdfFilename,
                save_latest_copy: saveLatest,
                mask_accounts: maskPdf,
                emergency_notes: notesInput.value,
                contacts,
              }),
            });
            const pdfRes = await pdfResp.json();
            if (!pdfResp.ok || pdfRes.error) {
              throw new Error(pdfRes.error || "Failed to save encrypted PDF.");
            }
            savedList.push(...(pdfRes.saved_files || []));
          }

          setStatus(`Saved securely (${savedList.length} files): ${savedList.join(" | ")}`, "ok");
        } else {
          triggerDownload(envelopeText, filename, "application/json; charset=utf-8");
          if (saveLatest) {
            setTimeout(() => {
              triggerDownload(envelopeText, "eSamsara_Family_Handover_Latest.enc.json", "application/json; charset=utf-8");
            }, 350);
          }
          if (wantPdf) {
            setStatus("Generating password-protected AES-256 PDF...", "info");
            const pdfResp = await fetch("/api/backup/handover/export-pdf", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                password: pw,
                filename: pdfFilename,
                mask_accounts: maskPdf,
                emergency_notes: notesInput.value,
                contacts,
              }),
            });
            if (!pdfResp.ok) {
              let errMsg = "Failed to generate encrypted PDF.";
              try { const errData = await pdfResp.json(); if (errData.error) errMsg = errData.error; } catch (_) {}
              throw new Error(errMsg);
            }
            const blob = await pdfResp.blob();
            const pdfUrl = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = pdfUrl;
            link.download = pdfFilename;
            document.body.appendChild(link);
            link.click();
            link.remove();
            if (saveLatest) {
              setTimeout(() => {
                const link2 = document.createElement("a");
                link2.href = pdfUrl;
                link2.download = "eSamsara_Family_Handover_Latest.pdf";
                document.body.appendChild(link2);
                link2.click();
                link2.remove();
                setTimeout(() => URL.revokeObjectURL(pdfUrl), 1500);
              }, 700);
            } else {
              setTimeout(() => URL.revokeObjectURL(pdfUrl), 1500);
            }
          }
          setStatus(
            wantPdf
              ? `Downloaded encrypted JSON & password-protected PDF (${pdfFilename}).`
              : (saveLatest ? `Downloaded: ${filename} & eSamsara_Family_Handover_Latest.enc.json` : `Downloaded encrypted backup: ${filename}`),
            "ok"
          );
        }

        pwInput.value = "";
        pwConfirm.value = "";
        if (lastExportEl) {
          lastExportEl.textContent = `Last backup created: ${new Date().toISOString().slice(0, 19).replace("T", " ")}`;
        }
      } catch (err) {
        setStatus(err.message || "Encryption or export failed.", "error");
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initFamilyHandover);
  } else {
    initFamilyHandover();
  }
})();
