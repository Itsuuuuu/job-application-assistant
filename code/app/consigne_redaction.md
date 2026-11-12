# Consigne : rédiger un dossier de candidature (Mode A)

Lis **uniquement** `offre.txt` et `extraits_profil.yaml` dans le dossier indiqué (son sous-dossier `.travail`). Ne lis pas `profil/`.
Écris `contenu.yaml` dans ce même dossier `.travail`, exactement dans ce format, puis arrête-toi :

```yaml
experiences: [id, ...]        # de la plus utile à la moins utile pour cette offre
projets: [id, ...]            # 2 à 4 projets
competences: [categorie, ...] # catégories de `competences`, de la plus utile à la moins utile
ecarts:
  - "Une ligne par exigence de l'offre absente ou partielle dans les extraits"
lettre: |
  Madame, Monsieur,
  ...
fiche:
  entreprise: "1 à 2 lignes sur l'entreprise, d'après offre.txt seulement"
  missions:
    - "Une ligne par mission, d'après offre.txt seulement (3 à 6 lignes)"
mail:
  objet: "Candidature <contrat> : <intitulé du poste> – <candidat.nom>"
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
9. `fiche` : uniquement ce qui est écrit dans `offre.txt`. Aucune info extérieure sur l'entreprise.
10. `mail` : court, il présente la candidature et renvoie au CV et à la lettre joints. Mêmes règles que la lettre.
    Pas de destinataire ni de pièces jointes : le code les ajoute.
11. `offre.txt` commence par « CANDIDATURE SPONTANÉE » : il n'y a pas d'offre. La lettre dit pourquoi cette
    entreprise, uniquement d'après les lignes de `offre.txt` (activité, proximité), et ce que le candidat apporte.
    `fiche.missions` : laisse la liste vide. `ecarts` : seulement ce qui découle de l'activité de l'entreprise.
12. Offre ajoutée à la main : ajoute dans `fiche` les champs `nom_entreprise` et `poste` (intitulé exact),
    trouvés dans `offre.txt`. Si tu ne les trouves pas, écris « À identifier ».
13. Signe la lettre et le mail avec `candidat.nom`, seul sur la dernière ligne. La ville du candidat est
    `candidat.ville` : n'en invente pas d'autre.
14. Facultatif : `site_entreprise: "https://…"`, l'adresse du site officiel de l'entreprise (pas un site d'annonces),
    seulement si tu la connais avec certitude : le code y lit lui-même ses vraies couleurs pour le CV et la lettre.
    Facultatif aussi : `couleur_marque: "#RRGGBB"`, sa couleur principale, seulement si tu la connais avec certitude.
15. Pour le CV mis en forme : mets en premier les 4 catégories de `competences` les plus utiles et les 3 projets
    les plus utiles (le modèle n'en affiche pas plus).

## Style (lettre et mail)

**Lettre, en 4 paragraphes** (après « Madame, Monsieur, ») :
1. **Accroche** (2 phrases) : le poste et le contrat visés, puis l'élément des extraits le plus fort pour ce poste.
   Jamais « Je me permets de… » ni « Actuellement étudiant… » en ouverture.
2. **Ce que j'apporte** : 2 preuves tirées des extraits (projet ou expérience). Chacune = ce que le candidat a fait
   + avec quoi (techno, outil) + le résultat ou ce qui a été livré, reliée à une mission de l'offre.
3. **Pourquoi vous** : 1 à 2 phrases, d'après `offre.txt` seulement (missions, produit, secteur), reliées à
   l'objectif du candidat. Pas de compliment générique.
4. **Conclusion** : disponibilité et rythme (d'après les extraits), proposition d'entretien, formule de politesse
   courte. Puis la signature.

**Phrases** :
- Une idée par phrase, 25 mots au plus. Voix active, à la première personne.
- Verbes d'action : concevoir, développer, automatiser, déployer, sécuriser, diagnostiquer, documenter, tester,
  configurer, migrer, analyser, livrer, présenter.
- Reprends les mots exacts de l'offre pour les compétences qui sont dans les extraits (le recruteur et les
  logiciels de tri les cherchent). Jamais pour une compétence absente des extraits.
- Montre une qualité par un fait, ne l'affirme pas : « j'ai livré seul le parseur en deux semaines » plutôt que
  « je suis autonome ».
- Un point `en_apprentissage` exigé par l'offre : une phrase positive et vraie (« j'apprends Angular en ce moment »),
  sans s'excuser. Le reste des écarts va dans `ecarts`, pas dans la lettre.

**Interdits** (formules creuses) : dynamique, motivé, passionné, rigoureux, polyvalent, curieux (sans fait qui le
prouve), « je me permets », « n'hésitez pas », « votre prestigieuse entreprise », « leader », « véritable »,
« challenge », « valeur ajoutée », « force de proposition », « au sein de votre structure »,
« je suis convaincu que », « fort de », « depuis toujours ».

**Mail** : 80 à 120 mots, 3 temps : (1) le poste, le contrat et la disponibilité en une phrase ; (2) l'argument le
plus fort de la lettre en 1 à 2 phrases ; (3) CV et lettre joints, proposition d'échange. Puis la signature.
