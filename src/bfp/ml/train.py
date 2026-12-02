"""Train, validate and package the empty-label classifier.

    uv run --group ml python -m bfp.ml.train [--data exports/label_episodes.csv] [--out ml/artifacts]

Steps: load and validate data, build features with the shared contract, evaluate (grouped CV, out of time),
check quality gates, fit on all data, write model.joblib, metadata.json and reference distributions for
drift monitoring, and model.json for scoring in the browser (bfp.ml.export). Exits with code 1 if a
quality gate fails, so CI blocks a bad model.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from bfp.ml import features as F
from bfp.ml.export import to_json


@dataclass
class Config:
    seed: int = 0
    max_depth: int = 3
    learning_rate: float = 0.05
    max_iter: int = 300
    folds: int = 5
    time_split: str = "2026-11-27"          # labels starting on or after this date form the out-of-time test set
    gates: dict = field(default_factory=lambda: {"cv_roc_auc_min": 0.85, "cv_brier_max": 0.16})


def make_model(cfg: Config) -> Pipeline:
    pre = ColumnTransformer([
        ("num", "passthrough", F.NUMERIC),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), F.CATEGORICAL),
    ])
    clf = HistGradientBoostingClassifier(max_depth=cfg.max_depth, learning_rate=cfg.learning_rate,
                                         max_iter=cfg.max_iter, random_state=cfg.seed)
    return Pipeline([("features", pre), ("model", clf)])


def validate(pages: pd.DataFrame, y: pd.Series) -> list[str]:
    """Data checks that must pass before training."""
    problems = []
    if len(pages) < 300:
        problems.append(f"too few rows: {len(pages)}")
    if pages.price.isna().any() or (pages.price <= 0).any():
        problems.append("missing or non-positive prices")
    if not set(y.unique()) <= {0, 1}:
        problems.append("target is not binary")
    if not 0.1 < y.mean() < 0.9:
        problems.append(f"target rate out of range: {y.mean():.2f}")
    return problems


def metrics(y, p, threshold=0.5) -> dict:
    return {"roc_auc": round(float(roc_auc_score(y, p)), 4), "pr_auc": round(float(average_precision_score(y, p)), 4),
            "brier": round(float(brier_score_loss(y, p)), 4), "f1": round(float(f1_score(y, p >= threshold)), 4),
            "accuracy": round(float(((p >= threshold) == y).mean()), 4), "n": int(len(y)), "positive_rate": round(float(np.mean(y)), 4)}


def reference_profile(X: pd.DataFrame) -> dict:
    """Bins and shares of each feature on the training data, for drift checks at serving time."""
    prof = {}
    for c in F.NUMERIC:
        v = X[c].to_numpy()
        u = np.unique(v)
        if len(u) <= 10:   # few distinct values (binary flags, round percentages): one bin per value
            inner = (u[:-1] + u[1:]) / 2
        else:              # deciles
            inner = np.unique(np.quantile(v, np.linspace(0, 1, 11)))[1:-1]
        counts, _ = np.histogram(v, bins=np.r_[-np.inf, inner, np.inf])
        prof[c] = {"edges": inner.tolist(), "shares": (counts / counts.sum()).round(6).tolist()}
    for c in F.CATEGORICAL:
        prof[c] = {"shares": X[c].value_counts(normalize=True).round(6).to_dict()}
    return prof


def git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:  # noqa: BLE001 - not a git checkout
        return "unknown"


def train(data: Path, out: Path, cfg: Config) -> dict:
    pages, y, groups, start = F.from_episodes(data)
    problems = validate(pages, y)
    if problems:
        raise SystemExit("data validation failed: " + "; ".join(problems))
    X = F.build(pages)
    keep = F.has_label(X)
    X, y, groups, start = X[keep], y[keep].to_numpy(), groups[keep], start[keep]

    # grouped cross-validation: no product in both train and test
    oof = np.zeros(len(X))
    for tr, te in GroupKFold(n_splits=cfg.folds).split(X, y, groups):
        oof[te] = make_model(cfg).fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
    grid = np.linspace(0.2, 0.8, 61)
    threshold = float(grid[np.argmax([f1_score(y, oof >= t) for t in grid])])
    cv = metrics(y, oof, threshold)

    # out of time: train on earlier labels, test on the last days
    cut = pd.Timestamp(cfg.time_split)
    early, late = (start < cut).to_numpy(), (start >= cut).to_numpy()
    m = make_model(cfg).fit(X[early], y[early])
    oot = metrics(y[late], m.predict_proba(X[late])[:, 1], threshold)

    gates = {"cv_roc_auc": cv["roc_auc"] >= cfg.gates["cv_roc_auc_min"], "cv_brier": cv["brier"] <= cfg.gates["cv_brier_max"]}

    model = make_model(cfg).fit(X, y)
    data_sha = hashlib.sha256(Path(data).read_bytes()).hexdigest()
    version = f"{datetime.now(UTC):%Y%m%d}-{data_sha[:8]}"
    meta = {
        "version": version, "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "git_sha": git_sha(),
        "data": {"path": str(data), "sha256": data_sha, "rows": int(len(X)), "positive_rate": round(float(y.mean()), 4),
                 "start_dates": [str(start.min().date()), str(start.max().date())]},
        "features": {"numeric": F.NUMERIC, "categorical": F.CATEGORICAL, "known_shops": sorted(X.shop.unique()),
                     "known_categories": sorted(X.category.unique())},
        "target": "label gives no real saving: real discount <= 0.5% against the lowest in-stock price of the previous 30 days",
        "threshold": round(threshold, 3), "config": asdict(cfg),
        "metrics": {"cv_grouped_by_product": cv, "out_of_time": oot, "out_of_time_split": cfg.time_split},
        "quality_gates": {"passed": all(gates.values()), **gates},
        "reference_profile": reference_profile(X),
        "library_versions": {"scikit-learn": sklearn.__version__, "pandas": pd.__version__, "numpy": np.__version__},
    }
    out.mkdir(parents=True, exist_ok=True)
    if meta["quality_gates"]["passed"]:
        joblib.dump(model, out / "model.joblib")
        (out / "metadata.json").write_text(json.dumps(meta, indent=1))
        (out / "model.json").write_text(json.dumps(to_json(model, meta), separators=(",", ":")) + "\n")
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="exports/label_episodes.csv", type=Path)
    ap.add_argument("--out", default="ml/artifacts", type=Path)
    args = ap.parse_args(argv)
    meta = train(args.data, args.out, Config())
    print(json.dumps({k: meta[k] for k in ("version", "threshold", "metrics", "quality_gates")}, indent=1))
    if not meta["quality_gates"]["passed"]:
        print("quality gate failed: model not written", file=sys.stderr)
        sys.exit(1)
    print(f"-> {args.out}/model.joblib, {args.out}/metadata.json, {args.out}/model.json")


if __name__ == "__main__":
    main()
