"use strict";

const fs = require("node:fs");
const path = require("node:path");

const {
    randomBytes,
    scryptSync,
    timingSafeEqual
} = require("node:crypto");

const DATA_FILE = path.join(
    __dirname,
    "auth-data.json"
);

const SESSION_DURATION =
    8 * 60 * 60 * 1000;

const RESET_DURATION =
    15 * 60 * 1000;

const sessions = new Map();

const resetTokens = new Map();

const attempts = new Map();

/* =========================================
   PASSWORD SECURITY
========================================= */

function hashPassword(password) {

    const salt =
        randomBytes(16).toString("hex");

    const hash = scryptSync(
        password,
        salt,
        64
    ).toString("hex");

    return `${salt}:${hash}`;

}

function verifyPassword(password, stored) {

    const [salt, hash] = stored.split(":");

    const expected = Buffer.from(
        hash,
        "hex"
    );

    const actual = scryptSync(
        password,
        salt,
        64
    );

    return (
        actual.length === expected.length &&
        timingSafeEqual(actual, expected)
    );

}

/* =========================================
   ACCOUNT DATA
========================================= */

function saveUsers(users) {

    const temporary = DATA_FILE + ".tmp";

    fs.writeFileSync(

        temporary,

        JSON.stringify(users, null, 2),

        {
            encoding: "utf8",
            mode: 0o600
        }

    );

    fs.renameSync(
        temporary,
        DATA_FILE
    );

}

function getUsers() {

    if (!fs.existsSync(DATA_FILE)) {

        const initialUsers = [

            {
                id: 1,
                name: "Bu Irma",
                username: "kasir",
                email: "kasir@sisarasa.com",
                password: hashPassword("Kasir123!"),
                role: "kasir"
            },

            {
                id: 2,
                name: "Yes Resto",
                username: "tenant",
                email: "tenant@sisarasa.com",
                password: hashPassword("Tenant123!"),
                role: "tenant"
            }

        ];

        saveUsers(initialUsers);

    }

    return JSON.parse(
        fs.readFileSync(DATA_FILE, "utf8")
    );

}

const dummyHash = hashPassword(
    randomBytes(32).toString("hex")
);

/* =========================================
   RESPONSE HELPERS
========================================= */

function json(response, status, data, headers = {}) {

    response.writeHead(status, {

        "Content-Type":
            "application/json; charset=utf-8",

        "Cache-Control": "no-store",

        ...headers

    });

    response.end(
        JSON.stringify(data)
    );

}

function redirect(response, location) {

    response.writeHead(302, {

        Location: location,

        "Cache-Control": "no-store"

    });

    response.end();

}

async function readBody(request) {

    let body = "";

    for await (const chunk of request) {

        body += chunk;

        if (Buffer.byteLength(body) > 16384) {

            const error = new Error(
                "Request is too large."
            );

            error.status = 413;

            throw error;

        }

    }

    try {

        const data = JSON.parse(body);

        if (!data || typeof data !== "object") {
            throw new Error();
        }

        return data;

    } catch {

        const error = new Error(
            "Invalid request data."
        );

        error.status = 400;

        throw error;

    }

}

/* =========================================
   RATE LIMIT
========================================= */

function checkRate(request, action, limit) {

    const key =
        request.socket.remoteAddress + ":" + action;

    const now = Date.now();

    for (const [id, record] of attempts) {

        if (record.expiresAt <= now) {
            attempts.delete(id);
        }

    }

    const record = attempts.get(key) || {

        count: 0,

        expiresAt: now + 15 * 60 * 1000

    };

    if (record.count >= limit) {
        return false;
    }

    record.count++;

    attempts.set(key, record);

    return true;

}

/* =========================================
   SESSION MANAGEMENT
========================================= */

function getSessionToken(request) {

    const cookies =
        request.headers.cookie || "";

    const cookie = cookies
        .split(";")
        .map(value => value.trim())
        .find(value =>
            value.startsWith("sisarasa_session=")
        );

    return cookie

        ? cookie.slice(
            "sisarasa_session=".length
        )

        : null;

}

