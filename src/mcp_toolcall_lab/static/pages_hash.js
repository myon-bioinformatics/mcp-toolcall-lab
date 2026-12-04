/*
 * Same-origin hash router for the published GitHub Pages index.
 * Switches the home report and the #wiki / #pixiv / #pokemon / #diagnostics / #protocol panels (browser
 * Streamable HTTP MCP client in pages-wiki.js). Not the local stub-demo.js heading pulldown.
 *
 * Vanilla JS, no build step. write_pages() copies this file next to
 * index.html as pages-hash.js. viewFromLocation / applyView are the
 * contracts tests/test_stub_pages.py exercises via node.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.mcpToolcallLabPagesView = api;
    if (typeof document !== "undefined") {
      api.bind(root);
    }
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var HOME = "home";
  var WIKI = "wiki";
  var PIXIV = "pixiv";
  var POKEMON = "pokemon";
  var DIAGNOSTICS = "diagnostics";
  var PROTOCOL = "protocol";
  var PANELS = [WIKI, PIXIV, POKEMON, DIAGNOSTICS, PROTOCOL];   // #name opens the panel of that name

  function fragmentName(hash) {
    var raw = String(hash || "");
    if (raw.charAt(0) === "#") {
      raw = raw.slice(1);
    }
    return raw.split("?")[0];
  }

  function viewFromLocation(hash) {
    var name = fragmentName(hash);
    return PANELS.indexOf(name) >= 0 ? name : HOME;
  }

  function applyView(doc, view) {
    if (!doc || typeof doc.querySelectorAll !== "function") {
      return view;
    }
    var panels = doc.querySelectorAll("[data-pages-view]");
    for (var i = 0; i < panels.length; i++) {
      var panel = panels[i];
      var match = panel.getAttribute("data-pages-view") === view;
      if (match) {
        panel.removeAttribute("hidden");
      } else {
        panel.setAttribute("hidden", "");
      }
    }
    var navs = doc.querySelectorAll("[data-pages-nav]");
    for (var j = 0; j < navs.length; j++) {
      var link = navs[j];
      if (link.getAttribute("data-pages-nav") === view) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    }
    return view;
  }

  function syncFromLocation(win) {
    var loc = win && win.location ? win.location : { hash: "" };
    var view = viewFromLocation(loc.hash);
    applyView(win && win.document, view);
    return view;
  }

  function bind(win) {
    if (!win || !win.document) {
      return;
    }
    var onChange = function () {
      syncFromLocation(win);
    };
    if (typeof win.addEventListener === "function") {
      win.addEventListener("hashchange", onChange);
    }
    if (win.document.readyState === "loading" && typeof win.document.addEventListener === "function") {
      win.document.addEventListener("DOMContentLoaded", onChange);
    } else {
      onChange();
    }
  }

  return {
    HOME: HOME,
    WIKI: WIKI,
    PIXIV: PIXIV,
    POKEMON: POKEMON,
    DIAGNOSTICS: DIAGNOSTICS,
    PROTOCOL: PROTOCOL,
    viewFromLocation: viewFromLocation,
    applyView: applyView,
    syncFromLocation: syncFromLocation,
    bind: bind,
  };
});
