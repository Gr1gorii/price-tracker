"""Tests for the empty-label classifier: feature contract, training, quality gates, API and drift.

They need the ml dependency group (uv sync --group ml); without it they are skipped.
"""
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("fastapi")

from bfp.ml import features as F  # noqa: E402
from bfp.ml.train import Config, train  # noqa: E402

DATA = Path("exports/label_episodes.csv")


def page(**kw):
    base = {"shop": "notino", "category": "beauty", "price": 15.12, "previous_price": 18.90, "discount_pct": None, "low30_shown": 13.40}
    base.update(kw)
    return base


# ---------------------------------------------------------------- feature contract
def test_features_from_crossed_out_price():
    x = F.build(pd.DataFrame([page()])).iloc[0]
    assert x.claimed == pytest.approx(20.0, abs=0.01)
    assert x.list_price_based == 0 and x.shows_low30 == 1
    assert x.low30_to_price == pytest.approx(13.40 / 15.12)
    assert x.low30_to_ref == pytest.approx(13.40 / 18.90)


def test_features_from_percentage_only():
    x = F.build(pd.DataFrame([page(previous_price=None, discount_pct=30, low30_shown=None)])).iloc[0]
    assert x.claimed == 30 and x.list_price_based == 1
    assert x.shows_low30 == 0 and x.low30_to_price == 0 and x.low30_to_ref == 0


def test_no_label_gives_no_features():
    x = F.build(pd.DataFrame([page(previous_price=15.0)]))   # crossed-out price below the price is not a discount
    assert not F.has_label(x).iloc[0]


def test_non_positive_price_is_rejected():
    with pytest.raises(ValueError):
        F.build(pd.DataFrame([page(price=0)]))


def test_training_and_serving_build_the_same_features():
    pages, *_ = F.from_episodes(DATA)
    row = pages.iloc[[0]]
    served = F.build(pd.DataFrame([row.iloc[0].to_dict()]))
    pd.testing.assert_frame_equal(F.build(row).reset_index(drop=True), served.reset_index(drop=True))


# ---------------------------------------------------------------- training
@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    out = tmp_path_factory.mktemp("model")
    meta = train(DATA, out, Config())
    return out, meta


def test_quality_gates_pass_and_files_are_written(artifacts):
    out, meta = artifacts
    assert meta["quality_gates"]["passed"]
    assert all((out / f).exists() for f in ("model.joblib", "metadata.json", "model.json"))
    assert meta["metrics"]["cv_grouped_by_product"]["roc_auc"] >= 0.85


def test_training_is_deterministic(artifacts, tmp_path):
    _, meta = artifacts
    again = train(DATA, tmp_path, Config())
    assert again["metrics"] == meta["metrics"] and again["threshold"] == meta["threshold"]


def test_failed_gate_writes_no_model(tmp_path):
    meta = train(DATA, tmp_path, Config(gates={"cv_roc_auc_min": 0.999, "cv_brier_max": 0.0}))
    assert not meta["quality_gates"]["passed"]
    assert not (tmp_path / "model.joblib").exists()


# ---------------------------------------------------------------- export for the browser
def test_exported_json_gives_the_model_probabilities(artifacts):
    import json

    import joblib
    import numpy as np

    from bfp.ml import export as E
    out, _ = artifacts
    js = json.loads((out / "model.json").read_text())
    model = joblib.load(out / "model.joblib")
    pages = E.labelled_pages(DATA)
    expected = model.predict_proba(F.build(pages)[F.FEATURES])[:, 1]
    assert np.abs(E.predict(js, pages) - expected).max() < 1e-12


def test_price_thresholds_split_like_log_price():
    import numpy as np

    from bfp.ml.export import price_threshold
    for t in (np.log(48.4), 2.5, 4.123456789):
        p = price_threshold(float(t))
        assert np.log(p) <= t < np.log(np.nextafter(p, np.inf))


def test_committed_json_matches_the_committed_model():
    import json

    import joblib

    from bfp.ml.export import to_json
    art = Path("ml/artifacts")
    model = joblib.load(art / "model.joblib")
    meta = json.loads((art / "metadata.json").read_text())
    assert json.loads((art / "model.json").read_text()) == to_json(model, meta)


# ---------------------------------------------------------------- API
@pytest.fixture()
def client(artifacts, monkeypatch):
    from fastapi.testclient import TestClient

    from bfp.ml import serve
    monkeypatch.setattr(serve, "ARTIFACTS", artifacts[0])
    serve.load.cache_clear()
    yield TestClient(serve.app)
    serve.load.cache_clear()


def test_root_opens_the_api_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/docs"


def test_health_and_model_info(client, artifacts):
    assert client.get("/health").json()["status"] == "ok"
    info = client.get("/model").json()
    assert info["version"] == artifacts[1]["version"] and "reference_profile" not in info


def test_score_returns_a_probability(client):
    r = client.post("/score", json=page())
    assert r.status_code == 200
    body = r.json()
    assert 0 <= body["probability_empty"] <= 1
    assert body["decision"] in {"likely empty", "likely real"}
    assert body["shop_rule"].startswith("the page's own 30-day low is at or below")


def test_unknown_shop_is_flagged(client):
    body = client.post("/score", json=page(shop="newshop")).json()
    assert any("unknown shop" in w for w in body["warnings"])


@pytest.mark.parametrize("bad", [page(price=-1), page(previous_price=None, discount_pct=None), page(discount_pct=150, previous_price=None)])
def test_invalid_input_is_rejected(client, bad):
    assert client.post("/score", json=bad).status_code == 422


def test_batch_matches_single(client):
    pages = [page(), page(previous_price=None, discount_pct=30, low30_shown=None, shop="lookfantastic")]
    batch = client.post("/score/batch", json=pages).json()
    assert [b["probability_empty"] for b in batch] == [client.post("/score", json=p).json()["probability_empty"] for p in pages]


# ---------------------------------------------------------------- drift
def test_psi_is_zero_on_the_training_distribution(artifacts):
    from bfp.ml.monitor import drift
    _, meta = artifacts
    pages, *_ = F.from_episodes(DATA)
    X = F.build(pages)
    X = X[F.has_label(X)]
    d = drift(X, meta["reference_profile"])
    assert all(d[c]["psi"] < 0.01 for c in F.NUMERIC)


def test_psi_detects_a_shift(artifacts):
    from bfp.ml.monitor import drift
    _, meta = artifacts
    pages, *_ = F.from_episodes(DATA)
    X = F.build(pages)
    X = X[F.has_label(X)].copy()
    X["claimed"] = 70.0
    assert drift(X, meta["reference_profile"])["claimed"]["status"] == "alert"
