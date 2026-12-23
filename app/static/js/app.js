// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services
//
// Live features for clinic pages: presence heartbeat, SSE events, planning refresh, modal.
// Everything degrades silently: if SSE or the heartbeat fail, the pages keep working
// (no popups); edits still apply and the page is simply not refreshed live.
(function () {
  "use strict";

  var HEARTBEAT_MS = 10000;
  var RECONNECT_MS = 30000;
  var body = document.body;

  // --- PWA: static-assets-only service worker (see app/routers/pwa.py) -------------------
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {
        /* not critical: the app works the same without it */
      });
    });
  }

  // --- "Plus" bottom sheet (a <details>; JS only adds tap-outside / Escape to close) -----
  function closeMore() {
    document.querySelectorAll("details.more[open]").forEach(function (sheet) {
      sheet.open = false;
    });
  }
  document.addEventListener("click", function (event) {
    if (event.target instanceof HTMLElement && event.target.dataset.closeMore !== undefined) {
      closeMore();
    }
  });

  // --- Modal ------------------------------------------------------------------------
  function closeModal() {
    var modal = document.getElementById("modal");
    if (modal) modal.innerHTML = "";
  }
  document.addEventListener("click", function (event) {
    var target = event.target;
    // Backdrop click (not inside the dialog) or explicit close button.
    if (target instanceof HTMLElement && target.dataset.closeModal !== undefined) closeModal();
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      closeModal();
      closeMore();
    }
  });
  document.body.addEventListener("closeModal", closeModal); // HX-Trigger from the server

  // --- Toasts -------------------------------------------------------------------------
  // Server-rendered (flash) or sent as an HX-Trigger "toast" event {message, level}. CSS fades
  // them out; they are removed once the fade-out animation ends.
  function removeWhenFaded(toast) {
    toast.addEventListener("animationend", function (event) {
      if (event.animationName === "toast-out") toast.remove();
    });
  }
  document.querySelectorAll("#toasts .toast").forEach(removeWhenFaded);
  function showToast(message, level) {
    var container = document.getElementById("toasts");
    if (!container || !message) return;
    var toast = document.createElement("output");
    level = level === "error" || level === "warn" ? level : "success";
    toast.className = "toast toast-" + level;
    toast.setAttribute("role", level === "error" ? "alert" : "status");
    toast.textContent = message;
    removeWhenFaded(toast);
    container.appendChild(toast);
  }
  document.body.addEventListener("toast", function (event) {
    var detail = event.detail || {};
    showToast(detail.message, detail.level);
  });

  // --- Failed HTMX requests ------------------------------------------------------------
  // An HTMX request that fails (HTTP error, network error, or an interstitial / challenge
  // from the CDN in front of the app) used to fail silently: the modal simply never
  // appeared. A failed GET from a link falls back to a normal navigation to its href (the
  // server renders the same content as a full page); anything else shows an error toast,
  // unless the server already sent its own toast.
  function onHtmxFailure(event) {
    var detail = event.detail || {};
    var elt = detail.elt;
    var xhr = detail.xhr;
    var verb = ((detail.requestConfig || {}).verb || "").toLowerCase();
    if (xhr && /"toast"/.test(xhr.getResponseHeader("HX-Trigger") || "")) return;
    if (elt && elt.tagName === "A" && elt.href && verb === "get") {
      window.location.assign(elt.href);
      return;
    }
    var status = xhr && xhr.status ? " (erreur " + xhr.status + ")" : "";
    showToast("La requête a échoué" + status + ". Réessayez ou rechargez la page.", "error");
  }
  document.body.addEventListener("htmx:responseError", onHtmxFailure);
  document.body.addEventListener("htmx:sendError", onHtmxFailure);

  // --- Doctor color pickers: live preview (swatch and code of the row) -----------------------
  // Colors are classes "dc-<key>" (static/css/doctor-colors.css), never inline styles.
  function setDoctorColor(element, key) {
    if (!element) return;
    Array.prototype.slice.call(element.classList).forEach(function (name) {
      if (name.indexOf("dc-") === 0) element.classList.remove(name);
    });
    element.classList.add("dc-" + key);
  }
  document.addEventListener("change", function (event) {
    var input = event.target;
    if (!(input instanceof HTMLInputElement) || input.type !== "radio") return;
    var form = input.closest("[data-color-picker]");
    if (!form || !/^[a-z]+-\d{3}$/.test(input.value)) return;
    colorRadios(form).forEach(function (radio) {  // roving tabindex: the selected color only
      radio.tabIndex = radio === input ? 0 : -1;
    });
    setDoctorColor(form.querySelector(".color-preview"), input.value);
    var preview = form.closest("details");
    setDoctorColor(preview && preview.querySelector(".color-preview"), input.value);
    var row = form.closest("tr");
    setDoctorColor(row && row.querySelector(".code"), input.value);
  });

  // --- Doctor color pickers: keyboard ------------------------------------------------------
  // The 48 radios of a picker form one group (name="color"): Tab enters on the selected color
  // and the next Tab leaves the grid. Left / Right move within the row (vivid or soft colors,
  // wrapping), Up / Down go to the visually adjacent line keeping the column (or behave like
  // Left / Right when there is no line that way), Home / End go to the ends of the row.
  // Moving selects the color and fires "change": live preview and the delayed HTMX save.
  function colorRadios(container) {
    return Array.prototype.slice.call(
      container.querySelectorAll('input[type="radio"][name="color"]')
    );
  }
  function swatchCenter(radio) {
    var box = radio.closest(".color-swatch").getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  }
  function colorBelowOrAbove(radio, radios, down) {
    var from = swatchCenter(radio);
    var candidates = radios
      .map(function (other) {
        var c = swatchCenter(other);
        return { radio: other, dy: down ? c.y - from.y : from.y - c.y, dx: Math.abs(c.x - from.x) };
      })
      .filter(function (item) { return item.dy > 4; }); // another line, in that direction
    if (!candidates.length) return null;
    var nearest = Math.min.apply(null, candidates.map(function (item) { return item.dy; }));
    var line = candidates.filter(function (item) { return item.dy <= nearest + 4; });
    line.sort(function (a, b) { return a.dx - b.dx; });
    return line[0].radio;
  }
  function selectColor(radio) {
    radio.focus();
    if (radio.checked) return;
    radio.checked = true;
    radio.dispatchEvent(new Event("change", { bubbles: true }));
  }
  document.addEventListener("keydown", function (event) {
    var radio = event.target;
    if (!(radio instanceof HTMLInputElement) || radio.type !== "radio" || radio.name !== "color") {
      return;
    }
    var picker = radio.closest(".color-picker");
    if (!picker || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    var row = colorRadios(radio.closest(".color-row") || picker);
    var index = row.indexOf(radio);
    var next = row[(index + 1) % row.length];
    var previous = row[(index - 1 + row.length) % row.length];
    var target;
    switch (event.key) {
      case "ArrowRight": target = next; break;
      case "ArrowLeft": target = previous; break;
      case "ArrowDown": target = colorBelowOrAbove(radio, colorRadios(picker), true) || next; break;
      case "ArrowUp": target = colorBelowOrAbove(radio, colorRadios(picker), false) || previous; break;
      case "Home": target = row[0]; break;
      case "End": target = row[row.length - 1]; break;
      default: return;
    }
    event.preventDefault(); // replaces the browser's own (linear) radio navigation
    selectColor(target);
  });

  // Safari (default settings) never Tabs to radio buttons, even with tabindex="0": the picker
  // (fieldset) is then a Tab stop of its own that hands the focus to the selected color. While
  // the focus is inside, it is taken out of the order so that Shift+Tab does not bounce back.
  function enableColorPickers() {
    Array.prototype.forEach.call(document.querySelectorAll(".color-picker"), function (picker) {
      if (!picker.contains(document.activeElement)) picker.tabIndex = 0;
    });
  }
  enableColorPickers();
  document.body.addEventListener("htmx:afterSettle", enableColorPickers);
  document.addEventListener("focusin", function (event) {
    var target = event.target;
    if (!(target instanceof Element)) return;
    if (target.classList.contains("color-picker")) {
      var selected = target.querySelector('input[name="color"]:checked') || colorRadios(target)[0];
      if (selected) selected.focus();
      return;
    }
    var picker = target.closest(".color-picker");
    if (picker) picker.tabIndex = -1;
  });
  document.addEventListener("focusout", function (event) {
    var picker = event.target instanceof Element && event.target.closest(".color-picker");
    var next = event.relatedTarget;
    if (picker && !(next instanceof Node && picker.contains(next))) picker.tabIndex = 0;
  });

  // After the doctor table is swapped by HTMX, put the focus back on the selected color of
  // the picker that had it (the swapped radios are new elements).
  var colorPickerInFocus = null;
  document.body.addEventListener("htmx:beforeSwap", function () {
    var active = document.activeElement;
    var form = active && active.closest ? active.closest("[data-color-picker]") : null;
    var user = form && form.querySelector('input[name="user_id"]');
    colorPickerInFocus = user ? user.value : null;
  });
  document.body.addEventListener("htmx:afterSettle", function () {
    if (!colorPickerInFocus) return;
    var user = document.querySelector(
      '[data-color-picker] input[name="user_id"][value="' + colorPickerInFocus + '"]'
    );
    colorPickerInFocus = null;
    var checked = user && user.form.querySelector('input[name="color"]:checked');
    if (checked) checked.focus();
  });

  // --- Action menus ("Actions ▾" of the users table, admin/_user_actions_menu.html) ---------
  // Menu button pattern: Enter / Space (click) or ↓ open the menu on its first item, ↑ on
  // the last; ↑ ↓ Home End move; Escape closes it and gives the focus back to the button;
  // Tab closes it and moves on from the button. Items are out of the Tab order.
  function menuItems(list) {
    return Array.prototype.filter.call(list.querySelectorAll('[role="menuitem"]'), function (item) {
      return item.getClientRects().length > 0; // shown (the delete confirmation once revealed)
    });
  }
  function closeMenu(menu, focusButton) {
    var button = menu.querySelector(".menu-button");
    var list = menu.querySelector(".menu-list");
    list.classList.remove("open", "upward");
    button.setAttribute("aria-expanded", "false");
    menu.querySelectorAll("[data-menu-confirm]").forEach(function (toggle) {
      toggle.setAttribute("aria-expanded", "false");
    });
    menu.querySelectorAll(".menu-confirm").forEach(function (form) {
      form.classList.remove("open");
    });
    if (focusButton) button.focus();
  }
  function closeAllMenus(except) {
    document.querySelectorAll("[data-menu]").forEach(function (menu) {
      if (menu !== except && menu.querySelector(".menu-list.open")) closeMenu(menu, false);
    });
  }
  function openMenu(menu, which) {
    var button = menu.querySelector(".menu-button");
    var list = menu.querySelector(".menu-list");
    closeAllMenus(menu);
    list.classList.add("open");
    button.setAttribute("aria-expanded", "true");
    // Not enough room below (last rows): open upwards.
    var box = list.getBoundingClientRect();
    if (box.bottom > window.innerHeight && button.getBoundingClientRect().top > box.height) {
      list.classList.add("upward");
    }
    var items = menuItems(list);
    if (items.length) items[which === "last" ? items.length - 1 : 0].focus();
  }
  function initMenus(root) {
    root.querySelectorAll('[data-menu] [role="menuitem"]').forEach(function (item) {
      item.tabIndex = -1;
    });
    // With JS, "Supprimer…" then the confirmation button is the extra step: the box that
    // stands for it without JS is checked and hidden (app.css .js .confirm-check).
    root.querySelectorAll("[data-menu] [data-confirm-check] input").forEach(function (box) {
      box.checked = true;
    });
  }
  function firstControl(form) {
    var controls = form.querySelectorAll("input:not([type=hidden]), button, select, textarea");
    for (var i = 0; i < controls.length; i++) {
      if (controls[i].getClientRects().length > 0) return controls[i];
    }
    return null;
  }
  initMenus(document);
  document.body.addEventListener("htmx:afterSettle", function (event) {
    if (event.target instanceof Element) initMenus(event.target);
  });
  document.addEventListener("click", function (event) {
    var target = event.target instanceof Element ? event.target : null;
    var button = target && target.closest(".menu-button");
    if (button) {
      var menu = button.closest("[data-menu]");
      if (button.getAttribute("aria-expanded") === "true") closeMenu(menu, true);
      else openMenu(menu, "first");
      return;
    }
    var toggle = target && target.closest("[data-menu-confirm]");
    if (toggle) {
      var confirm = document.getElementById(toggle.getAttribute("aria-controls"));
      if (confirm) {
        var owner = toggle.closest("[data-menu]");
        owner.querySelectorAll(".menu-confirm.open").forEach(function (other) {
          if (other !== confirm) other.classList.remove("open");
        });
        confirm.classList.add("open");
        toggle.setAttribute("aria-expanded", "true");
        var control = firstControl(confirm);
        if (control) control.focus();
      }
      return;
    }
    closeAllMenus(target ? target.closest("[data-menu]") : null);
  });
  document.addEventListener("keydown", function (event) {
    var target = event.target instanceof Element ? event.target : null;
    var menu = target && target.closest("[data-menu]");
    if (!menu || event.altKey || event.ctrlKey || event.metaKey) return;
    var list = menu.querySelector(".menu-list");
    var isOpen = list.classList.contains("open");
    if (target.classList.contains("menu-button")) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        openMenu(menu, event.key === "ArrowUp" ? "last" : "first");
      } else if (event.key === "Escape" && isOpen) {
        event.preventDefault();
        closeMenu(menu, true);
      }
      return;
    }
    if (!isOpen) return;
    // Inside a confirmation form (password, box, button): Tab moves as usual and closes the
    // menu once the focus leaves it; Escape closes it.
    if (target.getAttribute("role") !== "menuitem") {
      if (event.key === "Escape") {
        event.preventDefault();
        closeMenu(menu, true);
      } else if (event.key === "Tab") {
        window.setTimeout(function () {
          if (!menu.contains(document.activeElement)) closeMenu(menu, false);
        }, 0);
      }
      return;
    }
    var items = menuItems(list);
    var index = items.indexOf(target);
    var next = null;
    if (event.key === "ArrowDown") next = items[(index + 1) % items.length];
    else if (event.key === "ArrowUp") next = items[(index - 1 + items.length) % items.length];
    else if (event.key === "Home") next = items[0];
    else if (event.key === "End") next = items[items.length - 1];
    else if (event.key === "Escape") {
      event.preventDefault();
      closeMenu(menu, true);
      return;
    } else if (event.key === "Tab") {
      closeMenu(menu, true); // the default action then moves on from the button
      return;
    }
    if (next) {
      event.preventDefault();
      next.focus();
    }
  });

  // --- Copy buttons (e.g. the iCal subscription link) --------------------------------------
  document.addEventListener("click", function (event) {
    var button = event.target instanceof Element && event.target.closest("[data-copy-target]");
    if (!button) return;
    var input = document.getElementById(button.getAttribute("data-copy-target"));
    if (!input) return;
    input.select();
    var copied = function () { showToast("Lien copié.", "success"); };
    var legacy = function () { if (document.execCommand("copy")) copied(); };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(input.value).then(copied, legacy);
    } else {
      legacy();
    }
  });

  // Cells of locked months are inert buttons: say why instead of doing nothing on tap.
  document.addEventListener("click", function (event) {
    var cell = event.target instanceof Element && event.target.closest("[data-locked-message]");
    if (!cell) return;
    event.preventDefault();
    var message = cell.getAttribute("data-locked-message");
    var shown = Array.prototype.some.call(
      document.querySelectorAll("#toasts .toast"),
      function (toast) { return toast.textContent === message; }
    );
    if (!shown) showToast(message, "warn");
  });

  // --- Planning refresh ---------------------------------------------------------------
  var refreshPending = false;
  function refreshPlanning() {
    if (!document.getElementById("planning") || !window.htmx || refreshPending) return;
    refreshPending = true;
    window.htmx
      .ajax("GET", window.location.pathname + window.location.search, {
        target: "#planning",
        select: "#planning",
        swap: "outerHTML",
      })
      .finally(function () {
        refreshPending = false;
      });
  }
  document.body.addEventListener("planningChanged", refreshPlanning);

  if (!body.dataset.live) return; // presence / SSE only for clinic users

  // --- Presence widget --------------------------------------------------------------
  var self = body.dataset.self;
  function renderPresence(present) {
    var widget = document.getElementById("presence");
    if (!widget || !Array.isArray(present)) return;
    var others = present.filter(function (user) {
      return user.code !== self;
    });
    if (others.length === 0) {
      widget.hidden = true;
      widget.textContent = "";
      return;
    }
    widget.textContent =
      "Aussi en ligne : " +
      others
        .map(function (user) {
          return user.code;
        })
        .join(", ");
    widget.title = others
      .map(function (user) {
        return user.name;
      })
      .join(", ");
    widget.hidden = false;
  }

  // --- Heartbeat ------------------------------------------------------------------------
  var csrf = "";
  try {
    csrf = JSON.parse(body.getAttribute("hx-headers") || "{}")["X-CSRF-Token"] || "";
  } catch (error) {
    csrf = "";
  }
  function heartbeat() {
    fetch("/sse/heartbeat", {
      method: "POST",
      headers: { "X-CSRF-Token": csrf },
      credentials: "same-origin",
    }).catch(function () {
      /* offline: presence simply expires */
    });
  }
  heartbeat();
  window.setInterval(heartbeat, HEARTBEAT_MS);

  // --- Server-Sent Events ------------------------------------------------------------------
  if (!("EventSource" in window)) return;
  function parse(event) {
    try {
      return JSON.parse(event.data);
    } catch (error) {
      return {};
    }
  }
  function connect() {
    var source = new EventSource("/sse/presence");
    ["presence", "user_entered", "user_left"].forEach(function (name) {
      source.addEventListener(name, function (event) {
        renderPresence(parse(event).present);
      });
    });
    ["draft_changed", "draft_cleared"].forEach(function (name) {
      source.addEventListener(name, function (event) {
        renderPresence(parse(event).present);
        refreshPlanning();
      });
    });
    source.onerror = function () {
      // The browser retries by itself while CONNECTING; if it gave up, retry later.
      if (source.readyState === EventSource.CLOSED) {
        window.setTimeout(connect, RECONNECT_MS);
      }
    };
  }
  connect();
})();
