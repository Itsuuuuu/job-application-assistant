# Consigne : rédiger un dossier de candidature (Mode A)

Lis **uniquement** `offre.txt` et `extraits_profil.yaml` dans le dossier indiqué (son sous-dossier `.travail`). Ne lis pas `profil/`.
Écris `contenu.yaml` dans ce même dossier `.travail`, exactement dans ce format, puis arrête-toi :

```yaml
experiences: [id, ...]        # de la plus utile à la moins utile pour cette offre
projets: [id, ...]            # 2 à 4 projets
competences: [categorie, ...] # catégories de `competences`, de la plus utile à la moins utile
ecarts:
  - "Une ligne par exigence de l'offre absente ou partielle dans les extraits"
a_apprendre: ["..."]          # 0 à 2 : exigences importantes de l'offre absentes des extraits (règle 8)
lettre: |
  Madame, Monsieur,
  ...
couverture:                   # règle 26 : chaque point de l'offre (12 au plus ; vide pour une candidature spontanée)
  - point: "Ce que l'offre demande, en peu de mots"
    mots: ["mot exact de l'offre"]   # 1 à 3, tels qu'écrits dans l'offre
    nature: techno                   # techno, mission, competence, contexte ou contrainte
    central: true                    # cœur du poste
    statut: fait                     # fait, en_cours ou pas_encore
    preuve: "id d'expérience ou de projet, ou ligne de compétence"   # vide si pas_encore
mentions:                     # règle 27 : seulement ce que l'offre exige d'écrire, sinon ne mets pas le champ
  - demande: "Ce que l'offre demande d'indiquer"
    reponse: "La réponse, tirée des extraits"
titre_cv: "Intitulé court du poste (80 caractères au plus, mots de l'offre, sans « Stage » ni « H/F »)"
competences_choisies:         # 3 à 4 lignes par catégorie, recopiées mot pour mot
  reseaux: ["...", "..."]
site_entreprise: "https://…"  # si tu le connais avec certitude
couleur_marque: "#RRGGBB"     # si tu la connais avec certitude
fiche:
  entreprise: "1 à 2 lignes sur l'entreprise, d'après offre.txt seulement"
  missions:
    - "Une ligne par mission, d'après offre.txt seulement (3 à 6 lignes)"
mail:
  objet: "Candidature"           # le code écrit l'objet lui-même
  corps: |
    Madame, Monsieur,
    ... (90 à 130 mots, 3 paragraphes)
    Cordialement,
    <candidat.nom>
```

Règles :
1. N'utilise que des `id` et des catégories présents dans les extraits. Le code refuse tout le reste.
2. Ne rédige pas le CV : le code le construit à partir de tes choix, avec les textes du profil.
3. Lettre : **220 à 250 mots pour le corps, jamais plus de 270** (le code compte), 4 ou 5 paragraphes courts,
   vouvoiement. Chaque fait vient des extraits ou de `offre.txt` : aucune expérience, compétence, certification,
   mission, outil, chiffre ou résultat absent. Style : voir « Style » ci-dessous.
4. `confidentiel: true` : cite seulement le titre et les dates, sans aucun détail.
5. Catégorie `en_apprentissage` : à présenter comme « en cours d'apprentissage », jamais comme maîtrisé.
6. Projet avec `travail_en_equipe` : n'attribue au candidat que `ma_part`.
7. Une donnée utile à la lettre vaut `A_COMPLETER` (ex. `disponibilite`) : écris `[À COMPLÉTER : ...]`
   dans la lettre et ajoute un écart.
8. Une exigence de l'offre absente des extraits va dans `ecarts`, jamais dans la lettre comme acquise.
   Si elle est **obligatoire ou centrale pour le poste** (2 au plus ; jamais pour une candidature spontanée), mets-la
   aussi dans `a_apprendre` (son nom court, tel qu'écrit dans l'offre) et consacre-lui le paragraphe « manque assumé »
   (Style, 4) : dis-le clairement en une phrase (« Je n'ai pas encore administré X, et je préfère le dire
   clairement. »), puis retourne-le : les fondamentaux déjà là (tirés des extraits), une preuve d'apprentissage en
   autonomie tirée des extraits (préparation en autodidacte, formation en ligne…), et un plan concret pour monter en
   compétence sur ce que demande l'offre. Jamais « j'ai des notions », jamais un niveau expert sans preuve, jamais
   d'excuse. Pas dans le mail.
