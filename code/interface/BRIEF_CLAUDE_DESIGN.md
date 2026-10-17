# Brief pour Claude Design : interface de l'assistant de candidature

## Contexte
Application **locale** (sur mon Mac, dans le navigateur) qui m'aide à chercher des alternances et stages en informatique,
à trier les offres, puis à relire les dossiers de candidature (CV, lettre, mail) préparés pour moi.
La logique existe déjà en Python. Tu conçois **uniquement l'interface**, qui parlera à ce code par une petite API locale (décrite plus bas).

Principe absolu : **je garde le dernier mot, rien n'est jamais envoyé automatiquement.** Aucun bouton « Envoyer ».

## Style
- **Épuré, dans l'esprit des Human Interface Guidelines d'Apple** (macOS) : beaucoup d'espace, hiérarchie claire, rien de décoratif.
- Police système : `-apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif`.
- **Couleurs claires en tons pastel, jamais éblouissantes** :
  - fond de fenêtre blanc cassé chaud (ex. `#F7F6F3`), cartes blanches légèrement surélevées (ombre très douce) ;
  - **une seule couleur d'accent pastel** (ex. bleu poudré `#A9C7E8` ou sauge `#B8D8C2`) pour l'élément actif et le bouton principal ;
  - pastels sémantiques discrets : vert doux = gardé / validé, pêche = peut-être / à relire, rose poudré = rejeter / supprimer, ambre doux = avertissement ;
  - **le texte reste foncé** (`#1D1D1F`, secondaire `#6E6E73`) pour garder un bon contraste (WCAG AA) : le pastel sert aux fonds et aux accents, pas au texte.
- Coins arrondis 10 à 12 px, grille de 8 px, transitions courtes et sobres.
- **Mode sombre** bienvenu : mêmes pastels, désaturés, sur fond gris anthracite (pas noir pur).
- Icônes fines style SF Symbols (trait), seulement là où elles aident.

## Navigation : un menu vraiment minimal
Barre latérale étroite et translucide (style macOS), **4 entrées seulement**, chacune avec un compteur discret :
1. **Recherche**
2. **Tri** (compteur : offres + entreprises à trier)
3. **Dossiers** (compteur : dossiers à relire)
4. **Réglages** (icône engrenage, en bas)

Pas de sous-menus. Les variantes se font avec un **contrôle segmenté** en haut de l'écran (style macOS).

## Écran 1 : Recherche
- Formulaire court, sur une carte :
  - **Contrats** (cases : Alternance, Stage, CDI) ;
  - **Disponibilité** (champ texte **obligatoire**, ex. « dès janvier 2027 ») : impossible de lancer sans elle ;
  - **Ville** et **Rayon** (curseur en km) ;
  - **Mots-clés** (facultatif, séparés par des virgules) ;
  - « Options avancées » repliées : ancienneté max (jours), codes métiers ROME, niveau de diplôme.
- Bouton principal : **Lancer la recherche**. Pendant l'appel : indicateur discret.
- Résultat sous forme de bilan lisible : « 12 vues · 3 déjà connues · 4 écartées · 5 nouvelles offres · 32 entreprises ».
  Lien « Voir les écartées » (liste avec la raison en une ligne de chaque offre écartée).
- Encart **« Jugement par Claude »** quand des offres attendent d'être jugées :
  - texte : « 5 offres à juger » ;
  - bouton **Préparer le jugement** → affiche une phrase à copier ;
  - bouton **Copier la consigne pour Claude Code** (copie dans le presse-papiers + petit toast « Copié ») ;
  - bouton **Importer le jugement** → bilan « 3 retenues · 2 écartées ».
