# Assistant de candidature (local)

Les règles du projet sont dans `CLAUDE.md`.

## Où sont les fichiers

```
logiciel_cv/
├── Lancer l'assistant.command   Double-clic : ouvre l'assistant (Mac). Version Windows : .bat
├── Préparer une copie à partager.command   Crée un .zip sans tes données personnelles
├── candidatures/                PRIVÉ, hors git. Ce que tu récupères pour postuler :
│   ├── offres/                  une candidature par offre gardée
│   │   └── <date>_<entreprise>_<poste>/
│   │       ├── cv.pdf  cv_ats.pdf  lettre.pdf  mail.txt     les documents à envoyer, rien d'autre
│   │       └── .travail/        (caché) offre, choix de Claude, fiche, lettre modifiable…
│   └── spontanees/              une candidature spontanée par entreprise gardée (même rangement)
├── profil/                      PRIVÉ, hors git. profil.yaml (source de vérité), resume_court.md, documents/.
├── code/                        Tout le logiciel :
│   ├── app/                     la logique Python (aucune interface ici)
│   ├── interface/               l'interface (Claude Design), servie par app/serveur.py
│   ├── tests/                   les tests automatiques, dont ceux de la règle n°1
│   ├── modeles/                 profil vierge copié au premier lancement chez un nouvel utilisateur
│   ├── donnees/                 PRIVÉ, hors git : base des offres, paramètres, consommation
│   ├── .env                     PRIVÉ, hors git : clé La Bonne Alternance
│   └── requirements.txt
├── CLAUDE.md  README.md
└── .venv/                       (caché) Python et ses bibliothèques
```

