
"use strict";

const http = require("node:http");
const fs = require("node:fs");
const fsp = require("node:fs/promises");
const path = require("node:path");

const PORT = Number(process.env.PENJUAL_PORT || 3102);

const ROOT = path.resolve(
    __dirname,
    "../../frontend/penjual"
);

const KASIR_DATA = path.resolve(
    __dirname,
    "../kasir/transaksi-data.json"
);

const DATA = path.resolve(
    __dirname,
    "../database/penjual-data.json"
);

// Backend Kasir menjadi pusat autentikasi.
const AUTH_URL =
    process.env.AUTH_URL || "http://127.0.0.1:3101";

// API modules
const menuApi = require("./menu-api");
const produksiApi = require("./produksi-api");
const penjualanApi = require("./penjualan-api");
const flashSaleApi = require("./flash-sale-api");

/* =========================================
   INITIAL DATABASE
========================================= */

const seed = {
    users: [
        {
            id: 2,
            name: "Yes Resto",
            username: "tenant",
            role: "tenant",
            tenantId: 1
        }
    ],

    products: [
        {
            id: 101,
            tenantId: 1,
            name: "Ayam Kremes",
            category: "Makanan Berat",
            description: "Ayam goreng kremes dengan nasi",
            price: 15000,
            stock: 30,
            image: "",
            available: true
        },
        {
            id: 102,
            tenantId: 1,
            name: "Karaage",
            category: "Makanan Berat",
            description: "Ayam karaage",
            price: 15000,
            stock: 30,
            image: "",
            available: true
        },
        {
            id: 103,
            tenantId: 1,
            name: "Nasi Katsu",
            category: "Makanan Berat",
            description: "Nasi dengan chicken katsu",
            price: 15000,
            stock: 30,
            image: "",
            available: true
        },
        {
            id: 104,
            tenantId: 1,
            name: "Fish and Chips",
            category: "Makanan Berat",
            description: "Ikan goreng dan kentang",
            price: 18000,
            stock: 20,
            image: "",
            available: true
        },
        {
            id: 105,
            tenantId: 1,
            name: "Nasi Goreng",
            category: "Makanan Berat",
            description: "Nasi goreng spesial",
            price: 15000,
            stock: 25,
            image: "",
            available: true
        },
        {
            id: 106,
            tenantId: 1,
            name: "Bihun Goreng",
            category: "Makanan Berat",
            description: "Bihun goreng",
            price: 14000,
            stock: 20,
            image: "",
            available: true
        },
        {
            id: 107,
            tenantId: 1,
            name: "Nasi Soto",
            category: "Makanan Berat",
            description: "Nasi dan soto ayam",
            price: 16000,
            stock: 20,
            image: "",
            available: true
        },
        {
            id: 108,
            tenantId: 1,
            name: "Nasi Pecel",
            category: "Makanan Berat",
            description: "Nasi pecel sayur",
            price: 13000,
            stock: 20,
            image: "",
            available: true
        },
        {
            id: 109,
            tenantId: 1,
            name: "Kwetiau",
            category: "Makanan Berat",
            description: "Kwetiau goreng",
            price: 16000,
            stock: 20,
            image: "",
            available: true
        },
        {
            id: 110,
            tenantId: 1,
            name: "Mie Pangsit",
            category: "Makanan Berat",
            description: "Mie pangsit",
            price: 14000,
            stock: 20,
            image: "",
            available: true
        },
        {
            id: 111,
            tenantId: 1,
            name: "Chicken Cordon Bleu",
            category: "Makanan Berat",
            description: "Ayam isi keju",
            price: 22000,
            stock: 15,
            image: "",
            available: true
        },
        {
            id: 112,
            tenantId: 1,
            name: "Nasi Kotak",
            category: "Paket",
            description: "Paket nasi kotak",
            price: 20000,
            stock: 20,
            image: "",
            available: true
        }
    ],

    productions: [],
    flashSales: [],
    vouchers: []
};

/* =========================================
   DATABASE MANAGEMENT
========================================= */

function load() {
    try {
        const data = JSON.parse(
            fs.readFileSync(DATA, "utf8")
        );

        for (const key of [
            "users",
            "products",
            "productions",
            "flashSales",
            "vouchers"
        ]) {
            if (!Array.isArray(data[key])) {
                data[key] = [];
            }
        }

        return data;

    } catch (error) {
        if (error.code !== "ENOENT") {
            throw error;
        }

        save(seed);

        return structuredClone(seed);
    }
}

