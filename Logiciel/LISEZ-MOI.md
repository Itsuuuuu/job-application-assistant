# Assistant de candidature

Il cherche des offres d'alternance et de stage autour de chez toi, les trie avec l'IA, et prépare pour celles
que tu gardes un CV, un CV pour les logiciels de recrutement, une lettre et un mail. **Rien n'est envoyé
sans ton accord** : tu envoies toi-même les candidatures à une offre depuis ta messagerie ; pour les
candidatures spontanées, un bouton te demande « Oui » ou « Non » et les envoie toutes d'un coup.

## Lancer

Le dossier de l'assistant contient deux dossiers : **Lancer** (pour l'ouvrir) et **Logiciel** (tout le reste,
dont tes documents et tes CV). Double-clique sur le fichier de ton système, dans **Lancer** :

| Système | Fichier |
|---|---|
| Mac | `app_mac.command` |
| Windows | `app_windows.bat` |
| Linux | `app_linux.sh` |

`partager_mac.command`, dans le même dossier, crée une copie de l'assistant sans tes données, pour la donner.

La première fois, il installe tout seul ce qu'il faut (environ une minute), puis l'assistant s'ouvre dans ton
navigateur. Ensuite, l'écran **Réglages** te guide pour le reste (ton profil, ta clé de recherche, ton IA).

## D'où viennent les offres

Dans **Réglages > Configuration**, partie « Sources d'offres » : chaque source a son interrupteur et, si besoin,
un bouton « Obtenir ma clé » (toutes sont gratuites).

