# Data science: prices, labels and empty discounts

The same data as the [research report](report.md), seen through a data scientist's work: a panel
estimate of what Black Week did to prices, a comparison of labelled and unlabelled products, and
a classifier that tries to spot an empty discount from the product page alone, validated the way
it would be used. All numbers come from `scripts/ds_models.py` and are stored in
[ds_numbers.json](ds_numbers.json).

## Questions

1. Within the same product, did prices fall in Black Week compared with the month before?
2. In the same shop and week, were products wearing a discount label cheaper than those without?
3. Can a label that gives no real saving be detected from what the page shows, without any price
   history? And would such a model work on a shop it has never seen?
4. How long do labels last, how soon do they come back, and does that explain the empty ones?
   Answered with survival models in a separate document: [survival analysis](survival-analysis.md).

## Data

* **Panel**: lowest in-stock price per product and day, 21 October to 1 December 2026, six shops,
  2,005 products with at least one baseline price.
* **Labels**: the 882 Black Week label episodes with at least 25 days of history, from the
  [report](report.md#3-method). The target is an **empty label**: real discount of 0.5% or less
  against the product's lowest price of the 30 days before the label (421 of 882, 47.7%).

## A. Black Week prices within the same product

### Method

For product *i* on day *t*, `dev_it = log(price_it) - mean(log price_i over 21 Oct to 19 Nov)`.
Subtracting each product's own baseline mean is the product fixed-effects transformation: it
removes the level of every product, so shops with expensive and cheap products compare fairly.
The Black Week effect of a shop is the mean over products of their average `dev` from 20 November
to 1 December, reported as a percentage. The daily means form an event study. Intervals are 95%
percentile intervals from 1,000 bootstrap resamples of products.

### Results

| Shop | Products | Black Week vs own baseline average (95% CI) |
|---|---:|---:|
| Lookfantastic | 257 | -9.0% (-9.9 to -8.0) |
| Notino | 290 | -7.4% (-8.6 to -6.2) |
| Euronics | 635 | -1.8% (-2.3 to -1.3) |
| Unieuro | 208 | +0.6% (+0.1 to +1.1) |
| Tigotà | 314 | +3.2% (+2.2 to +4.2) |
| Toys Center | 301 | +4.8% (+3.7 to +5.9) |

![Event study](figures/ds_event_study.png)

Against their own **average** price of the previous month, products at Lookfantastic and Notino
were 7% to 9% cheaper in Black Week, while Toys Center and Tigotà were more expensive because
their promotions happened before it (the dips in October and November) and their prices simply
went back to normal.

This explains an apparent contradiction with the report, where the median real discount at Notino
was 0%. The law measures a discount from the **lowest** price of the previous 30 days, not from
the average. A shop that raises a price and then cuts it produces a Black Week price below the
month's average but not below the month's minimum, which is exactly what the Notino event study
shows: higher prices in late October, a drop in early November, and Black Week prices close to
the lows already seen.

### Labelled against unlabelled products

Same shop, same weeks: products with a label on at least half of their Black Week days against
the rest.

| Shop | Labelled | Unlabelled | Labelled vs own baseline | Unlabelled vs own baseline | Difference, points (95% CI) |
|---|---:|---:|---:|---:|---:|
| Toys Center | 56 | 245 | -9.5% | +8.4% | -18.0 (-20.1 to -16.0) |
| Tigotà | 30 | 284 | -7.7% | +4.4% | -12.3 (-14.5 to -10.2) |
| Notino | 214 | 76 | -9.8% | -0.3% | -10.0 (-12.9 to -7.2) |
| Lookfantastic | 225 | 32 | -9.4% | -5.8% | -3.9 (-6.4 to -1.4) |

Labels are not meaningless: in every shop, labelled products were cheaper relative to their own
history than unlabelled ones. What the label exaggerates is the size of the cut and the reference
it is measured from. This is an association, not a causal effect: shops choose which products to
label, and there is no untreated control period after Black Week in the data.

## B. Detecting empty labels from the page alone

### Setup

A shopper, a browser extension or a regulator's crawler sees a single page. Can that page tell
whether the label is empty?

| Feature | Available on the page? |
|---|---|
| announced discount % | yes |
| % counted from a list price (only "-N%" shown) | yes |
| shop shows a "lowest price in 30 days" | yes |
| that shown price divided by the current price, and by the reference | yes (0 when not shown) |
| price level (log) | yes |
| day of Black Week the label appeared | yes |
| category, shop | yes |

The 30-day price history is deliberately **not** a feature: it is what defines the target.

Models: L2-regularised logistic regression on standardised features, and a gradient-boosted tree
model (scikit-learn `HistGradientBoostingClassifier`, depth 3, 300 iterations, learning rate
0.05). Two validation designs:

* **5-fold cross-validation grouped by product**: no product appears in both training and test
  data. This measures performance on new products in shops the model knows.
* **Leave one shop out**, with the shop feature removed: train on three shops, test on the fourth.
  This measures whether the model transfers to a shop it has never seen.

Baselines: always predicting the base rate (Brier score 0.249), and a rule a shopper could apply
by hand: *"the shop shows a 30-day price at or below today's price, or the % is counted from a
list price"* (accuracy 65.3%, precision 63.5%, recall 64.4%).

### Results: known shops

| Model | ROC AUC | PR AUC | Brier | Accuracy |
|---|---:|---:|---:|---:|
| Logistic regression | 0.875 | 0.880 | 0.144 | 79.4% |
| Gradient boosting | **0.910** | **0.902** | **0.123** | **82.4%** |
| Base rate | 0.500 | 0.477 | 0.249 | 52.3% |
| Hand rule | | | | 65.3% |

![Classifier](figures/ds_classifier.png)

Ablation (ROC AUC, gradient boosting / logistic regression):

| Features | Gradient boosting | Logistic regression |
|---|---:|---:|
| all | 0.910 | 0.875 |
| without the start day | 0.888 | 0.865 |
| without the shop | 0.906 | 0.855 |
| without the start day and the shop | 0.875 | 0.841 |

The most important feature is the day the label appeared, followed by the announced percentage and
the ratio between the shop's displayed 30-day price and the reference. The start day carries this
year's promotion calendar (for example Lookfantastic's switch from -30% to -20% on 1 December), so
part of the performance would not carry over to another year. Without it the model still reaches
an AUC of 0.89.

