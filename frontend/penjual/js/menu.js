"use strict";
const form = document.getElementById("productForm");
const tableElement = document.getElementById("productTable");
let productCache = [];

function resetProductForm() {
  form.reset();
  form.elements.id.value = "";
  form.elements.stock.value = 0;
  document.getElementById("formTitle").textContent = "Tambah Produk";
}
async function loadProducts() {
  productCache = await api("/api/penjual/menu");
  document.getElementById("productCount").textContent = `${productCache.length} produk`;
  renderProducts();
}
function renderProducts() {
  const query = document.getElementById("productSearch").value.toLowerCase();
  const category = document.getElementById("categoryFilter").value;
  const filtered = productCache.filter(product =>
    product.name.toLowerCase().includes(query) && (!category || product.category === category)
  );
  tableElement.innerHTML = table(["Produk", "Kategori", "Harga", "Stok", "Status", "Aksi"],
    filtered.map(product => [
      `<div class="product-cell">${product.image ? `<img src="${escapeHTML(product.image)}" alt="" onerror="this.style.display='none'">` : '<span class="product-placeholder">♧</span>'}<b>${escapeHTML(product.name)}</b></div>`,
      escapeHTML(product.category), money(product.price), product.stock,
      `<span class="status-pill ${product.available ? "available" : "unavailable"}">${product.available ? "Tersedia" : "Tidak tersedia"}</span>`,
      `<div class="actions"><button class="btn secondary btn-small" data-edit="${product.id}">Edit</button><button class="btn danger btn-small" data-delete="${product.id}">Hapus</button></div>`
    ])
  );
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(form));
  const id = values.id;
  delete values.id;
  values.price = Number(values.price);
  values.stock = Number(values.stock);
  values.available = values.available === "true";
  const message = document.getElementById("productMessage");
  try {
    await api(id ? `/api/penjual/menu/${id}` : "/api/penjual/menu", {
      method: id ? "PUT" : "POST", body: JSON.stringify(values)
    });
    message.textContent = "Produk berhasil disimpan.";
    message.className = "form-message success-message";
    resetProductForm();
    await loadProducts();
  } catch (error) {
    message.textContent = error.message;
    message.className = "form-message error";
  }
});
tableElement.addEventListener("click", async event => {
  const editId = event.target.dataset.edit;
  const deleteId = event.target.dataset.delete;
  if (editId) {
    const product = productCache.find(item => item.id === Number(editId));
    if (!product) return;
    Object.entries(product).forEach(([key, value]) => {
      if (form.elements[key]) form.elements[key].value = String(value);
    });
    document.getElementById("formTitle").textContent = "Edit Produk";
    form.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  if (deleteId && confirm("Yakin ingin menghapus produk ini?")) {
    try {
      await api(`/api/penjual/menu/${deleteId}`, { method: "DELETE" });
      await loadProducts();
    } catch (error) { alert(error.message); }
  }
});
document.getElementById("productSearch").addEventListener("input", renderProducts);
document.getElementById("categoryFilter").addEventListener("change", renderProducts);
document.getElementById("resetProduct").addEventListener("click", () => {
  setTimeout(resetProductForm, 0);
});
loadProducts().catch(error => {
  tableElement.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
});
