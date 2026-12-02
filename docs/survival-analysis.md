# Survival analysis: how long discount labels last, and why so many are empty

The [report](report.md) found that about half of the Black Week discount labels gave no real saving
against the product's lowest price of the previous 30 days. This document looks at labels as
events in time: how long a label stays on, how soon it comes back after it is removed, and whether
that rhythm explains the empty labels.

Code: [`scripts/survival.py`](../scripts/survival.py) (statsmodels) on the dbt model
[`fct_label_runs`](../dbt/models/marts/fct_label_runs.sql). Numbers:
[`survival_numbers.json`](survival_numbers.json).

```bash
make dbt && uv run --group analysis python scripts/survival.py
```

## Summary

* A label stays on for a median of **6 days**; at Toys Center **5 days**, at Notino **25.5**.
* After a label is removed, the product gets a new one within 30 days in **83%** of cases, and at
  Toys Center and Lookfantastic in 94% and 96%, typically after 3.5 to 5 days. When the label
  comes off, the price goes up: by a median of 25% at Toys Center and 33% at Lookfantastic.
* **This rhythm explains the empty labels.** When the product's previous label ended less than
  30 days earlier, the new label gave no real saving in **84.7%** of cases (95% CI 82.0 to 87.1);
  without a label in the previous 30 days, in **7.1%** (4.4 to 11.2). Within shops the odds ratio
  is **51** (24 to 111).
* A one-line rule built on this ("empty if the previous label ended less than 30 days ago")
  finds 97.7% of the empty labels with 84.7% precision, from price history alone.
* Empty and real labels last about as long once the shop is taken into account: the large pooled
  difference (3.5 against 12 days) comes from which shops they belong to.

## 1. Data

A **label run** is an uninterrupted sequence of readings of one product page that all show a
discount. It starts at the first such reading and ends at the first later reading without one;
failed requests do not interrupt it, and neither does a change of the crossed-out price.

| | |
|---|---:|
| Label runs | 2,706 on 1,221 products in five shops (Euronics showed no labels) |
| Already on at the product's first reading (start unknown, excluded from durations) | 553 |
| Runs in the duration analysis | 1,983, of which 1,685 ended and 298 were still on at the end (censored) |
| Removals in the gap analysis | 2,174, of which 1,485 were followed by a new label |
| Runs with 25 days of history before they started (real discount known) | 1,011 |

Durations are measured between readings, which are about 12 hours apart, so they are accurate to
about half a day.

## 2. Method

* **Kaplan-Meier** estimates of the share of labels still on after *t* days, with censoring for
  labels still on at the last reading; 95% intervals for the median from the complementary
  log-log transform. Shops compared with the **log-rank** test.
* **Cox proportional hazards** model for the rate at which labels are removed, with a separate
  baseline hazard for each shop (stratified), Efron ties. Covariates: the label is empty, the
  announced discount (per 10 points), and the label started in Black Week. Intervals from the
  model and from a bootstrap over products (500 draws), because one product has several runs.
  Proportional hazards checked with the correlation of Schoenfeld residuals and time.
* The **gap** after a removal is a second survival process: time until the next label, censored
  at the product's last reading.
* **Empty labels and the previous label**: shares with Wilson intervals, and a logistic
  regression of "empty" on "previous label ended within 30 days" with shop fixed effects and
  standard errors clustered by product.

## 3. How long a label stays on

![How long a discount label stays on](figures/surv_duration.png)

| Shop | Runs | Median days (95% CI) | Still on after 7 days | after 14 days |
|---|---:|---:|---:|---:|
| Toys Center | 1,221 | 5.0 (4.5 to 5.0) | 30% | 12% |
| Unieuro | 34 | 7.0 (6.5 to 7.5) | 50% | 32% |
| Lookfantastic | 305 | 13.0 (9.0 to 15.5) | 69% | 49% |
| Tigotà | 110 | 15.0 (14.0 to 30.0) | 79% | 71% |
| Notino | 313 | 25.5 (25.0 to 27.0) | 85% | 69% |
| All | 1,983 | 6.0 (5.5 to 7.0) | 47% | 29% |

The shops differ strongly (log-rank chi-squared 680.6 with 4 degrees of freedom, p < 0.001).
Toys Center runs short promotions back to back; Notino keeps a label on for weeks.

**Empty and real labels.** Among the 843 runs with enough history, empty labels lasted a median
of 3.5 days and real ones 12 days. Within shops the difference almost disappears: the log-rank
test stratified by shop gives p = 0.49, and the Cox model:

| Covariate | Hazard ratio of removal | 95% CI (product bootstrap) | p |
|---|---:|---:|---:|
| Label is empty | 1.23 | 0.95 to 1.59 | 0.09 |
| Announced discount, per 10 points | 1.20 | 1.09 to 1.35 | < 0.001 |
| Started in Black Week | 0.95 | 0.72 to 1.26 | 0.69 |

