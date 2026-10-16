# Consigne : rédiger un dossier de candidature (Mode A)

Lis **uniquement** `offre.txt` et `extraits_profil.yaml` dans le dossier indiqué. Ne lis pas `profil/`.
Écris `contenu.yaml` dans ce dossier, exactement dans ce format, puis arrête-toi :

```yaml
experiences: [id, ...]        # de la plus utile à la moins utile pour cette offre
projets: [id, ...]            # 2 à 4 projets
competences: [categorie, ...] # catégories de `competences`, de la plus utile à la moins utile
ecarts:
  - "Une ligne par exigence de l'offre absente ou partielle dans les extraits"
lettre: |
  Madame, Monsieur,
  ...
```

Règles :
1. N'utilise que des `id` et des catégories présents dans les extraits. Le code refuse tout le reste.
2. Ne rédige pas le CV : le code le construit à partir de tes choix, avec les textes du profil.
3. Lettre : 250 à 350 mots, vouvoiement, concrète, sans formule creuse. Chaque fait vient des extraits :
   aucun outil, chiffre ou résultat absent des extraits.
4. `confidentiel: true` : cite seulement le titre et les dates, sans aucun détail.
5. Catégorie `en_apprentissage` : à présenter comme « en cours d'apprentissage », jamais comme maîtrisé.
6. Projet avec `travail_en_equipe` : n'attribue au candidat que `ma_part`.
7. Une donnée utile à la lettre vaut `A_COMPLETER` (ex. `disponibilite`) : écris `[À COMPLÉTER : ...]`
   dans la lettre et ajoute un écart.
8. Une exigence de l'offre absente des extraits va dans `ecarts`, jamais dans la lettre comme acquise.
