// src/pages/Entrees.jsx
import { Fragment, useRef, useState } from 'react';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Alert, Badge, Card, Empty, ErreurChargement, Field, Loading, PageHeader } from '../components/ui';
import LignesEditor from '../components/LignesEditor';
import { fmtDate, fmtDateHeure, ORIGINES } from '../lib/format';
import { useLoad } from '../lib/hooks';
import { peutEcrire, peutImporterEntree, peutReceptionner } from '../lib/roles';

// --- Import CSV -------------------------------------------------------------

const MODELE_CSV = [
  '\ufefftype_article;ref_article;num_serie;quantite',
  'Ordinateur portable;PC-0001;SN-0001;1',
  'Ordinateur portable;PC-0002;SN-0002;1',
  'Cartouche encre;;;10',
  '',
].join('\r\n');

function telechargerModeleCsv() {
  const blob = new Blob([MODELE_CSV], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const lien = document.createElement('a');
  lien.href = url;
  lien.download = 'modele_import_entree.csv';
  lien.click();
  URL.revokeObjectURL(url);
}

function analyserCsv(texte) {
  const lignes = [];
  let champs = [];
  let champ = '';
  let guillemets = false;
  for (let i = 0; i < texte.length; i += 1) {
    const c = texte[i];
    if (guillemets) {
      if (c === '"' && texte[i + 1] === '"') { champ += '"'; i += 1; }
      else if (c === '"') guillemets = false;
      else champ += c;
    } else if (c === '"') guillemets = true;
    else if (c === ';' || c === ',') { champs.push(champ); champ = ''; }
    else if (c === '\n') { champs.push(champ); lignes.push(champs); champs = []; champ = ''; }
    else if (c !== '\r') champ += c;
  }
  if (champ || champs.length) { champs.push(champ); lignes.push(champs); }
  return lignes.filter((ligne) => ligne.some((valeur) => String(valeur).trim() !== ''));
}

// « Ordinateur portable (Informatique) » -> « ordinateur portable »
const normaliserType = (libelle) =>
  String(libelle || '').replace(/\s*\([^)]*\)\s*$/, '').trim().toLowerCase();