843 runs, 666 removals, 633 products, a baseline hazard per shop. Larger announced discounts are
removed sooner. The pooled difference between empty and real labels is a composition effect:
most empty labels belong to Toys Center, whose labels are short anyway. How long a label has been
on says little about whether it is real; what came before it says a lot (section 5).
Proportional hazards: the Schoenfeld residual correlations with time are -0.05 (empty), -0.02
(announced discount) and 0.19 (Black Week start, whose effect weakens over time; it is a control,
not a result).

## 4. How soon a label comes back

![How soon a removed label comes back](figures/surv_gap.png)

| Shop | Removals | Back within 30 days | Median days to the next label |
|---|---:|---:|---:|
| Lookfantastic | 430 | 96% | 5.0 |
| Toys Center | 1,352 | 94% | 3.5 |
| Notino | 148 | 52% | 18.6 |
| Tigotà | 205 | 32% | 30.5 |
| Unieuro | 39 | 9% | not reached |
| All | 2,174 | 83% | 6.5 |

When a label comes off, the price goes up: the first price without the label was higher than the
last price with it in 100% of removals at Lookfantastic (median +33%), 99.6% at Toys Center
(+25%), 89% at Notino (+18%), 81% at Tigotà (+30%) and 87% at Unieuro (+14%).

Tigotà's curve drops at exactly 30 to 31 days: its labels come back right after the legal
reference period has passed. It is also the shop with the most honest labels in the report (92%
not above the 30-day low).

## 5. Why labels are empty: the previous label

![Share of empty labels by days since the previous label](figures/surv_cadence.png)

| Previous label ended | Labels | No real saving | 95% CI |
|---|---:|---:|---:|
| 0 to 2 days before | 382 | 87.7% | 84.0 to 90.6 |
| 2 to 7 days before | 244 | 91.0% | 86.7 to 94.0 |
| 7 to 14 days before | 63 | 81.0% | 69.6 to 88.8 |
| 14 to 30 days before | 97 | 59.8% | 49.8 to 69.0 |
| more than 30 days before, or no earlier label | 225 | 7.1% | 4.4 to 11.2 |

By shop, previous label within 30 days against none:

| Shop | Within 30 days | None in 30 days |
|---|---:|---:|
| Toys Center | 91.2% of 491 | no such labels |
| Lookfantastic | 85.7% of 196 | 0.0% of 42 |
| Notino | 84.8% of 46 | 24.6% of 61 |
| Tigotà | 20.0% of 50 | 0.9% of 115 |
| Unieuro | 1 of 3 | 0 of 7 |

Logistic regression with shop fixed effects (1,011 labels, standard errors clustered by product):
odds ratio **51.5** (24.0 to 110.8), p < 0.001.

**The mechanism.** These shops practise high-low pricing with a cycle shorter than the legal
window. During a promotion the price drops; when the label comes off, the price goes back up;
a few days later the label returns. The 30-day low now contains the previous promotion's price, so
the new label, announced against the higher regular price, gives no saving against the price the
customer could have paid a week earlier. Every label of every Toys Center product with enough
history followed another label by less than 30 days.

The rule has an exception for a reduction that is increased progressively during the same sales
campaign. Whether a label that is removed for a day or two and then put back belongs to the same
campaign is a legal question; the pattern holds for gaps of 2 to 30 days too, where the label was off for several
readings.

## 6. What it means

* **For a monitoring service** ([business analysis](business-analysis.md), R1): the strongest
  signal is in the price history, not on the page. The rule "empty if the previous label ended
  less than 30 days ago" has precision 84.7%, recall 97.7% and accuracy 86.5% on the 1,011 checked
  labels (666 true positives, 120 false positives, 16 false negatives, 209 true negatives).
* **For the classifier** ([ML engineering](ml-engineering.md)): the model scores a page without
  history and reaches ROC AUC 0.89. A crawler that keeps history should add "days since the
  previous label" as a feature; it is the variable the page-only model cannot see.
* **For shoppers**: a product that wore a label last week and wears one again today is very
  unlikely to be cheaper than it was last week.

## 7. Limitations

* Readings twice a day: durations and gaps are accurate to about 12 hours, and a label missed in
  one reading would split a run in two. Short gaps (0 to 2 days) may partly be such splits; the
  effect is as strong for gaps of 2 to 30 days.
* "No earlier label" means none since collection started on 2 October; for the checked labels
  that is at least 25 days, so a few labels may have had a predecessor 25 to 30 days earlier.
* The real discount here is measured at the first reading of the run; the report uses the reading
  with the largest announced discount in Black Week. The two definitions agree on the direction.
* One season and five shops; the cadence is a property of each shop's promotion calendar and may
  change.
* Associations, not causal effects: the analysis shows how empty labels arise, not what a shop
  intended.
