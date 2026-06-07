/* InfraPilot injection — served by nginx and spliced into the Portainer page.
 * Adds two ways to chat with InfraPilot over the Portainer dashboard:
 *   1) the Chainlit "copilot" bubble (bottom-right), and
 *   2) a docked, collapsible side chat (the full InfraPilot app in an iframe).
 * Single origin, so everything points at <origin>/chat. */
(function () {
  "use strict";
  var CHAT_URL = window.location.origin + "/chat";

  /* 1) Floating copilot bubble */
  var s = document.createElement("script");
  s.src = "/chat/copilot/index.js";
  s.onload = function () {
    if (window.mountChainlitWidget) {
      window.mountChainlitWidget({ chainlitServer: CHAT_URL });
    }
  };
  document.body.appendChild(s);

  /* 2) Docked side chat */
  var panel = document.createElement("div");
  panel.id = "infrapilot-sidechat";
  panel.style.cssText = [
    "position:fixed", "top:0", "right:0", "height:100vh", "width:400px", "max-width:92vw",
    "transform:translateX(100%)", "transition:transform .25s ease", "z-index:99998",
    "box-shadow:-2px 0 16px rgba(0,0,0,.28)", "background:#fff", "display:flex",
    "flex-direction:column",
  ].join(";");

  var header = document.createElement("div");
  header.style.cssText = [
    "display:flex", "align-items:center", "justify-content:space-between",
    "padding:10px 14px", "background:#0b1f33", "color:#fff",
    "font:600 14px system-ui,Segoe UI,sans-serif", "flex:0 0 auto",
  ].join(";");
  header.innerHTML =
    '<span>🛰️ InfraPilot</span>' +
    '<span id="infrapilot-sidechat-close" title="Close" ' +
    'style="cursor:pointer;font-size:20px;line-height:1;padding:0 4px;">&times;</span>';

  var iframe = document.createElement("iframe");
  iframe.title = "InfraPilot";
  iframe.style.cssText = "border:0;flex:1 1 auto;width:100%;height:100%;";

  panel.appendChild(header);
  panel.appendChild(iframe);
  document.body.appendChild(panel);

  var tab = document.createElement("button");
  tab.id = "infrapilot-sidechat-tab";
  tab.textContent = "🛰️ InfraPilot chat";
  tab.style.cssText = [
    "position:fixed", "right:0", "top:50%", "transform:translateY(-50%)", "z-index:99997",
    "writing-mode:vertical-rl", "background:#0b1f33", "color:#fff", "border:0",
    "padding:16px 9px", "border-radius:8px 0 0 8px", "cursor:pointer",
    "font:600 13px system-ui,Segoe UI,sans-serif", "letter-spacing:.5px",
    "box-shadow:-2px 2px 10px rgba(0,0,0,.3)",
  ].join(";");

  var loaded = false;
  function setOpen(open) {
    if (open && !loaded) {
      iframe.src = CHAT_URL; // lazy-load the chat on first open
      loaded = true;
    }
    panel.style.transform = open ? "translateX(0)" : "translateX(100%)";
    tab.style.display = open ? "none" : "block";
  }
  tab.addEventListener("click", function () { setOpen(true); });
  header.querySelector("#infrapilot-sidechat-close").addEventListener("click", function () {
    setOpen(false);
  });
  document.body.appendChild(tab);
})();
