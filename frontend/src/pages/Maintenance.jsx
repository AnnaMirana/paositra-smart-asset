import { useRef, useState } from 'react';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Alert, Badge, Card, Empty, ErreurChargement, Field, Loading, PageHeader } from '../components/ui';
import {
  DECISIONS_REPARATION, DIAGNOSTICS_REPARATION, ETATS_REPARATION, NIVEAUX_GRAVITE,
  TYPES_SOLUTION, fmtDateHeure,
} from '../lib/format';
import { useLoad } from '../lib/hooks';
import { peutEnvoyerReparation, peutMaintenir, peutDeciderHorsService } from '../lib/roles';
import { articleEnReparation } from '../lib/maintenance';

const TON_ETAT = { en_cours: 'jaune', terminee: 'bleu', remise_en_stock: 'vert', restituee_entite: 'vert' };

export default function Maintenance() {
  const { user } = useAuth();
  const peutAgir = peutMaintenir(user);
  const peutEnvoyer = peutEnvoyerReparation(user);
  const estDemandeur = Boolean(user && user.role === 'demandeur');
  const peutDecider = peutDeciderHorsService(user);
  const peutConfirmerHorsService = Boolean(user && user.role === 'agent_came');
  const estCame = Boolean(user && user.role === 'agent_came');

  const [articleId, setArticleId] = useState('');
  const [problemesChoisis, setProblemesChoisis] = useState([]);
  const [autreProbleme, setAutreProbleme] = useState('');
  const [prestataire, setPrestataire] = useState('');
  const [erreur, setErreur] = useState('');
  const [message, setMessage] = useState('');
  const [enCours, setEnCours] = useState(false);

  // Clôture d'une réparation : petite modale pour saisir le commentaire.
  const [reparationATerminer, setReparationATerminer] = useState(null);
  const [commentaire, setCommentaire] = useState('');

  // Diagnostic de l'agent : confirmation/infirmation, mot-clé et décision.
  const [diagnostic, setDiagnostic] = useState(null);
  const [confirmation, setConfirmation] = useState('confirme');
  const [problemeConstateId, setProblemeConstateId] = useState('');
  const [nouveauProbleme, setNouveauProbleme] = useState('');
  const [solutionChoisie, setSolutionChoisie] = useState('');
  const [nouvelleSolution, setNouvelleSolution] = useState('');
  const [solutionTypeAction, setSolutionTypeAction] = useState('conseil');
  const [diagnosticAgent, setDiagnosticAgent] = useState('');
  const [decision, setDecision] = useState('');
  const [decisionRaisons, setDecisionRaisons] = useState('');
  const [decisionPartagee, setDecisionPartagee] = useState(false);

  const [decisionHorsService, setDecisionHorsService] = useState(null);
  const [destinationRefus, setDestinationRefus] = useState('came');
  const [motifDecisionAdmin, setMotifDecisionAdmin] = useState('');

  // Justificatif de sortie du matériel (remise au CAME ou restitution à l'entité).
  const justificatifInputRef = useRef(null);
  const [reparationPourJustificatif, setReparationPourJustificatif] = useState(null);

  // Raison obligatoire du choix final : elle est reprise dans le justificatif PDF.
  const [retourEnCours, setRetourEnCours] = useState(null);
  const [motifRetour, setMotifRetour] = useState('');

  const { data: articles, loading: articlesLoading, reload: reloadArticles } = useLoad(() => api.list('articles'), []);
  const { data: reparations, loading, error, reload } = useLoad(() => api.list('reparations'), []);
  const { data: catalogue, reload: reloadCatalogue } = useLoad(() => api.problemes(), []);

  const articlesDisponibles = (articles || []).filter(
    (a) => a.gestion_individuelle
      && (a.statut === 'en_stock' || a.statut === 'sorti')
      && (!estCame || a.statut === 'en_stock')
      && (!estDemandeur || a.statut === 'sorti'),
  );

  const articleChoisi = (articles || []).find((a) => String(a.id) === String(articleId));
  const problemesDuType = (catalogue || []).filter(
    (p) => p.actif && p.type_article === articleChoisi?.type_article,
  );
  const dossiersRecus = (reparations || []).filter((r) => r.etat === 'en_cours');

  function basculerProbleme(id) {
    setProblemesChoisis((actuels) => (
      actuels.includes(id) ? actuels.filter((p) => p !== id) : [...actuels, id]
    ));
  }

  async function envoyer(e) {
    e.preventDefault();
    setErreur('');
    setMessage('');

    if (!articleId) {
      setErreur('Choisis l’article à envoyer en réparation.');
      return;
    }
    if (problemesChoisis.length === 0 && !autreProbleme.trim()) {
      setErreur('Sélectionne au moins une panne connue ou décris le problème.');
      return;
    }

    setEnCours(true);
    try {
      await api.envoyerReparation({
        article: Number(articleId),
        motif: autreProbleme.trim(),
        prestataire: prestataire.trim(),
        problemes: problemesChoisis,
      });
      setArticleId('');
      setProblemesChoisis([]);
      setAutreProbleme('');
      setPrestataire('');
      setMessage('Article envoyé en réparation.');
      reload();
      reloadArticles();
      setEnCours(false);
    } catch (err) {
      setErreur(err.message);
      setEnCours(false);
    }
  }

  async function terminer(e) {
    e.preventDefault();
    setErreur('');
    setMessage('');
    setEnCours(true);
    try {
      await api.terminerReparation(reparationATerminer.id, commentaire);
      setMessage('Réparation marquée comme effectuée.');
      setReparationATerminer(null);
      setCommentaire('');
      reload();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnCours(false);
    }
  }

  function ouvrirDiagnostic(reparation) {
    setDiagnostic(reparation);
    setConfirmation('confirme');
    setProblemeConstateId(
      reparation.problemes_signales?.length ? String(reparation.problemes_signales[0].id) : '',
    );
    setNouveauProbleme('');
    setSolutionChoisie('');
    setNouvelleSolution('');
    setSolutionTypeAction('conseil');
    setDiagnosticAgent('');
    setDecision('');
    setDecisionRaisons('');
    setDecisionPartagee(false);
    setErreur('');
    setMessage('');
  }

  function fermerDiagnostic() {
    setDiagnostic(null);
    setErreur('');
  }

  const problemeConstate = (catalogue || []).find(
    (p) => String(p.id) === String(problemeConstateId),
  );
  const diagnosticTypeArticle = diagnostic
    ? (articles || []).find((a) => a.id === diagnostic.article)?.type_article
    : null;
  const solutionsDuProbleme = (problemeConstate?.solutions || []).filter((s) => s.actif);

  async function enregistrerDiagnostic(e) {
    e.preventDefault();
    setErreur('');
    setMessage('');

    const nouveau = problemeConstateId === '__nouveau__';
    if (nouveau && !nouveauProbleme.trim()) {
      setErreur('Saisis le nouveau problème constaté.');
      return;
    }
    if (!nouveau && !problemeConstateId && !(diagnostic.problemes_signales?.length)) {
      setErreur('Précise le problème réellement constaté.');
      return;
    }
    if (solutionChoisie === '__nouvelle__' && !nouvelleSolution.trim()) {
      setErreur('Saisis la solution appliquée ou préconisée.');
      return;
    }
    if (!solutionChoisie) {
      setErreur('Propose la solution appliquée ou préconisée.');
      return;
    }

    setEnCours(true);
    try {
      await api.diagnostiquerReparation(diagnostic.id, {
        confirmation,
        probleme_constate: nouveau || !problemeConstateId ? null : Number(problemeConstateId),
        nouveau_probleme: nouveau ? nouveauProbleme.trim() : '',
        solution_proposee: solutionChoisie === '__nouvelle__' ? null : Number(solutionChoisie),
        nouvelle_solution: solutionChoisie === '__nouvelle__' ? nouvelleSolution.trim() : '',
        solution_type_action: solutionTypeAction,
        diagnostic_agent: diagnosticAgent.trim(),
        decision,
        decision_raisons: decision ? decisionRaisons.trim() : '',
        decision_partagee: Boolean(decision) && decisionPartagee,
      });
      setMessage('Diagnostic enregistré.');
      setDiagnostic(null);
      reload();
      reloadCatalogue();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnCours(false);
    }
  }

  async function approuverHorsService(reparation) {
    setErreur('');
    setMessage('');
    setEnCours(true);
    try {
      await api.approuverHorsService(reparation.id, motifDecisionAdmin.trim());
      setMessage(`Mise hors service approuvée pour ${reparation.article_ref}.`);
      setDecisionHorsService(null);
      setMotifDecisionAdmin('');
      reload();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnCours(false);
    }
  }

  async function refuserHorsService(reparation) {
    if (!motifDecisionAdmin.trim()) {
      setErreur('Saisis le motif du refus de la mise hors service.');
      return;
    }
    setErreur('');
    setMessage('');
    setEnCours(true);
    try {
      await api.refuserHorsService(
        reparation.id,
        destinationRefus,
        motifDecisionAdmin.trim(),
      );
      setMessage(`Mise hors service refusée pour ${reparation.article_ref}.`);
      setDecisionHorsService(null);
      setMotifDecisionAdmin('');
      reload();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnCours(false);
    }
  }

  async function confirmerHorsService(reparation) {
    setErreur('');
    setMessage('');
    setEnCours(true);
    try {
      await api.confirmerHorsService(reparation.id);
      setMessage(`Article ${reparation.article_ref} désactivé et retiré du stock disponible.`);
      reload();
      reloadArticles();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnCours(false);
    }
  }

  function demanderRetour(reparation, mode) {
    setRetourEnCours({ reparation, mode });
    setMotifRetour('');
    setErreur('');
    setMessage('');
  }

  async function confirmerRetour(e) {
    e.preventDefault();
    const raison = motifRetour.trim();
    if (!raison) {
      setErreur('La raison du choix est obligatoire.');
      return;
    }
    const { reparation, mode } = retourEnCours;
    setErreur('');
    setMessage('');
    setEnCours(true);
    try {
      if (mode === 'came') {
        await api.remettreEnStock(reparation.id, raison);
        setMessage(`Article ${reparation.article_ref} remis en stock au CAME. Justificatif généré.`);
      } else {
        await api.restituerEntite(reparation.id, raison);
        setMessage(`Article ${reparation.article_ref} restitué à ${reparation.entite_origine_nom}. Justificatif généré.`);
      }
      setRetourEnCours(null);
      setMotifRetour('');
      reload();
      reloadArticles();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnCours(false);
    }
  }

  async function televerserJustificatif(e) {
    const fichier = e.target.files?.[0];
    if (!fichier || !reparationPourJustificatif) return;
    setErreur('');
    setMessage('');
    setEnCours(true);
    try {
      await api.televerserDocumentReparation(reparationPourJustificatif, fichier);
      setMessage('Justificatif de sortie enregistré.');
      reload();
    } catch (err) {
      setErreur(err.message);
    } finally {
      setReparationPourJustificatif(null);
      e.target.value = '';
      setEnCours(false);
    }
  }

  return (
    <>
      <PageHeader
        titre="Maintenance"
        sousTitre={peutEnvoyer
          ? "Signalez la panne de l’article à envoyer : le moteur de diagnostic reconnaît les pannes connues et propose une solution à l’agent de maintenance."
          : "Analyse des articles reçus, diagnostic, décision, puis retour au CAME ou reprise directe avec justificatif PDF."}
      >
        <button type="button" className="btn" onClick={() => api.exporter('reparations', 'excel')}>
          Excel
        </button>
        <button type="button" className="btn" onClick={() => api.exporter('reparations', 'pdf')}>
          PDF
        </button>
        <button type="button" className="btn" onClick={reload}>Actualiser</button>
      </PageHeader>

      <input
        ref={justificatifInputRef}
        type="file"
        accept=".pdf,.jpg,.jpeg,.png"
        style={{ display: 'none' }}
        onChange={televerserJustificatif}
      />

      <Alert type="erreur">{erreur}</Alert>
      <Alert type="ok">{message}</Alert>

      {peutEnvoyer && (
        <Card titre="Envoyer un article en réparation">
          <form onSubmit={envoyer}>
            {articlesDisponibles.length === 0 ? (
              <Empty>
                {estDemandeur
                  ? 'Aucun article détenu par votre entité n’est disponible pour une réparation.'
                  : 'Aucun article individualisé disponible (stock CAME ou détenu par une entité).'}
              </Empty>
            ) : (
              <>
                <div className="form-grille">
                  <Field label="Article">
                    <select
                      value={articleId}
                      onChange={(e) => {
                        setArticleId(e.target.value);
                        setProblemesChoisis([]);
                        setAutreProbleme('');
                      }}
                      required
                    >
                      <option value="">— Choisir un article —</option>
                      {articlesDisponibles.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.ref_article} — {a.type_article_nom}
                          {a.num_serie ? ` (n° ${a.num_serie})` : ''}
                          {a.statut === 'sorti'
                            ? ` — détenu par ${a.entite_actuelle_nom || 'une entité'}`
                            : ' — CAME'}
                        </option>
                      ))}
                    </select>
                  </Field>

                  <Field label="Prestataire (facultatif)">
                    <input
                      value={prestataire}
                      onChange={(e) => setPrestataire(e.target.value)}
                      placeholder="Réparateur, atelier…"
                    />
                  </Field>
                </div>

                {articleChoisi && (
                  <Field label="Panne constatée">
                    {problemesDuType.length === 0 ? (
                      <small>
                        Aucune panne n’est encore référencée pour ce type d’article :
                        décrivez-la ci-dessous, l’agent l’enregistrera comme nouveau mot-clé.
                      </small>
                    ) : (
                      <div className="chips">
                        {problemesDuType.map((p) => (
                          <button
                            key={p.id}
                            type="button"
                            className={`btn btn-sm${problemesChoisis.includes(p.id) ? ' btn-primary' : ''}`}
                            aria-pressed={problemesChoisis.includes(p.id)}
                            onClick={() => basculerProbleme(p.id)}
                          >
                            {p.libelle}
                          </button>
                        ))}
                      </div>
                    )}
                  </Field>
                )}

                <Field label={articleChoisi ? 'Autre problème / précisions' : 'Description du problème'}>
                  <textarea
                    value={autreProbleme}
                    onChange={(e) => setAutreProbleme(e.target.value)}
                    placeholder="Panne non listée, symptômes constatés…"
                  />
                </Field>
              </>
            )}

            {articlesDisponibles.length > 0 && (
              <div className="form-actions">
                <button type="submit" className="btn btn-primary" disabled={enCours}>
                  Envoyer en réparation
                </button>
              </div>
            )}
          </form>
        </Card>
      )}

      {peutAgir && (
        <Card titre="Articles reçus — analyse du moteur">
          {dossiersRecus.length === 0 ? (
            <Empty>Aucun article en attente de diagnostic.</Empty>
          ) : (
            <div className="grille-cartes">
              {dossiersRecus.map((r) => {
                const analyse = r.analyse || {};
                const niveau = NIVEAUX_GRAVITE[analyse.niveau] || NIVEAUX_GRAVITE.aucun;
                const bloqueHorsService = r.decision === 'hors_service'
                  && r.decision_partagee
                  && r.decision_admin_statut !== 'refusee';
                return (
                  <div key={r.id} className="sous-carte">
                    <div className="entete-carte">
                      <strong>{r.article_ref}</strong>
                      <Badge ton={niveau.ton}>{niveau.libelle}</Badge>
                    </div>
                    <div className="sous-titre">
                      {r.type_article_nom} — dossier {r.ref_reparation} — reçu le {fmtDateHeure(r.date_envoi)}
                    </div>
                    <div className="sous-titre">Origine : {r.entite_origine_nom || 'CAME'}</div>

                    <p className="texte-carte">
                      Signalé par l’expéditeur :{' '}
                      {r.problemes_signales?.length
                        ? r.problemes_signales.map((p) => p.libelle).join(', ')
                        : r.motif}
                    </p>

                    {analyse.explication && (
                      <p className="texte-carte">{analyse.explication}</p>
                    )}

                    {(analyse.problemes || []).map((p) => (
                      <div key={p.probleme} className="bloc-analyse">
                        <div>
                          <strong>{p.libelle}</strong>{' '}
                          <Badge ton={(NIVEAUX_GRAVITE[p.niveau] || NIVEAUX_GRAVITE.aucun).ton}>
                            {p.occurrences} occurrence(s)
                          </Badge>
                        </div>
                        {p.solutions.length ? (
                          <ul className="liste-solutions">
                            {p.solutions.map((s) => (
                              <li key={s.id}>
                                {s.libelle} <small>({s.type_action_libelle})</small>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <small>Problème inconnu du catalogue : l’agent qualifiera la panne.</small>
                        )}
                      </div>
                    ))}

                    {analyse.decision_proposee && (
                      <p className="texte-carte">
                        Décision proposée : <strong>{DECISIONS_REPARATION[analyse.decision_proposee] || analyse.decision_proposee}</strong>
                      </p>
                    )}

                    {bloqueHorsService ? (
                      <p className="texte-carte">
                        {r.decision_admin_statut === 'approuvee'
                          ? 'Approuvée : en attente de la confirmation du CAME.'
                          : 'En attente de la décision de l’administrateur.'}
                      </p>
                    ) : (
                      <div className="form-actions">
                        <button type="button" className="btn btn-sm btn-primary" onClick={() => ouvrirDiagnostic(r)}>
                          Diagnostiquer
                        </button>
                        <button type="button" className="btn btn-sm" onClick={() => { setReparationATerminer(r); setCommentaire(''); }}>
                          Réparation effectuée
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      )}

      {diagnostic && (
        <div className="modal-backdrop" style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000, overflowY: 'auto' }}>
          <form className="card" onSubmit={enregistrerDiagnostic} style={{ background: '#fff', padding: '2rem', borderRadius: '8px', width: '92%', maxWidth: '640px', margin: '2rem 0' }}>
            <h2>Diagnostic — {diagnostic.article_ref}</h2>
            <p style={{ marginTop: 0, color: '#475569', fontSize: '0.9rem' }}>
              Signalé : {diagnostic.problemes_signales?.length
                ? diagnostic.problemes_signales.map((p) => p.libelle).join(', ')
                : diagnostic.motif}
            </p>
            <Alert type="erreur">{erreur}</Alert>

            <Field label="Le problème signalé est-il réel ?">
              <div className="chips">
                <button
                  type="button"
                  className={`btn btn-sm${confirmation === 'confirme' ? ' btn-primary' : ''}`}
                  onClick={() => setConfirmation('confirme')}
                >
                  Confirmé
                </button>
                <button
                  type="button"
                  className={`btn btn-sm${confirmation === 'infirme' ? ' btn-primary' : ''}`}
                  onClick={() => setConfirmation('infirme')}
                >
                  Infirmé
                </button>
              </div>
            </Field>

            <Field label="Problème réellement constaté">
              <select
                value={problemeConstateId}
                onChange={(e) => { setProblemeConstateId(e.target.value); setSolutionChoisie(''); }}
              >
                <option value="">— Choisir un problème —</option>
                {(catalogue || [])
                  .filter((p) => p.actif && p.type_article === diagnosticTypeArticle)
                  .map((p) => (
                    <option key={p.id} value={p.id}>{p.libelle}</option>
                  ))}
                <option value="__nouveau__">Nouveau problème (nouveau mot-clé)</option>
              </select>
            </Field>

            {problemeConstateId === '__nouveau__' && (
              <Field label="Libellé du nouveau problème">
                <input
                  value={nouveauProbleme}
                  onChange={(e) => setNouveauProbleme(e.target.value)}
                  placeholder="Ex. : écran fissuré"
                  required
                />
              </Field>
            )}

            <Field label="Solution appliquée ou préconisée">
              <select
                value={solutionChoisie}
                onChange={(e) => setSolutionChoisie(e.target.value)}
                required
              >
                <option value="">— Choisir une solution —</option>
                {solutionsDuProbleme.map((s) => (
                  <option key={s.id} value={s.id}>{s.libelle}</option>
                ))}
                <option value="__nouvelle__">Nouvelle solution</option>
              </select>
            </Field>

            {solutionChoisie === '__nouvelle__' && (
              <div className="form-grille">
                <Field label="Libellé de la solution">
                  <input
                    value={nouvelleSolution}
                    onChange={(e) => setNouvelleSolution(e.target.value)}
                    placeholder="Ex. : remplacer la batterie"
                    required
                  />
                </Field>
                <Field label="Type d’action">
                  <select value={solutionTypeAction} onChange={(e) => setSolutionTypeAction(e.target.value)}>
                    {Object.entries(TYPES_SOLUTION).map(([valeur, libelle]) => (
                      <option key={valeur} value={valeur}>{libelle}</option>
                    ))}
                  </select>
                </Field>
              </div>
            )}

            <Field label="Nature exacte de la panne (commentaire de l’agent)">
              <textarea
                value={diagnosticAgent}
                onChange={(e) => setDiagnosticAgent(e.target.value)}
                placeholder="Constat, pièces changées, intervention réalisée…"
              />
            </Field>

            <Field label="Décision (facultative)">
              <select value={decision} onChange={(e) => setDecision(e.target.value)}>
                <option value="">— Aucune décision —</option>
                {Object.entries(DECISIONS_REPARATION).map(([valeur, libelle]) => (
                  <option key={valeur} value={valeur}>{libelle}</option>
                ))}
              </select>
            </Field>

            {decision && (
              <>
                <Field label="Raisons de la décision">
                  <textarea
                    value={decisionRaisons}
                    onChange={(e) => setDecisionRaisons(e.target.value)}
                    placeholder="Coût, récidive, obsolescence…"
                  />
                </Field>
                <label className="case">
                  <input
                    type="checkbox"
                    checked={decisionPartagee}
                    onChange={(e) => setDecisionPartagee(e.target.checked)}
                  />
                  Rendre cette décision visible aux utilisateurs concernés
                  (demandeur et son entité, par e-mail)
                </label>
              </>
            )}

            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={enCours}>
                Enregistrer le diagnostic
              </button>
              <button type="button" className="btn" onClick={fermerDiagnostic}>
                Annuler
              </button>
            </div>
          </form>
        </div>
      )}

      {reparationATerminer && (
        <div className="modal-backdrop" style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <form className="card" onSubmit={terminer} style={{ background: '#fff', padding: '2rem', borderRadius: '8px', width: '90%', maxWidth: '520px' }}>
            <h2>Réparation effectuée — {reparationATerminer.article_ref}</h2>
            <Field label="Commentaire (facultatif)">
              <textarea
                value={commentaire}
                onChange={(e) => setCommentaire(e.target.value)}
                placeholder="Intervention réalisée, pièces changées…"
              />
            </Field>
            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={enCours}>Confirmer</button>
              <button
                type="button"
                className="btn"
                onClick={() => { setReparationATerminer(null); setCommentaire(''); }}
              >
                Annuler
              </button>
            </div>
          </form>
        </div>
      )}

      {retourEnCours && (
        <div className="modal-backdrop" style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <form className="card" onSubmit={confirmerRetour} style={{ background: '#fff', padding: '2rem', borderRadius: '8px', width: '90%', maxWidth: '520px' }}>
            <h2>
              {retourEnCours.mode === 'came'
                ? 'Retour au stock du CAME'
                : 'Reprise directe par l’entité'} — {retourEnCours.reparation.article_ref}
            </h2>
            <p style={{ marginTop: 0, color: '#475569', fontSize: '0.9rem' }}>
              Le justificatif PDF est généré automatiquement avec les dates, l’intervention
              et la raison saisie ci-dessous.
            </p>
            <Alert type="erreur">{erreur}</Alert>
            <Field label="Raison du choix (obligatoire)">
              <textarea
                value={motifRetour}
                onChange={(e) => setMotifRetour(e.target.value)}
                required
                placeholder="Ex. : échange standard effectué, l’article reste affecté au service…"
              />
            </Field>
            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={enCours}>
                Confirmer et générer le justificatif
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => { setRetourEnCours(null); setMotifRetour(''); }}
              >
                Annuler
              </button>
            </div>
          </form>
        </div>
      )}

      <Card titre="Dossiers de réparation">
        {loading && !reparations ? (
          <Loading />
        ) : error && !reparations ? (
          <ErreurChargement erreur={error} onRetry={reload} />
        ) : reparations.length === 0 ? (
          <Empty>Aucune réparation enregistrée.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Référence</th>
                  <th>Article</th>
                  <th>Motif</th>
                  <th>Prestataire</th>
                  <th>Envoyé le</th>
                  <th>État</th>
                  <th>Diagnostic</th>
                  {peutAgir && <th>Actions</th>}
                  <th>Retour</th>
                  <th>Justificatif de sortie</th>
                </tr>
              </thead>
              <tbody>
                {reparations.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.ref_reparation}</strong></td>
                    <td>
                      {r.article_ref} — {r.type_article_nom}
                      <br />
                      <small>Origine : {r.entite_origine_nom || 'CAME'}</small>
                    </td>
                    <td>{r.motif}</td>
                    <td>{r.prestataire || '—'}</td>
                    <td>{fmtDateHeure(r.date_envoi)}</td>
                    <td>
                      <Badge ton={TON_ETAT[r.etat] || 'gris'}>
                        {ETATS_REPARATION[r.etat] || r.etat_libelle || r.etat}
                      </Badge>
                    </td>
                    <td>
                      {r.diagnostic_confirme === 'en_attente' ? (
                        <small>{DIAGNOSTICS_REPARATION.en_attente}</small>
                      ) : (
                        <>
                          <Badge ton={r.diagnostic_confirme === 'confirme' ? 'vert' : 'jaune'}>
                            {DIAGNOSTICS_REPARATION[r.diagnostic_confirme] || r.diagnostic_libelle}
                          </Badge>
                          {r.probleme_constate_libelle && (
                            <div><small>Constaté : {r.probleme_constate_libelle}</small></div>
                          )}
                          {r.solution_proposee_libelle && (
                            <div><small>Solution : {r.solution_proposee_libelle}</small></div>
                          )}
                          {r.decision_libelle && (
                            <div>
                              <small>
                                Décision : {r.decision_libelle}
                                {r.decision_partagee ? ' (partagée)' : ' (non partagée)'}
                              </small>
                            </div>
                          )}
                          {r.decision_partagee && r.decision_raisons && (
                            <div><small>Raisons : {r.decision_raisons}</small></div>
                          )}
                        </>
                      )}
                    </td>
                    {(peutAgir || peutDecider || peutConfirmerHorsService) && (
                      <td>
                        {peutDecider
                          && r.decision === 'hors_service'
                          && r.decision_partagee
                          && !r.decision_admin_statut && (
                            <div>
                              <strong>Décision proposée : Mise hors service</strong>
                              {r.analyse?.explication && (
                                <div><small>{r.analyse.explication}</small></div>
                              )}
                              {(r.analyse?.problemes || []).map((p) => (
                                <div key={p.probleme}>
                                  <small>
                                    {p.libelle} — {p.occurrences} occurrence(s),
                                    période {p.fenetre_jours} jour(s), seuil {p.seuil}
                                  </small>
                                </div>
                              ))}
                              {decisionHorsService?.id === r.id ? (
                                <>
                                  <Field label="Observation ou motif">
                                    <input
                                      value={motifDecisionAdmin}
                                      onChange={(e) => setMotifDecisionAdmin(e.target.value)}
                                      placeholder="Motif obligatoire en cas de refus"
                                    />
                                  </Field>
                                  <Field label="Destination en cas de refus">
                                    <select
                                      value={destinationRefus}
                                      onChange={(e) => setDestinationRefus(e.target.value)}
                                    >
                                      <option value="came">Retour au CAME</option>
                                      {r.entite_origine && (
                                        <option value="entite">Retour à l’entité</option>
                                      )}
                                    </select>
                                  </Field>
                                  <button
                                    type="button"
                                    className="btn btn-sm btn-primary"
                                    disabled={enCours}
                                    onClick={() => approuverHorsService(r)}
                                  >
                                    Approuver
                                  </button>
                                  <button
                                    type="button"
                                    className="btn btn-sm"
                                    disabled={enCours}
                                    style={{ marginLeft: '0.35rem' }}
                                    onClick={() => refuserHorsService(r)}
                                  >
                                    Refuser
                                  </button>
                                </>
                              ) : (
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => {
                                    setDecisionHorsService(r);
                                    setMotifDecisionAdmin('');
                                    setDestinationRefus('came');
                                  }}
                                >
                                  Décider
                                </button>
                              )}
                            </div>
                          )}
                        {peutConfirmerHorsService
                          && r.decision_admin_statut === 'approuvee'
                          && !r.date_confirmation_hors_service && (
                            <div>
                              <strong>Décision approuvée : Mise hors service</strong>
                              {r.analyse?.explication && (
                                <div><small>{r.analyse.explication}</small></div>
                              )}
                              {(r.analyse?.problemes || []).map((p) => (
                                <div key={p.probleme}>
                                  <small>
                                    {p.libelle} — {p.occurrences} occurrence(s),
                                    période {p.fenetre_jours} jour(s)
                                  </small>
                                </div>
                              ))}
                              {r.decision_raisons && (
                                <div><small>Motif de maintenance : {r.decision_raisons}</small></div>
                              )}
                              {r.decision_admin_motif && (
                                <div><small>Motif administratif : {r.decision_admin_motif}</small></div>
                              )}
                              {articlesLoading ? (
                                <small>Vérification du statut de l’article…</small>
                              ) : articleEnReparation(r, articles) ? (
                                <button
                                  type="button"
                                  className="btn btn-sm btn-primary"
                                  disabled={enCours}
                                  onClick={() => confirmerHorsService(r)}
                                >
                                  Désactiver l’article
                                </button>
                              ) : (
                                <p>
                                  L'article n'est plus en réparation : cette décision ne peut plus être confirmée.
                                  Contactez l'administrateur.
                                </p>
                              )}
                            </div>
                          )}
                        {peutAgir
                          && r.decision === 'hors_service'
                          && r.decision_partagee
                          && r.decision_admin_statut !== 'refusee' && (
                            <p>
                              {r.decision_admin_statut === 'approuvee'
                                ? 'Approuvée : en attente de la confirmation du CAME.'
                                : 'En attente de la décision de l’administrateur.'}
                            </p>
                          )}
                        {peutAgir
                          && !(
                            r.decision === 'hors_service'
                            && r.decision_partagee
                            && r.decision_admin_statut !== 'refusee'
                          ) && (
                          <>
                        {r.etat === 'en_cours' && (
                          <>
                            <button
                              type="button"
                              className="btn btn-sm btn-primary"
                              onClick={() => ouvrirDiagnostic(r)}
                            >
                              Diagnostiquer
                            </button>
                            <button
                              type="button"
                              className="btn btn-sm"
                              style={{ marginLeft: '0.35rem' }}
                              onClick={() => { setReparationATerminer(r); setCommentaire(''); }}
                            >
                              Réparation effectuée
                            </button>
                          </>
                        )}
                        {r.etat === 'terminee' && (
                          <>
                            <button
                              type="button"
                              className="btn btn-sm btn-primary"
                              disabled={enCours}
                              onClick={() => demanderRetour(r, 'came')}
                              title="Solution par défaut : l’article réintègre le stock du CAME."
                            >
                              Retour au CAME
                            </button>
                            {r.entite_origine_nom && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                disabled={enCours}
                                onClick={() => demanderRetour(r, 'entite')}
                                title="Remet directement l’article à son entité d’origine, sans passage par le stock CAME."
                                style={{ marginLeft: '0.35rem' }}
                              >
                                Reprise directe par l’entité
                              </button>
                            )}
                          </>
                        )}
                        {r.etat === 'remise_en_stock' && (
                          <span style={{ fontSize: '0.85rem', color: '#64748b' }}>
                            {r.remise_par_nom ? `Remis au CAME par ${r.remise_par_nom}` : 'Remis au CAME'}
                          </span>
                        )}
                        {r.etat === 'restituee_entite' && (
                          <span style={{ fontSize: '0.85rem', color: '#64748b' }}>
                            {`À ${r.entite_origine_nom || 'l’entité'}${r.restituee_par_nom ? ` par ${r.restituee_par_nom}` : ''}`}
                          </span>
                        )}
                          </>
                        )}
                      </td>
                    )}
                    <td>
                      {r.date_retour ? fmtDateHeure(r.date_retour) : '—'}
                      {r.date_restitution && (
                        <>
                          <br />
                          <small>Restitué le {fmtDateHeure(r.date_restitution)}</small>
                        </>
                      )}
                    </td>
                    <td>
                      {r.document_present ? (
                        <a href={r.document_fichier_url} target="_blank" rel="noreferrer">
                          Consulter le justificatif
                        </a>
                      ) : peutAgir ? (
                        <>
                          <button
                            type="button"
                            className="btn btn-sm"
                            disabled={enCours}
                            onClick={() => {
                              setReparationPourJustificatif(r.id);
                              justificatifInputRef.current?.click();
                            }}
                          >
                            Téléverser
                          </button>
                          {(r.etat === 'remise_en_stock' || r.etat === 'restituee_entite') && (
                            <small style={{ color: '#b45309', display: 'block' }}>Manquant</small>
                          )}
                        </>
                      ) : (r.etat === 'remise_en_stock' || r.etat === 'restituee_entite') ? (
                        <span style={{ color: '#b45309' }}>Manquant</span>
                      ) : (
                        '—'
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
