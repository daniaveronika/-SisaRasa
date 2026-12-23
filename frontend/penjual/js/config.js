
"use strict";

/**
 * SisaRasa Analytics
 * Konfigurasi API untuk Frontend Penjual
 *
 * Menggunakan:
 * - Domain API yang sama dengan Kasir.
 * - Token autentikasi bersama dari kasirAuth.
 * - Endpoint backend yang sama.
 */

// Kosong berarti menggunakan domain yang sedang dibuka.
window.API_BASE = "";


/**
 * Fungsi utama untuk melakukan request ke backend.
 *
 * @param {string} url - Endpoint API.
 * @param {object} options - Konfigurasi fetch.
 * @returns {Promise<any>} - Data JSON.
 */
window.api = async function api(url, options = {}) {

    // Ambil token dari autentikasi bersama Kasir.
    const token = window.kasirAuth?.getToken?.();

    // Siapkan headers.
    const headers = new Headers(options.headers || {});

    // Tambahkan Content-Type jika request memiliki body JSON.
    if (
        options.body &&
        typeof options.body === "string" &&
        !headers.has("Content-Type")
    ) {
        headers.set("Content-Type", "application/json");
    }

    // Gunakan token autentikasi yang sama dengan Kasir.
    if (token) {
        headers.set(
            "Authorization",
            `Bearer ${token}`
        );
    }

    // Pastikan URL endpoint diawali slash.
    const endpoint = url.startsWith("/")
        ? url
        : `/${url}`;

    let response;

    try {
        response = await fetch(
            window.API_BASE + endpoint,
            {
                ...options,
                credentials: "same-origin",
                headers,
            }
        );

    } catch (error) {
        console.error("API connection error:", error);

        throw new Error(
            "Tidak dapat terhubung ke server. Periksa koneksi internet Anda."
        );
    }

    // Ambil respons dalam format JSON.
    const contentType =
        response.headers.get("content-type") || "";

    let payload;

    if (contentType.includes("application/json")) {
        payload = await response.json().catch(() => ({}));
    } else {
        payload = {};
    }

    // Tangani respons gagal.
    if (!response.ok) {

        if (response.status === 401) {

            // Hapus session bersama Kasir.
            window.kasirAuth?.clearSession?.();

            // Kembali ke halaman login bersama.
            window.location.replace("/login");

            throw new Error(
                "Sesi login telah berakhir. Silakan login kembali."
            );
        }

        if (response.status === 403) {
            throw new Error(
                payload.detail ||
                payload.message ||
                "Anda tidak memiliki akses ke fitur ini."
            );
        }

        const detail = payload.detail || payload.message;

        throw new Error(
            typeof detail === "string"
                ? detail
                : `Permintaan gagal (${response.status})`
        );
    }

    return payload;
};


/**
 * Fungsi GET request.
 */
window.apiGet = function apiGet(url, options = {}) {
    return window.api(url, {
        ...options,
        method: "GET",
    });
};


/**
 * Fungsi POST request.
 */
window.apiPost = function apiPost(url, data = {}, options = {}) {
    return window.api(url, {
        ...options,
        method: "POST",
        headers: {
            ...(options.headers || {}),
            "Content-Type": "application/json",
        },
        body: JSON.stringify(data),
    });
};


/**
 * Fungsi PUT request.
 */
window.apiPut = function apiPut(url, data = {}, options = {}) {
    return window.api(url, {
        ...options,
        method: "PUT",
        headers: {
            ...(options.headers || {}),
            "Content-Type": "application/json",
        },
        body: JSON.stringify(data),
    });
};


/**
 * Fungsi PATCH request.
 */
window.apiPatch = function apiPatch(url, data = {}, options = {}) {
    return window.api(url, {
        ...options,
        method: "PATCH",
        headers: {
            ...(options.headers || {}),
            "Content-Type": "application/json",
        },
        body: JSON.stringify(data),
    });
};


/**
 * Fungsi DELETE request.
 */
window.apiDelete = function apiDelete(url, options = {}) {
    return window.api(url, {
        ...options,
        method: "DELETE",
    });
};
