# Consigne : juger un lot d'offres (Mode A)

Le lot d'offres est recopié à la suite de cette consigne (le fichier `lot_a_juger.md` est chiffré : ne le cherche pas).
Réponds par une liste JSON (en copier-coller, écris-la dans `code/donnees/jugement.json`, puis arrête-toi). Elle contient un objet par offre du lot, et rien d'autre :

```json
[{"n": 1, "score": 14.5, "raison": "Une ligne, 100 caractères max", "niveau_requis": "junior"}]
```

- `n` : le numéro de l'offre dans le lot.
- `score` : note sur 20, demi-points autorisés. 14 à 20 : vraiment pertinente (contrat, niveau junior,
  cœur des cibles du profil) ; 10 à 13,5 : pertinente ; moins de 10 : peu pertinente.
- `raison` : une seule ligne, factuelle, qui justifie le score.
- `niveau_requis` : `junior`, `confirmé` ou `senior`.
  Un stage ou une alternance s'adresse à un étudiant : `junior`, même si l'intitulé dit « Ingénieur » ou
  « Développeur » (c'est le diplôme ou le métier préparé, pas une exigence d'expérience).

Juge d'après le profil du lot : ses lignes « Bon signe » et « Mauvais signe » priment. Toutes ses cibles comptent
comme cœur de cible : une offre junior dans l'une d'elles peut avoir 14 ou plus. Un domaine présenté comme centre
d'intérêt ou bonus ajoute des points quand l'offre le touche, mais son absence n'en retire pas.
Pas de texte autour du JSON.
