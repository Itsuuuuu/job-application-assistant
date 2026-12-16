# API attendue par l'interface (assistant de candidature)

Ce document décrit ce que l'interface web appelle. Elle ne contient aucune logique métier : tout passe par `api.js`, qui fait des `fetch` vers le serveur Python local. En mode démo (`window.API_CONFIG.demo = true`), `api.js` simule ces routes en mémoire ; son code est la référence des formes de données.

## Règles de principe

- **L'utilisateur a toujours le dernier mot. Rien n'est envoyé sans son clic** : soit il ouvre le mail (`mailto:`) dans sa messagerie, soit, pour les **candidatures spontanées seulement**, il répond « Oui » au bouton d'envoi d'un coup (`POST /api/envoi`, voir la section « Envoi groupé »). Jamais d'envoi de formulaire.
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
- `POST /api/spontanees/importer` (fichier JSON en multipart, champ `fichier`, ou corps JSON ; format
  `app/import_spontanees.py`) → `{ "recues": 6, "nouvelles": 5, "deja_connues": 0, "completees": 1,
  "entreprises": [ { "id": "spontanee:…", "nom": "…", "statut": "a_trier", "raison": "…", "priorite": 1 } ] }`.
  Les entreprises arrivent directement dans le tri « candidatures spontanées », sans jugement ; une entreprise
  déjà connue sans argumentaire est complétée sans changer de statut. Fichier invalide : 400, rien n'est importé.
- `GET /api/tri/entreprises` → candidatures spontanées possibles, par priorité puis distance :
```json
{ "id": "siret:3515…", "nom": "…", "activite": "Programmation informatique (62.01Z)",
  "adresse": "…", "distance_km": 0.6, "taille": "6-9", "site": "https://…", "url": "https://…", "statut": "a_trier",
  "argumentaire": "…", "poste_vise": "…", "canal": "…", "priorite": 1 }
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

## Ce que l'interface calcule elle-même

- Les pastilles de notification du menu : offres à trier (`/api/tri/offres`), tri total (offres + entreprises), dossiers à relire (`a_relire` ou `modifie`).
- La carte « À faire maintenant » de la page de recherche.
- Les catégories d'offres à partir du `score` (voir les seuils plus haut).
- L'export PDF et CSV des candidatures envoyées.

## Pour brancher le vrai serveur

Dans la page, mettre `window.API_CONFIG = { demo: false, base: 'http://127.0.0.1:8000' }`. Aucune autre modification n'est nécessaire côté interface.


## Consommation de l'IA et coût estimé

L'interface affiche une carte de consommation en bas de la barre latérale, et le coût estimé avant de lancer la rédaction ou le jugement. Elle ne connaît aucune IA en particulier : tout vient de `carte`.

- `GET /api/usage` :

```json
{ "carte": { "titre": "Abonnement Claude",
             "jauges": [ { "libelle": "Session (5 h)", "pct": 49, "alerte": false }, { "libelle": "Semaine", "pct": 29, "alerte": false } ],
             "lignes": [ "Session : repart à zéro à 16 h 50. Semaine : jeudi 22 octobre. Mesuré à 12 h 49.",
                         "Utilisés par l'assistant : 18 200 tokens aujourd'hui, 41 500 ce mois-ci." ],
             "actualiser": "Mettre à jour (≈ 400 tokens)", "limite_atteinte": false },
  "session_pct": 43, "session_fin": "2026-10-17T16:50", "semaine_pct": 28, "semaine_fin": "2026-10-22T14:00",
  "limite_atteinte": false, "mesure_le": "2026-10-17T12:45",
  "estimation": {
    "redaction": { "dossiers": 2, "tokens": 9800, "pct_session": 1.9, "base": "moyenne de 3 rédaction(s) mesurée(s)" },
    "jugement":  { "offres": 5, "tokens": 2100, "pct_session": 0.4 } } }
