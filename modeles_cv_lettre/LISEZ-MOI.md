# Modèles de CV et de lettre

Les gabarits utilisés par l'assistant pour fabriquer les PDF (rendus par Chrome, Edge, Chromium ou Brave).
Ils ne contiennent **aucune donnée personnelle** : le contenu vient de ton profil et de `mes_projets/`.

| Fichier | Rôle |
|---|---|
| `cv_neutre.html` | **CV neutre** : base sobre, prête à recevoir les couleurs de l'entreprise visée |
| `cv.html` | CV « Bandeau coloré » (reproduction du CV modèle : anthracite et gris sans entreprise) et sa variante « Épuré » |
| `lettre.html` | **Lettre de motivation neutre**, aux mêmes couleurs que le CV de la candidature |
| `polices/` | Polices libres (Glacial Indifference, Questrial ; licence OFL) |

Le modèle de CV se choisit dans **Réglages > Configuration** (aperçu avec ton profil). La lettre utilise toujours
`lettre.html`. Sans navigateur, l'assistant fait une version simple, sans mise en forme.

## Couleurs (aux couleurs de l'entreprise)

Quatre variables CSS, calculées pour chaque candidature (`code/app/charte.py`) :

| Variable | Rôle | D'où elle vient |
|---|---|---|
| `--bandeau` | couleur principale, foncée : nom, titres, bandeau | vraie couleur de l'entreprise, assombrie seulement si le blanc y serait illisible |
| `--accent` | couleur vive : filets, puces | couleur secondaire de l'entreprise (sinon la principale, éclaircie) |
| `--frise` | traits fins | nuance de l'accent |
| `--fond-gauche` | fond très clair d'une colonne | la principale à 7 % dans du blanc |

Ordre de confiance : **les couleurs que tu choisis** (onglet CV d'une candidature) > celles du **logo officiel** de
l'entreprise (Wikidata) > celle que l'IA connaît avec certitude > celles de son site officiel > les couleurs du modèle.

## Modifier un modèle

Ce sont des pages HTML (gabarits Jinja). Tu peux changer la mise en page et le style, en gardant :
- les variables entre `{{ }}` et les boucles `{% for %}` (ce sont les données du profil) ;
- une seule page A4 : l'assistant raccourcit le contenu (jamais les polices) s'il déborde.

Données disponibles pour le CV : `prenom`, `nom`, `titre`, `rythme`, `contact` (icône, texte, lien), `formation`,
`softskills`, `experiences`, `hobbies`, `profil`, `competences` (titre, éléments), `projets` (nom, sous-titre,
puces), `couleurs`. Pour la lettre : `prenom`, `nom`, `coordonnees`, `entreprise`, `lieu_date`, `objet`,
`paragraphes`, `signature`, `couleurs`.
