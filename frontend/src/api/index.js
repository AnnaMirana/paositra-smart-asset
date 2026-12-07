
// Toutes les fonctions qui communiquent avec l'API Django.
import {
  construireQuery,
  requete,
  requeteMultipart,
  requeteMultipartDonnees,
} from './client';

import { asList } from '../lib/format';

export const api = {
  // --- Authentification ---
  me: () => requete('GET', '/auth/me/'),

  // Connexion avec le nom complet et le mot de passe uniquement.
  login: (nom, password) =>
    requete('POST', '/auth/login/', {
      nom,
      password,
    }),

  logout: () => requete('POST', '/auth/logout/'),

  changerMotDePasse: (donnees) =>
    requete('POST', '/auth/changer-mot-de-passe/', donnees),

  // --- Lecture / création génériques ---
  list: (ressource, params) =>
    requete(
      'GET',
      `/${ressource}/${construireQuery(params)}`
    ).then(asList),

  get: (ressource, id) =>
    requete('GET', `/${ressource}/${id}/`),

  create: (ressource, donnees) =>
    requete('POST', `/${ressource}/`, donnees),

  update: (ressource, id, donnees) =>
    requete('PATCH', `/${ressource}/${id}/`, donnees),

  renvoyerMotDePasse: (id) =>
    requete(
      'POST',
      `/utilisateurs/${id}/renvoyer-mot-de-passe/`
    ),

  // --- Stock ---
  stock: (typeId) =>
    requete('GET', `/types-article/${typeId}/stock/`),

  referencesCame: (typeId) =>
    requete('GET', `/types-article/${typeId}/references-came/`),

  scannerArticle: (code) =>
    requete('GET', `/articles/scanner/${construireQuery({ code })}`),

  etiquettesQrUrl: (params = {}) =>
    `/api/articles/etiquettes-qr/${construireQuery(params)}`,

  qrSvgUrl: (articleId) => `/api/articles/${articleId}/qr-svg/`,

  imprimerDocumentUrl: (ressource, id, format = 'pdf') =>
    `/api/${ressource}/${id}/imprimer-${format}/`,

  // --- Entrées ---
  ajouterLigneEntree: (entreeId, donnees) =>
    requete(
      'POST',
      `/entrees/${entreeId}/ajouter_ligne/`,
      donnees
    ),

  confirmerReceptionEntree: (entreeId, receptions) =>
    requete(
      'POST',
      `/entrees/${entreeId}/confirmer_reception/`,
      { receptions }
    ),

  importerCsvEntree: (donnees, fichier, verifier = false) =>
    requeteMultipartDonnees(
      'POST',
      `/entrees/importer-csv/${verifier ? '?verifier=1' : ''}`,
      donnees,
      fichier,
      'fichier'
    ),

  // --- Maintenance / réparations ---
  reparations: (params) =>
    requete('GET', `/reparations/${construireQuery(params)}`).then(asList),

  envoyerReparation: (donnees) =>
    requete('POST', '/reparations/envoyer/', donnees),

  terminerReparation: (id, commentaire) =>
    requete('POST', `/reparations/${id}/terminer/`, { commentaire }),

  remettreEnStock: (id, motif) =>
    requete('POST', `/reparations/${id}/remettre-en-stock/`, { motif }),

  restituerEntite: (id, motif) =>
    requete('POST', `/reparations/${id}/restituer-entite/`, { motif }),

  televerserDocumentReparation: (id, fichier) =>
    requeteMultipart(
      'POST',
      `/reparations/${id}/televerser-document/`,
      fichier,
      'document_fichier'
    ),

  analyserReparation: (id) =>
    requete('GET', `/reparations/${id}/analyse/`),

  diagnostiquerReparation: (id, donnees) =>
    requete('POST', `/reparations/${id}/diagnostiquer/`, donnees),

  approuverHorsService: (id, motif) =>
    requete('POST', `/reparations/${id}/approuver-hors-service/`, { motif }),

  refuserHorsService: (id, destination, motif) =>
    requete('POST', `/reparations/${id}/refuser-hors-service/`, { destination, motif }),

  confirmerHorsService: (id) =>
    requete('POST', `/reparations/${id}/confirmer-hors-service/`, {}),

  // --- Catalogue des pannes et solutions ---
  problemes: (params) =>
    requete('GET', `/problemes/${construireQuery(params)}`).then(asList),

  solutions: (params) =>
    requete('GET', `/solutions/${construireQuery(params)}`).then(asList),

  // --- Stock détenu par une entité (demandeur) ---
  monStock: (entiteId) =>
    requete('GET', `/mon-stock/${construireQuery({ entite: entiteId })}`),

  // --- Workflow du bon de sortie ---
  ajouterLigneBon: (bonId, donnees) =>
    requete(
      'POST',
      `/bons-sortie/${bonId}/ajouter_ligne/`,
      donnees
    ),

  soumettre: (bonId) =>
    requete('POST', `/bons-sortie/${bonId}/soumettre/`),

  choisirAutorite: (bonId, autorite) =>
    requete(
      'POST',
      `/bons-sortie/${bonId}/choisir_autorite/`,
      { autorite }
    ),

  decider: (ligneId, quantite, motif) =>
    requete(
      'POST',
      `/lignes-bsortie/${ligneId}/decider/`,
      { quantite, motif }
    ),

  autoriser: (ligneId, quantite, motif) =>
    requete(
      'POST',
      `/lignes-bsortie/${ligneId}/autoriser/`,
      { quantite, motif }
    ),

  optionsSortie: (bonId) =>
    requete('GET', `/sorties/options/?bon_sortie=${bonId}`),

  effectuerSortie: (donnees) =>
    requete('POST', '/sorties/effectuer/', donnees),

  cloturerReliquat: (bonId, motif) =>
    requete('POST', '/sorties/cloturer-reliquat/', { bon_sortie: bonId, motif }),

  televerserDocumentBon: (id, fichier) =>
    requeteMultipart(
      'POST',
      `/bons-sortie/${id}/televerser-document/`,
      fichier,
      'document_fichier'
    ),

  televerserDocumentEntree: (id, fichier) =>
    requeteMultipart(
      'POST',
      `/entrees/${id}/televerser-document/`,
      fichier,
      'document_fichier'
    ),

  televerserPreuveSortie: (id, fichier) =>
    requeteMultipart(
      'POST',
      `/sorties/${id}/televerser-preuve/`,
      fichier,
      'document_livraison'
    ),

  exporter: (ressource, format = 'excel', params = {}) => {
    const query = construireQuery(params);

    window.open(
      `/api/${ressource}/export-${format}/${query}`,
      '_blank',
      'noopener,noreferrer'
    );
  },

  exporterMonStock: (format = 'excel', entiteId) => {
    const query = construireQuery({ entite: entiteId });
    window.open(
      `/api/mon-stock/export-${format}/${query}`,
      '_blank',
      'noopener,noreferrer'
    );
  },
};
