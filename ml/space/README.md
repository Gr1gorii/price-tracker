---
title: Empty Discount Label Scorer
colorFrom: gray
colorTo: yellow
sdk: static
app_file: index.html
pinned: false
license: gpl-3.0
short_description: Does a discount label give a real saving? Scored in your browser.
---

# Empty discount label scorer

Fill in what a product page shows (price, crossed-out price or -N% badge, the shop's own "lowest
price in 30 days") and get the probability that the announced discount gives no real saving
against the product's lowest price of the previous 30 days, the reference the EU Omnibus rule
(Italy: art. 17-bis Codice del Consumo) requires.

The classifier (scikit-learn gradient boosting, 300 trees) was trained on 882 Black Week 2026
labels from Italian online shops; grouped cross-validation ROC AUC 0.886. It is exported to JSON
and runs in the browser: nothing typed on the page is sent anywhere, and CI checks that the page
gives the same probabilities as the Python model. A triage tool for the shops it was trained on,
not a verdict on a single label.

Source, data, evaluation and limits: https://github.com/Gr1gorii/price-tracker
(docs/ml-engineering.md). This Space is deployed from that repository by GitHub Actions; the same
model also runs as a FastAPI service in Docker from the repository.
