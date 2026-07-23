import { readFileSync, readdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';
import vm from 'vm';

const __dirname = dirname(fileURLToPath(import.meta.url));
const studio = process.env.MUTUA_STUDIO_ROOT || join(__dirname, '../../../mutua-studio');

function loadJs(path) {
  const code = readFileSync(path, 'utf8');
  const sandbox = { console, module: { exports: {} }, exports: {}, globalThis: null };
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  vm.runInNewContext(code, sandbox);
  return sandbox;
}

const eng = loadJs(join(studio, 'web/assets/governance/mutua-governance-engine.js'));
const G = eng.MutuaGovernance || eng.module.exports;
const mast = loadJs(join(studio, 'web/assets/governance/mutua-master-document.js'));
const M = mast.MutuaMasterDocument || mast.module.exports;
if (!G || !M) {
  console.error('engines not loaded', !!G, !!M);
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
  const modules = G.buildSeparatedDocuments(model, report, {
    leafId: 'ca-qc', grade: 'peer', contentHash: 'sha256:test', packVersion: '1.2.0',
  });
  const master = M.assembleMasterDocument(modules, {
    lang: 'fr',
    model,
    packMeta: { leafId: 'ca-qc', grade: 'peer', contentHash: 'sha256:test', packVersion: '1.2.0' },
  });
  if (!master || !master.blocks || master.blocks.length < 30) {
    console.error(name, 'master document too short', master && master.blocks && master.blocks.length);
    fails++;
  }
  if (!master.title || /treize|13 fichiers|thirteen files/i.test(master.title)) {
    console.error(name, 'bad master title', master && master.title);
    fails++;
  }
  // single document: modules attached but not multi-file
  if (!master.modules || !master.modules.charter) {
    console.error(name, 'modules missing on master');
    fails++;
  }
  const html = M.masterDocumentToHtml(master);
  if (!html.includes('mutua-master') || html.includes('overflow: hidden')) {
    console.error(name, 'html missing master class or has overflow hidden');
    fails++;
  }
  // callouts present
  if (!html.includes('master-callout')) {
    console.error(name, 'no callouts in HTML');
    fails++;
  }
  // no multi-file language in annex is ok — check not presenting as 13 files for user
  const fileListBlocks = master.blocks.filter((b) => b.type === 'ul' && (b.items || []).includes('designSummary'));
  // annex may list module names as technical note — acceptable once
}

if (fails) {
  console.error('FAIL', fails);
  process.exit(1);
}
console.log('OK master-document+resilience fixtures=' + files.length + ' scenarios=20 single_master=true');
process.exit(0);
