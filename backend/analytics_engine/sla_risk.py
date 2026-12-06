"""
Deadline-risk model: when a complaint arrives, how likely is it to be resolved after its due time?

Label: late = resolved after the due time, or still open and already overdue. Open complaints that are not yet
due are left out (their outcome is unknown).
Features known at submission: category, safety flag, deadline length, ward, source, hour, weekend, monsoon,
rain in the last 3 days, and the open backlog in the same department and ward at that moment.
Evaluation: chronological split (train on the older 80%, test on the newest 20%); ROC-AUC, PR-AUC, Brier.
Explanations: SHAP values from XGBoost (TreeSHAP) when available; otherwise occlusion (how much the
probability moves when one feature group is replaced by its typical value).
"""

from collections import defaultdict

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

NUMERIC = ["sla_hours", "safety", "hour", "weekend", "monsoon", "rain_3day", "dept_backlog", "ward_backlog"]
ONE_HOT = ["category", "ward", "source"]
LABELS = {
    "sla_hours": "Deadline length", "safety": "Safety category", "hour": "Time of day", "weekend": "Weekend",
    "monsoon": "Monsoon season", "rain_3day": "Rain in last 3 days", "dept_backlog": "Department backlog",
    "ward_backlog": "Ward backlog", "category": "Category", "ward": "Ward", "source": "Reported via",
}


def boosting():
    try:
        from xgboost import XGBClassifier

        return "XGBoost", XGBClassifier(n_estimators=250, max_depth=3, learning_rate=0.05, subsample=0.8,
                                        colsample_bytree=0.8, eval_metric="logloss", n_jobs=2, random_state=7)
    except ImportError:
        return "Gradient boosting", HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=3,
                                                                   random_state=7)


def backlogs(rows, now):
    """Open complaints in the same department / ward at the moment each complaint arrived."""
    created = np.array([r["created_at"].timestamp() for r in rows])
    ended = np.array([(r["resolved_at"] or now).timestamp() for r in rows])
    out = {"dept_backlog": np.zeros(len(rows)), "ward_backlog": np.zeros(len(rows))}
    for key, col in (("department", "dept_backlog"), ("ward", "ward_backlog")):
        groups = defaultdict(list)
        for i, r in enumerate(rows):
            groups[r[key]].append(i)
        for idx in groups.values():
            idx = np.array(idx)
            a, b = created[idx], ended[idx]
            for i in idx:
                out[col][i] = int(((a < created[i]) & (b > created[i])).sum())
    return out


def frame(rows, categories, now, backlog=None):
    """rows: dicts with created_at, due_at, resolved_at, is_overdue, status, category, department, ward,
    source, rain_3day. categories: {code: {sla_hours, safety}}. backlog: precomputed {column: values} (optional)."""
    rows = sorted(rows, key=lambda r: r["created_at"])
    df = pd.DataFrame(rows)
    for col, values in (backlog or backlogs(rows, now)).items():
        df[col] = values
    df["sla_hours"] = df["category"].map(lambda c: categories[c]["sla_hours"])
    df["safety"] = df["category"].map(lambda c: int(categories[c]["safety"]))
    local = pd.to_datetime(df["created_at"], utc=True).dt.tz_convert("Asia/Kolkata")
    df["hour"] = local.dt.hour
    df["weekend"] = (local.dt.dayofweek >= 5).astype(int)
    df["monsoon"] = local.dt.month.between(6, 10).astype(int)
    df["rain_3day"] = df["rain_3day"].fillna(0)
    late = [
        (r["resolved_at"] > r["due_at"]) if r["resolved_at"] else (True if r["is_overdue"] else None)
        for r in rows
    ]
    df["late"] = late
    return df


def design(df, columns=None):
    X = pd.get_dummies(df[NUMERIC + ONE_HOT].astype({"ward": str}), columns=ONE_HOT, dtype=float).fillna(0)
    return X.reindex(columns=columns, fill_value=0.0) if columns is not None else X


