"use strict";
const flashForm = document.getElementById("flashForm");
const flashTable = document.getElementById("flashTable");
async function loadFlashSales() {
  const sales = await api("/api/penjual/flash-sale");
  flashTable.innerHTML = table(
    ["Produk", "Harga Normal", "Harga Promo", "Stok Promo", "Best Before", "Status", "Aksi"],
    sales.map(item => [
      escapeHTML(item.product), money(item.normalPrice), money(item.discountPrice),
      `${item.remaining} / ${item.stock}`, formatDate(item.bestBefore),
      `<span class="status-pill ${item.active ? "available" : "unavailable"}">${item.active ? "Aktif" : "Nonaktif"}</span>`,
      `<button class="btn secondary btn-small" data-toggle="${escapeHTML(item.id)}" data-active="${!item.active}">${item.active ? "Nonaktifkan" : "Aktifkan"}</button>`
    ])
  );
}
(async () => {
  await fillProducts("flashProduct");
  await loadFlashSales();
})().catch(error => {
  flashTable.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
});
flashForm.addEventListener("submit", async event => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(flashForm));
  values.productId = Number(values.productId);
  values.stock = Number(values.stock);
  values.discountPrice = Number(values.discountPrice);
  values.active = flashForm.elements.active.checked;
  const message = document.getElementById("flashMessage");
  try {
    await api("/api/penjual/flash-sale", { method: "POST", body: JSON.stringify(values) });
    message.textContent = "Flash sale berhasil dibuat.";
    message.className = "form-message success-message";
    flashForm.reset();
    flashForm.elements.active.checked = true;
    await loadFlashSales();
  } catch (error) {
    message.textContent = error.message;
    message.className = "form-message error";
  }
});
flashTable.addEventListener("click", async event => {
  const button = event.target.closest("[data-toggle]");
  if (!button) return;
  button.disabled = true;
  try {
    await api(`/api/penjual/flash-sale/${button.dataset.toggle}`, {
      method: "PATCH", body: JSON.stringify({ active: button.dataset.active === "true" })
    });
    await loadFlashSales();
  } catch (error) { alert(error.message); }
});
