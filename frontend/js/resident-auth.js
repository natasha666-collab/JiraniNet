document.addEventListener("DOMContentLoaded", () => {
    const loginForm = document.getElementById("residentLoginForm");
    const tokenInput = document.getElementById("residentToken");
    const toggleToken = document.getElementById("toggleResidentToken");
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

    // Verify resident access through the existing backend endpoint.
    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const token = tokenInput.value.trim();

        loginError.hidden = true;

        if (!token) {
            displayError("Please enter your resident access token.");
            return;
        }

        loginButton.disabled = true;
        loginButton.textContent = "Verifying...";

        try {
            const response = await fetch("/api/reports/mine", {
                method: "GET",
                headers: {
                    "Authorization": `Bearer ${token}`,
                    "Accept": "application/json"
                }
            });

            if (response.status === 401) {
                displayError("Invalid resident access token. Please check and try again.");
                return;
            }

            if (response.status === 403) {
                displayError("Resident access is required.");
                return;
            }

            if (!response.ok) {
                displayError("Unable to verify access. Please try again later.");
                return;
            }

            sessionStorage.setItem("jiraninet_resident_token", token);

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
});
