# Consigne : juger un lot d'offres (Mode A)

Lis **uniquement** `donnees/lot_a_juger.md`. Écris `donnees/jugement.json`, puis arrête-toi.
Le fichier contient une liste JSON, un objet par offre du lot, et rien d'autre :

```json
[{"n": 1, "score": 7, "raison": "Une ligne, 100 caractères max", "niveau_requis": "junior"}]
```

- `n` : le numéro de l'offre dans le lot.
- `score` de 0 à 10 : 8-10 correspond très bien (contrat, niveau junior, cœur des cibles du profil),
  6-7 jouable, 0-5 hors cible.
- `raison` : une seule ligne, factuelle, qui justifie le score.
- `niveau_requis` : `junior`, `confirmé` ou `senior`.

Juge d'après le profil du lot : ses lignes « Bon signe » et « Mauvais signe » priment.
Pas de texte autour du JSON.