function save(data) {
    fs.mkdirSync(
        path.dirname(DATA),
        { recursive: true }
    );

    const temporary = DATA + ".tmp";

    fs.writeFileSync(
        temporary,
        JSON.stringify(data, null, 2)
    );

    fs.renameSync(temporary, DATA);
}

/* =========================================
   READ CASHIER TRANSACTIONS
========================================= */

function readOrders() {
    try {
        const data = JSON.parse(
            fs.readFileSync(KASIR_DATA, "utf8")
        );

        return Array.isArray(data) ? data : [];

    } catch (error) {
        if (error.code === "ENOENT") {
            return [];
        }

        throw error;
    }
}

/* =========================================
   RESPONSE
========================================= */

function send(res, status, data, headers = {}) {
    res.writeHead(status, {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
        ...headers
    });

    res.end(JSON.stringify(data));
}

function redirect(res, destination) {
    res.writeHead(302, {
        Location: destination,
        "Cache-Control": "no-store"
    });

    res.end();
}

/* =========================================
   REQUEST BODY
========================================= */

async function body(req) {
    let content = "";

    for await (const chunk of req) {
        content += chunk;

        if (content.length > 1e6) {
            throw Object.assign(
                new Error("Payload terlalu besar"),
                { status: 413 }
            );
        }
    }

    try {
        return content ? JSON.parse(content) : {};

    } catch {
        throw Object.assign(
            new Error("Format JSON tidak valid"),
            { status: 400 }
        );
    }
}

/* =========================================
   SHARED AUTHENTICATION
========================================= */

// Memvalidasi cookie login Kasir.
// Tidak membuat session atau cookie baru.
async function getAuthUser(req) {
    const cookie = req.headers.cookie || "";

    if (!cookie) {
        return null;
    }

    try {
        const response = await fetch(
            `${AUTH_URL}/api/auth/me`,
            {
                method: "GET",
                headers: {
                    cookie
                },
                signal: AbortSignal.timeout(5000)
            }
        );

        if (!response.ok) {
            return null;
        }

        const result = await response.json();

        if (!result.user) {
            return null;
        }

        const user = result.user;

        // Session lama pada auth-data.json tidak
        // menyimpan tenantId. Untuk akun demo
        // tenant yang tersedia, gunakan tenantId 1.
        if (user.role === "tenant") {
            user.tenantId = Number(user.tenantId || 1);
        }

        return user;

    } catch (error) {
        console.error(
            "Gagal memvalidasi session Kasir:",
            error.message
        );

        return null;
    }
}

/* =========================================
   SELLER ACCESS CONTROL
========================================= */

async function requireTenant(req, res) {
    const user = await getAuthUser(req);

    if (!user) {
        send(res, 401, {
            message: "Session berakhir. Silakan login kembali."
        });

        return null;
    }

    if (user.role !== "tenant") {
        send(res, 403, {
            message: "Akses khusus akun Penjual."
        });

        return null;
    }

    return user;
}

/* =========================================
   SALES DATA
========================================= */

function salesFor(tenantId) {
    const orders = readOrders();

    return orders
        .filter(order => Array.isArray(order.items))
        .flatMap(order =>
            order.items
                .filter(item =>
                    Number(item.tenantId) === Number(tenantId)
                )
                .map(item => ({
                    transactionId:
                        order.id ||
                        order.transactionId ||
                        "-",

                    productId: Number(item.id),

                    product: String(
                        item.name || item.product || "Produk"
                    ),

                    quantity: Number(item.quantity) || 0,

                    price: Number(item.price) || 0,

                    total:
                        Number(item.total) ||
                        (
                            (Number(item.price) || 0) *
                            (Number(item.quantity) || 0)
                        ),

                    date:
                        order.createdAt ||
                        order.date ||
                        order.timestamp ||
                        new Date().toISOString(),

                    payment:
                        order.paymentMethod ||
                        order.payment ||
                        "-"
                }))
                .filter(item => item.quantity > 0)
        )
        .sort(
            (a, b) =>
                new Date(b.date) - new Date(a.date)
        );
}

