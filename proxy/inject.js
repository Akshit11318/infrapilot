/* InfraPilot injection — served by nginx and spliced into the Portainer page.
 * Mounts the Chainlit "copilot" chat bubble (bottom-right) over the dashboard.
 * Single origin, so it points at <origin>/chat (must be an absolute URL: the widget
 * runs new URL(chainlitServer)). */
(function () {
  "use strict";
  var s = document.createElement("script");
  s.src = "/chat/copilot/index.js";
  s.onload = function () {
    if (window.mountChainlitWidget) {
      window.mountChainlitWidget({ chainlitServer: window.location.origin + "/chat" });
    }
  };
  document.body.appendChild(s);
})();