function getSession(request) {

    const now = Date.now();

    for (const [token, session] of sessions) {

        if (session.expiresAt <= now) {
            sessions.delete(token);
        }

    }

    const token = getSessionToken(request);

    return sessions.get(token) || null;

}

function clearSessionCookie() {

    return [
        "sisarasa_session=",
        "Path=/",
        "HttpOnly",
        "SameSite=Lax",
        "Max-Age=0"
    ].join("; ");

}

function createSession(user) {

    const token =
        randomBytes(32).toString("hex");

    sessions.set(token, {

        user: {

            id: user.id,

            name: user.name,

            username: user.username,

            role: user.role

        },

        expiresAt:
            Date.now() + SESSION_DURATION

    });

    return token;

}

/* =========================================
   LOGIN
========================================= */

async function login(request, response) {

    if (!checkRate(request, "login", 15)) {

        return json(response, 429, {

            message:
                "Too many login attempts. Please try again later."

        });

    }

    const input = await readBody(request);

    const username = String(
        input.username || ""
    ).trim().toLowerCase();

    const password = String(
        input.password || ""
    );

    if (
        !username ||
        !password ||
        password.length > 256
    ) {

        return json(response, 400, {

            message: "Invalid username or password."

        });

    }

    const users = getUsers();

    const user = users.find(item =>

        item.username.toLowerCase() === username ||

        item.email.toLowerCase() === username

    );

    const valid = verifyPassword(

        password,

        user ? user.password : dummyHash

    );

    if (!user || !valid) {

        return json(response, 401, {

            message:
                "Incorrect username or password."

        });

    }

    // Hapus session lama saat login kembali.

    sessions.delete(
        getSessionToken(request)
    );

    const token = createSession(user);

    return json(

        response,

        200,

        {

            message: "Login successful.",

            user: {
                id: user.id,
                name: user.name,
                role: user.role
            }

        },

        {

            "Set-Cookie": [

                `sisarasa_session=${token}`,

                "Path=/",

                "HttpOnly",

                "SameSite=Lax",

                "Max-Age=28800"

            ].join("; ")

        }

    );

}

/* =========================================
   FORGOT PASSWORD
========================================= */

async function forgotPassword(request, response) {

    if (!checkRate(request, "forgot", 5)) {

        return json(response, 429, {

            message:
                "Too many requests. Please try again later."

        });

    }

    // Reset lokal hanya aktif jika mode demo
    // diaktifkan melalui environment variable.

    if (process.env.SISARASA_DEMO_RESET !== "1") {

        return json(response, 503, {

            message:
                "Password reset email is not configured. Please contact the administrator."

        });

    }

    const input = await readBody(request);

    const email = String(
        input.email || ""
    ).trim().toLowerCase();

    const users = getUsers();

    const user = users.find(
        item => item.email.toLowerCase() === email
    );

    const now = Date.now();

    for (const [token, record] of resetTokens) {

        if (
            record.expiresAt <= now ||
            (user && record.userId === user.id)
        ) {

            resetTokens.delete(token);

        }

    }

    if (user) {

        const token =
            randomBytes(32).toString("hex");

        resetTokens.set(token, {

            userId: user.id,

            expiresAt:
                Date.now() + RESET_DURATION

        });

        const port =
            process.env.DASHBOARD_PORT || 3101;

        const resetLink =
            `http://127.0.0.1:${port}/pages/login.html?reset=${token}`;

        console.log("");
        console.log("==================================");
        console.log(" PASSWORD RESET - LOCAL DEMO");
        console.log("==================================");
        console.log("Account:", user.username);
        console.log("Reset link:", resetLink);
        console.log("Valid for 15 minutes.");
        console.log("==================================");

    }

    return json(response, 200, {

        message:
            "Local demo: if the account exists, a reset link is available in the server terminal. No email has been sent."

    });

}

/* =========================================
   RESET PASSWORD
========================================= */

