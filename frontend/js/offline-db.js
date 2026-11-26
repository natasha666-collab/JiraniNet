(() => {
    const DATABASE_NAME = "jiraninet-offline";
    const DATABASE_VERSION = 1;
    const STORE_NAME = "pending_reports";

    function openDatabase() {
        return new Promise((resolve, reject) => {
            const request = indexedDB.open(
                DATABASE_NAME,
                DATABASE_VERSION
            );

            request.onupgradeneeded = () => {
                const database = request.result;

                if (!database.objectStoreNames.contains(STORE_NAME)) {
                    const store = database.createObjectStore(STORE_NAME, {
                        keyPath: "idempotency_key"
                    });

                    store.createIndex("status", "status", {
                        unique: false
                    });

                    store.createIndex("created_at", "created_at", {
                        unique: false
                    });
                }
            };

            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
    }

    async function saveReport(report) {
        const database = await openDatabase();

        return new Promise((resolve, reject) => {
            const transaction = database.transaction(
                STORE_NAME,
                "readwrite"
            );

            transaction.objectStore(STORE_NAME).put(report);

            transaction.oncomplete = () => {
                database.close();
                resolve(report);
            };

            transaction.onerror = () => {
                database.close();
                reject(transaction.error);
            };
        });
    }

    async function getAllReports() {
        const database = await openDatabase();

        return new Promise((resolve, reject) => {
            const transaction = database.transaction(
                STORE_NAME,
                "readonly"
            );

            const request = transaction
                .objectStore(STORE_NAME)
                .getAll();

            request.onsuccess = () => {
                database.close();
                resolve(request.result);
            };

            request.onerror = () => {
                database.close();
                reject(request.error);
            };
        });
    }

    async function updateReport(idempotencyKey, updates) {
        const database = await openDatabase();

        return new Promise((resolve, reject) => {
            const transaction = database.transaction(
                STORE_NAME,
                "readwrite"
            );

            const store = transaction.objectStore(STORE_NAME);
            const request = store.get(idempotencyKey);

            request.onsuccess = () => {
                if (!request.result) {
                    return;
                }

                store.put({
                    ...request.result,
                    ...updates
                });
            };

            transaction.oncomplete = () => {
                database.close();
                resolve();
            };

            transaction.onerror = () => {
                database.close();
                reject(transaction.error);
            };
        });
    }

    window.JiraniNetOfflineDB = {
        saveReport,
        getAllReports,
        updateReport
    };
})();