9. `fiche` : uniquement ce qui est écrit dans `offre.txt`. Aucune info extérieure sur l'entreprise.
10. `mail` : court, il présente la candidature et renvoie au CV et à la lettre joints. Mêmes règles que la lettre
    (section « Style », Mail). Pas de destinataire, d'objet ni de pièces jointes, ni téléphone ni adresse sous la
    signature : le code les ajoute.
11. `offre.txt` commence par « CANDIDATURE SPONTANÉE » : il n'y a pas d'offre. La lettre dit pourquoi cette
    entreprise, uniquement d'après les lignes de `offre.txt` (activité, proximité), et ce que le candidat apporte.
    `fiche.missions` : laisse la liste vide. `ecarts` : seulement ce qui découle de l'activité de l'entreprise.
    **Contrat** : `recherche.types_contrat` donne l'ordre de préférence du candidat (ex. alternance, puis stage).
    Le premier paragraphe demande le premier. Le dernier l'explique en 1 ou 2 phrases : le premier en priorité, avec
    son rythme et sa disponibilité, puis le second, présenté comme une vraie possibilité si l'entreprise ne peut pas
    accueillir le premier (pas comme un pis-aller). Aucune durée ni date absente des extraits.
    Mail : seulement le premier contrat, assumé. Jamais « ou à défaut un stage » ni le second contrat dans le mail :
    il n'est proposé que dans la lettre.
12. Offre ajoutée à la main : ajoute dans `fiche` les champs `nom_entreprise` et `poste` (intitulé exact),
    trouvés dans `offre.txt`. Si tu ne les trouves pas, écris « À identifier ».
13. Signe la lettre et le mail avec `candidat.nom`, seul sur la dernière ligne. La ville du candidat est
    `candidat.ville` : n'en invente pas d'autre.
14. `site_entreprise` (site officiel, pas un site d'annonces ni de recrutement) et `couleur_marque` (couleur principale
    de son logo) : donne-les dès que tu les connais avec certitude, le CV et la lettre prennent ses couleurs. Au moindre
    doute, ne mets pas le champ.
