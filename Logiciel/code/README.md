# Assistant de candidature : documentation technique

Mode d'emploi pour l'utilisateur : `../LISEZ-MOI.md`. Règles du projet : `CLAUDE.md`.

## Architecture

```
assistant-candidature/
├── Lancer/               app_mac.command · app_windows.bat · app_linux.sh · partager_mac.command
└── Logiciel/             tout le reste :
├── mes_documents/        PRIVÉ, hors git : ce que l'utilisateur donne, rangé par type
│   ├── cv/ diplomes/ projets/ objectifs/ autres/
│   └── .profil/          (caché) profil.yaml = source de vérité, resume_court.md
├── mes_projets/         PRIVÉ, hors git (sauf LISEZ-MOI et exemple) : un fichier chiffré par projet
├── modeles_cv_lettre/    gabarits HTML du CV et de la lettre (neutre, bandeau, épuré) + polices
├── mes_cv/               PRIVÉ, hors git : ce que le logiciel produit
│   ├── candidatures/<date>_<entreprise>_<poste>/            cv.pdf · cv_ats.pdf · lettre.pdf · mail.txt
│   │   └── .travail/     (caché) offre.txt, infos.yaml, extraits_profil.yaml, contenu.yaml, lettre.md, fiche.md,
│   │                     entretien.json (fiche pour préparer l'entretien)
│   └── candidatures_spontanees/<…>/                         même rangement
├── code/
│   ├── app/              la logique Python ; serveur.py sert l'interface et l'API locale
│   ├── interface/        index.html + api.js (Claude Design) + support.js ; contrat : API_attendue_par_l_interface.md
│   ├── modeles/          profil vierge copié au premier lancement
│   ├── donnees/          PRIVÉ, hors git : base des offres (chiffrée, SQLCipher), paramètres, réglages, consommation
│   ├── .venv/            environnement Python, créé par les lanceurs
│   └── requirements.txt
├── tests/                tests automatiques (pytest) : règle n°1, envoi, sources… ; réglés par pytest.ini
├── sauvegardes/          PRIVÉ, hors git et hors partage : sauvegardes chiffrées (.sauvegarde, AES-256-GCM)
├── SECURITE.md           protection des données : menaces, mesures, limites, procédures
└── LISEZ-MOI.md
```

## Commandes (depuis code/)

```bash
.venv/bin/python -m app                    # serveur + navigateur sur http://127.0.0.1:8000
.venv/bin/python -m app --sans-navigateur  # serveur seul
```

Les tests se lancent depuis le dossier principal (`logiciel_cv/`) : `code/.venv/bin/python -m pytest`.
Ils n'appellent jamais Claude, n'envoient aucun mail et ne font aucune requête internet.

## Donner l'application à quelqu'un

1. Double-cliquer sur **Lancer/partager_mac.command** : un fichier `assistant-candidature.zip` apparaît
   sur le Bureau. Il ne contient **ni ton profil, ni tes candidatures, ni ta clé, ni tes données**.
2. La personne le décompresse où elle veut, puis double-clique sur **Lancer/app_mac.command**,
   **Lancer/app_windows.bat** ou **Lancer/app_linux.sh**. Il lui faut Python 3.10+ et, pour le CV mis en forme,
   Chrome, Chromium, Edge ou Brave.
3. Au premier lancement, un profil modèle est créé dans `mes_documents/.profil/profil.yaml` : elle y met ses informations
   (ville, formations, expériences, orientations et leurs mots-clés…). Tout le reste en découle.
4. Pour la recherche, elle crée ses propres clés gratuites et les colle dans Réglages > Configuration (« Sources
   d'offres ») : elles sont vérifiées puis rangées dans le trousseau du système (jamais dans un fichier). Sans Claude Code installé, l'IA passe d'elle-même
   en mode copier-coller.

## Interface et API

L'interface (`interface/index.html`, conçue avec Claude Design) ne contient aucune logique : chaque bouton appelle
une route de `app/serveur.py`, décrite dans `interface/API_attendue_par_l_interface.md` (le contrat qui fait foi).
Le serveur n'écoute que l'ordinateur local (127.0.0.1), refuse les requêtes venant d'autres sites (origine, hôte,
en-têtes de sécurité : voir `SECURITE.md`), et n'envoie un mail qu'après ton « Oui » (`app/envoi.py`, candidatures spontanées prêtes seulement).
