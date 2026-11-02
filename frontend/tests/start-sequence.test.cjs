const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

// Exercise the actual orchestration code with HTTP boundaries stubbed out.
function loadSequence() {
  const requests = [];
  const started = [];
  const mocks = {
    "@/api/assets": { createAsset: async () => { throw new Error("Unexpected asset creation"); } },
    "@/api/signals": { uploadSignal: async () => { throw new Error("Unexpected upload"); } },
    "@/api/sessions": { startSession: async () => ({ session_id: `DS_${requests.length}` }) },
    "@/api/agentic": {
      createAgenticRun: async (payload) => {
        requests.push(payload);
        return { agent_run_id: `RUN_${requests.length}` };
      },
      startAgenticRun: async (runId) => { started.push(runId); },
    },
  };
  const filename = path.join(__dirname, "../src/lib/startSequence.ts");
  const compiled = ts.transpileModule(readFileSync(filename, "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const module = { exports: {} };
  vm.runInNewContext(compiled, {
    module, exports: module.exports,
    require: (id) => { assert.ok(id in mocks, `Unexpected import: ${id}`); return mocks[id]; },
  }, { filename });
  return { ...module.exports, requests, started };
}

const config = {
  gear: { mode: "reuse", assetId: "ASSET_1" },
  signal: { mode: "reuse", signalId: "SIGNAL_1" },
  goal: "Inspect the gearbox",
};

test("English selection is sent before starting the run", async () => {
  const { runStartSequence, requests, started } = loadSequence();
  const result = await runStartSequence({ ...config, reportLanguage: "en" });
  assert.equal(requests[0].report_language, "en");
  assert.equal(requests[0].session_id, result.session_id);
  assert.equal(started[0], result.agent_run_id);
});

test("a later language choice only applies to the next run", async () => {
  const { runStartSequence, requests } = loadSequence();
  await runStartSequence(config);
  await runStartSequence({ ...config, reportLanguage: "en" });
  assert.equal(requests[0].report_language, "zh");
  assert.equal(requests[1].report_language, "en");
  assert.notEqual(requests[0].session_id, requests[1].session_id);
});

test("validation errors follow the chosen language before any request", async () => {
  const { runStartSequence, requests } = loadSequence();
  await assert.rejects(runStartSequence({ ...config, goal: "", reportLanguage: "en" }), /Enter a diagnostic objective/);
  await assert.rejects(runStartSequence({ ...config, goal: "", reportLanguage: "zh" }), /请填写诊断目标/);
  assert.equal(requests.length, 0);
});
