/* PFE Radar — moteur de candidature (fonctions pures, sans DOM, sans réseau).
   AUCUNE donnée personnelle ici : identité, CV, projets et phrases viennent de la « banque » JSON que
   l'utilisateur importe dans son navigateur (voir candidature.js). Ce fichier ne contient que de la logique :
   analyse d'une offre, choix du CV, sélection des projets, génération du CV et de la lettre en LaTeX. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.PFEEngine = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // ------------------------------------------------------------------ texte
  const norm = (s) => String(s == null ? "" : s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const _re = new Map();
  const hit = (textNorm, kw) => {
    let re = _re.get(kw);
    if (!re) { re = new RegExp("(^|[^a-z0-9])" + reEsc(norm(kw)) + "([^a-z0-9]|$)"); _re.set(kw, re); }
    return re.test(textNorm);
  };

  /** Échappe un texte brut (venant d'une offre ou d'un champ saisi) pour LaTeX. */
  function escapeTex(s) {
    const map = { "\\": "\\textbackslash{}", "&": "\\&", "%": "\\%", "$": "\\$", "#": "\\#", "_": "\\_",
      "{": "\\{", "}": "\\}", "~": "\\textasciitilde{}", "^": "\\textasciicircum{}" };
    return String(s == null ? "" : s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
      .replace(/[\\&%$#_{}~^]/g, (c) => map[c]);
  }
  const escUrl = (s) => String(s || "").replace(/[%#\\{}]/g, (c) => "\\" + c);

  /** Titre d'offre → intitulé de poste lisible pour la lettre. */
  function cleanTitle(t) {
    return String(t || "").replace(/\s+/g, " ")
      .replace(/^\s*(stage|stagiaire|pfe|internship)\s*(de fin d['’]études|de fin d['’]etudes)?\s*[:\-–—]\s*/i, "")
      .replace(/\s*[\(\[]\s*(f\s*\/\s*h|h\s*\/\s*f|m\s*\/\s*f|f\/h\/x)\s*[\)\]]\s*/gi, " ")
      .replace(/\s+(f\s*\/\s*h|h\s*\/\s*f)\s*$/i, "")
      .trim().slice(0, 160);
  }

  // ------------------------------------------------------------------ banque
  /** Vérifie la forme d'une banque importée. Retourne une liste d'erreurs (vide = OK). */
  function validerBanque(b) {
    const err = [];
    const isObj = (x) => x && typeof x === "object" && !Array.isArray(x);
    if (!isObj(b)) return ["Le fichier n'est pas un objet JSON."];
    if (b.version !== 1) err.push("Version de banque non reconnue (attendu : 1).");
    for (const k of ["identite", "formation", "activites", "experiences", "projets", "profils"])
      if (!isObj(b[k])) err.push(`Champ manquant ou invalide : ${k}.`);
    if (err.length) return err;
    for (const k of ["nom", "ville", "tel", "email"]) if (typeof b.identite[k] !== "string") err.push(`identite.${k} manquant.`);
    const profils = Object.keys(b.profils);
    if (!profils.length) err.push("Aucun profil (CV) dans la banque.");
    for (const [n, p] of Object.entries(b.profils)) {
      if (!["classic", "robo"].includes(p.theme)) err.push(`profil ${n} : thème inconnu.`);
      for (const k of ["titre", "profil"]) if (typeof p[k] !== "string") err.push(`profil ${n} : ${k} manquant.`);
      if (!Array.isArray(p.xp) || !Array.isArray(p.projets) || !Array.isArray(p.competences)) err.push(`profil ${n} : listes xp / projets / competences manquantes.`);
      if (!Array.isArray(b.formation[p.formation])) err.push(`profil ${n} : formation « ${p.formation} » introuvable.`);
      if (typeof b.activites[p.activites] !== "string") err.push(`profil ${n} : activités « ${p.activites} » introuvables.`);
      for (const id of p.xp || []) if (!b.experiences[id]) err.push(`profil ${n} : expérience « ${id} » absente.`);
      for (const id of p.projets || []) if (!b.projets[id]) err.push(`profil ${n} : projet « ${id} » absent.`);
    }
    for (const [id, g] of Object.entries(b.experiences)) if (!isObj(g.variantes) || !g.variantes[g.defaut]) err.push(`expérience ${id} : variante par défaut absente.`);
    for (const [id, g] of Object.entries(b.projets)) if (!isObj(g.variantes) || !g.variantes[g.defaut]) err.push(`projet ${id} : variante par défaut absente.`);
    return err;
  }

  /** Variante d'un item (expérience / projet) pour un profil : choix explicite, sinon même thème, sinon défaut. */
  function variante(group, profil, id) {
    const v = group.variantes;
    const choisi = profil.variantes && profil.variantes[id];
    if (choisi && v[choisi]) return v[choisi];
    const memeTheme = Object.values(v).find((x) => x.theme === profil.theme);
    return memeTheme || v[group.defaut];
  }

  // ------------------------------------------------------------------ analyse d'une offre
  /** Score l'offre pour chaque CV, trouve les mots-clés, classe les expériences / projets. */
  function analyser(bank, offer) {
    const titre = norm(offer.title);
    const reste = norm([offer.snippet, offer.company].join(" "));
    const etiq = norm((offer.tags || []).join(" ")); // étiquettes du moniteur : signal faible, CV seulement
    const poids = (kw, w) => (hit(titre, kw) ? 3 * w : hit(reste, kw) ? w : 0);
    const profils = Object.entries(bank.profils).map(([nom, p]) => {
      let score = 0; const trouves = [];
      for (const [kw, w] of Object.entries(p.mots_cles || {})) {
        const s = poids(kw, w) || (hit(etiq, kw) ? w : 0);
        if (s) { score += s; trouves.push(kw); }
      }
      return { nom, score, trouves };
    });
    profils.sort((a, b) => b.score - a.score);
    const rank = (groups) => Object.entries(groups).map(([id, g]) => {
      let score = 0; const trouves = [];
      for (const kw of g.mots_cles || []) { const s = poids(kw, 1); if (s) { score += s; trouves.push(kw); } }
      return { id, nom: g.nom || id, score, trouves, draft: !!g.draft };
    });
    return {
      profils,
      recommande: profils[0] ? profils[0].nom : null,
      aucunSignal: !profils.length || profils[0].score === 0,
      exp: rank(bank.experiences),
      prj: rank(bank.projets),
      texte: titre + " " + reste + " " + etiq,
    };
  }

  /** Présélection : expériences du CV choisi + meilleurs projets non-brouillons pour cette offre. */
  function preselection(bank, analyse, profilNom) {
    const p = bank.profils[profilNom];
    const xp = p.xp.slice();
    const base = new Set(p.projets);
    const candidats = analyse.prj.filter((x) => !x.draft)
      .map((x) => ({ id: x.id, s: x.score + (base.has(x.id) ? 1 : 0) }))
      .sort((a, b) => b.s - a.s || p.projets.indexOf(a.id) - p.projets.indexOf(b.id));
    const n = p.projets.length || 3;
    const projets = candidats.slice(0, n).map((x) => x.id);
    // ordre d'affichage : celui du CV d'abord, puis le reste par score
    projets.sort((a, b) => {
      const ia = p.projets.indexOf(a), ib = p.projets.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    });
    return { xp, projets };
  }

  /** Lignes de compétences du CV, plus les ajouts déclenchés par l'offre (ex. Vivado/Vitis pour une offre FPGA). */
  function competencesPour(bank, profilNom, texteNorm) {
    const lignes = bank.profils[profilNom].competences.map((c) => [c[0], c[1]]);
    const ajoutees = [];
    for (const r of bank.ajouts_competences || []) {
      if (!texteNorm || !(r.mots_cles || []).some((kw) => hit(texteNorm, kw))) continue;
      const cible = new RegExp(r.cible, "i");
      const i = lignes.findIndex((l) => cible.test(norm(l[0])) || cible.test(l[0]));
      if (i >= 0) {
        if (!norm(lignes[i][1]).includes(norm(r.ajouter))) { lignes[i][1] += ", " + r.ajouter; ajoutees.push(r.ajouter); }
      } else { lignes.push([r.label_si_absent || "Outils : ", r.ajouter]); ajoutees.push(r.ajouter); }
    }
    return { lignes, ajoutees };
  }

  // ------------------------------------------------------------------ LaTeX : CV
  const PRE = String.raw`\documentclass[a4paper,10pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[french]{babel}
\usepackage{mathpazo}
\usepackage{microtype}
\usepackage{geometry}
\usepackage{tabularx}
\usepackage{titlesec}
\usepackage{enumitem}
\usepackage{array}
\usepackage{xcolor}
\usepackage[hidelinks]{hyperref}
\geometry{left=1.25cm,right=1.25cm,top=0.55cm,bottom=0.6cm}
\pagestyle{empty}
\setlength{\parindent}{0pt}\setlength{\parskip}{0pt}\setlength{\tabcolsep}{0pt}
\setlength{\footskip}{3pt}
\renewcommand{\baselinestretch}{1.0}
\emergencystretch=2em
\urlstyle{same}
\titlespacing*{\section}{0pt}{@SB@pt}{@SA@pt}
`;

  const THEMES = {
    classic: {
      pre: String.raw`\definecolor{accent}{HTML}{000000}
\titleformat{\section}{\scshape\raggedright\normalsize\bfseries}{}{0em}{}[\titlerule]
\newcommand{\bul}{\textbullet}
`,
      bullet: String.raw`\textbullet`, leftmargin: "0.18in", labelsep: "1.5mm",
      nameStyle: String.raw`\textbf`, secForm: "Formation", mother: "Langue maternelle",
      link: (t) => t,
    },
    robo: {
      pre: String.raw`\definecolor{accent}{HTML}{8A5A12}
\titleformat{\section}{\scshape\raggedright\normalsize\color{accent}}{}{0em}{}[{\color{black}\titlerule}]
\newcommand{\bul}{---}
`,
      bullet: "---", leftmargin: "1.1em", labelsep: "0.4em",
      nameStyle: String.raw`\bfseries\color{accent}`, secForm: "Parcours académique", mother: "Maternelle",
      link: (t) => String.raw`\textcolor{accent}{` + t + "}",
    },
  };

  const MACROS = String.raw`
\newcommand{\LST}{\begin{itemize}[leftmargin=0pt,label={},itemsep=@I2@pt,topsep=0.8pt,parsep=0pt,partopsep=0pt]}
\newcommand{\LEND}{\end{itemize}}
\newcommand{\BST}{\begin{itemize}[leftmargin=@LM@,label=@BU@,labelsep=@LS@,itemsep=@I1@pt,topsep=1pt,parsep=0pt,partopsep=0pt]}
\newcommand{\SKST}{\begin{itemize}[leftmargin=0pt,label={},itemsep=@I08@pt,topsep=0.5pt,parsep=0pt,partopsep=0pt]}
\newcommand{\Sub}[4]{\item[]\begin{tabularx}{\textwidth}{@{}>{\raggedright\arraybackslash}X>{\raggedleft\arraybackslash}p{2.8cm}@{}}
  \textbf{#1} & \textit{\small #4}\\[-1pt] {\small\textit{#3}} & {\small #2}\end{tabularx}}
\newcommand{\Proj}[3]{\item[]\begin{tabularx}{\textwidth}{@{}>{\raggedright\arraybackslash}X>{\raggedleft\arraybackslash}p{2.5cm}@{}}
  \textbf{#1} & \textit{\small #3}\\[-1pt] {\small\textit{#2}} &\end{tabularx}}
\newcommand{\SkItem}[2]{\item[] {\small\textbf{#1}#2}}
`;

  const f2 = (x) => Number(x).toFixed(2);

  /**
   * Génère le .tex d'un CV.
   * sel = { profil, xp:[ids], projets:[ids], taille?, espace?, competences?: [[label, texte], ...] }
   */
  function renderCV(bank, sel) {
    const p = bank.profils[sel.profil];
    if (!p) throw new Error("Profil inconnu : " + sel.profil);
    const t = THEMES[p.theme];
    const id = bank.identite;
    const fs = sel.taille != null ? +sel.taille : (p.taille != null ? +p.taille : 9.5);
    const esp = sel.espace != null ? +sel.espace : (p.espace != null ? +p.espace : 1.0);
    const sm = fs - 0.5;
    const xp = sel.xp || p.xp, projets = sel.projets || p.projets;
    const comp = sel.competences || p.competences;

    const pre = PRE.replace("@SB@", f2(5 * esp)).replace("@SA@", f2(3 * esp));
    const mac = MACROS.replace("@I2@", f2(2 * esp)).replace("@I1@", f2(1 * esp)).replace("@I08@", f2(0.8 * esp))
      .replace("@LM@", t.leftmargin).replace("@BU@", t.bullet).replace("@LS@", t.labelsep);
    const small = String.raw`\renewcommand{\small}{\fontsize{` + f2(sm) + "}{" + f2(sm * 1.22) + String.raw`}\selectfont}`;

    const mail = String.raw`\href{mailto:` + escUrl(id.email) + "}{" + t.link(escapeTex(id.email)) + "}";
    const l1 = escapeTex(id.ville) + String.raw` \hspace{2mm}|\hspace{2mm} ` + escapeTex(id.tel) + String.raw` \hspace{2mm}|\hspace{2mm} ` + mail;
    const links = [];
    if (id.linkedin) links.push(String.raw`\href{` + escUrl(id.linkedin) + "}{" + t.link(escapeTex(id.linkedin_aff || id.linkedin)) + "}");
    if (id.github) links.push(String.raw`\href{` + escUrl(id.github) + "}{" + t.link(escapeTex(id.github_aff || id.github)) + "}");
    const l2 = links.join(String.raw` \hspace{4mm}|\hspace{4mm} `);

    const L = [pre, t.pre, small, mac, String.raw`\begin{document}`, String.raw`\fontfamily{ppl}\selectfont`,
      String.raw`\fontsize{` + f2(fs) + "}{" + f2(fs * 1.18) + String.raw`}\selectfont`];
    L.push(String.raw`\begin{center}`);
    L.push(String.raw`{\fontsize{21}{23}\selectfont ` + t.nameStyle + "{" + escapeTex(id.nom) + String.raw`}}\\[1mm]`);
    L.push(String.raw`{\normalsize\textbf{` + (sel.titre || p.titre) + String.raw`}}\\[1.5mm]`);
    L.push(String.raw`{\small ` + l1 + String.raw`}` + (l2 ? String.raw`\\[0.5mm]` : ""));
    if (l2) L.push(String.raw`{\small ` + l2 + "}");
    L.push(String.raw`\end{center}` + "\n" + String.raw`\vspace{-2mm}`);
    L.push(String.raw`\section{Profil}` + "\n" + (sel.profil_texte || p.profil));

    L.push(String.raw`\section{` + t.secForm + "}\n" + String.raw`\LST`);
    for (const [org, lieu, sub, date] of bank.formation[p.formation]) L.push(String.raw`\Sub{` + org + "}{" + lieu + "}{" + sub + "}{" + date + "}");
    L.push(String.raw`\LEND`);

    L.push(String.raw`\section{Expériences professionnelles}` + "\n" + String.raw`\LST`);
    for (const gid of xp) {
      const v = variante(bank.experiences[gid], p, gid);
      L.push(String.raw`\Sub{` + v.org + "}{" + v.lieu + "}{" + v.intitule + "}{" + v.date + "}");
      L.push(String.raw`\BST`);
      for (const b of v.puces) L.push(String.raw`\item {` + b + "}");
      L.push(String.raw`\end{itemize}`);
    }
    L.push(String.raw`\LEND`);

    L.push(String.raw`\section{Projets techniques}` + "\n" + String.raw`\LST`);
    for (const gid of projets) {
      const v = variante(bank.projets[gid], p, gid);
      L.push(String.raw`\Proj{` + v.titre + "}{" + v.pile + "}{" + v.date + "}");
      L.push(String.raw`\BST`);
      for (const b of v.puces) L.push(String.raw`\item {` + b + "}");
      L.push(String.raw`\end{itemize}`);
    }
    L.push(String.raw`\LEND`);

    L.push(String.raw`\section{Compétences techniques}` + "\n" + String.raw`\SKST`);
    for (const [lab, txt] of comp) L.push(String.raw`\SkItem{` + lab + "}{" + txt + "}");
    L.push(String.raw`\end{itemize}`);

    L.push(String.raw`\section{` + (p.sec_activ || "Activités parascolaires") + "}\n" + String.raw`\BST` + "\n" + String.raw`\item {` + bank.activites[p.activites] + "}\n" + String.raw`\end{itemize}`);
    L.push(String.raw`\section{Langues}`);
    L.push(String.raw`{\small \textbf{Arabe :} ` + t.mother + String.raw` \hspace{25mm} \textbf{Français :} ` + (p.courant || "Courant") + String.raw` \hspace{25mm} \textbf{Anglais :} ` + (p.courant || "Courant") + "}");
    L.push(String.raw`\end{document}`);
    return L.join("\n") + "\n";
  }

  // ------------------------------------------------------------------ LaTeX : lettre (trame)
  const dateFr = (d) => (d || new Date()).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

  /**
   * Trame de lettre : entreprise / poste / référence remplis, phrases tirées de TES expériences et projets
   * sélectionnés, et des blocs rouges [À COMPLÉTER] pour ce qui doit rester écrit à la main.
   * o = { entreprise, poste, ref?, date?, phrases:[LaTeX…] }
   */
  function renderLettre(bank, o) {
    const id = bank.identite;
    const ph = (s) => String.raw`\ph{` + s + "}";
    const objet = "Candidature au stage de fin d'études" + (o.poste ? " -- " + escapeTex(o.poste) : "") + (o.ref ? " (réf. " + escapeTex(o.ref) + ")" : "");
    const entete = [escapeTex(id.nom) + String.raw` \hfill ` + escapeTex(id.lettre_ville || "") + (id.lettre_ville ? ", le " : "Le ") + escapeTex(dateFr(o.date)) + String.raw`\\`]
      .concat((id.lettre_entete || []).map((l) => escapeTex(l) + String.raw`\\`))
      .concat([String.raw`Tél : ` + escapeTex(id.tel) + String.raw`\\`, String.raw`E-mail : ` + escapeTex(id.email)]);
    const ent = o.entreprise ? escapeTex(o.entreprise) : "votre entreprise";
    const p1 = "Élève-ingénieur à l'INPT et en Master 2 Logiciels pour Systèmes Embarqués à l'UBO, je vous propose ma candidature pour le stage de fin d'études " +
      (o.poste ? "« " + escapeTex(o.poste) + " » " : "") + "chez " + ent + ". " + ph("À COMPLÉTER : ce qui t'attire dans cette mission, 1 à 2 phrases précises tirées de l'offre");
    const phrases = (o.phrases || []).join(" ");
    const p2 = (phrases ? phrases + " " : "") + ph("À COMPLÉTER : lien explicite entre ces réalisations et les missions de l'offre");
    const p3 = ((bank.lettre && bank.lettre.dispo) || "") + " " + ph("À COMPLÉTER : ce que tu veux apprendre ou apporter à l'équipe") + " Je reste à votre disposition pour un entretien.";
    const formule = (bank.lettre && bank.lettre.formule) || "Veuillez agréer, Madame, Monsieur, l'expression de mes salutations distinguées.";
    return [
      String.raw`% TRAME DE LETTRE : remplace les blocs rouges [À COMPLÉTER] avant d'envoyer. Dépose signature.png à côté de ce fichier.`,
      String.raw`\documentclass[11pt,a4paper]{article}`,
      String.raw`\usepackage[utf8]{inputenc}`, String.raw`\usepackage[T1]{fontenc}`, String.raw`\usepackage[french]{babel}`,
      String.raw`\usepackage{geometry}`, String.raw`\usepackage{mathpazo}`, String.raw`\usepackage{graphicx}`,
      String.raw`\usepackage{xcolor}`, String.raw`\usepackage{microtype}`,
      String.raw`\newcommand{\ph}[1]{\textcolor{red}{\textbf{[#1]}}}`,
      String.raw`\geometry{margin=2.2cm}`, String.raw`\setlength{\parindent}{0pt}`, String.raw`\setlength{\parskip}{0.6em}`,
      String.raw`\begin{document}`, String.raw`\pagestyle{empty}`, "",
      entete.join("\n"), "",
      String.raw`\vspace{0.5cm}`, "",
      String.raw`\begin{flushright}\begin{minipage}{0.55\textwidth}À l'attention de l'équipe Recrutement\end{minipage}\end{flushright}`, "",
      String.raw`\vspace{0.4cm}`, "",
      String.raw`\textbf{Objet : ` + objet + "}", "",
      String.raw`\vspace{0.3cm}`, "",
      "Madame, Monsieur,", "",
      p1, "", p2, "", p3, "",
      formule, "",
      String.raw`\vspace{0.5cm}`, "",
      String.raw`\begin{flushright}`,
      String.raw`\IfFileExists{signature.png}{\includegraphics[width=4cm]{signature.png}\\}{}`,
      escapeTex(id.nom),
      String.raw`\end{flushright}`,
      String.raw`\end{document}`, "",
    ].join("\n");
  }

  return { norm, hit, escapeTex, cleanTitle, validerBanque, variante, analyser, preselection, competencesPour, renderCV, renderLettre, dateFr };
});
