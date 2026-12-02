# ML engineering: shipping the empty-label classifier

The [data science](data-science.md) document asks whether an empty discount label can be spotted
from the product page alone. This document is about running that model as software: a feature
contract shared by training and serving, a training pipeline that refuses to ship a bad model, a
versioned artifact, an HTTP API in a container, drift monitoring, tests and CI.

Code: [`src/bfp/ml/`](../src/bfp/ml), tests: [`tests/test_ml.py`](../tests/test_ml.py), CI:
[`.github/workflows/ml.yml`](../.github/workflows/ml.yml), container:
[`ml/Dockerfile`](../ml/Dockerfile).

## 1. Architecture

```mermaid
flowchart LR
    A[Collector: prices twice a day] --> B[Checker: label episodes and 30-day lows]
    B --> C[exports/label_episodes.csv]
    C --> D[train.py: validate, build features, evaluate, gates]
    D -- gates pass --> E[ml/artifacts: model.joblib + metadata.json]
    D -- gate fails --> X[CI fails, nothing shipped]
    E --> F[serve.py: FastAPI in a container]
    G[Crawler or extension: one product page] --> F
    F --> H[probability, decision, warnings]
    C2[New season labels] --> M[monitor.py: batch scores, PSI drift, live metrics]
    E --> M
    M -- drift alert --> D
```

## 2. Design decisions

| Decision | Why |
|---|---|
| One feature module (`features.py`) used by training and serving | Training and serving start from the same page fields, so a feature cannot be computed one way offline and another way online. A test checks that both paths give identical features. |
| The "start day" feature from the analysis is dropped | It encodes the 2026 promotion calendar. Without it grouped CV AUC falls from 0.91 to 0.89, but the model no longer depends on dates it will never see again. |
| The shop stays a feature, unknown shops are allowed | The shop explains a lot of the target, but the analysis showed the model does not transfer to new shops. Unknown shops are scored (one-hot with `handle_unknown="ignore"`) and the response carries a warning. |
| Gradient boosting with shallow trees | Best grouped CV score in the analysis, handles the 0 values used for "not shown" without imputation, small artifact (261 KB). |
| Threshold chosen on out-of-fold predictions | The F1-optimal threshold (0.44) is picked on cross-validated predictions, not on the training fit, and stored with the model. |
| Quality gates block the artifact | If grouped CV ROC AUC is below 0.85 or the Brier score above 0.16, `train.py` writes no model and exits with code 1. |
| The page's own 30-day price is reported as a rule, next to the model | When the page shows a "lowest price in 30 days" at or below today's price, the answer does not need a model. The API returns that rule result separately so a user can see why. |

## 3. Training pipeline

```bash
uv run --group ml python -m bfp.ml.train            # writes ml/artifacts/model.joblib and metadata.json
```

1. **Data checks**: at least 300 rows, positive prices, binary target, target rate between 10% and
   90%. Training stops if any check fails.
2. **Features** from page fields (announced %, whether it is counted from a list price, whether the
   shop shows a 30-day price and its ratio to the price and to the reference, log price, shop,
   category).
3. **Evaluation**
   * 5-fold cross-validation grouped by product, so no product is in both train and test.
   * Out-of-time test: train on labels that started before 27 November, test on the 272 that
     started from 27 November.
4. **Gates**, then a final fit on all 882 labels.
5. **Artifacts**: `model.joblib` and `metadata.json` with the version (`date-datahash`), git
   commit, SHA-256 of the training data, feature lists, known shops and categories, threshold,
   metrics, gate results, library versions and a reference profile of every feature for drift
   checks.

Results of the committed model (`20261202-03c6eef5`):

| Evaluation | ROC AUC | PR AUC | Brier | F1 at 0.44 | Accuracy | Labels | Empty |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5-fold CV grouped by product | 0.886 | 0.877 | 0.139 | 0.794 | 80.2% | 882 | 47.7% |
| Out of time (from 27 Nov) | 0.911 | 0.915 | 0.176 | 0.693 | 74.6% | 272 | 51.5% |

