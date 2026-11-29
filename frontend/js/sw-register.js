// Register the JiraniNet service worker.
if ("serviceWorker" in navigator) {
    window.addEventListener("load", async () => {
        try {
            const registration =
                await navigator.serviceWorker.register("/sw.js");

            console.log(
                "JiraniNet service worker registered:",
                registration.scope
            );
        } catch (error) {
            console.error(
                "JiraniNet service worker registration failed:",
                error
            );
        }
    });
} else {
    console.warn("This browser does not support service workers.");
}
