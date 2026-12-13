"use strict";

(() => {

    /* =========================================
       LOGOUT POPUP STYLE
    ========================================= */

    const style = document.createElement("style");

    style.textContent = `

        #logout-modal {
            position: fixed;
            inset: 0;
            margin: auto;

            width: min(440px, 90vw);
            padding: 35px;

            background: #ffffff;
            color: #12513c;

            border: none;
            border-radius: 24px;

            font-family: "Montserrat", sans-serif;
            text-align: center;

            box-shadow: 0 25px 70px #123d3035;
        }

        #logout-modal::backdrop {
            background: rgba(18, 51, 35, .45);
            backdrop-filter: blur(5px);
        }

        #logout-modal[open] {
            animation: logoutEntrance .3s ease both;
        }

        .logout-modal-icon {
            display: grid;
            place-items: center;

            width: 75px;
            height: 75px;

            margin: 0 auto 22px;

            background: #e6f4ce;
            color: #12513c;

            border-radius: 50%;
        }

        .logout-modal-icon svg {
            width: 34px;
            height: 34px;
        }

        #logout-modal h2 {
            margin: 0 0 12px;

            font-size: 25px;
            font-weight: 700;
            color: #12513c;
        }

        #logout-modal p {
            margin: 0 0 25px;

            font-size: 14px;
            line-height: 1.8;
            color: #74836e;
        }

        .logout-modal-actions {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 13px;
        }

        .logout-modal-actions button {
            min-height: 46px;
            padding: 12px;

            border-radius: 12px;

            font-family: inherit;
            font-size: 14px;
            font-weight: 600;

            cursor: pointer;
            transition: .2s ease;
        }

        #cancel-logout {
            background: #ffffff;
            color: #12513c;

            border: 1px solid #bcd5a1;
        }

        #cancel-logout:hover {
            background: #eef6e4;
        }

        #confirm-logout {
            background: #80b733;
            color: #ffffff;

            border: none;

            box-shadow: 0 4px 0 #639329;
        }

        #confirm-logout:hover {
            background: #70a52e;
            transform: translateY(-2px);
        }

        #confirm-logout:active {
            transform: translateY(3px);
        }

        #logout-modal button:disabled {
            opacity: .5;
            cursor: wait;
        }

        #logout-error {
            margin-top: 15px;
            color: #c74736;
            font-size: 13px;
        }

        @keyframes logoutEntrance {

            from {
                opacity: 0;
                transform: translateY(15px) scale(.94);
            }

            to {
                opacity: 1;
                transform: translateY(0) scale(1);
            }

        }

        @media (prefers-reduced-motion: reduce) {
            #logout-modal,
            #logout-modal button {
                animation: none !important;
                transition: none !important;
            }
        }

    `;

    document.head.appendChild(style);

    /* =========================================
       CREATE LOGOUT MODAL
    ========================================= */

    const modal = document.createElement("dialog");

    modal.id = "logout-modal";

    modal.setAttribute(
        "aria-labelledby",
        "logout-modal-title"
    );

    modal.innerHTML = `

        <div class="logout-modal-icon">

            <svg viewBox="0 0 24 24"
                 fill="none"
                 stroke="currentColor"
                 stroke-width="1.8"
                 stroke-linecap="round"
                 stroke-linejoin="round">

                <path d="M10 17l5-5-5-5"/>
                <path d="M15 12H3"/>
                <path d="M14 4h5v16h-5"/>

            </svg>

        </div>

        <h2 id="logout-modal-title">
            Are you sure?
        </h2>

        <p>
            Are you sure you want to logout
            from your SisaRasa account?
        </p>

        <div class="logout-modal-actions">

            <button type="button"
                    id="cancel-logout"
                    autofocus>
                Cancel
            </button>

            <button type="button"
                    id="confirm-logout">
                Logout
            </button>

        </div>

        <div id="logout-error"
             role="alert"
             hidden></div>

    `;

    document.body.appendChild(modal);

    const cancelButton =
        document.getElementById("cancel-logout");

    const confirmButton =
        document.getElementById("confirm-logout");

    const errorMessage =
        document.getElementById("logout-error");

    let loading = false;

    /* =========================================
       OPEN LOGOUT POPUP
    ========================================= */

    function openLogout() {

        errorMessage.hidden = true;

        if (!modal.open) {
            modal.showModal();
        }

    }

    /*
       Menangkap tombol Logout yang sudah ada
       pada Dashboard, Transaksi, Tenant dan Voucher.
    */

    document.addEventListener("click", event => {

        const button = event.target.closest(
            "button, a, [role='button']"
        );

        if (!button || modal.contains(button)) {
            return;
        }

        const label = button.textContent
            .trim()
            .toLowerCase();

        const isLogout =

            button.id === "logout" ||

            button.id === "logout-btn" ||

            button.id === "logout-button" ||

            button.classList.contains("logout") ||

            button.dataset.action === "logout" ||

            button.getAttribute("href") === "/logout" ||

            label === "logout" ||

            label === "log out";

        if (isLogout) {

            event.preventDefault();

            event.stopImmediatePropagation();

            openLogout();

        }

    }, true);

    /* =========================================
       CANCEL LOGOUT
    ========================================= */

    cancelButton.addEventListener("click", () => {

        if (!loading) {
            modal.close();
        }

    });

    modal.addEventListener("click", event => {

        if (event.target === modal && !loading) {
            modal.close();
        }

    });

    modal.addEventListener("cancel", event => {

        if (loading) {
            event.preventDefault();
        }

    });

    /* =========================================
       CONFIRM LOGOUT
    ========================================= */

    confirmButton.addEventListener("click", async () => {

        if (loading) return;

        loading = true;

        confirmButton.disabled = true;

        cancelButton.disabled = true;

        confirmButton.textContent = "Logging out...";

        errorMessage.hidden = true;

        try {

            const response = await fetch(
                "/api/auth/logout",
                {

                    method: "POST",

                    credentials: "same-origin",

                    cache: "no-store"

                }
            );

            if (!response.ok) {

                throw new Error(
                    "Logout failed. Please try again."
                );

            }

            // Kembali ke halaman login.

            window.location.replace("/login");

        } catch (error) {

            errorMessage.textContent =
                error.message;

            errorMessage.hidden = false;

            loading = false;

            confirmButton.disabled = false;

            cancelButton.disabled = false;

            confirmButton.textContent = "Logout";

        }

    });

    /* =========================================
       CHECK SESSION AFTER BROWSER BACK
    ========================================= */

    window.addEventListener("pageshow", async event => {

        if (!event.persisted) return;

        try {

            const response = await fetch(
                "/api/auth/me",
                {
                    credentials: "same-origin",
                    cache: "no-store"
                }
            );

            if (
                response.status === 401 ||
                response.status === 403
            ) {

                window.location.replace("/login");

            }

        } catch {

            window.location.reload();

        }

    });

})();