/* =========================================
   DASHBOARD SUMMARY
========================================= */

function summary(data, tenantId) {
    const products = data.products.filter(
        item => item.tenantId === tenantId
    );

    const sales = salesFor(tenantId);

    const today = new Date()
        .toISOString()
        .slice(0, 10);

    const todaySales = sales.filter(
        item => String(item.date).slice(0, 10) === today
    );

    return {
        totalProducts: products.length,

        revenue: sales.reduce(
            (total, item) => total + item.total,
            0
        ),

        totalSold: sales.reduce(
            (total, item) => total + item.quantity,
            0
        ),

        remainingFood: data.productions
            .filter(item => item.tenantId === tenantId)
            .reduce(
                (total, item) => total + item.leftover,
                0
            ),

        todayRevenue: todaySales.reduce(
            (total, item) => total + item.total,
            0
        ),

        sales
    };
}

/* =========================================
   MIME TYPES
========================================= */

const mime = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2"
};

/* =========================================
   LOGOUT THROUGH CASHIER AUTH
========================================= */

async function logout(req, res) {
    try {
        const response = await fetch(
            `${AUTH_URL}/api/auth/logout`,
            {
                method: "POST",
                headers: {
                    cookie: req.headers.cookie || ""
                },
                signal: AbortSignal.timeout(5000)
            }
        );

        const result = await response.json();

        const headers = {};
        const cookie = response.headers.get("set-cookie");

        if (cookie) {
            headers["Set-Cookie"] = cookie;
        }

        return send(
            res,
            response.status,
            result,
            headers
        );

    } catch {
        return send(res, 503, {
            message: "Server autentikasi Kasir tidak tersedia."
        });
    }
}

/* =========================================
   MAIN REQUEST HANDLER
========================================= */

