// ============================================
// JIRANINET - ADMINISTRATOR AUTHENTICATION
// ============================================

const loginForm = document.getElementById("loginForm");
const tokenInput = document.getElementById("adminToken");
const toggleToken = document.getElementById("toggleToken");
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

// Handle administrator sign-in
loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const token = tokenInput.value.trim();

    loginError.hidden = true;

    if (!token) {
        displayError("Please enter your administrator access token.");
        return;
    }

    loginButton.disabled = true;
    loginButton.textContent = "Verifying...";

    try {
        const response = await fetch("/api/dashboard/overview", {
            method: "GET",
            headers: {
                "Authorization": `Bearer ${token}`,
                "Accept": "application/json"
            }
        });

        if (response.status === 401) {
            displayError("Invalid access token. Please check and try again.");
            return;
        }

        if (response.status === 403) {
            displayError("Administrator access is required.");
            return;
        }

        if (!response.ok) {
            displayError("Unable to verify access. Please try again later.");
            return;
        }

        // Store the token only for this browser session
        sessionStorage.setItem("jiraninet_admin_token", token);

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
