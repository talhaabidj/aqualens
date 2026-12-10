// Compares the pipeline SCI that Impact Framework computed (if-run output) with the one
// ci/green_report.py reported. Usage: node ci/impact_check.cjs <report.json> <if-run output .yaml>
// Exit 0 when they agree within 0.5 %, 3 (a warning in CI) when they do not.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const { execSync } = require("node:child_process");

// js-yaml ships with Impact Framework; load it from the global install.
const root = execSync("npm root -g").toString().trim();
const yaml = require(path.join(root, "@grnsft/if/node_modules/js-yaml"));

const [reportPath, outputPath] = process.argv.slice(2);
let report, computed;
try {
  report = JSON.parse(fs.readFileSync(reportPath, "utf8"));
  const output = yaml.load(fs.readFileSync(outputPath, "utf8"));
  const aggregated = output.tree.aggregated;
  computed = (Array.isArray(aggregated) ? aggregated[0] : aggregated).carbon;
  if (typeof computed !== "number") throw new Error("no aggregated carbon in the output");
} catch (error) {
  console.log(`could not read the Impact Framework result: ${error.message}`);
  process.exit(3); // a warning: the cross-check could not run, nothing is known to be wrong
}
const reported = report.sci_g_per_pipeline;
const gap = Math.abs(computed - reported) / Math.max(reported, 1e-12);
const ok = gap <= 0.005;
const md =
  "#### SCI recomputed with Impact Framework\n\n" +
  `Impact Framework (GSF, \`if-run\`, builtins Divide, Multiply, Sum, Sci): **${computed.toFixed(6)} gCO₂e** ` +
  `per pipeline; reported: ${reported} gCO₂e; difference ${(gap * 100).toFixed(3)} % ` +
  `(${ok ? "agree" : "DISAGREE"}).\n`;
fs.writeFileSync(path.join(path.dirname(outputPath), "impact.md"), md);
console.log(md);
process.exit(ok ? 0 : 3);
