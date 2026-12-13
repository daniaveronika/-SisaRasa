"""Prediksi kebutuhan produksi berbasis riwayat transaksi kasir per produk."""
from collections import defaultdict
from datetime import date, timedelta
import math
import numpy as np
from sklearn.ensemble import RandomForestRegressor


def forecast_sales(history: list[dict], target_date: date) -> tuple[int, str, dict]:
    """Forecast unit terjual esok hari. Random Forest dipakai jika histori cukup.

    Histori bersumber dari transaksi kasir tenant terkait, bukan data sintetis.
    Jika histori kurang dari 8 hari kalender, gunakan weighted moving average
    dan nyatakan metode fallback secara eksplisit.
    """
    daily = defaultdict(int)
    for row in history:
        try:
            day = date.fromisoformat(str(row["date"])[:10])
            qty = max(0, int(row.get("quantity", 0)))
            daily[day] += qty
        except (KeyError, TypeError, ValueError):
            continue

    if not daily:
        return 0, "no_history", {"history_days": 0}

    first, last = min(daily), max(daily)
    values = []
    cursor = first
    while cursor <= last:
        values.append(daily.get(cursor, 0))
        cursor += timedelta(days=1)

    # Train on actual consecutive observations using the previous 3 days,
    # weekday, and 7-day rolling mean to predict the following day.
    if len(values) >= 8:
        features, targets = [], []
        for idx in range(3, len(values)):
            day = first + timedelta(days=idx)
            lag = values[idx-3:idx]
            features.append([*lag, day.weekday(), float(np.mean(values[max(0, idx-7):idx]))])
            targets.append(values[idx])
        model = RandomForestRegressor(n_estimators=160, max_depth=6,
                                      min_samples_leaf=1, random_state=42)
        model.fit(np.asarray(features), np.asarray(targets))
        next_lags = values[-3:]
        recent_mean = float(np.mean(values[-7:]))
        prediction = float(model.predict([[*next_lags, target_date.weekday(), recent_mean]])[0])
        return max(0, int(round(prediction))), "random_forest_history", {"history_days": len(values), "training_rows": len(targets)}

    recent = values[-7:]
    weights = list(range(1, len(recent) + 1))
    prediction = sum(v*w for v, w in zip(recent, weights)) / sum(weights)
    return max(0, int(round(prediction))), "weighted_average_fallback", {"history_days": len(values)}


def predict_production(history: list[dict], target_date: date, current_produced: int) -> dict:
    forecast, method, details = forecast_sales(history, target_date)
    # Small 5% service buffer; no production is recommended without sales history.
    recommended = int(math.ceil(forecast * 1.05)) if forecast else 0
    predicted_leftover = max(0, current_produced - forecast)
    return {
        "forecast_sales": forecast,
        "recommended_production": recommended,
        "predicted_leftover": predicted_leftover,
        "current_production": current_produced,
        "potential_waste_reduction": max(0, current_produced - recommended),
        "forecast_method": method,
        "history": details,
    }
