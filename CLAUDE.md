# Projet : assistant de candidature (local)

## Objectif
Logiciel Python local qui cherche des offres (stage / alternance / CDI) autour d'un lieu,
juge leur pertinence, me laisse les trier rapidement, puis prépare pour chaque offre gardée un dossier complet.
**Je garde toujours le dernier mot. Rien n'est jamais envoyé automatiquement.**

## Contraintes de coût (priorité n°1)
- **Aucune clé API payante.** Tout passe par mon abonnement Claude Pro.
- **Objectif : consommer le minimum de tokens pour une recherche pertinente.**
- Principe d'entonnoir : chaque étape coûte plus cher que la précédente, donc on élimine le plus tôt possible,
  avec le moyen le moins cher.
- Ne jamais utiliser Claude pour une tâche faisable avec du code simple.
- Ne jamais re-juger une offre déjà jugée.

## Règles non négociables
1. **Ne jamais inventer** : chaque ligne du CV ou de la lettre doit venir de mes fichiers dans `profil/`.
   Si une compétence demandée manque, la signaler dans `fiche.md` (section "Écarts"), ne pas l'ajouter.
2. **Aucun envoi automatique** : le mail est créé comme brouillon ou fichier `mail.txt`. J'envoie moi-même.
3. **Aucun secret dans le code ni dans git.** Ajouter `.env`, `profil/` et `candidatures/` au `.gitignore`.
4. **Pas de scraping de LinkedIn/Indeed.** Utiliser des API officielles. Les offres trouvées ailleurs
   peuvent être ajoutées à la main (coller le texte ou l'URL).
5. Une offre écartée par Claude reste consultable dans une liste "écartées" avec la raison en une ligne (pas d'exclusion silencieuse).

## Flux en entonnoir (du moins cher au plus cher)

### Niveau 0 : code seul, 0 token
1. `recherche` : API officielles -> offres brutes (paramètres : contrat, mots-clés/secteur, ville, rayon en km).
2. `nettoyage` : retirer le HTML, normaliser, **tronquer la description à ~600 caractères** pour le jugement.
3. `pré-filtre évident` : mauvais contrat, hors rayon, offre trop ancienne, doublons (même entreprise + même intitulé).
4. `mémoire` (SQLite) : ignorer toute offre déjà vue (identifiant ou empreinte du texte). Rien n'est jugé deux fois.

### Niveau 1 : jugement en lot par Claude, peu de tokens
5. Envoyer **toutes les nouvelles offres d'un coup** (pas une par une) avec :
   - un **résumé court de mon profil** (`profil/resume_court.md`, ~15 lignes : niveau, domaine, compétences clés, contraintes),
   - la liste des offres tronquées.
6. Demander une sortie **courte et structurée** (JSON) : pour chaque offre, `id`, `score` (0 à 10), `raison` (une ligne max),
   `niveau_requis` (junior / confirmé / senior). Pas de texte autour.
7. Préférer un **modèle léger** pour ce jugement (Haiku ou Sonnet) ; réserver le modèle le plus puissant à la rédaction si nécessaire.
8. Garder les offres au-dessus d'un seuil réglable. Les autres vont en "écartées" avec leur raison.

### Niveau 2 : lecture complète, seulement pour les offres retenues
9. Récupérer la **page complète** uniquement des offres retenues au niveau 1, pour vérifier : offre encore ouverte,
   missions, adresse mail ou formulaire de candidature.

### Niveau humain : mon tri
10. `tri` : fiche courte par offre (titre, entreprise, lieu, distance, 3 lignes, score, raison, lien).
    Je réponds : garder / rejeter / peut-être. Sauvegardé dans SQLite.

### Niveau 3 : rédaction, seulement pour les offres gardées
11. Pour chaque offre gardée, dans `candidatures/<date>_<entreprise>_<poste>/` :
    - `cv.pdf` (humain) et `cv_ats.pdf` (une colonne, sans images ni tableaux, intitulés standards, mots-clés de l'offre)
    - `lettre.md`, `fiche.md` (entreprise, poste, missions, écarts avec mon profil, lien), `mail.txt`
    - **N'envoyer à Claude que les parties du profil pertinentes** pour l'offre, pas tout le profil.
    - Réutiliser les textes déjà validés (paragraphes de lettre, descriptions de projets) comme base plutôt que repartir de zéro.
12. `validation` : interface où je relis, modifie, supprime ou marque "envoyé". Notification quand des dossiers sont prêts.

## Règles d'économie de tokens (à respecter dans tout le code)
- Descriptions tronquées et nettoyées avant tout envoi à Claude.
- Un seul appel pour un lot d'offres, jamais un appel par offre pour le jugement.
- Sorties demandées en JSON court, avec limite de longueur dans la consigne.
- Profil résumé pour le jugement, extraits ciblés pour la rédaction.
- Cache : jamais deux fois la même offre, jamais deux fois le même texte.
- Plafond configurable : nombre max d'offres jugées par jour et de dossiers rédigés par jour.
- Journaliser pour chaque exécution : nombre d'offres vues / jugées / retenues / rédigées, pour mesurer ce que ça coûte réellement.

## Architecture : l'appel à Claude doit être interchangeable
Isoler les appels à Claude derrière **deux fonctions** : `juger_offres(offres, resume_profil) -> scores` et
`rediger_dossier(offre, extraits_profil) -> fichiers`. Deux modes sans toucher au reste :
- **Mode A (par défaut, au début)** : semi-automatique. Le programme prépare les fichiers d'entrée ;
  je lance Claude Code dans le projet et je dis "juge les nouvelles offres" puis "traite mes offres gardées".
  Utilise mon usage interactif Pro.
- **Mode B (plus tard, à tester)** : le programme appelle `claude -p` chaque matin.
  Attention : depuis le 15 juin 2026, `claude -p` et l'Agent SDK sur abonnement puisent dans un **crédit mensuel Agent SDK
  séparé**. Sa taille pour Pro et le comportement en cas de dépassement sont **à vérifier** avant d'activer ce mode.
  Prévoir : plafonds par jour, journalisation, arrêt propre si la limite est atteinte.

## Données
- `profil/` : sources de vérité en YAML ou JSON (expériences, formations, compétences, projets, infos perso)
  + `resume_court.md` pour le jugement. Le PDF n'est qu'une sortie, jamais une source.
- Import possible : export de données LinkedIn (archive téléchargée à la main), API publique GitHub (projets).

## Sources d'offres (à vérifier dans la doc officielle avant d'implémenter : conditions, quotas, inscription gratuite)
- API France Travail (offres d'emploi)
- API La Bonne Alternance (alternance)
- Pages carrières d'entreprises ciblées, uniquement si autorisé par leurs conditions

## Stack proposée
Python 3.11+, `pydantic` (validation du profil et des sorties JSON), SQLite, `requests`, génération PDF (WeasyPrint ou ReportLab),
interface locale simple (Streamlit ou Flask), notification système (ex. `plyer`) ou mail à moi-même.
Planification via cron / Planificateur de tâches : l'ordinateur doit être allumé.

## Méthode de travail
Procéder par étapes, chacune utilisable seule :
1. Schéma du profil + `resume_court.md`
2. Une offre collée à la main -> CV + lettre (Mode A)
3. Mail + fiche entreprise
4. Recherche via API + niveau 0 (nettoyage, pré-filtre, mémoire)
5. Jugement en lot (niveau 1) + tri + interface de validation
6. Planification + notification (puis test du Mode B)
Avant chaque étape : annoncer le plan et ce qui sera testé. Écrire des tests pour la règle n°1
(le CV généré ne contient aucun fait absent du profil), pour le nettoyage/pré-filtre et pour le cache.
Niveau de l'utilisateur : débutant en code. Expliquer brièvement chaque choix technique.
