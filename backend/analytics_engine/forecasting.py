"""
Weekly complaint forecasting per ward × category.

Target: complaints in the next 7, 14 or 30 days (one model per horizon – the "direct" strategy).
Features (all known at forecast time, nothing from the future):
    lag_1, lag_2, lag_4             complaints 1, 2 and 4 weeks ago
    mean_4, mean_8, mean_13         rolling means over the last 4, 8 and 13 weeks
    week_sin, week_cos, monsoon     season (week of year on a circle; June–October flag)
    rain_1, rain_4                  rainfall (mm) last week and over the last 4 weeks
    ward_density, ward_level        ward population density; the ward's average weekly count so far
    category                        one-hot
Baselines: naive (same as last week) and the 4-week rolling mean. A same-week-last-year baseline needs more
than one year of data, which the demo does not have, so it is left out.
Evaluation: chronological split – train on the earlier weeks, test on the last `test_weeks` weeks.
"""

from datetime import timedelta
from math import cos, pi, sin

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

HORIZONS = {7: 1, 14: 2, 30: 30 / 7}  # days → weeks of target
FEATURES = ["lag_1", "lag_2", "lag_4", "mean_4", "mean_8", "mean_13", "week_sin", "week_cos", "monsoon",
            "rain_1", "rain_4", "ward_density", "ward_level"]


def boosting_model():
    """XGBoost when installed (Docker image); otherwise scikit-learn's gradient boosting (same idea)."""
    try:
        from xgboost import XGBRegressor

        return "XGBoost", XGBRegressor(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                                       colsample_bytree=0.8, objective="count:poisson", n_jobs=2, random_state=7)
    except ImportError:
        return "Gradient boosting", HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.05,
                                                                  max_depth=4, random_state=7)


