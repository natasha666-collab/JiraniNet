/* =====================================================================
   JiraniNet: shared mobile navigation for resident pages

   Wires the ☰ button (#menuToggle) to the sidebar (#sidebar), which
   style.css slides in with .sidebar.open at 700px and below.

   - Click the button: open or close the menu.
   - While open, the button moves beside the menu as ✕ so it stays clickable.
   - Choosing a link, clicking the dimmed backdrop or pressing Escape closes it.
   - Widening the window to desktop size closes it.

   Load before the page's own script. Page scripts must not add their own
   click handler to #menuToggle, or a click would toggle twice.
   ===================================================================== */
(() => {
    "use strict";

    const MOBILE_QUERY = window.matchMedia("(max-width: 700px)");

    function init() {
        const toggle = document.getElementById("menuToggle");
        const sidebar = document.getElementById("sidebar");

        if (!toggle || !sidebar || toggle.dataset.navReady === "true") return;
        toggle.dataset.navReady = "true";

        const openIcon = toggle.textContent.trim() || "☰";

        const backdrop = document.createElement("div");
        backdrop.className = "nav-backdrop";
        backdrop.hidden = true;
        document.body.appendChild(backdrop);

        toggle.setAttribute("aria-controls", "sidebar");
        toggle.setAttribute("aria-expanded", "false");

        function isOpen() {
            return sidebar.classList.contains("open");
        }

        function setOpen(open) {
            sidebar.classList.toggle("open", open);
            document.body.classList.toggle("nav-open", open);
            backdrop.hidden = !open;

            toggle.setAttribute("aria-expanded", String(open));
            toggle.setAttribute("aria-label", open ? "Close navigation" : "Toggle navigation");
            toggle.textContent = open ? "✕" : openIcon;
        }

        toggle.addEventListener("click", () => setOpen(!isOpen()));

        backdrop.addEventListener("click", () => setOpen(false));

        sidebar.addEventListener("click", (event) => {
            if (event.target.closest("a")) setOpen(false);
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && isOpen()) {
                setOpen(false);
                toggle.focus();
            }
        });

        MOBILE_QUERY.addEventListener("change", (event) => {
            if (!event.matches) setOpen(false);
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