Dans `.travail/` : `offre.txt`, `infos.yaml`, `extraits_profil.yaml`, `contenu.yaml` (choix de Claude),
`lettre.md` (la lettre modifiable, d'où est refaite `lettre.pdf`) et `fiche.md`.

## Donner l'application à quelqu'un

1. Double-cliquer sur **Préparer une copie à partager.command** : un fichier `assistant-candidature.zip` apparaît
   sur le Bureau. Il ne contient **ni ton profil, ni tes candidatures, ni ta clé, ni tes données**.
2. La personne le décompresse où elle veut, puis double-clique sur **Lancer l'assistant.command** (Mac)
   ou **Lancer l'assistant (Windows).bat** (Windows). Il lui faut Python 3.10+ et, pour le CV mis en forme,
   Chrome, Chromium, Edge ou Brave.
3. Au premier lancement, un profil modèle est créé dans `profil/profil.yaml` : elle y met ses informations
   (ville, formations, expériences, orientations et leurs mots-clés…). Tout le reste en découle.
4. Pour la recherche, elle crée sa propre clé gratuite sur https://api.apprentissage.beta.gouv.fr et la colle
   dans `code/.env`. Sans Claude Code installé, l'IA passe d'elle-même en mode copier-coller.

## Interface graphique

Double-cliquer sur **Lancer l'assistant.command**, ou :

```bash
cd code && ../.venv/bin/python -m app serveur      # ouvre http://127.0.0.1:8000
```

L'interface (`code/interface/index.html` + `api.js`, conçue avec Claude Design) appelle le serveur local
`code/app/serveur.py`. Les routes sont décrites dans `code/interface/API_attendue_par_l_interface.md`.
Le serveur n'écoute que ce Mac (127.0.0.1), refuse les requêtes venant d'autres sites, et n'envoie jamais rien.

## Installation et commandes (depuis le dossier code/)

```bash
python3 -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt
cp .env.exemple .env                            # puis coller la clé La Bonne Alternance dans .env
../.venv/bin/python -m pytest                   # les tests
../.venv/bin/python -m app recherche --contrat alternance --disponibilite "dès janvier 2027" --ville "Le Havre" --rayon 50
../.venv/bin/python -m app preparer offre.txt --entreprise Safran --poste "Stage développeur full stack" --lien "https://..."
../.venv/bin/python -m app spontanee siret:<SIRET>   # candidature spontanée
../.venv/bin/python -m app generer ../candidatures/offres/<dossier>
```

Entre les deux commandes (Mode A) : dire à Claude Code la phrase affichée. Il suit `code/app/consigne_redaction.md`.

## Ce que l'interface devra appeler (fonctions de `app/dossier.py`)

| Bouton | Fonction dans `app/` | Effet |
|---|---|---|
| Lancer la recherche (formulaire : contrats, **disponibilité** obligatoire, ville, rayon, mots-clés, ancienneté max) | `lancer_recherche(ParametresRecherche(...))` dans `app/recherche.py` | cherche (API officielles), pré-filtre, mémorise ; renvoie un bilan : vues, déjà connues, écartées avec raison, nouvelles, erreurs |
| Liste « Candidatures spontanées » (catégorie à part) | `Memoire().entreprises("a_trier")` | entreprises qui recrutent des alternants sans offre publiée, de la plus proche à la plus lointaine ; pas de jugement Claude |
| Préparer une candidature spontanée | `preparer_candidature_spontanee(id_entreprise)` | crée `candidatures/spontanees/<date>_<entreprise>_.../` ; la suite (consigne, génération) est identique |
| Juger les nouvelles offres (Mode A) | `juger_offres()` dans `app/claude.py` | écrit `code/donnees/lot_a_juger.md` (profil court + offres compactes) et renvoie la phrase à dire à Claude Code |
| Importer le jugement | `importer_jugement()` dans `app/jugement.py` | lit `code/donnees/jugement.json`, applique le seuil, vérifie (API) que les retenues sont encore ouvertes |
| Écran Tri : offres | `a_trier()` dans `app/tri.py` | fiches : titre, entreprise, ville, distance, 3 lignes, score, raison, lien |
| Écran Tri : candidatures spontanées | `entreprises_a_trier()` | liste à part, par distance |
| Garder / Rejeter / Peut-être (G / R / P) | `decider(id, "garder" \| "rejeter" \| "peut_etre")` | « garder » crée le dossier (plafond par jour) |
| Annuler le dernier choix | `annuler()` | rétablit le statut ; retire le dossier s'il n'était pas encore rédigé |
| « Traite mes offres gardées » | `consigne_dossiers_en_attente()` dans `app/validation.py` | phrase à dire à Claude Code, avec la liste des dossiers |
| Écran Validation : liste | `lister_dossiers()` | dossiers avec statut (attente_claude, a_generer, a_relire, modifie, valide, envoye, supprime) et écarts |
| Valider / Marquer envoyé / Supprimer | `marquer(dossier, "valide" \| "envoye" \| "supprime" \| "a_relire")` | simple statut : aucun fichier effacé, rien envoyé |
| Réglages | `charger_reglages()` / `enregistrer_reglages()` dans `app/reglages.py` | seuil (6), offres jugées par jour (50), dossiers par jour (5) |
| Bilan de l'entonnoir | `Memoire().bilan()` | totaux : jugées, retenues, écartées, gardées, dossiers créés, générés |
| Liste « écartées » | `Memoire().offres("ecartee_prefiltre")` dans `app/memoire.py` | chaque offre écartée avec sa raison en une ligne |
| Journal des recherches | `Memoire().executions()` | compteurs de chaque recherche |
| Préparer le dossier (champs : offre, entreprise, poste, lien facultatif) | `preparer_dossier(texte_offre, entreprise, poste, lien)` | crée le dossier, `offre.txt`, `infos.yaml` et `extraits_profil.yaml`, avec la disponibilité de la dernière recherche (sans recherche : `[À COMPLÉTER]` dans la lettre) |
| Copier la consigne pour Claude Code | `consigne_claude(dossier)` | renvoie la phrase à dire à Claude Code (Mode A) |
| (indicateur) | `contenu_pret(dossier)` | vrai quand Claude a écrit `contenu.yaml` |
| Générer le dossier | `generer_documents(dossier)` | crée `cv.pdf`, `cv_ats.pdf`, `lettre.md`, `lettre.pdf`, `fiche.md`, `mail.txt` et renvoie les avertissements (écarts compris) |
| Enregistrer la lettre | `enregistrer_lettre(dossier, texte)` | sauvegarde la lettre modifiée (relancer la génération pour mettre à jour `lettre.pdf`) |
| Enregistrer le mail | `enregistrer_mail(dossier, texte)` | sauvegarde le mail modifié |
| Copier le mail | `lire_mail(dossier)` | renvoie (destinataire, objet, texte) |
| Ouvrir dans la messagerie | `lien_mailto(dossier)` | lien `mailto:` pré-rempli ; les PDF sont à joindre à la main |

Aucun bouton n'envoie quoi que ce soit : j'envoie moi-même.
