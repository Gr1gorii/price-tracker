"""Batch scoring and drift monitoring.

    uv run --group ml python -m bfp.ml.monitor new_labels.csv [--out ml/reports/latest]

Input: a label_episodes CSV (same columns as exports/label_episodes.csv). Output: predictions.csv and
drift.json. Drift is the population stability index (PSI) of each numeric feature against the
training profile stored in metadata.json, plus the share of rows from shops or categories the model
has not seen. When the true outcome is known (real_pct present), live metrics are added.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score

from bfp.ml import features as F
from bfp.ml.serve import load

PSI_WARN, PSI_ALERT = 0.1, 0.25


def psi(ref_shares, new_values, edges) -> float:
    counts, _ = np.histogram(new_values, bins=np.r_[-np.inf, edges, np.inf])
    new = counts / max(counts.sum(), 1)
    ref = np.asarray(ref_shares)
    eps = 1e-4
    return float(np.sum((new - ref) * np.log((new + eps) / (ref + eps))))


def drift(X: pd.DataFrame, profile: dict) -> dict:
    out = {}
    for c in F.NUMERIC:
        v = psi(profile[c]["shares"], X[c].to_numpy(), profile[c]["edges"])
        out[c] = {"psi": round(v, 4), "status": "alert" if v >= PSI_ALERT else "warn" if v >= PSI_WARN else "ok"}
    for c in F.CATEGORICAL:
        known = set(profile[c]["shares"])
        out[c] = {"unseen_share": round(float((~X[c].isin(known)).mean()), 4)}
    return out


def run(path: Path, out: Path) -> dict:
    model, meta = load()
    pages, y, _, start = F.from_episodes(path)
    X = F.build(pages)
    keep = F.has_label(X)
    X, y = X[keep], y[keep]
    p = model.predict_proba(X[F.FEATURES])[:, 1]
    report = {"model_version": meta["version"], "rows": int(len(X)),
              "dates": [str(start[keep].min().date()), str(start[keep].max().date())],
              "mean_probability": round(float(p.mean()), 4), "drift": drift(X, meta["reference_profile"])}
    if y.nunique() == 2:
        report["live_metrics"] = {"roc_auc": round(float(roc_auc_score(y, p)), 4), "brier": round(float(brier_score_loss(y, p)), 4),
                                  "observed_rate": round(float(y.mean()), 4)}
    alerts = [c for c, v in report["drift"].items() if v.get("status") == "alert"]
    report["action"] = ("retrain: " + ", ".join(alerts) + " drifted") if alerts else "no action"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"probability_empty": p.round(4), "decision": np.where(p >= meta["threshold"], "likely empty", "likely real")},
                 index=X.index).join(pages).to_csv(out / "predictions.csv", index=False)
    (out / "drift.json").write_text(json.dumps(report, indent=1))
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("data", type=Path)
    ap.add_argument("--out", default="ml/reports/latest", type=Path)
    args = ap.parse_args(argv)
    print(json.dumps(run(args.data, args.out), indent=1))


if __name__ == "__main__":
    main()
