# Business analysis: from a one-off study to a discount integrity monitor

The same data as the [research report](report.md), seen through a business analyst's work: what
the findings mean for each stakeholder, what to do about them, which KPIs to track, and the
requirements, process, costs and risks of turning the study into a service that runs every
promotion season. Numbers come from the report, the [data analysis](data-analysis.md) and the
[data science](data-science.md) documents.

## 1. Executive summary

**Situation.** Since 2023 an announced price reduction in Italy must be measured from the
seller's lowest price of the previous 30 days. Shoppers cannot see that price history, and checks
are done by hand.

**Complication.** On Black Friday 2026, across 882 discount labels in four online shops, the
median label promised 25% off and gave 2% against that benchmark. 77% of labels started above
the 30-day low. Only one product in seven was really cheaper than a month before; one in three
was more expensive.

**Resolution.** Two price readings a day from a polite collector are enough to check every label
automatically, at a running cost of a few euros a month. Recommended next steps:

1. Run the monitor in every promotion season, starting with the January sales.
2. Publish four KPIs per shop (label integrity, median real discount, real deal rate, basket
   change) instead of individual cases.
3. Focus attention on three practices the data detects reliably: raising prices inside the 30-day
   window before a label, counting "-N%" from a list price the shop does not charge, and showing a
   "lowest price in 30 days" below the price the discount is counted from.

## 2. Problem statement

| | |
|---|---|
| Problem | Discount labels are the main purchase trigger in promotion seasons, and shoppers cannot verify them. |
| Who is affected | Shoppers (overpaying for "deals"), honest retailers (competing against inflated labels), enforcers (limited capacity for manual checks). |
| Impact in this sample | 48% of labels gave no real saving; a basket of all products cost 3.0% more on Black Friday than at their lows of the month before. |
| Business question | Can label integrity be measured automatically, cheaply and defensibly, shop by shop, every season? |
| Answer from the pilot | Yes, for website prices, with the limits listed in section 10. |

## 3. Stakeholders

| Stakeholder | What they need to decide | What this analysis gives them |
|---|---|---|
| Shoppers | When and where to buy | Which shops' labels can be trusted; that the best prices are often outside Black Week |
| Consumer associations | Which shops and practices to campaign on | Per-shop KPI scorecard, reproducible evidence, examples |
| Enforcement authority (AGCM) | Where to look first with limited inspectors | Risk ranking of shops and practices, with the price history behind each label |
| Retailers: pricing and compliance | Whether their own labels are defensible before a campaign | The same check, run on their own price history before labels go live |
| Retailers: marketing | Whether honest pricing can be a differentiator | Evidence that integrity varies from 1% to 92% between shops |
| Media | A story that holds up | Numbers with method, uncertainty and limits |

## 4. Findings and what they mean

| Finding | Evidence | So what | For whom |
|---|---|---|---|
| Labels overstated discounts by about 20 points | median -25% announced, -2% real; sign test p < 0.001 | A label alone is a weak signal of a price cut | Shoppers, media |
| Integrity is a shop choice | label integrity 92% at Tigotà, 19% at Lookfantastic, 4% at Notino, 1% at Toys Center | Market-wide claims hide large differences; a per-shop scorecard is fairer and more useful | Associations, authority, retailers |
| Three detectable practices produce most gaps | 59% of labels followed a price rise of 10%+; 43% counted from a list price; 64% of Notino's labels showed a lower 30-day price on the same page | Checks can target practices, not only shops | Authority, compliance teams |
| Black Friday was not the cheapest moment | 14.6% of products cheaper than the month before, 34.3% more expensive; Toys Center's -20% promotions were all before Black Week | Shoppers gain more from timing than from labels | Shoppers |
| Labels still mean something | labelled products were 4 to 18 points cheaper than unlabelled ones relative to their own average price | The problem is the size and reference of the claim, not the existence of a price move | Retailers, authority |
| Automatic detection needs price history | a page-only model reaches AUC 0.91 in known shops but fails on an unseen shop | Monitoring must collect history; page snapshots are not enough | Anyone building a monitor |

