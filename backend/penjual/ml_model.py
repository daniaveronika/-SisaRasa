
"""
SisaRasa Analytics - Production Prediction Model.

Random Forest Regression:
- Histori penjualan harian.
- Lag penjualan 3 hari.
- Hari dalam minggu.
- Rata-rata penjualan 7 hari.

Fallback:
- Weighted Moving Average.

Tidak membuat data penjualan sintetis.
"""

from collections import defaultdict
from datetime import date, timedelta
import math


def _aggregate_history(history):
    daily = defaultdict(int)

    for row in history:
        try:
            raw_date = str(row["date"])[:10]
            day = date.fromisoformat(raw_date)

            quantity = max(
                0,
                int(row.get("quantity", 0))
            )

            daily[day] += quantity

        except (KeyError, TypeError, ValueError):
            continue

    return daily


def _weighted_average(values):
    recent = values[-7:]

    if not recent:
        return 0

    weights = list(range(1, len(recent) + 1))

    forecast = sum(
        value * weight
        for value, weight in zip(recent, weights)
    ) / sum(weights)

    return max(0, int(round(forecast)))


def forecast_sales(history, target_date):
    daily = _aggregate_history(history)

    if not daily:
        return 0, "no_history", {
            "history_days": 0,
            "training_rows": 0,
        }

    first_date = min(daily)
    last_date = max(daily)

    values = []
    cursor = first_date

    while cursor <= last_date:
        values.append(
            daily.get(cursor, 0)
        )
        cursor += timedelta(days=1)

    # Random Forest membutuhkan histori minimal
    # 8 hari kalender.
    if len(values) >= 8:

        try:
            from sklearn.ensemble import RandomForestRegressor

            features = []
            targets = []

            for index in range(3, len(values)):
                current_day = (
                    first_date + timedelta(days=index)
                )

                lag = values[index - 3:index]

                rolling_mean = (
                    sum(values[max(0, index - 7):index])
                    / len(values[max(0, index - 7):index])
                )

                features.append([
                    *lag,
                    current_day.weekday(),
                    rolling_mean,
                ])

                targets.append(values[index])

            model = RandomForestRegressor(
                n_estimators=160,
                max_depth=6,
                min_samples_leaf=1,
                random_state=42,
            )

            model.fit(features, targets)

            recent_lags = values[-3:]

            recent_mean = (
                sum(values[-7:]) / len(values[-7:])
            )

            prediction = model.predict([[
                *recent_lags,
                target_date.weekday(),
                recent_mean,
            ]])[0]

            return max(
                0,
                int(round(float(prediction)))
            ), "random_forest_history", {
                "history_days": len(values),
                "training_rows": len(targets),
            }

        except ImportError:
            pass

    prediction = _weighted_average(values)

    return prediction, "weighted_average_fallback", {
        "history_days": len(values),
        "training_rows": 0,
    }


def predict_production(history, target_date, current_produced):
    forecast, method, details = forecast_sales(
        history,
        target_date
    )

    recommended = (
        math.ceil(forecast * 1.05)
        if forecast > 0
        else 0
    )

    predicted_leftover = max(
        0,
        current_produced - forecast
    )

    if method == "no_history":
        notice = (
            "Belum ada histori penjualan. "
            "Prediksi belum dapat dilakukan."
        )

    elif method == "weighted_average_fallback":
        notice = (
            "Histori masih terbatas. "
            "Prediksi menggunakan Weighted Moving Average."
        )

    else:
        notice = (
            "Prediksi menggunakan Random Forest "
            "berdasarkan histori penjualan."
        )

    return {
        "forecast_sales": forecast,
        "recommended_production": recommended,
        "predicted_leftover": predicted_leftover,
        "current_production": current_produced,
        "potential_waste_reduction": max(
            0,
            current_produced - recommended
        ),
        "forecast_method": method,
        "history": details,
        "model": (
            "Random Forest Regression"
            if method == "random_forest_history"
            else "Weighted Moving Average"
            if method == "weighted_average_fallback"
            else "No History"
        ),
        "notice": notice,
        "factors": [
            "Riwayat unit terjual per hari",
            "Pola penjualan tiga hari terakhir",
            "Hari dalam minggu",
            "Rata-rata penjualan tujuh hari",
        ],
    }
