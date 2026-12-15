"use strict";
// Lancer : node --test tests/linkedin.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const L = require("../site/linkedin.js");

test("l'URL de recherche est bien formée et limitée à la France, plus récentes d'abord", () => {
  const u = new URL(L.url("stage fin d'études firmware", "r86400"));
  assert.equal(u.origin + u.pathname, "https://www.linkedin.com/jobs/search/");
  assert.equal(u.searchParams.get("keywords"), "stage fin d'études firmware");
  assert.equal(u.searchParams.get("location"), "France");
  assert.equal(u.searchParams.get("f_TPR"), "r86400");
  assert.equal(u.searchParams.get("sortBy"), "DD");
});

test("période par défaut : 7 jours", () => {
  assert.equal(new URL(L.url("stage")).searchParams.get("f_TPR"), "r604800");
});

test("aucune requête réseau : le module ne contient ni fetch ni XMLHttpRequest", () => {
  const src = require("node:fs").readFileSync(require.resolve("../site/linkedin.js"), "utf8");
  assert.ok(!/\bfetch\s*\(|XMLHttpRequest|sendBeacon|WebSocket/.test(src.replace(/\/\*[\s\S]*?\*\//, "")));
});

test("chaque recherche a un libellé et une requête non vides", () => {
  assert.ok(L.SEARCHES.length >= 5);
  for (const s of L.SEARCHES) assert.ok(s.label && s.q.length > 5);
});
