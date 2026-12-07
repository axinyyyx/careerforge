/* CareerForge AI — LocalStorage & Cookie Persistence for Guest & Theme Preferences */

(function () {
  const THEME_KEY = "cf_theme";
  const WORKSPACE_KEY = "cf_guest_workspace_v1";
  const DRAFT_PREFIX = "cf_draft_v1:";

  function setCookie(name, value, days) {
    const maxAge = days * 24 * 60 * 60;
    document.cookie = name + "=" + encodeURIComponent(value) + "; path=/; max-age=" + maxAge + "; SameSite=Lax";
  }

  function getCookie(name) {
    const prefix = name + "=";
    const parts = document.cookie.split(";");
    for (let i = 0; i < parts.length; i++) {
      const item = parts[i].trim();
      if (item.indexOf(prefix) === 0) {
        return decodeURIComponent(item.substring(prefix.length));
      }
    }
    return "";
  }

  // 1. Theme Management (Light / Dark Soft UI persisted in localStorage + cookie)
  function getPreferredTheme() {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      if (saved === "light" || saved === "dark") return saved;
    } catch (e) {}
    const cookieTheme = getCookie(THEME_KEY);
    if (cookieTheme === "light" || cookieTheme === "dark") return cookieTheme;
    return document.documentElement.getAttribute("data-theme") || "light";
  }

  function applyTheme(theme) {
    const valid = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", valid);
    try {
      localStorage.setItem(THEME_KEY, valid);
    } catch (e) {}
    setCookie(THEME_KEY, valid, 365);

    document.querySelectorAll("[data-theme-label]").forEach(function (el) {
      el.textContent = valid === "dark" ? "Dark Mode" : "Light Mode";
    });
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.setAttribute("aria-pressed", valid === "dark" ? "true" : "false");
    });
  }

  // Apply immediately
  applyTheme(getPreferredTheme());

  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(getPreferredTheme());

    document.addEventListener("click", function (e) {
      const toggle = e.target.closest("[data-theme-toggle]");
      if (!toggle) return;
      const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      applyTheme(current === "dark" ? "light" : "dark");
    });

    // 2. Sync Guest Workspace Snapshot into localStorage + Cookie
    const body = document.body;
    const isGuest = body && body.dataset.guestMode === "true";
    const userLabel = (body && body.dataset.userLabel) || "Guest";
    try {
      const snapshot = {
        mode: isGuest ? "guest" : "registered",
        user: userLabel,
        lastPath: window.location.pathname,
        theme: getPreferredTheme(),
        updatedAt: new Date().toISOString(),
      };
      localStorage.setItem(WORKSPACE_KEY, JSON.stringify(snapshot));
      setCookie("cf_workspace_mode", snapshot.mode, 30);
    } catch (e) {}

    // 3. Auto-save & restore form drafts in localStorage (skip passwords & files)
    const draftKey = DRAFT_PREFIX + window.location.pathname;
    document.querySelectorAll("form[data-persist-draft]").forEach(function (form) {
      try {
        const raw = localStorage.getItem(draftKey);
        if (raw) {
          const saved = JSON.parse(raw);
          Object.keys(saved).forEach(function (name) {
            const field = form.elements[name];
            if (!field || field.type === "password" || field.type === "file" || field.type === "hidden") return;
            if (!field.value) {
              field.value = saved[name];
            }
          });
        }
      } catch (e) {}

      form.addEventListener("input", function () {
        const payload = {};
        Array.from(form.elements).forEach(function (el) {
          if (!el.name || el.type === "password" || el.type === "file" || el.type === "hidden" || el.name === "csrfmiddlewaretoken") return;
          if (el.type === "checkbox" || el.type === "radio") {
            if (el.checked) payload[el.name] = el.value;
          } else {
            payload[el.name] = el.value;
          }
        });
        try {
          localStorage.setItem(draftKey, JSON.stringify(payload));
        } catch (e) {}
      });

      form.addEventListener("submit", function () {
        try {
          localStorage.removeItem(draftKey);
        } catch (e) {}
      });
    });

    // Clear localStorage draft/workspace if guest explicitly clicked clear
    document.querySelectorAll("[data-clear-local-workspace]").forEach(function (form) {
      form.addEventListener("submit", function () {
        try {
          localStorage.removeItem(WORKSPACE_KEY);
          Object.keys(localStorage).forEach(function (k) {
            if (k.indexOf(DRAFT_PREFIX) === 0) localStorage.removeItem(k);
          });
        } catch (e) {}
      });
    });
  });
})();
