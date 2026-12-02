/* Scores a discount label in the browser with the model exported by bfp.ml.export.
 *
 * features() is the JavaScript twin of bfp.ml.features.build, and score() walks the exported
 * trees the way scikit-learn's HistGradientBoostingClassifier does. CI runs check.js, which
 * compares these probabilities with the Python model on every training label.
 * Works as a plain <script> (window.BFPScorer) and as a CommonJS module (require).
 */
(function (root) {
  "use strict";

  function num(v) {
    if (v === null || v === undefined || v === "") return NaN;
    var x = Number(v);
    return Number.isFinite(x) ? x : NaN;
  }

  function features(page) {
    var price = num(page.price), prev = num(page.previous_price), pct = num(page.discount_pct), low = num(page.low30_shown);
    if (!(price > 0)) throw new Error("price must be positive");
    var byPrev = prev > price * 1.005;
    var byPct = !byPrev && pct > 0 && pct < 100;
    var ref = byPrev ? prev : byPct ? price / (1 - pct / 100) : NaN;
    var claimed = byPrev ? (1 - price / prev) * 100 : byPct ? pct : NaN;
    var shows = !Number.isNaN(low) && low > 0;
    var f = {
      claimed: claimed,
      list_price_based: byPct ? 1 : 0,
      shows_low30: shows ? 1 : 0,
      low30_to_price: shows ? low / price : 0,
      low30_to_ref: shows ? low / ref : 0,
      price: price,   // the export turns splits on log(price) into splits on the price
      shop: String(page.shop).toLowerCase().trim(),
      category: String(page.category).toLowerCase().trim(),
      has_label: byPrev || byPct
    };
    if (!f.has_label) {
      ["claimed", "list_price_based", "shows_low30", "low30_to_price", "low30_to_ref", "price"].forEach(function (k) { f[k] = NaN; });
    }
    return f;
  }

  function vector(model, f) {
    var x = model.numeric.map(function (k) { return f[k]; });
    Object.keys(model.categories).forEach(function (col) {
      model.categories[col].forEach(function (c) { x.push(f[col] === c ? 1 : 0); });
    });
    return x;
  }

  function rawScore(model, x) {
    var s = model.baseline;
    for (var k = 0; k < model.trees.length; k++) {
      var t = model.trees[k], i = 0;
      while (t.feature[i] >= 0) {
        var v = x[t.feature[i]];
        if (Number.isNaN(v)) i = t.missing_left[i] ? t.left[i] : t.right[i];
        else i = v <= t.threshold[i] ? t.left[i] : t.right[i];
      }
      s += t.value[i];
    }
    return s;
  }

  /* Same fields and wording as POST /score in bfp.ml.serve. */
  function score(model, page) {
    var f = features(page);
    if (!f.has_label) throw new Error("previous price must be above the price, or a discount % must be given");
    var p = 1 / (1 + Math.exp(-rawScore(model, vector(model, f))));
    var warnings = [];
    if (model.categories.shop.indexOf(f.shop) < 0) warnings.push("unknown shop: the model has not seen this shop and its probabilities are not calibrated for it");
    if (model.categories.category.indexOf(f.category) < 0) warnings.push("unknown category");
    if (f.claimed > 70) warnings.push("announced discount above the training range");
    var low = num(page.low30_shown), rule = null;
    if (low > 0) {
      rule = low <= num(page.price) * 1.005
        ? "the page's own 30-day low is at or below today's price: no real saving"
        : "the page's own 30-day low is above today's price";
    }
    return {
      probability_empty: p,
      decision: p >= model.threshold ? "likely empty" : "likely real",
      threshold: model.threshold,
      model_version: model.version,
      claimed: f.claimed,
      warnings: warnings,
      shop_rule: rule
    };
  }

  var api = { features: features, score: score };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.BFPScorer = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
