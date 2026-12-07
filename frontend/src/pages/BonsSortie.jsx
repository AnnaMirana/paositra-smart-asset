// src/pages/BonsSortie.jsx
import { useRef, useState } from 'react';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Alert, Card, Empty, ErreurChargement, Field, Loading, PageHeader, StatutBadge } from '../components/ui';
import LignesEditor from '../components/LignesEditor';
import { fmtDate, fmtDateHeure } from '../lib/format';
import { useLoad } from '../lib/hooks';
import {
  peutSoumettre,
  peutSoumettreRole,
  peutChoisirAutorite,
  peutDeciderDsid,
  peutAutoriserLigne,
  peutSortir,
} from '../lib/roles';

const AUTORITES = [
  { value: 'dg', label: 'Directeur Général (DG)' },
  { value: 'dga', label: 'Directeur Général Adjoint (DGA)' },
  { value: 'directeur_dsid', label: 'Directeur DSID' },
];

export default function BonsSortie() {
  const { user } = useAuth();
  const [nouveauMode, setNouveauMode] = useState(false);
  const [reference, setReference] = useState('');
  const [documentBon, setDocumentBon] = useState(null);
  const [entiteId, setEntiteId] = useState('');
  const [lignes, setLignes] = useState([{ type_article: '', quantite_demandee: '' }]);
  const [erreur, setErreur] = useState('');
  const [sortieModal, setSortieModal] = useState(null);
  const [selectionSortie, setSelectionSortie] = useState({});
  const [dateSortie, setDateSortie] = useState(new Date().toISOString().slice(0, 10));
  const [sortieCreee, setSortieCreee] = useState(null);
  const [choixAutoriteModal, setChoixAutoriteModal] = useState(null);
  const [autoriteSelectionnee, setAutoriteSelectionnee] = useState('dg');
  const [enregistrementPreuve, setEnregistrementPreuve] = useState(false);
  const justificatifInputRef = useRef(null);

  // États pour la modale de détail et l'affichage des articles sortis par ligne
  const [bsSelectionne, setBsSelectionne] = useState(null);
  const [articlesModal, setArticlesModal] = useState(null); // { titreType, articles: [] }
  const [loadingArticles, setLoadingArticles] = useState(false);

  const { data: entites } = useLoad(() => api.list('entites'), []);
  const { data: types } = useLoad(() => api.list('types-article'), []);
  const { data: bons, loading, error, reload } = useLoad(() => api.list('bons-sortie'), []);

  async function ouvrirDetailBs(bs) {
    try {
      const [sorties, interventions] = await Promise.all([
        api.list('sorties'),
        api.list('interventions', { ligne_bsortie__bon_sortie: bs.id }),
      ]);
      setBsSelectionne({
        ...bs,
        sorties: (sorties || []).filter((s) => String(s.bon_sortie) === String(bs.id)),
        interventions: interventions || [],
      });
    } catch (err) {
      setBsSelectionne({ ...bs, sorties: [], interventions: [] });
    }
    setArticlesModal(null);
  }

  async function enregistrerChoixAutorite() {
    if (!choixAutoriteModal) return;
    try {
      await api.choisirAutorite(choixAutoriteModal.id, autoriteSelectionnee);
      setChoixAutoriteModal(null);
      reload();
    } catch (err) {
      alert("Choix de l'autorité impossible : " + err.message);
    }
  }

  async function deciderLignesDsid(bon) {
    try {
      const lignesBon = await api.list('lignes-bsortie', { bon_sortie: bon.id });
      const aDecider = (lignesBon || []).filter((l) => l.etat_ligne === 'demandee');
      if (aDecider.length === 0) {
        alert('Toutes les lignes de ce bon ont déjà été décidées par le DSID.');
        return;
      }

      const typesArticles = await api.list('types-article');
      for (const ligne of aDecider) {
        const nomArticle = ligne.type_article_nom || 'Article';
        const typeInfo = (typesArticles || []).find(
          (t) => String(t.id) === String(ligne.type_article),
        );
        const stockDisponible = typeInfo
          ? typeInfo.stock_disponible_pour_autorisation
          : 'Inconnu';

        let quantite = -1;
        let motif = '';

        while (true) {
          const defaut = typeof stockDisponible === 'number'
            ? Math.min(ligne.quantite_demandee, Math.max(0, stockDisponible))
            : ligne.quantite_demandee;
          const message = `[STOCK DISPONIBLE POUR AUTORISATION : ${stockDisponible}]\nArticle : ${nomArticle}\nQuantité demandée : ${ligne.quantite_demandee}\n\nEntrez la quantité que vous autorisez (0 pour refuser) :`;
          const saisie = prompt(message, defaut);
          if (saisie === null) return;

          quantite = parseInt(saisie, 10);
          if (Number.isNaN(quantite) || quantite < 0) {
            alert('Veuillez entrer un nombre valide positif ou nul.');
            continue;
          }
          if (quantite > ligne.quantite_demandee) {
            alert(`La quantité autorisée ne peut pas dépasser la demande (${ligne.quantite_demandee}).`);
            continue;
          }
          if (quantite !== ligne.quantite_demandee) {
            motif = prompt(
              `Motif obligatoire pour ${nomArticle} (quantité réduite ou refus) :`,
            ) || '';
            if (!motif.trim()) {
              alert('Un motif est obligatoire lorsque la quantité est modifiée ou refusée.');
              continue;
            }
          }
          break;
        }

        await api.decider(ligne.id, quantite, motif.trim());
      }

      reload();
      alert('Décisions du DSID enregistrées. Vous pouvez maintenant choisir l’autorité.');
    } catch (err) {
      alert('Erreur lors de la décision du DSID : ' + err.message);
    }
  }

  async function approuverLignesAutorite(bon) {
    try {
      const lignesBon = await api.list('lignes-bsortie', { bon_sortie: bon.id });
      const aApprouver = (lignesBon || []).filter((l) => l.etat_ligne === 'autorisee');
      if (aApprouver.length === 0) {
        alert('Aucune quantité proposée par le DSID ne reste à valider.');
        return;
      }

      for (const ligne of aApprouver) {
        const nomArticle = ligne.type_article_nom || 'Article';
        const proposee = ligne.quantite_autorisee;
        let quantite = -1;
        let motif = '';

        while (true) {
          const saisie = prompt(
            `[DÉCISION DE L’AUTORITÉ]\nArticle : ${nomArticle}\nQuantité proposée par le DSID : ${proposee}\n\nTapez ${proposee} pour valider ou 0 pour refuser :`,
            proposee,
          );
          if (saisie === null) return;

          quantite = parseInt(saisie, 10);
          if (quantite === proposee) {
            motif = '';
            break;
          }
          if (quantite === 0) {
            motif = prompt(`Motif obligatoire du refus de ${nomArticle} :`) || '';
            if (!motif.trim()) {
              alert('Un motif est obligatoire pour refuser la quantité proposée.');
              continue;
            }
            break;
          }
          alert(`Tapez ${proposee} pour valider ou 0 pour refuser.`);
        }

        await api.autoriser(ligne.id, quantite, motif.trim());
      }

      reload();
      alert('Décisions de l’autorité enregistrées.');
    } catch (err) {
      alert('Erreur lors de la décision de l’autorité : ' + err.message);
    }
  }

  async function televerserPreuve(fichier) {
    if (!fichier || !sortieCreee) return;
    setEnregistrementPreuve(true);
    try {
      const maj = await api.televerserPreuveSortie(sortieCreee.id, fichier);
      setSortieCreee(maj);
      alert('Scan signé enregistré : il est désormais consultable depuis les mouvements.');
    } catch (err) {
      alert('Téléversement impossible : ' + err.message);
    } finally {
      setEnregistrementPreuve(false);
    }
  }

  function quantiteSortieLigne(ligneId) {
    return (bsSelectionne?.sorties || []).reduce(
      (total, s) => total + (s.lignes || [])
        .filter((x) => x.ligne_bsortie === ligneId)
        .reduce((somme, x) => somme + x.quantite_livree, 0),
      0,
    );
  }

  async function ouvrirSortiePhysique(bon) {
    try {
      const options = await api.optionsSortie(bon.id);
      setSelectionSortie(Object.fromEntries((options.lignes || []).map((l) => [l.ligne_bsortie, { articles_ids: [], quantite_livree: 0 }])));
      setDateSortie(new Date().toISOString().slice(0, 10));
      setSortieModal(options);
    } catch (err) {
      alert('Impossible de charger les articles disponibles : ' + err.message);
    }
  }

  async function enregistrerSortiePhysique() {
    if (!sortieModal) return;
    const livraisons = sortieModal.lignes.map((l) => {
      const choix = selectionSortie[l.ligne_bsortie] || { articles_ids: [], quantite_livree: 0 };
      const quantite = l.gestion_individuelle ? choix.articles_ids.length : Number(choix.quantite_livree || 0);
      return { ligne_bsortie: l.ligne_bsortie, quantite_livree: quantite, articles_ids: l.gestion_individuelle ? choix.articles_ids : [] };
    }).filter((l) => l.quantite_livree > 0);
    if (!livraisons.length) { alert('Sélectionne au moins un article ou une quantité à remettre.'); return; }
    try {
      const sortie = await api.effectuerSortie({ bon_sortie: sortieModal.bon_sortie, date_sortie: dateSortie, livraisons });
      setSortieCreee(sortie);
      setSortieModal(null);
      reload();
    } catch (err) {
      alert('Sortie non enregistrée : ' + err.message);
    }
  }

// Fonction pour récupérer et afficher les articles réellement sortis pour ce bon de sortie
  async function voirArticlesLigneBs(bsId, typeArticleId, nomType) {
    setLoadingArticles(true);
    try {
      const toutesSorties = await api.list('sorties');
      const sortiesDuBon = (toutesSorties || []).filter((s) => String(s.bon_sortie) === String(bsId));
      const idsSortis = [...new Set(sortiesDuBon.flatMap((s) => s.articles || [] ).map((id) => String(id)))];
      const tousArticles = idsSortis.length ? await api.list('articles') : [];
      const articlesFiltres = tousArticles.filter((a) =>
        idsSortis.includes(String(a.id)) && String(a.type_article) === String(typeArticleId)
      );
      setArticlesModal({ titre: nomType, articles: articlesFiltres });
    } catch (err) {
      alert('Erreur lors du chargement des articles sortis : ' + err.message);
    } finally {
      setLoadingArticles(false);
    }
  }


  async function creerBon(e) {
    e.preventDefault();
    setErreur('');
    try {
      if (!documentBon) throw new Error('Le document justificatif du bon de sortie est obligatoire.');
      const bs = await api.create('bons-sortie', {
        reference_bs: reference.trim(),
        date_bs: new Date().toISOString().slice(0, 10),
        entite: entiteId || user?.entite_unique?.id,
      });
      await api.televerserDocumentBon(bs.id, documentBon);
      for (const l of lignes) {
        if (l.type_article && l.quantite_demandee) {
          await api.ajouterLigneBon(bs.id, {
            type_article: l.type_article,
            quantite_demandee: parseInt(l.quantite_demandee, 10),
          });
        }
      }
      setNouveauMode(false);
      setReference('');
      setDocumentBon(null);
      setLignes([{ type_article: '', quantite_demandee: '' }]);
      reload();
    } catch (err) {
      setErreur(err.message);
      reload();
    }
  }

  if (loading && !bons) return <Loading />;
  if (error && !bons) return <ErreurChargement erreur={error} onRetry={reload} />;

  return (
    <>
      <PageHeader titre="Bons de Sortie" sousTitre="Gestion et suivi du workflow de demande de matériels.">
        <button type="button" className="btn" onClick={() => api.exporter('bons-sortie', 'excel')}>Excel</button>
        <button type="button" className="btn" onClick={() => api.exporter('bons-sortie', 'pdf')}>PDF</button>
        {peutSoumettreRole(user) && (
          <button type="button" className="btn btn-primary" onClick={() => setNouveauMode(!nouveauMode)}>
            {nouveauMode ? 'Fermer' : '+ Nouveau bon de sortie'}
          </button>
        )}
      </PageHeader>

      {/* MODALE DE DÉTAIL DU BON DE SORTIE */}
      {bsSelectionne && (
        <div className="modal-backdrop" style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <div className="card" style={{ background: '#fff', padding: '2rem', borderRadius: '8px', width: '90%', maxWidth: '850px', maxHeight: '90vh', overflowY: 'auto' }}>
            <h2>Détail du Bon de Sortie : {bsSelectionne.reference_bs}</h2>
            <div className="form-actions">
              <a className="btn" href={api.imprimerDocumentUrl('bons-sortie', bsSelectionne.id, 'pdf')} target="_blank" rel="noreferrer">Imprimer PDF</a>
              <a className="btn" href={api.imprimerDocumentUrl('bons-sortie', bsSelectionne.id, 'excel')} target="_blank" rel="noreferrer">Imprimer Excel</a>
            </div>
            <hr style={{ margin: '1rem 0' }} />
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.5rem' }}>
              <p><strong>Date :</strong> {fmtDate(bsSelectionne.date_bs)}</p>
              <p><strong>Entité bénéficiaire :</strong> {bsSelectionne.entite_nom || '—'}</p>
              <p><strong>Demandeur :</strong> {bsSelectionne.utilisateur_nom || '—'}</p>
              <p><strong>Statut actuel :</strong> <StatutBadge statut={bsSelectionne.statut} /></p>
              {bsSelectionne.autorite_choisie && (
                <p style={{ gridColumn: '1 / -1' }}>
                  <strong>Autorité désignée :</strong> {bsSelectionne.autorite_choisie_libelle || bsSelectionne.autorite_choisie}
                  {bsSelectionne.autorite_choisie_par_nom ? ` — désignée par ${bsSelectionne.autorite_choisie_par_nom}` : ''}
                  {bsSelectionne.autorite_choisie_le ? ` le ${fmtDateHeure(bsSelectionne.autorite_choisie_le)}` : ''}
                </p>
              )}
              {bsSelectionne.statut === 'cloture' && <><p><strong>Clôturé par :</strong> {bsSelectionne.cloture_par_nom || '—'} le {bsSelectionne.cloture_le || '—'}</p><p><strong>Motif de clôture :</strong> {bsSelectionne.motif_cloture || '—'}</p></>}
            </div>

            <div style={{ margin: '1rem 0' }}>
              {bsSelectionne.document_fichier_url ? (
                <a href={bsSelectionne.document_fichier_url} target="_blank" rel="noreferrer">Consulter le document</a>
              ) : (user?.id === bsSelectionne.utilisateur
                && ['demandeur', 'agent_direction'].includes(user?.role))
                || user?.role === 'admin' || user?.is_superuser ? (
                <>
                  <button type="button" className="btn" onClick={() => justificatifInputRef.current?.click()}>
                    Ajouter un justificatif
                  </button>
                  <input ref={justificatifInputRef} type="file" accept=".pdf,.jpg,.jpeg,.png" hidden onChange={async (e) => {
                    const fichier = e.target.files?.[0]; if (!fichier) return;
                    try { const maj = await api.televerserDocumentBon(bsSelectionne.id, fichier); setBsSelectionne(maj); reload(); }
                    catch (err) { alert('Téléversement impossible : ' + err.message); }
                    e.target.value = '';
                  }} />
                </>
              ) : null}
            </div>

            <div style={{ margin: '1rem 0', padding: '1rem', background: '#f8fafc', borderRadius: '6px' }}>
              <strong>Sorties physiques enregistrées</strong>
              {!bsSelectionne.sorties?.length ? <p>Aucune sortie physique enregistrée.</p> : bsSelectionne.sorties.map((s) => (
                <div key={s.id} style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginTop: '0.5rem' }}>
                  <span>{s.ref_sortie} — {s.quantite} unité(s) — {fmtDate(s.date_sortie)}</span>
                  <a href={`/api/sorties/${s.id}/bon-physique/`} target="_blank" rel="noreferrer">Imprimer le bon physique</a>
                  {s.document_livraison_present ? (
                    <a href={`/api/sorties/${s.id}/preuve/`} target="_blank" rel="noreferrer">Consulter le bon signé</a>
                  ) : (
                    <>
                      <span style={{ color: '#b45309' }}>Preuve signée non téléversée</span>
                      {(user?.role === 'agent_came' || user?.role === 'admin' || user?.is_superuser) && (
                        <input
                          type="file"
                          accept=".pdf,.jpg,.jpeg,.png"
                          onChange={async (e) => {
                            const fichier = e.target.files?.[0];
                            e.target.value = '';
                            if (!fichier) return;
                            try {
                              await api.televerserPreuveSortie(s.id, fichier);
                              await ouvrirDetailBs(bsSelectionne);
                            } catch (err) {
                              alert('Téléversement impossible : ' + err.message);
                            }
                          }}
                        />
                      )}
                    </>
                  )}
                </div>
              ))}
            </div>

            <h3 style={{ marginTop: '1.5rem' }}>Lignes et traçabilité des décisions</h3>
            {(!bsSelectionne.lignes || bsSelectionne.lignes.length === 0) ? (
              <p>Aucune ligne enregistrée pour ce bon.</p>
            ) : (
              <table className="table" style={{ width: '100%', marginTop: '0.5rem', fontSize: '0.9rem' }}>
                <thead>
                  <tr>
                    <th>Type d'article</th>
                    <th>Demandé</th>
                    <th>Proposé par le DSID</th>
                    <th>Validé par l'autorité</th>
                    <th>Dernière décision</th>
                    <th>Motif</th>
                    <th>État</th>
                  </tr>
                </thead>
                <tbody>
                  {bsSelectionne.lignes.map((l) => {
                    const decisions = (bsSelectionne.interventions || []).filter(
                      (i) => i.ligne_bsortie === l.id,
                    );
                    const derniere = decisions[0];
                    const motifDsid = decisions.find(
                      (i) => i.role_intervention === 'decision_dsid',
                    )?.motif;
                    const qteSortie = quantiteSortieLigne(l.id);

                    return (
                      <tr key={l.id}>
                        <td><strong>{l.type_article_nom || 'Article'}</strong></td>
                        <td>{l.quantite_demandee}</td>
                        <td>
                          {l.quantite_autorisee == null
                            ? '—'
                            : l.quantite_autorisee === 0
                              ? '0 (refus)'
                              : l.quantite_autorisee}
                        </td>
                        <td>
                          {l.quantite_validee == null
                            ? '—'
                            : l.quantite_validee === 0
                              ? '0 (refus)'
                              : l.quantite_validee}
                        </td>
                        <td>
                          {derniere ? (
                            <span>
                              {derniere.utilisateur_nom || '—'}
                              <br />
                              <small style={{ color: '#64748b' }}>
                                {derniere.role_intervention_libelle} — {fmtDateHeure(derniere.date_intervention)}
                              </small>
                            </span>
                          ) : '—'}
                        </td>
                        <td>{derniere?.motif || motifDsid || '—'}</td>
                        <td>
                          <span className="badge">{l.etat_ligne_libelle || l.etat_ligne}</span>
                          {qteSortie > 0 && (
                            <button
                              type="button"
                              onClick={() => voirArticlesLigneBs(bsSelectionne.id, l.type_article, l.type_article_nom)}
                              style={{ marginLeft: '0.5rem', background: '#e0f2fe', border: '1px solid #bae6fd', color: '#0369a1', padding: '2px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '0.75rem' }}
                              title="Afficher les articles sortis"
                            >
                              {qteSortie} sorti(s) 🔍
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}

            {/* SOUS-SECTION : ARTICLES SORTIS / ASSOCIÉS */}
            {loadingArticles && <p style={{ marginTop: '1rem' }}>Chargement des articles...</p>}

            {articlesModal && (
              <div style={{ marginTop: '2rem', background: '#f8fafc', padding: '1rem', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                <h4>Articles concernés pour : {articlesModal.titre}</h4>
                {articlesModal.articles.length === 0 ? (
                  <p style={{ fontSize: '0.85rem', color: '#64748b' }}>Aucun article individuel trouvé.</p>
                ) : (
                  <div className="table-wrap" style={{ maxHeight: '250px', overflowY: 'auto', marginTop: '0.5rem' }}>
                    <table className="table" style={{ width: '100%', fontSize: '0.85rem' }}>
                      <thead>
                        <tr>
                          <th>Réf. Article</th>
                          <th>N° de Série</th>
                          <th>Code QR</th>
                          <th>Étiquette QR</th>
                        </tr>
                      </thead>
                      <tbody>
                        {articlesModal.articles.map((art) => (
                          <tr key={art.id}>
                            <td><strong>{art.ref_article || '—'}</strong></td>
                            <td>{art.num_serie || '—'}</td>
                            <td>{art.qr_code || '—'}</td>
                            <td>
                              <a className="btn btn-sm" href={api.etiquettesQrUrl({ ids: art.id })} target="_blank" rel="noreferrer">
                                Imprimer
                              </a>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            <div style={{ marginTop: '2rem', textAlign: 'right' }}>
              <button type="button" className="btn btn-secondary" onClick={() => { setBsSelectionne(null); setArticlesModal(null); }}>
                Fermer
              </button>
            </div>
          </div>
        </div>
      )}

      {choixAutoriteModal && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1050 }}>
          <form
            className="card"
            style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px', width: '92%', maxWidth: '520px' }}
            onSubmit={(e) => { e.preventDefault(); enregistrerChoixAutorite(); }}
          >
            <h2>Choix de l'autorité — {choixAutoriteModal.reference_bs}</h2>
            <p style={{ color: '#475569' }}>
              Les quantités ont été fixées par le DSID sur chaque ligne.
              Désignez l'unique autorité qui les validera ou les refusera.
              Ce choix est définitif et conservé dans l'historique.
              Un compte actif doit exister pour l'autorité choisie.
            </p>
            {AUTORITES.map((a) => (
              <label key={a.value} style={{ display: 'block', padding: '0.5rem 0' }}>
                <input
                  type="radio"
                  name="autorite"
                  value={a.value}
                  checked={autoriteSelectionnee === a.value}
                  onChange={() => setAutoriteSelectionnee(a.value)}
                />{' '}
                {a.label}
              </label>
            ))}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', marginTop: '1rem' }}>
              <button type="button" className="btn" onClick={() => setChoixAutoriteModal(null)}>Annuler</button>
              <button type="submit" className="btn btn-primary">Confirmer le choix</button>
            </div>
          </form>
        </div>
      )}

      {sortieModal && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1100 }}>
          <div className="card" style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px', width: '92%', maxWidth: '900px', maxHeight: '90vh', overflowY: 'auto' }}>
            <h2>Sortie physique — {sortieModal.reference_bs}</h2>
            <p><strong>Demandeur :</strong> {sortieModal.demandeur} | <strong>Entité :</strong> {sortieModal.entite}</p>
            <Field label="Date réelle de remise">
              <input type="date" value={dateSortie} onChange={(e) => setDateSortie(e.target.value)} />
            </Field>
            {sortieModal.lignes.map((l) => {
              const choix = selectionSortie[l.ligne_bsortie] || { articles_ids: [], quantite_livree: 0 };
              return (
                <div key={l.ligne_bsortie} style={{ border: '1px solid #e2e8f0', borderRadius: '6px', padding: '1rem', margin: '1rem 0' }}>
                  <h3>{l.type_article_nom}</h3>
                  <p>Autorisé : {l.quantite_autorisee} | Déjà remis : {l.quantite_deja_livree} | Restant : {l.quantite_restante} | Stock actuel : {l.stock_physique}</p>
                  {l.gestion_individuelle ? (
                    <>
                      <p><strong>Sélectionne les références réellement remises :</strong> ({choix.articles_ids.length}/{Math.min(l.quantite_restante, l.stock_physique)})</p>
                      <div style={{ maxHeight: '220px', overflowY: 'auto' }}>
                        {l.articles_disponibles.map((a) => {
                          const checked = choix.articles_ids.includes(a.id);
                          const limite = Math.min(l.quantite_restante, l.stock_physique);
                          return (
                            <label key={a.id} style={{ display: 'block', padding: '0.35rem', opacity: !checked && choix.articles_ids.length >= limite ? 0.45 : 1 }}>
                              <input type="checkbox" checked={checked} disabled={!checked && choix.articles_ids.length >= limite} onChange={(e) => setSelectionSortie((old) => ({ ...old, [l.ligne_bsortie]: { articles_ids: e.target.checked ? [...choix.articles_ids, a.id] : choix.articles_ids.filter((id) => id !== a.id), quantite_livree: 0 } }))} />{' '}
                              <strong>{a.ref_article}</strong>{a.num_serie ? ` — Série : ${a.num_serie}` : ''}{a.qr_code ? ` — QR : ${a.qr_code}` : ''}
                            </label>
                          );
                        })}
                      </div>
                      {l.articles_disponibles.length === 0 && <p style={{ color: '#b45309' }}>Aucun article disponible pour ce type.</p>}
                    </>
                  ) : (
                    <Field label={`Quantité réellement remise (maximum ${Math.min(l.quantite_restante, l.stock_physique)})`}>
                      <input type="number" min="0" max={Math.min(l.quantite_restante, l.stock_physique)} value={choix.quantite_livree} onChange={(e) => setSelectionSortie((old) => ({ ...old, [l.ligne_bsortie]: { ...choix, quantite_livree: Math.max(0, Math.min(Number(e.target.value || 0), l.quantite_restante, l.stock_physique)) } }))} />
                    </Field>
                  )}
                </div>
              );
            })}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem' }}>
              <button type="button" className="btn" onClick={() => setSortieModal(null)}>Annuler</button>
              <button type="button" className="btn btn-success" onClick={enregistrerSortiePhysique}>Confirmer la remise réelle</button>
            </div>
          </div>
        </div>
      )}

      {sortieCreee && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1200 }}>
          <div className="card" style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px', width: '90%', maxWidth: '520px' }}>
            <h2>Sortie enregistrée</h2>
            <p>{sortieCreee.ref_sortie} — {sortieCreee.quantite} unité(s) réellement remise(s).</p>
            <p>Imprime ce bon, fais-le signer par l'agent CAME et le demandeur (ou son représentant), puis téléverse le scan ci-dessous. Il restera consultable depuis le mouvement.</p>
            <a className="btn btn-primary" href={`/api/sorties/${sortieCreee.id}/bon-physique/`} target="_blank" rel="noreferrer">Ouvrir le PDF à imprimer</a>
            <div style={{ marginTop: '1rem' }}>
              <Field label="Scan signé (PDF ou image)">
                <input
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png"
                  disabled={enregistrementPreuve}
                  onChange={(e) => {
                    const fichier = e.target.files?.[0];
                    e.target.value = '';
                    televerserPreuve(fichier);
                  }}
                />
              </Field>
              {enregistrementPreuve && <p>Enregistrement du scan…</p>}
              {sortieCreee.document_livraison_present && (
                <a href={`/api/sorties/${sortieCreee.id}/preuve/`} target="_blank" rel="noreferrer">Consulter le bon signé</a>
              )}
            </div>
            <button type="button" className="btn" style={{ marginTop: '1rem' }} onClick={() => setSortieCreee(null)}>Fermer</button>
          </div>
        </div>
      )}

      {nouveauMode && (
        <Card titre="Créer un nouveau Bon de Sortie">
          <form onSubmit={creerBon}>
            <Alert type="erreur">{erreur}</Alert>
            <div className="form-grille">
              <Field label="Référence du Bon">
                <input value={reference} onChange={(e) => setReference(e.target.value)} required placeholder="Ex: BS-2026-001" />
              </Field>
              {user?.role !== 'demandeur' && <Field label="Entité bénéficiaire">
                <select value={entiteId} onChange={(e) => setEntiteId(e.target.value)} required>
                  <option value="">— Sélectionner —</option>
                  {(entites || []).map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.nom_entite} ({e.sigle_entite}){e.type_entite_libelle ? ` — ${e.type_entite_libelle}` : ''}
                    </option>
                  ))}
                </select>
              </Field>}
              {user?.role === 'demandeur' && <p><strong>Entité associée :</strong> {user?.entite_unique?.libelle_complet || (user?.entite_unique ? `${user.entite_unique.nom_entite} (${user.entite_unique.sigle_entite})` : 'Aucune entité associée — contacter l’administrateur')}</p>}
            </div>
            <Field label="Document justificatif du bon de sortie (obligatoire)">
              <input type="file" accept=".pdf,.jpg,.jpeg,.png" required onChange={(e) => setDocumentBon(e.target.files?.[0] || null)} />
            </Field>
            <h3>Articles demandés</h3>
            <LignesEditor
              types={types || []}
              lignes={lignes}
              onChange={setLignes}
              champQuantite="quantite_demandee"
              libelleQuantite="Qté demandée"
            />
            <div className="form-actions">
              <button type="submit" className="btn btn-primary">Enregistrer en brouillon</button>
            </div>
          </form>
        </Card>
      )}

      <Card>
        {bons.length === 0 ? (
          <Empty>Aucun bon de sortie enregistré.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Référence</th>
                  <th>Date</th>
                  <th>Entité</th>
                  <th>Demandeur</th>
                  <th>Statut</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {bons.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <button
                        type="button"
                        onClick={() => ouvrirDetailBs(b)}
                        style={{ background: 'none', border: 'none', color: '#0066cc', cursor: 'pointer', fontWeight: 'bold', padding: 0, textDecoration: 'underline' }}
                        title="Cliquer pour afficher les détails de ce bon"
                      >
                        {b.reference_bs}
                      </button>
                    </td>
                    <td>{fmtDate(b.date_bs)}</td>
                    <td>{b.entite_nom}</td>
                    <td>{b.utilisateur_nom}</td>
                    <td><StatutBadge statut={b.statut} /></td>
                    <td>
                      {(b.statut === 'brouillon' || b.statut === 'Brouillon') && peutSoumettre(user, b) && (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={async () => {
                            try {
                              await api.soumettre(b.id);
                              reload();
                            } catch (err) {
                              alert("Erreur lors de la soumission : " + err.message);
                            }
                          }}
                        >
                          Soumettre
                        </button>
                      )}

                      {b.statut === 'en_attente_decision_dsid' && peutDeciderDsid(user) && (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => deciderLignesDsid(b)}
                        >
                          Décider des quantités
                        </button>
                      )}

                      {b.statut === 'en_attente_decision_dsid'
                        && peutChoisirAutorite(user)
                        && (b.lignes || []).length > 0
                        && (b.lignes || []).every((l) => l.etat_ligne !== 'demandee')
                        && (b.lignes || []).some((l) => l.etat_ligne === 'autorisee') && (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => {
                            setAutoriteSelectionnee('dg');
                            setChoixAutoriteModal(b);
                          }}
                        >
                          Choisir l'autorité
                        </button>
                      )}

                      {b.statut === 'en_attente_autorisation'
                        && peutAutoriserLigne(user, b)
                        && (b.lignes || []).some((l) => l.etat_ligne === 'autorisee') && (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => approuverLignesAutorite(b)}
                        >
                          Valider les quantités
                        </button>
                      )}

                      {(b.statut === 'valide' || b.statut === 'partiellement_sorti') && peutSortir(user) && (
                        <button type="button" className="btn btn-sm btn-success" onClick={() => ouvrirSortiePhysique(b)}>
                          {b.statut === 'partiellement_sorti' ? 'Continuer la sortie' : 'Effectuer sortie physique'}
                        </button>
                      )}
                      {b.statut === 'partiellement_sorti' && peutSortir(user) && (
                        <>
                          <button
                            type="button"
                            className="btn btn-sm btn-warning"
                            disabled={(b.preuves_manquantes || []).length > 0}
                            title={(b.preuves_manquantes || []).length > 0
                              ? `Justificatif signé manquant : ${b.preuves_manquantes.join(', ')}`
                              : ''}
                            onClick={async () => {
                              const motif = prompt('Motif obligatoire de clôture du reliquat non livré :');
                              if (!motif || !motif.trim()) return;
                              try { await api.cloturerReliquat(b.id, motif); reload(); }
                              catch (err) { alert('Clôture impossible : ' + err.message); }
                            }}
                          >
                            Clôturer le reliquat
                          </button>
                          {(b.preuves_manquantes || []).length > 0 && (
                            <small style={{ display: 'block', color: '#b45309', marginTop: '0.25rem' }}>
                              Preuve à déposer : {b.preuves_manquantes.join(', ')}
                            </small>
                          )}
                        </>
                      )}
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
