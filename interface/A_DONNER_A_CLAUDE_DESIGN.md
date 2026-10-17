# Ajouts à intégrer dans le design de l'assistant de candidature

Ces ajouts existent déjà dans l'export actuel (`index.html` et `api.js`), mais ils ont été faits à la main.
Merci de les intégrer au design source pour qu'ils ne disparaissent pas au prochain export.
Garde le style actuel : épuré, façon macOS, tons pastel, aucune décoration en plus.

## 1. Carte de consommation de l'IA dans la barre latérale (générique, pour toutes les IA)

**Où :** en bas de la barre latérale, juste au-dessus de « Réglages », après l'espace flexible.

**Tout vient de `carte` dans `GET /api/usage`** : la carte ne connaît aucune IA en particulier.
- titre : `carte.titre` (petit, en gras), par exemple « Abonnement Claude », « API Mistral », « Ollama (sur ton Mac) » ;
- pour chaque élément de `carte.jauges` : une ligne `libelle` avec `pct` + « % » aligné à droite, puis une fine jauge
  (6 px de haut, coins arrondis), qui passe en ambre doux si `alerte` est vrai ;
- chaque texte de `carte.lignes`, en petit gris, l'un sous l'autre ;
- si `carte.actualiser` n'est pas `null` : un bouton texte discret avec ce libellé (ex. « Mettre à jour (≈ 400 tokens) »),
  qui devient « Mesure en cours… » pendant l'appel `POST /api/usage/actualiser`, puis on relit `GET /api/usage`.

**Quand recharger :** au chargement, après chaque rédaction, chaque tri, chaque rafraîchissement des dossiers,
et après l'enregistrement ou le test de la connexion à l'IA (la carte change avec l'IA choisie).

## 2. Coût estimé avant de lancer Claude

- **Sous le texte de la carte « Lancer la rédaction »** (mode automatique) : une ligne en gris, 12,5 px :
  « Coût estimé : ~9 800 tokens (≈ 1,9 % de ta session) ».
- **Sous le titre de la carte « Jugement par Claude »** : la même ligne, avec l'estimation du jugement.
- Les tokens sont formatés à la française (espace pour les milliers), et le pourcentage avec une virgule.
- La partie « (≈ … % de ta session) » n'apparaît que si `pct_session` n'est pas `null`.
- La ligne entière disparaît si `tokens` vaut 0.

**Données :** `estimation.redaction` et `estimation.jugement` dans la réponse de `GET /api/usage`.

## 3. Format de l'API

```json
GET /api/usage
{ "carte": { "titre": "Abonnement Claude",
             "jauges": [ { "libelle": "Session (5 h)", "pct": 49, "alerte": false }, { "libelle": "Semaine", "pct": 29, "alerte": false } ],
             "lignes": [ "Session : repart à zéro à 16 h 50. Semaine : jeudi 22 octobre. Mesuré à 12 h 49.",
                         "Utilisés par l'assistant : 18 200 tokens aujourd'hui, 41 500 ce mois-ci." ],
             "actualiser": "Mettre à jour (≈ 400 tokens)", "limite_atteinte": false },
  "session_pct": 43, "session_fin": "2026-10-17T16:50", "semaine_pct": 28, "semaine_fin": "2026-10-22T14:00",
  "limite_atteinte": false, "mesure_le": "2026-10-17T12:45",
  "estimation": {
    "redaction": { "dossiers": 2, "tokens": 9800, "pct_session": 1.9, "base": "moyenne de 3 rédaction(s) mesurée(s)" },
    "jugement":  { "offres": 5, "tokens": 2100, "pct_session": 0.4 } } }

POST /api/usage/actualiser  → même forme (avec "carte"), sans "estimation"
```

Dans `api.js`, ajouter à `window.API` :

```js
usage: {
  get: () => request('GET', '/api/usage'),
  actualiser: () => request('POST', '/api/usage/actualiser'),
},
```

Et dans le mode démo, renvoyer l'exemple ci-dessus pour ces deux routes.
