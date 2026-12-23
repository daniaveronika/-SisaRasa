
"use strict";

(() => {
    // =========================================
    // CONFIGURATION
    // =========================================

    const TOKEN_KEY = "sisarasa_token";
    const USER_KEY = "sisarasa_user";

    // Backward compatibility dengan versi kasir lama.
    const OLD_TOKEN_KEY = "sisarasa_kasir_token";
    const OLD_USER_KEY = "sisarasa_kasir_user";

    const LOGIN_PATHS = new Set([
        "/login",
        "/login.html",
        "/pages/login.html",
    ]);

    const CASHIER_ROLES = ["cashier"];
    const SELLER_ROLES = ["tenant", "seller", "penjual"];

    const ALLOWED_ROLES = [
        ...CASHIER_ROLES,
        ...SELLER_ROLES,
    ];

    // Endpoint login bersama dari backend FastAPI.
    const LOGIN_URL = "/login";

    const CASHIER_DASHBOARD = "/dashboard";
    const SELLER_DASHBOARD = "/penjual/pages/dashboard.html";

    const originalFetch = window.fetch.bind(window);

    let redirecting = false;
    let verificationPromise = null;


    // =========================================
    // ROLE HELPERS
    // =========================================

    function normalizeRole(role) {
        return String(role || "")
            .trim()
            .toLowerCase();
    }

    function isCashierRole(role) {
        return CASHIER_ROLES.includes(normalizeRole(role));
    }

    function isSellerRole(role) {
        return SELLER_ROLES.includes(normalizeRole(role));
    }

    function isAllowedRole(role) {
        return ALLOWED_ROLES.includes(normalizeRole(role));
    }


    // =========================================
    // SESSION STORAGE
    // =========================================

    function getToken() {
        try {
            const currentToken = localStorage.getItem(TOKEN_KEY);

            if (currentToken) {
                return currentToken;
            }

            // Ambil token lama jika token baru belum tersedia.
            const oldToken = localStorage.getItem(OLD_TOKEN_KEY);

            if (oldToken) {
                localStorage.setItem(TOKEN_KEY, oldToken);
                return oldToken;
            }

            return null;

        } catch (error) {
            console.error("Gagal membaca token:", error);
            return null;
        }
    }


    function getUser() {
        try {
            let rawUser = localStorage.getItem(USER_KEY);

            if (!rawUser) {
                rawUser = localStorage.getItem(OLD_USER_KEY);
            }

            if (!rawUser) return null;

            const user = JSON.parse(rawUser);

            return user && typeof user === "object"
                ? user
                : null;

        } catch (error) {
            console.error("Gagal membaca data user:", error);
            return null;
        }
    }


    function setSession(token, user) {
        if (!token || !user) {
            console.error("Token atau data user tidak tersedia.");
            return false;
        }

        const role = normalizeRole(user.role);

        if (!isAllowedRole(role)) {
            console.error("Role tidak memiliki akses:", role);
            return false;
        }

        try {
            localStorage.setItem(TOKEN_KEY, token);
            localStorage.setItem(USER_KEY, JSON.stringify(user));

            // Sinkronisasi penyimpanan lama untuk kompatibilitas
            // dengan halaman kasir yang belum diperbarui.
            if (isCashierRole(role)) {
                localStorage.setItem(OLD_TOKEN_KEY, token);

                localStorage.setItem(
                    OLD_USER_KEY,
                    JSON.stringify(user)
                );

            } else {
                // Jangan menyimpan sesi penjual sebagai sesi kasir.
                localStorage.removeItem(OLD_TOKEN_KEY);
                localStorage.removeItem(OLD_USER_KEY);
            }

            return true;

        } catch (error) {
            console.error("Gagal menyimpan sesi:", error);
            return false;
        }
    }


    function clearSession() {
        try {
            localStorage.removeItem(TOKEN_KEY);
            localStorage.removeItem(USER_KEY);

            localStorage.removeItem(OLD_TOKEN_KEY);
            localStorage.removeItem(OLD_USER_KEY);

        } catch (error) {
            console.error("Gagal menghapus sesi:", error);
        }

        verificationPromise = null;
    }


    // =========================================
    // PAGE HELPERS
    // =========================================

    function isLoginPage() {
        return LOGIN_PATHS.has(location.pathname);
    }


    function isSellerPage() {
        return (
            location.pathname === "/penjual" ||
            location.pathname.startsWith("/penjual/")
        );
    }


    function redirectToLogin() {
        if (redirecting || isLoginPage()) return;

        redirecting = true;

        location.replace(LOGIN_URL);
    }


    function redirectByRole(role) {
        const normalizedRole = normalizeRole(role);

        if (isSellerPage()) {

            if (isSellerRole(normalizedRole)) {
                return;
            }

            if (isCashierRole(normalizedRole)) {
                location.replace(CASHIER_DASHBOARD);
                return;
            }

        } else {

            if (isCashierRole(normalizedRole)) {
                return;
            }

            if (isSellerRole(normalizedRole)) {
                location.replace(SELLER_DASHBOARD);
                return;
            }
        }
    }


    // =========================================
    // SESSION VERIFICATION
    // =========================================

    async function verifySession() {
        const token = getToken();

        if (!token) {
            return null;
        }

        // Mencegah beberapa pemeriksaan identitas
        // berjalan secara bersamaan.
        if (verificationPromise) {
            return verificationPromise;
        }

        verificationPromise = (async () => {
            try {
                const response = await originalFetch(
                    "/api/auth/me",
                    {
                        method: "GET",

                        headers: {
                            Authorization: `Bearer ${token}`,
                            Accept: "application/json",
                        },

                        cache: "no-store",
                        credentials: "same-origin",
                    }
                );

                if (!response.ok) {
                    return null;
                }

                const user = await response.json();

                if (!user || !isAllowedRole(user.role)) {
                    return null;
                }

                const saved = setSession(token, user);

                return saved ? user : null;

            } catch (error) {
                console.error(
                    "Verifikasi sesi gagal:",
                    error
                );

                return null;

            } finally {
                verificationPromise = null;
            }
        })();

        return verificationPromise;
    }


    // =========================================
    // FETCH INTERCEPTOR
    // =========================================

    window.fetch = async function (input, init = {}) {
        let requestUrl;

        try {
            requestUrl = input instanceof Request
                ? input.url
                : String(input);

        } catch {
            return originalFetch(input, init);
        }

        const parsedUrl = new URL(
            requestUrl,
            window.location.origin
        );

        // Request ke domain eksternal tidak diubah.
        if (parsedUrl.origin !== window.location.origin) {
            return originalFetch(input, init);
        }

        // Hanya memproses request API.
        if (!parsedUrl.pathname.startsWith("/api/")) {
            return originalFetch(input, init);
        }

        // Endpoint yang boleh diakses tanpa token.
        const publicPaths = [
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/forgot-password",
            "/api/auth/reset-password",
            "/api/health",
        ];

        if (publicPaths.includes(parsedUrl.pathname)) {
            return originalFetch(input, init);
        }

        const token = getToken();

        if (!token) {
            clearSession();
            redirectToLogin();

            throw new Error(
                "Sesi login tidak ditemukan. Silakan login kembali."
            );
        }

        // Pertahankan headers asli dari Request maupun init.
        const headers = new Headers(
            input instanceof Request
                ? input.headers
                : undefined
        );

        const additionalHeaders = new Headers(
            init.headers || {}
        );

        additionalHeaders.forEach((value, key) => {
            headers.set(key, value);
        });

        // Gunakan token terbaru dari storage.
        headers.set(
            "Authorization",
            `Bearer ${token}`
        );

        const requestOptions = {
            ...init,
            headers,
            credentials: init.credentials || "same-origin",
        };

        // Jika input adalah Request, pertahankan method,
        // body, dan opsi Request aslinya.
        const response = await originalFetch(
            input,
            requestOptions
        );

        if (response.status === 401) {
            clearSession();
            redirectToLogin();
        }

        return response;
    };


    // =========================================
    // PAGE PROTECTION
    // =========================================

    async function protectPage() {
        if (isLoginPage()) {
            return;
        }

        // Sembunyikan halaman sementara verifikasi berjalan.
        document.documentElement.style.visibility = "hidden";

        try {
            const user = await verifySession();

            if (!user) {
                clearSession();
                redirectToLogin();
                return;
            }

            const role = normalizeRole(user.role);

            if (isSellerPage()) {

                if (!isSellerRole(role)) {
                    redirectByRole(role);
                    return;
                }

            } else {

                if (!isCashierRole(role)) {
                    redirectByRole(role);
                    return;
                }
            }

            // Tampilkan halaman setelah role terverifikasi.
            document.documentElement.style.visibility = "";

        } catch (error) {
            console.error(
                "Proteksi halaman gagal:",
                error
            );

            clearSession();
            redirectToLogin();
        }
    }


    // =========================================
    // LOGIN PAGE SESSION REDIRECT
    // =========================================

    async function redirectAuthenticatedUser() {
        if (!isLoginPage()) return;

        const token = getToken();

        if (!token) return;

        try {
            const user = await verifySession();

            if (!user) {
                clearSession();
                return;
            }

            const role = normalizeRole(user.role);

            if (isCashierRole(role)) {
                location.replace(CASHIER_DASHBOARD);
                return;
            }

            if (isSellerRole(role)) {
                location.replace(SELLER_DASHBOARD);
                return;
            }

            clearSession();

        } catch (error) {
            console.error(
                "Pemeriksaan sesi login gagal:",
                error
            );

            clearSession();
        }
    }


    // =========================================
    // PUBLIC AUTH OBJECT
    // =========================================

    window.kasirAuth = {
        getToken,
        getUser,
        setSession,
        clearSession,

        verifySession,

        // Alias kompatibilitas kode kasir lama.
        verifyCashierSession: verifySession,

        redirectToLogin,

        isCashierRole,
        isSellerRole,
        isAllowedRole,
    };


    // =========================================
    // INITIALIZATION
    // =========================================

    if (isLoginPage()) {
        redirectAuthenticatedUser();
    } else {
        protectPage();
    }

})();
