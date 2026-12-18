
"use strict";

const $ = id => document.getElementById(id);

let resetToken = null;

/* =========================================
   FORM NAVIGATION
========================================= */

function showForm(name) {
    $("login-form").hidden = name !== "login";
    $("forgot-form").hidden = name !== "forgot";
    $("reset-form").hidden = name !== "reset";

    $("auth-layout").classList.toggle(
        "reverse",
        name !== "login"
    );

    clearErrors();
}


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
    document.querySelectorAll(".field-error")
        .forEach(element => {
            element.textContent = "";
        });

    document.querySelectorAll(".invalid")
        .forEach(element => {
            element.classList.remove("invalid");
        });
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
   POPUP
========================================= */

function showModal(
    message,
    success = false,
    buttonText = "Try Again"
) {
    $("modal-message").textContent = message;

    $("modal-icon").textContent =
        success ? "✓" : "!";

    $("modal-icon").classList.toggle(
        "success",
        success
    );

    $("modal-close").textContent = buttonText;

    if (!$("notification-modal").open) {
        $("notification-modal").showModal();
    }
}

$("modal-close").addEventListener("click", () => {
    $("notification-modal").close();
});


/* =========================================
   API REQUEST
========================================= */

function extractErrorMessage(result) {
    if (!result) {
        return "Something went wrong.";
    }

    if (
        typeof result.detail === "string" &&
        result.detail.trim()
    ) {
        return result.detail;
    }

    if (
        Array.isArray(result.detail) &&
        result.detail.length > 0
    ) {
        return result.detail
            .map(item => item?.msg || "")
            .filter(Boolean)
            .join(", ") || "Input tidak valid.";
    }

    if (
        typeof result.message === "string" &&
        result.message.trim()
    ) {
        return result.message;
    }

    return "Something went wrong.";
}


