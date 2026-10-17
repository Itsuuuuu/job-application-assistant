# API attendue par l'interface (assistant de candidature)

Ce document décrit ce que l'interface web appelle. Elle ne contient aucune logique métier : tout passe par `api.js`, qui fait des `fetch` vers le serveur Python local. En mode démo (`window.API_CONFIG.demo = true`), `api.js` simule ces routes en mémoire ; son code est la référence des formes de données.

## Règles de principe

- **L'utilisateur a toujours le dernier mot. Rien n'est jamais envoyé automatiquement** : pas de route « envoyer » côté serveur, pas d'envoi de mail ni de formulaire. Le mail n'est qu'un lien `mailto:` que l'utilisateur ouvre lui-même.
- Le serveur écoute en local (`http://127.0.0.1:8000` par défaut, réglable via `window.API_CONFIG.base`).
- Tout est en JSON, UTF-8, sauf les deux uploads (multipart, voir plus bas).
- **Erreurs** : un statut HTTP non 2xx avec `{"erreur": "message lisible en français"}`. L'interface affiche ce message tel quel en haut de l'écran.
- **CORS** : autoriser l'origine de la page (méthodes GET, POST, PUT, DELETE, en-tête `Content-Type`).
- Les dates sont au format ISO `AAAA-MM-JJ`. Les distances sont en km (nombre).
- Les noms de champs et les valeurs d'énumération ci-dessous sont à respecter exactement.

## Conventions importantes

- **Score = note sur 20, décimales autorisées** (par exemple `12.5`).
  - `>= 14` : « vraiment pertinente » (or)
  - `>= 10` et `< 14` : « pertinente » (argent)
  - `< 10` : « peu pertinente » (bronze)
- **Seuil de score** (`reglages.seuil`) : nombre de 0 à 20, pas de 0,5 (défaut 12). Sous ce seuil, l'offre est écartée.
- **Statuts d'un dossier** (`dossier.statut`) : `attente_claude`, `a_generer`, `a_relire`, `modifie`, `valide`, `envoye`, `supprime`.
  - Onglets de l'interface : « À traiter » = `attente_claude`, `a_generer`, `a_relire`, `modifie` ; « Validés » = `valide` ; « Envoyés » = `envoye` ; « Supprimés » = `supprime`.
- **Types** : `type` d'un dossier ou d'un suivi = `offre` ou `entreprise` (candidature spontanée). `contrat` = `alternance`, `stage` ou `cdi`.
- Supprimer un dossier ne supprime aucun fichier sur le disque.

## Routes

