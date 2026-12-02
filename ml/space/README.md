---
title: Empty Discount Label Scorer
colorFrom: gray
colorTo: yellow
sdk: docker
app_port: 8000
pinned: false
license: gpl-3.0
short_description: Does a discount label give a real saving? A model API.
---

# Empty discount label scorer

FastAPI service that scores a discount label from what a product page shows: the probability that
the announced discount gives no real saving against the product's lowest price of the previous
30 days, the reference the EU Omnibus rule (Italy: art. 17-bis Codice del Consumo) requires.

Open `/docs` and try `POST /score`:

```json
{"shop": "notino", "category": "beauty", "price": 15.12, "previous_price": 18.90, "low30_shown": 13.40}
```

Trained on 882 Black Week 2026 labels from Italian online shops; grouped cross-validation ROC AUC
0.886. The model is a triage tool for the shops it was trained on, not a verdict on a single label.

Source, data, evaluation and limits: https://github.com/Gr1gorii/price-tracker
(docs/ml-engineering.md). This Space is deployed from that repository by GitHub Actions.
