// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 Juan Manuel Suárez – Arrakis IT Services
//
// Light / dark theme. Loaded without defer at the top of <head>, so data-theme is set on
// <html> before the first paint (no flash of the wrong theme). A static file, as the CSP
// allows no inline script.
//
// Theme: the user's choice (localStorage "theme") if any, else the system preference
// (prefers-color-scheme), which is followed live until the user chooses. Storage access
// can throw (disabled storage, private modes): it is always wrapped in try/catch.
(function () {
  "use strict";

  var KEY = "theme";
  var BAR_COLORS = { light: "#f9fafb", dark: "#0b0b0c" };
  var root = document.documentElement;
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  root.classList.add("js");

  function storedTheme() {
    try {
      var value = window.localStorage.getItem(KEY);
      return value === "light" || value === "dark" ? value : null;
    } catch (e) {
      return null;
    }
  }

  function storeTheme(theme) {
    try {
      window.localStorage.setItem(KEY, theme);
    } catch (e) {
      /* not saved: the choice lasts for this page only */
    }
  }

  function systemTheme() {
    return media && media.matches ? "dark" : "light";
  }

  // Browser bar: the two media-bound <meta name="theme-color"> follow the system; a chosen
  // theme sets both to its own color.
  function paintBar(theme, chosen) {
    var metas = document.querySelectorAll('meta[name="theme-color"]');
    for (var i = 0; i < metas.length; i++) {
      var meta = metas[i];
      var light = (meta.getAttribute("media") || "").indexOf("light") !== -1;
      meta.setAttribute("content", chosen ? BAR_COLORS[theme] : BAR_COLORS[light ? "light" : "dark"]);
    }
  }

  function syncButtons(theme) {
    var buttons = document.querySelectorAll("[data-theme-toggle]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
      buttons[i].hidden = false;
    }
  }

  function apply(theme, chosen) {
    root.setAttribute("data-theme", theme);
    paintBar(theme, chosen);
    syncButtons(theme);
    // Turnstile reads data-theme when it renders (login, password reset).
    var widgets = document.querySelectorAll(".cf-turnstile");
    for (var i = 0; i < widgets.length; i++) widgets[i].setAttribute("data-theme", theme);
  }

  var chosen = storedTheme();
  apply(chosen || systemTheme(), Boolean(chosen));

  if (media) {
    var onSystemChange = function () {
      if (!storedTheme()) apply(systemTheme(), false);
    };
    if (media.addEventListener) media.addEventListener("change", onSystemChange);
    else if (media.addListener) media.addListener(onSystemChange);
  }

  document.addEventListener("click", function (event) {
    var target = event.target;
    var button = target instanceof Element ? target.closest("[data-theme-toggle]") : null;
    if (!button) return;
    var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    storeTheme(next);
    apply(next, true);
  });

  // The button and the theme-color metas after this script are parsed later.
  document.addEventListener("DOMContentLoaded", function () {
    apply(root.getAttribute("data-theme") || "light", Boolean(storedTheme()));
  });

  // Another tab changed the theme.
  window.addEventListener("storage", function (event) {
    if (event.key === KEY) {
      var theme = storedTheme();
      apply(theme || systemTheme(), Boolean(theme));
    }
  });
})();