async function handler(req, res) {
    const url = new URL(
        req.url,
        "http://127.0.0.1"
    );

    const p = url.pathname;

    /* =====================================
       ROOT REDIRECT
    ===================================== */

    if (p === "/" || p === "/index.html") {
        const user = await getAuthUser(req);

        if (user?.role === "tenant") {
            return redirect(
                res,
                "/pages/dashboard.html"
            );
        }

        if (user?.role === "kasir") {
            return redirect(
                res,
                `${AUTH_URL}/dashboard`
            );
        }

        return redirect(
            res,
            `${AUTH_URL}/login`
        );
    }

    /* =====================================
       LOGOUT
    ===================================== */

    if (
        p === "/api/penjual/logout" &&
        req.method === "POST"
    ) {
        return logout(req, res);
    }

    /* =====================================
       CURRENT USER
    ===================================== */

    if (
        p === "/api/penjual/me" &&
        req.method === "GET"
    ) {
        const user = await requireTenant(req, res);

        if (!user) return;

        return send(res, 200, {
            user
        });
    }

    /* =====================================
       SELLER API PROTECTION
    ===================================== */

    if (p.startsWith("/api/penjual/")) {
        const user = await requireTenant(req, res);

        if (!user) return;

        const data = load();

        const tenantId = user.tenantId;

        const routeContext = {
            p,
            d: data,
            tid: tenantId,
            url,
            body,
            save,
            salesFor
        };

        /* MENU API */

        if (await menuApi(req, res, routeContext)) {
            return;
        }

        /* PRODUKSI API */

        if (await produksiApi(req, res, routeContext)) {
            return;
        }

        /* PENJUALAN API */

        if (await penjualanApi(req, res, routeContext)) {
            return;
        }

        /* FLASH SALE API */

        if (await flashSaleApi(req, res, routeContext)) {
            return;
        }

        /* DASHBOARD */

        if (
            p === "/api/penjual/dashboard" &&
            req.method === "GET"
        ) {
            const result = summary(data, tenantId);

            const daily = {};

            result.sales.forEach(item => {
                const day = String(item.date).slice(0, 10);

                daily[day] ??= {
                    date: day,
                    revenue: 0,
                    sold: 0
                };

                daily[day].revenue += item.total;
                daily[day].sold += item.quantity;
            });

            return send(res, 200, {
                summary: result,

                products: data.products.filter(
                    item => item.tenantId === tenantId
                ),

                production: data.productions
                    .filter(item => item.tenantId === tenantId)
                    .slice(-10)
                    .reverse(),

                salesChart: Object.values(daily)
                    .sort(
                        (a, b) =>
                            a.date.localeCompare(b.date)
                    )
                    .slice(-14),

                flashSales: data.flashSales.filter(
                    item => item.tenantId === tenantId
                ),

                demo: result.sales.length === 0
            });
        }

        /* MACHINE LEARNING PREDICTION */

        if (
            p === "/api/penjual/prediksi" &&
            req.method === "POST"
        ) {
            const input = await body(req);

            const product = data.products.find(
                item =>
                    item.id === Number(input.productId) &&
                    item.tenantId === tenantId
            );

            if (!product) {
                return send(res, 400, {
                    message: "Produk tidak ditemukan untuk akun ini."
                });
            }

            const history = salesFor(tenantId)
                .filter(
                    item => item.productId === product.id
                )
                .map(item => ({
                    date: String(item.date).slice(0, 10),
                    quantity: item.quantity
                }));

            let mlResponse;

            try {
                mlResponse = await fetch(
                    process.env.ML_URL ||
                    "http://127.0.0.1:8001/predict",
                    {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify({
                            ...input,
                            productId: product.id,
                            category: product.category,
                            history
                        }),
                        signal: AbortSignal.timeout(30000)
                    }
                );

            } catch {
                return send(res, 503, {
                    message:
                        "Layanan machine learning belum aktif. Jalankan npm run ml."
                });
            }

            const prediction = await mlResponse
                .json()
                .catch(() => ({
                    detail: "Respons ML tidak valid."
                }));

            return send(
                res,
                mlResponse.status,
                prediction
            );
        }

        return send(res, 404, {
            message: "Endpoint Penjual tidak ditemukan."
        });
    }

    /* =====================================
       PROTECT SELLER FRONTEND
    ===================================== */

    if (req.method !== "GET" && req.method !== "HEAD") {
        return send(res, 405, {
            message: "Method tidak diizinkan."
        });
    }

    const user = await getAuthUser(req);

    if (!user) {
        return redirect(
            res,
            `${AUTH_URL}/login`
        );
    }

    if (user.role !== "tenant") {
        return redirect(
            res,
            `${AUTH_URL}/dashboard`
        );
    }

    /* =====================================
       SERVE FRONTEND
    ===================================== */

    let relativePath;

    try {
        relativePath = decodeURIComponent(p)
            .replace(/^\/+/, "");

    } catch {
        return send(res, 400, {
            message: "URL tidak valid."
        });
    }

    const file = path.resolve(
        ROOT,
        relativePath
    );

    if (
        !file.startsWith(ROOT + path.sep)
    ) {
        return send(res, 403, {
            message: "Forbidden"
        });
    }

    try {
        const content = await fsp.readFile(file);

        const extension = path.extname(file);

        res.writeHead(200, {
            "Content-Type":
                mime[extension] ||
                "application/octet-stream",

            "Cache-Control": "no-cache"
        });

        if (req.method === "HEAD") {
            return res.end();
        }

        return res.end(content);

    } catch (error) {
        return send(res, 404, {
            message: "Halaman atau aset tidak ditemukan."
        });
    }
}

/* =========================================
   SERVER
========================================= */

const server = http.createServer(
    (req, res) => {
        handler(req, res).catch(error => {
            console.error(error);

            if (!res.headersSent) {
                send(
                    res,
                    error.status || 500,
                    {
                        message:
                            error.status
                                ? error.message
                                : "Kesalahan server."
                    }
                );
            }
        });
    }
);

/* =========================================
   SERVER ERROR
========================================= */

server.on("error", error => {
    if (error.code === "EADDRINUSE") {
        console.error(
            `Port ${PORT} sedang digunakan.`
        );
    } else {
        console.error(error);
    }

    process.exitCode = 1;
});

/* =========================================
   START SERVER
========================================= */

server.listen(PORT, "127.0.0.1", () => {
    console.log("");
    console.log("====================================");
    console.log(" SISARASA SELLER SYSTEM");
    console.log("====================================");
    console.log(`Seller Dashboard : http://127.0.0.1:${PORT}`);
    console.log(`Authentication   : ${AUTH_URL}`);
    console.log("------------------------------------");
    console.log("Session : Shared with Cashier");
    console.log("Status  : Server Running");
    console.log("====================================");
});
