/**
 * Simulate 10 QC founder journeys → master document + peer review.
 * Run: node mutua-ops/scripts/simulate_qc_founders.mjs
 */
import { readFileSync, writeFileSync, mkdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';
import vm from 'vm';

const __dirname = dirname(fileURLToPath(import.meta.url));
const studio = process.env.MUTUA_STUDIO_ROOT || join(__dirname, '../../mutua-studio');
const outDir = join(__dirname, '../../.tmp-qc-sim');
mkdirSync(outDir, { recursive: true });

function loadJs(path) {
  const code = readFileSync(path, 'utf8');
  const sandbox = {
    console,
    module: { exports: {} },
    exports: {},
    setTimeout,
    clearTimeout,
  };
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  sandbox.document = {
    getElementById: () => null,
    querySelector: () => null,
    querySelectorAll: () => [],
    createElement: () => ({ style: {}, classList: { add() {}, toggle() {} }, appendChild() {}, setAttribute() {} }),
    documentElement: { lang: 'fr' },
  };
  vm.runInNewContext(code, sandbox, { filename: path });
  return sandbox;
}

const eng = loadJs(join(studio, 'web/assets/governance/mutua-governance-engine.js'));
const ass = loadJs(join(studio, 'web/assets/governance/governance-document-assembler.js'));
const G = eng.MutuaGovernance;
const A = ass.GovernanceDocumentAssembler || ass.MutuaMasterDocument;

const pack = JSON.parse(
  readFileSync(join(studio, 'public/packs/ca-qc/ca-qc@1.0.0.json'), 'utf8')
);

/** 10 synthetic QC founders */
const founders = [
  { id: 'C01', name: 'Atelier Bois-Nord', type: 'travail', ir: 'worker', sector: 'menuiserie et rénovation', city: 'Rimouski', board: 5, staggered: true, env: false },
  { id: 'C02', name: 'Coop Voileux de Québec', type: 'travail', ir: 'worker', sector: 'construction de voiliers', city: 'Québec', board: 3, staggered: true, env: true },
  { id: 'C03', name: 'Panier des Berges', type: 'consommateurs', ir: 'consumer', sector: 'épicerie locale', city: 'Lévis', board: 5, staggered: false, env: false },
  { id: 'C04', name: 'Producteurs du Fleuve', type: 'producteurs', ir: 'producer', sector: 'maraîchage et distribution', city: 'Kamouraska', board: 7, staggered: true, env: true },
  { id: 'C05', name: 'Solidarité Habitation Est', type: 'solidarite', ir: 'multi_stakeholder', sector: 'habitation communautaire', city: 'Montréal', board: 5, staggered: true, env: false, members: { user: true, worker: true, support: true } },
  { id: 'C06', name: 'CTA Numérique', type: 'travailleurs_actionnaire', ir: 'worker_shareholder', sector: 'services numériques', city: 'Gatineau', board: 5, staggered: true, env: false },
  { id: 'C07', name: 'Coop Santé de Quartier', type: 'solidarite', ir: 'multi_stakeholder', sector: 'services de santé communautaire', city: 'Sherbrooke', board: 7, staggered: true, env: false, members: { user: true, worker: true, support: false } },
  { id: 'C08', name: 'Ferme des Quatre Vents', type: 'travail', ir: 'worker', sector: 'culture maraîchère et vente locale', city: 'Gaspé', board: 3, staggered: false, env: true },
  { id: 'C09', name: 'Boulangerie du Peuple', type: 'travail', ir: 'worker', sector: 'boulangerie artisanale', city: 'Trois-Rivières', board: 5, staggered: true, env: false },
  { id: 'C10', name: 'Énergie Collective', type: 'producteurs', ir: 'producer', sector: 'services énergétiques locaux', city: 'Saguenay', board: 5, staggered: true, env: false },
];

function memberClassesFor(f) {
  if (f.ir === 'worker' || f.ir === 'worker_shareholder') {
    return [{ id: 'workers', canonical_id: 'worker', legal_label: 'Membres travailleurs', voting: true, countsInQuorum: true }];
  }
  if (f.ir === 'consumer' || f.ir === 'producer') {
    const list = [{ id: 'users', canonical_id: 'user', legal_label: 'Membres utilisateurs', voting: true, countsInQuorum: true }];
    return list;
  }
  // multi
  const m = f.members || { user: true, worker: true, support: false };
  const list = [];
  if (m.worker) list.push({ id: 'workers', canonical_id: 'worker', legal_label: 'Membres travailleurs', voting: true, countsInQuorum: true });
  if (m.user) list.push({ id: 'users', canonical_id: 'user', legal_label: 'Membres utilisateurs', voting: true, countsInQuorum: true });
  if (m.support) list.push({ id: 'support', canonical_id: 'support', legal_label: 'Membres de soutien', voting: false, countsInQuorum: false });
  return list;
}

function buildModel(f) {
  return {
    schemaVersion: '1.0.0',
    jurisdictionLeafId: 'ca-qc',
    identity: {
      legalName: f.name,
      displayName: f.name,
      sector: f.sector,
      registeredOfficeCity: f.city,
      coopTypeLocalId: f.type,
    },
    mission: {
      statement: f.ir === 'worker' || f.ir === 'worker_shareholder'
        ? `Offrir du travail digne à ses membres travailleurs en exploitant une entreprise dont le but est la ${f.sector} (secteur : Autres services).`
        : `Poursuivre la mission coopérative dont le but est la ${f.sector}, au service des membres.`,
      protected: true,
      source: 'organization_choice',
    },
    memberClasses: memberClassesFor(f),
    bodies: [
      { id: 'ga', canonical_id: 'general_assembly', legal_label: 'Assemblée des membres' },
      { id: 'board', canonical_id: 'board', legal_label: 'Conseil d’administration', sizeTarget: f.board },
    ],
    roles: [
      { id: 'chair', canonical_id: 'board.chair', legal_label: 'Présidence du conseil', organization_label: 'Présidence du conseil', bodyId: 'board' },
      { id: 'sec', canonical_id: 'board.secretary', legal_label: 'Secrétariat', bodyId: 'board' },
    ],
    powers: [
      { id: 'amend.mission', label: 'Modifier la mission', ownerBodyCanonical: 'general_assembly', reserved: true, delegable: false, threshold: { type: 'supermajority', value: 0.6667 } },
      { id: 'day_to_day', label: 'Gestion courante', ownerBodyCanonical: 'board', reserved: false, delegable: true },
      { id: 'dissolve', label: 'Dissoudre', ownerBodyCanonical: 'general_assembly', reserved: true, delegable: false, threshold: { type: 'supermajority', value: 0.75 } },
    ],
    meetingRules: [
      { id: 'm-ga', bodyId: 'ga', noticeDays: 10, quorumFraction: 0.5, alternateConvocationRole: 'board.secretary' },
      { id: 'm-board', bodyId: 'board', noticeDays: 3, quorumFraction: 0.5 },
    ],
    financialControls: [{ id: 'dual', label: 'Double signature', dualSignature: true }],
    continuity: {
      termYears: 3,
      staggeredElections: !!f.staggered,
      archiveCustodyRole: 'board.secretary',
      digitalAccessTransfer: true,
      bankingAuthorityTransfer: true,
      vacancyRules: [
        { trigger: 'chair', appointmentAuthority: 'board' },
        { trigger: 'majority_board', appointmentAuthority: 'general_assembly' },
      ],
    },
    dueProcess: {
      conflictOfInterest: { disclosureRequired: true, recusalRequired: true },
      disciplinary: { fullProcedure: true },
    },
    emergency: {
      enabled: true,
      holderRoleOrBody: 'board.chair',
      scope: 'mesures conservatoires',
      requiresRatification: true,
      ratificationBody: 'board',
      ratificationDays: 14,
    },
    amendmentRules: [{ targetLevel: 'charter', ownerBody: 'general_assembly', boardMaySelfLimit: false }],
    inactivityRule: { defined: true, triggerMonths: 24, revivalProcedure: true },
    dissolutionRule: {
      defined: true,
      ownerBody: 'general_assembly',
      assetDestinationDefined: true,
      assetDestination: 'autre coopérative ou organisme à finalité comparable',
    },
    policyModules: f.env
      ? [{ id: 'pol-env', title: 'Préférences environnementales', category: 'environment', normative_level: 'policy', adoptionBody: 'board' }]
      : [],
    openQuestions: [],
  };
}

function reviewDoc(f, master, report) {
  const notes = [];
  const score = { clarity: 0, legalFit: 0, simplicity: 0, trust: 0 };

  const html = A.treeToHtml(master);
  const text = html.replace(/<[^>]+>/g, '\n');

  // Member class check for worker types
  const members = (master.modules && master.modules.designSummary && master.modules.designSummary.memberClasses) || [];
  const memberLabels = members.map((m) => m.legal_label || m.canonical_id || m.id).join('; ');
  if (f.ir === 'worker' || f.ir === 'worker_shareholder') {
    const bad = members.some((m) => /utilisateur|soutien|user|support/i.test(JSON.stringify(m)));
    if (bad) {
      notes.push('FAIL: coop de travail avec autres catégories de membres');
      score.legalFit -= 2;
    } else {
      notes.push('OK: membres travailleurs seulement');
      score.legalFit += 2;
    }
  }

  if (/board\.secretary|general_assembly|COVERED|S2|Grade pack|leaf id/i.test(text)) {
    notes.push('WARN: jargon technique encore visible dans le dossier');
    score.clarity -= 1;
  } else {
    score.clarity += 2;
  }

  if (/Brouillon|non adopté|professionnel/i.test(text)) {
    score.trust += 2;
    notes.push('OK: statut brouillon / pro explicite');
  }

  const blocks = (master.blocks || []).length;
  if (blocks > 120) {
    notes.push('WARN: dossier très long (' + blocks + ' blocs) — fatigue cognitive');
    score.simplicity -= 1;
  } else {
    score.simplicity += 1;
  }

  const covered = (report.summary && report.summary.covered) || 0;
  if (covered >= 12) {
    score.trust += 1;
    notes.push('OK: résilience couverte (' + covered + ')');
  }

  // Checkbox fatigue (process critique, not in PDF)
  notes.push('PROCESS: étapes continues allégées (options avancées repliées) — à valider UX');
  score.simplicity += 1;

  const total = score.clarity + score.legalFit + score.simplicity + score.trust;
  return { memberLabels, blocks, covered, score, total, notes };
}

const results = [];
for (const f of founders) {
  const model = buildModel(f);
  const report = G.runResilience(model);
  const modules = G.buildSeparatedDocuments(model, report, {
    leafId: 'ca-qc',
    grade: 'peer',
    packVersion: pack.packVersion || '1.0.0',
    contentHash: pack.contentHash || 'sha256:sim',
  });
  const master = A.assemble(modules, {
    lang: 'fr',
    model,
    packMeta: {
      leafId: 'ca-qc',
      grade: 'peer',
      packVersion: pack.packVersion || '1.0.0',
      contentHash: pack.contentHash || 'sha256:sim',
    },
    documentStatus: 'design_draft',
  });
  const rev = reviewDoc(f, master, report);
  const html = A.treeToHtml(master);
  writeFileSync(join(outDir, f.id + '-' + f.type + '.html'), html);
  results.push({
    id: f.id,
    name: f.name,
    type: f.type,
    ir: f.ir,
    members: rev.memberLabels,
    blocks: rev.blocks,
    covered: rev.covered,
    score: rev.score,
    total: rev.total,
    notes: rev.notes,
  });
}

const avg = results.reduce((a, r) => a + r.total, 0) / results.length;
const summary = {
  generated_at: new Date().toISOString(),
  leaf: 'ca-qc',
  founders: results.length,
  average_score: Math.round(avg * 10) / 10,
  results,
  synthesis: {
    worker_only_ok: results.filter((r) => r.ir === 'worker' || r.ir === 'worker_shareholder').every((r) => !/FAIL/.test(r.notes.join(' '))),
    top_praise: [
      'Parcours unique QC avec types légaux locaux',
      'Dossier maître unique exportable',
      'Statut brouillon + validation pro visibles',
    ],
    top_friction: [
      'Trop de cases à cocher en continuité (adressé: options avancées)',
      'Membres multi-cases pour coop de travail (adressé: lock worker-only)',
      'Résilience encore dense dans le PDF pour non-juristes',
    ],
  },
};

writeFileSync(join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
console.log(JSON.stringify(summary, null, 2));
console.log('HTML →', outDir);
