"""Export the trained classifier to JSON, so it can score without Python.

    uv run --group ml python -m bfp.ml.export                    # ml/artifacts/model.json
    uv run --group ml python -m bfp.ml.export --out build/model.json --parity build/parity.json

The pipeline is a pass-through of the numeric features, one-hot encoding of shop and category, and a
HistGradientBoostingClassifier. The export is therefore small and exact: the category lists, the
baseline log-odds and every tree as flat arrays. `predict` evaluates the JSON in plain Python;
ml/space/scorer.js does the same in the browser, and CI checks that both reproduce the model's
probabilities (`--parity` writes the pages and the expected probabilities for that check).

One feature is changed on the way: splits on log(price) become splits on the price itself. Some
split thresholds are exactly the logarithm of a training price, and the browser's Math.log can
differ from numpy's log in the last bit, which would send such a price down the other branch. Each
threshold t becomes the largest price whose numpy log is <= t, so the split is the same for every
price and the browser never computes a logarithm.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from bfp.ml import features as F

FORMAT = 1


def price_threshold(t: float) -> float:
    """Largest price p with np.log(p) <= t (np.log is monotonic, so log(p) <= t  <=>  p <= this)."""
    p = float(np.exp(t))
    while np.log(np.nextafter(p, np.inf)) <= t:
        p = float(np.nextafter(p, np.inf))
    while np.log(p) > t:
        p = float(np.nextafter(p, -np.inf))
    return p


def to_json(model, meta: dict) -> dict:
    pre, hgb = model.named_steps["features"], model.named_steps["model"]
    (num_name, num_step, num_cols), (cat_name, encoder, cat_cols) = pre.transformers_[:2]
    if (num_name, cat_name) != ("num", "cat") or list(num_cols) != F.NUMERIC or list(cat_cols) != F.CATEGORICAL:
        raise ValueError("unexpected feature pipeline")
    if getattr(num_step, "func", None) is not None and num_step != "passthrough":
        raise ValueError("numeric features must be passed through unchanged")
    if hgb.n_trees_per_iteration_ != 1:
        raise ValueError("a binary classifier is expected")
    log_price = F.NUMERIC.index("log_price")
    trees = []
    for (predictor,) in hgb._predictors:
        n = predictor.nodes
        if n["is_categorical"].any():
            raise ValueError("categorical splits are not supported by the export")
        leaf = n["is_leaf"].astype(bool)
        thresholds = [0.0 if is_leaf else (price_threshold(float(t)) if f == log_price else float(t))
                      for is_leaf, f, t in zip(leaf, n["feature_idx"], n["num_threshold"], strict=True)]
        trees.append({
            "feature": np.where(leaf, -1, n["feature_idx"]).astype(int).tolist(),
            "threshold": thresholds,
            "missing_left": n["missing_go_to_left"].astype(int).tolist(),
            "left": n["left"].astype(int).tolist(),
            "right": n["right"].astype(int).tolist(),
            "value": np.where(leaf, n["value"], 0.0).astype(float).tolist(),
        })
    return {
        "format": FORMAT,
        "version": meta["version"],
        "threshold": meta["threshold"],
        "numeric": [c if c != "log_price" else "price" for c in F.NUMERIC],
        "categories": {col: [str(c) for c in cats] for col, cats in zip(F.CATEGORICAL, encoder.categories_, strict=True)},
        "baseline": float(np.ravel(hgb._baseline_prediction)[0]),
        "trees": trees,
        "metrics": {
            "cv_roc_auc": meta["metrics"]["cv_grouped_by_product"]["roc_auc"],
            "out_of_time_roc_auc": meta["metrics"]["out_of_time"]["roc_auc"],
            "labels": meta["data"]["rows"],
        },
    }


def vector(js: dict, row) -> list[float]:
    """One row of exported features (F.build plus the raw price) -> the input vector."""
    x = [float(row[c]) for c in js["numeric"]]
    for col, cats in js["categories"].items():
        x += [1.0 if row[col] == c else 0.0 for c in cats]
    return x


def raw_score(js: dict, x: list[float]) -> float:
    s = js["baseline"]
    for t in js["trees"]:
        i = 0
        while t["feature"][i] >= 0:
            v = x[t["feature"][i]]
            if math.isnan(v):
                i = t["left"][i] if t["missing_left"][i] else t["right"][i]
            else:
                i = t["left"][i] if v <= t["threshold"][i] else t["right"][i]
        s += t["value"][i]
    return s


def predict(js: dict, pages: pd.DataFrame) -> np.ndarray:
    """Probability that the label gives no real saving for page fields, computed from the JSON alone."""
    X = F.build(pages)
    X["price"] = pages.price.astype(float).where(F.has_label(X))
    return np.array([1.0 / (1.0 + math.exp(-raw_score(js, vector(js, row)))) for _, row in X.iterrows()])


def labelled_pages(data: Path) -> pd.DataFrame:
    pages, *_ = F.from_episodes(data)
    return pages[F.has_label(F.build(pages))]


def parity_cases(model, data: Path) -> dict:
    pages = labelled_pages(data)
    X = F.build(pages)
    records = json.loads(pages.to_json(orient="records"))
    return {"pages": records, "expected": model.predict_proba(X[F.FEATURES])[:, 1].tolist()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--artifacts", default="ml/artifacts", type=Path)
    ap.add_argument("--out", type=Path, help="default: <artifacts>/model.json")
    ap.add_argument("--parity", type=Path, help="also write pages and expected probabilities for the JavaScript check")
    ap.add_argument("--data", default="exports/label_episodes.csv", type=Path)
    args = ap.parse_args(argv)

    model = joblib.load(args.artifacts / "model.joblib")   # only load artifacts produced by bfp.ml.train
    meta = json.loads((args.artifacts / "metadata.json").read_text())
    js = to_json(model, meta)
    out = args.out or args.artifacts / "model.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(js, separators=(",", ":")) + "\n")
    print(f"-> {out} ({len(js['trees'])} trees, {out.stat().st_size // 1024} KB)")
    if args.parity:
        args.parity.parent.mkdir(parents=True, exist_ok=True)
        args.parity.write_text(json.dumps(parity_cases(model, args.data)))
        print(f"-> {args.parity}")


if __name__ == "__main__":
    main()
