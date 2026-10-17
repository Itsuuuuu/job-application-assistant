# Assistant de candidature (local)

Les règles du projet sont dans `CLAUDE.md`.

## Où sont les fichiers

```
logiciel_cv/
├── app/            Le code Python : toute la logique (profil, offres, CV, lettre). Aucune interface ici.
├── interface/      L'interface graphique (conçue avec Claude Design). Elle appelle les fonctions de app/.
├── tests/          Les tests automatiques (pytest), dont ceux de la règle n°1 : rien d'inventé.
├── donnees/        PRIVÉ, hors git. Paramètres de la dernière recherche (recherche.yaml) et mémoire des offres (offres.db).
├── profil/         PRIVÉ, hors git. Mes données : profil.yaml (source de vérité) et resume_court.md.
└── candidatures/   PRIVÉ, hors git. Un dossier par offre gardée (et spontanees/ : un dossier par entreprise gardée) :
    └── <date>_<entreprise>_<poste>/
        ├── offre.txt              l'offre telle que collée
        ├── infos.yaml             entreprise, poste, disponibilité, date
        ├── extraits_profil.yaml   seulement les parties du profil utiles pour cette offre (choisies par le code)
        ├── contenu.yaml           les choix de Claude : éléments du profil à mettre, lettre, écarts
        ├── cv.pdf  cv_ats.pdf     générés par le code à partir de profil.yaml
        ├── lettre.md              modifiable ; lettre.pdf est refaite depuis lettre.md à chaque génération
        ├── fiche.md               entreprise, poste, lien, contact, missions, écarts avec mon profil
        └── mail.txt               brouillon modifiable (À, Objet, Pièces jointes, texte) : rien n'est envoyé
```

## Interface graphique

```bash
.venv/bin/python -m app serveur        # ouvre http://127.0.0.1:8000 dans le navigateur
```

L'interface (`interface/index.html` + `interface/api.js`, conçue avec Claude Design) appelle le serveur local
`app/serveur.py`. Les routes sont décrites dans `interface/API_attendue_par_l_interface.md`.
Le serveur n'écoute que ce Mac (127.0.0.1), refuse les requêtes venant d'autres sites, et n'envoie jamais rien.

## Installation et commandes

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.exemple .env                            # puis coller la clé La Bonne Alternance dans .env
.venv/bin/python -m pytest                      # les tests
.venv/bin/python -m app recherche --contrat alternance --disponibilite "dès janvier 2027" --ville "Le Havre" --rayon 50
.venv/bin/python -m app preparer offre.txt --entreprise Safran --poste "Stage développeur full stack" --lien "https://..."
.venv/bin/python -m app spontanee siret:<SIRET>   # candidature spontanée
.venv/bin/python -m app generer candidatures/<dossier>
```

Entre les deux commandes (Mode A) : dire à Claude Code la phrase affichée. Il suit `app/consigne_redaction.md`.

## Ce que l'interface devra appeler (fonctions de `app/dossier.py`)

| Bouton | Fonction dans `app/` | Effet |
|---|---|---|
| Lancer la recherche (formulaire : contrats, **disponibilité** obligatoire, ville, rayon, mots-clés, ancienneté max) | `lancer_recherche(ParametresRecherche(...))` dans `app/recherche.py` | cherche (API officielles), pré-filtre, mémorise ; renvoie un bilan : vues, déjà connues, écartées avec raison, nouvelles, erreurs |
| Liste « Candidatures spontanées » (catégorie à part) | `Memoire().entreprises("a_trier")` | entreprises qui recrutent des alternants sans offre publiée, de la plus proche à la plus lointaine ; pas de jugement Claude |
| Préparer une candidature spontanée | `preparer_candidature_spontanee(id_entreprise)` | crée `candidatures/spontanees/<date>_<entreprise>_.../` ; la suite (consigne, génération) est identique |
| Juger les nouvelles offres (Mode A) | `juger_offres()` dans `app/claude.py` | écrit `donnees/lot_a_juger.md` (profil court + offres compactes) et renvoie la phrase à dire à Claude Code |
| Importer le jugement | `importer_jugement()` dans `app/jugement.py` | lit `donnees/jugement.json`, applique le seuil, vérifie (API) que les retenues sont encore ouvertes |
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
