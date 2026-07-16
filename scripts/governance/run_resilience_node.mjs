import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';
import vm from 'vm';

const __dirname = dirname(fileURLToPath(import.meta.url));
const studio = process.env.MUTUA_STUDIO_ROOT || join(__dirname, '../../../mutua-studio');
const enginePath = join(studio, 'web/assets/governance/mutua-governance-engine.js');
const code = readFileSync(enginePath, 'utf8');
const sandbox = { console, module: { exports: {} }, exports: {} };
sandbox.globalThis = sandbox;
sandbox.window = sandbox;
vm.runInNewContext(code, sandbox);
const G = sandbox.MutuaGovernance || sandbox.module.exports;
if (!G) {
  console.error('engine not loaded');
  process.exit(1);
}

const fixDir = join(studio, 'fixtures/governance');
const files = readdirSync(fixDir).filter((f) => f.startsWith('fixture-') && f.endsWith('.json'));
let fails = 0;
const expectContradiction = {
  'fixture-delegation-conflict': 'DELEGATION_VS_RESERVED',
  'fixture-quorum-collapse': 'QUORUM_PROTECTED_BELOW_ORDINARY',
  'fixture-mission-capture': 'BOARD_SELF_LIMIT_AMENDMENT',
  'fixture-policy-vs-charter': 'POLICY_AT_CONSTITUTIONAL_LEVEL',
  'fixture-dissolution': 'DISSOLUTION_NO_ASSET_RULE',
  'fixture-due-process-gaps': 'EMERGENCY_NO_RATIFICATION',
};

for (const f of files) {
  const model = JSON.parse(readFileSync(join(fixDir, f), 'utf8'));
  const report = G.runResilience(model);
  const name = f.replace(/\.json$/, '');
  if (report.scenarios.length < 20) {
    console.error(name, 'expected 20 scenarios, got', report.scenarios.length);
    fails++;
  }
  const codes = new Set(report.contradictions.map((c) => c.code));
  if (expectContradiction[name] && !codes.has(expectContradiction[name])) {
    console.error(name, 'expected contradiction', expectContradiction[name], 'got', [...codes]);
    fails++;
  }
  if (name === 'fixture-simple-coop') {
    const covered = report.scenarios.filter((s) => s.status === 'COVERED').length;
    if (covered < 8) {
      console.error(name, 'expected many COVERED, got', covered);
      fails++;
    }
  }
  // power distribution
  const dist = G.powerDistributionView(model);
  if (!dist.assembly && !dist.board) {
    console.error(name, 'empty power distribution');
    fails++;
  }
  const docs = G.buildSeparatedDocuments(model, report, { leafId: 'qc', grade: 'S2', contentHash: 'sha256:test' });
  if (!docs.charter || !docs.powerMatrix || !docs.resilienceReport || !docs.provenance) {
    console.error(name, 'separated documents incomplete');
    fails++;
  }
}

if (fails) {
  console.error('FAIL', fails);
  process.exit(1);
}
console.log('OK resilience-scenario-runner fixtures=' + files.length + ' scenarios=20');
process.exit(0);
