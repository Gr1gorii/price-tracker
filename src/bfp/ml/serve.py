"""HTTP API for the empty-label classifier.

    uv run --group ml uvicorn bfp.ml.serve:app --port 8000

POST /score with what a product page shows; the response gives the probability that the discount
gives no real saving against the 30-day low, the decision at the trained threshold, the model
version and warnings when the input is outside what the model was trained on.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, model_validator

from bfp.ml import features as F

ARTIFACTS = Path(os.environ.get("BFP_MODEL_DIR", "ml/artifacts"))


class Page(BaseModel):
    shop: str = Field(min_length=1, max_length=64, examples=["notino"])
    category: str = Field(min_length=1, max_length=64, examples=["beauty"])
    price: float = Field(gt=0, lt=100_000, examples=[15.12])
    previous_price: float | None = Field(default=None, gt=0, lt=100_000, examples=[18.90])
    discount_pct: float | None = Field(default=None, gt=0, lt=100, examples=[None])
    low30_shown: float | None = Field(default=None, gt=0, lt=100_000, examples=[13.40])

    @model_validator(mode="after")
    def needs_a_label(self):
        if self.previous_price is None and self.discount_pct is None:
            raise ValueError("a discount label needs previous_price or discount_pct")
        return self


class Score(BaseModel):
    probability_empty: float
    decision: str
    threshold: float
    model_version: str
    warnings: list[str]
    shop_rule: str | None


@lru_cache(maxsize=1)
def load():
    meta = json.loads((ARTIFACTS / "metadata.json").read_text())
    model = joblib.load(ARTIFACTS / "model.joblib")  # only load artifacts produced by bfp.ml.train
    return model, meta


DESCRIPTION = """
Scores a discount label from what a product page shows: the probability that the announced
discount gives **no real saving** against the product's lowest price of the previous 30 days
(the reference the EU Omnibus rule requires).

Trained on 882 Black Week 2026 labels from Italian online shops. Try `POST /score` with the
example body. Code, data and evaluation: https://github.com/Gr1gorii/price-tracker
"""

app = FastAPI(title="Empty discount label scorer", version="1.0", description=DESCRIPTION)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    model, meta = load()
    return {"status": "ok", "model_version": meta["version"]}


@app.get("/model")
def model_info():
    _, meta = load()
    return {k: meta[k] for k in ("version", "created_at", "git_sha", "data", "features", "target", "threshold", "metrics", "quality_gates")}


def score_frame(pages: pd.DataFrame) -> list[dict]:
    model, meta = load()
    X = F.build(pages)
    if not F.has_label(X).all():
        raise HTTPException(422, "previous_price must be above price, or discount_pct must be given")
    proba = model.predict_proba(X[F.FEATURES])[:, 1]
    thr = meta["threshold"]
    out = []
    for (_, row), p, page in zip(X.iterrows(), proba, pages.to_dict("records"), strict=True):
        warn = []
        if row.shop not in meta["features"]["known_shops"]:
            warn.append("unknown shop: the model has not seen this shop and its probabilities are not calibrated for it")
        if row.category not in meta["features"]["known_categories"]:
            warn.append("unknown category")
        if row.claimed > 70:
            warn.append("announced discount above the training range")
        rule = None
        if page.get("low30_shown"):
            rule = ("the page's own 30-day low is at or below today's price: no real saving"
                    if page["low30_shown"] <= page["price"] * 1.005 else "the page's own 30-day low is above today's price")
        out.append({"probability_empty": round(float(p), 4), "decision": "likely empty" if p >= thr else "likely real",
                    "threshold": thr, "model_version": meta["version"], "warnings": warn, "shop_rule": rule})
    return out


@app.post("/score", response_model=Score)
def score(page: Page):
    return score_frame(pd.DataFrame([page.model_dump()]))[0]


@app.post("/score/batch", response_model=list[Score])
def score_batch(pages: list[Page]):
    if not 0 < len(pages) <= 1000:
        raise HTTPException(422, "send between 1 and 1000 pages")
    return score_frame(pd.DataFrame([p.model_dump() for p in pages]))