async function request(endpoint, body) {
    const response = await fetch(
        "/api/auth/" + endpoint,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(body)
        }
    );

    let result = null;

    try {
        result = await response.json();
    } catch {
        result = null;
    }

    if (!response.ok) {
        throw new Error(
            extractErrorMessage(result)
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

    const role = String(
        user?.role || ""
    ).trim().toLowerCase();

    // Validasi respons login.
    if (!token || !user) {
        showModal("Data sesi login tidak lengkap.");
        return;
    }

    // Pastikan objek autentikasi tersedia.
    if (!window.kasirAuth?.setSession) {
        showModal(
            "Modul autentikasi tidak ditemukan. Silakan muat ulang halaman."
        );
        return;
    }

    // Simpan token dan informasi user.
    const sessionSaved = window.kasirAuth.setSession(
        token,
        user
    );

    if (!sessionSaved) {
        showModal("Gagal menyimpan sesi login.");
        return;
    }

    // Login sebagai kasir.
    if (role === "cashier") {
        window.location.replace("/dashboard");
        return;
    }

    // Login sebagai penjual.
    if (
        role === "tenant" ||
        role === "seller" ||
        role === "penjual"
    ) {
        window.location.replace(
            "/penjual/pages/dashboard.html"
        );
        return;
    }

    // Role tidak dikenali.
    window.kasirAuth.clearSession();

    showModal(
        "Akun ini tidak memiliki akses ke halaman kasir maupun penjual."
    );
}


/* =========================================
   LOGIN
========================================= */

$("login-form").addEventListener(
    "submit",
    async event => {
        event.preventDefault();

        clearErrors();

        const username =
            $("username").value.trim();

        const password =
            $("password").value;

        let valid = true;

        if (!username) {
            showError(
                "username",
                "Username is required."
            );

            valid = false;
        }

        if (!password) {
            showError(
                "password",
                "Password is required."
            );

            valid = false;
        }

        if (!valid) return;

        const button = $("login-button");

        button.disabled = true;
        button.textContent = "Signing In...";

        try {
            const result = await request(
                "login",
                {
                    identifier: username,
                    password
                }
            );

            if (!result.user || !result.user.role) {
                throw new Error(
                    "Data akun tidak valid."
                );
            }

            redirectByRole(result);

        } catch (error) {
            showModal(error.message);

        } finally {
            button.disabled = false;
            button.textContent = "Sign In";
        }
    }
);


/* =========================================
   FORGOT PASSWORD
========================================= */

$("forgot-button").addEventListener(
    "click",
    () => showForm("forgot")
);


$("forgot-form").addEventListener(
    "submit",
    async event => {
        event.preventDefault();

        clearErrors();

        const email =
            $("email").value.trim();

        const emailPattern =
            /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

        if (!emailPattern.test(email)) {
            showError(
                "email",
                "Please enter a valid email address."
            );

            return;
        }

        const button = $("send-email");

        button.disabled = true;
        button.textContent = "Processing...";

        try {
            const result = await request(
                "forgot-password",
                { email }
            );

            showModal(
                result.message,
                true,
                "OK"
            );

        } catch (error) {
            showModal(error.message);

        } finally {
            button.disabled = false;
            button.textContent = "Send Email";
        }
    }
);


/* =========================================
   RESET PASSWORD
========================================= */

$("reset-form").addEventListener(
    "submit",
    async event => {
        event.preventDefault();

        clearErrors();

        const password =
            $("new-password").value;

        const confirmation =
            $("confirm-password").value;

        if (password.length < 8) {
            showError(
                "new-password",
                "Password must contain at least 8 characters."
            );

            return;
        }

        if (password !== confirmation) {
            showError(
                "confirm-password",
                "Passwords do not match."
            );

            return;
        }

        const button = $("reset-button");

        button.disabled = true;
        button.textContent = "Resetting...";

        try {
            const result = await request(
                "reset-password",
                {
                    token: resetToken,
                    password
                }
            );

            resetToken = null;

            history.replaceState(
                null,
                "",
                "/pages/login.html"
            );

            $("reset-form").reset();

            showForm("login");

            showModal(
                result.message,
                true,
                "Sign In"
            );

        } catch (error) {
            showModal(error.message);

        } finally {
            button.disabled = false;
            button.textContent = "Reset Password";
        }
    }
);


/* =========================================
   PASSWORD VISIBILITY
========================================= */

document.querySelectorAll(".toggle-password")
    .forEach(button => {
        button.addEventListener("click", () => {
            const input =
                $(button.dataset.target);

            if (!input) return;

            const visible =
                input.type === "text";

            input.type =
                visible ? "password" : "text";

            button.setAttribute(
                "aria-label",
                visible ? "Show password" : "Hide password"
            );
        });
    });


/* =========================================
   BACK TO LOGIN
========================================= */

document.querySelectorAll("[data-back-login]")
    .forEach(button => {
        button.addEventListener("click", () => {
            resetToken = null;

            history.replaceState(
                null,
                "",
                "/pages/login.html"
            );

            showForm("login");
        });
    });


/* =========================================
   CONTACT ADMIN
========================================= */

$("register-info").addEventListener("click", () => {
    showModal(
        "Please contact the administrator to create a tenant or cashier account.",
        true,
        "OK"
    );
});


/* =========================================
   INITIALIZATION
========================================= */

const params = new URLSearchParams(
    window.location.search
);

resetToken = params.get("reset");

showForm(
    resetToken ? "reset" : "login"
);


// Periksa sesi yang sudah tersimpan.
// Kasir dan penjual diarahkan sesuai role masing-masing.
if (
    !resetToken &&
    window.kasirAuth?.getToken()
) {
    window.kasirAuth
        .verifySession()
        .then(user => {
            if (!user) {
                window.kasirAuth.clearSession();
                return;
            }

            const role = String(
                user.role || ""
            ).trim().toLowerCase();

            if (role === "cashier") {
                window.location.replace("/dashboard");
                return;
            }

            if (
                role === "tenant" ||
                role === "seller" ||
                role === "penjual"
            ) {
                window.location.replace(
                    "/penjual/pages/dashboard.html"
                );
                return;
            }

            window.kasirAuth.clearSession();
        })
        .catch(error => {
            console.error(
                "Gagal memeriksa sesi login:",
                error
            );

            window.kasirAuth?.clearSession();
        });
}
