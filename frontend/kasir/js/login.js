
"use strict";

const $ = id => document.getElementById(id);

/* =========================================
   NOTIFICATION
========================================= */

function showModal(
    message,
    success = false,
    buttonText = "Try Again"
) {
    const modal = $("notification-modal");

    $("modal-message").textContent = message;
    $("modal-icon").textContent = success ? "✓" : "!";
    $("modal-icon").classList.toggle("success", success);
    $("modal-close").textContent = buttonText;

    if (!modal.open) {
        modal.showModal();
    }
}

$("modal-close").addEventListener("click", () => {
    $("notification-modal").close();
});


/* =========================================
   VALIDATION
========================================= */

function clearErrors() {
    document.querySelectorAll(".field-error")
        .forEach(element => {
            element.textContent = "";
        });

    document.querySelectorAll(".invalid")
        .forEach(element => {
            element.classList.remove("invalid");
        });
}

function showError(id, message) {
    const input = $(id);
    const error = $(id + "-error");

    if (input) input.classList.add("invalid");
    if (error) error.textContent = message;
}

document.querySelectorAll("input").forEach(input => {
    input.addEventListener("input", () => {
        input.classList.remove("invalid");

        const error = $(input.id + "-error");

        if (error) {
            error.textContent = "";
        }
    });
});


/* =========================================
   API REQUEST
========================================= */

async function loginRequest(identifier, password) {
    const response = await fetch("/api/auth/login", {
        method: "POST",

        headers: {
            "Content-Type": "application/json",
            "Accept": "application/json"
        },

        credentials: "same-origin",

        body: JSON.stringify({
            identifier,
            password
        })
    });

    let result;

    try {
        result = await response.json();
    } catch {
        throw new Error("Respons server tidak valid.");
    }

    if (!response.ok) {
        const detail = result?.detail;

        throw new Error(
            typeof detail === "string"
                ? detail
                : "Username atau password salah."
        );
    }

    return result;
}


/* =========================================
   ROLE REDIRECT
========================================= */

function redirectByRole(result) {
    const user = result?.user;
    const token = result?.access_token;

    if (!user || !token) {
        throw new Error(
            "Respons login tidak memiliki token atau data pengguna."
        );
    }

    const role = String(user.role || "")
        .trim()
        .toLowerCase();

    if (!window.kasirAuth?.setSession) {
        throw new Error(
            "Modul autentikasi tidak ditemukan."
        );
    }

    const allowedRoles = [
        "cashier",
        "tenant",
        "seller",
        "penjual"
    ];

    if (!allowedRoles.includes(role)) {
        throw new Error(
            "Akun tidak memiliki akses ke dashboard Kasir maupun Penjual."
        );
    }

    const saved = window.kasirAuth.setSession(
        token,
        user
    );

    if (!saved) {
        throw new Error(
            "Gagal menyimpan sesi login."
        );
    }

    if (role === "cashier") {
        window.location.replace("/dashboard");
        return;
    }

    if (["tenant", "seller", "penjual"].includes(role)) {
        window.location.replace(
            "/penjual/pages/dashboard.html"
        );
    }
}


/* =========================================
   LOGIN FORM
========================================= */

$("login-form").addEventListener("submit", async event => {
    event.preventDefault();

    clearErrors();

    const identifier = $("username").value.trim();
    const password = $("password").value;

    let valid = true;

    if (!identifier) {
        showError(
            "username",
            "Username atau email wajib diisi."
        );

        valid = false;
    }

    if (!password) {
        showError(
            "password",
            "Password wajib diisi."
        );

        valid = false;
    }

    if (!valid) return;

    const button = $("login-button");

    button.disabled = true;
    button.textContent = "Signing In...";

    try {
        const result = await loginRequest(
            identifier,
            password
        );

        redirectByRole(result);

    } catch (error) {
        console.error("Login error:", error);

        showModal(
            error.message || "Login gagal."
        );

    } finally {
        button.disabled = false;
        button.textContent = "Sign In";
    }
});


/* =========================================
   FORGOT PASSWORD
========================================= */

// Backend belum menyediakan endpoint pemulihan password.
// Jangan mengirim request ke endpoint yang belum tersedia.

$("forgot-button").addEventListener("click", () => {
    showModal(
        "Fitur pemulihan password belum tersedia. Silakan hubungi administrator.",
        false,
        "OK"
    );
});


/* =========================================
   CONTACT ADMIN
========================================= */

$("register-info").addEventListener("click", () => {
    showModal(
        "Silakan hubungi administrator untuk membuat akun Kasir atau Penjual.",
        true,
        "OK"
    );
});


/* =========================================
   PASSWORD VISIBILITY
========================================= */

document.querySelectorAll(".toggle-password")
    .forEach(button => {

        button.addEventListener("click", () => {
            const input = $(button.dataset.target);

            if (!input) return;

            const visible = input.type === "text";

            input.type = visible
                ? "password"
                : "text";

            button.setAttribute(
                "aria-label",
                visible ? "Show password" : "Hide password"
            );
        });

    });


/* =========================================
   SESSION INITIALIZATION
========================================= */

async function initializeLogin() {

    if (!window.kasirAuth) {
        console.error("Auth module tidak ditemukan.");
        return;
    }

    const token = window.kasirAuth.getToken();

    if (!token) return;

    try {
        const user = await window.kasirAuth.verifySession();

        if (!user) {
            window.kasirAuth.clearSession();
            return;
        }

        const role = String(user.role || "")
            .trim()
            .toLowerCase();

        if (role === "cashier") {
            window.location.replace("/dashboard");
            return;
        }

        if (["tenant", "seller", "penjual"].includes(role)) {
            window.location.replace(
                "/penjual/pages/dashboard.html"
            );

            return;
        }

        window.kasirAuth.clearSession();

    } catch (error) {
        console.error(
            "Session initialization error:",
            error
        );

        window.kasirAuth.clearSession();
    }
}

initializeLogin();
