// Tests du moteur de candidature (Node ≥ 18) : `node --test tests/candidature-engine.test.js`
// Utilise uniquement une banque FICTIVE (tests/fixtures/banque_exemple.json).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const E = require("../site/candidature-engine.js");
const bank = JSON.parse(fs.readFileSync(path.join(__dirname, "fixtures", "banque_exemple.json"), "utf8"));

test("la banque d'exemple est valide, une banque cassée est refusée", () => {
  assert.deepEqual(E.validerBanque(bank), []);
  assert.ok(E.validerBanque({ version: 2 }).length > 0);
  assert.ok(E.validerBanque(null).length > 0);
  const casse = JSON.parse(JSON.stringify(bank)); casse.profils.firmware.projets = ["inconnu"];
  assert.ok(E.validerBanque(casse).some((m) => m.includes("inconnu")));
});

test("le CV conseillé suit le texte de l'offre", () => {
  const fpga = E.analyser(bank, { title: "Stage FPGA", snippet: "Conception VHDL et RTL", company: "X", tags: [] });
  assert.equal(fpga.recommande, "hardware");
  const rtos = E.analyser(bank, { title: "Stage firmware Zephyr", snippet: "RTOS temps réel", company: "X", tags: [] });
  assert.equal(rtos.recommande, "firmware");
  const vide = E.analyser(bank, { title: "Business Developer", snippet: "ventes", company: "X", tags: [] });
  assert.equal(vide.aucunSignal, true);
});

test("les brouillons ne sont jamais présélectionnés", () => {
  const a = E.analyser(bank, { title: "Stage HLS Vivado FPGA", snippet: "", company: "X", tags: [] });
  const sel = E.preselection(bank, a, "hardware");
  assert.ok(!sel.projets.includes("brouillon_hls"));
  assert.ok(sel.projets.includes("fpga_uart"));
});

test("compétences ajoutées seulement si l'offre les déclenche, sans doublon", () => {
  const sans = E.competencesPour(bank, "hardware", E.norm("stage logiciel embarqué"));
  assert.deepEqual(sans.ajoutees, []);
  const avec = E.competencesPour(bank, "hardware", E.norm("Stage HLS sur Vivado"));
  assert.deepEqual(avec.ajoutees, ["Vivado, Vitis HLS"]);
  assert.match(avec.lignes[0][1], /Vivado, Vitis HLS$/);
  const deja = JSON.parse(JSON.stringify(bank)); deja.profils.hardware.competences[0][1] = "VHDL, Vivado, Vitis HLS";
  assert.deepEqual(E.competencesPour(deja, "hardware", E.norm("hls")).ajoutees, []);
});

test("escapeTex neutralise les caractères spéciaux et les commandes", () => {
  assert.equal(E.escapeTex("R&D 100% #1_x"), "R\\&D 100\\% \\#1\\_x");
  const evil = E.escapeTex("\\input{/etc/passwd} \\write18{ls}");
  assert.ok(!/(^|[^{])\\input\{/.test(evil.replace(/\\textbackslash\{\}/g, "")));
  assert.match(evil, /\\textbackslash\{\}input\\\{/);
});

test("cleanTitle retire le préfixe « Stage : » et (F/H)", () => {
  assert.equal(E.cleanTitle("Stage: Évaluation d'algorithmes (F/H)"), "Évaluation d'algorithmes");
  assert.equal(E.cleanTitle("Stage de fin d'études - Ingénieur firmware H/F"), "Ingénieur firmware");
  assert.equal(E.cleanTitle("  Ingénieur   robotique "), "Ingénieur robotique");
});

test("renderCV : document complet, sans marqueur de gabarit restant, thèmes distincts", () => {
  for (const nom of ["firmware", "hardware"]) {
    const tex = E.renderCV(bank, { profil: nom });
    assert.match(tex, /\\begin\{document\}/); assert.match(tex, /\\end\{document\}/);
    assert.ok(!/@[A-Z0-9]+@/.test(tex), "marqueur @XX@ non remplacé");
    assert.match(tex, /Camille EXEMPLE/);
    assert.match(tex, /\\href\{mailto:camille@example\.org\}/);
  }
  assert.match(E.renderCV(bank, { profil: "hardware" }), /8A5A12/);
  assert.match(E.renderCV(bank, { profil: "firmware" }), /textbullet/);
});

test("renderCV respecte la sélection fournie", () => {
  const tex = E.renderCV(bank, { profil: "firmware", projets: ["fpga_uart"], xp: [] });
  assert.match(tex, /UART en VHDL/); assert.ok(!/Noyau temps réel\}/.test(tex.split("Projets techniques")[1]));
});

test("renderLettre : champs échappés, blocs à compléter, signature facultative", () => {
  const tex = E.renderLettre(bank, { entreprise: "A&B 100%", poste: "Ingénieur_firmware", ref: "12#3", phrases: ["Phrase."], date: new Date(2026, 11, 15) });
  assert.match(tex, /A\\&B 100\\%/); assert.match(tex, /Ingénieur\\_firmware/); assert.match(tex, /réf\. 12\\#3/);
  assert.match(tex, /15 décembre 2026/);
  assert.equal((tex.match(/\\ph\{À COMPLÉTER/g) || []).length, 3);
  assert.match(tex, /\\IfFileExists\{signature\.png\}/);
});