## 5. Recommendations

| # | Recommendation | Owner | Impact | Effort |
|---|---|---|---|---|
| R1 | Run the monitor every promotion season (January sales, summer sales, Black Friday) with the same method, so shops can be compared over time | Consumer association | High | Low: the pipeline exists |
| R2 | Publish a per-shop KPI scorecard (section 6) instead of single cases | Consumer association, media | High | Low |
| R3 | Prioritise checks by risk: shops with label integrity under 50%, and labels showing a raise inside the window, a list-price "-N%" or a displayed 30-day price below the reference | Authority | High | Medium |
| R4 | Before a campaign, compute each SKU's 30-day low from the shop's own price log and block labels whose reference is above it | Retailer compliance | High: removes the issue at source | Low to medium |
| R5 | For shoppers: read the "lowest price in the last 30 days" line, distrust "-N%" with no previous price, and compare with the shop's own promotion calendar | Associations, media | Medium | Low |
| R6 | Retailers with high integrity (Tigotà in this sample) can use it in marketing | Retailer marketing | Medium | Low |

## 6. KPI framework

| KPI | Definition | Target or alert | Frequency | Source |
|---|---|---|---|---|
| Label integrity | % of checked labels whose reference price is not above the product's 30-day low (1% tolerance) | Alert under 50%; good above 90% | Each season, per shop | `exports/label_episodes.csv` |
| Median real discount | median of `1 - price / 30-day low` over checked labels | Compared with the median announced discount | Each season, per shop | same |
| Real deal rate | % of in-stock products cheaper than their lowest price of the month before the season | Context, no target | Daily during the season | `exports/daily_shop_kpis.csv` |
| Basket change | sum of season prices against the sum of month-before lows, same products | Negative is good for shoppers | Daily | same |
| Collection coverage | % of scheduled shop runs collected | At least 95% (pilot: 95.4%) | Daily | `data/health/` |

