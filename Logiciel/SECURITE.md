# Sécurité des données de l'assistant de candidature

Ce document décrit comment l'assistant protège les données qu'on lui confie et les fichiers qu'il produit :
ce qu'on protège, contre qui, par quels moyens, où c'est dans le code, comment c'est vérifié, et ce qui reste à faire.

## 1. Ce qu'on protège (inventaire des données)

| Donnée | Où | Sensibilité | Protection |
|---|---|---|---|
| Profil (identité, téléphone, mail, parcours) | `mes_documents/.profil/profil.yaml` (+ brouillon, version précédente) | **Élevée** : données personnelles (RGPD) | Chiffré AES-256-GCM |
| Résumé envoyé à l'IA | `mes_documents/.profil/resume_court.md` | Moyenne | Chiffré AES-256-GCM |
| Base des offres, décisions, historique | `code/donnees/offres.db` | Moyenne | Base chiffrée SQLCipher (AES-256) |
| Clés d'API (La Bonne Alternance, France Travail, Adzuna) | trousseau du système | **Élevée** : secrets | Trousseau, jamais dans un fichier |
| Mot de passe d'application de la boîte mail | trousseau du système | **Critique** | Trousseau, jamais dans un fichier |
| Clé maîtresse de chiffrement | trousseau du système | **Critique** | Trousseau + clé de secours hors de l'ordinateur |
| CV, lettres, mails produits (PDF compris), fichiers de travail | `mes_cv/` | Élevée (téléphone, mail, parcours) | Chiffré AES-256-GCM, export en clair sur ton clic |
| Documents donnés (CV, diplômes…), aperçus de CV | `mes_documents/`, `code/donnees/apercus/` | Élevée | Chiffré AES-256-GCM |
| Lot à juger, ville de recherche, réglages de la boîte mail | `code/donnees/` | Moyenne | Chiffré AES-256-GCM |
| Sauvegardes | `sauvegardes/*.sauvegarde` | Élevée (tout y est) | Archive chiffrée AES-256-GCM |

## 2. Modèle de menace

On raisonne avec la triade **DIC** (Disponibilité, Intégrité, Confidentialité ; en anglais *CIA*) :

