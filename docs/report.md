# Were Black Friday 2026 discounts in Italy real?

Evidence from 247,604 prices of 2,205 products in six Italian online shops, collected twice a day
from 2 October to 1 December 2026.

Hryhorii Klymenko, December 2026. Code, raw data and every number in this report are in this
repository; [section 9](#9-reproduce) shows how to rebuild them. The same data is also analysed as
[SQL and KPIs](data-analysis.md), [statistical models](data-science.md) and
[business recommendations](business-analysis.md).

## Summary

* **The typical label overstated the discount by about 20 points.** Of 882 Black Week discount
  labels (20 November to 1 December), the median announced a 25% discount. Measured from each
  product's lowest price of the previous 30 days, the benchmark EU law sets for price
  reductions, the median real discount was 2.0% (95% CI 0.0 to 4.6).
* **77% of labels started from a price above the 30-day low** (95% CI 74 to 80), and 48% gave no
  real discount at all. Of 507 products whose announced and real discounts differed, 500 had
  the announced discount higher (sign test, p < 10<sup>-100</sup>).
* **Shops behaved very differently.** At Toys Center 99% of labels started above the 30-day
  low, at Notino 96%, at Lookfantastic 81%, at Tigotà 8%. Tigotà's median label said -30% and
  gave -30%. Euronics announced no reductions at all.
* **Prices alone tell the same story.** On Black Friday 14.6% of 1,903 products in stock were
  cheaper than at their lowest point between 21 October and 19 November; 34.3% were more
  expensive. A basket of all of them cost 3.0% more than at those lows.
* **The best prices were not on Black Friday.** Toys Center's lowest prices came on three
  "-20% on almost everything" promotions in October and early November, none in Black Week.
  Lookfantastic's real cuts ran from Thursday 26 to Monday 30 November. Tigotà cut prices only
  on 1 December. Cyber Monday added nothing.
* **The results are robust** to the tolerance used to compare prices, to the amount of history
  required, to counting out-of-stock prices and to excluding labels based on list prices.

These are measurements of public prices, not legal findings. Whether a given label breaks the
rule is for the authorities and the courts to decide.

## 1. Question and benchmark

Since the EU Omnibus Directive (2019/2161), a seller who announces a price reduction must state
the prior price, defined as the lowest price it applied in the 30 days before the reduction.
In Italy this is article 17-bis of the Codice del Consumo, in force since 2023. Comparisons with
a brand's recommended price are a separate practice, outside the 30-day rule but still subject to
the ban on misleading practices.

The study asks three questions:

1. How far are Black Friday discount labels from the 30-day benchmark, overall and by shop?
2. Independently of labels, were products cheaper in Black Week than in the month before?
3. When, if ever, did prices really drop?

## 2. Data

### 2.1 Shops and products

| Shop | Category | Products | Requests | Prices collected | Success | Runs collected |
|---|---|---:|---:|---:|---:|---:|
| Euronics | electronics 265, appliances 230, LEGO 211 | 706 | 81,771 | 81,771 | 100.0% | 119 of 121 |
| Lookfantastic | beauty | 273 | 32,760 | 32,739 | 99.9% | 119 of 121 |
| Notino | beauty | 349 | 41,882 | 39,424 | 94.1% | 117 of 121 |
| Tigotà | beauty | 320 | 38,400 | 37,829 | 98.5% | 119 of 121 |
| Toys Center | toys | 347 | 38,190 | 33,712 | 88.3% | 100 of 121 |
| Unieuro | LEGO | 210 | 22,275 | 22,129 | 99.3% | 107 of 109 |
| **Total** | | **2,205** | **255,278** | **247,604** | **97.0%** | **681 of 714** |

Shops were included only after checking robots.txt and terms of use. Douglas, Sephora and
Limoni/La Gardenia answered robots.txt with 403 and were left out before collection started.
No shop was added or dropped because of its results.

Products were picked in early October from each shop's sitemaps and category pages, up to
roughly 700 per shop (one request every 5 seconds limits how many fit in a run). They are not a
random sample of each catalogue: they lean towards popular, branded products. Failed requests
are mostly products that were delisted during the study (Toys Center, Tigotà) and a week in
October when Toys Center refused requests and the collector backed off (figure 8).

![Collection runs](figures/fig8_collection_coverage.png)

*Figure 8. Every scheduled collection run per shop. 681 of 714 runs arrived (95.4%).*

### 2.2 Collection

A Python collector read every product page twice a day, at 08:00 and 20:00 Rome time. From the
page's schema.org data (CSS selectors as fallback) it stored the price, availability, and any
displayed previous price, recommended price, percentage and "lowest price in the last 30 days".
Three runners shared the work: GitHub Actions for four shops, a small cloud server for Toys
Center and a laptop for Notino. Each run wrote one Parquet file per shop and a health report,
committed to this repository.

The collector respects robots.txt (including wildcard rules), waits at least 5 seconds between
requests to a shop, identifies itself in its user agent, never logs in and never solves CAPTCHAs.
After three block signals in a run it stops the shop and retries at a later run. Only product
fields are stored.

## 3. Method

### 3.1 Definitions

* **Discount label**: a displayed previous price above the current price, or a displayed "-N%".
  A recommended price shown on its own (Euronics) is not a label.
* **Label episode**: consecutive observations of one product showing the same reference price
  (within 1%). Missed runs do not break an episode; an observation without a label does. Each
  episode is checked once, on the day it starts, because the law counts the 30 days from the
  start of the reduction. Episodes starting between 20 November and 1 December are analysed.
* **Reference price**: the displayed previous price or, when only "-N%" is shown, the implied
  price `price / (1 - N%)`. At Lookfantastic and Toys Center the implied price is the brand's
  list price (43% of all labels).
* **30-day low**: the lowest in-stock price observed for the product in the 30 days before the
  episode started. With two observations a day this is an upper bound of the true minimum, so
  the measured gap between label and reality is, if anything, too small.
* **Real discount**: `1 - price / 30-day low`. Negative means the product cost more than at its
  30-day low.
* **Eligible episode**: at least 25 distinct days with an observation in the 30-day window.
  Of 1,101 episodes in Black Week, 882 from 684 products were eligible.
* **Flags**: *reference above the 30-day low* (by more than 1%); *price bump* (a price at least
  10% above the preceding minimum inside the window); and, where the shop displays its own
  "lowest price in 30 days", whether that price is below the reference the label counts from.

### 3.2 The shopper's view

A second measure ignores labels. For each in-stock product, the lowest price of a day is
compared with its lowest in-stock price between 21 October and 19 November, the 30 days before
Black Week. Cheaper and more expensive mean a difference of more than 1%. The basket measure
compares the sum of the day's prices with the sum of the same products' lows.

### 3.3 Inference

Episodes are not independent: one product can have several. Intervals for medians and shares of
episodes are 95% percentile intervals from a cluster bootstrap that resamples products (2,000
draws, fixed seed). The gap between announced and real discount is tested with a two-sided sign
test on one value per product, the mean gap of its episodes. Shares of products in the shopper's
view use Wilson intervals.

### 3.4 Pre-registration

Five hypotheses with their windows and pass or fail thresholds were written down on
4 November 2026, before any Black Friday data existed ([hypotheses.md](hypotheses.md)). They are
reported in section 5.7 whatever the outcome.

## 4. Results: labels against the 30-day benchmark

### 4.1 Announced and real discounts

| Shop | Labels | Products | Announced, median | Real, median (95% CI) | Reference above 30-day low (95% CI) | Real 0% or worse | Products with announced > real | Sign test p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Lookfantastic | 206 | 180 | 30% | 0.0% (0.0 to 6.4) | 80.6% (74.6 to 85.8) | 53.4% | 144 of 147 | < 0.001 |
| Toys Center | 175 | 162 | 25% | 0.0% (0.0 to 0.0) | 98.9% (97.1 to 100) | 65.7% | 160 of 160 | < 0.001 |
| Notino | 341 | 191 | 20% | 0.0% (-0.4 to 1.6) | 96.2% (94.0 to 98.2) | 55.1% | 183 of 184 | < 0.001 |
| Tigotà | 155 | 146 | 30% | 30.0% (30.0 to 30.0) | 7.7% (4.0 to 11.9) | 4.5% | 12 of 13 | 0.006 |
| Unieuro | 5 | 5 | 10% | 10.0% | 1 of 5 | 1 of 5 | | |
| **All** | **882** | **684** | **25%** | **2.0% (0.0 to 4.6)** | **77.1% (74.1 to 80.0)** | **47.7%** | **500 of 507** | **< 0.001** |

![Announced vs real discount](figures/fig1_announced_vs_real.png)

*Figure 1. Median announced and real discount per shop, with 95% bootstrap intervals.*

Three of the four shops with labels show the same picture: a round announced discount and a
median real discount of zero. At Tigotà the label and the price history agree for 92% of labels.
Euronics showed only the brand's recommended price, never a reduction, and is absent from this
part. Unieuro had too few labels to say anything.

By category, toys stand out: 96.7% of toy labels started above the 30-day low, against 72.1% in
beauty. The difference is mostly a difference between shops: 175 of the 180 toy labels come from Toys
Center.

### 4.2 The full distribution

![Distribution of real discounts](figures/fig2_real_discount_distribution.png)

*Figure 2. Real discount of every label. The orange line is the shop's median announced
discount.*

The medians hide two different patterns. At Toys Center the mass sits at exactly zero: the
label price was the price of the previous weeks. At Notino it sits between 0% and 7%, far from
the announced 20%, with a long tail of labels on products that had become more expensive. At
Lookfantastic there is a second cluster
around -14%: 55 labels that changed from -30% to -20% on 1 December. The price went up by 14%
overnight, and the product still carried a discount label. Tigotà's labels cluster
at the announced -30%.

### 4.3 How a label ends up above the 30-day low

![Label flags](figures/fig3_label_flags.png)

*Figure 3. Share of labels with each flag.*

Three mechanisms appear in the data, and they overlap:

* **Raise, then cut.** 59% of all labels followed a price at least 10% above the preceding
  minimum within the 30-day window (Toys Center 98%, Lookfantastic 74%, Notino 54%).
* **Counting from the list price.** At Lookfantastic and Toys Center every label is a "-N%"
  counted from the brand's list price. Excluding those labels, 68% of the remaining ones still
  started above the 30-day low (section 6).
* **A lower 30-day price on the same page.** Notino and Toys Center display their own "lowest
  price in the last 30 days". In 64% of Notino's labels and 100% of Toys Center's, that displayed
  price was below the reference the label was counted from.

### 4.4 One example

![Example product](figures/fig7_example_product.png)

*Figure 7. Mario Badescu Drying Lotion at notino.it. The price was EUR 13.40 from 20 October to
1 November and rose to EUR 20.50 on 3 November. From 4 November it was labelled -15%, and -20%
from the evening of 16 November. On Black Friday it cost EUR 15.12, 13% more than its 30-day
low, which the same page displayed.*

## 5. Results: prices, independent of labels

### 5.1 Cheaper than the month before?

| Shop | Products | Cheaper (95% CI) | Same | More expensive (95% CI) | Median cut | Median rise | Basket |
|---|---:|---:|---:|---:|---:|---:|---:|
| Lookfantastic | 243 | 60.5% (54.2 to 66.4) | 35.8% | 3.7% (2.0 to 6.9) | 6.7% | 7.7% | -8.5% |
| Notino | 271 | 27.3% (22.3 to 32.9) | 33.6% | 39.1% (33.5 to 45.0) | 6.1% | 9.0% | +2.6% |
| Euronics | 609 | 8.5% (6.6 to 11.0) | 69.0% | 22.5% (19.4 to 26.0) | 10.6% | 12.2% | +3.0% |
| Toys Center | 268 | 1.5% (0.6 to 3.8) | 12.7% | 85.8% (81.1 to 89.5) | 20.0% | 25.0% | +15.5% |
| Unieuro | 206 | 0.0% (0.0 to 1.8) | 83.5% | 16.5% (12.1 to 22.2) | | 19.1% | +4.2% |
| Tigotà | 306 | 0.0% (0.0 to 1.2) | 55.6% | 44.4% (39.0 to 50.0) | | 41.4% | +9.5% |
| **All** | **1,903** | **14.6% (13.0 to 16.2)** | **51.2%** | **34.3% (32.2 to 36.4)** | **6.7%** | **25.0%** | **+3.0%** |

*Black Friday (27 November) lowest in-stock price against the lowest in-stock price of
21 October to 19 November. Cyber Monday gives the same overall picture: 14.2% cheaper, 34.1%
more expensive.*

![Black Friday vs the month before](figures/fig4_black_friday_vs_month_before.png)

*Figure 4. Black Friday price against the lowest price of the month before.*

Lookfantastic is the only shop where most products were cheaper. Euronics, which announced no
reductions, still cut 8.5% of its products. At Toys Center and Tigotà a large share of products
were more expensive than a few weeks earlier, because their promotions ran outside Black Week.

### 5.2 When prices really dropped

![Daily real deals](figures/fig5_daily_real_deals.png)

*Figure 5. Share of products cheaper than at any time in the month before, by day.*

![Price index](figures/fig6_price_index.png)

*Figure 6. Median product price relative to its own median of 5 October to 15 November.*

* **Lookfantastic** built up from 22 November, reached 58% to 60% of products cheaper from
  Thursday 26 to Monday 30 November, and dropped to 16% on 1 December.
* **Notino** rose gradually from 10% to 27%. Its price index fell from early November, when its
  campaign started.
* **Toys Center** ran three promotions with the median price at -20% (5 to 7 October, 9 to 11
  and 16 to 18 November), all before Black Week. During Black Week its price index stayed at its
  usual level and only 1% to 5% of products were cheaper than in the month before.
* **Tigotà** had no product cheaper than in the month before during Black Week, then 37% on
  1 December when a new promotion started.
* **Cyber Monday** (30 November) did not differ from the weekend before it in any shop.

### 5.3 Pre-registered hypotheses

| | Question | Result | What the data showed |
|---|---|---|---|
| H1 | Would LEGO's shared recommended price at Euronics and Unieuro break apart in Black Week? | inconclusive | Equal prices on 75.0% of set-days against 70.5% at baseline; neither prediction met its threshold. |
| H2 | Would one chain follow the other's LEGO price cuts? | descriptive only | 2 one-sided cuts in Black Week, below the 20 needed to test. |
| H3 | Would the end of Tigotà's October promotion inflate Black Friday reference prices? | descriptive only | Tigotà started no discount between 20 and 29 November. |
| H4 | Do always-labelled products give smaller real discounts than rarely labelled ones? | descriptive only | Lookfantastic: -14.3% against 30.0% median real discount. Tigotà: 30.0% for both. Only two shops qualified. |
| H5 | Are labels more honest in shops that display their own 30-day price? | descriptive only | 71.3% against 77.9% of labels above the 30-day low; too few shops in one group. |

Most pre-registered tests could not be run because the shops did less than expected (no LEGO
price war, no Tigotà discounts in the test window). They are reported as written.

## 6. Robustness

| Variant | Labels | Real, median | Reference above 30-day low | Real 0% or worse | Lookfantastic | Toys Center | Notino | Tigotà |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline: tolerance 1%, 25 history days, in-stock prices | 882 | 2.0% | 77.1% | 47.7% | 80.6% | 98.9% | 96.2% | 7.7% |
| Reference tolerance 0.5% | 882 | 2.0% | 77.1% | 47.7% | 80.6% | 98.9% | 96.2% | 7.7% |
| Reference tolerance 2% | 882 | 2.0% | 76.9% | 47.7% | 80.1% | 98.9% | 96.2% | 7.7% |
| Reference tolerance 5% | 882 | 2.0% | 76.8% | 47.7% | 79.6% | 98.9% | 96.2% | 7.7% |
| At least 20 history days | 984 | 2.7% | 76.6% | 47.5% | 82.8% | 98.9% | 90.7% | 7.6% |
| At least 28 history days | 836 | 1.7% | 75.8% | 48.3% | 78.3% | 98.8% | 96.0% | 7.7% |
| Out-of-stock prices count too | 885 | 1.7% | 77.5% | 48.5% | 81.2% | 100.0% | 96.2% | 7.7% |
| Only crossed-out previous prices (no list-price %) | 501 | 5.0% | 68.1% | 39.1% | | | 96.2% | 7.7% |

*The last four columns are the share of labels with the reference above the 30-day low.*

| Shopper's view variant | Products | Cheaper | More expensive |
|---|---:|---:|---:|
| Baseline: month before = 21 Oct to 19 Nov, threshold 1% | 1,903 | 14.6% | 34.3% |
| Threshold 0.5% | 1,903 | 14.7% | 34.5% |
| Threshold 2% | 1,903 | 14.2% | 33.8% |
| Month before = 14 Oct to 13 Nov | 1,897 | 19.3% | 33.8% |

No variant changes a conclusion. The largest movement comes from excluding list-price labels,
which removes the two shops with the highest shares and still leaves 68% of labels above the
30-day low.

## 7. Conclusions

1. In this sample, a Black Friday discount label in Italy was a weak signal of a real price cut.
   The median label promised 25% and delivered 2% against the product's own recent prices.
2. The gap is concentrated in specific practices that the data can see: raising prices inside the
   30-day window before labelling, counting from a list price the shop does not charge, and
   showing a "lowest price in 30 days" lower than the price the discount is counted from.
3. Compliance is a shop choice, not a fact of the market: Tigotà's labels matched the 30-day
   benchmark in 92% of cases, Toys Center's in about 1%.
4. For shoppers, the label carried less information than the calendar. Real cuts happened on
   shop-specific dates, several of them outside Black Week, and Cyber Monday added nothing.
5. Two price observations a day for two months, from a polite collector, are enough to audit
   discount claims at scale and could be run continuously by a consumer organisation.

## 8. Limitations

* **Sample.** Six shops and 2,205 products chosen from sitemaps and category pages, not a random
  sample of Italian e-commerce. Shops that blocked robots.txt access are missing, and they may
  behave differently.
* **Prices seen.** Website prices only: in-store prices, app coupons, loyalty prices and
  discount codes are not observed. Notino's separate promo-code percentages were not collected.
* **Time resolution.** Two snapshots a day. A lower price that lasted only hours is missed,
  which makes the measured gaps conservative rather than inflated.
* **History.** The 30-day low comes from my own observations. Gaps in collection (figure 8)
  shrink the window; episodes with fewer than 25 days of history are excluded, and section 6
  shows the results do not depend on that threshold.
* **Legal interpretation.** Labels counted from a recommended or list price are not price
  reductions in the strict sense of the rule, and special cases (progressive reductions, new
  products, perishable goods) exist. The analysis reports what labels and prices show and keeps
  the list-price question visible (section 6); it makes no legal determination.
* **Pre-registration.** Only the five hypotheses in section 5.3 were fixed in advance. The other
  analyses were designed before Black Friday but are exploratory.

## 9. Reproduce

```bash
uv sync
uv run bfp check --from 2026-11-20 --to 2026-12-01   # label episodes -> reports/episodes.csv
uv run bfp hypotheses                                # pre-registered tests -> reports/hypotheses.md
uv run python scripts/report.py                      # statistics -> docs/report_numbers.json, figures -> docs/figures/
```

Raw observations are in `data/observations/` (Parquet, one file per run and shop), run health
in `data/health/`. The checker is `src/bfp/compliance.py`, the hypotheses `src/bfp/hypotheses.py`.
All numbers in this report are in [report_numbers.json](report_numbers.json).
