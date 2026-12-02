/* Checks that scorer.js gives the Python model's probabilities.
 *
 *   uv run --group ml python -m bfp.ml.export --out build/model.json --parity build/parity.json
 *   node ml/space/check.js build/model.json build/parity.json
 */
"use strict";
const fs = require("fs");
const path = require("path");
const { score } = require(path.join(__dirname, "scorer.js"));

const [modelPath, parityPath] = process.argv.slice(2);
if (!modelPath || !parityPath) {
  console.error("usage: node check.js <model.json> <parity.json>");
  process.exit(2);
}
const model = JSON.parse(fs.readFileSync(modelPath, "utf8"));
const { pages, expected } = JSON.parse(fs.readFileSync(parityPath, "utf8"));

let worst = 0, flips = 0;
pages.forEach((page, i) => {
  const p = score(model, page).probability_empty;
  worst = Math.max(worst, Math.abs(p - expected[i]));
  if ((p >= model.threshold) !== (expected[i] >= model.threshold)) flips += 1;
});
console.log(`${pages.length} labels, largest difference ${worst.toExponential(2)}, decisions changed ${flips}`);
if (pages.length === 0 || worst > 1e-9 || flips > 0) process.exit(1);