Pilot scorecard, Black Friday 2026 (query in [data analysis Q8](data-analysis.md#q8-kpi-scorecard)):

| Shop | Labelled on Black Friday | Labels checked | Label integrity | Median real discount | Real deal rate | Basket change |
|---|---:|---:|---:|---:|---:|---:|
| Lookfantastic | 93.8% | 206 | 19.4% | 0% | 60.5% | -8.5% |
| Notino | 56.4% | 341 | 3.8% | 0% | 27.3% | +2.6% |
| Euronics | 0% | 0 | | | 8.5% | +3.0% |
| Toys Center | 17.7% | 175 | 1.1% | 0% | 1.5% | +15.5% |
| Unieuro | 1.5% | 5 | | | 0% | +4.2% |
| Tigotà | 9.5% | 155 | 92.3% | 30% | 0% | +9.5% |

Unieuro's 5 labels are too few for an integrity figure.

## 7. Requirements for a discount integrity monitor

**Scope.** In: public website prices of selected shops, twice a day, before and during promotion
seasons; label checks against the 30-day low; KPI scorecard; evidence export per label. Out:
in-store prices, personalised or app-only prices, legal assessment.

| ID | User story | Acceptance criteria | Priority |
|---|---|---|---|
| U1 | As an analyst, I want every product's price recorded twice a day, so that a 30-day low exists for every label | 95% of scheduled runs collected; each run logged with counts by status | Must |
| U2 | As an analyst, I want every discount label checked against the 30-day low, so that I can report integrity per shop | Episodes with fewer than 25 history days excluded and counted; results reproducible from raw data with one command | Must |
| U3 | As an association lead, I want a per-shop scorecard with the KPIs in section 6, so that I can compare shops fairly | Scorecard regenerated daily; confidence intervals for shares and medians | Must |
| U4 | As an investigator, I want the full price history behind any label, so that I can verify a case before acting | Label-level export with dates, prices, reference, 30-day low and flags; link to the product page | Must |
| U5 | As an analyst, I want collection to stop when a shop refuses requests, so that the monitor stays lawful and polite | robots.txt honoured; at most one request every 5 seconds per shop; a shop is paused after three block signals | Must |
| U6 | As an association lead, I want an alert when a shop's integrity drops below 50% during a season | Alert within one day of the threshold being crossed | Should |
| U7 | As a shopper, I want to look up a product and see whether today's label is real | Public page with the product's history and the 30-day check | Could |
| U8 | As a retailer, I want to run the check on my own price log before a campaign | Checker runnable on a CSV of SKU, date, price | Could |

**Non-functional requirements.** No personal data stored; identified user agent; raw data kept
for at least one year so seasons can be compared; running cost under 20 euros a month; method
and code public.

## 8. Process

As-is: a manual check, usually after a complaint.

```mermaid
flowchart LR
    A[Complaint or news story] --> B[Inspector opens the product page]
    B --> C{Is there a price history?}
    C -- no --> D[Ask the retailer for records]
    D --> E[Weeks later: compare prices by hand]
    C -- screenshots --> E
    E --> F[One case decided]
```

To-be: a continuous monitor.

```mermaid
flowchart LR
    A[Collector, twice a day] --> B[Price log per shop and product]
    B --> C[Label check against the 30-day low]
    C --> D[KPI scorecard per shop]
    C --> E[Label-level evidence export]
    D --> F{Integrity under 50%?}
    F -- yes --> G[Alert: prioritise this shop]
    F -- no --> H[Publish scorecard]
    E --> I[Investigator verifies individual cases]
    G --> I
```

## 9. Cost and effort of the pilot

| Item | Pilot setup | Cost |
|---|---|---|
| Collection for 4 shops | GitHub Actions, scheduled twice a day | free for a public repository |
| Collection for 1 shop | small cloud server with a systemd timer | a few euros a month |
| Collection for 1 shop | a laptop woken on schedule | none |
| Storage | Parquet in Git, 32 MB for 61 days and 247,604 prices | free |
| Analysis | Python, DuckDB, pandas, scikit-learn, all open source | free |

The marginal cost of another season is the collector's running time. Adding a shop takes a check
of robots.txt and terms, a product list and, for some shops, a parser adjustment.

## 10. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A shop blocks the collector | Medium (happened once for a week) | Gaps in history | Polite collection, back-off and retry, coverage KPI; never route around a block |
| Terms of use forbid automated access | Medium | Legal and reputational | Check robots.txt and terms before adding a shop; collect only public prices |
| Products delisted or URLs changed mid-season | High | Lost history for some products | Track "not found" as a status; pin variant URLs; report coverage |
| Reading a list-price "-N%" as a price reduction | Medium | Contested findings | Report list-price labels separately (the integrity result holds without them: 68% above the 30-day low) |
| Naming shops is challenged | Medium | Reputational, legal | Measurement language, public method and data, no claims about legality |
| Two readings a day miss short promotions | Low | Measured gaps too small rather than too large | Document; add a third run in peak weeks if needed |

## 11. Roadmap

| Phase | When | Scope | Exit criterion |
|---|---|---|---|
| 1. Pilot | Oct to Dec 2026 (done) | 6 shops, 2,205 products, Black Friday | Report published, KPIs defined |
| 2. Second season | January 2027 sales | Same shops and method; KPI scorecard daily | Season-on-season comparison per shop |
| 3. Scale | Spring 2027 | 15 to 20 shops, more categories, alerts (U6) | Coverage at least 95% at the larger scale |
| 4. Public tool | Before Black Friday 2027 | Product lookup for shoppers (U7), retailer self-check (U8) | Used by at least one association or newsroom |

## 12. How the monitor itself would be judged

* Coverage of scheduled runs at least 95%.
* Every published number reproducible from raw data with one command.
* Findings not reversed after a retailer's review of the evidence.
* Adoption: the scorecard cited or used by at least one external organisation per season.
