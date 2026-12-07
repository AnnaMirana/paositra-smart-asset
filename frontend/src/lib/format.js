// Libellés affichés à l'écran (les valeurs techniques viennent de models.py : choices).

export const STATUTS_BS = {
    brouillon: 'Brouillon' ,
    en_attente_decision_dsid: 'En attente de la décision du DSID',
    en_attente_choix_autorite: "En attente du choix de l'autorité",
    en_attente_autorisation: "En attente d'autorisation",
    en_attente_validation: 'En attente de validation',
    valide: 'Validé',
    refuse: 'Refusé',
    partiellement_sorti: 'Partiellement sorti',
    sorti: 'Sorti',
    cloture: 'Clôturé (reliquat non livré)',
};

export const ETATS_LIGNE = {
    demandee: 'Demandée',
    autorisee: 'Autorisée',
    refusee: 'Refusée',
    validee: 'Validée',
    rejetee: 'Rejetée',
    partiellement_sortie: 'Partiellement sortie',
    cloturee: 'Reliquat clôturé non livré',
    sortie: 'Sortie',
};

export const TYPES_MOUVEMENT = {
    entree: 'Entrée en stock',
    sortie: 'Sortie',
    retour: 'Retour',
    controle_retour: 'Contrôle de retour',
    reintegration: 'Réintégration',
    reparation: 'Envoi en réparation',
    mise_hors_service: 'Mise hors service',
    perte: 'Perte déclarée',
    restitution: 'Restitution à l’entité',
    correction: 'Correction',
};

export const NATURES = {
    materiel: 'Matériel',
    logiciel: 'Logiciel',
    licence: 'Licence logicielle',
    abonnement: 'Abonnement',
    service: 'Service numérique',
};

export const STATUTS_ARTICLE = {
    en_stock: 'En stock (CAME)',
    sorti: 'Chez le demandeur',
    en_reparation: 'En réparation',
    hors_service: 'Hors service',
};

export const ETATS_REPARATION = {
    en_cours: 'En cours de réparation',
    terminee: 'Réparation effectuée',
    remise_en_stock: 'Remise en stock',
    restituee_entite: 'Restituée à l’entité',
    mise_hors_service: 'Mis hors service',
};

export const DECISIONS_REPARATION = {
    reparer: 'Réparer',
    remplacer: 'Remplacer',
    hors_service: 'Mettre hors service',
    autre: 'Autre décision',
};

export const DIAGNOSTICS_REPARATION = {
    en_attente: 'Diagnostic en attente',
    confirme: 'Problème signalé confirmé',
    infirme: 'Problème signalé infirmé',
};

export const NIVEAUX_GRAVITE = {
    aucun: { libelle: 'Aucune récidive', ton: 'gris' },
    info: { libelle: 'Première occurrence', ton: 'bleu' },
    vigilance: { libelle: 'Récidive — vigilance', ton: 'jaune' },
    critique: { libelle: 'Récidive — critique', ton: 'rouge' },
};

export const TYPES_SOLUTION = {
    conseil: 'Conseil / vérification',
    piece: 'Remplacement de pièce',
    remplacement_article: 'Remplacement de l’article',
    mise_hors_service: 'Mise hors service',
};

export const ORIGINES = { achat: 'Achat', don: 'Don' };
export const TYPES_ENTITE = { direction: 'Direction', agence: 'Agence', depot: 'Dépôt' };
export const ROLES_INTERVENTION = { autorisation: 'Autorisation DSID', validation: 'Validation DCA' };

// L'API renvoie une liste simple ; on accepte aussi un format paginé ({results: [...]}).
export const asList = (donnee) => (Array.isArray(donnee) ? donnee : donnee?.results ?? []);

const deuxChiffres = (n) => String(n).padStart(2, '0');

// Date du jour au format AAAA-MM-JJ (heure locale, pas UTC).
export function today() {
  const d = new Date();
  return `${d.getFullYear()}-${deuxChiffres(d.getMonth() + 1)}-${deuxChiffres(d.getDate())}`;
}

export function fmtDate(texte) {
  if (!texte) return '—';
  const [a, m, j] = String(texte).slice(0, 10).split('-');
  return a && m && j ? `${j}/${m}/${a}` : String(texte);
}

export function fmtDateHeure(texte) {
  if (!texte) return '—';
  const d = new Date(texte);
  if (Number.isNaN(d.getTime())) return String(texte);
  return `${deuxChiffres(d.getDate())}/${deuxChiffres(d.getMonth() + 1)}/${d.getFullYear()} ${deuxChiffres(
    d.getHours(),
  )}:${deuxChiffres(d.getMinutes())}`;
}

// « Catégorie — Type (marque) » : libellé d'un type d'article dans les listes déroulantes.
export function libelleType(t) {
  return `${t.categorie_nom} — ${t.nom_type_article}${t.marque ? ` (${t.marque})` : ''}`;
}

// Libellé d'expiration : « Expire le jj/mm/aaaa (dans N j) ».
export function libelleExpiration(type) {
  if (!type?.date_expiration) return null;
  const jours = type.jours_restants;
  if (jours === null || jours === undefined) return `Expire le ${fmtDate(type.date_expiration)}`;
  if (jours < 0) return `Expiré depuis ${Math.abs(jours)} j`;
  if (jours === 0) return 'Expire aujourd’hui';
  return `Expire dans ${jours} j (${fmtDate(type.date_expiration)})`;
}