- **Confidentialité** : personne d'autre que l'utilisateur ne lit ses données.
- **Intégrité** : une modification non voulue d'un fichier est détectée, pas lue comme si de rien n'était.
- **Disponibilité** : on ne perd pas ses données (panne, erreur, vol de l'ordinateur).

| Menace | Exemple concret | Mesures |
|---|---|---|
| Copie du dossier hors de l'ordinateur | dossier synchronisé sur iCloud, clé USB perdue, archive envoyée par erreur | M2, M3, M6, M10 |
| Vol ou perte de l'ordinateur | Mac volé éteint | M1, M2 |
| Autre compte sur le même ordinateur | session d'un proche | M4 |
| Site web malveillant ouvert dans le navigateur | page qui tente de piloter `127.0.0.1:8000` (CSRF) ou de lire tes données (DNS rebinding) | M7, M8 |
| Injection de code dans l'interface | script externe compromis, cadre invisible (clickjacking) | M8, M9 |
| Fuite d'un secret dans git | clé d'API commitée par erreur | M5, M12 |
| Archive de sauvegarde piégée | fichier `../../` qui s'écrit hors du dossier (path traversal) | M6 |
| Dépendance vulnérable | faille connue dans Flask, cryptography… | M11 |
| Perte de données | disque en panne, mauvaise manipulation | M6 |
| Envoi non voulu | mail parti sans accord | Règle n°2 (`CLAUDE.md`) : rien n'est envoyé sans clic, seul `app/envoi.py` envoie |

Hors périmètre : un logiciel malveillant qui tourne déjà sous le compte de l'utilisateur (il aurait accès au
trousseau déverrouillé comme l'utilisateur lui-même) ; on s'en remet alors au système (mises à jour, Gatekeeper).

## 3. Les mesures (défense en profondeur)

Principe : **plusieurs couches indépendantes**. Si l'une cède, les autres tiennent encore.

### M1 — Chiffrement du disque (FileVault, BitLocker, LUKS)
- **Quoi** : tout le disque est chiffré par le système ; ordinateur éteint, rien n'est lisible.
- **Où** : vérifié par `securite.disque_chiffre()` (`fdesetup status` sur Mac), affiché dans le bilan.
- **Pourquoi pas suffisant seul** : dès que la session est ouverte, les fichiers sont en clair pour tout ce qui
  les copie (nuage, clé USB). D'où M2.

### M2 — Chiffrement applicatif AES-256-GCM de tout ce que l'app écrit
- **Quoi** : **tout** fichier personnel est chiffré par l'application elle-même : profil, brouillon, résumé,
  chaque dossier de candidature (CV et lettre en PDF compris, lettre, mail, offre, extraits du profil, mail envoyé),
  les documents donnés (ton CV d'origine, tes diplômes), les aperçus de CV, le lot à juger, ta ville de recherche
  et les réglages de ta boîte mail. Une copie du dossier (nuage, clé USB, autre ordinateur) ne révèle rien.
- **PDF** : reportlab et Chrome écrivent le PDF dans un dossier temporaire privé, effacé aussitôt ; il est chiffré
  directement à sa place définitive (`securite.sortie_chiffree`). L'interface l'affiche déchiffré **en mémoire**,
  jamais gardé en cache. Les boutons **« Exporter les PDF »** et **« CV + lettre en un PDF »** déposent une copie en
  clair dans Téléchargements, pour la joindre toi-même : c'est le seul moment où un document sort en clair, et seulement sur ton clic.
- **Migration** : au démarrage, tout fichier encore en clair (ancienne version, document déposé dans le Finder,
  réponse écrite par Claude Code en copier-coller) est chiffré, en gardant sa date de modification.
- **Algorithme** : AES-256 en mode **GCM** (chiffrement *authentifié*, AEAD) : il assure la confidentialité
  **et** l'intégrité. Un seul bit modifié et la lecture échoue (« fichier modifié ou abîmé »).
- **Nonce** de 96 bits tiré au hasard à chaque écriture (`secrets.token_bytes`) : deux écritures du même texte
  donnent deux fichiers différents ; jamais de réutilisation de nonce (qui casserait GCM).
- **Format** : `ACGCM1` (en-tête, aussi utilisé comme donnée associée authentifiée) + nonce + chiffré + tag.
  L'en-tête versionné permettra de changer d'algorithme plus tard.
- **Écriture atomique** : fichier temporaire créé en 600, puis remplacement d'un coup (`os.replace`) :
  jamais de fichier à moitié écrit en cas de coupure.
- **Où** : `code/app/securite.py` (`chiffrer`, `dechiffrer`, `lire_texte`, `ecrire_texte`), utilisés par
  `profil.py`, `profil_assistant.py`, `imports.py`, `jugement.py`.
- **Migration** : au démarrage, un ancien fichier en clair est chiffré (`chiffrer_existants`).
- **Bibliothèque** : `cryptography` (référence en Python, s'appuie sur OpenSSL). On n'écrit jamais son propre
  algorithme de chiffrement.

### M3 — Base de données chiffrée (SQLCipher)
- **Quoi** : la base SQLite des offres est chiffrée page par page en AES-256 par **SQLCipher**.
- **Où** : `code/app/memoire.py` (`_ouvrir` : `PRAGMA key`), migration d'une base en clair par
  `chiffrer_base_existante` (export vers une base chiffrée, **vérification du nombre de lignes de chaque table**,
  puis remplacement).
- **Vérifié** : un SQLite ordinaire ne peut plus l'ouvrir ; « Safran » n'apparaît plus dans le fichier brut.

### M4 — Gestion des clés : trousseau du système + dérivation HKDF
- **Clé maîtresse** : 256 bits aléatoires, créée au premier lancement, rangée dans le **trousseau** du système
  (Trousseau d'accès sur Mac, Gestionnaire d'identification sur Windows, Secret Service sous Linux) via `keyring`.
  Elle n'est **jamais écrite dans un fichier** ni dans git.
- **Séparation des usages** : deux clés **dérivées** par **HKDF-SHA256** (une pour les fichiers, une pour la base).
  Une clé = un usage : une faiblesse sur l'un ne touche pas l'autre.
- **Secrets des services** (clés d'API, mot de passe de la boîte mail) : eux aussi dans le trousseau.
  Une ancienne `code/.env` est déplacée dans le trousseau au démarrage puis supprimée (`sources/commun._migrer_env`).

### M5 — Moindre privilège sur les fichiers
- **Quoi** : dossiers personnels en **700** et fichiers en **600** : lisibles par le seul compte de l'utilisateur.
- **Où** : `securite.durcir_droits()` au démarrage, et `os.umask(0o077)` : tout fichier créé ensuite naît privé.
- Ne concerne pas Windows, où le profil utilisateur est déjà privé par ses listes de contrôle d'accès.

### M6 — Sauvegardes chiffrées et clé de secours
- **Quoi** : une archive unique (`.sauvegarde`) de documents, CV, base et réglages, chiffrée AES-256-GCM.
  Bouton « Créer une sauvegarde chiffrée » dans Réglages > Configuration > Sécurité de tes données.
- **Clé de secours** : la clé maîtresse encodée (44 caractères), affichée sur demande seulement, masquée dès
  qu'on change d'écran. À noter **hors de l'ordinateur** (papier, gestionnaire de mots de passe).
- **Restauration protégée** : chaque chemin de l'archive est vérifié avant extraction (**path traversal** :
  une entrée `../../x` est refusée).
- **Restauration sur un autre ordinateur** : possible avec la clé de secours ; l'installation de la clé refuse
  d'écraser une autre clé déjà présente (qui protège peut-être d'autres données).
- Règle de 3-2-1 conseillée : 3 copies, 2 supports, 1 hors site (par ex. Time Machine + une sauvegarde
  chiffrée sur une clé USB rangée ailleurs).

### M7 — Serveur local : exposition minimale, CSRF et DNS rebinding
- Le serveur n'écoute que **127.0.0.1** : invisible depuis le réseau.
- **Contrôle de l'origine** (anti-**CSRF**) : une requête d'écriture qui vient d'une autre page est refusée (403).
  L'origine `null` (fichier local, cadre isolé) est refusée aussi.
- **Contrôle de l'hôte** (anti-**DNS rebinding**) : un site peut faire pointer son propre nom vers 127.0.0.1 pour
  contourner la règle d'origine ; tout en-tête `Host` autre que `127.0.0.1`, `localhost` ou `[::1]` est refusé.
- Corps JSON obligatoire (`Content-Type: application/json`) : un formulaire d'un autre site ne peut pas l'envoyer
  sans autorisation préalable du navigateur.
- **Erreurs** : le détail d'une erreur inattendue reste dans le terminal, la réponse n'expose ni chemin ni pile.
- **Cache** : `Cache-Control: no-store` sur `/api/` et `/fichiers/` : les données ne restent pas dans le cache du navigateur.
- **Où** : `code/app/serveur.py` (`refuser_les_autres_sites`, `cors`, `erreur`).

### M8 — En-têtes de sécurité HTTP et politique de contenu (CSP)
| En-tête | Valeur | Contre quoi |
|---|---|---|
| `Content-Security-Policy` | tout en `'self'`, aucun site extérieur | injection de script, fuite de données vers un autre site (`connect-src 'self'`) |
| `X-Frame-Options` + `frame-ancestors 'self'` | `SAMEORIGIN` | clickjacking (interface cachée dans un cadre d'un autre site) |
| `X-Content-Type-Options` | `nosniff` | un fichier interprété comme un script |
| `Referrer-Policy` | `no-referrer` | fuite d'adresse vers les sites ouverts depuis l'interface |
| `Cross-Origin-Opener-Policy` / `Resource-Policy` | `same-origin` | accès d'autres onglets ou sites aux ressources |
| `Permissions-Policy` | caméra, micro, position… coupés | usage d'une API sensible du navigateur |

Compromis assumé : l'interface (conçue avec Claude Design) compile ses gabarits dans le navigateur, d'où
`'unsafe-inline'` et `'unsafe-eval'`. Le risque est limité parce qu'aucun contenu ne peut venir d'ailleurs que
du serveur local (`default-src 'self'`).

### M9 — Pas de dépendance à un site extérieur à l'exécution
- React, ReactDOM et Babel sont servis par l'assistant lui-même (`code/interface/vendor/`), copies vérifiées
  avec leur empreinte **SRI SHA-384** d'origine. Plus aucun appel à un CDN : rien à intercepter, fonctionne hors ligne.

### M10 — Dossier hors des services de synchronisation
- Le bilan signale un dossier copié sur iCloud (Bureau et Documents), OneDrive, Dropbox, Google Drive
  (`securite.dossier_synchronise`). Même chiffrées, il vaut mieux que les données ne quittent pas l'ordinateur.

### M11 — Chaîne d'approvisionnement (dépendances)
- Versions **figées** dans `code/requirements.txt` : une mise à jour n'arrive que si on la choisit.
- Audit des vulnérabilités connues : `pip-audit -r code/requirements.txt` (résultat au 22 octobre 2026 :
  aucune vulnérabilité connue).

### M12 — Secrets et données personnelles hors de git, vérifiés par un test
- `.gitignore` : `mes_documents/`, `mes_cv/`, `code/donnees/`, `sauvegardes/`, `.env`.
- Test automatique `test_aucun_secret_ni_donnee_personnelle_dans_git` : parcourt tous les fichiers suivis par git
  à la recherche de clés privées, jetons JWT, clés d'API connues (AWS, GitHub, Google, Slack, OpenAI, Anthropic),
  variables de clé remplies et numéros de téléphone.

### M13 — Minimisation et pseudonymisation des données envoyées à l'IA (RGPD)
- Pour juger les offres, l'IA ne reçoit qu'un **résumé court** du profil, pas le profil entier ; pour rédiger,
  seulement les extraits utiles (`extraits_profil.yaml`). Principe de **minimisation** (RGPD, article 5).
- **Pseudonymisation** (`code/app/masque.py`, RGPD article 4.5) : avant **chaque** envoi à l'IA, ton nom, ton prénom,
  ta ville, ton téléphone, ton mail, tes liens GitHub et LinkedIn, et toute adresse mail ou tout numéro de téléphone
  du texte sont remplacés par des repères (`[CANDIDAT]`, `[VILLE]`, `[EMAIL_1]`…). La réponse est remise en clair
  sur ton ordinateur. Le masquage est fait à un seul endroit, `ia.lancer_claude`, par lequel passe tout appel.
- **Copier-coller** : l'IA ne lit plus aucun fichier sur le disque (ils sont chiffrés). Le message à coller
  contient le texte nécessaire, déjà masqué ; la réponse écrite par Claude Code est remise en clair puis chiffrée
  dès que l'app la lit. Le masquage ne dépend que du texte : le refaire redonne exactement les mêmes repères.
- Les données restent sur l'ordinateur : pas de serveur distant de l'application, pas de compte.
- **Ce qui sort, en plus de l'IA** (aucune donnée personnelle) : le nom de l'entreprise visée vers l'annuaire officiel
  des entreprises (data.gouv.fr, pour l'onglet Entretien) et la lecture de la page d'accueil publique de son site
  (pour ses couleurs) et vers Wikidata (son logo officiel). Un site protégé contre les robots est respecté : on choisit alors les couleurs soi-même.
- **Liens affichés** : seuls les liens `http(s)://` venant de l'IA sont gardés (fiche entretien), jamais
  `javascript:` qui pourrait s'exécuter dans l'interface.
- **Projets** : `mes_projets/` est chiffré comme le reste ; seuls son mode d'emploi et un exemple fictif sont en clair.

## 4. Vérification : les tests

`code/.venv/bin/python -m pytest` (plus de 370 tests, sans réseau, sans IA, sans mail, faux trousseau).
Garde-fou : à la fin de chaque série, un contrôle échoue si un seul de tes vrais fichiers a été modifié, créé
ou supprimé (ajouté après qu'un test a chiffré par erreur trois fichiers de travail, restaurés depuis la sauvegarde).
`tests/test_securite.py` vérifie notamment :

- aller-retour chiffrer/déchiffrer, fichier en 600, nonce neuf à chaque écriture ;
- illisible avec une autre clé ; **un bit modifié est détecté** ;
- clé maîtresse dans le trousseau, clés dérivées toutes différentes ;
- migration d'un profil et d'une base en clair ; la base n'est plus lisible par SQLite ordinaire ;
- droits ramenés à 700/600 ;
- sauvegarde chiffrée puis restaurée à l'identique, aussi avec la seule clé de secours ;
- archive piégée (`../../`) refusée ; clé de secours qui n'écrase jamais une autre clé ;
- détection d'iCloud / OneDrive ; bilan ;
- dossier de candidature entièrement chiffré (PDF compris), PDF valide une fois déchiffré, servi sans cache ;
- export des PDF sur ton clic ; document ajouté chiffré et toujours lisible ;
- ancien dossier en clair chiffré au démarrage sans paraître « modifié à la main » ;
- masquage : aucun nom, ville, mail ni téléphone dans le texte envoyé à l'IA, réponse remise en clair ;
- copier-coller : message masqué, réponse avec repères remise en clair puis chiffrée ;
- en-têtes de sécurité, DNS rebinding bloqué, origine `null` refusée, erreur 500 sans détail ;
- aucun secret ni donnée personnelle dans git.

## 5. Limites connues (et pourquoi)

- **Ce qui part forcément** : le recruteur reçoit ton CV (c'est le but) ; l'IA voit tes expériences et compétences,
  sans savoir à qui elles appartiennent.
- **Premier profil préparé depuis ton CV** : tant qu'aucun profil n'existe, l'app ne connaît pas encore ton nom,
  donc elle ne peut pas le masquer (ton mail et ton téléphone, eux, sont masqués). Dès que le profil est rempli,
  le nom l'est aussi.
- **Copie exportée** : les PDF exportés dans Téléchargements sont en clair ; supprime-les une fois le mail envoyé.
- **Noms de fichiers et de dossiers** : non chiffrés (ex. `2026-10-16_entreprise_poste`, `mon_cv.pdf`). Évite ton
  nom dans le nom d'un document que tu ajoutes.
- **Fichiers ouverts dans le Finder** : un PDF chiffré ne s'ouvre plus par double-clic : on l'ouvre depuis l'app.
- **Clé dans le trousseau de session** : quelqu'un qui a ta session ouverte peut lancer l'assistant. Verrouille
  ton écran (et garde un mot de passe de session solide).
- **CSP avec `'unsafe-eval'`** : imposé par la compilation de l'interface dans le navigateur (voir M8).
- **Serveur de développement Flask** : suffisant pour un usage local à un seul utilisateur, pas pour Internet.

## 6. Procédures

**Créer une sauvegarde** : Réglages > Configuration > Sécurité de tes données > « Créer une sauvegarde chiffrée ».
Copie ensuite le fichier `sauvegardes/AAAA-MM-JJ_HHMM.sauvegarde` sur une clé USB ou un disque externe.

**Noter la clé de secours** : même écran, « Afficher ma clé de secours », puis « Copier la clé » vers un gestionnaire
de mots de passe (ou l'écrire sur papier). Ne jamais la ranger à côté de la sauvegarde.

**Restaurer sur un nouvel ordinateur** (avant le tout premier lancement de l'assistant sur cette machine) :

```bash
cd code
.venv/bin/python -c "from getpass import getpass; from app import securite; securite.installer_cle_de_secours(getpass('Clé de secours : '))"
.venv/bin/python -c "from app import securite; print(securite.restaurer_sauvegarde('../sauvegardes/AAAA-MM-JJ_HHMM.sauvegarde'), 'fichiers restaurés')"
```

**Sortir le dossier d'iCloud** : quitter l'assistant (fermer sa fenêtre de terminal), puis dans le Finder glisser
le dossier `logiciel_cv` du Bureau vers ton dossier personnel (par ex. `~/Projets/`). Relancer depuis le nouvel
emplacement (`Lancer/app_mac.command`).

## 7. Pistes d'amélioration

- Verrouiller l'assistant par un mot de passe ou Touch ID à l'ouverture (clé du trousseau avec contrôle d'accès).
- Effacer automatiquement les PDF exportés après l'envoi.
- Chiffrer aussi les noms de fichiers.
- Sauvegarde automatique chiffrée vers un disque externe, rotation des anciennes sauvegardes.
- Rotation de la clé maîtresse (re-chiffrer avec une nouvelle clé).
- Journal d'audit des actions sensibles (envoi de mails, affichage de la clé de secours).
- Analyse statique de sécurité dans l'intégration continue (`bandit`, `pip-audit`, recherche de secrets à chaque commit).
- Compiler l'interface à l'avance pour retirer `'unsafe-eval'` de la CSP.

## 8. Glossaire

- **AES-256** : algorithme de chiffrement symétrique standard (même clé pour chiffrer et déchiffrer), clé de 256 bits.
- **GCM / AEAD** : mode de chiffrement *authentifié* : il chiffre et calcule une empreinte (tag) qui détecte toute modification.
- **Nonce** : nombre utilisé une seule fois, rend chaque chiffrement unique.
- **HKDF** : fonction de dérivation de clés : produit plusieurs clés indépendantes à partir d'une clé maîtresse.
- **SQLCipher** : version de SQLite qui chiffre la base entière.
- **Trousseau (keychain)** : coffre-fort du système pour les mots de passe et clés, déverrouillé avec la session.
- **Moindre privilège** : ne donner que les droits strictement nécessaires (ici : à son seul compte).
- **CSRF** : une page malveillante fait exécuter une action à ton insu par un site où tu es « connecté ».
- **DNS rebinding** : un nom de domaine qui pointe soudain vers 127.0.0.1 pour atteindre un serveur local.
- **Pseudonymisation** : remplacer ce qui identifie une personne par des repères, réversibles seulement chez soi.
- **Clickjacking** : une page affiche ton interface dans un cadre invisible pour te faire cliquer à ton insu.
- **CSP** : politique qui dit au navigateur d'où une page a le droit de charger scripts, styles, connexions.
- **SRI** : empreinte qui garantit qu'un script téléchargé n'a pas été modifié.
- **Path traversal** : chemin `../` qui fait écrire ou lire en dehors du dossier prévu.
- **Défense en profondeur** : plusieurs protections indépendantes empilées.
- **DIC / CIA** : Disponibilité, Intégrité, Confidentialité.