### Results: a shop the model has never seen

| Held-out shop | Labels | Empty | Logistic regression AUC / accuracy | Gradient boosting AUC / accuracy |
|---|---:|---:|---:|---:|
| Lookfantastic | 206 | 53.4% | 0.832 / 66.0% | 0.812 / 77.7% |
| Toys Center | 175 | 65.7% | 0.935 / 37.7% | 0.898 / 67.4% |
| Notino | 341 | 55.1% | 0.634 / 46.3% | 0.718 / 46.6% |
| Tigotà | 155 | 4.5% | 0.165 / 87.7% | 0.970 / 20.6% |

Transfer fails, in two different ways:

* **Calibration.** At Toys Center and Tigotà the ranking is good (AUC 0.90 to 0.97 for the
  boosted model) but the predicted probabilities are on the wrong scale. Tigotà labels are honest
  95% of the time; a model trained on three shops where about half of the labels are empty calls
  80% of Tigotà's labels empty.
* **Ranking.** At Notino the model barely ranks better than chance, and logistic regression
  inverts the ranking at Tigotà. What makes a label empty is a shop's pricing policy, and the
  page features of one shop do not reveal another shop's policy.

### What this means

* Inside known shops, a page-only model is a useful triage tool (AUC 0.91), for example to decide
  which labels a regulator's crawler should check first.
* It is not a substitute for price history. The exact check from the report needs 30 days of
  prices and has no error at all on the definition it implements; a model trained on 882 labels
  from four shops does not generalise to a fifth.
* A deployable version would need a small labelled sample from every new shop to recalibrate, and
  retraining every season.
* With price history, one variable does better than the whole page-only model: a label that
  follows another label by less than 30 days gave no real saving in 84.7% of cases, against 7.1%
  otherwise (rule recall 97.7%, accuracy 86.5%). See the [survival analysis](survival-analysis.md).

## Model card

| | |
|---|---|
| Model | Gradient-boosted trees on 7 numeric page features plus category and shop |
| Task | Probability that a discount label gives no real saving against the 30-day low |
| Training data | 882 Black Week 2026 label episodes, 684 products, 4 Italian online shops |
| Validation | 5-fold CV grouped by product: ROC AUC 0.910, Brier 0.123. Leave one shop out: AUC 0.72 to 0.97, poorly calibrated |
| Intended use | Prioritising which labels to check with price history, in the shops it was trained on |
| Not for | Judging an individual label or shop, legal decisions, shops or seasons outside the training data |
| Known issues | Depends on this year's promotion calendar; target defined by my own twice-daily observations; small number of shops |

## Reproduce

```bash
uv sync --group analysis
uv run --group analysis python scripts/ds_models.py
```
