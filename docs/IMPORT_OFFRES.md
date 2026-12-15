# Importer des offres trouvées dans un navigateur

Indeed, Welcome to the Jungle, LinkedIn et les sites du même genre n'ont pas d'accès autorisé pour un
candidat : ce logiciel ne les lit pas lui-même et ne les moissonne pas. En revanche, des offres consultées
dans un navigateur, par toi ou par ton agent personnel, peuvent entrer dans le circuit normal par un fichier
JSON : dédoublonnage, jugement en lot, ton tri, puis un dossier complet (CV, lettre, mail, fiche) seulement
pour les offres que tu gardes. Rien n'est envoyé.

## Comment faire

1. Dans « Mes candidatures », bouton **Ajouter une offre**, choisis le fichier `.json`, puis
   **Avoir l'avis de Claude**. Tu peux aussi glisser le fichier JSON sur la page « Mes candidatures ».
2. L'assistant dit combien d'offres sont nouvelles, déjà vues, en doublon ou écartées d'emblée
   (poste senior, offre fermée, résidence exigée hors de France), toujours avec la raison.
3. Les nouvelles sont jugées comme celles de la recherche. Les retenues arrivent dans ton **Tri**,
   avec la mention « Indeed (trouvée dans le navigateur) », « Welcome to the Jungle (trouvée dans le
   navigateur) », etc.

Réimporter le même fichier ne crée rien : une offre déjà vue n'est jamais jugée deux fois. Les paramètres
de suivi des liens (`utm_…`, `fbclid`…) sont retirés avant de comparer.

## Format du fichier

```json
{
  "version": 1,
  "source": "Indeed",
  "offres": [
    {
      "titre": "Alternance administrateur systèmes et réseaux",
      "entreprise": "Exemple Industrie",
      "ville": "Le Havre",
      "contrat": "alternance",
      "url": "https://fr.indeed.com/viewjob?jk=exemple",
      "description": "Le texte complet de l'offre, copié depuis la page : missions, profil cherché, rythme d'alternance, date de début…",
      "date_publication": "2026-12-10",
      "debut": "janvier 2027"
    }
  ]
}
```

| Champ | Obligatoire | Notes |
|---|---|---|
| `titre` | oui | L'intitulé exact de l'offre. |
| `description` | oui | Le texte de l'offre, aussi complet que possible (50 caractères au moins). C'est lui qui est jugé, puis qui sert à adapter le CV et la lettre. |
| `url` | oui | Le lien de l'offre d'origine, en `https://`. Il sert à la retrouver et à reconnaître les doublons. |
| `entreprise` | non | Le nom exact. Sans lui, l'offre entre « À identifier » et l'IA le cherchera en rédigeant. |
| `ville` | non | Ville du poste, telle qu'écrite dans l'offre (« 76600 Le Havre », « Rouen (76) »…). Elle sert à calculer la distance : au-delà du rayon réglé dans « Rechercher des offres », l'offre est écartée avec sa raison. Introuvable (télétravail…) : gardée sans distance. |
| `contrat` | non | `alternance` (ou `apprentissage`), `stage`, `cdi`, `cdd`. Inconnu ou absent : Claude en juge. |
| `source` | non | Le site d'origine, pour tout le fichier ou par offre : `Indeed`, `Welcome to the Jungle`, `HelloWork`… |
| `id_externe` | non | L'identifiant de l'offre chez le site, s'il est connu : il stabilise la reconnaissance des doublons. |
| `date_publication` | non | Au format `2026-12-10`. |
| `debut` | non | Date ou période de début, telle qu'écrite : « janvier 2027 ». |
| `ouverte` | non | `false` si l'offre est déjà fermée : elle sera écartée avec sa raison, sans jugement. |

Une simple liste d'offres (`[ {...}, {...} ]`) ou une offre seule sont aussi acceptées.
100 offres au plus par fichier.

## Règles pour qui prépare le fichier

- **Copier ce qui est écrit, ne rien inventer** : ni entreprise, ni ville, ni date, ni mission absente de la page.
- **La description complète vaut mieux qu'un résumé** : le jugement et l'adaptation du CV en dépendent.
- **Le lien d'origine, toujours** : sans lui, impossible de vérifier que l'offre est encore ouverte.
- **Aucune donnée personnelle dans le fichier** : ni ton nom, ni ton téléphone, ni tes identifiants.
  Le fichier ne contient que des offres publiques.
- Le fichier est validé en entier avant l'import : une offre invalide refuse tout le fichier,
  sans import partiel, avec le numéro de l'offre fautive.