def evaluate(df, test_share=0.2):
    known = df[df["late"].notna()].reset_index(drop=True)
    y = known["late"].astype(int).to_numpy()
    n = int(len(known) * (1 - test_share))
    X = design(known)
    rate = known.iloc[:n].assign(y=y[:n]).groupby("category")["y"].mean()
    preds = {("Category late rate", "Baseline"): known.iloc[n:]["category"].map(rate).fillna(y[:n].mean()).to_numpy()}
    boost_name, boost = boosting()
    models = {
        ("Logistic regression", "ML"): make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=0.5)),
        ("Random Forest", "ML"): RandomForestClassifier(n_estimators=400, min_samples_leaf=10, n_jobs=2,
                                                        random_state=7),
        (boost_name, "ML"): boost,
    }
    for key, m in models.items():
        m.fit(X.iloc[:n], y[:n])
        preds[key] = m.predict_proba(X.iloc[n:])[:, 1]
    yt = y[n:]
    rows = [{"model": name, "type": kind, "rocAuc": round(float(roc_auc_score(yt, p)), 3),
             "prAuc": round(float(average_precision_score(yt, p)), 3),
             "brier": round(float(brier_score_loss(yt, p)), 3)} for (name, kind), p in preds.items()]
    best = max((r for r in rows if r["type"] == "ML"), key=lambda r: r["rocAuc"])
    best["selected"] = True
    split = {"train": n, "test": len(known) - n, "lateRateTrain": round(float(y[:n].mean()), 3),
             "lateRateTest": round(float(yt.mean()), 3),
             "trainUntil": str(known.iloc[n - 1]["created_at"])[:10], "testFrom": str(known.iloc[n]["created_at"])[:10]}
    return rows, split, best


def fit(df, model_name):
    known = df[df["late"].notna()]
    X, y = design(known), known["late"].astype(int).to_numpy()
    if model_name == "Logistic regression":
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=0.5))
    elif model_name == "Random Forest":
        model = RandomForestClassifier(n_estimators=400, min_samples_leaf=10, n_jobs=2, random_state=7)
    else:
        model = boosting()[1]
    model.fit(X, y)
    typical = X.median()  # reference values for occlusion explanations
    return {"model": model, "columns": list(X.columns), "typical": typical.to_dict(), "name": model_name}


def _group(column):
    for g in ONE_HOT:
        if column.startswith(g + "_"):
            return g
    return column


def explain(bundle, row_df, top=4):
    """Probability of being late and the feature groups that push it up or down most."""
    model, columns = bundle["model"], bundle["columns"]
    X = design(row_df, columns)
    p = float(model.predict_proba(X)[0, 1])
    contrib, method = defaultdict(float), "occlusion"
    try:
        import xgboost

        if isinstance(model, xgboost.XGBClassifier):
            values = model.get_booster().predict(xgboost.DMatrix(X), pred_contribs=True)[0][:-1]
            for col, v in zip(columns, values, strict=True):
                contrib[_group(col)] += float(v)
            method = "SHAP (TreeSHAP, log-odds)"
    except ImportError:
        pass
    if method == "occlusion":
        for group in {_group(c) for c in columns}:
            cols = [c for c in columns if _group(c) == group]
            changed = X.copy()
            for c in cols:
                changed[c] = bundle["typical"].get(c, 0.0)
            contrib[group] = p - float(model.predict_proba(changed)[0, 1])
    raw = row_df.iloc[0]
    reasons = []
    for group, v in sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:top]:
        if abs(v) < 1e-6:
            continue
        reasons.append({"feature": LABELS.get(group, group), "value": _show(group, raw[group]),
                        "effect": round(v, 3), "direction": "raises risk" if v > 0 else "lowers risk"})
    return p, reasons, method


def _show(group, value):
    if group in ("safety", "weekend", "monsoon"):
        return "yes" if value else "no"
    if group == "sla_hours":
        return f"{int(value)} h"
    if group == "rain_3day":
        return f"{round(float(value), 1)} mm"
    if group == "hour":
        return f"{int(value):02d}:00"
    if group == "ward":
        return f"Ward {value}"
    return str(int(value)) if isinstance(value, (int, float, np.integer, np.floating)) else str(value)


def level(p):
    return "High" if p >= 0.6 else "Medium" if p >= 0.35 else "Low"
