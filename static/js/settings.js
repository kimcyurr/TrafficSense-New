// /* Settings page (admin only) — save as static/js/settings.js */
// (function () {
//   const $ = s => document.querySelector(s);
//   const FIELDS = ["conf_violation", "conf_vehicle", "conf_plate", "plate_votes_required", "duplicate_cooldown_sec"];
//   const RANGES = FIELDS.slice(0, 3);

//   async function api(url, opts) {
//     const r = await fetch(url, Object.assign({ credentials: "same-origin" }, opts));
//     if (r.status === 401) throw new Error("Your session has expired. Log in again.");
//     if (r.status === 403) throw new Error("Admin access is required.");
//     if (!r.ok) {
//       const e = await r.json().catch(() => ({}));
//       const d = Array.isArray(e.detail) ? e.detail.map(x => x.loc.slice(-1) + ": " + x.msg).join("; ") : e.detail;
//       throw new Error(d || "Request failed (" + r.status + ").");
//     }
//     return r.json();
//   }
//   function say(el, text, ok) { el.textContent = text; el.className = "st-msg " + (ok ? "ok" : "bad"); }

//   /* detection */
//   function showValue(f) {
//     $("#st-o-" + f).textContent = Math.round(parseFloat($("#st-" + f).value) * 100) + "%";
//   }
//   async function loadDetection() {
//     try {
//       const s = await api("/api/admin/detection-settings");
//       FIELDS.forEach(f => { $("#st-" + f).value = s[f]; });
//       RANGES.forEach(showValue);
//       $("#st-det-msg").textContent = "";
//     } catch (e) { say($("#st-det-msg"), e.message, false); }
//   }
//   async function saveDetection(ev) {
//     ev.preventDefault();
//     const body = {};
//     FIELDS.forEach(f => { body[f] = Number($("#st-" + f).value); });
//     try {
//       await api("/api/admin/detection-settings", {
//         method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
//       });
//       say($("#st-det-msg"), "Saved.", true);
//     } catch (e) { say($("#st-det-msg"), e.message, false); }
//   }

//   /* activity log */
//   async function loadLog() {
//     const body = $("#st-log-body");
//     try {
//       const rows = await api("/api/admin/audit-logs?limit=100");
//       body.replaceChildren();
//       if (!rows.length) {
//         body.innerHTML = '<tr><td colspan="4" class="empty-row">No activity recorded yet.</td></tr>';
//         return;
//       }
//       $("#st-log-msg").textContent = "";
//       rows.forEach(r => {
//         const tr = document.createElement("tr");
//         [new Date(r.timestamp).toLocaleString(), r.username, r.action, r.details].forEach(v => {
//           const td = document.createElement("td");
//           td.textContent = v == null ? "" : v;
//           tr.appendChild(td);
//         });
//         body.appendChild(tr);
//       });
//     } catch (e) { say($("#st-log-msg"), e.message, false); }
//   }

//   /* system status */
//   function dot(el, cls, text) {
//     el.replaceChildren();
//     const d = document.createElement("span");
//     d.className = "st-dot " + cls;
//     el.append(d, text);
//   }
//   async function loadStatus() {
//     try {
//       const s = await api("/api/admin/system-status");
//       dot($("#st-s-db"), s.database === "online" ? "ok" : "bad", s.database);
//       dot($("#st-s-det"), s.detection ? "ok" : "", s.detection || "unknown");
//       $("#st-s-plates").textContent = s.storage_mb.captured_plates + " MB";
//       $("#st-s-viol").textContent = s.storage_mb.captured_violations + " MB";
//       $("#st-sys-msg").textContent = "";
//     } catch (e) { say($("#st-sys-msg"), e.message, false); }
//   }

//   /* tabs */
//   function openTab(name) {
//     document.querySelectorAll(".st-tab").forEach(t => t.classList.toggle("active", t.dataset.tab === name));
//     ["det", "log", "sys"].forEach(n => { $("#st-" + n).hidden = n !== name; });
//     ({ det: loadDetection, log: loadLog, sys: loadStatus })[name]();
//   }

//   function init() {
//     if (!$("#page-settings")) return;
//     document.querySelectorAll(".st-tab").forEach(t => t.addEventListener("click", () => openTab(t.dataset.tab)));
//     RANGES.forEach(f => $("#st-" + f).addEventListener("input", () => showValue(f)));
//     $("#st-form").addEventListener("submit", saveDetection);
//     $("#st-log-refresh").addEventListener("click", loadLog);
//     $("#st-sys-refresh").addEventListener("click", loadStatus);
//     const nav = document.querySelector('[data-page="settings"]');
//     if (nav) nav.addEventListener("click", () => openTab("det"));
//     setInterval(() => {
//       if ($("#page-settings").classList.contains("active") && !$("#st-sys").hidden) loadStatus();
//     }, 10000);
//   }
//   document.addEventListener("DOMContentLoaded", init);
// })();


