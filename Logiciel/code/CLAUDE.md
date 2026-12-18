# Projet : assistant de candidature (local)

## Objectif
Logiciel Python local qui cherche des offres (stage / alternance / CDI) autour d'un lieu,
juge leur pertinence, me laisse les trier rapidement, puis prépare pour chaque offre gardée un dossier complet.
**Je garde toujours le dernier mot. Rien n'est envoyé sans mon clic.**

## Contraintes de coût (priorité n°1)
- **Aucune clé API payante.** Tout passe par mon abonnement Claude Pro.
- **Objectif : consommer le minimum de tokens pour une recherche pertinente.**
- Principe d'entonnoir : chaque étape coûte plus cher que la précédente, donc on élimine le plus tôt possible,
  avec le moyen le moins cher.
- Ne jamais utiliser Claude pour une tâche faisable avec du code simple.
- Ne jamais re-juger une offre déjà jugée.

## Règles non négociables
1. **Ne jamais inventer** : chaque ligne du CV ou de la lettre doit venir de mon profil (`mes_documents/.profil/profil.yaml`).
   Si une compétence demandée manque, la signaler dans `fiche.md` (section "Écarts"), ne pas l'ajouter.
   Exception voulue (2026-12-16) : une exigence obligatoire ou centrale de l'offre (2 au plus, `contenu.a_apprendre`)
   peut être citée dans la lettre comme « pas encore pratiquée, je vais m'y former » ; le code te le signale et
   l'ajoute à la fiche.
2. **Rien n'est envoyé sans mon clic** (règle changée le 2026-10-17, à ma demande) : le mail est préparé dans `mail.txt`.
   - **Candidatures à une offre** : j'envoie moi-même depuis ma messagerie (lien `mailto:`).
   - **Candidatures spontanées seulement** : un bouton liste celles qui sont prêtes (rédigées, avec une adresse et leurs
     PDF) et me demande **Oui / Non** ; mon « Oui » les envoie d'un coup depuis ma boîte (mot de passe d'application dans
     le trousseau du système), avec une pause entre deux mails et un plafond par jour. Seul `code/app/envoi.py` envoie.
     Pièces jointes (`dossier.pieces_jointes`, demande du 2026-12-16) : le CV puis la lettre dans un seul PDF, et le CV
     ATS à part ; les mêmes fichiers que le bouton « CV + lettre en un PDF ».
3. **Aucun secret dans le code ni dans git.** Clés d'API et mots de passe : trousseau du système (`keyring`), jamais
   dans un fichier. `mes_documents/`, `mes_cv/`, `code/donnees/`, `sauvegardes/` et `.env` sont dans le `.gitignore`.
   Tout fichier personnel est chiffré (AES-256) : profil, base, `mes_cv/` (PDF compris), `mes_documents/`, aperçus,
   lot à juger. On les lit et écrit avec `securite.lire_texte` / `ecrire_texte` / `lire_octets` / `ecrire_octets`
   (PDF : `securite.sortie_chiffree`), jamais `read_text` / `write_text`. Tout appel à l'IA passe par
   `ia.lancer_claude`, qui masque l'identité (`app/masque.py`). Détails : `SECURITE.md`.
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
   - un **résumé court de mon profil** (`mes_documents/.profil/resume_court.md`, ~15 lignes : niveau, domaine, compétences clés, contraintes),
   - la liste des offres tronquées.
