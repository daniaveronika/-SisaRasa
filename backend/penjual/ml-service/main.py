"""REST API prediksi produksi dari riwayat transaksi kasir SisaRasa."""
from datetime import date
from typing import List
from fastapi import FastAPI
from pydantic import BaseModel, Field, model_validator
from model import predict_production

app = FastAPI(title="SisaRasa Production Prediction API", version="2.0.0")

class HistoryRow(BaseModel):
    date: date
    quantity: int = Field(ge=0)

class PredictionInput(BaseModel):
    productId: int = Field(gt=0)
    category: str = "Makanan Berat"
    date: date
    holiday: bool = False
    weather: str = "Cerah"
    produced: int = Field(ge=0)
    sold: int = Field(ge=0)
    history: List[HistoryRow] = []

    @model_validator(mode="after")
    def validate_sales(self):
        if self.sold > self.produced:
            raise ValueError("Jumlah terjual tidak boleh melebihi jumlah produksi.")
        return self

@app.get("/health")
def health():
    return {"status": "ok", "model": "RandomForestRegressor + weighted-average fallback", "data_source": "cashier_transactions"}

@app.post("/predict")
def predict(payload: PredictionInput):
    result = predict_production(
        [item.model_dump() for item in payload.history],
        payload.date,
        payload.produced,
    )
    if not payload.history:
        notice = "Belum ada riwayat transaksi untuk produk ini. Rekomendasi nol sampai data penjualan tersedia; masukkan transaksi kasir terlebih dahulu."
    elif result["forecast_method"] == "weighted_average_fallback":
        notice = "Riwayat transaksi masih terbatas; prediksi memakai weighted moving average sampai tersedia minimal 8 hari kalender."
    else:
        notice = "Prediksi Random Forest dilatih langsung dari riwayat penjualan produk yang dibaca dari transaksi kasir."
    return {
        "product_id": payload.productId,
        **result,
        "model": "Random Forest Regression" if result["forecast_method"] == "random_forest_history" else "Weighted Moving Average",
        "dataset": "cashier_transaction_history",
        "notice": notice,
        "factors": ["Riwayat unit terjual per hari", "Pola tiga hari terakhir", "Hari dalam minggu", "Rata-rata penjualan tujuh hari"],
    }