/* Settings page — Admin settings + Enforcer account settings */
(function () {
  const $ = s => document.querySelector(s);

  const FIELDS = [
    "conf_violation",
    "conf_vehicle",
    "conf_plate",
    "plate_votes_required",
    "duplicate_cooldown_sec"
  ];

  const RANGES = FIELDS.slice(0, 3);

  const CURRENT_ROLE = window.CURRENT_USER?.role || "";

  async function api(url, opts) {
    const r = await fetch(url, Object.assign({
      credentials: "same-origin"
    }, opts));

    if (r.status === 401) {
      throw new Error("Your session has expired. Log in again.");
    }

    if (r.status === 403) {
      throw new Error("You do not have permission to perform this action.");
    }

    if (!r.ok) {
      const e = await r.json().catch(() => ({}));
      const d = Array.isArray(e.detail)
        ? e.detail.map(x => x.loc.slice(-1) + ": " + x.msg).join("; ")
        : e.detail;

      throw new Error(d || e.error || "Request failed (" + r.status + ").");
    }

    return r.json();
  }

  function say(el, text, ok) {
    if (!el) return;
    el.textContent = text;
    el.className = "st-msg " + (ok ? "ok" : "bad");
  }

  /* =========================
     ADMIN: DETECTION SETTINGS
  ========================= */

  function showValue(f) {
    const input = $("#st-" + f);
    const output = $("#st-o-" + f);

    if (!input || !output) return;

    output.textContent =
      Math.round(parseFloat(input.value) * 100) + "%";
  }

  async function loadDetection() {
    try {
      const s = await api("/api/admin/detection-settings");

      FIELDS.forEach(f => {
        const input = $("#st-" + f);
        if (input) input.value = s[f];
      });

      RANGES.forEach(showValue);

      if ($("#st-det-msg")) {
        $("#st-det-msg").textContent = "";
      }
    } catch (e) {
      say($("#st-det-msg"), e.message, false);
    }
  }

  async function saveDetection(ev) {
    ev.preventDefault();

    const body = {};

    FIELDS.forEach(f => {
      body[f] = Number($("#st-" + f).value);
    });

    try {
      await api("/api/admin/detection-settings", {
        method: "PUT",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(body)
      });

      say($("#st-det-msg"), "Saved.", true);
    } catch (e) {
      say($("#st-det-msg"), e.message, false);
    }
  }

  /* =========================
     ADMIN: ACTIVITY LOG
  ========================= */

  async function loadLog() {
    const body = $("#st-log-body");
    if (!body) return;

    try {
      const rows = await api("/api/admin/audit-logs?limit=100");

      body.replaceChildren();

      if (!rows.length) {
        body.innerHTML =
          '<tr><td colspan="4" class="empty-row">No activity recorded yet.</td></tr>';
        return;
      }

      if ($("#st-log-msg")) {
        $("#st-log-msg").textContent = "";
      }

      rows.forEach(r => {
        const tr = document.createElement("tr");

        [
          new Date(r.timestamp).toLocaleString(),
          r.username,
          r.action,
          r.details
        ].forEach(v => {
          const td = document.createElement("td");
          td.textContent = v == null ? "" : v;
          tr.appendChild(td);
        });

        body.appendChild(tr);
      });
    } catch (e) {
      say($("#st-log-msg"), e.message, false);
    }
  }

  /* =========================
     ADMIN: SYSTEM STATUS
  ========================= */

  function dot(el, cls, text) {
    if (!el) return;

    el.replaceChildren();

    const d = document.createElement("span");
    d.className = "st-dot " + cls;

    el.append(d, text);
  }

  async function loadStatus() {
    try {
      const s = await api("/api/admin/system-status");

      dot(
        $("#st-s-db"),
        s.database === "online" ? "ok" : "bad",
        s.database
      );

      dot(
        $("#st-s-det"),
        s.detection ? "ok" : "",
        s.detection || "unknown"
      );

      if ($("#st-s-plates")) {
        $("#st-s-plates").textContent =
          s.storage_mb.captured_plates + " MB";
      }

      if ($("#st-s-viol")) {
        $("#st-s-viol").textContent =
          s.storage_mb.captured_violations + " MB";
      }

      if ($("#st-sys-msg")) {
        $("#st-sys-msg").textContent = "";
      }
    } catch (e) {
      say($("#st-sys-msg"), e.message, false);
    }
  }

  /* =========================
     ENFORCER: CHANGE PASSWORD
  ========================= */

  async function changeEnforcerPassword(ev) {
    ev.preventDefault();

    const form = $("#enforcer-password-form");
    const message = $("#enforcer-password-msg");

    const currentPassword = $("#enforcer-current-password").value;
    const newPassword = $("#enforcer-new-password").value;
    const confirmPassword = $("#enforcer-confirm-password").value;

    if (newPassword.length < 8) {
      say(message, "New password must be at least 8 characters.", false);
      return;
    }

    if (newPassword !== confirmPassword) {
      say(message, "The new passwords do not match.", false);
      return;
    }

    if (currentPassword === newPassword) {
      say(message, "Your new password must be different from your current password.", false);
      return;
    }

    const submitButton = form.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    submitButton.textContent = "Updating...";

    try {
      const body = new URLSearchParams({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword
      });

      const result = await api("/api/enforcer/change-password", {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded"
        },
        body: body.toString()
      });

      say(message, result.message || "Password updated successfully.", true);

      form.reset();
    } catch (e) {
      say(message, e.message, false);
    } finally {
      submitButton.disabled = false;
      submitButton.textContent = "Update Password";
    }
  }

  /* =========================
     TAB CONTROL
  ========================= */

function openTab(name) {
  const isAdmin = CURRENT_ROLE === "admin";
  const isEnforcer = CURRENT_ROLE === "enforcer";

  if (isEnforcer) {
    name = "account";
  }

  if (isAdmin && name === "account") {
    name = "det";
  }

  document.querySelectorAll(".st-tab").forEach(tab => {
    tab.classList.toggle("active", tab.dataset.tab === name);
  });

  ["det", "log", "sys", "account"].forEach(n => {
    const pane = $("#st-" + n);
    if (pane) {
      pane.hidden = n !== name;
    }
  });

  const loaders = {
    det: loadDetection,
    log: loadLog,
    sys: loadStatus
  };

  if (loaders[name]) {
    loaders[name]();
  }
}

  /* =========================
     INITIALIZATION
  ========================= */

  function init() {
    if (!$("#page-settings")) return;

    const isAdmin = CURRENT_ROLE === "admin";
    const isEnforcer = CURRENT_ROLE === "enforcer";

    const adminTabs = ["det", "log", "sys"];

    // Show only the tabs allowed for the logged-in role.
    // Admin sees admin tabs. Enforcer does not need an Account tab button.
document.querySelectorAll(".st-tab").forEach(tab => {
  const name = tab.dataset.tab;

  if (isAdmin) {
    tab.hidden = name === "account";
  } else {
    tab.hidden = true;
  }
});

    // Admin-only settings panes are unavailable to Enforcers.
    if (!isAdmin) {
      adminTabs.forEach(name => {
        const pane = $("#st-" + name);
        if (pane) pane.hidden = true;
      });
    }

    // Enforcer-only Account pane is unavailable to Admins.
    if (!isEnforcer && $("#st-account")) {
      $("#st-account").hidden = true;
    }

    document.querySelectorAll(".st-tab").forEach(tab => {
      tab.addEventListener("click", () => {
        openTab(tab.dataset.tab);
      });
    });

    if (isAdmin) {
      RANGES.forEach(f => {
        const input = $("#st-" + f);
        if (input) {
          input.addEventListener("input", () => showValue(f));
        }
      });

      if ($("#st-form")) {
        $("#st-form").addEventListener("submit", saveDetection);
      }

      if ($("#st-log-refresh")) {
        $("#st-log-refresh").addEventListener("click", loadLog);
      }

      if ($("#st-sys-refresh")) {
        $("#st-sys-refresh").addEventListener("click", loadStatus);
      }
    }

    if (isEnforcer && $("#enforcer-password-form")) {
      $("#enforcer-password-form").addEventListener(
        "submit",
        changeEnforcerPassword
      );
    }

    const nav = document.querySelector('[data-page="settings"]');

    if (nav) {
      nav.addEventListener("click", () => {
        openTab(isEnforcer ? "account" : "det");
      });
    }

    // Refresh System Status only for Admins.
    if (isAdmin) {
      setInterval(() => {
        const settingsPage = $("#page-settings");
        const systemPane = $("#st-sys");

        if (
          settingsPage &&
          systemPane &&
          settingsPage.classList.contains("active") &&
          !systemPane.hidden
        ) {
          loadStatus();
        }
      }, 10000);
    }

    // Select the correct initial tab.
    if (isEnforcer) {
  openTab("account");
} else {
  openTab("det");
}
  }

  document.addEventListener("DOMContentLoaded", init);
})();