async function resetPassword(request, response) {

    if (!checkRate(request, "reset", 15)) {

        return json(response, 429, {

            message:
                "Too many requests. Please try again later."

        });

    }

    const input = await readBody(request);

    const token = String(
        input.token || ""
    );

    const password = String(
        input.password || ""
    );

    const record = resetTokens.get(token);

    if (
        !record ||
        record.expiresAt <= Date.now()
    ) {

        resetTokens.delete(token);

        return json(response, 400, {

            message:
                "Reset link is invalid or has expired."

        });

    }

    if (
        password.length < 8 ||
        password.length > 128
    ) {

        return json(response, 400, {

            message:
                "Password must contain 8–128 characters."

        });

    }

    const users = getUsers();

    const user = users.find(
        item => item.id === record.userId
    );

    if (!user) {

        return json(response, 404, {

            message: "Account not found."

        });

    }

    if (
        verifyPassword(
            password,
            user.password
        )
    ) {

        return json(response, 400, {

            message:
                "Your new password must be different."

        });

    }

    user.password = hashPassword(password);

    saveUsers(users);

    // Reset token hanya dapat digunakan sekali.

    resetTokens.delete(token);

    // Logout seluruh session akun tersebut.

    for (const [id, session] of sessions) {

        if (session.user.id === user.id) {

            sessions.delete(id);

        }

    }

    return json(response, 200, {

        message:
            "Password successfully changed. Please sign in."

    });

}

/* =========================================
   LOGOUT
========================================= */

function logout(request, response) {

    sessions.delete(
        getSessionToken(request)
    );

    return json(

        response,

        200,

        { message: "Logout successful." },

        {
            "Set-Cookie": clearSessionCookie()
        }

    );

}

/* =========================================
   TENANT LANDING PAGE
========================================= */

