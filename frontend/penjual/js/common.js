"use strict";

window.escapeHTML = (value = "") =>
  String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[char]));

window.money = value => new Intl.NumberFormat("id-ID", {
  style: "currency",
  currency: "IDR",
  maximumFractionDigits: 0
}).format(Number(value) || 0);

window.formatDate = value => {
  if (!value) return "-";
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? escapeHTML(value)
    : date.toLocaleDateString("id-ID", {
        day: "2-digit",
        month: "short",
        year: "numeric"
      });
};

window.table = (headers, rows) => `
  <div class="table-wrap">
    <table>
      <thead>
        <tr>${headers.map(item => `<th>${escapeHTML(item)}</th>`).join("")}</tr>
      </thead>
      <tbody>
        ${rows.length
          ? rows.map(row => `
              <tr>${row.map(cell => `<td>${cell ?? "-"}</td>`).join("")}</tr>
            `).join("")
          : `<tr><td colspan="${headers.length}" class="empty">Belum ada data untuk ditampilkan.</td></tr>`
        }
      </tbody>
    </table>
  </div>
`;

window.today = () => {
  const date = new Date();
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
};

window.tomorrow = () => {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
};

window.fillProducts = async elementId => {
  const products = await api("/api/penjual/menu");
  const select = document.getElementById(elementId);

  if (select) {
    select.innerHTML = products.map(product => `
      <option value="${product.id}">
        ${escapeHTML(product.name)} — ${money(product.price)}
      </option>
    `).join("");

    if (!products.length) {
      select.innerHTML = '<option value="">Belum ada produk</option>';
    }
  }

  return products;
};

/* =========================================
   TENANT PROFILE
========================================= */

function getInitials(name) {
  const words = String(name || "Tenant")
    .trim()
    .split(/\s+/)
    .filter(Boolean);

  if (words.length === 1) {
    return words[0].slice(0, 2).toUpperCase();
  }

  return (words[0][0] + words[1][0]).toUpperCase();
}

async function loadTenantProfile() {
  try {
    const response = await api("/api/penjual/me");

    // Endpoint project mengembalikan objek user.
    const user = response.user || response;

    const tenantName =
      user.tenantName ||
      user.name ||
      user.username ||
      "Tenant";

    const initials = getInitials(tenantName);

    const headerName = document.getElementById("headerTenantName");
    const sidebarName = document.getElementById("sidebarTenantName");
    const headerAvatar = document.getElementById("headerAvatar");
    const sidebarAvatar = document.getElementById("sidebarAvatar");

    if (headerName) headerName.textContent = tenantName;
    if (sidebarName) sidebarName.textContent = tenantName;
    if (headerAvatar) headerAvatar.textContent = initials;
    if (sidebarAvatar) sidebarAvatar.textContent = initials;

  } catch (error) {
    console.error("Gagal memuat profil tenant:", error);
  }
}

loadTenantProfile();

/* =========================================
   LOGOUT
========================================= */

const logoutButton = document.getElementById("logout");

logoutButton?.addEventListener("click", async () => {
  logoutButton.disabled = true;

  try {
    await api("/api/penjual/logout", {
      method: "POST"
    });
  } catch (error) {
    console.error("Logout error:", error);
  } finally {
    window.location.replace("../index.html");
  }
});

/* =========================================
   ACTIVE NAVIGATION
========================================= */

const currentPage = location.pathname
  .split("/")
  .pop()
  .replace(".html", "");

document.querySelectorAll(".nav a[data-page]").forEach(link => {
  if (link.dataset.page === currentPage) {
    link.classList.add("active");
    link.setAttribute("aria-current", "page");
  }
});

/* =========================================
   GLOBAL SEARCH
========================================= */

const globalSearch = document.getElementById("globalSearch");

globalSearch?.addEventListener("input", event => {
  const query = event.target.value.trim().toLowerCase();

  // Halaman menu memakai pencarian produk yang sudah tersedia.
  const productSearch = document.getElementById("productSearch");

  if (productSearch) {
    productSearch.value = event.target.value;
    productSearch.dispatchEvent(new Event("input", { bubbles: true }));
    return;
  }

  // Filter baris tabel pada halaman lain.
  document.querySelectorAll(
    "#productionTable tbody tr, #salesTable tbody tr, #flashTable tbody tr, #recentProduction tbody tr"
  ).forEach(row => {
    row.hidden = !row.textContent.toLowerCase().includes(query);
  });

  // Filter kartu atau elemen daftar jika halaman menampilkannya.
  document.querySelectorAll(
    ".product-card, .voucher-card, .featured-card"
  ).forEach(card => {
    card.hidden = !card.textContent.toLowerCase().includes(query);
  });
});