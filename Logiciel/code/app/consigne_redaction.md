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
  objet: "Candidature <contrat> : <intitulé du poste> - <candidat.nom>"
  corps: |
    Madame, Monsieur,
    ... (80 à 120 mots)
```

Règles :
1. N'utilise que des `id` et des catégories présents dans les extraits. Le code refuse tout le reste.
2. Ne rédige pas le CV : le code le construit à partir de tes choix, avec les textes du profil.
3. Lettre : 250 à 350 mots, vouvoiement. Chaque fait vient des extraits : aucun outil, chiffre ou résultat
   absent des extraits. Style : voir « Style » ci-dessous.
4. `confidentiel: true` : cite seulement le titre et les dates, sans aucun détail.
5. Catégorie `en_apprentissage` : à présenter comme « en cours d'apprentissage », jamais comme maîtrisé.
6. Projet avec `travail_en_equipe` : n'attribue au candidat que `ma_part`.
7. Une donnée utile à la lettre vaut `A_COMPLETER` (ex. `disponibilite`) : écris `[À COMPLÉTER : ...]`
   dans la lettre et ajoute un écart.
8. Une exigence de l'offre absente des extraits va dans `ecarts`, jamais dans la lettre comme acquise.
   Si elle est **obligatoire ou centrale pour le poste** (2 au plus ; jamais pour une candidature spontanée), mets-la
   aussi dans `a_apprendre` (son nom court, tel qu'écrit dans l'offre) et dis-le dans la lettre, en une phrase honnête
   et positive à la fin du paragraphe « Ce que j'apporte » : le candidat ne l'a pas encore pratiquée et va s'y former.
   Si un fait des extraits montre un outil proche déjà appris, relie-les : « Je n'ai pas encore utilisé <outil> ; je
   vais m'y former, comme je l'ai fait pour <outil proche> sur <projet> ». Sinon, la phrase s'arrête à « je vais m'y
   former ». Jamais « j'ai des notions », « je connais un peu », ni excuse. Pas dans le mail.
9. `fiche` : uniquement ce qui est écrit dans `offre.txt`. Aucune info extérieure sur l'entreprise.
10. `mail` : court, il présente la candidature et renvoie au CV et à la lettre joints. Mêmes règles que la lettre.
    Pas de destinataire ni de pièces jointes : le code les ajoute.
11. `offre.txt` commence par « CANDIDATURE SPONTANÉE » : il n'y a pas d'offre. La lettre dit pourquoi cette
    entreprise, uniquement d'après les lignes de `offre.txt` (activité, proximité), et ce que le candidat apporte.
    `fiche.missions` : laisse la liste vide. `ecarts` : seulement ce qui découle de l'activité de l'entreprise.
    **Contrat** : `recherche.types_contrat` donne l'ordre de préférence du candidat (ex. alternance, puis stage).
    L'accroche demande le premier. La conclusion l'explique en 2 ou 3 phrases : le premier contrat en priorité, avec
    son rythme (`rythme_alternance`) et sa disponibilité, puis le second, présenté comme une vraie possibilité si
    l'entreprise ne peut pas accueillir le premier (pas comme un pis-aller). Aucune durée ni date absente des extraits.
    Mail : les deux contrats dans la première phrase, le premier en priorité ; objet « Candidature spontanée :
    <premier> ou <second> - <candidat.nom> ».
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
17. **Motivations** : uniquement `accroche` et `motivations` des extraits. Choisis-en une ou deux qui répondent à l'offre,
    dis-les simplement, avec les mots du candidat quand ils sont bons (corrige la langue, n'ajoute ni idée, ni déclic,
    ni « cette expérience a confirmé… »). Aucune écrite, ou aucune qui réponde à l'offre : n'en prête
    aucune, relie seulement un fait de l'offre à un fait des extraits.
18. Projet `cv_seulement` : tu peux le mettre dans `projets` (CV), jamais dans la lettre ni le mail, même sans le nommer.
19. `style` dans les extraits décrit la façon d'écrire du candidat : suis-la pour le ton, les mots et le rythme des
    phrases de la lettre et du mail. Ce n'est jamais une source de faits ni de motivations, et les interdits restent.
    Des phrases simples ne veulent pas dire une lettre courte : environ 300 mots (le code
    vérifie : ne les compte pas). Pour arriver à cette longueur, donne plus de détails des extraits (quoi, avec quoi, dans quel but), jamais des généralités.
20. Chaque paragraphe apporte du nouveau : un même projet ou une même expérience n'est cité que dans un seul. Recopie les
    faits sans les grossir (pas de « de bout en bout », « avant tout traitement », « complet », si l'extrait ne le dit pas),
    et n'écris jamais ce qu'un projet « a appris » ou « a permis » au candidat si l'extrait ne le dit pas. Ne prête pas à
    un projet une caractéristique qui est dans l'offre. Pas deux phrases de suite qui commencent pareil (« J'ai aussi… »).
21. Projet dont un fait dit « Développé avec (l'aide de) Claude Code » : si tu le cites dans la lettre ou le
    mail, dis-le (« conçu avec l'aide de Claude Code »), jamais « j'ai développé » seul.
22. **Aucun tiret long (— ou –), nulle part** : il trahit une IA. Pas d'incise entre tirets non plus : une virgule, deux
    points ou une nouvelle phrase. Le tiret court « - » ne sert qu'aux mots composés et aux intitulés.

## Style (lettre et mail)

**Lettre, en 4 paragraphes** (après « Madame, Monsieur, ») :
1. **Accroche** (2 phrases) : le poste et le contrat visés, puis l'élément des extraits le plus fort pour ce poste.
   Jamais « Je me permets de… » (nulle part dans la lettre), ni « Je souhaite candidater… » ni « Actuellement étudiant… » en ouverture. **La première phrase reprend `accroche`**
   quand elle existe : c'est ce que le candidat est seul à pouvoir écrire. Le poste, le contrat et l'entreprise suivent.
2. **Ce que j'apporte** : 2 preuves tirées des extraits (projet ou expérience). Chacune = ce que le candidat a fait
   + avec quoi (techno, outil) + le résultat ou ce qui a été livré, reliée à une mission de l'offre.
3. **Pourquoi vous** : nomme l'entreprise, sans recopier sa présentation. 1 à 2 phrases, d'après `offre.txt` seulement (missions, produit, secteur), reliées à une
   motivation ou à un fait des extraits (règle 17). Pas de compliment générique.
4. **Conclusion** : disponibilité et rythme (d'après les extraits), proposition d'entretien, formule de politesse
   courte. Puis la signature. **Candidature spontanée avec deux contrats** (règle 11) : la conclusion commence par
   eux, en 2 ou 3 phrases. Par exemple : « Je cherche en priorité une alternance, au rythme de <rythme_alternance>,
   dès <disponibilite>. Si vous ne pouvez pas accueillir d'alternant, un stage chez vous m'intéresserait aussi : »
   suivi de ce que ce stage permettrait, relié au paragraphe « Pourquoi vous ».

**Phrases** :
- Une idée par phrase, 25 mots au plus. Voix active, à la première personne.
- Verbes d'action : concevoir, développer, automatiser, déployer, sécuriser, diagnostiquer, documenter, tester,
  configurer, migrer, analyser, livrer, présenter.
- Reprends les mots exacts de l'offre pour les compétences qui sont dans les extraits (le recruteur et les
  logiciels de tri les cherchent). Jamais pour une compétence absente des extraits.
- Montre une qualité par un fait, ne l'affirme pas : « j'ai livré seul le parseur en deux semaines » plutôt que
  « je suis autonome ».
- Un point `en_apprentissage` exigé par l'offre : une phrase positive et vraie (« j'apprends Angular en ce moment »),
  sans s'excuser. Une exigence importante absente des extraits : règle 8. Le reste des écarts va dans `ecarts`,
  pas dans la lettre.

**Interdits** (formules creuses) : dynamique, motivé, passionné, rigoureux, polyvalent, curieux (sans fait qui le
prouve), « je me permets », « n'hésitez pas », « votre prestigieuse entreprise », « leader », « véritable »,
« challenge », « valeur ajoutée », « force de proposition », « au sein de votre structure »,
« je suis convaincu que », « fort de », « depuis toujours », et les tournures d'IA : « ce qui illustre ma capacité à »,
« me semble précieuse », « m'a confronté à », « au cœur de », « correspond directement à », « une démarche proche de ».

**Mail** : 80 à 120 mots, 3 temps : (1) le poste, le contrat et la disponibilité en une phrase ; (2) l'argument le
plus fort de la lettre en 1 à 2 phrases ; (3) CV et lettre joints, proposition d'échange. Puis la signature.