The ranking holds on the later period (higher AUC), but calibration degrades (higher Brier):
the share of empty labels went up at the end of the season, which is the case drift monitoring is
for (section 6).

## 4. Serving

```bash
uv run --group ml uvicorn bfp.ml.serve:app --port 8000
# or
docker build -f ml/Dockerfile -t bfp-scorer . && docker run -p 8000:8000 bfp-scorer
```

| Endpoint | |
|---|---|
| `GET /` | redirects to the interactive API docs (`/docs`) |
| `GET /health` | status and model version |
| `GET /model` | metadata: data hash, features, threshold, metrics, gates |
| `POST /score` | one page |
| `POST /score/batch` | up to 1,000 pages |

```bash
curl -s -X POST localhost:8000/score -H 'content-type: application/json' \
  -d '{"shop":"notino","category":"beauty","price":15.12,"previous_price":18.90,"low30_shown":13.40}'
```

```json
{
  "probability_empty": 0.9753,
  "decision": "likely empty",
  "threshold": 0.44,
  "model_version": "20261202-03c6eef5",
  "warnings": [],
  "shop_rule": "the page's own 30-day low is at or below today's price: no real saving"
}
```

Input validation (pydantic): positive prices, a percentage between 0 and 100, and either a
crossed-out price or a percentage; anything else returns 422. Warnings flag an unknown shop or
category and an announced discount above the training range.

**Latency**, measured in process with the FastAPI test client on an Apple M3
(`python -m bfp.ml.bench`, 500 requests):

| Request | p50 | p95 | p99 |
|---|---:|---:|---:|
| `/score`, one page | 16.1 ms | 27.4 ms | 45.9 ms |
| `/score/batch`, 100 pages | 18.7 ms (0.19 ms per page) | 22.7 ms | 24.8 ms |

Almost all of the time of a single request is fixed overhead (building a DataFrame, the sklearn
pipeline call), so a crawler should send pages in batches.

The container runs as a non-root user (uid 1000), installs dependencies from the lock file before
copying the code (so code changes do not reinstall them), and has a health check. A
`.dockerignore` keeps the build context to the package, the lock file and the model, so the 30 MB
of data and any local virtual environment never reach the image. `joblib` files can
execute code when loaded, so the service only loads artifacts produced by `train.py` in CI.

### Live demo

**[Try it](https://huggingface.co/spaces/GKL1/discount-label-scorer).** The demo is a free, static [Hugging Face Space](https://huggingface.co/docs/hub/spaces-sdks-static):
a page with a form, where the model scores the label in the visitor's browser. (Docker Spaces on
free hardware now need a paid plan; the FastAPI image above still runs anywhere Docker does.)

* [`bfp.ml.export`](../src/bfp/ml/export.py) writes the trained pipeline to
  [`ml/artifacts/model.json`](../ml/artifacts/model.json) (123 KB): the one-hot categories, the
  baseline log-odds and the 300 trees as flat arrays. Training writes it next to `model.joblib`.
* [`ml/space/scorer.js`](../ml/space/scorer.js) is the JavaScript twin of the feature contract and
  walks the trees the way scikit-learn does; [`ml/space/index.html`](../ml/space/index.html) is the
  page.
* One detail needed care: some split thresholds on log(price) are exactly the logarithm of a
  training price, and the browser's `Math.log` can differ from numpy's in the last bit, which sent
  one of the 882 labels down the other branch (a 2-point difference in its probability). The
  export therefore turns every log(price) threshold into the largest price whose numpy log is at
  or below it, and the browser compares prices instead of logarithms.
* The parity is tested twice: in Python (`predict` on the JSON equals `predict_proba`, and the
  committed JSON equals a fresh export of the committed model) and in CI, where
  [`ml/space/check.js`](../ml/space/check.js) runs the browser code in Node on every training label.
  The largest difference is 1e-16 and no decision changes.

