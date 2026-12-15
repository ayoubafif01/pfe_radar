# PFE Radar

Surveille les pages carrières d'entreprises françaises, repère les **stages de fin d'études (PFE)** en systèmes embarqués, firmware et hardware, te **prévient par mail** dès qu'une offre apparaît et les affiche dans un **dashboard web**.

- Tourne **toute seule, gratuitement, sans ton PC** : GitHub Actions lance le moniteur toutes les 15 minutes.
- Le dashboard est une page statique (GitHub Pages ou Vercel).
- **Aucune IA** : le tri se fait avec des règles de mots-clés lisibles dans `monitor/keywords.py`.
- **Candidature** : un bouton sur chaque offre conseille lequel de tes CV utiliser, quels projets mettre en avant, et génère le CV et une trame de lettre en LaTeX (voir « Candidature » plus bas). Tout se passe dans ton navigateur.

> **Ce que ça ne fait pas, volontairement :** surveiller « toutes » les entreprises de France (impossible : chacune a son site), ni scraper LinkedIn ou Indeed (interdit par leurs conditions, risque de blocage de ton compte). Le moniteur lit les **API et flux publics** des plateformes de recrutement que les entreprises utilisent (Workday, SmartRecruiters, Lever, Ashby, Teamtailor, Recruitee, Workable) et, en option, l'agrégateur Adzuna. Pour ajouter une entreprise, voir « Ajouter une entreprise » plus bas.

---

## Mise en route (≈ 20 min)

### 1. Créer le dépôt GitHub

1. Crée un compte sur github.com si besoin.
2. **New repository** → nom `pfe-radar` → **Public** (les minutes GitHub Actions sont gratuites et illimitées pour un dépôt public ; il ne contient aucune donnée personnelle) → Create.
3. Envoie-y le contenu de ce dossier (glisser-déposer dans l'interface web via « uploading an existing file », ou `git push`). Vérifie que le dossier `.github/workflows/` est bien envoyé.

### 2. Créer un « mot de passe d'application » Google (pour les mails)

Ne donne **jamais** ton vrai mot de passe Gmail à un script. Google propose un mot de passe séparé, révocable :

1. Va sur <https://myaccount.google.com/security> et active la **validation en 2 étapes**.
2. Va sur <https://myaccount.google.com/apppasswords>, crée un mot de passe d'application nommé `pfe-radar`.
3. Copie les 16 caractères affichés (une seule fois).

### 3. Ajouter les secrets dans GitHub

Dépôt → **Settings → Secrets and variables → Actions → New repository secret**. Crée :

| Nom | Valeur |
|---|---|
| `SMTP_USER` | ton adresse Gmail |
| `SMTP_PASSWORD` | le mot de passe d'application (16 caractères) |
| `MAIL_TO` | l'adresse qui reçoit les alertes (peut être la même) |
| `ADZUNA_APP_ID` et `ADZUNA_APP_KEY` | *(facultatif)* clés gratuites sur <https://developer.adzuna.com> |

Les secrets ne sont lisibles ni dans le code ni dans les logs.

### 4. Publier le dashboard

**Option A : GitHub Pages (le plus simple)**

1. **Settings → Pages → Build and deployment → Source : GitHub Actions**.
2. **Settings → Secrets and variables → Actions → onglet Variables → New repository variable** : `DEPLOY_PAGES` = `true`.
3. *(facultatif)* variable `DASHBOARD_URL` = l'adresse du dashboard : elle sera ajoutée dans les mails.

**Option B : Vercel (gratuit)**

1. Sur vercel.com, **Add New → Project**, importe le dépôt GitHub.
2. Laisse « Framework : Other », sans commande de build. `vercel.json` indique déjà le dossier `site`.
3. Ne crée pas la variable `DEPLOY_PAGES` : Vercel redéploie tout seul quand le moniteur enregistre du nouveau.

### 5. Premier lancement et tests

1. Onglet **Actions → « PFE Radar — surveillance » → Run workflow**. Pour une répétition sans rien écrire ni envoyer, coche « Simulation ».
2. Au premier vrai passage, tu reçois **un seul mail récapitulatif** de toutes les offres déjà ouvertes. Ensuite, un mail uniquement pour les nouvelles.
3. Ouvre le dashboard et déroule **« État des sources »** : chaque source y est **OK** ou **Erreur** avec le message exact. C'est le vrai test : je n'ai pas pu joindre ces sites depuis mon environnement, donc certaines adresses peuvent demander un ajustement (voir « Une source est en erreur »).

Tester le mail en local (facultatif) :

```bash
pip install -r requirements.txt
cp .env.example .env     # remplis-le ; il est ignoré par git
python -m monitor.main --test-mail
python -m monitor.main --dry-run     # tout lire, ne rien écrire, ne rien envoyer
```

---

## Utiliser le dashboard

- **Surveillance active** (vert) : le moniteur a tourné il y a moins de 2 h. Orange puis rouge s'il s'arrête.
- **Nouveau** : détectée il y a moins de 48 h. **2027** : l'annonce mentionne 2027.
- **Défense** : masquées par défaut et sans mail, selon ton souhait d'éviter ce secteur. Case « Afficher la défense » pour les voir. « Défense ? » signifie que le texte détaillé n'a pas pu être lu.
- **J'ai postulé / Ignorer** : stockés dans **ton navigateur** seulement, pas sur le serveur.
- Une offre qui disparaît de la page carrières reste visible 21 jours, grisée.

## Candidature : CV et lettre par offre

Le bouton **Candidature** de chaque offre :

1. note l'offre pour chacun de tes CV (mots-clés trouvés dans le titre et l'extrait) et **conseille** le meilleur ;
2. présélectionne tes expériences et projets les plus pertinents (les projets « brouillon » ne sont jamais cochés d'office) ;
3. ajoute des compétences si l'offre les demande (ex. Vivado / Vitis pour une offre FPGA) ;
4. génère le **CV en `.tex`** (téléchargement, ou « Ouvrir dans Overleaf » pour obtenir le PDF) et une **trame de lettre** avec entreprise, poste et référence remplis. Les parties à écrire à la main sont en rouge : `[À COMPLÉTER]`.

**Confidentialité.** Le dépôt est public : il ne contient ni ton téléphone, ni ton e-mail, ni le texte de tes CV. Tu importes **une fois** un fichier `banque_perso.json` (panneau « Ma candidature »). Il est gardé dans le `localStorage` de ton navigateur, jamais envoyé à un serveur ni écrit dans GitHub. Seul le bouton « Ouvrir dans Overleaf » envoie un document à overleaf.com, quand tu cliques dessus. `tests/test_no_personal_data.py` échoue si un numéro, une adresse ou un fichier de banque réelle arrive dans le dépôt, et `.gitignore` bloque `banque_perso*.json`, `signature*.png`, `CV_*` et `Lettre_*`.

Le format de la banque est montré par `tests/fixtures/banque_exemple.json` (données fictives). La logique est dans `site/candidature-engine.js` (testée par `node --test tests/candidature-engine.test.js`) et l'interface dans `site/candidature.js`.

## LinkedIn
Le moniteur ne lit **pas** LinkedIn : ses conditions d'utilisation interdisent les accès automatisés (ton compte risquerait d'être restreint) et son API d'offres est réservée à des partenaires agréés. Le dashboard propose à la place un panneau « Chercher sur LinkedIn » : des liens de recherche pré-remplis (France, plus récentes d'abord, période au choix) qui s'ouvrent dans ton navigateur, avec ton compte. Pour être prévenu automatiquement, crée aussi une alerte d'offres dans LinkedIn (Emploi → recherche → « Créer une alerte »). Le code est dans `site/linkedin.js` (testé par `node --test tests/linkedin.test.js`).

