# À intégrer dans le design : configuration en un bouton et statuts automatiques

Le serveur fait déjà tout ce qui est décrit ici ; il manque seulement l'interface. Garde le style actuel
(épuré, façon macOS, tons pastel). Les routes et formats exacts sont dans `API_attendue_par_l_interface.md`
(section « Configuration en un bouton » et « Statuts automatiques »).

## 1. Écran « Configuration » (dans Réglages, et affiché d'office tant que `pret` est faux)

Une liste d'étapes (`GET /api/configuration` → `etapes`), une carte par étape, dans cet ordre :
pastille d'état (`ok` vert doux, `attention` ambre doux, `a_faire` gris), `titre`, `detail` en petit gris,
et un bouton à droite selon l'`id` :

| id | Bouton | Ce qu'il fait |
|---|---|---|
| `profil` | **Préparer mon profil** | ouvre l'écran Profil (point 2) |
| `cle_lba` | **Obtenir ma clé** | ouvre `lien` dans le navigateur, puis montre un champ « Colle ta clé ici » + **Enregistrer** → `PUT /api/configuration/cle-lba {cle}` ; afficher `message` ou l'erreur |
| `ia` | **Choisir et tester mon IA** | ouvre l'écran IA existant |
| `navigateur` | (aucun, ou lien « Installer Chrome » si `lien`) | |
| `modele_cv` | **Choisir mon modèle de CV** | ouvre la galerie (point 3) |

En haut : « Tout est prêt » quand `pret` est vrai, sinon « Encore N étape(s) ».
Bouton secondaire : **Ouvrir mes documents** (affiche le chemin `dossier_documents` à copier).

## 2. Écran « Mon profil » (formulaire, aucun YAML)

- `GET /api/profil` → `profil` (objet), `manques` (phrases), `brouillon` (objet ou null).
- Bandeau en haut si `manques` n'est pas vide : la liste, en ambre doux.
- Bouton principal **Préparer mon profil depuis mon CV** → `POST /api/profil/brouillon` :
  - réponse avec `brouillon` : l'afficher **à relire** dans le formulaire (mise en évidence des champs valant
    `A_COMPLETER`), avec **Enregistrer ce profil** (→ `PUT /api/profil {profil}`) et **Annuler** ;
  - réponse avec `consigne` (mode copier-coller) : la montrer avec **Copier la demande**, puis un bouton
    **J'ai fini** qui relit `GET /api/profil` (le brouillon apparaît dans `brouillon`).
  - Pendant l'appel (jusqu'à une minute) : « Lecture de ton CV… ».
- Le formulaire, par sections repliables : Identité · Ce que je cherche (contrats, rythme, ville, codes métiers,
  niveau, **orientations** : libellé + mots-clés en étiquettes + « intérêt ») · Formations · Expériences
  (missions en liste, case « confidentiel ») · Projets (faits en liste, case « en équipe » + « ma part ») ·
  Compétences (catégories + étiquettes, une catégorie « En apprentissage ») · Langues · Qualités · Loisirs.
  Ajouter / supprimer des lignes avec des boutons « + » discrets. **Enregistrer** → `PUT /api/profil`.
- Phrase d'aide : « Rien n'est inventé : ce qui manque reste “à compléter”, à toi de le remplir. »

## 3. Galerie « Modèle de CV »

`GET /api/modeles-cv` → `[{id, nom, choisi, apercu_url}]`. Une carte par modèle avec l'aperçu PDF
(`apercu_url`, fait avec le vrai profil), le `nom`, et **Choisir** (→ `PUT /api/modele-cv {id}`) ; le modèle
`choisi` porte une coche. L'aperçu met quelques secondes à se fabriquer : afficher « Aperçu en cours… ».

## 4. Statuts automatiques : ce que l'interface doit refléter

- **Jugement** : si `GET /api/configuration` → `ia_automatique` est vrai, **masquer** la carte « Jugement par
  Claude » (les offres sont jugées seules après chaque recherche) ; à la place, une ligne discrète
  « Les nouvelles offres sont jugées automatiquement ».
- **Garder** : le message renvoyé devient « Dossier créé, rédaction en cours » ; le dossier passe seul de
  « En attente de Claude » à « À relire ». Rafraîchir `GET /api/dossiers` toutes les 10 secondes tant qu'au
  moins un dossier est `attente_claude` et que l'IA est automatique.
- **Envoyé ?** : dans `GET /api/dossiers`, `envoi_a_confirmer: true` = le mail a été ouvert dans la messagerie.
  Afficher sur ce dossier un petit bandeau « As-tu envoyé ta candidature ? » avec **Oui, c'est envoyé**
  (→ statut `envoye`) et **Pas encore** (ferme le bandeau jusqu'au prochain chargement).
- **Suivi** : dans `GET /api/suivi`, `a_relancer: true` → pastille ambre « À relancer » sur la ligne.
  Les candidatures sans réponse depuis 6 semaines passent seules en `cloturee`.
- **Offre plus en ligne** : l'écart « L'offre n'est plus en ligne… » arrive en premier dans `ecarts` : le montrer
  comme les autres écarts (avertissement ambre), rien d'autre à faire.

## 5. Déjà ajouté dans index.html (à garder dans ta prochaine version)

Ces éléments ont été ajoutés directement dans `index.html` ; garde-les (tu peux les restyler) :
- **Configuration > « Sources d'offres »** : sous la liste d'étapes, une ligne par source (`GET /api/sources`) avec
  pastille, nom, description, détail, bouton « Obtenir ma clé » / « Changer ma clé » (ouvre `inscription` et déplie un
  champ par clé + « Vérifier et enregistrer » → `PUT /api/sources/{id} {cles}`) et un interrupteur (`{actif}`).
  Puis une carte « Pages carrières suivies » : liste (nom · outil, « Retirer ») + champ adresse + champ nom + « Ajouter »
  (`/api/carrieres`).
- **Mention de la source** : « · via Adzuna » (lien vers `source_lien`) sur chaque offre affichée — obligatoire pour Adzuna.
- **Tri > Candidatures spontanées** : lien « Écarter toutes les candidatures spontanées (N) » sous « Annuler le dernier
  choix », avec confirmation (`POST /api/tri/entreprises/rejeter-tout`).
- **Configuration > « Ta boîte mail (pour l'envoi groupé) »** : adresse, mot de passe d'application (champ masqué),
  serveur / port / mails par jour, « Vérifier et enregistrer » (`PUT /api/envoi/config`), lien « Créer un mot de passe
  d'application » (Gmail, iCloud), « Oublier le mot de passe » (`DELETE /api/envoi/config`).
- **Mes candidatures > bloc « Candidatures spontanées »** en tête de liste (tous les onglets) : texte d'aide, bouton
  « Envoyer les N candidature(s) spontanée(s) » (`GET /api/envoi/apercu`) qui fait apparaître la question avec la liste
  « entreprise → adresse » et deux boutons **Oui, envoyer** (`POST /api/envoi`) / **Non** ; puis progression
  (`GET /api/envoi/progres` toutes les 3 s) et erreurs ; en dessous, en petit, celles qui ne sont pas prêtes et pourquoi.
  Uniquement les candidatures spontanées : les candidatures à une offre gardent l'envoi par la messagerie.
  Sans boîte configurée, le bouton devient « Configurer ma boîte mail ».
