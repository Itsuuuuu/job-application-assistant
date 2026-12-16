# Mes projets

Ce dossier est la **base de tous tes projets** (école, perso, entreprise, hackathon…). Pour chaque offre,
l'assistant choisit lui-même les plus pertinents (ceux qui partagent le plus de mots avec l'offre, les
technos comptant double), puis l'IA garde les 2 à 4 meilleurs pour le CV et la lettre.

## Ajouter un projet

- **Le plus simple** : dans l'assistant, « Mon profil » > section Projets > « + Ajouter ».
- **Ou à la main** : copie `_exemple.yaml`, renomme-le (ex. `site_vitrine.yaml`), remplis-le, enregistre.
  Au lancement suivant, il est lu puis **chiffré** comme le reste de tes données : ensuite, modifie-le
  depuis « Mon profil ».

## Les champs

| Champ | Obligatoire | Exemple |
|---|---|---|
| `id` | non (sinon le nom du fichier) | `site_vitrine` |
| `nom` | **oui** | `Site vitrine pour une boulangerie` |
| `faits` | **oui** | une ligne par fait réel : ce que tu as fait, avec quoi, le résultat |
| `technos` | conseillé | `[Python, Flask, Docker]` : servent à choisir le projet pour une offre |
| `periode` | non | `2025` |
| `contexte` | non | `école`, `personnel`, `entreprise`, `hackathon` |
| `angles` | non | orientations de ton profil (ex. `[reseaux_cyber]`) ; vide = toutes |
| `lien` | non | dépôt GitHub, démo |
| `travail_en_equipe` / `ma_part` | non | si c'était à plusieurs : ta part exacte |

## Bien écrire un fait (c'est ce qui rend le CV et la lettre convaincants)

L'IA n'a le droit d'écrire que tes faits : plus ils sont précis, plus tes phrases sont fortes.
Une ligne = **un verbe d'action + ce que tu as fait + avec quoi + le résultat**.

| Faible | Fort |
|---|---|
| Travail sur un site web | Développé un site de 5 pages en HTML/CSS, mis en ligne et suivi avec Google Analytics |
| Participation à un projet réseau | Configuré 3 VLAN et un pare-feu pfSense pour isoler le réseau des invités |
| Script Python | Automatisé l'export des rapports en Python : 2 h de travail manuel en moins par semaine |

Un chiffre réel (durée, volume, nombre d'utilisateurs, note) vaut mieux qu'un adjectif. Pas de chiffre ? Dis ce
qui a été livré (« mis en production », « présenté au jury », « utilisé par l'équipe »).

**Règle n°1 : n'écris que ce qui est vrai.** Le CV ne contiendra jamais rien d'autre que ces faits.

Les fichiers qui commencent par `_` (comme `_exemple.yaml`) sont ignorés.