6. Demander une sortie **courte et structurée** (JSON) : pour chaque offre, `id`, `score` (note sur 20, demi-points permis), `raison` (une ligne max),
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
11. Pour chaque offre gardée, dans `mes_cv/candidatures/<date>_<entreprise>_<poste>/` (ou `mes_cv/candidatures_spontanees/`) :
    seuls les documents à envoyer sont visibles, le reste est dans le sous-dossier caché `.travail/`.
    - `cv.pdf` (humain) et `cv_ats.pdf` (une colonne, sans images ni tableaux, intitulés standards, mots-clés de l'offre)
    - `lettre.md`, `fiche.md` (entreprise, poste, missions, écarts avec mon profil, lien), `mail.txt`
    - **N'envoyer à Claude que les parties du profil pertinentes** pour l'offre, pas tout le profil.
    - Réutiliser les textes déjà validés (paragraphes de lettre, descriptions de projets) comme base plutôt que repartir de zéro.
12. `validation` : interface où je relis, modifie, supprime ou marque "envoyé" ; bouton Oui / Non pour envoyer d'un coup
    les candidatures spontanées prêtes. Notification quand des dossiers sont prêts.

## Règles d'économie de tokens (à respecter dans tout le code)
- Descriptions tronquées et nettoyées avant tout envoi à Claude.
- Un seul appel pour un lot d'offres, jamais un appel par offre pour le jugement.
- Sorties demandées en JSON court, avec limite de longueur dans la consigne.
- Profil résumé pour le jugement, extraits ciblés pour la rédaction.
- Cache : jamais deux fois la même offre, jamais deux fois le même texte.
- Plafond configurable : nombre max d'offres jugées par jour et de dossiers rédigés par jour.
- Journaliser pour chaque exécution : nombre d'offres vues / jugées / retenues / rédigées, pour mesurer ce que ça coûte réellement.

## Architecture : l'appel à l'IA est interchangeable
Tout passe par `code/app/ia.py` (`lancer_claude`, configuration de l'IA) ; le jugement est dans `code/app/jugement.py`,
la rédaction dans `code/app/redaction.py`. Deux modes, choisis dans les Réglages, sans toucher au reste :
- **Automatique (par défaut si Claude Code est installé)** : le programme lance lui-même `claude -p`, sans aucun outil
  (texte en entrée, texte en sortie), avec une instruction système courte (≈ 400 tokens de base, mesuré).
  Sur Pro, `claude -p` puise dans les **mêmes limites d'abonnement** que l'usage interactif : le crédit Agent SDK séparé
  annoncé pour le 15 juin 2026 a été mis en pause (page d'aide Claude, mise à jour du 7 octobre 2026).
  Plafonds par jour, journalisation, arrêt propre si la limite est atteinte, % réel de l'abonnement affiché.
- **Copier-coller (Mode A)** : le programme prépare les fichiers ; je donne la consigne à Claude Code (ou à une autre IA).

## Données
- `mes_documents/.profil/` : source de vérité en YAML (expériences, formations, compétences, projets, infos perso)
  + `resume_court.md` pour le jugement. Le PDF n'est qu'une sortie, jamais une source.
- `mes_documents/` (cv/, diplomes/, projets/, objectifs/, autres/) : documents donnés par l'utilisateur.
- `mes_projets/` : **base de tous les projets**, un YAML chiffré par projet (`code/app/projets.py`), seule source des
  projets (le formulaire « Mon profil » y lit et écrit ; ceux de l'ancien profil.yaml y sont déplacés au lancement).
  Pour une offre, le code garde les 6 projets qui partagent le plus de mots avec elle (technos ×2, 0 token) ;
  l'IA en choisit 2 à 4.
- `modeles_cv_lettre/` : gabarits HTML du CV (`cv_neutre.html`, `cv.html` bandeau/épuré) et de la lettre
  (`lettre.html`), avec les polices. Aucune donnée personnelle, partagé avec l'application.
- **CV modèle** (`cv.html`, reproduit `CV_Alternance_Cybersecurite` de l'utilisateur). D'une entreprise à l'autre, seuls
  changent : les couleurs, le titre visé, les compétences et les projets majeurs, et le nom de l'entreprise dans le
  texte du profil. **Ce texte est fixe** (`cv_modele.paragraphe_profil`) : l'IA n'y ajoute rien (il devenait trop long) ;
  modifiable dans l'onglet CV. La colonne de gauche est fixe. L'IA choisit compétences (`competences_choisies`, mot pour
  mot dans le profil), projets et titre court (`titre_cv`, mots de l'offre seulement).
- **Signes du clavier dans tout document envoyé** (CV, CV ATS, lettre, mail, objet ; demande de l'utilisateur) : tiret court
  « - », jamais de tiret long (— –, il trahit une IA), et apostrophe simple « ' » (l'été, d'outre, m'en), jamais la courbe (’).
  Une seule fonction, `cv.typographie` ; dans les PDF, ces deux signes sont dessinés par Questrial (dans Glacial, « - » est
  presque aussi large qu'un tiret long et « ' » penche à l'envers en italique).
- Couleurs du CV et de la lettre (`code/app/charte.py`, 0 token) : tes couleurs > **logo officiel** (Wikidata + Commons,
  sans clé : même SIREN, ou même nom exact) > couleur que l'IA connaît avec certitude > site officiel (parfois bruité)
  > celles du modèle. Vraie couleur de marque, assombrie seulement si le blanc serait illisible (contrastes WCAG).
- Onglet « Entretien » (`code/app/entretien.py`) : annuaire officiel des entreprises (API Recherche d'entreprises,
  gratuite, 0 token) puis, sur clic seulement, recherche web de l'IA (≈ 30 000 tokens) avec une source par chiffre
  et par actualité, plus deux paragraphes : ce que l'entreprise apporte au candidat, ce qu'il lui apporte (profil
  seulement). Fiche chiffrée dans `.travail/entretien.json`.
- Offre ajoutée à la main (bouton « Ajouter une offre » ou glisser-déposer d'un fichier / lien sur « Mes candidatures ») :
  `lecture.identifier` lit l'entreprise et le poste écrits dans l'offre (lignes « Entreprise : … », JSON-LD
  « JobPosting » de la page, « … chez X » dans le titre ; 0 token), sinon « À identifier » et l'IA les trouve en rédigeant.
  « Avoir l'avis de Claude » (`tri.offre_donnee`, route `/api/offre-avis`) : l'offre entre en « à juger » (source
  `manuelle`, sans pré-filtre), passe par le jugement en lot habituel puis par le tri ; jamais jugée deux fois.
- Suivi : toute candidature aux documents prêts affiche « 🔔 Envoyée ? » ; « Oui » l'ajoute au tableau
  (date, état, résultat : pas de réponse / acceptée / refusée).
- Imports : archive LinkedIn et GitHub (voir « Imports » ci-dessous).
- Motivations : `recherche.angles[].motivations`, écrites par l'utilisateur, seule source des motivations d'une lettre ;
  envoyées à l'IA pour les orientations de l'offre seulement. Le code signale toute motivation de la lettre qui ne
  reprend pas les siennes (`dossier.motivation_inventee`).
- Rédaction en effort réduit (`redaction.EFFORT_REDACTION`, `claude -p --effort low`) : 10 483 tokens contre 23 391 sur la
  même offre (2026-11-25). Projets « (en cours) » envoyés sans leurs faits (`cv_seulement`) : cette règle ne dépend
  pas de l'obéissance de l'IA.
- Candidature spontanée : les contrats de `recherche.types_contrat`, dans leur ordre (aujourd'hui alternance en priorité,
  sinon stage ; jamais CDI) : titre du CV, une phrase du paragraphe « Profil » (« … ou à défaut d'un stage »), expliqué
  dans la conclusion de la lettre. Le mail, lui, assume l'alternance seule (règle n° 9 de l'utilisateur). Le code
  signale un oubli (`dossier.contrat_oublie`).
- Mail (règles de l'utilisateur du 2026-12-16, n° 9) : 90 à 130 mots, 3 paragraphes (école, diplôme, poste ou domaine,
  début, rythme ; une ou deux preuves et une phrase propre à l'entreprise ; pièces jointes et demande d'échange).
  L'objet (`dossier.objet_mail`) et la signature avec téléphone et adresse (`dossier.signer_mail`) sont écrits par
  le code, jamais par l'IA. Contrôles : longueur, tirets, poste, début, rythme, pièces jointes annoncées, et ni
  « à défaut », ni « ou un stage », ni « métiers du numérique ».
- Façon d'écrire : `style` du profil (tirée de textes écrits par l'utilisateur), envoyée à l'IA pour le ton seulement ;
  les textes d'origine ne sont jamais envoyés (ils peuvent contenir des choses à ne pas dire à un recruteur).
- Style de rédaction : section « Style » de `code/app/consigne_redaction.md`, règles de l'utilisateur du 2026-12-16 :
  corps de 220 à 250 mots (jamais plus de 270), 4 ou 5 paragraphes courts, accroche concrète (poste, école, diplôme,
  lien avec l'offre ; jamais d'anecdote d'enfance), 1 ou 2 preuves, manque assumé et retourné, aucun outil d'IA nommé
  (sauf le sujet quand l'offre en parle), centre d'intérêt jamais présenté comme un tremplin, anglais seulement si
  l'offre le demande (jamais « VO » ou séries comme source), presque aucun tiret court, ni liste ni gras.
  Les faits personnels restent dans le profil, jamais dans la consigne (elle est dans git).
  Contrôles du code (`dossier.controler_lettre`, plus `verifier_lettre`) ; en mode automatique, une seule correction
  courte (la lettre et ses problèmes, `redaction.corriger_lettre`) avant le PDF, gardée seulement si elle est meilleure ;
  ce qui reste est signalé dans « À relire », jamais livré en silence.
- Couverture de l'offre (décision de l'utilisateur du 2026-12-18, `app/couverture.py`, 0 token) : dans le même appel de
  rédaction, l'IA rend `couverture` (chaque point de l'offre, statut fait / en cours / pas encore d'après les extraits,
  preuve, central ou non) et `mentions` (ce que l'offre exige d'écrire). Le code vérifie : statut sans preuve dans le
  profil, « fait » alors qu'en apprentissage, « pas encore » présenté comme acquis, point central absent de la lettre,
  techno du profil absente du CV, mention à compléter, niveau (« Bac+N » ou diplôme « obtenu » absents du profil),
  contrat de l'offre (`dossier.contrat_de_l_offre` : ni spontanée, ni « en priorité », ni « à défaut »). Bilan dans
  `fiche.md` (« Couverture de l'offre »), problèmes dans « À relire ». Les mentions vont après la signature de
  `lettre.md` (et du PDF), hors du compte de mots et des contrôles de style.
- Tics d'écriture d'IA (demande de l'utilisateur du 2026-12-16, d'après Wikipédia « Signs of AI writing ») : règles
  dans la consigne (« Sans tics d'écriture d'IA ») ; `dossier.TICS_TOURNURES` signalées dès la première,
  `dossier.TICS_MOTS` seulement à partir de deux (un mot isolé n'est pas grave). Une même formule d'un dossier à
  l'autre n'est pas un problème pour l'utilisateur : rien ne compare les dossiers entre eux.

## Sources d'offres (vérifiées dans la doc officielle les 17 et 18 octobre 2026 ; une source = un module de `code/app/sources/`)
Réglables dans Réglages > Configuration, « Sources d'offres » (clé, interrupteur). Clés dans le trousseau du système (une ancienne `code/.env` y est déplacée au démarrage).
L'ordre de `SOURCES` compte : une même offre vue sur plusieurs sites (même entreprise sans forme juridique, même intitulé
sans « H/F », même contrat) n'est gardée qu'une fois, depuis la première source ; ensuite elle est ignorée (« doublons »).
- **La Bonne Alternance** (alternance : offres + recruteurs pour candidatures spontanées), clé gratuite.
- **La Bonne Boîte v2** (France Travail) : entreprises qui recrutent (stage, CDI), compte francetravail.io, licence Etalab.
- **Fonction publique** : open data « Offres diffusées sur Choisir le Service Public » (data.gouv, Licence Ouverte,
  hebdomadaire, ~120 Mo) : téléchargé au plus une fois par semaine, réduit aux offres publiées, filtré par sujet et lieu.
- **Pages carrières** d'entreprises choisies, via les API publiques officielles de Greenhouse, Lever, Ashby,
  Recruitee et Personio (sans clé).
- **Adzuna** (agrégateur : stage, alternance, CDI) : clé gratuite, 250 appels/jour.
- **Himalayas** et **Remotive** (télétravail ouvert à la France / l'Europe) : sans clé ; sites en anglais (mots du sujet
  traduits) ; Remotive lu au plus toutes les 6 h.
- **Alertes emploi par mail** (`alertes_mail.py`) : l'utilisateur crée des alertes chez Indeed, LinkedIn, Welcome to the
  Jungle, HelloWork, APEC, JobTeaser, France Travail, Meteojob, Cadremploi, Safran (ou tout expéditeur qu'il ajoute) ;
  l'assistant lit ces mails dans SA boîte, en LECTURE SEULE (IMAP `readonly`, `BODY.PEEK`), offres extraites par le code
  (0 token), catégorie à part « Alertes emploi (mail) » dans Offres trouvées. Seule voie légale pour ces sites sans API
  (ex. Safran : site propre derrière Cloudflare, conditions exigeant une autorisation écrite).
- **Import navigateur** (`app/import_offres.py`, qui définit le format) : des offres consultées dans un
  navigateur (sur Indeed, Welcome to the Jungle…) et copiées dans un
  fichier JSON entrent dans le circuit normal : validation entière avant écriture, dédoublonnage (lien canonique
  sans paramètres de suivi, empreinte, même entreprise + intitulé + contrat), évidences écartées avec leur raison
  (senior, fermée, résidence hors de France, hors du rayon de la recherche : ville située par la liste officielle
  des communes), puis jugement en lot et tri. Source `navigateur:<site>`, affichée
  « Indeed (trouvée dans le navigateur) ». Ce n'est pas du scraping : le logiciel ne lit pas ces sites.
- **Import d'argumentaires spontanés** (`app/import_spontanees.py`, qui définit le format) : des
  entreprises préparées à l'avance avec argumentaire pré-écrit entrent directement
  dans le tri « candidatures spontanées » (`a_trier`, sans jugement), dédoublonnées par nom normalisé + ville ;
  une entreprise déjà connue sans argumentaire est complétée sans changer de statut. Colonnes `argumentaire`,
  `poste_vise`, `canal`, `priorite` sur `entreprises` ; le dossier reprend poste visé, argumentaire et canal dans
  `offre.txt` comme matière sur l'entreprise
  (ce qui concerne le candidat ne vient que du profil, règle n°1). Canal sans adresse mail (formulaire, page carrières) :
  pas de recherche d'adresse ni d'envoi groupé, je candidate moi-même par ce canal avec les PDF. Glisser-déposer `.json` sur « Mes candidatures » : la clé
  `candidatures_spontanees` choisit la route `POST /api/spontanees/importer`.
- Mention « via <source> » avec lien sur chaque offre affichée (obligatoire pour Adzuna, Himalayas, Remotive).
- Écartées : API France Travail « Offres d'emploi » (retirée du public), Careerjet (compte éditeur de site + IP du visiteur),
  Jooble (500 requêtes à vie), SmartRecruiters, Workable, Breezy, Teamtailor (clé de l'entreprise), Pinpoint (doc floue),
  Welcome to the Jungle, HelloWork, APEC, JobTeaser, LinkedIn, Indeed (pas d'API publique pour un candidat), envoi de
  candidature La Bonne Alternance (refusé aux usages individuels). Le reste s'ajoute à la main (lien ou fichier).
- Pré-filtre évident en plus (0 token) : intitulé « senior / lead / directeur… » écarté avec sa raison.
- Deux règles de l'utilisateur, par le code (0 token, `offres.py`) : offre qui exige de résider ou d'avoir le droit de
  travailler hors de France (France, Europe ou monde acceptés) écartée avant le jugement (texte de l'offre, et
  champ `locationRestrictions` de Himalayas : `country=France` ne suffit pas), avec sa raison, jamais envoyée
  à l'IA ; stage de fin d'études en pré-embauche : note baissée d'une catégorie après le jugement (16 -> 13,5 ; 12 -> 9,5).

## Adresses des candidatures spontanées (`code/app/adresses.py`)
Les sources n'en donnent pas. Code d'abord (pages contact / mentions légales du site connu, 0 token), sinon Claude (Haiku)
avec la recherche web pour seul outil donne une adresse ET la page où elle est écrite ; le code relit la page : l'adresse
doit y être écrite, la page doit citer l'entreprise (nom ou SIREN) et l'adresse doit être sur le domaine de la page
(`adresses.meme_domaine` : un annuaire d'entreprises avait donné une adresse périmée, mail refusé le 2026-12-16),
sinon refus. Jamais d'adresse de personne (`_personnelle`, noms composés compris), devinée ou non. Le panneau d'envoi
montre la page source de chaque adresse trouvée.
≈ 35 000 tokens par entreprise (mesuré) : plafond `max_adresses_par_jour` (3 par défaut).

## Imports (`code/app/imports.py`), proposés à la première utilisation (fenêtre « Bienvenue »)
Archive LinkedIn (.zip téléchargé à la main, pas de scraping) et dépôts publics GitHub (API officielle) -> brouillon
du profil, relu avant d'être enregistré. Rien d'inventé (« A_COMPLETER »), rien de dupliqué, 0 token.

## Stack
Python 3.10+, `pydantic` (profil et sorties JSON de l'IA), SQLite chiffré (SQLCipher), `requests`, `cryptography`,
`keyring` ; serveur Flask local (127.0.0.1) et interface React servie par lui (`code/interface/`) ; PDF : CV et lettre
par Chrome / Chromium / Edge / Brave à partir des gabarits HTML Jinja (`modeles_cv_lettre/`), CV ATS et versions de
secours par ReportLab ; lecture des PDF par pypdf. Versions figées dans `code/requirements.txt` ; les lanceurs
installent tout changement de version (mises à jour de sécurité) au lancement suivant.
Pas de planification : c'est moi qui lance l'application et la recherche quand je veux (décision du 2026-10-18).

## Méthode de travail
Les étapes d'origine sont faites (profil, offre à la main, mail et fiche, recherche et niveau 0, jugement et tri,
mode automatique ; la planification a été abandonnée : je lance moi-même). Chaque nouveauté reste utilisable seule.
Avant chaque étape : annoncer le plan et ce qui sera testé. Écrire des tests (dossier `Logiciel/tests/`) pour la règle n°1
(le CV généré ne contient aucun fait absent du profil), pour le nettoyage/pré-filtre et pour le cache.
Niveau de l'utilisateur : débutant en code. Expliquer brièvement chaque choix technique.
