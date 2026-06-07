/* InfraPilot injection — served by nginx and spliced into the Portainer page.
 * A blue launcher that opens a docked, resizable side panel (the full InfraPilot chat in
 * an iframe). Opening it shifts the Portainer page left (split view) so the chat doesn't
 * cover the dashboard. Single origin -> the chat is at <origin>/chat. */
(function () {
  "use strict";
  var DEFAULT_W = 600;
  var curW = DEFAULT_W;

  var ICON =
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"' +
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M4 13a8 8 0 0 1 8 8"/><path d="M4 6a15 15 0 0 1 15 15"/>' +
    '<circle cx="5" cy="20" r="1.6" fill="currentColor" stroke="none"/></svg>';

  var css = document.createElement("style");
  css.textContent = [
    "#ip-launch{position:fixed;right:18px;bottom:18px;z-index:2147483646;display:flex;",
    "align-items:center;gap:8px;background:#2563eb;color:#fff;border:0;border-radius:999px;",
    "padding:11px 16px;cursor:pointer;font:600 14px Inter,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;",
    "box-shadow:0 6px 18px rgba(37,99,235,.45);}",
    "#ip-launch:hover{background:#1d4ed8;}",
    "#ip-panel{position:fixed;top:0;right:0;height:100vh;width:600px;max-width:100vw;",
    "transform:translateX(100%);transition:transform .25s ease;z-index:2147483646;",
    "background:#0b1220;display:flex;flex-direction:column;box-shadow:-2px 0 24px rgba(0,0,0,.45);}",
    "html.ip-open #ip-panel{transform:translateX(0);}",
    "html.ip-open #ip-launch{display:none;}",
    "body{transition:margin-right .25s ease;}",
    "#ip-head{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;",
    "background:#0b1220;color:#fff;border-bottom:1px solid #1e293b;",
    "font:600 15px Inter,system-ui,'Segoe UI',sans-serif;}",
    "#ip-head .ip-t{display:flex;align-items:center;gap:9px;color:#60a5fa;}",
    "#ip-x{cursor:pointer;font-size:22px;line-height:1;color:#94a3b8;background:none;border:0;}",
    "#ip-x:hover{color:#fff;}",
    "#ip-frame{border:0;flex:1;width:100%;height:100%;background:#0b1220;}",
    "#ip-grip{position:absolute;left:-3px;top:0;height:100%;width:6px;cursor:ew-resize;}",
    "#ip-grip:hover{background:rgba(37,99,235,.5);}",
  ].join("");
  document.head.appendChild(css);

  var launch = document.createElement("button");
  launch.id = "ip-launch";
  launch.innerHTML = ICON + "<span>InfraPilot</span>";
  document.body.appendChild(launch);

  var panel = document.createElement("div");
  panel.id = "ip-panel";
  panel.innerHTML =
    '<div id="ip-grip"></div>' +
    '<div id="ip-head"><span class="ip-t">' + ICON + " InfraPilot</span>" +
    '<button id="ip-x" title="Close">&times;</button></div>' +
    '<iframe id="ip-frame" title="InfraPilot"></iframe>';
  document.body.appendChild(panel);

  var frame = panel.querySelector("#ip-frame");
  var loaded = false;

  function applyWidth(w) {
    curW = Math.min(Math.max(w, 360), Math.floor(window.innerWidth * 0.95));
    panel.style.width = curW + "px";
    if (document.documentElement.classList.contains("ip-open")) {
      document.body.style.marginRight = curW + "px";
    }
  }
  function open() {
    if (!loaded) { frame.src = window.location.origin + "/chat"; loaded = true; }
    document.documentElement.classList.add("ip-open");
    document.body.style.marginRight = curW + "px";
  }
  function close() {
    document.documentElement.classList.remove("ip-open");
    document.body.style.marginRight = "";
  }
  launch.addEventListener("click", open);
  panel.querySelector("#ip-x").addEventListener("click", close);

  // Drag the left edge to resize.
  var dragging = false;
  panel.querySelector("#ip-grip").addEventListener("mousedown", function (e) {
    dragging = true; e.preventDefault(); document.body.style.userSelect = "none";
  });
  window.addEventListener("mousemove", function (e) {
    if (dragging) applyWidth(window.innerWidth - e.clientX);
  });
  window.addEventListener("mouseup", function () {
    dragging = false; document.body.style.userSelect = "";
  });
})();