export default function Entrees() {
  const { user } = useAuth();
  const [nouveauMode, setNouveauMode] = useState(false);
  const [refEntree, setRefEntree] = useState('');
  const [fournisseurId, setFournisseurId] = useState('');
  const [origine, setOrigine] = useState('achat');
  const [documentEntree, setDocumentEntree] = useState(null);
  const [lignes, setLignes] = useState([{ type_article: '', quantite: '' }]);
  const [erreur, setErreur] = useState('');
  const justificatifInputRef = useRef(null);

  // États pour la modale de détail et la liste des articles individuels d'une ligne
  const [entreeSelectionnee, setEntreeSelectionnee] = useState(null);
  const [articlesModal, setArticlesModal] = useState(null); // { titreType, articles: [] }
  const [loadingArticles, setLoadingArticles] = useState(false);

  // Réception physique : quantités saisies par le CAME, ligne par ligne.
  const [receptions, setReceptions] = useState({});
  // Identités manuelles des exemplaires individuels : { [ligneId]: [{ref, qr, serie}] }
  const [identites, setIdentites] = useState({});
  const [erreurReception, setErreurReception] = useState('');
  const [receptionEnCours, setReceptionEnCours] = useState(false);

  // Import CSV : formulaire, vérification puis import.
  const [importMode, setImportMode] = useState(false);
  const [importRef, setImportRef] = useState('');
  const [importDate, setImportDate] = useState(new Date().toISOString().slice(0, 10));
  const [importOrigine, setImportOrigine] = useState('achat');
  const [importFournisseur, setImportFournisseur] = useState('');
  const [importFichier, setImportFichier] = useState(null);
  const [importRapport, setImportRapport] = useState(null);
  const [importErreur, setImportErreur] = useState('');
  const [importEnCours, setImportEnCours] = useState(false);
  const importTermine = Boolean(importRapport?.ref_entree);

  const { data: fournisseurs } = useLoad(() => api.list('fournisseurs'), []);
  const { data: types } = useLoad(() => api.list('types-article'), []);
  const { data: entrees, loading, error, reload } = useLoad(() => api.list('entrees'), []);

  const enAttenteReception = (entree) => entree.statut === 'en_attente_reception';

  const identiteVide = () => ({
    ref_article: '',
    num_serie: '',
  });

  function ouvrirDetailEntree(entree) {
    setEntreeSelectionnee(entree);
    setArticlesModal(null);
    setErreurReception('');
    setReceptions(
      Object.fromEntries(
        (entree.lignes || []).map((l) => [l.id, String(l.quantite)]),
      ),
    );
    setIdentites(
      Object.fromEntries(
        (entree.lignes || []).map((l) => [
          l.id,
          l.gestion_individuelle
            ? Array.from({ length: l.quantite }, identiteVide)
            : [],
        ]),
      ),
    );
  }

  function changerQuantiteRecue(ligne, valeur) {
    setReceptions((ancien) => ({ ...ancien, [ligne.id]: valeur }));
    if (!ligne.gestion_individuelle) return;

    const nombre = Math.max(
      0,
      Math.min(Number(valeur || 0), ligne.quantite),
    );
    setIdentites((ancien) => {
      const actuelles = ancien[ligne.id] || [];
      return {
        ...ancien,
        [ligne.id]: Array.from(
          { length: nombre },
          (_, index) => actuelles[index] || identiteVide(),
        ),
      };
    });
  }

  function changerIdentite(ligneId, index, champ, valeur) {
    setIdentites((ancien) => {
      const lignes = [...(ancien[ligneId] || [])];
      lignes[index] = { ...lignes[index], [champ]: valeur };
      return { ...ancien, [ligneId]: lignes };
    });
  }

  // Fonction pour récupérer et afficher les articles individuels de cette ligne d'entrée spécifique
  async function voirArticlesLigne(ligneEntreeId, nomType) {
    setLoadingArticles(true);
    try {
      const tousArticles = await api.list('articles');

      // On filtre les articles rattachés exactement à cette ligne d'entrée
      const articlesFiltres = (tousArticles || []).filter(a => {
        return String(a.ligne_entree) === String(ligneEntreeId);
      });

      setArticlesModal({
        titre: nomType,
        articles: articlesFiltres
      });
    } catch (err) {
      alert("Erreur lors du chargement des articles : " + err.message);
    } finally {
      setLoadingArticles(false);
    }
  }

  async function enregistrerEntree(e) {
    e.preventDefault();
    setErreur('');
    try {
      if (!documentEntree) throw new Error('Le document justificatif de l’entrée est obligatoire.');
      const entree = await api.create('entrees', {
        ref_entree: refEntree.trim(),
        date_entree: new Date().toISOString().slice(0, 10),
        origine,
        fournisseur: fournisseurId,
      });
      const echecs = [];
      try {
        await api.televerserDocumentEntree(entree.id, documentEntree);
      } catch (err) {
        echecs.push(`Justificatif d’entrée : ${err.message}`);
      }
      for (const [index, l] of lignes.entries()) {
        if (l.type_article && l.quantite) {
          try {
            await api.ajouterLigneEntree(entree.id, {
              type_article: l.type_article,
              quantite: parseInt(l.quantite, 10),
            });
          } catch (err) {
            echecs.push(`Ligne ${index + 1} : ${err.message}`);
          }
        }
      }
      if (echecs.length) {
        setErreur(`Entrée ${entree.ref_entree} créée, mais certains éléments ont échoué : ${echecs.join(' ; ')}`);
      }
      setNouveauMode(false);
      setRefEntree('');
      setDocumentEntree(null);
      setLignes([{ type_article: '', quantite: '' }]);
      reload();
    } catch (err) {
      setErreur(err.message);
      reload();
    }
  }

  async function confirmerReception() {
    setErreurReception('');
    const saisies = entreeSelectionnee.lignes.map((l) => {
      const brut = receptions[l.id];
      return {
        ligne: l,
        quantite_recue:
          brut === '' || brut === undefined ? NaN : Number(brut),
      };
    });

    const invalide = saisies.find(
      (s) =>
        Number.isNaN(s.quantite_recue) ||
        s.quantite_recue < 0 ||
        s.quantite_recue > s.ligne.quantite,
    );
    if (invalide) {
      setErreurReception(
        `Quantité reçue invalide pour « ${invalide.ligne.type_article_nom} » : indique un nombre entre 0 et ${invalide.ligne.quantite}.`,
      );
      return;
    }

    for (const s of saisies) {
      if (!s.ligne.gestion_individuelle || s.quantite_recue === 0) {
        continue;
      }

      const exemplaires = identites[s.ligne.id] || [];
      if (exemplaires.length !== s.quantite_recue) {
        setErreurReception(
          `« ${s.ligne.type_article_nom} » : renseigne l'identité de chacun des ${s.quantite_recue} exemplaire(s) reçu(s).`,
        );
        return;
      }

      const sansIdentite = exemplaires.findIndex(
        (exemplaire) =>
          !exemplaire.ref_article.trim(),
      );
      if (sansIdentite !== -1) {
        setErreurReception(
          `« ${s.ligne.type_article_nom} », exemplaire n°${sansIdentite + 1} : indique la référence unique.`,
        );
        return;
      }
    }

    setReceptionEnCours(true);
    try {
      const maj = await api.confirmerReceptionEntree(
        entreeSelectionnee.id,
        saisies.map((s) => ({
          ligne: s.ligne.id,
          quantite_recue: s.quantite_recue,
          articles: s.ligne.gestion_individuelle
            ? (identites[s.ligne.id] || [])
              .slice(0, s.quantite_recue)
              .map((exemplaire) => ({
                ref_article: exemplaire.ref_article.trim(),
                num_serie: exemplaire.num_serie.trim(),
              }))
            : [],
        })),
      );
      setEntreeSelectionnee(maj);
      setArticlesModal(null);
      reload();
    } catch (err) {
      setErreurReception(err.message);
    } finally {
      setReceptionEnCours(false);
    }
  }

  // --- Import CSV ---

  function ouvrirImport() {
    const jour = new Date().toISOString().slice(0, 10);
    setImportMode(true);
    setImportRef(`IMP-${jour.replaceAll('-', '')}-001`);
    setImportDate(jour);
    setImportOrigine('achat');
    setImportFournisseur('');
    setImportFichier(null);
    setImportRapport(null);
    setImportErreur('');
  }

  function fermerImport() {
    setImportMode(false);
    setImportRapport(null);
    setImportErreur('');
  }

  function donneesImport() {
    return {
      ref_entree: importRef.trim(),
      date_entree: importDate,
      origine: importOrigine,
      fournisseur: importOrigine === 'achat' ? importFournisseur : undefined,
    };
  }

  function problemeFormulaireImport() {
    if (!importRef.trim()) return "Indique la référence de l'entrée.";
    if (!importDate) return "Indique la date de l'entrée.";
    if (importOrigine === 'achat' && !importFournisseur) return "Choisis le fournisseur de l'achat.";
    if (!importFichier) return 'Choisis le fichier CSV à importer.';
    return '';
  }

  async function verifierImport() {
    const probleme = problemeFormulaireImport();
    if (probleme) { setImportErreur(probleme); return; }
    setImportEnCours(true);
    setImportErreur('');
    try {
      const reponse = await api.importerCsvEntree(donneesImport(), importFichier, true);
      setImportRapport(reponse.rapport);
    } catch (err) {
      if (err?.data?.rapport) setImportRapport(err.data.rapport);
      setImportErreur(err?.data?.erreur || err.message);
    } finally {
      setImportEnCours(false);
    }
  }

  async function lancerImport() {
    const probleme = problemeFormulaireImport();
    if (probleme) { setImportErreur(probleme); return; }
    setImportEnCours(true);
    setImportErreur('');
    try {
      const reponse = await api.importerCsvEntree(donneesImport(), importFichier, false);
      setImportRapport(reponse.rapport);
      reload();
    } catch (err) {
      if (err?.data?.rapport) setImportRapport(err.data.rapport);
      setImportErreur(err?.data?.erreur || err.message);
    } finally {
      setImportEnCours(false);
    }
  }

  async function prefillDepuisFichierImporte() {
    setErreurReception('');
    try {
      const reponse = await fetch(entreeSelectionnee.document_fichier_url, { credentials: 'same-origin' });
      if (!reponse.ok) throw new Error('Fichier importé illisible.');
      const texte = await reponse.text();
      const lignesCsv = analyserCsv(texte.replace(/^\ufeff/, ''));
      if (lignesCsv.length < 2) throw new Error('Le fichier importé ne contient aucune ligne.');
      const entete = lignesCsv[0].map((cellule) => cellule.trim().toLowerCase());
      const indexDe = (nom) => entete.indexOf(nom);
      const iType = indexDe('type_article');
      if (iType === -1) throw new Error('Colonne type_article absente du fichier importé.');
      const iRef = indexDe('ref_article');
      const iSerie = indexDe('num_serie');
      const iQuantite = indexDe('quantite');

      const parType = new Map();
      lignesCsv.slice(1).forEach((ligne) => {
        const cle = normaliserType(ligne[iType]);
        if (!cle) return;
        const cumul = parType.get(cle) || { identites: [], quantite: 0 };
        cumul.quantite += Math.max(parseInt(ligne[iQuantite] || '1', 10) || 1, 1);
        const reference = iRef >= 0 ? String(ligne[iRef] || '').trim() : '';
        if (reference) {
          cumul.identites.push({
            ref_article: reference,
            num_serie: iSerie >= 0 ? String(ligne[iSerie] || '').trim() : '',
          });
        }
        parType.set(cle, cumul);
      });

      const nouvellesReceptions = {};
      const nouvellesIdentites = {};
      let lignesTrouvees = 0;
      (entreeSelectionnee.lignes || []).forEach((ligne) => {
        const donnees = parType.get(normaliserType(ligne.type_article_nom));
        if (!donnees) {
          nouvellesReceptions[ligne.id] = '0';
          nouvellesIdentites[ligne.id] = [];
          return;
        }
        lignesTrouvees += 1;
        if (ligne.gestion_individuelle) {
          const nombre = Math.min(donnees.identites.length, ligne.quantite);
          nouvellesReceptions[ligne.id] = String(nombre);
          nouvellesIdentites[ligne.id] = Array.from({ length: nombre }, (_, index) => donnees.identites[index]);
        } else {
          nouvellesReceptions[ligne.id] = String(Math.min(donnees.quantite, ligne.quantite));
          nouvellesIdentites[ligne.id] = [];
        }
      });
      if (!lignesTrouvees) {
        throw new Error("Aucune ligne du fichier importé ne correspond aux types de cette entrée.");
      }
      setReceptions(nouvellesReceptions);
      setIdentites(nouvellesIdentites);
    } catch (err) {
      setErreurReception(err.message);
    }
  }

  if (loading && !entrees) return <Loading />;
  if (error && !entrees) return <ErreurChargement erreur={error} onRetry={reload} />;

  return (
    <>
      <PageHeader titre="Entrées en Stock" sousTitre="Enregistrement des approvisionnements et dons.">
        <button type="button" className="btn" onClick={() => api.exporter('entrees', 'excel')}>Excel</button>
        <button type="button" className="btn" onClick={() => api.exporter('entrees', 'pdf')}>PDF</button>
        {peutImporterEntree(user) && (
          <button type="button" className="btn" onClick={ouvrirImport}>Importer un CSV</button>
        )}
        {peutEcrire(user) && (
          <button type="button" className="btn btn-primary" onClick={() => setNouveauMode(!nouveauMode)}>
            {nouveauMode ? 'Fermer' : '+ Nouvelle entrée'}
          </button>
        )}
      </PageHeader>
      {!nouveauMode && erreur && <Alert type="erreur">{erreur}</Alert>}

      {/* MODALE DE DÉTAIL DE L'ENTRÉE */}
      {entreeSelectionnee && (
        <div className="modal-backdrop" style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <div className="card" style={{ background: '#fff', padding: '2rem', borderRadius: '8px', width: '90%', maxWidth: '850px', maxHeight: '90vh', overflowY: 'auto' }}>
            <h2>Détail de l'Entrée : {entreeSelectionnee.ref_entree}</h2>
            <div className="form-actions">
              <a className="btn" href={api.imprimerDocumentUrl('entrees', entreeSelectionnee.id, 'pdf')} target="_blank" rel="noreferrer">Imprimer PDF</a>
              <a className="btn" href={api.imprimerDocumentUrl('entrees', entreeSelectionnee.id, 'excel')} target="_blank" rel="noreferrer">Imprimer Excel</a>
              {entreeSelectionnee.lignes?.some((l) => l.gestion_individuelle && (l.quantite_recue || 0) > 0) && (
                <a className="btn" href={api.etiquettesQrUrl({ entree: entreeSelectionnee.id })} target="_blank" rel="noreferrer">Étiquettes QR</a>
              )}
            </div>
            <hr style={{ margin: '1rem 0' }} />
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.5rem' }}>
              <p><strong>Date d'arrivée :</strong> {fmtDate(entreeSelectionnee.date_entree)}</p>
              <p><strong>Origine :</strong> {ORIGINES[entreeSelectionnee.origine] || entreeSelectionnee.origine}</p>
              <p><strong>Fournisseur :</strong> {entreeSelectionnee.fournisseur_nom || '—'}</p>
              <p><strong>Enregistré par :</strong> {entreeSelectionnee.utilisateur_nom || '—'}</p>
              <p>
                <strong>Statut :</strong>{' '}
                <Badge ton={enAttenteReception(entreeSelectionnee) ? 'jaune' : entreeSelectionnee.reception_partielle ? 'jaune' : 'vert'}>
                  {entreeSelectionnee.statut_libelle || entreeSelectionnee.statut}
                </Badge>
              </p>
              {!enAttenteReception(entreeSelectionnee) && (
                <p>
                  <strong>Réception confirmée :</strong>{' '}
                  {entreeSelectionnee.reception_confirmee_par_nom || '—'}
                  {entreeSelectionnee.reception_confirmee_le
                    ? ` le ${fmtDateHeure(entreeSelectionnee.reception_confirmee_le)}`
                    : ''}
                </p>
              )}
            </div>

            {enAttenteReception(entreeSelectionnee) && (
              <Alert type="info">
                Le stock n'est pas encore crédité : le CAME doit confirmer les quantités réellement reçues.
              </Alert>
            )}

            <div style={{ margin: '1rem 0' }}>
              {entreeSelectionnee.document_fichier_url ? (
                <a href={entreeSelectionnee.document_fichier_url} target="_blank" rel="noreferrer">Consulter le document</a>
              ) : (['agent_dsid', 'agent_came', 'admin'].includes(user?.role) || user?.is_superuser) ? (
                <>
                  <button type="button" className="btn" onClick={() => justificatifInputRef.current?.click()}>
                    Ajouter un justificatif
                  </button>
                  <input ref={justificatifInputRef} type="file" accept=".pdf,.jpg,.jpeg,.png" hidden onChange={async (e) => {
                  const fichier = e.target.files?.[0]; if (!fichier) return;
                  try { const maj = await api.televerserDocumentEntree(entreeSelectionnee.id, fichier); setEntreeSelectionnee(maj); reload(); }
                  catch (err) { alert('Téléversement impossible : ' + err.message); }
                  e.target.value = '';
                }} />
                </>
              ) : null}
            </div>

            {enAttenteReception(entreeSelectionnee) && peutReceptionner(user)
              && (entreeSelectionnee.document_est_csv
                || /\.csv(\?.*)?$/i.test(entreeSelectionnee.document_fichier_url || '')) && (
                <div style={{ marginBottom: '1rem' }}>
                  <button type="button" className="btn" onClick={prefillDepuisFichierImporte}>
                    Pré-remplir la réception depuis le fichier importé
                  </button>
                  <p style={{ fontSize: '0.8rem', color: '#64748b', margin: '0.35rem 0 0' }}>
                    Les quantités et les identités sont relues dans le CSV joint ; vérifiez puis confirmez.
                  </p>
                </div>
              )}

            <h3 style={{ marginTop: '1.5rem' }}>Contenu du lot (Cliquez sur une quantité pour voir les articles)</h3>
            {(!entreeSelectionnee.lignes || entreeSelectionnee.lignes.length === 0) ? (
              <p>Aucune ligne enregistrée pour cette entrée.</p>
            ) : (
              <table className="table" style={{ width: '100%', marginTop: '0.5rem', fontSize: '0.9rem' }}>
                <thead>
                  <tr>
                    <th>Type d'article</th>
                    <th>Quantité attendue</th>
                    <th>Quantité reçue</th>
                  </tr>
                </thead>
                <tbody>
                  {entreeSelectionnee.lignes.map((l) => {
                    const enReception = enAttenteReception(entreeSelectionnee) && peutReceptionner(user);
                    const exemplaires = identites[l.id] || [];

                    return (
                      <Fragment key={l.id}>
                        <tr>
                          <td><strong>{l.type_article_nom || l.type_article}</strong></td>
                          <td>{l.quantite} unité(s)</td>
                          <td>
                            {enReception ? (
                              <input
                                type="number"
                                min="0"
                                max={l.quantite}
                                value={receptions[l.id] ?? ''}
                                onChange={(e) =>
                                  changerQuantiteRecue(l, e.target.value)
                                }
                                style={{ width: '90px' }}
                              />
                            ) : (
                              <button
                                type="button"
                                onClick={() => voirArticlesLigne(l.id, l.type_article_nom || l.type_article)}
                                style={{ background: '#e0f2fe', border: '1px solid #bae6fd', color: '#0369a1', padding: '4px 10px', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
                                title="Cliquer pour afficher la liste des articles individuels"
                              >
                                {`${l.quantite_recue ?? 0} / ${l.quantite} 🔍`}
                              </button>
                            )}
                          </td>
                        </tr>

                        {enReception && l.gestion_individuelle && exemplaires.length > 0 && (
                          <tr>
                            <td colSpan={3} style={{ background: '#f8fafc' }}>
                              <p style={{ margin: '0 0 0.5rem', fontWeight: 'bold' }}>
                                Identifiez chaque exemplaire reçu — référence unique obligatoire, n° de série facultatif. Le QR est généré automatiquement.
                              </p>
                              {exemplaires.map((exemplaire, index) => (
                                <div
                                  key={index}
                                  style={{
                                    display: 'grid',
                                    gridTemplateColumns: 'auto 1fr 1fr',
                                    gap: '0.5rem',
                                    alignItems: 'end',
                                    marginBottom: '0.5rem',
                                  }}
                                >
                                  <strong style={{ paddingBottom: '0.5rem' }}>#{index + 1}</strong>
                                  <Field label="Réf. article">
                                    <input
                                      value={exemplaire.ref_article}
                                      onChange={(e) => changerIdentite(l.id, index, 'ref_article', e.target.value)}
                                      placeholder="Réf. constructeur"
                                    />
                                  </Field>
                                  <Field label="N° de série (facultatif)">
                                    <input
                                      value={exemplaire.num_serie}
                                      onChange={(e) => changerIdentite(l.id, index, 'num_serie', e.target.value)}
                                    />
                                  </Field>
                                </div>
                              ))}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            )}

            {enAttenteReception(entreeSelectionnee) && peutReceptionner(user) && (
              <div style={{ marginTop: '1rem' }}>
                <Alert type="erreur">{erreurReception}</Alert>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={receptionEnCours}
                  onClick={confirmerReception}
                >
                  {receptionEnCours ? 'Confirmation…' : 'Confirmer la réception physique'}
                </button>
              </div>
            )}
            {!enAttenteReception(entreeSelectionnee) && erreurReception && (
              <Alert type="erreur">{erreurReception}</Alert>
            )}

            {/* SOUS-SECTION : LISTE DES ARTICLES INDIVIDUELS DE LA LIGNE SÉLECTIONNÉE */}
            {loadingArticles && <p style={{ marginTop: '1rem' }}>Chargement des articles individuels...</p>}

            {articlesModal && (
              <div style={{ marginTop: '2rem', background: '#f8fafc', padding: '1rem', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                <h4>Exemplaires individuels pour : {articlesModal.titre} ({articlesModal.articles.length} trouvés)</h4>
                {articlesModal.articles.length === 0 ? (
                  <p style={{ fontSize: '0.85rem', color: '#64748b' }}>Aucun article individuel enregistré pour ce type (peut-être géré en stock global consommable).</p>
                ) : (
                  <div className="table-wrap" style={{ maxHeight: '250px', overflowY: 'auto', marginTop: '0.5rem' }}>
                    <table className="table" style={{ width: '100%', fontSize: '0.85rem' }}>
                      <thead>
                        <tr>
                          <th>Réf. Article</th>
                          <th>N° de Série</th>
                          <th>Code QR</th>
                        </tr>
                      </thead>
                      <tbody>
                        {articlesModal.articles.map((art) => (
                          <tr key={art.id}>
                            <td><strong>{art.ref_article || '—'}</strong></td>
                            <td>{art.num_serie || '—'}</td>
                            <td>{art.qr_code || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            <div style={{ marginTop: '2rem', textAlign: 'right' }}>
              <button type="button" className="btn btn-secondary" onClick={() => { setEntreeSelectionnee(null); setArticlesModal(null); }}>
                Fermer
              </button>
            </div>
          </div>
        </div>
      )}

      {nouveauMode && (
        <Card titre="Nouvel arrivage de matériel">
          <form onSubmit={enregistrerEntree}>
            <Alert type="erreur">{erreur}</Alert>
            <div className="form-grille">
              <Field label="Référence de l'entrée">
                <input value={refEntree} onChange={(e) => setRefEntree(e.target.value)} required placeholder="Ex: ENT-2026-001" />
              </Field>
              <Field label="Fournisseur">
                <select value={fournisseurId} onChange={(e) => setFournisseurId(e.target.value)} required>
                  <option value="">— Sélectionner —</option>
                  {(fournisseurs || []).map((f) => (
                    <option key={f.id} value={f.id}>{f.nom_fournisseur}</option>
                  ))}
                </select>
              </Field>
              <Field label="Origine">
                <select value={origine} onChange={(e) => setOrigine(e.target.value)}>
                  {Object.entries(ORIGINES).map(([valeur, libelle]) => (
                    <option key={valeur} value={valeur}>{libelle}</option>
                  ))}
                </select>
              </Field>
            </div>
            <Field label="Document justificatif de l’entrée (obligatoire)">
              <input type="file" accept=".pdf,.jpg,.jpeg,.png" required onChange={(e) => setDocumentEntree(e.target.files?.[0] || null)} />
            </Field>
            <h3>Contenu du lot</h3>
            <LignesEditor types={types || []} lignes={lignes} onChange={setLignes} />
            <p style={{ fontSize: '0.85rem', color: '#64748b', marginTop: '0.5rem' }}>
              L'entrée sera d'abord en attente de réception : le stock ne sera crédité qu'après confirmation physique par le CAME.
            </p>
            <div className="form-actions">
              <button type="submit" className="btn btn-primary">Enregistrer l'entrée (réception à confirmer)</button>
            </div>
          </form>
        </Card>
      )}

      {importMode && (
        <div className="modal-backdrop" style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <div className="card" style={{ background: '#fff', padding: '2rem', borderRadius: '8px', width: '92%', maxWidth: '900px', maxHeight: '90vh', overflowY: 'auto' }}>
            <h2>Importer des exemplaires depuis un fichier CSV</h2>
            <p style={{ color: '#475569', fontSize: '0.9rem', marginTop: '0.35rem' }}>
              Une ligne par exemplaire reçu. Colonnes attendues : type_article (obligatoire), ref_article,
              num_serie, quantite. Pour un type géré individuellement, ref_article est obligatoire ; le QR est généré automatiquement.
            </p>

            <div className="form-grille">
              <Field label="Référence de l'entrée">
                <input value={importRef} onChange={(e) => setImportRef(e.target.value)} placeholder="Ex : IMP-20261130-001" />
              </Field>
              <Field label="Date de l'entrée">
                <input type="date" value={importDate} onChange={(e) => setImportDate(e.target.value)} />
              </Field>
              <Field label="Origine">
                <select value={importOrigine} onChange={(e) => setImportOrigine(e.target.value)}>
                  {Object.entries(ORIGINES).map(([valeur, libelle]) => (
                    <option key={valeur} value={valeur}>{libelle}</option>
                  ))}
                </select>
              </Field>
              {importOrigine === 'achat' && (
                <Field label="Fournisseur">
                  <select value={importFournisseur} onChange={(e) => setImportFournisseur(e.target.value)}>
                    <option value="">— Sélectionner —</option>
                    {(fournisseurs || []).map((f) => (
                      <option key={f.id} value={f.id}>{f.nom_fournisseur}</option>
                    ))}
                  </select>
                </Field>
              )}
            </div>

            <Field label="Fichier CSV (UTF-8)">
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  setImportFichier(e.target.files?.[0] || null);
                  setImportRapport(null);
                  setImportErreur('');
                }}
              />
            </Field>
            <button type="button" className="btn btn-sm" onClick={telechargerModeleCsv} style={{ marginTop: '0.5rem' }}>
              Télécharger le modèle CSV
            </button>

            <Alert type="erreur">{importErreur}</Alert>

            {importRapport && (
              <div style={{ marginTop: '1rem' }}>
                <Alert type={importRapport.valide ? 'ok' : 'attention'}>
                  {importRapport.valide
                    ? `${importRapport.lignes} ligne(s) valide(s) — ${importRapport.types
                      .map((t) => `${t.type_article} : ${t.quantite}`)
                      .join(' · ')}.`
                    : `${importRapport.erreurs.length} erreur(s) à corriger avant l'import.`}
                </Alert>
                {importTermine && importRapport.receptionnee && (
                  <Alert type="ok">
                    Entrée {importRapport.ref_entree} créée et réceptionnée : le stock est crédité.
                  </Alert>
                )}
                {importTermine && !importRapport.receptionnee && (
                  <Alert type="info">
                    Entrée {importRapport.ref_entree} créée en attente : le CAME la confirmera depuis le
                    fichier joint.
                  </Alert>
                )}
                {importRapport.erreurs.length > 0 && (
                  <div className="table-wrap" style={{ maxHeight: '260px', overflowY: 'auto', marginTop: '0.5rem' }}>
                    <table className="table" style={{ fontSize: '0.85rem' }}>
                      <thead>
                        <tr>
                          <th style={{ width: '60px' }}>Ligne</th>
                          <th style={{ width: '130px' }}>Colonne</th>
                          <th>Erreur</th>
                        </tr>
                      </thead>
                      <tbody>
                        {importRapport.erreurs.map((erreur, index) => (
                          <tr key={`${erreur.ligne}-${index}`}>
                            <td>{erreur.ligne}</td>
                            <td>{erreur.colonne}</td>
                            <td>{erreur.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            <div className="form-actions" style={{ marginTop: '1.5rem' }}>
              <button type="button" className="btn" disabled={importEnCours || importTermine} onClick={verifierImport}>
                {importEnCours ? 'Vérification…' : 'Vérifier le fichier'}
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={importEnCours || !importFichier || importTermine || (importRapport !== null && !importRapport.valide)}
                onClick={lancerImport}
              >
                {importEnCours ? 'Import…' : 'Importer'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={fermerImport}>Fermer</button>
            </div>
          </div>
        </div>
      )}

      <Card>
        {entrees.length === 0 ? (
          <Empty>Aucune entrée enregistrée.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Référence</th>
                  <th>Date</th>
                  <th>Origine</th>
                  <th>Fournisseur</th>
                  <th>Enregistré par</th>
                  <th>Statut</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {entrees.map((e) => (
                  <tr key={e.id}>
                    <td>
                      <button
                        type="button"
                        onClick={() => ouvrirDetailEntree(e)}
                        style={{ background: 'none', border: 'none', color: '#0066cc', cursor: 'pointer', fontWeight: 'bold', padding: 0, textDecoration: 'underline' }}
                        title="Cliquer pour afficher les détails de cette entrée"
                      >
                        {e.ref_entree}
                      </button>
                    </td>
                    <td>{fmtDate(e.date_entree)}</td>
                    <td>{ORIGINES[e.origine] || e.origine}</td>
                    <td>{e.fournisseur_nom}</td>
                    <td>{e.utilisateur_nom || '—'}</td>
                    <td>
                      <Badge ton={enAttenteReception(e) ? 'jaune' : e.reception_partielle ? 'jaune' : 'vert'}>
                        {e.statut_libelle || e.statut}
                      </Badge>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => ouvrirDetailEntree(e)}
                      >
                        {enAttenteReception(e) && peutReceptionner(user)
                          ? 'Confirmer la réception'
                          : 'Détail'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