| Source | Ce qu'elle apporte |
|---|---|
| La Bonne Alternance | Offres d'alternance et entreprises qui prennent des alternants |
| La Bonne Boîte (France Travail) | Entreprises qui devraient recruter (stage, CDI), pour des candidatures spontanées |
| Adzuna | Offres de stage, d'alternance et de CDI reprises de nombreux sites |
| Fonction publique | Offres de l'État, des collectivités et des hôpitaux (données publiques, chaque semaine) |
| Pages carrières | Les offres des entreprises que tu choisis (colle l'adresse de leur page carrières) |
| Himalayas, Remotive | Offres en télétravail ouvertes depuis la France |
| Tes alertes emploi par mail | Indeed, LinkedIn, Welcome to the Jungle, HelloWork, APEC, Safran… : crée tes alertes sur ces sites, coche « Lire mes alertes emploi » dans « Ma boîte mail » ; leurs offres arrivent dans « Offres trouvées > Alertes emploi (mail) » (lecture seule de ta boîte) |

Une même offre publiée sur plusieurs sites n'apparaît qu'une fois.

## Au premier lancement

Une fenêtre « Bienvenue » te propose d'importer ton CV, ton archive LinkedIn et tes projets GitHub : tout va dans
un brouillon de profil que tu relis avant d'enregistrer (bouton « Importer LinkedIn / GitHub » dans « Mon profil »).

## Candidatures spontanées

Dans « Mes candidatures », le bloc « Candidatures spontanées » : « Chercher les adresses avec l'IA » trouve l'adresse
publiée par chaque entreprise (vérifiée sur la page, jamais inventée ; 3 par jour), puis un bouton te demande « Oui »
ou « Non » pour toutes les envoyer d'un coup depuis ta boîte mail (bouton « Configurer ma boîte mail »).

Des entreprises préparées à l'avance, avec un argumentaire pré-écrit pour
chacune, peuvent aussi arriver directement dans le tri « Candidatures spontanées » : glisse le fichier JSON sur
« Mes candidatures ». L'argumentaire s'affiche sur la carte du tri et est recopié dans le dossier quand tu gardes
l'entreprise, comme matière pour rédiger (ce qui te concerne vient toujours de ton profil). Si on y candidate par un
formulaire en ligne, tu le fais toi-même avec les PDF : pas de recherche d'adresse, pas d'envoi groupé.

LinkedIn, Indeed ou Welcome to the Jungle n'ont pas d'accès autorisé : ajoute ces offres à la main. Dans
« Mes candidatures », bouton **Ajouter une offre**, ou glisse simplement le fichier de l'offre (PDF, Word, texte) ou son
lien sur la page : l'assistant lit l'entreprise et le poste quand ils sont écrits dans l'offre (sans IA), crée le
dossier, l'ouvre, puis le fait rédiger (mode automatique) ou te donne la demande à copier.
Pas sûr qu'elle vaille le coup ? Dans la même fenêtre, **Avoir l'avis de Claude** la note sur 20 avec une raison
(le même jugement que pour la recherche, modèle léger, peu de tokens) : au-dessus de ton seuil elle arrive dans le
**Tri**, sinon dans les écartées avec sa raison. Une offre déjà vue n'est jamais jugée deux fois.
Plusieurs offres d'un coup ? Un fichier JSON d'offres trouvées dans un navigateur (Indeed, Welcome to the
Jungle…) s'importe dans la même fenêtre, ou en le glissant sur « Mes candidatures » : dédoublonnage, distance,
jugement en lot, puis ton tri, comme pour la recherche. Le logiciel ne lit toujours pas ces sites lui-même.

## Tes données sont protégées

- **Tout est chiffré** (AES-256) : ton profil, la base des offres, tes candidatures (CV et lettres en PDF compris)
  et les documents que tu donnes. Une copie du dossier, sur une clé USB ou un autre ordinateur, est illisible.
  La clé est rangée dans le **trousseau** de ton ordinateur, comme tes mots de passe.
- Tes PDF s'ouvrent depuis l'assistant. Pour les joindre toi-même à un mail : bouton **« Exporter les PDF »**
  (onglet Mail), qui en dépose une copie dans Téléchargements ; supprime-la après l'envoi. Le bouton
  **« CV + lettre en un PDF »** réunit CV et lettre en un seul fichier, avec le CV ATS à part (pour le logiciel de
  tri de l'entreprise).
- **L'IA ne sait jamais qui tu es** : ton nom, ta ville, ton téléphone et ton mail sont remplacés par des repères
  avant chaque envoi, puis remis en place sur ton ordinateur.
- Tes clés de recherche et le mot de passe de ta boîte mail sont dans ce même trousseau, jamais dans un fichier.
- Les dossiers de tes données ne sont lisibles que par ton compte.
- **Réglages > Configuration > Sécurité de tes données** : un bilan (voyant vert ou orange par point), le bouton
  « Créer une sauvegarde chiffrée » et ta **clé de secours**. Note-la sur papier ou dans un gestionnaire de mots de
  passe : sans elle, une sauvegarde ne peut pas être relue sur un autre ordinateur.
- Garde le dossier `logiciel_cv` **hors du Bureau et de Documents** si ceux-ci sont copiés sur iCloud ou OneDrive :
  l'assistant te prévient si c'est le cas.

Tout est détaillé dans `SECURITE.md`.

## Tes projets, ton CV, ton entretien

- **Projets** : tous tes projets vont dans `mes_projets/` (ou « Mon profil » > Projets). Pour chaque offre,
  l'assistant prend les plus proches de l'offre (les technos comptent double) et l'IA garde les meilleurs pour le CV.
- **Couleurs** : le CV et la lettre prennent les couleurs de l'entreprise (logo officiel, sinon site). Dans l'onglet
  **CV** d'une candidature, tu vois l'aperçu et tu peux choisir tes propres couleurs ou revenir à celles du modèle.
- **CV adapté à l'entreprise** : couleurs de son logo officiel, titre, compétences et projets choisis
  pour l'offre. Le reste ne change pas. Tu peux réécrire le texte du profil et changer les couleurs (onglet **CV**).
- **Modèles** : choisis la mise en page (neutre, bandeau, épurée) dans Réglages > Configuration ; les gabarits sont
  dans `modeles_cv_lettre/`.
- **Entretien** : l'onglet **Entretien** d'une candidature prépare une fiche sur l'entreprise : sa carte d'identité
  officielle, puis (sur ton clic) son activité, ses chiffres et actualités avec leurs sources, sa culture, ses
  concurrents, ce que l'entreprise peut t'apporter et ce que tu peux lui apporter (d'après ton profil seulement),
  les questions probables avec des pistes tirées de ton profil, et des questions à poser.
- **Suivi** : une candidature prête affiche **🔔 Envoyée ?**. Réponds « Oui » quand tu l'as envoyée : elle va dans
  **Candidatures envoyées**, le tableau où tu notes ensuite : pas de réponse, acceptée ou refusée.

## Les dossiers

| Dossier | Ce qu'il contient |
|---|---|
| `mes_documents/` | Ce que tu donnes au logiciel : ton CV actuel, tes diplômes, tes projets, ce que tu vises. |
| `mes_projets/` | La base de tous tes projets (un fichier par projet, chiffré). Mode d'emploi : `mes_projets/LISEZ-MOI.md`. |
| `modeles_cv_lettre/` | Les modèles de CV et de lettre (neutre, bandeau, épuré), modifiables. |
| `mes_cv/candidatures/` | Une candidature prête à envoyer par offre gardée : CV, CV ATS, lettre, mail. |
| `mes_cv/candidatures_spontanees/` | Pareil, pour les entreprises que tu démarches sans offre publiée. |
| `code/` | Le logiciel lui-même : tu n'as pas besoin d'y aller. |
| `tests/` | Les vérifications automatiques du logiciel (pour le développement) : tu n'as pas besoin d'y aller. |
| `sauvegardes/` | Tes sauvegardes chiffrées (`.sauvegarde`). Jamais copiées quand tu partages l'assistant. |

`mes_documents/` et `mes_cv/` restent sur ton ordinateur et ne sont jamais copiés quand tu partages l'assistant.