```

- `POST /api/usage/actualiser` : même forme (avec `carte`), sans `estimation`.
- `carte.titre` : par exemple « Abonnement Claude », « API Mistral », « Ollama (sur ton Mac) ».
- `carte.jauges` : une ligne par jauge (6 px de haut) ; elle passe en ambre doux si `alerte` est vrai.
- `carte.lignes` : textes courts, affichés l'un sous l'autre en petit gris.
- `carte.actualiser` : libellé du bouton texte ; `null` si rien à mesurer. Le bouton devient « Mesure en cours… » pendant l'appel.
- `estimation.*.tokens` à 0 ou absent : la ligne de coût estimé n'est pas affichée. `pct_session` à `null` : la partie « (≈ … % de ta session) » est omise.
- L'interface relit `GET /api/usage` au chargement, après chaque tri, chaque rafraîchissement des dossiers, chaque rédaction, et après l'enregistrement ou le test de la connexion IA.


## Configuration en un bouton, profil, modèles de CV et statuts automatiques

Écrans ajoutés à l'interface : **Configuration** (dans Réglages, affiché d'office au premier chargement tant que `pret` est faux), **Mon profil**, **Modèle de CV**. Formats attendus par `api.js` (noms de champs utilisés par l'interface) :

- `GET /api/configuration` → `{ "etapes": [ { "id": "profil|cle_lba|ia|navigateur|modele_cv", "titre": "…", "detail": "…", "etat": "ok|attention|a_faire", "lien": "https://… (facultatif)" } ], "pret": false, "ia_automatique": true, "dossier_documents": "/chemin/vers/documents" }`. L'interface lit `etat` (ou `statut` à défaut).
- `PUT /api/configuration/cle-lba` `{ "cle": "…" }` → `{ "ok": true, "message": "Clé enregistrée." }`, ou erreur lisible.
- `GET /api/profil` → `{ "profil": {…}, "manques": ["phrase", …], "brouillon": {…} | null }`.
- `POST /api/profil/brouillon` → `{ "brouillon": {…} }` (mode automatique, peut durer une minute), ou `{ "consigne": "…" }` (mode copier-coller ; l'utilisateur colle la consigne puis clique « J'ai fini », ce qui relit `GET /api/profil`).
- `PUT /api/profil` `{ "profil": {…} }` → `{ "ok": true }`.
- Le formulaire du profil est **généré à partir de la structure de l'objet `profil`** (aucun champ codé en dur) : chaînes → champs, booléens → cases, listes de chaînes → étiquettes, listes d'objets → cartes à ajouter/supprimer, objets → groupes. Les clés de premier niveau deviennent des sections repliables (`identite`, `recherche`, `formations`, `experiences`, `projets`, `competences`, `langues`, `qualites`, `loisirs` sont reconnues et ordonnées ; les autres clés s'ajoutent à la suite). Les libellés français viennent d'un dictionnaire de clés courantes ; les autres sont mis en forme depuis le nom de la clé (`ma_part` → « Ma part »). La valeur `"A_COMPLETER"` s'affiche comme champ vide en orange (« À compléter ») ; si l'utilisateur la laisse vide, elle est renvoyée telle quelle.
- `GET /api/modeles-cv` → `[ { "id": "…", "nom": "…", "choisi": true, "apercu_url": "…pdf" | null } ]`. Tant que `apercu_url` est `null`, l'interface affiche « Aperçu en cours… » et relit la liste toutes les 3 secondes (8 fois au plus). `PUT /api/modele-cv` `{ "id": "…" }` → `{ "ok": true }`.
- **Jugement** : si `ia_automatique` est vrai, la carte « Jugement par… » est masquée et remplacée par « Les nouvelles offres sont jugées automatiquement ».
- **Garder** : le message renvoyé dans `messages` (ex. « Dossier créé, rédaction en cours ») est affiché tel quel. Tant qu'au moins un dossier est `attente_claude` et que `ia_automatique` est vrai, l'interface relit `GET /api/dossiers` toutes les 10 secondes.
- **Envoyé ?** : `envoi_a_confirmer: true` sur un dossier de `GET /api/dossiers` → bandeau « As-tu envoyé ta candidature ? » avec « Oui, c'est envoyé » (`POST /api/dossiers/{id}/statut` `{ "statut": "envoye" }`) et « Pas encore » (ferme le bandeau jusqu'au prochain chargement). Une pastille « Envoyé ? » apparaît aussi sur la ligne de la liste.
- **À relancer** : `a_relancer: true` sur une entrée de `GET /api/suivi` → pastille ambre « À relancer » sur la ligne.
- **Offre plus en ligne** : l'écart « L'offre n'est plus en ligne… » arrive en premier dans `ecarts` ; l'interface l'affiche comme les autres écarts.


## Côté serveur : formats exacts renvoyés

### Configuration, profil et modèles de CV

- `GET /api/configuration` →
```json
{ "pret": false, "ia_automatique": true, "dossier_documents": "/…/mes_documents",
  "etapes": [
    { "id": "profil", "titre": "Ton profil", "etat": "a_faire", "detail": "À compléter : …", "action": "Importer mon CV ou remplir le formulaire" },
    { "id": "cle_lba", "titre": "Recherche d'offres (La Bonne Alternance)", "etat": "ok", "detail": "Clé enregistrée.", "action": "Obtenir ma clé", "lien": "https://api.apprentissage.beta.gouv.fr/fr/compte/profil" },
    { "id": "ia", "titre": "Ton IA", "etat": "ok", "detail": "Claude Code, en automatique.", "action": "Choisir et tester mon IA" },
    { "id": "navigateur", "titre": "Navigateur pour fabriquer le CV en PDF", "etat": "ok", "detail": "Trouvé.", "action": null, "lien": null },
    { "id": "modele_cv", "titre": "Modèle de CV", "etat": "ok", "detail": "Modèle choisi : bandeau.", "action": "Choisir mon modèle de CV" } ] }
