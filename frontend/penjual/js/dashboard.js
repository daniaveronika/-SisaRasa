"use strict";
const statsElement = document.getElementById("stats");
const chartElement = document.getElementById("salesChart");
const recentElement = document.getElementById("recentProduction");
const predictForm = document.getElementById("predictForm");

function renderSalesChart(items) {
  if (!items.length) {
    chartElement.innerHTML = '<div class="empty">Belum ada transaksi kasir untuk tenant ini.</div>';
    return;
  }
  const max = Math.max(1, ...items.map(item => item.revenue));
  chartElement.innerHTML = `
    <div class="chart-bars">${items.map(item => `
      <div class="chart-column" title="${escapeHTML(item.date)}: ${money(item.revenue)}">
        <span class="chart-value">${money(item.revenue)}</span>
        <div class="chart-track"><div class="chart-bar" style="height:${Math.max(5, item.revenue / max * 100)}%"></div></div>
        <small>${escapeHTML(item.date.slice(5))}</small>
      </div>`).join("")}
    </div>
    <div class="chart-legend"><span><i></i> Pendapatan harian</span><b>${items.reduce((sum, item) => sum + item.sold, 0)} produk terjual</b></div>`;
}

async function loadDashboard() {
  const data = await api("/api/penjual/dashboard");
  const summary = data.summary;
  const cards = [
    ["Total Produk", summary.totalProducts, "▣", "Produk terdaftar"],
    ["Total Pendapatan", money(summary.revenue), "Rp", "Akumulasi transaksi kasir"],
    ["Total Terjual", summary.totalSold, "↗", "Unit tercatat terjual"],
    ["Total Sisa Makanan", summary.remainingFood, "♻", "Dari catatan produksi"]
  ];
  statsElement.innerHTML = cards.map(([label, value, icon, note]) => `
    <article class="card stat-card"><div class="stat-top"><span>${escapeHTML(label)}</span><span class="stat-icon">${icon}</span></div>
    <strong>${value}</strong><small>${escapeHTML(note)}</small></article>`).join("");
  renderSalesChart(data.salesChart || []);
  recentElement.innerHTML = table(
    ["Tanggal", "Produk", "Diproduksi", "Terjual", "Tersisa"],
    (data.production || []).map(item => [
      formatDate(item.date), escapeHTML(item.product), item.produced, item.sold, item.leftover
    ])
  );
  await fillProducts("predictProduct");
  predictForm.elements.date.value = tomorrow();
}

predictForm.addEventListener("submit", async event => {
  event.preventDefault();
  const button = predictForm.querySelector('button[type="submit"]');
  const resultBox = document.getElementById("recommendation");
  const values = Object.fromEntries(new FormData(predictForm));
  values.productId = Number(values.productId);
  values.produced = Number(values.produced);
  values.sold = Number(values.sold);
  values.holiday = predictForm.elements.holiday.checked;
  if (values.sold > values.produced) {
    resultBox.innerHTML = '<p class="error">Jumlah terjual tidak boleh melebihi jumlah produksi.</p>';
    return;
  }
  button.disabled = true;
  button.textContent = "Menghitung…";
  try {
    const result = await api("/api/penjual/prediksi", {
      method: "POST", body: JSON.stringify(values)
    });
    resultBox.innerHTML = `
      <div class="recommendation-result">
        <span class="result-label">REKOMENDASI PRODUKSI BERIKUTNYA</span>
        <strong>${result.recommended_production} <small>porsi</small></strong>
        <div class="result-metrics">
          <span>Prediksi sisa <b>${result.predicted_leftover} porsi</b></span>
          <span>Produksi saat ini <b>${result.current_production} porsi</b></span>
          <span>Potensi pengurangan <b>${result.potential_waste_reduction} porsi</b></span>
        </div>
        <p>${escapeHTML(result.notice || "")}</p>
        <small>Faktor: ${escapeHTML((result.factors || []).join(", "))}</small>
      </div>`;
  } catch (error) {
    resultBox.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
  } finally {
    button.disabled = false;
    button.textContent = "✳ Hitung rekomendasi";
  }
});
loadDashboard().catch(error => {
  statsElement.innerHTML = `<div class="empty">${escapeHTML(error.message)}</div>`;
});
