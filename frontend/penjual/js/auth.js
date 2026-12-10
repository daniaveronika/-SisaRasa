
"use strict";

const $ = (id) => document.getElementById(id);

const loginForm = $("loginForm");
const loginButton = $("login-button");

/* =========================================
   VALIDATION
========================================= */

function showError(id, message) {
    const input = $(id);
    const error = $(id + "-error");

    if (input) input.classList.add("invalid");
    if (error) error.textContent = message;
}

function clearErrors() {
    document.querySelectorAll(".field-error").forEach((element) => {
        element.textContent = "";
    });

    document.querySelectorAll(".invalid").forEach((element) => {
        element.classList.remove("invalid");
    });
}

document.querySelectorAll("input").forEach((input) => {
    input.addEventListener("input", () => {
        input.classList.remove("invalid");

        const error = $(input.id + "-error");
        if (error) error.textContent = "";

        if (input.id === "username" || input.id === "password") {
            $("loginError").textContent = "";
        }
    });
});


/* =========================================
   NOTIFICATION MODAL
========================================= */

function showModal(message, success = false) {
    $("modal-message").textContent = message;

    $("modal-icon").textContent = success ? "✓" : "!";

    $("modal-icon").classList.toggle("success", success);

    $("modal-close").textContent = success ? "OK" : "Try Again";

    const modal = $("notification-modal");

    if (!modal.open) {
        modal.showModal();
    }
}

$("modal-close").addEventListener("click", () => {
    $("notification-modal").close();
});


/* =========================================
   LOGIN PENJUAL
========================================= */

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    clearErrors();

    const username = $("username").value.trim();
    const password = $("password").value;

    let valid = true;

    if (!username) {
        showError("username", "Username is required.");
        valid = false;
    }

    if (!password) {
        showError("password", "Password is required.");
        valid = false;
    }

    if (!valid) return;

    loginButton.disabled = true;
    loginButton.textContent = "Signing In...";

    try {
        await api("/api/penjual/login", {
            method: "POST",
            body: JSON.stringify({
                username,
                password
            })
        });

        window.location.replace("/pages/dashboard.html");

    } catch (error) {
        $("loginError").textContent = error.message;

    } finally {
        loginButton.disabled = false;
        loginButton.textContent = "Sign In";
    }
});


/* =========================================
   PASSWORD VISIBILITY
========================================= */

document.querySelectorAll(".toggle-password").forEach((button) => {
    button.addEventListener("click", () => {
        const input = $(button.dataset.target);

        const visible = input.type === "text";

        input.type = visible ? "password" : "text";

        button.setAttribute(
            "aria-label",
            visible ? "Show password" : "Hide password"
        );
    });
});


/* =========================================
   CONTACT ADMIN
========================================= */

$("register-info").addEventListener("click", () => {
    showModal(
        "Please contact the administrator to create a seller account.",
        true
    );
});
