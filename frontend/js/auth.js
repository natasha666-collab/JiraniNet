// ============================================
// JIRANINET - ADMINISTRATOR AUTHENTICATION
// ============================================
// The access token entered here is exchanged once for a signed, expiring
// session token (POST /api/auth/session). Only the session token is stored
// in the browser, through JiraniSession (js/session.js).

const loginForm = document.getElementById("loginForm");
const tokenInput = document.getElementById("adminToken");
const toggleToken = document.getElementById("toggleToken");
const rememberInput = document.getElementById("rememberAdmin");
const loginError = document.getElementById("loginError");
const loginButton = document.getElementById("loginButton");

// Show or hide the administrator token
toggleToken.addEventListener("click", () => {
    const isCurrentlyHidden = tokenInput.type === "password";

    if (isCurrentlyHidden) {
        tokenInput.type = "text";
        toggleToken.textContent = "Hide";
        toggleToken.setAttribute("aria-label", "Hide token");
    } else {
        tokenInput.type = "password";
        toggleToken.textContent = "Show";
        toggleToken.setAttribute("aria-label", "Show token");
    }
});

// Display an error message
function displayError(message) {
    loginError.textContent = message;
    loginError.hidden = false;
}

// Resume a remembered (or still-open) administrator session.
async function resumeSession() {
    const existing = window.JiraniSession.get("admin");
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
            if (body.role === "admin") {
                window.location.replace("dashboard.html");
                return;
            }
        }

        // 401: the stored session is invalid or expired; clear both copies.
        // A valid session for a different role is also cleared from this slot.
        // Server errors keep the session so a temporary outage signs nobody out.
        if (response.status === 401 || response.ok) {
            window.JiraniSession.clear("admin");
        }
    } catch (error) {
        // Offline or server unavailable: stay on the sign-in form.
    }
}

// Handle administrator sign-in
loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const token = tokenInput.value.trim();
    const remember = Boolean(rememberInput && rememberInput.checked);

    loginError.hidden = true;

    if (!token) {
        displayError("Please enter your administrator access token.");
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
            body: JSON.stringify({ token, role: "admin", remember })
        });

        if (response.status === 401) {
            displayError("Invalid access token. Please check and try again.");
            return;
        }

        if (response.status === 403) {
            displayError("Administrator access is required.");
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

        window.JiraniSession.set("admin", session.session_token, {
            remember,
            expiresAt: session.expires_at
        });
        tokenInput.value = "";

        // Continue to the administrator dashboard
        window.location.href = "dashboard.html";

    } catch (error) {
        console.error("Authentication request failed:", error);
        displayError(
            "Cannot connect to JiraniNet. Check that the server is running."
        );
    } finally {
        loginButton.disabled = false;
        loginButton.textContent = "Sign In to Dashboard";
    }
});

resumeSession();
