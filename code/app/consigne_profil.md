# Consigne : préparer un brouillon de profil

À partir des documents recopiés ci-dessous (le CV de la personne et/ou son questionnaire), écris son profil
au format YAML du modèle fourni, puis arrête-toi. Réponds UNIQUEMENT par le YAML, sans bloc de code ni texte autour.

Règles :
1. **N'invente rien.** Chaque information vient des documents. Ce qui manque s'écrit `A_COMPLETER`.
   Pas de dates, chiffres, outils, entreprises ou missions qui ne sont pas écrits.
2. Garde exactement la structure et les noms de champs du modèle. Les `id` sont courts, en minuscules, sans espace
   (ex. `stage_dupont`, `projet_meteo`) ; les projets citent les `id` d'orientations (`angles`) qui existent.
3. `recherche.angles` : une orientation par métier visé que la personne indique (sinon celui que son CV vise
   clairement), avec 5 à 15 `mots_cles` qu'on trouverait dans une offre de ce métier, et un `interet` court
   (« le développement web », « la cybersécurité »…).
4. `competences` : regroupe en catégories courtes (`developpement`, `systemes`, `reseaux`, `outils`…) ; ce que la
   personne dit apprendre va dans `en_apprentissage`, jamais ailleurs.
5. `missions` et `faits` : phrases courtes et concrètes, reprises des documents.
6. Ne mets aucun commentaire.