### Recherche
| Route | Rôle |
|---|---|
| `GET /api/recherche` | Dernière recherche, pour pré-remplir le formulaire. |
| `POST /api/recherche` | Lance la recherche. Peut durer plusieurs secondes (l'interface affiche un indicateur). |

Corps de `POST /api/recherche` (et réponse de `GET`) :
```json
{
  "types_contrat": ["alternance", "stage"],
  "disponibilite": "dès janvier 2027",
  "domaines": ["Réseaux", "Cybersécurité"],
  "ville": "Le Havre",
  "rayon_km": 50,
  "mots_cles": "réseaux, cybersécurité",
  "age_max_jours": 30,
  "romes": "M1810, M1805",
  "niveau_diplome": "Bac+3"
}
```
- `disponibilite` est obligatoire (texte libre court : « dès janvier 2027 », « de mars 2027 à juin 2027 », « dès maintenant »). Si elle est vide : erreur 400.
- `rayon_km` est un entier saisi librement (1 à 1000).
- `domaines` : domaines visés. Les documents de la bibliothèque marqués `utilise` (notamment la catégorie `objectif`) enrichissent la recherche.

Réponse de `POST /api/recherche` :
```json
{ "vues": 12, "deja_connues": 3, "ecartees": 4, "nouvelles": 5, "entreprises": 32, "erreurs": [] }
```
`erreurs` : liste de textes (sources qui n'ont pas répondu), affichée telle quelle.

### Villes (autocomplétion)
`GET /api/villes?q=le` → liste de 8 résultats maximum, la plus pertinente d'abord :
```json
[ { "nom": "Le Havre", "dep": "76" }, { "nom": "Le Mans", "dep": "72" } ]
```
- Appelée à chaque frappe (avec un léger délai côté interface).
- Insensible à la casse et aux accents. Mettre d'abord les noms qui commencent par `q`, puis ceux dont un mot commence par `q`. Ne pas renvoyer une ville dont le nom est déjà exactement `q`.
- Source conseillée : le fichier officiel des communes (hors ligne), pas une API distante.
- `dep` n'est pas affiché pour l'instant mais doit rester présent.

### Offres écartées par l'IA
- `GET /api/ecartees` → `[ { "id", "titre", "entreprise", "raison" } ]`. `raison` : une phrase courte.
- `POST /api/ecartees/{id}/reprendre` → `{ "ok": true }`. Remet l'offre dans les offres à trier, avec le statut retenue.

### Ajout manuel d'une offre
`POST /api/offre-manuelle` : l'utilisateur donne **soit un lien, soit un fichier** (PDF, doc, docx, odt, rtf, txt, md, html), éventuellement les deux. Le serveur lit l'offre, retrouve l'entreprise et le poste, puis crée un dossier à l'état `attente_claude`.
- Lien seul : JSON `{ "lien": "https://..." }`.
- Avec fichier : `multipart/form-data` avec le champ `fichier` (et `lien` en option).
- Réponse : `{ "dossier": "<id>", "consigne": "texte à donner à l'IA pour traiter l'offre" }`.

### Jugement des offres par l'IA (mode copier-coller)
- `POST /api/jugement/preparer` → `{ "nombre": 5, "consigne": "…" }`. Prépare le fichier de jugement et renvoie le texte que l'utilisateur copie dans son IA.
- `POST /api/jugement/importer` → `{ "retenues": 3, "ecartees": 2, "fermees": 0, "oubliees": 0, "erreurs": [] }`. Importe le résultat écrit par l'IA.

### Tri des offres et des entreprises
- `GET /api/tri/offres` → liste d'offres à trier :
```json
{ "id": "la_bonne_alternance:6ac6", "titre": "…", "entreprise": "…", "ville": "14000 Caen",
  "distance_km": 50.3, "contrat": "alternance", "score": 14, "raison": "une phrase",
  "resume": "extrait de l'offre", "lien": "https://…", "statut": "retenue" }
```
- `GET /api/tri/entreprises` → candidatures spontanées possibles :
```json
{ "id": "siret:3515…", "nom": "…", "activite": "Programmation informatique (62.01Z)",
  "adresse": "…", "distance_km": 0.6, "taille": "6-9", "site": "https://…", "url": "https://…", "statut": "a_trier" }
```
- `POST /api/tri/decision` avec `{ "id": "…", "decision": "garder" | "peut_etre" | "rejeter" }` → `{ "messages": ["Dossier créé"] }`.
  - `garder` crée un dossier `attente_claude`, sauf si le plafond du jour `max_dossiers_par_jour` est atteint : l'élément est alors gardé pour le lendemain et le message vaut « Plafond du jour atteint, préparé demain ».
  - `peut_etre` et `rejeter` ne créent pas de dossier.
- `POST /api/tri/annuler` → `{ "message": "Dernier choix annulé" }`. Annule la dernière décision (et supprime le dossier créé le cas échéant). Erreur 400 « Rien à annuler. » s'il n'y a rien.

### Dossiers de candidature
- `GET /api/dossiers` → `[ { "id", "entreprise", "poste", "type", "statut", "ecarts": ["…"], "lien" } ]`. `ecarts` : points de décalage entre l'offre et le profil, affichés avec un avertissement (liste vide si aucun).
- `POST /api/dossiers/rediger` (mode automatique uniquement) : le serveur traite lui-même tous les dossiers `attente_claude` avec l'IA configurée (lettre + mail + CV adapté), les passe à `a_relire`, puis répond `{ "ok": true, "nombre": 3 }`. Rien n'est jamais envoyé. L'interface affiche « Rédaction en cours… » pendant l'appel ; prévoir qu'il peut durer plusieurs minutes (ou répondre tout de suite et laisser l'interface rafraîchir `GET /api/dossiers`).
- `GET /api/dossiers/consigne` → `{ "nombre": 3, "consigne": "…" }`. `nombre` = dossiers en `attente_claude`. Le bouton « Copier la demande » copie `consigne`.
- `GET /api/dossiers/{id}` :
```json
{ "statut": "a_relire", "ecarts": [],
  "fiche_markdown": "## Poste\n\n- **Entreprise** : …\n- **Lien** : …\n- **Contact** : …\n- **Disponibilité** : …\n\n## Missions\n\n- …",
  "lettre": "texte de la lettre",
  "mail": { "destinataire": "…", "objet": "…", "corps": "…" },
  "cv_url": "http://127.0.0.1:8000/…/cv.pdf", "cv_ats_url": "http://…/cv_ats.pdf" }
```
  `cv_url` et `cv_ats_url` sont `null` tant que le PDF n'existe pas. Le markdown de la fiche n'utilise que des titres `##`, des puces `- ` et, dans une puce, une étiquette en gras `**Libellé** : valeur`.
- `POST /api/dossiers/{id}/generer` avec `{ "elements": ["cv", "cvats", "lettre", "mail"] }` (tout ou partie, dans n'importe quel ordre).
  - Ne génère que les éléments demandés. Si `elements` est absent, tout générer.
  - Réponse : `{ "fichiers": ["cv.pdf", "lettre.pdf"], "avertissements": ["2 écart(s) avec ton profil à relire"] }`.
  - Le dossier passe en `a_relire` s'il était en attente.
- `PUT /api/dossiers/{id}/lettre` avec `{ "texte": "…" }` → `{ "ok": true }`. Statut → `modifie`.
- `PUT /api/dossiers/{id}/mail` avec `{ "destinataire", "objet", "corps" }` → `{ "ok": true }`. Statut → `modifie`.
- `GET /api/dossiers/{id}/mailto` → `{ "lien": "mailto:…?subject=…&body=…" }` (déjà encodé). L'interface ouvre ce lien : le mail s'ouvre dans l'application de messagerie de l'utilisateur, qui l'envoie lui-même.
- `POST /api/dossiers/{id}/statut` avec `{ "statut": "valide" | "envoye" | "supprime" }` → `{ "ok": true }`. « Supprimé » ne supprime aucun fichier.

### Candidatures envoyées (suivi)
Saisi et mis à jour par l'utilisateur, jamais automatique.
- `GET /api/suivi` → liste :
```json
{ "id": "s1", "entreprise": "…", "poste": "…", "date_envoi": "2026-10-09",
  "etat": "envoyee" | "relancee" | "entretien" | "cloturee",
  "reponse": "aucune" | "positive" | "negative",
  "contrat": "alternance" | "stage" | "cdi", "type": "offre" | "entreprise" }
```
- `POST /api/suivi` avec `{ entreprise, poste, date_envoi, contrat, type }` → l'objet créé (`etat: "envoyee"`, `reponse: "aucune"`).
- `PUT /api/suivi/{id}` avec `{ "etat"?, "reponse"? }` → l'objet mis à jour.
- `DELETE /api/suivi/{id}` → `{ "ok": true }`.
- L'**export PDF / CSV** (bouton « Exporter ») est généré dans l'interface : le serveur n'a rien à faire pour ça.
- Quand un dossier passe à `envoye`, c'est utile (au choix) d'ajouter automatiquement la ligne correspondante dans le suivi.

### Réglages
`GET /api/reglages` et `PUT /api/reglages` :
```json
{ "seuil": 12, "max_jugees_par_jour": 50, "max_dossiers_par_jour": 5 }
```
`PUT` renvoie les réglages enregistrés.

### Bibliothèque de documents
- `GET /api/documents` → `[ { "id", "nom", "categorie", "taille", "date", "utilise" } ]`
  - `categorie` : `cv`, `diplome`, `projet`, `objectif` ou `autre`. `taille` en octets.
- `POST /api/documents` (multipart) : champs `categorie` et un ou plusieurs `fichiers` → `{ "ok": true }`.
- `PUT /api/documents/{id}` avec `{ "utilise": true|false }` → `{ "ok": true }`.
- `DELETE /api/documents/{id}` → `{ "ok": true }`.

### Connexion à l'IA
- `GET /api/ia` / `PUT /api/ia` :
```json
{ "fournisseur": "claude_code" | "anthropic" | "openai" | "google" | "mistral" | "ollama",
  "modele": "", "url_base": "", "mode": "api" | "manuel", "cle_definie": false }
```
  - `PUT` accepte en plus `cle_api` (texte). **La clé n'est jamais renvoyée** : seul `cle_definie` (booléen) indique qu'elle existe. La stocker dans le Trousseau macOS plutôt que dans un fichier.
  - `claude_code` : mode `api` = **automatique**, le serveur lance lui-même Claude Code sur le Mac (ex. `claude -p "<consigne>"` en sous-processus, sans clé, sans copier-coller) ; c'est le mode par défaut. Mode `manuel` = l'utilisateur copie la consigne et la colle lui-même. Aucun modèle ni clé n'est demandé pour `claude_code`. `ollama` est toujours en mode `api` avec `url_base` (par défaut `http://127.0.0.1:11434`).
- `POST /api/ia/tester` → `{ "ok": true, "message": "Connexion réussie." }`. Pour `claude_code` en mode `api`, le serveur lance vraiment Claude Code avec un message court (« Réponds uniquement par : connexion OK ») et renvoie `{ "ok": true, "message": "Claude Code répond : connexion OK." }`, ou une erreur lisible si la commande `claude` est introuvable. En mode `manuel`, renvoie `{ "ok": true, "message": "Mode copier-coller : rien à tester ici." }`, ou erreur lisible (« Ajoute une clé API pour tester la connexion. »).

### Statistiques
`GET /api/bilan` →
```json
{ "jugees": 38, "retenues": 11, "ecartees_claude": 27, "gardees": 6, "dossiers_crees": 6, "dossiers_generes": 4 }
```
Affichées dans les Réglages. Cliquer sur `ecartees_claude` ouvre la liste des offres écartées.

### Consommation (abonnement Claude)
- `GET /api/usage` → dernière mesure réelle, sans appeler Claude :
```json
{ "session_pct": 43, "session_fin": "2026-10-17T16:50", "semaine_pct": 28, "semaine_fin": "2026-10-22T14:00",
  "limite_atteinte": false, "mesure_le": "2026-10-17T12:45",
  "estimation": {
    "redaction": { "dossiers": 2, "tokens": 9800, "pct_session": 1.9, "base": "moyenne de 3 rédaction(s) mesurée(s)" },
    "jugement":  { "offres": 5, "tokens": 2100, "pct_session": 0.4 } } }
```
  - **`carte` (à utiliser pour l'affichage, valable pour toutes les IA)** :
```json
"carte": { "titre": "Abonnement Claude",
           "jauges": [ { "libelle": "Session (5 h)", "pct": 49, "alerte": false }, { "libelle": "Semaine", "pct": 29, "alerte": false } ],
           "lignes": [ "Session : repart à zéro à 16 h 50. Semaine : jeudi 22 octobre. Mesuré à 12 h 49.",
                       "Utilisés par l'assistant : 18 200 tokens aujourd'hui, 41 500 ce mois-ci." ],
           "actualiser": "Mettre à jour (≈ 400 tokens)", "limite_atteinte": false }
```
    Le titre et le contenu dépendent de l'IA choisie : Claude Code a deux jauges ; une API payante (OpenAI, Mistral…) n'a pas de jauge mais une ligne « Facturation à l'usage » ; Ollama « ni limite ni coût » ; en copier-coller, une ligne d'explication. La dernière ligne compte toujours les tokens envoyés par l'assistant. `actualiser` vaut `null` quand il n'y a rien à mesurer : pas de bouton. Les anciens champs `session_pct`… restent présents mais ne sont plus nécessaires.
  - `session_pct` : % utilisé de la session de 5 heures de l'abonnement ; `semaine_pct` : % de la semaine. Les `*_fin` disent quand ils repartent à zéro.
  - Avant toute mesure, l'objet ne contient que `estimation`.
  - `pct_session` vaut `null` tant que le programme n'a pas encore appris combien de % coûtent 1 000 tokens (il l'apprend à chaque rédaction automatique).
  - Idée d'affichage : une jauge discrète « Session 43 % · semaine 28 % » dans la barre latérale, et sous « Lancer la rédaction » : « Coût estimé : ~9 800 tokens (≈ 1,9 % de ta session) ».
- `POST /api/usage/actualiser` → même forme que `GET` (avec `carte`, sans `estimation`). Pose une question minuscule à Claude (environ 400 tokens) pour avoir un % à jour. Erreur 400 si l'IA choisie n'a rien à mesurer.

## Ce que l'interface calcule elle-même

- Les pastilles de notification du menu : offres à trier (`/api/tri/offres`), tri total (offres + entreprises), dossiers à relire (`a_relire` ou `modifie`).
- La carte « À faire maintenant » de la page de recherche.
- Les catégories d'offres à partir du `score` (voir les seuils plus haut).
- L'export PDF et CSV des candidatures envoyées.

## Pour brancher le vrai serveur

Dans la page, mettre `window.API_CONFIG = { demo: false, base: 'http://127.0.0.1:8000' }`. Aucune autre modification n'est nécessaire côté interface.