## Ajouter une entreprise

```bash
python -m monitor.discover https://careers.exemple.com
```

L'outil détecte la plateforme et affiche un bloc à coller dans `companies.yaml` sous `sources:`. Si le site n'utilise aucune plateforme connue, ajoute-le avec `type: html` (simple détection de liens, moins fiable).

## Une source est en erreur

- **HTTP 404** : l'identifiant de l'entreprise a changé. Retrouve-le avec `monitor.discover` sur sa page carrières.
- **HTTP 400/403/429** : la plateforme limite les requêtes. Allonge `min_interval_minutes` de cette source.
- Une source en erreur **ne ferme jamais** les offres déjà connues, et les autres sources continuent.

## Limites à connaître

- GitHub peut retarder une exécution planifiée de quelques minutes, et **désactive les workflows planifiés après 60 jours sans activité** dans le dépôt. Si le bandeau passe au rouge, va dans l'onglet Actions pour le réactiver.
- Le classement par mots-clés peut se tromper. Garde un œil sur les offres, et ajuste `monitor/keywords.py` si besoin. Vérifie toujours l'annonce d'origine avant de postuler.
- Safran, Thales, STMicroelectronics, Schneider, etc. n'ont pas de flux public simple : elles ne sont couvertes que partiellement via Adzuna, ou en ajoutant leur plateforme avec `discover`.

## Sécurité

- Aucun mot de passe dans le dépôt : tout passe par les **secrets GitHub** ou un `.env` local ignoré par git.
- Si un mot de passe a été collé dans une conversation ou un fichier, **change-le** immédiatement.
- Le moniteur n'envoie qu'**un mail à toi-même**. Il n'écrit à aucune entreprise.

## Structure

```
monitor/      moniteur Python (connecteurs, filtres, mail)
site/         dashboard statique (+ site/data/*.json écrits par le moniteur) et module Candidature
data/         mémoire du moniteur (offres vues, mails envoyés)
config.yaml   réglages ; companies.yaml : sources surveillées
tests/        tests Python (python -m pytest), moteur de CV et liens LinkedIn (node --test tests/candidature-engine.test.js, node --test tests/linkedin.test.js)
.github/      workflows : surveillance toutes les 15 min, tests
```
