// Qui voit quel bouton ?
//
// IMPORTANT : ces fonctions ne servent qu'à ne pas afficher des boutons inutiles.
// La vraie vérification est faite par le serveur (backend/inventaire/services.py, constantes ROLES_*) :
// même si quelqu'un contournait l'interface, le serveur refuserait (réponse 403).
// Si tu changes un rôle autorisé dans services.py, change-le aussi ici.

const a = (utilisateur, roles) =>
    Boolean(utilisateur && (utilisateur.is_superuser || utilisateur.role === 'admin' || roles.includes(utilisateur.role)));

export const ROLES_SOUMISSION = ['demandeur', 'agent_direction'];
export const ROLES_CHOIX_AUTORITE = ['agent_dsid'];
export const ROLES_AUTORISATION = ['dg', 'dga', 'directeur_dsid'];
export const ROLES_SORTIE = ['agent_came'];
export const ROLES_RECEPTION = ['agent_came'];
// Les actions de réparation sont réservées à l'agent de maintenance (pas au CAME).
export const ROLES_MAINTENANCE = ['agent_maintenance'];
// Envoi : CAME et demandeur (article de son entité). Actions : maintenance seule.
// L'agent de maintenance ne crée pas de dossier : il le suit et le clôture.
export const ROLES_ENVOI_REPARATION = ['agent_came', 'demandeur'];
// L'import CSV suit la règle de saisie des entrées (services.ROLES_IMPORT_ENTREE).
export const ROLES_IMPORT_ENTREE = ['agent_dsid', 'agent_came'];

// Le serveur exige exactement le rôle Agent DSID (sans exemption administrateur).
export const peutChoisirAutorite = (u) =>
  Boolean(u && ROLES_CHOIX_AUTORITE.includes(u.role));

export const peutDeciderDsid = (u) =>
  Boolean(u && ROLES_CHOIX_AUTORITE.includes(u.role));

export const peutSortir = (u) => a(u, ROLES_SORTIE);

export const peutReceptionner = (u) => a(u, ROLES_RECEPTION);

export const peutImporterEntree = (u) => a(u, ROLES_IMPORT_ENTREE);

// Les décisions et clôtures de maintenance sont strictement réservées à ce rôle.
export const peutMaintenir = (u) =>
  Boolean(u && ROLES_MAINTENANCE.includes(u.role));

export const peutDeciderHorsService = (u) =>
  Boolean(u && (u.is_superuser || u.role === 'admin'));

export const peutEnvoyerReparation = (u) => a(u, ROLES_ENVOI_REPARATION);

export const peutAutoriserRole = (u) =>
  Boolean(u && ROLES_AUTORISATION.includes(u.role));

// Seul le compte du rôle exactement désigné par le DSID peut décider
// (le serveur applique la même règle, sans exemption administrateur).
export const peutAutoriserLigne = (u, bon) =>
  Boolean(u && bon && bon.autorite_choisie && u.role === bon.autorite_choisie);

// Rôle capable de soumettre un bon (sans tenir compte de qui l'a créé).
export const peutSoumettreRole = (u) => a(u, ROLES_SOUMISSION);

// Soumettre un bon précis : seulement son créateur (ou un super-utilisateur).
export const peutSoumettre = (u, bon) =>
    Boolean(u && bon && peutSoumettreRole(u) && (u.is_superuser || bon.utilisateur === u.id));

// L'auditeur consulte seulement : on lui cache les boutons de création.
export const peutEcrire = (u) => Boolean(u && (u.is_superuser || u.role === 'admin' || u.role === 'agent_came'));