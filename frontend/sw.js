const CACHE_NAME = "jiraninet-static-v12";

const STATIC_ASSETS = [
    "/",
    "/resident-login.html",
    "/resident-dashboard.html",
    "/resident-profile.html",
    "/resident-settings.html",
    "/connectivity.html",
    "/reports.html",
    "/my-reports.html",
    "/offline-reports.html",
    "/css/style.css",
    "/js/session.js",
    "/js/resident-auth.js",
    "/js/resident-dashboard.js",
    "/js/resident-profile.js",
    "/js/resident-settings.js",
    "/js/connectivity.js",
    "/js/reports.js",
    "/js/my-reports.js",
    "/js/resident-nav.js",
    "/js/offline-sync.js",
    "/js/jirani-chat.js",
    "/js/offline-db.js",
    "/js/offline-reports.js"
];

// Install: cache the resident application resources.
self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => cache.addAll(STATIC_ASSETS))
            .then(() => self.skipWaiting())
    );
});

// Activate: remove outdated JiraniNet static caches.
self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((cacheNames) =>
            Promise.all(
                cacheNames
                    .filter((name) =>
                        name.startsWith("jiraninet-static-") &&
                        name !== CACHE_NAME
                    )
                    .map((name) => caches.delete(name))
            )
        ).then(() => self.clients.claim())
    );
});


// Serve cached application resources when offline.
self.addEventListener("fetch", (event) => {
    const request = event.request;
    const url = new URL(request.url);

    // Only handle GET requests from this application.
    if (
        request.method !== "GET" ||
        url.origin !== self.location.origin
    ) {
        return;
    }

    // Never intercept API requests or authenticated data.
    if (url.pathname.startsWith("/api/")) {
        return;
    }

    // Stylesheets and scripts: network first, so updated files are used
    // as soon as they are deployed. The cached copy is the offline fallback.
    if (
        url.pathname.startsWith("/css/") ||
        url.pathname.startsWith("/js/")
    ) {
        event.respondWith(
            fetch(request)
                .then((networkResponse) => {
                    // Keep the offline copy of precached assets up to date.
                    if (
                        networkResponse.ok &&
                        STATIC_ASSETS.includes(url.pathname)
                    ) {
                        const copy = networkResponse.clone();
                        caches.open(CACHE_NAME)
                            .then((cache) => cache.put(url.pathname, copy));
                    }

                    return networkResponse;
                })
                .catch(() =>
                    caches.match(request, { ignoreSearch: true })
                        .then((cachedResponse) =>
                            cachedResponse || Response.error()
                        )
                )
        );
        return;
    }

    // Pages and other resources: cache first, as before.
    event.respondWith(
        caches.match(request, { ignoreSearch: true })
            .then((cachedResponse) => {
                if (cachedResponse) {
                    return cachedResponse;
                }

                return fetch(request);
            })
    );
});
