# Consigne : juger un lot d'offres (Mode A)

Lis **uniquement** `code/donnees/lot_a_juger.md`. Écris `code/donnees/jugement.json`, puis arrête-toi.
Le fichier contient une liste JSON, un objet par offre du lot, et rien d'autre :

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

Juge d'après le profil du lot : ses lignes « Bon signe » et « Mauvais signe » priment.
Pas de texte autour du JSON.