def weekly_panel(complaints, wards, categories, rain_by_day, end, weeks=52):
    """One row per ward × category × week. complaints: dicts with created_at (datetime), ward, category.
    wards: {number: density}. rain_by_day: {date: mm}. Weeks end at `end`."""
    start = end - timedelta(weeks=weeks)
    counts = np.zeros((len(wards), len(categories), weeks))
    w_index = {w: i for i, w in enumerate(sorted(wards))}
    c_index = {c: i for i, c in enumerate(categories)}
    for c in complaints:
        k = int((c["created_at"] - start).total_seconds() // (7 * 86400))
        if 0 <= k < weeks and c["ward"] in w_index and c["category"] in c_index:
            counts[w_index[c["ward"]], c_index[c["category"]], k] += 1
    week_starts = [start + timedelta(weeks=k) for k in range(weeks)]
    rain = [sum(rain_by_day.get((ws + timedelta(days=d)).date(), 0) or 0 for d in range(7)) for ws in week_starts]
    rows = []
    for w, wi in w_index.items():
        for cat, ci in c_index.items():
            for k, ws in enumerate(week_starts):
                rows.append({"ward": w, "category": cat, "week": k, "week_start": ws, "count": counts[wi, ci, k],
                             "rain": rain[k], "ward_density": wards[w]})
    return pd.DataFrame(rows)


def add_features(df):
    df = df.sort_values(["ward", "category", "week"]).copy()
    g = df.groupby(["ward", "category"])["count"]
    for lag in (1, 2, 4):
        df[f"lag_{lag}"] = g.shift(lag)
    for n in (4, 8, 13):
        df[f"mean_{n}"] = g.transform(lambda s, n=n: s.shift(1).rolling(n, min_periods=1).mean())
    woy = df["week_start"].map(lambda d: d.isocalendar()[1])
    df["week_sin"] = woy.map(lambda x: sin(2 * pi * x / 52))
    df["week_cos"] = woy.map(lambda x: cos(2 * pi * x / 52))
    df["monsoon"] = df["week_start"].map(lambda d: int(6 <= d.month <= 10))
    rain_week = df.groupby("week")["rain"].first()
    df["rain_1"] = df["week"].map(rain_week.shift(1))
    df["rain_4"] = df["week"].map(rain_week.shift(1).rolling(4, min_periods=1).sum())
    df["ward_level"] = df.groupby("ward")["count"].transform(lambda s: s.shift(1).expanding().mean())
    # targets: complaints in the next 1, 2 and ~4.3 weeks
    nxt = g.shift(-1)
    df["y_7"] = nxt
    df["y_14"] = nxt + g.shift(-2)
    df["y_30"] = sum(g.shift(-k) for k in range(1, 5)) * (30 / 28)
    return df


def design(df, categories):
    X = df[FEATURES].fillna(0).copy()
    for c in categories:
        X[f"cat_{c}"] = (df["category"] == c).astype(int)
    return X


def evaluate(df, categories, test_weeks=13, horizon=7):
    """Train on early weeks, test on the last `test_weeks` (chronological). Returns metrics and the models."""
    target = f"y_{horizon}"
    usable = df[df[target].notna() & (df["week"] >= 4)]
    cut = usable["week"].max() - test_weeks + 1
    train, test = usable[usable["week"] < cut], usable[usable["week"] >= cut]
    scale = HORIZONS[horizon]
    y = test[target].to_numpy()
    preds = {
        ("Naive (last week)", "Baseline"): test["lag_1"].fillna(0).to_numpy() * scale,
        ("Rolling mean (4 wk)", "Baseline"): test["mean_4"].fillna(0).to_numpy() * scale,
    }
    boost_name, boost = boosting_model()
    models = {
        ("Random Forest", "ML"): RandomForestRegressor(n_estimators=300, min_samples_leaf=5, n_jobs=2, random_state=7),
        (boost_name, "ML"): boost,
    }
    for key, m in models.items():
        m.fit(design(train, categories), train[target])
        preds[key] = np.clip(m.predict(design(test, categories)), 0, None)
    rows = [{"model": name, "type": kind, "mae": round(float(mean_absolute_error(y, p)), 3),
             "rmse": round(float(np.sqrt(mean_squared_error(y, p))), 3)} for (name, kind), p in preds.items()]
    best = min(rows, key=lambda r: r["mae"])
    best["selected"] = True
    split = {"trainWeeks": int(train["week"].nunique()), "testWeeks": int(test["week"].nunique()),
             "trainFrom": train["week_start"].min(), "trainTo": train["week_start"].max() + timedelta(days=6),
             "testFrom": test["week_start"].min(), "testTo": test["week_start"].max() + timedelta(days=6),
             "rows": {"train": len(train), "test": len(test)}}
    return rows, split, best, models


def fit_final(df, categories, model_name, horizon):
    """Refit the chosen model on every usable week, for the live forecast."""
    target = f"y_{horizon}"
    usable = df[df[target].notna() & (df["week"] >= 4)]
    if model_name == "Random Forest":
        model = RandomForestRegressor(n_estimators=300, min_samples_leaf=5, n_jobs=2, random_state=7)
    else:
        model = boosting_model()[1]
    model.fit(design(usable, categories), usable[target])
    return model


def latest_features(df, categories):
    """Feature rows for 'next week', built from the last observed week."""
    last = df["week"].max()
    rows = df[df["week"] == last].copy()
    g = df.sort_values("week").groupby(["ward", "category"])["count"]
    hist = g.apply(list)
    feats = []
    for _, r in rows.iterrows():
        s = hist[(r["ward"], r["category"])]
        feats.append({
            "ward": r["ward"], "category": r["category"], "lag_1": s[-1], "lag_2": s[-2], "lag_4": s[-4],
            "mean_4": np.mean(s[-4:]), "mean_8": np.mean(s[-8:]), "mean_13": np.mean(s[-13:]),
            "week_start": r["week_start"] + timedelta(weeks=1), "ward_density": r["ward_density"],
            "rain_1": r["rain"], "rain_4": df[df["week"] > last - 4].groupby("week")["rain"].first().sum(),
            "ward_level": df[df["ward"] == r["ward"]]["count"].mean(),
        })
    out = pd.DataFrame(feats)
    woy = out["week_start"].map(lambda d: d.isocalendar()[1])
    out["week_sin"] = woy.map(lambda x: sin(2 * pi * x / 52))
    out["week_cos"] = woy.map(lambda x: cos(2 * pi * x / 52))
    out["monsoon"] = out["week_start"].map(lambda d: int(6 <= d.month <= 10))
    return out, hist


def risk_level(predicted, usual):
    """Compare the forecast with the usual level (80th percentile of past weekly counts)."""
    ratio = predicted / max(0.5, usual)
    return "High" if ratio >= 1.05 else "Medium" if ratio >= 0.6 else "Low"


def baseline_prediction(name, latest, horizon):
    scale = HORIZONS[horizon]
    col = "lag_1" if name.startswith("Naive") else "mean_4"
    return latest[col].to_numpy() * scale


def forecast_payload(df, categories, ward_names, generated_at, test_weeks=13, forecast_categories=None):
    """Evaluate, pick the best model per horizon, forecast the coming 7/14/30 days.
    Returns (payload in the demo's forecasts.json shape, fitted models by horizon)."""
    forecast_categories = forecast_categories or categories
    evaluations, chosen, fitted = {}, {}, {}
    for h in HORIZONS:
        rows, split, best, _ = evaluate(df, categories, test_weeks, h)
        evaluations[h], chosen[h] = {"models": rows, "split": split}, best
    latest, hist = latest_features(df, categories)
    preds = {}
    for h, best in chosen.items():
        if best["type"] == "Baseline":
            preds[h] = baseline_prediction(best["model"], latest, h)
        else:
            fitted[h] = fit_final(df, categories, best["model"], h)
            preds[h] = np.clip(fitted[h].predict(design(latest, categories)), 0, None)
    for h in HORIZONS:
        latest[f"pred{h}"] = preds[h]

    weekly_total = df[df["category"].isin(forecast_categories)].groupby(["ward", "week"])["count"].sum()
    wards = []
    for ward, rows in latest.groupby("ward"):
        cats = {}
        for _, r in rows[rows["category"].isin(forecast_categories)].iterrows():
            series = list(hist[(ward, r["category"])])
            usual = float(np.percentile(series, 80))
            cats[r["category"]] = {
                "history": [int(x) for x in series[-26:]], "pred7": round(float(r["pred7"]), 1),
                "pred14": round(float(r["pred14"]), 1), "pred30": round(float(r["pred30"]), 1),
                "risk": risk_level(r["pred7"], usual), "baselineRolling": round(float(r["mean_4"]), 1),
                "baselineNaive": int(r["lag_1"]), "baselineSeasonal": None, "p80": round(usual, 1),
            }
        totals = weekly_total.loc[ward].to_numpy()
        four_week = np.convolve(totals, np.ones(4), "valid") * (30 / 28)
        shown = rows[rows["category"].isin(forecast_categories)]
        total7 = float(shown["pred7"].sum())
        total30 = float(shown["pred30"].sum())
        risk7 = risk_level(total7, float(np.percentile(totals, 80)))
        risk30 = risk_level(total30, float(np.percentile(four_week, 80)))
        weeks_seen = int((totals > 0).argmax()) if totals.any() else len(totals)
        coverage = len(totals) - weeks_seen
        wards.append({"ward": int(ward), "wardName": ward_names.get(ward, str(ward)), "overallRisk": risk7,
                      "risk7": risk7, "risk30": risk30, "total7": round(total7, 1), "total30": round(total30, 1),
                      "coverage": f"Full ({coverage} weeks)" if coverage >= 52 else f"{coverage} weeks of history",
                      "categories": cats})

    month = lambda d: d.strftime("%Y-%m")  # noqa: E731
    s7 = evaluations[7]["split"]
    payload = {
        "generatedAt": generated_at,
        "horizons": list(HORIZONS),
        "wards": wards,
        "models": evaluations[7]["models"],
        "split": {"train": f"{month(s7['trainFrom'])} → {month(s7['trainTo'])}",
                  "test": f"{month(s7['testFrom'])} → {month(s7['testTo'])}"},
        "modelByHorizon": {str(h): chosen[h]["model"] for h in HORIZONS},
        "evaluation": {str(h): {"models": e["models"], "testWeeks": e["split"]["testWeeks"],
                                "rows": e["split"]["rows"]} for h, e in evaluations.items()},
    }
    return payload, fitted
