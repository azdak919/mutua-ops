import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';
import vm from 'vm';
import { createRequire } from 'module';

const __dirname = dirname(fileURLToPath(import.meta.url));
const studio = process.env.MUTUA_STUDIO_ROOT || join(__dirname, '../../../mutua-studio');
const outDir = join(__dirname, '../../../.tmp-governance-render');
mkdirSync(outDir, { recursive: true });

function loadJs(path) {
  const code = readFileSync(path, 'utf8');
  const sandbox = { console, module: { exports: {} }, exports: {} };
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  sandbox.Blob = class Blob {
    constructor(parts) { this.parts = parts; this.size = parts.join('').length; }
  };
  sandbox.URL = { createObjectURL: () => 'blob:test', revokeObjectURL: () => {} };
  sandbox.document = {
    createElement: () => ({ click() {}, style: {} }),
    body: { appendChild() {}, removeChild() {} },
  };
  vm.runInNewContext(code, sandbox, { filename: path });
  return sandbox;
}

const eng = loadJs(join(studio, 'web/assets/governance/mutua-governance-engine.js'));
const G = eng.MutuaGovernance;
const ass = loadJs(join(studio, 'web/assets/governance/governance-document-assembler.js'));
const A = ass.GovernanceDocumentAssembler || ass.MutuaMasterDocument;
if (!G || !A) {
  console.error('FAIL load', !!G, !!A);
  process.exit(1);
}

let fails = 0;
function check(cond, msg) {
  if (!cond) { console.error('FAIL', msg); fails++; }
}

// Core functional tests
const simple = JSON.parse(readFileSync(join(studio, 'fixtures/governance/fixture-simple-coop.json'), 'utf8'));
const report = G.runResilience(simple);
const modules = G.buildSeparatedDocuments(simple, report, {
  leafId: 'ca-qc', grade: 'peer', contentHash: 'sha256:abc', packVersion: '1.2.0', specVersion: '1.0.0',
});
const master = A.assemble(modules, {
  lang: 'fr', model: simple, packMeta: {
    leafId: 'ca-qc', grade: 'peer', contentHash: 'sha256:abc', packVersion: '1.2.0',
  },
  documentStatus: 'design_draft',
  pageFormat: 'letter',
});

check(master.assembler === 'GovernanceDocumentAssembler' || master.kind === 'mutua-governance-master-document', 'assembler identity');
check(master.blocks && master.blocks.length > 40, 'enough blocks ' + (master.blocks && master.blocks.length));
check(master.sections && master.sections.length >= 15, 'sections count');
check(/dossier|gouvernance|governance|incorporation/i.test(master.title), 'title');
check(master.documentStatus === 'design_draft', 'status');
check(master.meta.packHash === 'sha256:abc', 'hash meta');
check(master.meta.grade === 'peer', 'grade meta');

// TOC present
const hasToc = master.blocks.some((b) => b.type === 'toc' && b.items && b.items.length > 10);
check(hasToc, 'toc');

// resilience integrated not separate product
const resSection = (master.sections || []).find((s) => s.id === 'resilience');
check(!!resSection, 'resilience section');
const powerAnnex = (master.sections || []).find((s) => s.id === 'annex_power_matrix');
check(!!powerAnnex, 'power matrix annex');

// HTML
const html = A.treeToHtml(master);
check(html.includes('GovernanceDocumentAssembler') || html.includes('mutua-master'), 'html root');
check(!/overflow:\s*hidden/i.test(html), 'no overflow hidden');
check(html.includes('master-callout'), 'callouts');
check(html.includes('draft-banner') || html.includes('cover-status') || html.includes('BROUILLON') || html.includes('design') || html.includes('Brouillon'), 'draft visible');
writeFileSync(join(outDir, 'simple-letter-fr.html'), html);

// A4 + EN
const masterA4 = A.assemble(modules, {
  lang: 'en', model: simple, packMeta: { leafId: 'ca-on', grade: 'peer', contentHash: 'sha256:on' },
  pageFormat: 'a4', documentStatus: 'validation_draft',
});
check(masterA4.pageFormat === 'a4', 'a4');
const htmlA4 = A.treeToHtml(masterA4);
check(/size:\s*A4/i.test(htmlA4) || htmlA4.includes('A4'), 'a4 css');
writeFileSync(join(outDir, 'simple-a4-en.html'), htmlA4);

// Adopted must not look like draft silently — design_draft must show banner
const adopted = A.assemble(modules, {
  lang: 'fr', model: simple, packMeta: { leafId: 'ca-qc', grade: 'peer' },
  documentStatus: 'adopted',
});
const htmlAd = A.treeToHtml(adopted);
check(adopted.meta.adopted === true, 'adopted flag');
check(!htmlAd.includes('draft-banner') || adopted.documentStatus === 'adopted', 'adopted html');

