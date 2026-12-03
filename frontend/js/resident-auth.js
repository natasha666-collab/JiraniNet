// JiraniNet: resident sign-in.
// The access token entered here is exchanged once for a signed, expiring
// session token (POST /api/auth/session). Only the session token is stored
// in the browser, through JiraniSession (js/session.js).
document.addEventListener("DOMContentLoaded", () => {
    const loginForm = document.getElementById("residentLoginForm");
    const tokenInput = document.getElementById("residentToken");
    const toggleToken = document.getElementById("toggleResidentToken");
    const rememberInput = document.getElementById("rememberResident");
    const loginError = document.getElementById("residentLoginError");
    const loginButton = document.getElementById("residentLoginButton");

    function displayError(message) {
        loginError.textContent = message;
        loginError.hidden = false;
    }

    // Show or hide the resident access token.
    toggleToken.addEventListener("click", () => {
        const isHidden = tokenInput.type === "password";

        tokenInput.type = isHidden ? "text" : "password";
        toggleToken.textContent = isHidden ? "Hide" : "Show";
        toggleToken.setAttribute(
            "aria-label",
            isHidden ? "Hide token" : "Show token"
        );
    });

    // Resume a remembered (or still-open) resident session.
    async function resumeSession() {
        const existing = window.JiraniSession.get("resident");
        if (!existing) return;

        try {
            const response = await fetch("/api/auth/me", {
                headers: {
                    "Authorization": `Bearer ${existing}`,
                    "Accept": "application/json"
                }
            });

            if (response.ok) {
                const body = await response.json();
                if (body.role === "resident") {
                    window.location.replace("resident-dashboard.html");
                    return;
                }
            }

            // 401: the stored session is invalid or expired; clear both copies.
            // A valid session for a different role is also cleared from this slot.
            // Server errors keep the session so a temporary outage signs nobody out.
            if (response.status === 401 || response.ok) {
                window.JiraniSession.clear("resident");
            }
        } catch (error) {
            // Offline or server unavailable: stay on the sign-in form.
        }
    }

    // Exchange the resident access token for a session token.
    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const token = tokenInput.value.trim();
        const remember = Boolean(rememberInput && rememberInput.checked);

        loginError.hidden = true;

        if (!token) {
            displayError("Please enter your resident access token.");
            return;
        }

        loginButton.disabled = true;
        loginButton.textContent = "Verifying...";

        try {
            const response = await fetch("/api/auth/session", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                body: JSON.stringify({ token, role: "resident", remember })
            });

            if (response.status === 401) {
                displayError("Invalid resident access token. Please check and try again.");
                return;
            }

            if (response.status === 403) {
                displayError("Resident access is required.");
                return;
            }

            if (response.status === 503) {
                displayError("Sign-in is not configured on the server yet. Please contact the administrator.");
                return;
            }

            if (!response.ok) {
                displayError("Unable to verify access. Please try again later.");
                return;
            }

            const session = await response.json();

            window.JiraniSession.set("resident", session.session_token, {
                remember,
                expiresAt: session.expires_at
            });
            tokenInput.value = "";

            window.location.href = "resident-dashboard.html";

        } catch (error) {
            console.error("Resident authentication failed:", error);

            displayError(
                "Cannot connect to JiraniNet. Check that the server is running."
            );

        } finally {
            loginButton.disabled = false;
            loginButton.textContent = "Sign In to Resident Portal";
        }
    });

    resumeSession();
});