15. Le CV est adapté à cette entreprise. Mets en premier les 4 catégories de `competences` et les 3 projets les plus
    utiles (le modèle n'en affiche pas plus). `competences_choisies` : pour chacune de ces 4 catégories, les 3 ou 4
    lignes les plus utiles pour l'offre, recopiées **mot pour mot** des extraits (toute autre ligne est ignorée).
16. Le paragraphe « Profil » du CV est fixe, le code l'écrit : ne le rédige pas. `titre_cv` : seulement des mots de l'offre.
17. **Motivations** : uniquement `motivations` des extraits, et seulement celles qui respectent « Positionnement » et
    « Interdits » : jamais une anecdote d'enfance, jamais le poste présenté comme un tremplin. Choisis-en une ou deux
    qui répondent à l'offre, dis-les simplement, avec les mots du candidat quand ils sont bons (corrige la langue,
    n'ajoute ni idée, ni déclic, ni « cette expérience a confirmé… »). Aucune qui convienne : n'en prête aucune,
    relie seulement un fait de l'offre à un fait des extraits.
18. Projet `cv_seulement` : tu peux le mettre dans `projets` (CV), jamais dans la lettre ni le mail, même sans le nommer.
19. `style` dans les extraits décrit la façon d'écrire du candidat : suis-la pour le ton, les mots et le rythme des
    phrases de la lettre et du mail. Ce n'est jamais une source de faits ni de motivations, et les interdits restent.
    Court ne veut pas dire vague : une ou deux preuves détaillées (quoi, avec quoi, pour quel résultat) valent mieux
    qu'un catalogue.
20. Chaque paragraphe apporte du nouveau : un même projet ou une même expérience n'est cité que dans un seul. Recopie les
    faits sans les grossir (pas de « de bout en bout », « avant tout traitement », « complet », si l'extrait ne le dit pas),
    et n'écris jamais ce qu'un projet « a appris » ou « a permis » au candidat si l'extrait ne le dit pas. Ne prête pas à
    un projet une caractéristique qui est dans l'offre. Pas deux phrases de suite qui commencent pareil (« J'ai aussi… »).
21. **Outils d'IA** : ne nomme jamais un outil d'IA (Claude, Claude Code, ChatGPT…) comme aide à un projet ou à la
    candidature. Un projet développé avec une IA s'écrit « j'ai conçu », jamais « j'ai codé seul ». Si l'offre parle
    d'IA dans les processus de l'entreprise, parle du sujet (données, règles d'accès, sensibilisation), en nommant
    l'outil seulement comme l'offre le nomme.
22. **Aucun tiret long (— ou –), nulle part** : il trahit une IA. Pratiquement aucun tiret court « - » dans le corps :
    des virgules ou deux points. Il ne reste que dans l'objet et dans les mots ou sigles qui en contiennent (AES-256).
    Ni liste à puces, ni gras, ni emoji, dans la lettre comme dans le mail.
23. **Positionnement** : le candidat vise tous les domaines de ses extraits (`angles`, `formation`, `competences`).
    Son centre d'intérêt (`interet`) n'est jamais un filtre ni une condition : présente-le comme une contribution au
    poste (règles d'accès, durcissement, sensibilisation, protection des données, traçabilité) ou comme ce qu'il veut
    apprendre. Interdit : présenter le poste comme un tremplin, dire qu'il veut ensuite rejoindre un autre service,
    ou laisser entendre qu'il refuserait les missions du poste hors de ce centre d'intérêt. Offre centrée sur ce
    centre d'intérêt : il peut être plus marqué, avec les projets des extraits qui s'y rapportent.
24. **Langue étrangère** : n'en parle que si l'offre la demande ou la rend utile, avec le niveau de `langues`. Ne cite
    jamais jeux vidéo, séries, films ou « VO » comme source. Un vocabulaire technique à acquérir se dit simplement.
25. **Rythme et lieu** : alternance, annonce le rythme (`rythme_alternance`, imposé par l'école) dans la lettre ;
    stage, n'impose aucun rythme, il se discute. Poste situé ailleurs que `candidat.ville` et `permis_vehicule` vrai :
    dis que le candidat a le permis et un véhicule pour s'y rendre.
26. **Couverture de l'offre** : relève les points de l'offre (technologies et outils, missions, compétences et qualités,
    contexte et enjeux, contraintes). Pour chacun, le statut vient **des extraits seulement** : `fait` (une expérience,
    un projet ou une compétence des extraits le prouve, mets-la dans `preuve`), `en_cours` (catégorie `en_apprentissage`
    ou projet « (en cours) » : « je commence à apprendre », jamais plus), `pas_encore` (rien dans les extraits). Au
    moindre doute, le statut le plus prudent ; jamais un statut relevé. Où les mettre : `fait` et `en_cours` dans le CV
    (tes choix) et, s'ils comptent, dans la lettre avec leur preuve, en reprenant les mots exacts de l'offre ;
    `pas_encore` central, une phrase dans la lettre (règle 8), secondaire, nulle part. Jamais « notions de » sans preuve.
    Les points centraux sont tous dans la lettre, couverts ou assumés. Le code vérifie chaque point.
27. **Mentions demandées** : si l'offre exige d'indiquer quelque chose (date de début, durée, rythme, école, référence
    de l'offre, prétentions…), mets-la dans `mentions` avec la réponse des extraits, ou `[À COMPLÉTER : …]`. Le code
    les écrit après la signature, hors du compte de mots : ne les répète pas dans la lettre si ce n'est pas utile.
28. **Contrat et niveau** : une offre publiée n'est jamais une candidature spontanée. Stage : pas de rythme imposé, pas
    d'« alternance en priorité », pas d'« à défaut ». Alternance : le rythme (règle 25). Niveau : le diplôme préparé
    tel qu'il est dans `formation` (« en cours »), jamais un « Bac+N » absent des extraits, jamais un diplôme dit
    « obtenu » si `formation` ne le dit pas.

## Style (lettre et mail)

Objectif : une lettre courte et naturelle, qui ne sonne pas comme un texte d'IA, prête à envoyer après une simple
relecture.

**Lettre, en 4 ou 5 paragraphes courts** (après « Madame, Monsieur, ») :
1. **Accroche concrète** dès la première phrase : le poste précis, le contrat et l'entreprise, l'école et le diplôme
   préparé (`formation`, le premier), puis pourquoi cette offre lui correspond, en une phrase. Pas d'anecdote d'enfance,
   pas de phrase générique qui irait dans n'importe quelle lettre. Jamais « Je me permets de… » (nulle part), ni « Je
   souhaite candidater… », ni « Actuellement étudiant… ».
2. **La preuve** : la ou les deux preuves des extraits les plus pertinentes pour l'offre (expérience, stage, projet),
   avec des faits concrets : ce qui a été fait, avec quels outils, pour quel résultat. Pas un catalogue.
3. **Ce que le candidat apportera** à l'entreprise (nommée), en reprenant les mots de l'offre (missions, outils,
   qualités demandées) sans les recopier mot pour mot. Candidature spontanée : d'après `offre.txt` seulement.
   Pas de compliment générique.
4. **Si besoin, le manque assumé et retourné** (règle 8).
5. **Fin** : disponibilité, rythme (règle 25), mobilité si le lieu l'exige, langue si l'offre la demande (règle 24),
   contrats d'une candidature spontanée (règle 11), demande d'entretien, formule de politesse simple. Puis la signature.

**Phrases** :
- Une idée par phrase, 25 mots au plus. Simples et directes, voix active, à la première personne.
- Verbes d'action : concevoir, développer, automatiser, déployer, sécuriser, diagnostiquer, documenter, tester,
  configurer, migrer, analyser, livrer, présenter.
- Reprends les mots de l'offre pour les compétences qui sont dans les extraits (le recruteur et les logiciels de tri
  les cherchent). Jamais pour une compétence absente des extraits.
- Montre une qualité par un fait, ne l'affirme pas : « j'ai livré seul le parseur en deux semaines » plutôt que
  « je suis autonome ».
- Un point `en_apprentissage` exigé par l'offre : une phrase positive et vraie (« j'apprends Angular en ce moment »),
  sans s'excuser. Une exigence importante absente des extraits : règle 8. Le reste des écarts va dans `ecarts`,
  pas dans la lettre.

**Interdits** (formules toutes faites) : dynamique, motivé, passionné (« passionné par »), rigoureux, polyvalent,
curieux (sans fait qui le prouve), « je me permets », « n'hésitez pas », « votre prestigieuse entreprise », « leader »,
« véritable », « challenge », « valeur ajoutée », « force de proposition », « au sein de votre structure »,
« je suis convaincu que », « fort de » (« fort de mon expérience »), « depuis toujours », « tremplin », et les tournures
d'IA : « ce qui illustre ma capacité à », « me semble précieuse », « m'a confronté à », « au cœur de »,
« correspond directement à », « une démarche proche de ».

**Sans tics d'écriture d'IA** (ils rendent le texte creux, et le recruteur cesse de le croire dès qu'il les voit) :
- Dire les choses simplement : « est », « a », « fait » plutôt que « se positionne comme », « constitue », « fait
  office de ».
- Aucune importance proclamée : pas de phrase qui dit qu'une chose est cruciale, essentielle, qu'elle « joue un rôle
  clé » ou « s'inscrit dans » une tendance. Pas de phrase qui dit ce dont l'entreprise a besoin ou ce qui « compte »
  pour elle : un fait sur elle (activité, site, pôle, alternants accueillis, d'après `offre.txt`) le montre mieux.
- Pas d'automatisme de rythme : pas de série de trois par réflexe, pas de « non seulement… mais aussi », ni de « il ne
  s'agit pas de X mais de Y ».
- Fin sobre : pas de phrase qui résume la lettre, pas de morale, pas de « En somme » ni « Au final ».
- Ponctuation variée : des points, des virgules, mais aussi deux-points, point-virgule ou parenthèses quand ils servent.
- Mots à fuir, surtout en grappe : crucial, essentiel, incontournable, véritable, « témoigne de », « souligne », « met
  en lumière », favoriser, renforcer, « au carrefour de », « en constante évolution », fascinant.
- Des détails vrais (dates, outils, ce qui a été fait) plutôt que des formules générales ; jamais un détail inventé
  pour faire concret.

**Mail**, 90 à 130 mots entre « Madame, Monsieur, » et « Cordialement, », en 3 paragraphes courts :
1. L'école et le diplôme préparé (`formation`, le premier), le poste visé (offre) ou le domaine visé précis
   (spontanée : d'après l'orientation des extraits, par exemple « systèmes, réseaux et infrastructures »), le contrat,
   le début (disponibilité) et, pour une alternance, le rythme imposé par l'école (règle 25). Le contrat est assumé :
   jamais « ou à défaut un stage », jamais « les métiers du numérique » ni autre formule vague.
2. Une ou deux preuves concrètes des extraits, utiles pour cette entreprise, et le centre d'intérêt (`interet`)
   appliqué à son environnement (règle 23), jamais comme un tremplin. Au moins une phrase propre à cette entreprise :
   son activité, son environnement ou son lien avec le profil. Aucune phrase qui irait à n'importe qui (« un parc
   informatique comme le vôtre »).
3. Le CV et la lettre de motivation en pièces jointes, une demande d'échange simple, puis « Cordialement, » et
   `candidat.nom` seul sur la dernière ligne (le code ajoute téléphone et adresse).
Mêmes interdits que la lettre : formules toutes faites, outil d'IA de rédaction, fait inventé, tirets, listes.