- Petit lien secondaire : **Ajouter une offre à la main** (feuille modale : texte de l'offre, entreprise, poste, lien).

## Écran 2 : Tri
- Contrôle segmenté en haut : **Offres** | **Candidatures spontanées**.
- **Une carte à la fois**, grande et aérée, avec compteur « 12 restantes ».
  - Offre : titre, entreprise, ville + distance, type de contrat, **score /10** (pastille douce), **raison en une ligne**,
    3 lignes de description, lien « Voir l'offre ».
  - Entreprise (candidature spontanée) : nom, activité, adresse + distance, taille, lien « Voir la page ».
- Trois boutons bien visibles sous la carte : **Garder** (vert doux), **Peut-être** (pêche), **Rejeter** (rose poudré).
- Raccourcis clavier affichés discrètement : **G / P / R**, **⌘Z** pour **Annuler le dernier choix** (bouton texte aussi).
- Après « Garder » : toast « Dossier créé » (ou « Plafond du jour atteint, préparé demain »).
- État vide : illustration très simple + « Tout est trié ».

## Écran 3 : Dossiers (validation)
- Mise en page en deux colonnes :
  - **à gauche** : liste des dossiers (entreprise, poste, pastille de statut, petite icône ⚠ s'il y a des écarts),
    avec un filtre segmenté **À traiter** | **Validés** | **Envoyés** | **Supprimés** ;
  - **à droite** : le dossier sélectionné, avec des **onglets** : **Fiche** · **CV** · **CV ATS** · **Lettre** · **Mail**.
- Statuts (libellés en français) : En attente de Claude · À générer · À relire · Modifié · Validé · Envoyé · Supprimé.
- Bandeau en haut de la liste quand des dossiers attendent Claude : « 2 dossiers attendent la rédaction » +
  bouton **Copier la consigne pour Claude Code**.
- Onglet **Fiche** : entreprise, poste, lien, contact, disponibilité, missions, et un **encadré ambre doux « Écarts avec ton profil »**
  bien visible quand il y en a.
- Onglets **CV** / **CV ATS** : aperçu du PDF intégré.
- Onglet **Lettre** : texte **modifiable directement**, bouton **Enregistrer** (puis la lettre PDF est régénérée).
- Onglet **Mail** : destinataire, objet, texte modifiables ; boutons **Copier le mail** et **Ouvrir dans la messagerie**
  (rappel discret : « Pense à joindre cv.pdf et lettre.pdf »).
- Actions du dossier (barre d'outils sobre en haut à droite) : **Générer**, **Valider**, **Marquer comme envoyé**, **Supprimer**.
  « Supprimer » demande confirmation et précise : « Aucun fichier n'est effacé ».

## Écran 4 : Réglages
Carte simple : **seuil de score** (curseur 0 à 10, défaut 6), **offres jugées par jour** (50), **dossiers par jour** (5).
En dessous, un **bilan** en chiffres : jugées, retenues, écartées, gardées, dossiers créés, dossiers générés.

## Notification (pour plus tard)
Message court : « 3 candidatures prêtes à relire », qui ouvre l'écran Dossiers.

## Ce que j'attends de toi
- Une **application web d'une seule page** (HTML, CSS, JavaScript ; React accepté) qui fonctionne dans le navigateur.
- **Tous les appels au serveur regroupés dans un seul fichier `api.js`**, avec un **mode démo** (données d'exemple ci-dessous)
  pour que je puisse cliquer partout sans le serveur. Je brancherai ensuite le vrai serveur Python.
- Textes de l'interface en **français**, tutoiement.
- Responsive : utilisable sur une fenêtre de 1280 px comme sur un écran de portable de 13 pouces.

## API locale à appeler (le serveur Python sera fait ensuite)
Toutes les réponses sont en JSON. Erreurs : `{"erreur": "message lisible"}` avec un code HTTP 4xx.

| Action | Requête | Réponse |
|---|---|---|
| Paramètres de la dernière recherche | `GET /api/recherche` | `{types_contrat, disponibilite, ville, rayon_km, mots_cles, age_max_jours, romes, niveau_diplome}` |
| Lancer la recherche | `POST /api/recherche` (mêmes champs) | `{vues, deja_connues, ecartees, nouvelles, entreprises, erreurs: []}` |
| Offres écartées | `GET /api/ecartees` | `[{id, titre, entreprise, raison}]` |
| Ajouter une offre à la main | `POST /api/offre-manuelle` `{texte, entreprise, poste, lien}` | `{dossier, consigne}` |
| Préparer le jugement | `POST /api/jugement/preparer` | `{nombre, consigne}` |
| Importer le jugement | `POST /api/jugement/importer` | `{retenues, ecartees, fermees, oubliees, erreurs: []}` |
| Offres à trier | `GET /api/tri/offres` | `[{id, titre, entreprise, ville, distance_km, contrat, score, raison, resume, lien, statut}]` |
| Entreprises à trier | `GET /api/tri/entreprises` | `[{id, nom, activite, adresse, distance_km, taille, site, url, statut}]` |
| Décider | `POST /api/tri/decision` `{id, decision: "garder" \| "rejeter" \| "peut_etre"}` | `{messages: []}` |
| Annuler le dernier choix | `POST /api/tri/annuler` | `{message}` |
| Liste des dossiers | `GET /api/dossiers` | `[{id, entreprise, poste, type, statut, ecarts: [], lien}]` |
| Consigne de rédaction | `GET /api/dossiers/consigne` | `{nombre, consigne}` |
| Détail d'un dossier | `GET /api/dossiers/{id}` | `{fiche_markdown, lettre, mail: {destinataire, objet, corps}, cv_url, cv_ats_url, statut, ecarts}` |
| Générer les documents | `POST /api/dossiers/{id}/generer` | `{fichiers: [], avertissements: []}` |
| Enregistrer la lettre | `PUT /api/dossiers/{id}/lettre` `{texte}` | `{ok: true}` |
| Enregistrer le mail | `PUT /api/dossiers/{id}/mail` `{destinataire, objet, corps}` | `{ok: true}` |
| Lien messagerie | `GET /api/dossiers/{id}/mailto` | `{lien}` |
| Changer le statut | `POST /api/dossiers/{id}/statut` `{statut: "valide" \| "envoye" \| "supprime" \| "a_relire"}` | `{ok: true}` |
| Réglages | `GET /api/reglages`, `PUT /api/reglages` `{seuil, max_jugees_par_jour, max_dossiers_par_jour}` | idem |
| Bilan | `GET /api/bilan` | `{jugees, retenues, ecartees_claude, gardees, dossiers_crees, dossiers_generes}` |

Valeurs de `statut` d'un dossier : `attente_claude`, `a_generer`, `a_relire`, `modifie`, `valide`, `envoye`, `supprime`.

## Données d'exemple pour le mode démo
```json
{
  "offre": {"id": "la_bonne_alternance:6ac6", "titre": "Administrateur·rice Systèmes et Réseaux", "entreprise": "JP Énergie Environnement",
            "ville": "14000 Caen", "distance_km": 50.3, "contrat": "alternance", "score": 7,
            "raison": "Admin systèmes/réseaux et cyber (NIS 2) en alternance : cœur de cible, mais Caen à 50 km",
            "resume": "Intégré·e à l'équipe Informatique, vous participez à l'administration des systèmes et réseaux et aux actions de cybersécurité liées à la conformité NIS 2…",
            "lien": "https://exemple.fr/offre", "statut": "retenue"},
  "entreprise": {"id": "siret:35157713500087", "nom": "L'Autre Informatique", "activite": "Programmation informatique (62.01Z)",
                 "adresse": "51 rue d'Iéna, 76600 Le Havre", "distance_km": 0.6, "taille": "0-0", "site": "", "url": "https://exemple.fr/entreprise", "statut": "a_trier"},
  "dossier": {"id": "2026-10-16_safran_stage-developpeur-full-stack", "entreprise": "Safran", "poste": "Stage développeur full stack",
              "type": "offre", "statut": "a_relire",
              "ecarts": ["Angular, .NET et AWS demandés : en cours d'apprentissage seulement", "Bon niveau d'anglais demandé : niveau intermédiaire"]}
}
```
