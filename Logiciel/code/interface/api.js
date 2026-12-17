/* api.js — TOUS les appels au serveur local passent par ici.
 *
 * Mode démo (par défaut) : les réponses viennent de données d'exemple en mémoire,
 * avec exactement les mêmes routes et formats que l'API Python décrite dans le brief.
 *
 * Pour brancher le vrai serveur, avant de charger ce fichier :
 *   window.API_CONFIG = { demo: false, base: 'http://127.0.0.1:8000' };
 * (ou base: '' si l'interface est servie par le même serveur).
 */
(function () {
  const cfg = Object.assign({ demo: true, base: '' }, window.API_CONFIG || {});
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const clone = (x) => JSON.parse(JSON.stringify(x));

  /* ---------- Mode réel ---------- */
  async function real(method, path, body) {
    let res;
    try {
      res = await fetch(cfg.base + path, {
        method,
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) { // le serveur ne répond pas (application fermée ou arrêtée) : ta saisie reste à l'écran
      throw new Error("L'assistant ne répond plus : relance-le (Lancer/app_mac.command), puis réessaie. Ta saisie n'est pas perdue.");
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* réponse vide */ }
    if (!res.ok) throw new Error((data && data.erreur) || 'Erreur ' + res.status);
    return liensSurs(data);
  }

  /* Un lien venu d'une offre n'est gardé que s'il est une adresse web (ou une page de l'assistant) : un
     « javascript: » serait exécuté au clic. Le serveur filtre déjà ; ceci protège aussi les données d'avant. */
  const LIENS = new Set(['lien', 'url', 'site', 'source_lien', 'site_officiel', 'source', 'inscription']);
  function liensSurs(v, cle) {
    if (typeof v === 'string') {
      const t = v.trim();
      return LIENS.has(cle) && /^[a-z][a-z0-9+.-]*:/i.test(t) && !/^https?:\/\//i.test(t) ? '' : v;
    }
    if (Array.isArray(v)) return v.map((x) => liensSurs(x, cle));
    if (v && typeof v === 'object') { const o = {}; Object.keys(v).forEach((k) => { o[k] = liensSurs(v[k], k); }); return o; }
    return v;
  }

  /* ---------- Mode démo ---------- */
  const db = {
    recherche: { types_contrat: ['alternance', 'stage'], disponibilite: '', ville: 'Le Havre', rayon_km: 50,
      mots_cles: 'réseaux, cybersécurité', domaines: ['Réseaux', 'Cybersécurité'], age_max_jours: 30, romes: 'M1810, M1805', niveau_diplome: 'Bac+3' },
    reglages: { seuil: 12, max_jugees_par_jour: 50, max_dossiers_par_jour: 5 },
    stats: { jugees: 38, retenues: 11, ecartees_claude: 27, gardees: 6, dossiers_crees: 6, dossiers_generes: 4 },
    offres: [
      { id: 'la_bonne_alternance:6ac6', titre: 'Administrateur·rice Systèmes et Réseaux', entreprise: 'JP Énergie Environnement',
        ville: '14000 Caen', distance_km: 50.3, contrat: 'alternance', score: 14,
        raison: 'Admin systèmes/réseaux et cyber (NIS 2) en alternance : cœur de cible, mais Caen à 50 km',
        resume: "Intégré·e à l'équipe Informatique, vous participez à l'administration des systèmes et réseaux et aux actions de cybersécurité liées à la conformité NIS 2…",
        lien: 'https://exemple.fr/offre', statut: 'retenue' },
      { id: 'alertes_mail:indeed:0123456789abcdef', source: 'alertes_mail', source_libelle: 'Indeed (alerte mail)', titre: 'Alternance technicien réseaux H/F', entreprise: 'Seine Télécom',
        ville: 'Le Havre (76)', distance_km: null, contrat: 'alternance', score: 15, raison: 'Réseaux en alternance au Havre, reçue par ton alerte Indeed',
        resume: 'Alerte Indeed reçue le 2026-10-17. Alternance technicien réseaux…', lien: 'https://fr.indeed.com/', statut: 'retenue' },
      { id: 'la_bonne_alternance:91d2', titre: 'Technicien·ne support et infrastructure', entreprise: 'Port Numérique Normandie',
        ville: '76600 Le Havre', distance_km: 2.1, contrat: 'alternance', score: 16.5,
        raison: 'Infrastructure et support à deux pas de chez toi, rythme 3 jours entreprise / 2 jours école',
        resume: "Vous assurez le support de niveau 2, le déploiement des postes et la supervision de l'infrastructure virtualisée (VMware, Active Directory)…",
        lien: 'https://exemple.fr/offre-2', statut: 'retenue' },
      { id: 'france_travail:77b0', titre: 'Stage développeur web', entreprise: 'Atelier Pixel',
        ville: '76000 Rouen', distance_km: 88.4, contrat: 'stage', score: 10.5,
        raison: 'Développement web pur, peu de réseau ; Rouen est loin pour un stage',
        resume: "Au sein d'une petite agence, vous développez des sites vitrines et des modules sur mesure (PHP, JavaScript). Stage de 4 à 6 mois…",
        lien: 'https://exemple.fr/offre-3', statut: 'retenue' },
      { id: 'la_bonne_alternance:c41e', titre: 'Alternance analyste SOC junior', entreprise: 'Sentinelle Cyber',
        ville: '76100 Rouen', distance_km: 86.0, contrat: 'alternance', score: 12,
        raison: 'Cybersécurité en alternance, très proche de ta cible, mais Rouen à 86 km',
        resume: "Vous participez à la surveillance des alertes, à la qualification des incidents et à la rédaction de rapports pour nos clients…",
        lien: 'https://exemple.fr/offre-4', statut: 'retenue' },
    ],
    entreprises: [
      { id: 'siret:35157713500087', nom: "L'Autre Informatique", activite: 'Programmation informatique (62.01Z)',
        adresse: "51 rue d'Iéna, 76600 Le Havre", distance_km: 0.6, taille: '0-0', site: '', url: 'https://exemple.fr/entreprise', statut: 'a_trier' },
      { id: 'siret:44021987600031', nom: 'Estuaire Réseaux', activite: 'Conseil en systèmes et logiciels informatiques (62.02A)',
        adresse: '12 quai de Southampton, 76600 Le Havre', distance_km: 1.4, taille: '6-9', site: 'https://exemple.fr/estuaire', url: 'https://exemple.fr/estuaire-fiche', statut: 'a_trier' },
      { id: 'siret:52810344200019', nom: 'Cap Data Services', activite: 'Traitement de données, hébergement (63.11Z)',
        adresse: '4 rue Jules Siegfried, 76600 Le Havre', distance_km: 1.9, taille: '20-49', site: 'https://exemple.fr/capdata', url: 'https://exemple.fr/capdata-fiche', statut: 'a_trier' },
    ],
    ecartees: [
      { id: 'e1', titre: 'Développeur Java confirmé', entreprise: 'Banque Régionale', raison: "Niveau confirmé exigé, pas d'alternance proposée", score: 6, seuil: 12, niveau_requis: 'confirmé', contrat: 'cdi' },
      { id: 'e2', titre: 'Technicien de maintenance informatique', entreprise: 'Prestige Services', raison: 'Poste à Paris, hors du rayon choisi' },
      { id: 'e3', titre: 'Alternant·e community manager', entreprise: 'Studio Marée', raison: "Hors domaine : communication, pas d'informatique" },
      { id: 'e4', titre: 'Stage data analyst', entreprise: 'Orion Analytics', raison: 'Offre déjà pourvue (fermée)' },
    ],
    dossiers: [
      { id: '2026-10-16_safran_stage-developpeur-full-stack', entreprise: 'Safran', poste: 'Stage développeur full stack', type: 'offre', statut: 'a_relire',
        ecarts: ["Angular, .NET et AWS demandés : en cours d'apprentissage seulement", "Bon niveau d'anglais demandé : niveau intermédiaire"], lien: 'https://exemple.fr/safran' },
      { id: '2026-10-15_port-numerique_technicien-support', entreprise: 'Port Numérique Normandie', poste: 'Technicien·ne support et infrastructure', type: 'offre', statut: 'a_relire',
        ecarts: [], lien: 'https://exemple.fr/offre-2' },
      { id: '2026-10-16_estuaire-reseaux_candidature-spontanee', entreprise: 'Estuaire Réseaux', poste: 'Candidature spontanée', type: 'entreprise', statut: 'attente_claude',
        ecarts: [], lien: 'https://exemple.fr/estuaire-fiche' },
      { id: '2026-10-16_jp-energie_administrateur-systemes', entreprise: 'JP Énergie Environnement', poste: 'Administrateur·rice Systèmes et Réseaux', type: 'offre', statut: 'attente_claude',
        ecarts: ['Caen à 50 km : prévoir un moyen de transport'], lien: 'https://exemple.fr/offre' },
      { id: '2026-10-14_cap-data_candidature-spontanee', entreprise: 'Cap Data Services', poste: 'Candidature spontanée', type: 'entreprise', statut: 'a_relire',
        ecarts: [], lien: 'https://exemple.fr/capdata-fiche', envoi_possible: true },
      { id: '2026-10-12_sentinelle-cyber_alternance-soc', entreprise: 'Sentinelle Cyber', poste: 'Alternance analyste SOC junior', type: 'offre', statut: 'valide',
        ecarts: [], lien: 'https://exemple.fr/offre-4', envoi_a_confirmer: true },
      { id: '2026-10-09_atelier-pixel_stage-web', entreprise: 'Atelier Pixel', poste: 'Stage développeur web', type: 'offre', statut: 'envoye',
        ecarts: [], lien: 'https://exemple.fr/offre-3' },
    ],
    details: {},
    documents: [
      { id: 'd1', nom: 'CV_2026.pdf', categorie: 'cv', taille: 184320, date: '2026-10-02', utilise: true },
      { id: 'd2', nom: 'Releve_de_notes_BTS.pdf', categorie: 'diplome', taille: 96256, date: '2026-10-02', utilise: true },
      { id: 'd3', nom: 'Projet_domotique.md', categorie: 'projet', taille: 12288, date: '2026-10-05', utilise: true },
      { id: 'd4', nom: 'Ce_que_je_vise.txt', categorie: 'objectif', taille: 2048, date: '2026-10-09', utilise: true },
    ],
    suivi: [
      { id: 's4', entreprise: 'Havre Cloud', poste: 'Stage DevOps', date_envoi: '2026-10-12', etat: 'envoyee', reponse: 'aucune', contrat: 'stage', type: 'offre', a_relancer: true },
      { id: 's1', entreprise: 'Atelier Pixel', poste: 'Stage développeur web', date_envoi: '2026-10-09', etat: 'relancee', reponse: 'aucune', contrat: 'stage', type: 'offre', a_relancer: true },
      { id: 's2', entreprise: 'Sentinelle Cyber', poste: 'Alternance analyste SOC junior', date_envoi: '2026-10-02', etat: 'entretien', reponse: 'positive', contrat: 'alternance', type: 'offre' },
      { id: 's3', entreprise: 'Normandie Systèmes', poste: 'Alternance administrateur réseaux', date_envoi: '2026-09-28', etat: 'cloturee', reponse: 'negative', contrat: 'alternance', type: 'offre' },
      { id: 's5', entreprise: 'Estuaire Réseaux', poste: '', date_envoi: '2026-09-20', etat: 'relancee', reponse: 'aucune', contrat: 'alternance', type: 'entreprise' },
      { id: 's6', entreprise: 'Port Numérique Normandie', poste: 'Technicien·ne support et infrastructure', date_envoi: '2026-09-14', etat: 'entretien', reponse: 'positive', contrat: 'alternance', type: 'offre' },
      { id: 's7', entreprise: 'Data Harbour', poste: 'Administrateur systèmes (CDI)', date_envoi: '2026-08-30', etat: 'cloturee', reponse: 'negative', contrat: 'cdi', type: 'offre' },
    ],
    ia: { fournisseur: 'claude_code', modele: '', url_base: '', mode: 'api', cle_definie: false },
    config: { profil: false, cle_lba: false, navigateur: true, modele_cv: false, dossier_documents: '/Users/toi/Assistant candidature/documents' },
    profil: {
      identite: { prenom: 'Camille', nom: 'Martin', email: 'camille.martin@exemple.fr', telephone: '06 00 00 00 00', ville: 'Le Havre', permis: true, linkedin: 'A_COMPLETER', github: 'https://github.com/exemple' },
      recherche: { contrats: ['alternance'], rythme: '2 semaines / 1 semaine', ville: 'Le Havre', codes_metiers: ['M1801', 'M1810'], niveau: 'Bac+5',
        orientations: [ { libelle: 'Administration systèmes et réseaux', mots_cles: ['linux', 'réseaux', 'supervision'], interet: 'fort' }, { libelle: 'Cybersécurité', mots_cles: ['soc', 'durcissement'], interet: 'fort' } ] },
      formations: [ { intitule: 'Master informatique (exemple)', etablissement: 'Université Exemple', debut: '2025-10', fin: 'en cours' }, { intitule: 'BTS SIO option SISR', etablissement: 'Lycée Exemple', debut: '2022', fin: '2024' } ],
      experiences: [ { poste: 'Stage technicien support', organisme: 'Mairie Exemple', debut: '2023-02', fin: '2023-04', confidentiel: false, missions: ['Mise en service de postes Windows 10 / 11', 'Support par ticketing'] } ],
      projets: [ { nom: 'Serveur Linux sécurisé', en_equipe: false, ma_part: 'A_COMPLETER', faits: ['Durcissement d\'un serveur Linux', 'Partitionnement chiffré LVM'] }, { nom: 'Maquette réseau', en_equipe: false, ma_part: '', faits: ['Topologies réseau', 'Subnetting'] } ],
      competences: { reseaux: ['TCP/IP', 'Routage (notions)', 'SSH'], securite: ['Durcissement Linux', 'LVM'], en_apprentissage: ['Kubernetes'] },
      langues: [ { langue: 'Français', niveau: 'langue maternelle' }, { langue: 'Anglais', niveau: 'intermédiaire' } ],
      qualites: ['Autonomie', 'Esprit d\'équipe', 'Curiosité'],
      loisirs: ['Musique', 'Voyage']
    },
    modeles: [ { id: 'marine', nom: 'Marine et cyan', choisi: false }, { id: 'epure', nom: 'Épuré une colonne', choisi: false }, { id: 'classique', nom: 'Classique deux colonnes', choisi: false } ],
    histo: [],
    gardesAujourdhui: 0,
    pendingJuge: 0,
  };

  function detailDe(d) {
    if (!db.details[d.id]) {
      const genere = ['a_relire', 'modifie', 'valide', 'envoye'].includes(d.statut);
      db.details[d.id] = {
        fiche_markdown:
          '## ' + d.poste + '\n\n' +
          '- **Entreprise** : ' + d.entreprise + '\n' +
          '- **Lien** : ' + d.lien + '\n' +
          '- **Contact** : recrutement@exemple.fr\n' +
          '- **Disponibilité** : dès janvier 2027\n\n' +
          '## Missions\n\n' +
          '- Participer au développement et à la maintenance des applications internes\n' +
          "- Travailler en équipe avec les référents techniques\n" +
          "- Documenter les évolutions et participer aux revues\n",
        lettre: genere
          ? 'Madame, Monsieur,\n\nÉtudiant en informatique, je souhaite rejoindre ' + d.entreprise + ' pour le poste « ' + d.poste + ' ».\n\n' +
            "Mon parcours m'a permis de développer des bases solides en développement et en administration système, et je suis très motivé pour les mettre en pratique au sein de votre équipe.\n\n" +
            "Disponible dès janvier 2027, je serais ravi d'échanger avec vous lors d'un entretien.\n\nDans l'attente de votre retour, je vous prie d'agréer, Madame, Monsieur, mes salutations distinguées."
          : '',
        mail: genere
          ? { destinataire: 'recrutement@exemple.fr', objet: 'Candidature : ' + d.poste,
              corps: 'Madame, Monsieur,\n\nVeuillez trouver ci-joint mon CV et ma lettre de motivation pour le poste « ' + d.poste + ' ».\n\nCordialement' }
          : { destinataire: '', objet: '', corps: '' },
        cv_url: genere ? '#cv' : null,
        cv_ats_url: genere ? '#cv-ats' : null,
        profil_cv: { texte: 'Étudiant en informatique, avec une forte appétence pour les réseaux. Activement à la recherche d\'un stage chez ' + d.entreprise + '.', modifie: false },
        couleurs: { primaire: '#0B3D91', secondaire: '#F28C28', source: 'site https://exemple.fr', site: 'https://exemple.fr',
          palette: { bandeau: '#07285F', accent: '#F28C28', frise: '#DA720D', fond_gauche: '#EEF0F4' } },
      };
    }
    return db.details[d.id];
  }
  const trouveDossier = (id) => {
    const d = db.dossiers.find((x) => x.id === id);
    if (!d) throw new Error('Dossier introuvable');
    return d;
  };
  const slug = (s) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

  const VILLES = [["Paris","75"],["Marseille","13"],["Lyon","69"],["Toulouse","31"],["Nice","06"],["Nantes","44"],["Montpellier","34"],["Strasbourg","67"],["Bordeaux","33"],["Lille","59"],["Rennes","35"],["Reims","51"],["Le Havre","76"],["Rouen","76"],["Saint-Étienne","42"],["Toulon","83"],["Grenoble","38"],["Dijon","21"],["Angers","49"],["Nîmes","30"],["Villeurbanne","69"],["Clermont-Ferrand","63"],["Le Mans","72"],["Aix-en-Provence","13"],["Brest","29"],["Tours","37"],["Amiens","80"],["Limoges","87"],["Annecy","74"],["Perpignan","66"],["Boulogne-Billancourt","92"],["Metz","57"],["Besançon","25"],["Orléans","45"],["Saint-Denis","93"],["Argenteuil","95"],["Mulhouse","68"],["Montreuil","93"],["Caen","14"],["Nancy","54"],["Roubaix","59"],["Tourcoing","59"],["Nanterre","92"],["Vitry-sur-Seine","94"],["Avignon","84"],["Créteil","94"],["Poitiers","86"],["Aubervilliers","93"],["Dunkerque","59"],["Asnières-sur-Seine","92"],["Versailles","78"],["Colombes","92"],["Aulnay-sous-Bois","93"],["Courbevoie","92"],["Cherbourg-en-Cotentin","50"],["Rueil-Malmaison","92"],["Pau","64"],["Champigny-sur-Marne","94"],["Antibes","06"],["Béziers","34"],["La Rochelle","17"],["Saint-Maur-des-Fossés","94"],["Cannes","06"],["Calais","62"],["Saint-Nazaire","44"],["Mérignac","33"],["Drancy","93"],["Colmar","68"],["Ajaccio","2A"],["Bourges","18"],["Issy-les-Moulineaux","92"],["Levallois-Perret","92"],["Noisy-le-Grand","93"],["Quimper","29"],["Valence","26"],["Cergy","95"],["Villeneuve-d'Ascq","59"],["Antony","92"],["Troyes","10"],["Neuilly-sur-Seine","92"],["Clichy","92"],["Pessac","33"],["Ivry-sur-Seine","94"],["Chambéry","73"],["Lorient","56"],["Niort","79"],["Sarcelles","95"],["Saint-Brieuc","22"],["Vannes","56"],["Beauvais","60"],["Cholet","49"],["Évry-Courcouronnes","91"],["Meaux","77"],["Saint-Quentin","02"],["La Seyne-sur-Mer","83"],["Hyères","83"],["Épinal","88"],["Bayonne","64"],["Montauban","82"],["Charleville-Mézières","08"],["Cagnes-sur-Mer","06"],["Laval","53"],["Arles","13"],["Albi","81"],["Brive-la-Gaillarde","19"],["Évreux","27"],["Chartres","28"],["Tarbes","65"],["Saint-Malo","35"],["Blois","41"],["Bastia","2B"],["Montélimar","26"],["Compiègne","60"],["Belfort","90"],["Châteauroux","36"],["Agen","47"],["Angoulême","16"],["Fréjus","83"],["Gennevilliers","92"],["Saint-Germain-en-Laye","78"],["Roanne","42"],["Castres","81"],["Saint-Priest","69"],["Mantes-la-Jolie","78"],["Boulogne-sur-Mer","62"],["Arras","62"],["Douai","59"],["Valenciennes","59"],["Lens","62"],["Cambrai","59"],["Maubeuge","59"],["Béthune","62"],["Saint-Omer","62"],["Abbeville","80"],["Dieppe","76"],["Fécamp","76"],["Elbeuf","76"],["Sotteville-lès-Rouen","76"],["Le Petit-Quevilly","76"],["Saint-Étienne-du-Rouvray","76"],["Bolbec","76"],["Lillebonne","76"],["Harfleur","76"],["Montivilliers","76"],["Gonfreville-l'Orcher","76"],["Yvetot","76"],["Barentin","76"],["Déville-lès-Rouen","76"],["Mont-Saint-Aignan","76"],["Bois-Guillaume","76"],["Louviers","27"],["Vernon","27"],["Bernay","27"],["Pont-Audemer","27"],["Honfleur","14"],["Lisieux","14"],["Bayeux","14"],["Vire","14"],["Falaise","14"],["Hérouville-Saint-Clair","14"],["Ifs","14"],["Alençon","61"],["Flers","61"],["Argentan","61"],["Saint-Lô","50"],["Granville","50"],["Avranches","50"],["Coutances","50"],["Le Locle","CH"],["Lausanne","CH"],["Genève","CH"],["Zurich","CH"],["Bruxelles","BE"],["Luxembourg","LU"],["Lannion","22"],["Morlaix","29"],["Landerneau","29"],["Concarneau","29"],["Lanester","56"],["Pontivy","56"],["Redon","35"],["Fougères","35"],["Vitré","35"],["Saint-Herblain","44"],["Rezé","44"],["La Roche-sur-Yon","85"],["Les Sables-d'Olonne","85"],["Saumur","49"],["Mayenne","53"],["Sablé-sur-Sarthe","72"],["La Flèche","72"],["Dreux","28"],["Vendôme","41"],["Romorantin-Lanthenay","41"],["Montargis","45"],["Pithiviers","45"],["Joué-lès-Tours","37"],["Saint-Pierre-des-Corps","37"],["Châtellerault","86"],["Cognac","16"],["Saintes","17"],["Rochefort","17"],["Royan","17"],["Périgueux","24"],["Bergerac","24"],["Libourne","33"],["Arcachon","33"],["Talence","33"],["Bègles","33"],["Mont-de-Marsan","40"],["Dax","40"],["Biarritz","64"],["Anglet","64"],["Lourdes","65"],["Rodez","12"],["Millau","12"],["Cahors","46"],["Auch","32"],["Sète","34"],["Narbonne","11"],["Carcassonne","11"],["Alès","30"],["Orange","84"],["Carpentras","84"],["Gap","05"],["Digne-les-Bains","04"],["Draguignan","83"],["Grasse","06"],["Menton","06"],["Villefranche-sur-Saône","69"],["Bourg-en-Bresse","01"],["Oyonnax","01"],["Vienne","38"],["Bourgoin-Jallieu","38"],["Échirolles","38"],["Saint-Martin-d'Hères","38"],["Aix-les-Bains","73"],["Thonon-les-Bains","74"],["Annemasse","74"],["Cluses","74"],["Mâcon","71"],["Chalon-sur-Saône","71"],["Le Creusot","71"],["Nevers","58"],["Auxerre","89"],["Sens","89"],["Beaune","21"],["Dole","39"],["Lons-le-Saunier","39"],["Montbéliard","25"],["Vesoul","70"],["Haguenau","67"],["Sélestat","67"],["Saint-Dié-des-Vosges","88"],["Thionville","57"],["Forbach","57"],["Sarreguemines","57"],["Verdun","55"],["Bar-le-Duc","55"],["Châlons-en-Champagne","51"],["Épernay","51"],["Charleville","08"],["Laon","02"],["Soissons","02"],["Creil","60"],["Senlis","60"],["Melun","77"],["Chelles","77"],["Marne-la-Vallée","77"],["Fontainebleau","77"],["Massy","91"],["Palaiseau","91"],["Orsay","91"],["Saclay","91"],["Savigny-sur-Orge","91"],["Pontoise","95"],["Saint-Ouen","93"],["Pantin","93"],["Bobigny","93"],["Bagnolet","93"],["Vincennes","94"],["Nogent-sur-Marne","94"],["Saint-Cloud","92"],["Sèvres","92"],["Puteaux","92"],["La Défense","92"],["Poissy","78"],["Les Mureaux","78"],["Rambouillet","78"],["Saint-Quentin-en-Yvelines","78"],["Guyancourt","78"],["Montigny-le-Bretonneux","78"],["Fort-de-France","972"],["Pointe-à-Pitre","971"],["Cayenne","973"],["Saint-Denis","974"],["Saint-Pierre","974"],["Nouméa","988"],["Papeete","987"]];
  async function demo(method, path, body) {
    await wait(180 + Math.random() * 220);
    let m;
    if (path === '/api/recherche' && method === 'GET') return clone(db.recherche);
    if (path === '/api/recherche' && method === 'POST') {
      if (!body || !String(body.disponibilite || '').trim()) throw new Error('Indique ta disponibilité avant de lancer la recherche.');
      db.recherche = clone(body);
      await wait(700);
      db.pendingJuge = 5;
      return { vues: 12, deja_connues: 3, ecartees: 4, nouvelles: 5, entreprises: 32, erreurs: [] };
    }
    if (path.startsWith('/api/villes')) {
      const qs = decodeURIComponent((path.split('q=')[1] || '').split('&')[0]);
      const norm = (x) => String(x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[-']/g, ' ').trim();
      const q = norm(qs);
      if (!q) return [];
      const starts = (n) => norm(n).startsWith(q);
      return VILLES.filter(([n]) => { const m = norm(n); return m !== q && (m.startsWith(q) || m.split(' ').some((w) => w.startsWith(q))); })
        .sort((x, y) => (starts(y[0]) ? 1 : 0) - (starts(x[0]) ? 1 : 0)).slice(0, 8).map(([nom, dep]) => ({ nom, dep }));
    }
    if (path === '/api/ecartees') return clone(db.ecartees);
    if ((m = path.match(/^\/api\/ecartees\/([^/]+)\/explication$/)) && method === 'POST') {
      return { consigne: null, explication: { correspond: ['Informatique, en alternance, près de chez toi (démo)'],
        manque: ['Niveau confirmé demandé : plusieurs années d\'expérience (démo)'], relecture: '',
        conclusion: 'Peu de chances sans expérience. Postule seulement si l\'offre accepte un alternant (démo).' } };
    }
    if ((m = path.match(/^\/api\/ecartees\/([^/]+)\/reprendre$/)) && method === 'POST') {
      const id = decodeURIComponent(m[1]);
      const e = db.ecartees.find((x) => x.id === id);
      if (e) {
        db.ecartees = db.ecartees.filter((x) => x.id !== id);
        db.offres.unshift({ id: 'reprise:' + id, titre: e.titre, entreprise: e.entreprise, ville: '', distance_km: null, contrat: '', score: 10.5, raison: 'Récupérée par toi après écartement', resume: '', lien: '', statut: 'retenue' });
      }
      return { ok: true };
    }
    if (path === '/api/offre-avis') {
      const titre = body.fichier && body.fichier.nom ? body.fichier.nom.replace(/\.[a-z0-9]+$/i, '').replace(/[_-]+/g, ' ') : 'Offre donnée';
      const id = 'manuelle:demo' + Date.now();
      const raison = 'Démo : alternance en informatique, compétences proches de ton profil';
      db.offres.push({ id, titre, entreprise: 'À identifier', ville: '', distance_km: null, contrat: 'alternance', score: 14,
        raison, resume: '', lien: body.lien || '', statut: 'retenue', source: 'manuelle' });
      return { id, titre, entreprise: 'À identifier', statut: 'retenue', score: 14, raison, automatique: true, consigne: null, deja_vue: false };
    }
    if (path === '/api/offres/importer') {
      return { recues: 3, nouvelles: 2, deja_vues: 1, doublons: 0, ecartees: 0, automatique: true, consigne: null,
        offres: [{ id: 'navigateur:indeed:demo', titre: 'Alternance administrateur réseaux (démo)', entreprise: 'Seine Télécom',
                   statut: 'retenue', raison: 'Démo', source: 'navigateur:indeed', score: 14 }] };
    }
    if (path === '/api/spontanees/importer') {
      return { recues: 2, nouvelles: 1, deja_connues: 1, completees: 0,
        entreprises: [{ nom: 'Port Démo', statut: 'a_trier', raison: 'nouvelle, dans le tri des candidatures spontanées', priorite: 1 }] };
    }
    if (path === '/api/offre-manuelle') {
      let ent = 'Entreprise à identifier', poste = 'Offre à analyser';
      if (body.fichier && body.fichier.nom) {
        const base = body.fichier.nom.replace(/\.[a-z0-9]+$/i, '').replace(/[_-]+/g, ' ').trim();
        if (base) poste = base.charAt(0).toUpperCase() + base.slice(1);
      } else if (body.lien) {
        const host = (body.lien.replace(/^https?:\/\//i, '').split('/')[0] || '').replace(/^www\./i, '').split('.')[0];
        if (host) ent = host.charAt(0).toUpperCase() + host.slice(1);
      }
      const id = '2026-10-16_' + slug(ent) + '_' + slug(poste);
      db.dossiers.unshift({ id, entreprise: ent, poste, type: 'offre', statut: 'attente_claude', ecarts: [], lien: body.lien || '' });
      return { dossier: id, entreprise: ent, poste, automatique: false, consigne: 'Claude, lis cette offre, identifie l\'entreprise et le poste, puis rédige le dossier « ' + id + ' ».' };
    }
    if (path === '/api/jugement/preparer') {
      return { nombre: db.pendingJuge, consigne: 'Claude, juge les ' + db.pendingJuge + ' offres en attente avec le fichier jugement_a_faire.json puis écris jugement.json.' };
    }
    if (path === '/api/jugement/importer') {
      db.pendingJuge = 0;
      db.offres.push({ id: 'demo:n1', titre: 'Alternance administrateur réseaux', entreprise: 'Seine Télécom', ville: '76600 Le Havre', distance_km: 3.2, contrat: 'alternance', score: 8,
        raison: 'Réseaux et télécoms en alternance, près de chez toi', resume: "Vous gérez les équipements réseau (routeurs, commutateurs, Wi-Fi) et accompagnez les utilisateurs…", lien: 'https://exemple.fr/n1', statut: 'retenue' });
      db.offres.push({ id: 'demo:n2', titre: 'Stage administrateur systèmes Linux', entreprise: 'Abeille Logistique', ville: '76620 Le Havre', distance_km: 5.8, contrat: 'stage', score: 7,
        raison: 'Linux et scripts d’automatisation, bon alignement avec ta formation', resume: "Vous automatisez les déploiements et surveillez les serveurs de production avec l'équipe infrastructure…", lien: 'https://exemple.fr/n2', statut: 'retenue' });
      db.offres.push({ id: 'demo:n3', titre: 'Alternance technicien cybersécurité', entreprise: 'Nord Ouest Santé', ville: '76000 Rouen', distance_km: 84.2, contrat: 'alternance', score: 6,
        raison: 'Cyber en milieu hospitalier, distance importante', resume: "Vous contribuez à la gestion des vulnérabilités et à la sensibilisation des équipes…", lien: 'https://exemple.fr/n3', statut: 'retenue' });
      return { retenues: 3, ecartees: 2, fermees: 0, oubliees: 0, erreurs: [] };
    }
    if (path === '/api/tri/offres') return clone(db.offres);
    if (path === '/api/tri/entreprises') return clone(db.entreprises);
    if (path === '/api/tri/decision') {
      const o = db.offres.findIndex((x) => x.id === body.id);
      const e = db.entreprises.findIndex((x) => x.id === body.id);
      let kind, item;
      if (o >= 0) { kind = 'offre'; item = db.offres.splice(o, 1)[0]; }
      else if (e >= 0) { kind = 'entreprise'; item = db.entreprises.splice(e, 1)[0]; }
      else throw new Error('Élément introuvable');
      const entry = { kind, item, dossier: null };
      const messages = [];
      if (body.decision === 'garder') {
        db.gardesAujourdhui += 1;
        if (db.gardesAujourdhui > db.reglages.max_dossiers_par_jour) messages.push('Plafond du jour atteint, préparé demain');
        else {
          const nom = kind === 'offre' ? item.entreprise : item.nom;
          const poste = kind === 'offre' ? item.titre : 'Candidature spontanée';
          const d = { id: '2026-10-16_' + slug(nom) + '_' + slug(poste), entreprise: nom, poste, type: kind, statut: 'attente_claude', ecarts: [], lien: kind === 'offre' ? item.lien : item.url };
          db.dossiers.unshift(d);
          entry.dossier = d.id;
          messages.push(db.ia.mode === 'api' ? 'Dossier créé, rédaction en cours' : 'Dossier créé');
          if (db.ia.mode === 'api') setTimeout(() => { if (d.statut === 'attente_claude') d.statut = 'a_relire'; }, 7000);
        }
      }
      db.histo.push(entry);
      return { messages };
    }
    if (path === '/api/tri/entreprises/rejeter-tout') {
      const n = db.entreprises.length;
      db.histo.push({ kind: 'lot', items: db.entreprises });
      db.entreprises = [];
      return { nombre: n, message: n + ' candidature(s) spontanée(s) écartée(s).' };
    }
    if (path === '/api/tri/annuler') {
      const h = db.histo.pop();
      if (!h) throw new Error('Rien à annuler.');
      if (h.kind === 'lot') { db.entreprises = h.items.concat(db.entreprises); return { message: h.items.length + ' candidature(s) spontanée(s) remise(s) à trier.' }; }
      (h.kind === 'offre' ? db.offres : db.entreprises).unshift(h.item);
      if (h.dossier) { db.dossiers = db.dossiers.filter((x) => x.id !== h.dossier); db.gardesAujourdhui = Math.max(0, db.gardesAujourdhui - 1); }
      return { message: 'Dernier choix annulé' };
    }
    if (path === '/api/configuration') {
      const c = db.config;
      const auto = db.ia.mode === 'api';
      const etapes = [
        { id: 'profil', titre: 'Mon profil', detail: c.profil ? 'Profil complet.' : 'À préparer à partir de ton CV.', etat: c.profil ? 'ok' : 'a_faire' },
        { id: 'cle_lba', titre: 'Clé La bonne alternance', detail: c.cle_lba ? 'Clé enregistrée.' : 'Gratuite, elle permet de chercher des offres.', etat: c.cle_lba ? 'ok' : 'a_faire', lien: 'https://exemple.fr/cle-lba' },
        { id: 'ia', titre: 'Mon IA', detail: auto ? 'Claude Code se lance tout seul.' : 'Mode copier-coller.', etat: 'ok' },
        { id: 'navigateur', titre: 'Navigateur', detail: 'Chrome est installé.', etat: 'ok' },
        { id: 'modele_cv', titre: 'Modèle de CV', detail: c.modele_cv ? 'Modèle choisi.' : 'Choisis le style de tes CV.', etat: c.modele_cv ? 'ok' : 'a_faire' }
      ];
      return { etapes, pret: etapes.every((e) => e.etat === 'ok'), ia_automatique: auto, dossier_documents: c.dossier_documents };
    }
    if (path === '/api/configuration/cle-lba') {
      await wait(500);
      if (!String(body && body.cle || '').trim()) throw new Error('Colle ta clé avant de l\'enregistrer.');
      db.config.cle_lba = true;
      return { ok: true, message: 'Clé enregistrée.' };
    }
    if (path === '/api/profil/brouillon') {
      await wait(1600);
      if (db.ia.mode !== 'api') return { consigne: 'Lis mon CV dans le dossier « documents » et prépare mon profil dans le fichier profil.brouillon.json. N\'invente rien : mets "A_COMPLETER" pour ce qui manque.' };
      const b = clone(db.profil); b.identite.linkedin = 'A_COMPLETER'; b.projets[1].ma_part = 'A_COMPLETER';
      db.profilBrouillon = b;
      return { brouillon: b };
    }
    if (path === '/api/profil') {
      if (method === 'PUT') {
        await wait(400);
        db.profil = clone(body.profil); db.profilBrouillon = null;
        db.config.profil = !JSON.stringify(db.profil).includes('A_COMPLETER');
        return { ok: true };
      }
      const manques = [];
      if (JSON.stringify(db.profil.identite).includes('A_COMPLETER')) manques.push('Identité : un champ reste à compléter');
      if (JSON.stringify(db.profil.projets).includes('A_COMPLETER')) manques.push('Projets : « ma part » reste à compléter');
      return { profil: clone(db.profil), manques, brouillon: db.profilBrouillon ? clone(db.profilBrouillon) : null };
    }
    if (path === '/api/accueil') return { afficher: !db.accueilFait };
    if (path === '/api/accueil/fini') { db.accueilFait = true; return { ok: true }; }
    if (path === '/api/import/github') {
      await wait(600);
      if (!/^[A-Za-z0-9-]+$/.test(String(body.utilisateur || '').split('/').filter(Boolean).pop() || '')) throw new Error("Nom d'utilisateur GitHub invalide.");
      return { ok: true, ajouts: { projets: 3 }, message: 'GitHub : 3 projets ajouté(s) au brouillon. Relis-le dans « Mon profil » avant d\'enregistrer.' };
    }
    if (path === '/api/import/linkedin') { await wait(600); return { ok: true, ajouts: { 'expériences': 2, formations: 1 }, message: 'LinkedIn : 2 expériences, 1 formations ajouté(s) au brouillon.' }; }
    if (path.startsWith('/api/adresses')) {
      db.adr = db.adr || { sans_adresse: 1, cherchees_aujourd_hui: 0, max_par_jour: 3, automatique: true, progres: { en_cours: false, total: 0, trouvees: [], non_trouvees: [], fin: null } };
      if (path === '/api/adresses/chercher') {
        await wait(800);
        db.adr = Object.assign({}, db.adr, { sans_adresse: 0, cherchees_aujourd_hui: 1, progres: { en_cours: false, total: 1, trouvees: ['Estuaire Réseaux : contact@exemple.fr'], non_trouvees: [], fin: new Date().toISOString() } });
        return { consigne: null, progres: clone(db.adr.progres) };
      }
      if (path === '/api/adresses/importer') return { trouvees: [], refusees: [] };
      return clone(db.adr);
    }
    if (path.startsWith('/api/envoi')) {
      db.env = db.env || { lire_alertes: false, serveur_imap: '', expediteurs_alertes: [], adresse: '', nom_expediteur: '', serveur: '', port: 465, max_par_jour: 10, pause_secondes: 30, copie_a_moi: true, pret: false, envoyes_aujourd_hui: 0, aide_mot_de_passe: null, fournisseur: null, nom_profil: 'Camille Martin',
        fournisseurs: [{ id: 'gmail', nom: 'Gmail', domaines: ['gmail.com'], serveur: 'smtp.gmail.com', port: 465, aide: "Crée un « mot de passe d'application » puis colle-le ici.", lien: 'https://myaccount.google.com/apppasswords' },
          { id: 'icloud', nom: 'iCloud', domaines: ['icloud.com', 'me.com'], serveur: 'smtp.mail.me.com', port: 587, aide: 'Mots de passe pour app sur ton compte Apple.', lien: 'https://account.apple.com/account/manage' },
          { id: 'autre', nom: 'Autre', domaines: [], serveur: '', port: 587, aide: "Indique le serveur d'envoi et le port de ta messagerie.", lien: null }] };
      db.envProg = db.envProg || { en_cours: false, total: 0, envoyes: [], erreurs: [], fin: null };
      if (path === '/api/envoi/config' && method === 'PUT') {
        if (!/@/.test(body.adresse || '')) throw new Error('Adresse mail invalide.');
        Object.assign(db.env, { adresse: body.adresse, serveur: 'smtp.gmail.com', pret: true, lire_alertes: !!body.lire_alertes, expediteurs_alertes: body.expediteurs_alertes || [] });
        return { ok: true, message: 'Connexion réussie (démo).', envoi: clone(db.env) };
      }
      if (path === '/api/envoi/config' && method === 'DELETE') { db.env.pret = false; return { ok: true, envoi: clone(db.env) }; }
      if (path === '/api/envoi/progres') return clone(db.envProg);
      if (path === '/api/envoi/apercu') {
        const sp = db.dossiers.filter((d) => d.type === 'entreprise' && !['envoye', 'supprime'].includes(d.statut));
        return { pretes: sp.filter((d) => d.envoi_possible).map((d) => ({ id: d.id, entreprise: d.entreprise, destinataire: 'contact@exemple.fr' })),
          bloquees: sp.filter((d) => !d.envoi_possible).map((d) => ({ id: d.id, entreprise: d.entreprise, raison: 'pas encore rédigée' })), reste_aujourd_hui: 10 };
      }
      if (path === '/api/envoi' && method === 'POST') {
        const ids = db.dossiers.filter((d) => d.type === 'entreprise' && d.envoi_possible && d.statut !== 'envoye').map((d) => d.id);
        ids.forEach((id) => { const d = db.dossiers.find((x) => x.id === id); if (d) d.statut = 'envoye'; });
        db.envProg = { en_cours: false, total: ids.length, envoyes: ids, erreurs: [], fin: new Date().toISOString() };
        return Object.assign(clone(db.envProg), { refuses: [], message: 'Envoi lancé (démo).' });
      }
      return Object.assign(clone(db.env), { progres: clone(db.envProg) });
    }
    if (path.startsWith('/api/securite')) {
      db.secu = db.secu || { sauvegarde: false };
      if (path === '/api/securite/cle-de-secours') return { cle: 'EXEMPLE-DE-CLE-DE-SECOURS-DEMO-0000000000000=' };
      if (path === '/api/securite/sauvegarde') db.secu.sauvegarde = true;
      const bilan = { pret: false, points: [
        { id: 'disque', titre: 'Disque chiffré (FileVault, BitLocker…)', etat: 'ok', detail: 'Actif.' },
        { id: 'chiffrement', titre: 'Chiffrement de tes données (AES-256)', etat: 'ok', detail: 'Profil, résumé et base chiffrés.' },
        { id: 'nuage', titre: 'Hors des dossiers synchronisés (nuage)', etat: 'attention', detail: 'Le dossier du projet est copié sur iCloud (Bureau et Documents) : déplace-le hors du Bureau et de Documents.' },
        { id: 'droits', titre: 'Dossiers lisibles par toi seul', etat: 'ok', detail: 'Droits 700/600.' },
        { id: 'secrets', titre: 'Clés et mots de passe dans le trousseau', etat: 'ok', detail: 'Aucun secret dans un fichier.' },
        { id: 'sauvegarde', titre: 'Sauvegarde chiffrée', etat: db.secu.sauvegarde ? 'ok' : 'attention', detail: db.secu.sauvegarde ? 'Dernière : aujourd’hui.' : 'Aucune : crée-en une.' },
      ] };
      if (path === '/api/securite/sauvegarde') return { message: 'Sauvegarde chiffrée créée (démo).', bilan };
      return bilan;
    }
    if (path === '/api/sources' || path.startsWith('/api/sources/')) {
      db.sources = db.sources || [
        { id: 'la_bonne_alternance', nom: 'La Bonne Alternance', description: "Offres d'alternance et entreprises qui recrutent des alternants.", actif: true, configuree: true, etat: 'ok', detail: 'Clé enregistrée.', cles: [{ nom: 'LBA_API_KEY', libelle: "Clé d'API" }], inscription: 'https://exemple.fr' },
        { id: 'la_bonne_boite', nom: 'La Bonne Boîte (France Travail)', description: 'Entreprises qui devraient recruter (stage, CDI).', actif: true, configuree: false, etat: 'facultatif', detail: 'Facultative : crée ta clé gratuite, puis colle-la ici.', cles: [{ nom: 'FT_CLIENT_ID', libelle: 'Identifiant client' }, { nom: 'FT_CLIENT_SECRET', libelle: 'Clé secrète' }], inscription: 'https://exemple.fr' },
        { id: 'adzuna', nom: 'Adzuna', description: "Offres de stage, d'alternance et de CDI de nombreux sites.", actif: true, configuree: false, etat: 'facultatif', detail: 'Facultative : crée ta clé gratuite, puis colle-la ici.', cles: [{ nom: 'ADZUNA_APP_ID', libelle: 'App ID' }, { nom: 'ADZUNA_APP_KEY', libelle: 'App key' }], inscription: 'https://exemple.fr' },
        { id: 'carrieres', nom: "Pages carrières d'entreprises", description: 'Les offres publiées sur le site des entreprises que tu choisis.', actif: true, configuree: false, etat: 'facultatif', detail: "Ajoute la page carrières d'une entreprise.", cles: [], inscription: null },
      ];
      if (method === 'PUT') {
        const id = decodeURIComponent(path.split('/').pop()); const x = db.sources.find((s) => s.id === id);
        if ('actif' in body) x.actif = !!body.actif;
        if (body.cles) { x.configuree = true; x.etat = 'ok'; x.detail = 'Clé enregistrée.'; }
        return { ok: true, message: 'Enregistré.', sources: clone(db.sources) };
      }
      return clone(db.sources);
    }
    if (path === '/api/carrieres' || path.startsWith('/api/carrieres/')) {
      db.carrieres = db.carrieres || [];
      if (method === 'POST') {
        if (!/^https?:\/\//.test(body.lien || '')) throw new Error("Colle l'adresse complète de la page carrières.");
        const e = { id: 'lever:' + slug(body.nom || 'entreprise'), nom: body.nom || 'Entreprise', outil: 'lever' };
        db.carrieres.push(e); return { ok: true, entreprise: e, message: e.nom + ' suivie (Lever) : 3 offre(s) publiée(s).' };
      }
      if (method === 'DELETE') { const id = decodeURIComponent(path.split('/').pop()); db.carrieres = db.carrieres.filter((c) => c.id !== id); return { ok: true }; }
      return clone(db.carrieres);
    }
    if (path === '/api/modeles-cv') return db.modeles.map((m) => ({ id: m.id, nom: m.nom, choisi: m.choisi, apercu_url: null }));
    if (path === '/api/modele-cv') {
      db.modeles.forEach((m) => { m.choisi = m.id === body.id; });
      db.config.modele_cv = true;
      return { ok: true };
    }
    if (path === '/api/usage' || path === '/api/usage/actualiser') {
      if (path === '/api/usage/actualiser') await wait(900);
      const u = {
        carte: { titre: 'Abonnement Claude',
          jauges: [{ libelle: 'Session (5 h)', pct: 49, alerte: false }, { libelle: 'Semaine', pct: 29, alerte: false }],
          lignes: ["Session : repart à zéro à 16 h 50. Semaine : jeudi 22 octobre. Mesuré à 12 h 49.", "Utilisés par l'assistant : 18 200 tokens aujourd'hui, 41 500 ce mois-ci."],
          actualiser: 'Mettre à jour (≈ 400 tokens)', limite_atteinte: false },
        session_pct: 43, session_fin: '2026-10-17T16:50', semaine_pct: 28, semaine_fin: '2026-10-22T14:00',
        limite_atteinte: false, mesure_le: '2026-10-17T12:45'
      };
      if (path === '/api/usage') u.estimation = {
        redaction: { dossiers: 2, tokens: 9800, pct_session: 1.9, base: 'moyenne de 3 rédaction(s) mesurée(s)' },
        jugement: { offres: 5, tokens: 2100, pct_session: 0.4 }
      };
      return u;
    }
    if (path === '/api/dossiers/rediger') {
      await wait(1400);
      let n = 0;
      db.dossiers.forEach((d) => { if (d.statut === 'attente_claude') { d.statut = 'a_relire'; n++; } });
      return { ok: true, nombre: n };
    }
    if (path === '/api/dossiers' && method === 'GET') return clone(db.dossiers);
    if (path === '/api/dossiers/consigne') {
      const n = db.dossiers.filter((d) => d.statut === 'attente_claude').length;
      return { nombre: n, consigne: 'Claude, rédige les ' + n + ' dossiers en attente (lettre, mail, fiche) dans le dossier de candidatures.' };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)$/)) && method === 'GET') {
      const d = trouveDossier(decodeURIComponent(m[1]));
      return clone(Object.assign({}, detailDe(d), { statut: d.statut, ecarts: d.ecarts }));
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/generer$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      const det = detailDe(d);
      if (!det.lettre) {
        db.details[d.id] = null;
        d.statut = 'a_relire';
        detailDe(d);
      } else if (d.statut === 'a_generer') d.statut = 'a_relire';
      const dd = detailDe(d);
      dd.cv_url = '#cv'; dd.cv_ats_url = '#cv-ats';
      if (d.statut === 'attente_claude') d.statut = 'a_relire';
      db.stats.dossiers_generes += 1;
      return { fichiers: ['cv.pdf', 'cv_ats.pdf', 'lettre.pdf'], avertissements: d.ecarts.length ? [d.ecarts.length + ' écart(s) avec ton profil à relire'] : [] };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/lettre$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      detailDe(d).lettre = body.texte;
      d.statut = 'modifie';
      return { ok: true };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/mail$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      detailDe(d).mail = clone(body);
      d.statut = 'modifie';
      return { ok: true };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/entretien$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      db.entretiens = db.entretiens || {};
      if (method === 'POST') db.entretiens[d.id] = {
        prepare_le: new Date().toISOString().slice(0, 10),
        officielles: { nom: d.entreprise.toUpperCase(), siren: '123456789', activite: 'Information et communication – code NAF 62.02A', effectif: '50 à 99 salariés (2023)', categorie: 'PME', creation: '2009-03-01', siege: '1 RUE EXEMPLE 76600 LE HAVRE', etablissements: 2, dirigeants: ['Camille Exemple (Président de SAS)'], lien: 'https://exemple.fr', en_activite: true },
        fiche: { site_officiel: 'https://exemple.fr', en_bref: d.entreprise + " conçoit des logiciels pour l'industrie portuaire (démo).",
          activite: ['Logiciels de suivi logistique', 'Infogérance'], chiffres: [{ texte: '80 collaborateurs en 2025', source: 'https://exemple.fr/a-propos' }],
          actualites: [{ date: '2026-09', texte: 'Ouverture d\'une agence à Rouen', source: 'https://exemple.fr/actu' }],
          culture: ['Travail en petites équipes', 'Formation continue'], concurrents: ['Concurrent A', 'Concurrent B'],
          poste: ['Développer des API REST', 'Participer aux revues de code'],
          ce_qu_elle_m_apporte: 'Une première expérience sur des logiciels utilisés en production par des ports, avec revues de code et encadrement (démo).',
          ce_que_je_lui_apporte: 'J\'ai déjà conçu une API REST de réservation : je peux contribuer vite aux API du poste (démo).',
          questions_probables: [{ question: 'Parlez-moi d\'un projet dont vous êtes fier.', piste: 'Ton projet « API de réservation » : ce que tu as fait, ce que tu as appris.' }],
          questions_a_poser: ['Comment se passe l\'intégration d\'un alternant ?'], sources: ['https://exemple.fr/a-propos'] } };
      return { entretien: (db.entretiens || {})[d.id] || null, automatique: true, consigne: null };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/profil-cv$/))) {
      const det = detailDe(trouveDossier(decodeURIComponent(m[1])));
      det.profil_cv = body.texte ? { texte: body.texte, modifie: true } : { texte: 'Texte automatique (démo).', modifie: false };
      return { profil_cv: det.profil_cv, message: 'Texte du profil enregistré : CV refait. (démo)' };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/couleurs$/))) {
      const det = detailDe(trouveDossier(decodeURIComponent(m[1])));
      if (body.reinitialiser) det.couleurs = { primaire: null, secondaire: null, source: 'couleurs du modèle', site: det.couleurs.site, palette: { bandeau: '#2C3137', accent: '#C4CBD3', frise: '#9AA3AD', fond_gauche: '#F1F2F4' } };
      else if (body.site) det.couleurs = Object.assign({}, det.couleurs, { source: 'site ' + body.site, site: body.site });
      else det.couleurs = Object.assign({}, det.couleurs, { primaire: body.primaire, secondaire: body.secondaire, source: 'choisies par toi',
        palette: Object.assign({}, det.couleurs.palette, { bandeau: body.primaire, accent: body.secondaire || det.couleurs.palette.accent }) });
      return { couleurs: det.couleurs, message: 'Couleurs appliquées : CV et lettre refaits. (démo)' };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/exporter$/))) {
      return { dossier: '~/Downloads/' + decodeURIComponent(m[1]), fichiers: ['cv.pdf', 'cv_ats.pdf', 'lettre.pdf'],
        message: '3 PDF dans Downloads/' + decodeURIComponent(m[1]) + ' : joins-les à ton mail, puis supprime cette copie. (démo)' };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/fusionner$/))) {
      return { dossier: '~/Downloads/' + decodeURIComponent(m[1]), fichiers: ['Prenom_Nom_CV_et_lettre.pdf', 'Prenom_Nom_CV_ATS.pdf'],
        message: 'CV et lettre en un seul PDF, et le CV ATS à part, dans Downloads/' + decodeURIComponent(m[1]) + ' : le dossier s\'ouvre dans le Finder. (démo)' };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/mailto$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      const mail = detailDe(d).mail;
      return { lien: 'mailto:' + encodeURIComponent(mail.destinataire) + '?subject=' + encodeURIComponent(mail.objet) + '&body=' + encodeURIComponent(mail.corps) };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/nom$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      if (!(body.entreprise || '').trim()) throw new Error("Écris le nom de l'entreprise.");
      d.entreprise = body.entreprise.trim(); if ((body.poste || '').trim()) d.poste = body.poste.trim();
      return { ok: true };
    }
    if ((m = path.match(/^\/api\/dossiers\/([^/]+)\/statut$/))) {
      const d = trouveDossier(decodeURIComponent(m[1]));
      d.statut = body.statut;
      return { ok: true };
    }
    if (path === '/api/reglages') {
      if (method === 'PUT') db.reglages = clone(body);
      return clone(db.reglages);
    }
    /* Suivi des candidatures envoyées (saisi par toi, jamais automatique) */
    if (path === '/api/suivi' && method === 'GET') return clone(db.suivi);
    if (path === '/api/suivi' && method === 'POST') {
      const s = { id: 's' + Date.now(), entreprise: body.entreprise || 'Entreprise', poste: body.poste || '', date_envoi: body.date_envoi || new Date().toISOString().slice(0, 10), etat: 'envoyee', reponse: 'aucune', contrat: body.contrat || 'alternance', type: body.type || 'offre' };
      db.suivi.unshift(s);
      return clone(s);
    }
    if ((m = path.match(/^\/api\/suivi\/([^/]+)$/))) {
      const id = decodeURIComponent(m[1]);
      const s = db.suivi.find((x) => x.id === id);
      if (method === 'DELETE') { db.suivi = db.suivi.filter((x) => x.id !== id); return { ok: true }; }
      if (s) { if (body.etat) s.etat = body.etat; if (body.reponse) s.reponse = body.reponse; }
      return clone(s || {});
    }
    if (path === '/api/bilan') return clone(db.stats);
    /* Documents de la bibliothèque (enrichissent la recherche) */
    if (path === '/api/documents' && method === 'GET') return clone(db.documents);
    if (path === '/api/documents' && method === 'POST') {
      (body.fichiers || []).forEach((f, i) => db.documents.unshift({
        id: 'd' + Date.now() + i, nom: f.nom, categorie: body.categorie || 'autre', taille: f.taille || 0,
        date: new Date().toISOString().slice(0, 10), utilise: true,
      }));
      return { ok: true };
    }
    if ((m = path.match(/^\/api\/documents\/([^/]+)$/))) {
      const id = decodeURIComponent(m[1]);
      const i = db.documents.findIndex((x) => x.id === id);
      if (i < 0) throw new Error('Document introuvable');
      if (method === 'DELETE') { db.documents.splice(i, 1); return { ok: true }; }
      db.documents[i].utilise = !!body.utilise;
      return { ok: true };
    }
    /* Connexion à l'IA (la clé n'est jamais renvoyée) */
    if (path === '/api/ia' && method === 'GET') return clone(db.ia);
    if (path === '/api/ia' && method === 'PUT') {
      const rest = Object.assign({}, body); const cle = rest.cle_api; delete rest.cle_api;
      db.ia = Object.assign({}, db.ia, rest);
      if (cle) db.ia.cle_definie = true;
      return clone(db.ia);
    }
    if (path === '/api/ia/tester') {
      await wait(500);
      const ia = Object.assign({}, db.ia, body || {}); // la saisie testée n'est pas enregistrée
      if (ia.mode !== 'api') return { ok: true, message: 'Mode copier-coller : rien à tester ici.' };
      if (ia.fournisseur === 'claude_code') return { ok: true, message: 'Claude Code répond : connexion OK.' };
      if (ia.fournisseur !== 'ollama' && !ia.cle_definie) throw new Error('Ajoute une clé API pour tester la connexion.');
      return { ok: true, message: 'Connexion réussie.' };
    }
    throw new Error('Route inconnue : ' + method + ' ' + path);
  }


  /* ---------- Export du suivi (PDF / CSV), généré ici à partir de GET /api/suivi ---------- */
  const LAB_C = { alternance: 'Alternance', stage: 'Stage', cdi: 'CDI' };
  const LAB_E = { envoyee: 'Envoyée', relancee: 'Relancée', entretien: 'Entretien', cloturee: 'Clôturée' };
  const LAB_R = { aucune: 'Pas de réponse', positive: 'Positive', negative: 'Négative' };
  const frDate = (d) => { try { return new Date(d).toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' }); } catch (e) { return d || ''; } };
  const trier = (liste) => liste.slice().sort((x, y) => String(y.date_envoi).localeCompare(String(x.date_envoi)));
  const ligne = (s) => [frDate(s.date_envoi), s.entreprise || '', s.type === 'entreprise' ? 'Candidature spontanée' : (s.poste || ''), LAB_C[s.contrat] || '', LAB_E[s.etat] || '', LAB_R[s.reponse] || ''];

  function pdfTxt(s) {
    const m = { '’': "'", '‘': "'", '–': '-', '—': '-', '…': '...', '“': '"', '”': '"', ' ': ' ' };
    let o = '';
    for (const ch of String(s)) {
      const c = m[ch] !== undefined ? m[ch] : ch; const k = c.charCodeAt(0);
      if (c === '(' || c === ')' || c === '\\') o += '\\' + c;
      else if (k >= 32 && k < 127) o += c;
      else if (k >= 160 && k < 256) o += '\\' + k.toString(8).padStart(3, '0');
      else if (k < 32) o += ' ';
      else o += c.length === 1 && k > 255 ? '?' : c;
    }
    return o;
  }
  function pdfCut(s, n) { s = String(s); return s.length > n ? s.slice(0, Math.max(1, n - 1)) + '...' : s; }
  function buildPdf(liste) {
    const W = 842, H = 595, MX = 40, ROW = 24, TOP = 112, BOT = 52;
    const cols = [['Date', 0, 12], ['Entreprise', 78, 26], ['Poste', 252, 40], ['Contrat', 498, 11], ['État', 566, 11], ['Réponse', 638, 18]];
    const perPage = Math.floor((H - TOP - BOT) / ROW);
    const total = liste.length; const pos = liste.filter((s) => s.reponse === 'positive').length; const neg = liste.filter((s) => s.reponse === 'negative').length; const non = total - pos - neg;
    const pages = Math.max(1, Math.ceil(total / perPage));
    const objs = []; const add = (s) => { objs.push(s); return objs.length; };
    add('<< /Type /Catalog /Pages 2 0 R >>'); add(''); add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>'); add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>');
    const kids = [];
    const t = (f, sz, x, y, txt, rgb) => 'BT /' + f + ' ' + sz + ' Tf ' + (rgb || '0.11 0.11 0.12') + ' rg ' + x + ' ' + y + ' Td (' + pdfTxt(txt) + ') Tj ET\n';
    const now = new Date().toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
    for (let p = 0; p < pages; p++) {
      let c = '';
      c += t('F2', 20, MX, H - 56, 'Suivi de mes candidatures');
      c += t('F1', 10.5, MX, H - 76, 'Établi le ' + now + '  -  ' + total + ' candidature' + (total > 1 ? 's' : '') + ' envoyée' + (total > 1 ? 's' : '') + '  -  ' + pos + ' réponse(s) positive(s), ' + neg + ' négative(s), ' + non + ' sans réponse', '0.42 0.42 0.44');
      const y0 = H - TOP + 8;
      c += '0.227 0.58 0.98 rg ' + MX + ' ' + (y0 - 8) + ' ' + (W - 2 * MX) + ' 26 re f\n';
      cols.forEach((co) => { c += t('F2', 10, MX + 10 + co[1], y0, co[0], '1 1 1'); });
      const part = liste.slice(p * perPage, (p + 1) * perPage);
      part.forEach((s, i) => {
        const y = y0 - 26 - i * ROW; const r = ligne(s);
        if (i % 2 === 1) c += '0.955 0.965 0.98 rg ' + MX + ' ' + (y - 8) + ' ' + (W - 2 * MX) + ' ' + ROW + ' re f\n';
        r.forEach((v, k) => {
          const rgb = k === 5 ? (s.reponse === 'positive' ? '0.10 0.55 0.28' : (s.reponse === 'negative' ? '0.82 0.20 0.24' : '0.42 0.42 0.44')) : '0.11 0.11 0.12';
          c += t(k === 1 || k === 5 ? 'F2' : 'F1', 10, MX + 10 + cols[k][1], y, pdfCut(v, cols[k][2]), rgb);
        });
      });
      c += t('F1', 8.5, MX, 28, "Document généré par l'Assistant de candidature - informations saisies par le candidat.", '0.55 0.55 0.58');
      c += t('F1', 8.5, W - MX - 50, 28, 'Page ' + (p + 1) + ' / ' + pages, '0.55 0.55 0.58');
      const cid = add('<< /Length ' + c.length + ' >>\nstream\n' + c + 'endstream');
      kids.push(add('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + W + ' ' + H + '] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ' + cid + ' 0 R >>'));
    }
    objs[1] = '<< /Type /Pages /Kids [' + kids.map((k) => k + ' 0 R').join(' ') + '] /Count ' + kids.length + ' >>';
    let out = '%PDF-1.4\n'; const off = [];
    objs.forEach((o, i) => { off.push(out.length); out += (i + 1) + ' 0 obj\n' + o + '\nendobj\n'; });
    const xr = out.length;
    out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' + off.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') + 'trailer\n<< /Size ' + (objs.length + 1) + ' /Root 1 0 R >>\nstartxref\n' + xr + '\n%%EOF';
    const bytes = new Uint8Array(out.length); for (let i = 0; i < out.length; i++) bytes[i] = out.charCodeAt(i) & 255;
    return new Blob([bytes], { type: 'application/pdf' });
  }
  function buildCsv(liste) {
    const q = (v) => '"' + String(v).replace(/"/g, '""') + '"';
    const rows = [['Date d\'envoi', 'Entreprise', 'Poste', 'Contrat', 'État', 'Réponse']].concat(liste.map(ligne));
    return '﻿' + rows.map((r) => r.map(q).join(';')).join('\r\n');
  }
  async function enregistrer(nom, data) {
    let dl = null;
    try { dl = window.claude && window.claude.use ? await window.claude.use('downloads') : null; } catch (e) { dl = null; }
    if (dl) { await dl.save({ filename: nom, data }); return; }
    const blob = data instanceof Blob ? data : new Blob([data], { type: 'text/csv;charset=utf-8' });
    const u = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = u; a.download = nom; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000);
  }
  const request = (method, path, body) => (cfg.demo ? demo(method, path, body) : real(method, path, body));

  /* Une offre donnée à la main : un fichier (envoyé tel quel) ou un lien. */
  async function envoyerOffre(chemin, o) {
    const f = o.fichier || null;
    if (cfg.demo) return request('POST', chemin, { lien: o.lien || '', fichier: f ? { nom: f.name, taille: f.size } : null });
    if (!f) return request('POST', chemin, { lien: o.lien || '' });
    const fd = new FormData();
    fd.append('fichier', f);
    if (o.lien) fd.append('lien', o.lien);
    const res = await fetch(cfg.base + chemin, { method: 'POST', body: fd });
    let data = null; try { data = await res.json(); } catch (e) { /* vide */ }
    if (!res.ok) throw new Error((data && data.erreur) || 'Erreur ' + res.status);
    return data;
  }
  const enc = encodeURIComponent;

  window.API = {
    config: cfg,
    recherche: {
      get: () => request('GET', '/api/recherche'),
      lancer: (champs) => request('POST', '/api/recherche', champs),
    },
    ecartees: () => request('GET', '/api/ecartees'),
    villes: { suggere: (q) => request('GET', '/api/villes?q=' + encodeURIComponent(q)) },
    reprendre: (id) => request('POST', '/api/ecartees/' + enc(id) + '/reprendre'),
    expliquerEcartee: (id) => request('POST', '/api/ecartees/' + enc(id) + '/explication'),
    offreAvis: (o) => envoyerOffre('/api/offre-avis', o),
    offresImporter: (o) => envoyerOffre('/api/offres/importer', o),
    spontaneesImporter: (o) => envoyerOffre('/api/spontanees/importer', o),
    offreManuelle: (o) => envoyerOffre('/api/offre-manuelle', o),
    jugement: {
      preparer: () => request('POST', '/api/jugement/preparer'),
      importer: () => request('POST', '/api/jugement/importer'),
    },
    tri: {
      offres: () => request('GET', '/api/tri/offres'),
      entreprises: () => request('GET', '/api/tri/entreprises'),
      decision: (id, decision) => request('POST', '/api/tri/decision', { id, decision }),
      annuler: () => request('POST', '/api/tri/annuler'),
      rejeterEntreprises: () => request('POST', '/api/tri/entreprises/rejeter-tout'),
    },
    dossiers: {
      liste: () => request('GET', '/api/dossiers'),
      consigne: () => request('GET', '/api/dossiers/consigne'),
      detail: (id) => request('GET', '/api/dossiers/' + enc(id)),
      rediger: () => request('POST', '/api/dossiers/rediger'),
      generer: (id, elements) => request('POST', '/api/dossiers/' + enc(id) + '/generer', elements ? { elements } : undefined),
      lettre: (id, texte) => request('PUT', '/api/dossiers/' + enc(id) + '/lettre', { texte }),
      mail: (id, mail) => request('PUT', '/api/dossiers/' + enc(id) + '/mail', mail),
      mailto: (id) => request('GET', '/api/dossiers/' + enc(id) + '/mailto'),
      exporter: (id) => request('POST', '/api/dossiers/' + enc(id) + '/exporter'),
      fusionner: (id) => request('POST', '/api/dossiers/' + enc(id) + '/fusionner'),
      couleurs: (id, corps) => request('PUT', '/api/dossiers/' + enc(id) + '/couleurs', corps),
      profilCv: (id, texte) => request('PUT', '/api/dossiers/' + enc(id) + '/profil-cv', { texte }),
      entretien: (id) => request('GET', '/api/dossiers/' + enc(id) + '/entretien'),
      preparerEntretien: (id) => request('POST', '/api/dossiers/' + enc(id) + '/entretien'),
      statut: (id, statut) => request('POST', '/api/dossiers/' + enc(id) + '/statut', { statut }),
      nom: (id, corps) => request('PUT', '/api/dossiers/' + enc(id) + '/nom', corps),
    },
    reglages: {
      get: () => request('GET', '/api/reglages'),
      put: (r) => request('PUT', '/api/reglages', r),
    },
    suivi: {
      liste: () => request('GET', '/api/suivi'),
      ajouter: (s) => request('POST', '/api/suivi', s),
      maj: (id, patch) => request('PUT', '/api/suivi/' + enc(id), patch),
      supprimer: (id) => request('DELETE', '/api/suivi/' + enc(id)),
      exporter: async (format) => {
        const liste = trier(await request('GET', '/api/suivi'));
        const jour = new Date().toISOString().slice(0, 10);
        if (format === 'csv') await enregistrer('candidatures_' + jour + '.csv', buildCsv(liste));
        else await enregistrer('candidatures_' + jour + '.pdf', buildPdf(liste));
        return { ok: true };
      },
    },
    documents: {
      liste: () => request('GET', '/api/documents'),
      ajouter: async (files, categorie) => {
        const liste = Array.from(files);
        if (cfg.demo) return request('POST', '/api/documents', { categorie, fichiers: liste.map((f) => ({ nom: f.name, taille: f.size })) });
        const fd = new FormData();
        fd.append('categorie', categorie);
        liste.forEach((f) => fd.append('fichiers', f));
        const res = await fetch(cfg.base + '/api/documents', { method: 'POST', body: fd });
        let data = null; try { data = await res.json(); } catch (e) { /* vide */ }
        if (!res.ok) throw new Error((data && data.erreur) || 'Erreur ' + res.status);
        return data;
      },
      utiliser: (id, utilise) => request('PUT', '/api/documents/' + enc(id), { utilise }),
      supprimer: (id) => request('DELETE', '/api/documents/' + enc(id)),
    },
    ia: {
      get: () => request('GET', '/api/ia'),
      put: (r) => request('PUT', '/api/ia', r),
      tester: (brouillon) => request('POST', '/api/ia/tester', brouillon),
    },
    configuration: {
      get: () => request('GET', '/api/configuration'),
      cleLba: (cle) => request('PUT', '/api/configuration/cle-lba', { cle }),
    },
    profil: {
      get: () => request('GET', '/api/profil'),
      brouillon: () => request('POST', '/api/profil/brouillon'),
      put: (profil) => request('PUT', '/api/profil', { profil }),
    },
    accueil: {
      get: () => request('GET', '/api/accueil'),
      fini: () => request('POST', '/api/accueil/fini'),
    },
    imports: {
      github: (utilisateur) => request('POST', '/api/import/github', { utilisateur }),
      linkedin: async (fichier) => {
        if (cfg.demo) return request('POST', '/api/import/linkedin', { nom: fichier.name });
        const fd = new FormData();
        fd.append('fichier', fichier);
        const res = await fetch(cfg.base + '/api/import/linkedin', { method: 'POST', body: fd });
        let data = null; try { data = await res.json(); } catch (e) { /* vide */ }
        if (!res.ok) throw new Error((data && data.erreur) || 'Erreur ' + res.status);
        return data;
      },
    },
    adresses: {
      get: () => request('GET', '/api/adresses'),
      chercher: () => request('POST', '/api/adresses/chercher'),
      importer: () => request('POST', '/api/adresses/importer'),
    },
    envoi: {
      get: () => request('GET', '/api/envoi'),
      config: (c) => request('PUT', '/api/envoi/config', c),
      oublier: () => request('DELETE', '/api/envoi/config'),
      apercu: () => request('GET', '/api/envoi/apercu'),
      envoyer: () => request('POST', '/api/envoi', {}),
      progres: () => request('GET', '/api/envoi/progres'),
    },
    securite: {
      bilan: () => request('GET', '/api/securite'),
      sauvegarder: () => request('POST', '/api/securite/sauvegarde'),
      cleDeSecours: () => request('POST', '/api/securite/cle-de-secours'),
    },
    sources: {
      liste: () => request('GET', '/api/sources'),
      maj: (id, corps) => request('PUT', '/api/sources/' + enc(id), corps),
    },
    carrieres: {
      liste: () => request('GET', '/api/carrieres'),
      ajouter: (lien, nom) => request('POST', '/api/carrieres', { lien, nom }),
      supprimer: (id) => request('DELETE', '/api/carrieres/' + enc(id)),
    },
    modelesCv: {
      liste: () => request('GET', '/api/modeles-cv'),
      choisir: (id) => request('PUT', '/api/modele-cv', { id }),
    },
    usage: {
      get: () => request('GET', '/api/usage'),
      actualiser: () => request('POST', '/api/usage/actualiser'),
    },
    bilan: () => request('GET', '/api/bilan'),
  };
})();
