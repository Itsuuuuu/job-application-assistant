# Ajouts à intégrer dans le design de l'assistant de candidature

Ces ajouts existent déjà dans l'export actuel (`index.html` et `api.js`), mais ils ont été faits à la main.
Merci de les intégrer au design source pour qu'ils ne disparaissent pas au prochain export.
Garde le style actuel : épuré, façon macOS, tons pastel, aucune décoration en plus.

## 1. Carte « Abonnement Claude » dans la barre latérale

**Où :** en bas de la barre latérale, juste au-dessus de « Réglages », après l'espace flexible.

**Contenu :**
- titre « Abonnement Claude » (petit, en gras) ;
- ligne « Session (5 h) » avec le pourcentage aligné à droite, puis une fine jauge (6 px de haut, coins arrondis) ;
- ligne « Semaine » avec son pourcentage, puis une seconde jauge ;
- la jauge passe en ambre doux quand elle atteint 80 % ou plus ;
- en petit gris : « Session : repart à zéro à 16 h 50. Semaine : jeudi 22 octobre. Mesuré à 12 h 45. »
  (préfixer « Limite atteinte. » si `limite_atteinte` est vrai) ;
- un bouton texte discret « Mettre à jour (≈ 400 tokens) », qui devient « Mesure en cours… » pendant l'appel ;
- tant qu'aucune mesure n'existe (pas de `session_pct`), afficher à la place des jauges :
  « Pas encore mesuré : la jauge se remplit à la première rédaction, ou avec « Mettre à jour ». »

**Données :**
- `GET /api/usage` au chargement, puis après chaque rédaction, chaque tri et chaque rafraîchissement des dossiers ;
- `POST /api/usage/actualiser` au clic sur « Mettre à jour », puis relire `GET /api/usage`.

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
{ "session_pct": 43, "session_fin": "2026-10-17T16:50", "semaine_pct": 28, "semaine_fin": "2026-10-22T14:00",
  "limite_atteinte": false, "mesure_le": "2026-10-17T12:45",
  "estimation": {
    "redaction": { "dossiers": 2, "tokens": 9800, "pct_session": 1.9, "base": "moyenne de 3 rédaction(s) mesurée(s)" },
    "jugement":  { "offres": 5, "tokens": 2100, "pct_session": 0.4 } } }

POST /api/usage/actualiser  → même forme, sans "estimation"
```

Dans `api.js`, ajouter à `window.API` :

```js
usage: {
  get: () => request('GET', '/api/usage'),
  actualiser: () => request('POST', '/api/usage/actualiser'),
},
```

Et dans le mode démo, renvoyer l'exemple ci-dessus pour ces deux routes.
