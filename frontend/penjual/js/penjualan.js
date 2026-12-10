"use strict";
async function loadSales() {
  const query = new URLSearchParams();
  const from = document.getElementById("from").value;
  const to = document.getElementById("to").value;
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  const sales = await api(`/api/penjual/penjualan?${query}`);
  document.getElementById("salesCount").textContent = sales.length;
  document.getElementById("salesUnits").textContent = sales.reduce((sum, item) => sum + item.quantity, 0);
  document.getElementById("salesRevenue").textContent = money(sales.reduce((sum, item) => sum + item.total, 0));
  document.getElementById("salesTable").innerHTML = table(
    ["Waktu Transaksi", "ID Transaksi", "Produk", "Jumlah", "Harga Satuan", "Total Pendapatan"],
    sales.map(item => [
      new Date(item.date).toLocaleString("id-ID"), escapeHTML(item.transactionId),
      escapeHTML(item.product), item.quantity, money(item.price), `<b>${money(item.total)}</b>`
    ])
  );
}
document.getElementById("filter").addEventListener("click", () => {
  const from = document.getElementById("from").value;
  const to = document.getElementById("to").value;
  if (from && to && from > to) {
    document.getElementById("salesMessage").textContent = "Tanggal awal tidak boleh melewati tanggal akhir.";
    return;
  }
  loadSales().catch(error => document.getElementById("salesMessage").textContent = error.message);
});
document.getElementById("clearFilter").addEventListener("click", () => {
  document.getElementById("from").value = "";
  document.getElementById("to").value = "";
  loadSales().catch(error => alert(error.message));
});
loadSales().catch(error => {
  document.getElementById("salesTable").innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
});
