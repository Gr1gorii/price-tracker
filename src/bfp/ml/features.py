"""Feature contract shared by training and serving.

Both paths start from the same page-level fields a crawler can read on a product page, so the model
never sees a feature at serving time that was computed differently at training time.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

PAGE_FIELDS = ["shop", "category", "price", "previous_price", "discount_pct", "low30_shown"]
NUMERIC = ["claimed", "list_price_based", "shows_low30", "low30_to_price", "low30_to_ref", "log_price"]
CATEGORICAL = ["shop", "category"]
FEATURES = NUMERIC + CATEGORICAL


class NoDiscountLabel(ValueError):
    """The page shows neither a crossed-out price above the price nor a discount percentage."""


def _num(v):
    if v is None:
        return math.nan
    try:
        v = float(v)
    except (TypeError, ValueError):
        return math.nan
    return v


def build(pages: pd.DataFrame) -> pd.DataFrame:
    """Page fields -> model features. Rows without a discount label get NaN features and should be skipped."""
    missing = [c for c in PAGE_FIELDS if c not in pages.columns]
    if missing:
        raise KeyError(f"missing page fields: {missing}")
    price = pages.price.map(_num)
    prev = pages.previous_price.map(_num)
    pct = pages.discount_pct.map(_num)
    low = pages.low30_shown.map(_num)
    if (price <= 0).any():
        raise ValueError("price must be positive")

    by_prev = prev > price * 1.005
    by_pct = ~by_prev & (pct > 0) & (pct < 100)
    ref = np.where(by_prev, prev, np.where(by_pct, price / (1 - pct / 100), np.nan))
    claimed = np.where(by_prev, (1 - price / prev) * 100, np.where(by_pct, pct, np.nan))
    shows = low.notna() & (low > 0)
    out = pd.DataFrame({
        "claimed": claimed,
        "list_price_based": by_pct.astype(float),
        "shows_low30": shows.astype(float),
        "low30_to_price": np.where(shows, low / price, 0.0),
        "low30_to_ref": np.where(shows, low / ref, 0.0),
        "log_price": np.log(price),
        "shop": pages.shop.astype(str).str.lower().str.strip(),
        "category": pages.category.astype(str).str.lower().str.strip(),
    }, index=pages.index)
    out.loc[~(by_prev | by_pct), NUMERIC] = np.nan
    return out


def has_label(features: pd.DataFrame) -> pd.Series:
    return features.claimed.notna()


def from_episodes(path) -> tuple[pd.DataFrame, pd.Series, pd.Series, pd.Series]:
    """exports/label_episodes.csv -> (page fields, target, product groups, start dates).

    The export stores what the page showed: the crossed-out price, or the -N% for list-price labels.
    Target: the label gave no real saving (real discount <= 0.5% against the 30-day low).
    """
    e = pd.read_csv(path)
    crossed = e.reference_source.eq("crossed-out price")
    pages = pd.DataFrame({
        "shop": e.shop, "category": e.category, "price": e.price,
        "previous_price": e.reference_price.where(crossed),
        "discount_pct": e.claimed_pct.where(~crossed),
        "low30_shown": e.low30_shown,
    })
    y = (e.real_pct <= 0.5).astype(int)
    return pages, y, e.url, pd.to_datetime(e.start_date)