function showOwnerPage(response, user) {

    const safeName = String(user.name).replace(

        /[&<>"']/g,

        character => ({

            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"

        })[character]

    );

    response.writeHead(200, {

        "Content-Type":
            "text/html; charset=utf-8",

        "Cache-Control": "no-store"

    });

    response.end(`

        <!DOCTYPE html>

        <html lang="en">

        <head>

            <meta charset="UTF-8">

            <meta name="viewport"
                  content="width=device-width, initial-scale=1.0">

            <title>Tenant | SisaRasa</title>

            <style>

                * {
                    box-sizing: border-box;
                }

                body {
                    margin: 0;
                    min-height: 100vh;

                    display: grid;
                    place-items: center;

                    background: #f3f9e5;

                    font-family: Arial, sans-serif;
                    color: #12513c;
                }

                .card {
                    width: min(520px, 90vw);

                    padding: 40px;

                    background: white;

                    border-radius: 25px;

                    text-align: center;

                    box-shadow: 0 8px 0 #dce7d0;
                }

                img {
                    width: 150px;
                    height: 180px;

                    object-fit: contain;
                }

                p {
                    color: #71816d;
                    line-height: 1.7;
                }

                button {
                    width: 100%;
                    padding: 14px;

                    background: #12513c;
                    color: white;

                    border: none;
                    border-radius: 12px;

                    cursor: pointer;
                }

            </style>

        </head>

        <body>

            <main class="card">

                <img src="/assets/logo.svg"
                     alt="SisaRasa">

                <h1>Welcome, ${safeName}!</h1>

                <p>
                    You have successfully signed in
                    as a tenant.
                </p>

                <p>
                    Your tenant dashboard will be
                    connected here.
                </p>

                <button id="logout">
                    Logout
                </button>

            </main>

            <script>

                document.getElementById("logout")
                    .addEventListener("click", async () => {

                        const response = await fetch(
                            "/api/auth/logout",
                            { method: "POST" }
                        );

                        if (response.ok) {

                            window.location.replace(
                                "/login"
                            );

                        }

                    });

            </script>

        </body>

        </html>

    `);

}

/* =========================================
   MAIN AUTHENTICATION HANDLER
========================================= */

async function handleAuth(request, response) {

    const url = new URL(
        request.url,
        "http://localhost"
    );

    let pathname;

    try {

        pathname = path.posix.normalize(

            decodeURIComponent(url.pathname)
                .replace(/\\/g, "/")

        ).toLowerCase();

    } catch {

        json(response, 400, {
            message: "Invalid URL."
        });

        return true;

    }

    const session = getSession(request);

    try {

        /* AUTHENTICATION API */

        if (pathname.startsWith("/api/auth/")) {

            if (
                request.method === "POST" &&
                request.headers.origin &&
                request.headers.origin !==
                    "http://" + request.headers.host
            ) {

                json(response, 403, {

                    message: "Request not allowed."

                });

                return true;

            }

            if (
                pathname === "/api/auth/me" &&
                request.method === "GET"
            ) {

                json(

                    response,

                    session ? 200 : 401,

                    session

                        ? { user: session.user }

                        : { message: "Please sign in." }

                );

                return true;

            }

            if (request.method !== "POST") {

                json(response, 405, {

                    message: "Method not allowed."

                });

                return true;

            }

            if (pathname === "/api/auth/login") {

                await login(request, response);

                return true;

            }

            if (
                pathname ===
                "/api/auth/forgot-password"
            ) {

                await forgotPassword(
                    request,
                    response
                );

                return true;

            }

            if (
                pathname ===
                "/api/auth/reset-password"
            ) {

                await resetPassword(
                    request,
                    response
                );

                return true;

            }

            if (pathname === "/api/auth/logout") {

                logout(request, response);

                return true;

            }

            json(response, 404, {

                message: "Endpoint not found."

            });

            return true;

        }

        /* LOGIN PAGE */

        if (
            pathname === "/login" ||
            pathname === "/login.html" ||
            pathname === "/pages/login.html"
        ) {

            if (
                session &&
                !url.searchParams.has("reset")
            ) {

                redirect(

                    response,

                    session.user.role === "kasir"

                        ? "/dashboard"

                        : "/owner"

                );

                return true;

            }

            if (pathname !== "/pages/login.html") {

                redirect(

                    response,

                    "/pages/login.html" + url.search

                );

                return true;

            }

            return false;

        }

        /* PUBLIC ASSETS */

        if (

            pathname.startsWith("/assets/") ||

            pathname.startsWith("/css/") ||

            pathname.startsWith("/js/") ||

            pathname === "/favicon.ico"

        ) {

            return false;

        }

        /* USER MUST LOGIN FIRST */

        if (!session) {

            if (pathname.startsWith("/api/")) {

                json(response, 401, {

                    message: "Please sign in first."

                });

            } else {

                redirect(response, "/login");

            }

            return true;

        }

        /* LOGOUT CONFIRMATION PAGE */

        if (pathname === "/logout") {

            response.writeHead(200, {

                "Content-Type":
                    "text/html; charset=utf-8",

                "Cache-Control": "no-store"

            });

            response.end(`

                <!DOCTYPE html>

                <html>

                <body style="
                    background:#f3f9e5;
                    font-family:Arial;
                    text-align:center;
                    padding:80px;
                    color:#12513c;
                ">

                    <h2>Are you sure you want to logout?</h2>

                    <button id="confirm"
                            style="
                                background:#12513c;
                                color:white;
                                padding:14px 35px;
                                border:none;
                                border-radius:10px;
                                cursor:pointer;
                            ">

                        Logout

                    </button>

                    <script>

                        document.getElementById("confirm")
                            .onclick = async () => {

                                const response = await fetch(
                                    "/api/auth/logout",
                                    { method: "POST" }
                                );

                                if (response.ok) {

                                    location.replace("/login");

                                }

                            };

                    </script>

                </body>

                </html>

            `);

            return true;

        }

        /* TENANT OWNER PAGE */

        if (
            pathname === "/owner" ||
            pathname === "/owner/"
        ) {

            if (session.user.role !== "tenant") {

                redirect(response, "/dashboard");

                return true;

            }

            showOwnerPage(
                response,
                session.user
            );

            return true;

        }

        /* TENANT CANNOT ACCESS CASHIER AREA */

        if (session.user.role !== "kasir") {

            if (pathname.startsWith("/api/")) {

                json(response, 403, {

                    message: "Access denied."

                });

            } else {

                redirect(response, "/owner");

            }

            return true;

        }

        /* CASHIER ROUTES CONTINUE TO OLD SERVER */

        return false;

    } catch (error) {

        console.error(error);

        json(

            response,

            error.status || 500,

            {

                message: error.status

                    ? error.message

                    : "Internal server error."

            }

        );

        return true;

    }

}

module.exports = handleAuth;