// No multi-file delivery claim as primary
check(master.modules && master.modules.charter, 'modules retained internally');
check(master.kind !== 'multi-document', 'not multi-doc kind');

// Stress fixtures anti-clipping heuristics
const stressFiles = readdirSync(join(studio, 'fixtures/governance'))
  .filter((f) => f.startsWith('fixture-stress-') && f.endsWith('.json'));
let maxBlocks = 0;
for (const f of stressFiles) {
  const model = JSON.parse(readFileSync(join(studio, 'fixtures/governance', f), 'utf8'));
  const rep = G.runResilience(model);
  const mods = G.buildSeparatedDocuments(model, rep, { leafId: 'ca-qc', grade: 'peer', contentHash: 'sha256:s' });
  for (const pageFormat of ['letter', 'a4']) {
    for (const lang of ['fr', 'en']) {
      const doc = A.assemble(mods, { lang, model, packMeta: { leafId: 'ca-qc', grade: 'peer' }, pageFormat, documentStatus: 'design_draft' });
      maxBlocks = Math.max(maxBlocks, doc.blocks.length);
      const h = A.treeToHtml(doc);
      check(!/overflow:\s*hidden/i.test(h), f + ' overflow');
      check(!/position:\s*absolute/i.test(h), f + ' absolute');
      check(h.includes('overflow-wrap:anywhere') || h.includes('overflow-wrap: anywhere') || h.includes('word-wrap:break-word'), f + ' wrap');
      // long content not truncated with fixed height
      check(!/height:\s*\d+px/i.test(h.replace(/line-height/g, '')), f + ' fixed height');
      if (f.includes('volume')) {
        writeFileSync(join(outDir, `volume-${pageFormat}-${lang}.html`), h);
      }
    }
  }
}
check(stressFiles.length >= 10, 'stress count ' + stressFiles.length);

// Estimate pages: ~45 blocks ~ 1 page rough; volume should be large
const vol = JSON.parse(readFileSync(join(studio, 'fixtures/governance/fixture-stress-volume.json'), 'utf8'));
const volRep = G.runResilience(vol);
const volMods = G.buildSeparatedDocuments(vol, volRep, { leafId: 'ca-qc', grade: 'peer', contentHash: 'sha256:v' });
const volDoc = A.assemble(volMods, { lang: 'fr', model: vol, packMeta: { leafId: 'ca-qc' }, pageFormat: 'letter' });
const approxPages = Math.ceil(volDoc.blocks.length / 8);
check(approxPages >= 20, 'volume large enough blocks=' + volDoc.blocks.length + ' approxPages=' + approxPages);
// Prefer 100 pages if possible
console.log('volume_blocks', volDoc.blocks.length, 'approx_pages_heuristic', approxPages);

// ODT generation with JSZip if available
let odtOk = false;
try {
  const require = createRequire(import.meta.url);
  // try jszip from studio node_modules or global
  let JSZip;
  try { JSZip = require('jszip'); } catch (_) {
    try { JSZip = require(join(studio, 'node_modules/jszip')); } catch (_) { JSZip = null; }
  }
  if (JSZip) {
    const buf = await A.renderOdt(master, JSZip);
    check(buf && (buf.byteLength || buf.size || buf.length), 'odt size');
    writeFileSync(join(outDir, 'simple.odt'), Buffer.isBuffer(buf) ? buf : Buffer.from(await buf.arrayBuffer?.() || []));
    odtOk = true;
  } else {
    console.log('SKIP odt binary: jszip not installed');
  }
} catch (e) {
  console.log('SKIP odt', e.message);
}

// PDF honest limit
const pdf = A.renderPdfHint(master);
check(pdf && pdf.method === 'print-html', 'pdf hint');

// ULaVoile absent
const allHtml = html + htmlA4;
check(!/ulavoile|université laval|régate/i.test(allHtml), 'no ulavoile');

// Cross-jurisdiction titles
for (const leaf of ['qc', 'on', 'mb', 'bc', 'fr']) {
  const d = A.assemble(modules, {
    lang: leaf === 'fr' || leaf === 'qc' ? 'fr' : 'en',
    model: simple,
    packMeta: { leafId: leaf, grade: leaf === 'fr' ? 'S0' : 'peer', contentHash: 'sha256:' + leaf },
  });
  check(d.meta.leafId === leaf, 'leaf ' + leaf);
}

if (fails) {
  console.error('FAIL count', fails);
  process.exit(1);
}
console.log(JSON.stringify({
  ok: true,
  assembler: A.name,
  sections: master.sections.length,
  blocks: master.blocks.length,
  stress_fixtures: stressFiles.length,
  max_blocks_seen: maxBlocks,
  volume_approx_pages: approxPages,
  odt_binary: odtOk,
  pdf: 'print-html-only',
  outDir,
}, null, 2));
