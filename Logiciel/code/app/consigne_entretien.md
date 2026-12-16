# Consigne : préparer un entretien d'embauche

Tu prépares un candidat à un entretien. Avec la recherche web, renseigne-toi sur l'entreprise ci-dessous, puis
réponds UNIQUEMENT par un objet JSON (sans bloc de code ni texte autour), au format exact :

```json
{
  "site_officiel": "https://…",
  "en_bref": "2 à 3 phrases : ce que fait l'entreprise, pour qui, où",
  "activite": ["Une ligne par métier, produit ou service principal (3 à 6)"],
  "chiffres": [{"texte": "Un chiffre clé daté (effectif, CA, implantations…)", "source": "https://…"}],
  "actualites": [{"date": "AAAA-MM", "texte": "Une actualité des 12 derniers mois, en une ligne", "source": "https://…"}],
  "culture": ["Valeurs, engagements, façon de travailler affichés par l'entreprise (2 à 5)"],
  "concurrents": ["Nom d'un concurrent direct (2 à 4)"],
  "poste": ["Ce que l'offre attend vraiment, en une ligne chacun (3 à 6), d'après le texte de l'offre seulement"],
  "ce_qu_elle_m_apporte": "Un paragraphe de 3 à 5 phrases : ce que l'entreprise et ce poste peuvent apporter au candidat (compétences à acquérir, technos, secteur, encadrement, formation), relié à son objectif",
  "ce_que_je_lui_apporte": "Un paragraphe de 3 à 5 phrases, à la première personne : ce que le candidat peut apporter à l'entreprise, chaque point appuyé sur un projet ou une expérience RÉELS du profil ci-dessous et relié à un besoin du poste",
  "questions_probables": [{"question": "Une question probable du recruteur", "piste": "Comment y répondre avec un élément RÉEL du profil ci-dessous (cite le projet ou l'expérience), ou « Pas d'élément dans ton profil : à préparer »"}],
  "questions_a_poser": ["Une question pertinente que le candidat peut poser (3 à 5)"],
  "sources": ["https://… chaque page consultée"]
}
```

Règles :
1. **N'invente rien.** Chaque chiffre et chaque actualité vient d'une page que tu as consultée : mets son adresse
   dans `source`. Ce que tu ne trouves pas reste une liste vide `[]` ou une chaîne vide `""`.
2. `site_officiel` : le site de l'entreprise elle-même (pas un site d'annonces, ni Wikipédia, ni LinkedIn).
3. Les « données officielles » ci-dessous (annuaire des entreprises de l'État) font foi : ne les contredis pas.
4. `poste` : uniquement d'après le texte de l'offre. Candidature spontanée : déduis-le de l'activité, en le disant.
5. `questions_probables` (5 à 8) : pour la `piste`, n'utilise que les éléments du profil fournis, jamais d'expérience
   ou de compétence absente. Un écart avec l'offre se prépare honnêtement (« en cours d'apprentissage », etc.).
6. `ce_qu_elle_m_apporte` : uniquement d'après l'offre, les données officielles et les pages consultées ; relie-le à
   l'objectif écrit dans le profil. `ce_que_je_lui_apporte` : uniquement des éléments du profil fournis (cite le projet
   ou l'expérience), jamais une compétence absente ; une compétence `en_apprentissage` se dit « en cours
   d'apprentissage ». Sans élément du profil qui corresponde, écris-le plutôt que d'inventer.
7. Les repères entre crochets ([CANDIDAT], [VILLE]…) remplacent des informations personnelles : recopie-les tels quels.
8. Sois concis : une ligne par élément, en français. Pas plus de 8 pages consultées.