[`ml/space/deploy.py`](../ml/space/deploy.py) uploads the page, the scorer, the
[Space card](../ml/space/README.md) and the model; [`.github/workflows/space.yml`](../.github/workflows/space.yml)
runs it after every green `ml` workflow on `main`, so the demo only ever serves a model that passed
the tests, the quality gates and the parity check. Setup, once: a Hugging Face write token as the
repository secret `HF_TOKEN` and the Space name as the repository variable `HF_SPACE` (for example
`discount-label-scorer`; the Space is created under the token's account).

## 5. Tests

`tests/test_ml.py` (21 tests, skipped when the `ml` group is not installed):

* **Feature contract**: crossed-out price and percentage-only pages, a crossed-out price below
  the price is not a label, non-positive prices are rejected, training and serving give identical
  features for the same page.
* **Training**: gates pass and files are written, training is deterministic (same metrics and
  threshold twice), a failed gate writes no model.
* **Browser export**: the JSON gives the model's probabilities, log(price) thresholds become
  equivalent price thresholds, the committed JSON matches the committed model.
* **API**: the root opens the docs, health and model info, a valid probability and decision, unknown shop warning, three
  invalid inputs return 422, batch results equal single results.
* **Drift**: PSI is near zero on the training distribution and raises an alert on a shifted
  feature.

## 6. Monitoring and retraining

```bash
uv run --group ml python -m bfp.ml.monitor new_labels.csv --out ml/reports/latest
```

The monitor scores a batch, compares every numeric feature with the training profile using the
population stability index (PSI; warn at 0.1, alert at 0.25), reports the share of unseen shops
and categories, and, when outcomes are known, live ROC AUC, Brier score and observed rate.

**Replay of the end of the season.** A model trained only on labels that started before
27 November (610 labels) is applied to the 272 labels that started from 27 November. That model
reaches a grouped CV AUC of 0.839 and **fails the production gate**, so it was trained with relaxed
gates for this replay only.

| Feature | PSI | Status |
|---|---:|---|
| announced % | 0.51 | alert |
| shown 30-day price / price | 0.89 | alert |
| shown 30-day price / reference | 0.76 | alert |
| log price | 0.19 | warn |
| % counted from a list price | 0.11 | warn |
| shop shows a 30-day price | 0.00 | ok |

Mean predicted probability 0.29 against an observed empty rate of 0.51; live ROC AUC 0.91, Brier
0.18. The monitor recommends retraining. The cause is real: on 1 December Lookfantastic switched
its labels from -30% to -20% while raising prices, so the announced percentages and the share of
empty labels moved at the same time. The ranking survived; the probabilities did not.

**Retraining policy.**

* Retrain at the end of every promotion season, and whenever a numeric feature reaches PSI 0.25
  or the live Brier score exceeds the gate (0.16).
* Before a model is used on a new shop, label a sample of that shop's discounts with the price
  history checker and recalibrate.
* A retrained model replaces the committed one only if it passes the gates and is not worse than
  the committed model by more than 0.01 AUC; CI checks both.

## 7. CI

[`.github/workflows/ml.yml`](../.github/workflows/ml.yml) runs on changes to the ML code, the
training data or the dependencies:

1. install the locked `ml` dependency group;
2. run `tests/test_ml.py`;
3. export the model to JSON and run the browser scorer in Node on every training label;
4. retrain with quality gates (the job fails if a gate fails) and compare with the committed model;
5. upload the new artifact;
6. build the Docker image, start it, and call `/health` and `/score` as a smoke test.

When that workflow succeeds on `main`, [`space.yml`](../.github/workflows/space.yml) deploys the
same commit to the static Hugging Face Space.

## 8. Limits

* 882 labels from four shops in one season: enough to show the pipeline, not to deploy to new
  shops (see the leave-one-shop-out results in the [data science](data-science.md) document).
* The target comes from my own twice-daily observations, so it inherits their limits.
* No online learning and no feedback loop from users; retraining is batch and manual.
* The model sees one page and no history. The [survival analysis](survival-analysis.md) shows that
  the time since the product's previous label is the strongest single signal (a label that
  follows another within 30 days is empty in 85% of cases, against 7%). A service that stores
  price history should add it as a feature; it would change the feature contract, so it belongs
  in a new model version with its own gates.