```
  `etat` : `ok`, `attention` (utilisable mais incomplet) ou `a_faire` (bloquant).
- `PUT /api/configuration/cle-lba` avec `{ "cle": "…" }` → `{ "ok": true, "message": "Clé enregistrée et vérifiée…" }`. La clé est testée auprès du site avant d'être enregistrée (dans `code/.env`, jamais renvoyée). Erreur 400 lisible si elle est refusée.
- `GET /api/profil` → `{ "profil": {…}, "manques": ["…"], "brouillon": {…} | null }`. `profil` a la forme de `code/modeles/profil.exemple.yaml`.
- `PUT /api/profil` avec `{ "profil": {…} }` → `{ "ok": true, "manques": [] }`. Vérifie la forme (erreur 400 qui nomme le champ), garde l'ancien profil en copie, et refait le résumé court du jugement.
- `POST /api/profil/brouillon` → en IA automatique : `{ "brouillon": {…}, "consigne": null }` (préparé depuis le CV de `mes_documents/cv/` et le questionnaire `mes_documents/A_REMPLIR_mes_informations.md` ; rien n'est inventé, ce qui manque vaut `"A_COMPLETER"` ; **rien n'est enregistré** avant `PUT /api/profil`). En copier-coller : `{ "brouillon": null, "consigne": "…" }`. Erreur 400 s'il n'y a ni CV ni questionnaire rempli.
- `GET /api/modeles-cv` → `[ { "id": "bandeau", "nom": "…", "choisi": true, "apercu_url": "http://…/api/modeles-cv/bandeau/apercu" } ]`.
- `GET /api/modeles-cv/{id}/apercu` → le PDF d'aperçu, fait avec le vrai profil (ou un profil d'exemple).
- `PUT /api/modele-cv` avec `{ "id": "epure" }` → `{ "ok": true }`. Le choix apparaît aussi dans `GET /api/reglages` (`modele_cv`) ; `PUT /api/reglages` ne l'écrase pas s'il ne l'envoie pas.

### Statuts automatiques (IA en mode automatique)

- `POST /api/recherche` : après la recherche, les offres utiles sont revérifiées (une fois par jour) et les nouvelles offres sont **jugées automatiquement** ; un échec du jugement apparaît dans `erreurs`, les offres restent alors à juger.
- `POST /api/jugement/preparer` en mode automatique : juge directement et renvoie `{ "nombre": 0, "consigne": "Jugement fait automatiquement : 3 retenue(s), 2 écartée(s). Rien à copier." }`.
- `POST /api/tri/decision` avec `garder` : la rédaction et la génération démarrent **en arrière-plan** ; le message vaut « Dossier créé, rédaction en cours » ; le dossier passe seul de `attente_claude` à `a_relire`. Même chose après `POST /api/offre-manuelle`.
- `GET /api/dossiers` : champ en plus `envoi_a_confirmer` (booléen) : le mail a été ouvert (`GET …/mailto`) mais le dossier n'est pas marqué envoyé.
- `GET /api/suivi` : champ en plus `a_relancer` (booléen) : envoyée depuis plus de 10 jours, sans réponse. Après 6 semaines sans réponse, `etat` passe seul à `cloturee`.
- Une offre gardée qui n'est plus en ligne ajoute en tête de `ecarts` : « L'offre n'est plus en ligne (vérifié le …) : inutile de l'envoyer. »


## Sources d'offres, pages carrières et tri en lot

- `GET /api/sources` → `[ { "id", "nom", "description", "contrats": ["stage", …], "actif": true, "configuree": false,
  "essentielle": false, "etat": "ok|a_faire|facultatif", "detail": "…", "inscription": "https://…" | null,
  "cles": [ { "nom": "ADZUNA_APP_ID", "libelle": "App ID" } ] } ]`. Les valeurs des clés ne sont **jamais** renvoyées.
  Sources : `la_bonne_alternance`, `la_bonne_boite`, `adzuna`, `carrieres`.
- `PUT /api/sources/{id}` avec `{ "actif": false }` et/ou `{ "cles": { "ADZUNA_APP_ID": "…", "ADZUNA_APP_KEY": "…" } }`
  → `{ "ok": true, "message": "…", "sources": [ … ] }`. Les clés sont testées auprès du site avant d'être enregistrées
  (erreur 400 lisible sinon).
- `GET /api/carrieres` → `[ { "id": "lever:acme", "nom": "Acme", "outil": "lever", "identifiant": "acme", "lien": "…" } ]`.
- `POST /api/carrieres` avec `{ "lien": "https://…", "nom": "facultatif" }` → `{ "ok": true, "entreprise": {…, "offres": 12},
  "message": "Acme suivie (Lever) : 12 offre(s)…" }`. Erreur 400 si l'outil n'est pas reconnu.
- `DELETE /api/carrieres/{id}` → `{ "ok": true }`.
- `GET /api/tri/offres` : champs en plus `source`, `source_libelle` (« Adzuna », « La Bonne Alternance »…) et
  `source_lien` (lien vers le site de la source, **obligatoire à afficher pour Adzuna**, sinon `null`). L'interface
  affiche « · via {source_libelle} » (en lien si `source_lien`) sur chaque offre : liste, fiche et carte de tri.
- `POST /api/tri/entreprises/rejeter-tout` → `{ "nombre": 32, "message": "…" }` : écarte toutes les candidatures
  spontanées à trier (gardées en mémoire, jamais reproposées) ; `POST /api/tri/annuler` remet tout le lot d'un coup.


## Envoi groupé : candidatures spontanées seulement, après un « Oui »

- `GET /api/envoi` → `{ "adresse", "serveur", "port", "max_par_jour", "pause_secondes", "copie_a_moi", "pret": bool,
  "envoyes_aujourd_hui": 0, "aide_mot_de_passe": "https://…" | null, "progres": { "en_cours", "total", "envoyes": [ids],
  "erreurs": ["…"], "fin" } }`. Le mot de passe n'est **jamais** renvoyé.
- `PUT /api/envoi/config` avec `{ "adresse", "mot_de_passe", "serveur"?, "port"?, "max_par_jour"?, "pause_secondes"?,
  "copie_a_moi"? }` → teste la connexion (aucun mail envoyé), range le mot de passe dans le trousseau du système →
  `{ "ok": true, "message", "envoi": {…} }`. Gmail, iCloud, Yahoo, Orange, Free, La Poste : serveur trouvé seul.
- `DELETE /api/envoi/config` → retire le mot de passe du trousseau.
- `GET /api/envoi/apercu` → `{ "pretes": [ { "id", "entreprise", "destinataire" } ], "bloquees": [ { "id", "entreprise",
  "raison" } ], "reste_aujourd_hui": 10 }` : **candidatures spontanées uniquement** (prête = rédigée, adresse du
  destinataire, cv.pdf et lettre.pdf ; ni envoyée ni supprimée). Les candidatures à une offre n'y figurent jamais.
- L'interface affiche un bouton « Envoyer les N candidatures spontanées », puis la question « Envoyer maintenant ces N
  candidature(s) spontanée(s) ? » avec la liste (entreprise → adresse) et deux boutons **Oui, envoyer** / **Non**.
- `POST /api/envoi` (corps vide) → envoie en arrière-plan toutes les candidatures spontanées prêtes et répond tout de suite
  `{ "en_cours": true, "total": 2, "refuses": ["<id> : raison"], "message" }`. Chaque mail part depuis la boîte de
  l'utilisateur avec cv.pdf et lettre.pdf, une copie cachée pour lui, une pause entre deux mails, dans la limite du
  plafond du jour ; la candidature passe ensuite en `envoye` et entre dans le suivi. Erreur 400 si aucune n'est prête.
- `GET /api/envoi/progres` → `{ "en_cours", "total", "envoyes", "erreurs", "fin" }` : à relire toutes les 3 s pendant l'envoi.
- `GET /api/dossiers` : champ en plus `envoi_possible` (candidature spontanée prête pour le bouton).


## Doublons, nouvelles sources, adresses, boîte mail, imports (2026-10-18)

- `POST /api/recherche` : champ en plus `doublons` (même offre déjà vue sur un autre site, ignorée).
- `GET /api/sources` : sources en plus `fonction_publique`, `himalayas`, `remotive` (sans clé). `GET /api/tri/offres` :
  `source_lien` renseigné pour toute source qui a un site (mention « via … » avec lien).
- `GET /api/envoi` : champs en plus `nom_expediteur`, `fournisseur` (id), `fournisseurs` ([{id, nom, domaines, serveur,
  port, aide, lien}]), `nom_profil`. `PUT /api/envoi/config` accepte aussi `nom_expediteur` ; `mot_de_passe` vide =
  garder celui du trousseau. L'interface ouvre une fenêtre « Ma boîte mail » (messagerie, compte, envoi, serveur).
- `GET /api/adresses` → `{ "sans_adresse": 2, "cherchees_aujourd_hui": 0, "max_par_jour": 3, "automatique": true,
  "progres": { "en_cours", "total", "trouvees": ["Entreprise : email"], "non_trouvees": ["Entreprise : raison"], "fin" } }`.
- `POST /api/adresses/chercher` → mode automatique : lance la recherche en arrière-plan `{ "consigne": null, "progres" }` ;
  copier-coller : `{ "consigne": "…" }` à donner à l'IA, puis `POST /api/adresses/importer` → `{ "trouvees": [], "refusees": [] }`
  (chaque adresse vérifiée sur sa page). Erreur 400 si plafond du jour atteint ou rien à chercher.
- `GET /api/accueil` → `{ "afficher": bool }` (première utilisation) ; `POST /api/accueil/fini`.
- `POST /api/import/linkedin` (multipart, champ `fichier` = archive .zip) et `POST /api/import/github` `{ "utilisateur" }`
  → `{ "ok": true, "ajouts": { "expériences": 2, … }, "message" }` : tout va dans le brouillon du profil (`GET /api/profil`
  → `brouillon`), à relire avant `PUT /api/profil`.


## Alertes emploi par mail (2026-10-19)

- Source `alertes_mail` dans `GET /api/sources` (sans clé ; active si la boîte mail est configurée avec `lire_alertes`).
- `GET /api/envoi` / `PUT /api/envoi/config` : champs en plus `lire_alertes` (bool), `serveur_imap` (vide = celui de la
  messagerie), `expediteurs_alertes` (liste de domaines en plus des sites connus). `fournisseurs[].imap` donne le serveur
  de lecture par défaut. La connexion de lecture est testée à l'enregistrement si `lire_alertes` est vrai.
- `GET /api/tri/offres` : les offres d'alertes ont `source: "alertes_mail"` et `source_libelle` « Indeed (alerte mail) »… ;
  l'interface les range dans la tuile « Alertes emploi (mail) » (pas dans les tuiles par score).


## Modifications non enregistrées et IA (2026-10-22)

- `POST /api/ia/tester` accepte la saisie en cours `{ fournisseur, modele, url_base, mode }` et la teste **sans l'enregistrer**
  (sans corps : teste le réglage enregistré). Seul `PUT /api/ia` enregistre.
- `PUT /api/ia` refuse (400, message lisible) une « connexion directe » (`mode: "api"`) avec une IA pas encore branchée :
  seul `claude_code` l'est ; les autres fournisseurs s'utilisent en `mode: "manuel"` (copier-coller).
- Interface : les autres écrans n'utilisent que les réglages ENREGISTRÉS ; quitter un écran (ou changer de dossier) avec
  des modifications non enregistrées (IA, réglages, lettre, mail, clés) demande « Les abandonner ? » puis les efface ;
  un rafraîchissement automatique n'écrase jamais une lettre ou un mail en cours de modification.
- Serveur injoignable : message « L'assistant ne répond plus : relance-le… » au lieu de « Failed to fetch ».


## Ajouts de novembre et décembre 2026

| Route | Rôle |
|---|---|
| `POST /api/offres/importer` | Offres trouvées dans un navigateur, copiées dans un fichier JSON (format : `app/import_offres.py`) : fichier `multipart` (champ `fichier`) ou corps JSON. Dédoublonnées, évidences écartées avec leur raison, nouvelles jugées en lot (automatique) ou consigne à copier. Réponse : `{recues, nouvelles, deja_vues, doublons, ecartees, offres: [{id, titre, entreprise, statut, raison, source, score?}], automatique, consigne}`. Dans le tri, `source_libelle` vaut « Indeed (trouvée dans le navigateur) »… |
| `POST /api/offre-avis` | Offre donnée (fichier ou lien, comme `/api/offre-manuelle`) jugée comme celles de la recherche, puis envoyée au tri. Réponse : `{id, titre, entreprise, statut, score, raison, automatique, consigne, deja_vue}` (`consigne` : la demande à copier en mode copier-coller). |
| `POST /api/ecartees/<id>/explication` | « Pourquoi cette note ? ». Réponse : `{explication: {correspond, manque, relecture, conclusion}, consigne}` ; gardée, jamais redemandée. `GET /api/ecartees` renvoie aussi `score`, `seuil`, `niveau_requis`, `contrat`, `explication`. |
| `PUT /api/dossiers/<id>/couleurs` | Corps : `{primaire, secondaire}` (tes couleurs), `{site}` ou `{depuis_site: true}` (logo officiel, sinon site connu), ou `{reinitialiser: true}`. Refait le CV et la lettre. Réponse : `{couleurs, message}`. |
| `PUT /api/dossiers/<id>/profil-cv` | Corps : `{texte}` (vide : texte automatique). Refait le CV. Réponse : `{profil_cv: {texte, modifie}, message}`. `GET /api/dossiers/<id>` renvoie aussi `profil_cv` et `couleurs`. |
| `GET /api/dossiers/<id>/entretien` | La fiche entretien enregistrée (`{entretien, automatique}`), ou `entretien: null`. |
| `POST /api/dossiers/<id>/entretien` | Prépare la fiche : en automatique `{entretien}` (1 à 3 minutes), sinon `{consigne}` à copier. |
| `POST /api/dossiers/<id>/exporter` | Copie en clair des PDF dans Téléchargements, pour les joindre soi-même. |
| `POST /api/dossiers/<id>/fusionner` | Un seul PDF « CV + lettre » (`<Nom>_CV_et_lettre_<Entreprise>.pdf`) et le CV ATS à part, en clair dans Téléchargements. Réponse : `{dossier, fichiers, message}`. |
| `GET /api/securite` | Bilan : disque, chiffrement, nuage, droits, secrets, sauvegarde (voyant par point). |
| `POST /api/securite/sauvegarde` | Crée une sauvegarde chiffrée. Réponse : `{message, bilan}`. |
| `POST /api/securite/cle-de-secours` | Renvoie la clé de secours (affichée sur demande seulement, jamais gardée à l'écran). |

Tous les liens renvoyés (`lien`, `url`, `site`, `source`…) sont des adresses `http(s)` ; `api.js` écarte les autres par
sécurité (un `javascript:` serait exécuté au clic). Un fichier envoyé de plus de 20 Mo est refusé (413).
