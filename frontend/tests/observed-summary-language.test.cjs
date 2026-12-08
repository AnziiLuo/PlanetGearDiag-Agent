const test = require("node:test");
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const path = require("node:path");

const moduleUrl = pathToFileURL(path.join(__dirname, "../src/components/messages/observedSummary.ts")).href;
const labelsModuleUrl = pathToFileURL(path.join(__dirname, "../src/lib/hypothesisLabels.ts")).href;

test("deterministic observation summaries switch language without changing values", async () => {
  const { summarizeObserved } = await import(moduleUrl);
  const observation = {
    classified_peaks: [{}, {}],
    unclassified_peaks: [{}],
    unexplained_energy_flag: true,
    frequency_resolution_hz: 0.25,
    refined_speed_scale: 1.01,
  };
  const zh = summarizeObserved("spectral_recon", observation, "zh");
  const en = summarizeObserved("spectral_recon", observation, "en");
  assert.match(zh.summary, /全谱侦察/);
  assert.match(en.summary, /Full-spectrum survey/);
  assert.match(zh.summary, /2/);
  assert.match(en.summary, /2/);
  assert.match(en.dataLine, /0.25/);
  assert.doesNotMatch(en.summary, /[\u4e00-\u9fff]/);
});

test("hypothesis labels localize canonical snake_case IDs in zh and en", async () => {
  const { formatHypothesisLabel } = await import(labelsModuleUrl);
  assert.equal(
    formatHypothesisLabel("input_shaft_or_sun_geometric_deviation", "zh", { compact: true }),
    "输入轴/太阳轮偏差",
  );
  assert.equal(
    formatHypothesisLabel("input_shaft_or_sun_geometric_deviation", "en", { compact: true }),
    "Sun/Shaft Geometry",
  );
  assert.equal(
    formatHypothesisLabel("planet_load_sharing_inequality", "zh"),
    "行星间载荷分配不均",
  );
  assert.equal(
    formatHypothesisLabel("custom_bearing_wear", "en"),
    "Custom Bearing Wear",
  );
});
