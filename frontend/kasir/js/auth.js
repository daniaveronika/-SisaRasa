"use strict";

(() => {
    const TOKEN_KEY = "sisarasa_kasir_token";
    const USER_KEY = "sisarasa_kasir_user";

    const PUBLIC_API_PATHS = new Set([
        "/api/health",
        "/api/auth/login",
        "/api/auth/register",
        "/api/auth/forgot-password",
        "/api/auth/reset-password",
    ]);

    const LOGIN_PATHS = new Set([
        "/login",
        "/pages/login.html",
    ]);

    const originalFetch = window.fetch.bind(window);
    let redirecting = false;

    function isLoginPage() {
        return LOGIN_PATHS.has(window.location.pathname);
    }

    function getToken() {
        try {
            return localStorage.getItem(TOKEN_KEY);
        } catch {
            return null;
        }
    }

    function getUser() {
        try {
            const raw = localStorage.getItem(USER_KEY);
            return raw ? JSON.parse(raw) : null;
        } catch {
            return null;
        }
    }

    function setSession(accessToken, user) {
        if (!accessToken || !user || user.role !== "cashier") {
            return;
        }

        const safeUser = {
            id: user.id,
            name: user.name,
            email: user.email || "",
            username: user.username || null,
            phone: user.phone || "",
            role: user.role,
        };

        localStorage.setItem(TOKEN_KEY, accessToken);
        localStorage.setItem(USER_KEY, JSON.stringify(safeUser));
    }

    function clearSession() {
        try {
            localStorage.removeItem(TOKEN_KEY);
            localStorage.removeItem(USER_KEY);
        } catch {
            // ignore storage errors
        }
    }

    function redirectToLogin() {
        if (redirecting || isLoginPage()) {
            return;
        }
        redirecting = true;
        window.location.replace("/login");
    }

    function revealProtectedPage() {
        document.documentElement.style.visibility = "";
    }

    function hideProtectedPage() {
        if (!isLoginPage()) {
            document.documentElement.style.visibility = "hidden";
        }
    }

    async function verifyCashierSession() {
        const token = getToken();
        if (!token) {
            return null;
        }

        const response = await originalFetch("/api/auth/me", {
            method: "GET",
            headers: {
                Authorization: `Bearer ${token}`,
            },
            cache: "no-store",
        });

        if (!response.ok) {
            return null;
        }

        const user = await response.json();
        if (!user || user.role !== "cashier") {
            return null;
        }

        setSession(token, user);
        return user;
    }

    function resolveApiPath(input) {
        try {
            const rawUrl = input instanceof Request ? input.url : String(input);
            const parsed = new URL(rawUrl, window.location.origin);
            if (parsed.origin !== window.location.origin) {
                return null;
            }
            return parsed.pathname;
        } catch {
            return null;
        }
    }

    window.fetch = async function authorizedFetch(input, init) {
        const apiPath = resolveApiPath(input);
        const needsAuth =
            apiPath !== null &&
            apiPath.startsWith("/api/") &&
            !PUBLIC_API_PATHS.has(apiPath);

        if (!needsAuth) {
            return originalFetch(input, init);
        }

        const token = getToken();
        if (!token) {
            clearSession();
            redirectToLogin();
            throw new Error("Sesi login kasir tidak ditemukan.");
        }

        const nextHeaders = new Headers(
            (init && init.headers) ||
            (input instanceof Request ? input.headers : undefined)
        );
        if (!nextHeaders.has("Authorization")) {
            nextHeaders.set("Authorization", `Bearer ${token}`);
        }

        const nextInit = { ...(init || {}), headers: nextHeaders };
        const response = await originalFetch(input, nextInit);

        if (response.status === 401 || response.status === 403) {
            clearSession();
            redirectToLogin();
        }

        return response;
    };

    async function enforceProtectedRoute() {
        if (isLoginPage()) {
            return;
        }

        hideProtectedPage();

        const token = getToken();
        if (!token) {
            clearSession();
            redirectToLogin();
            return;
        }

        try {
            const user = await verifyCashierSession();
            if (!user) {
                clearSession();
                redirectToLogin();
                return;
            }
            revealProtectedPage();
        } catch {
            clearSession();
            redirectToLogin();
        }
    }

    window.addEventListener("pageshow", () => {
        if (!isLoginPage()) {
            enforceProtectedRoute();
        }
    });

    if (!isLoginPage()) {
        enforceProtectedRoute();
    }

    window.kasirAuth = {
        getToken,
        getUser,
        setSession,
        clearSession,
        verifyCashierSession,
        redirectToLogin,
    };
})();
