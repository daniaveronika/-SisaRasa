"use strict";
const productionForm = document.getElementById("productionForm");
const productionTable = document.getElementById("productionTable");
async function loadProduction() {
  const records = await api("/api/penjual/produksi");
  productionTable.innerHTML = table(
    ["Tanggal", "Produk", "Diproduksi", "Terjual", "Tersisa", "Cuaca", "Hari Libur"],
    records.map(item => [
      formatDate(item.date), escapeHTML(item.product), item.produced, item.sold,
      item.leftover, escapeHTML(item.weather), item.holiday ? "Ya" : "Tidak"
    ])
  );
}
(async () => {
  await fillProducts("productionProduct");
  productionForm.elements.date.value = today();
  await loadProduction();
})().catch(error => {
  productionTable.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
});
productionForm.addEventListener("submit", async event => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(productionForm));
  ["productId", "produced", "sold", "leftover"].forEach(key => values[key] = Number(values[key]));
  values.holiday = productionForm.elements.holiday.checked;
  const message = document.getElementById("productionMessage");
  if (values.sold + values.leftover > values.produced) {
    message.textContent = "Jumlah terjual dan tersisa tidak boleh melebihi jumlah produksi.";
    message.className = "form-message error";
    return;
  }
  try {
    await api("/api/penjual/produksi", { method: "POST", body: JSON.stringify(values) });
    message.textContent = "Data produksi berhasil disimpan.";
    message.className = "form-message success-message";
    productionForm.reset();
    productionForm.elements.date.value = today();
    await loadProduction();
  } catch (error) {
    message.textContent = error.message;
    message.className = "form-message error";
  }
});
