import { useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Badge, Card, Empty, ErreurChargement, Field, Loading, PageHeader } from '../components/ui';
import { fmtDateHeure, TYPES_MOUVEMENT } from '../lib/format';
import { useLoad } from '../lib/hooks';

const LIMITE = 300;

export default function Mouvements() {
  const [typeMouvement, setTypeMouvement] = useState('');
  const [entiteId, setEntiteId] = useState('');
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [sortiePourPreuve, setSortiePourPreuve] = useState(null);
  const preuveInputRef = useRef(null);
  const { user } = useAuth();

  const { data: entites } = useLoad(() => api.list('entites'), []);
  const { data, loading, error, reload } = useLoad(
    () => api.list('mouvements', { type_mouvement: typeMouvement, entite: entiteId }),
    [typeMouvement, entiteId],
  );
  // Décisions et refus enregistrés sur les lignes de bons de sortie.
  // Le serveur ne renvoie que celles visibles par l'utilisateur (entité pour un demandeur).
  const { data: interventions, loading: chargementDecisions, error: erreurDecisions, reload: reloadDecisions } =
    useLoad(() => api.list('interventions'), []);

  // Regroupe uniquement les mouvements portant la même référence d'opération.
  // Les anciennes lignes sans operation_ref restent affichées individuellement.
  const mouvementsGroupes = useMemo(() => {
    const groupes = new Map();

    (data || []).forEach((m) => {
      const cle = m.operation_ref || `mouvement-${m.id}`;

      if (!groupes.has(cle)) {
        groupes.set(cle, {
          ...m,
          ids: [m.id],
          cibles: [],
          quantite_totale: 0,
          nombre_articles: 0,
        });
      }

      const groupe = groupes.get(cle);
      groupe.ids.push(...(groupe.ids.includes(m.id) ? [] : [m.id]));
      if (m.cible && !groupe.cibles.includes(m.cible)) {
        groupe.cibles.push(m.cible);
      }
      groupe.quantite_totale += m.article ? 1 : Number(m.quantite || 0);
      if (m.article) groupe.nombre_articles += 1;
    });

    return Array.from(groupes.values());
  }, [data]);

  const handleAgentClick = (m) => {
    const details = m.utilisateur_details || {};
    const nomComplet =
      details.nom_complet ||
      m.utilisateur_nom_saisi ||
      [details.first_name, details.last_name].filter(Boolean).join(' ') ||
      m.utilisateur_nom ||
      'Nom non renseigné';

    setSelectedAgent({
      username: '',
      nomComplet,
      role: details.role_libelle || m.utilisateur_role_saisi || details.role || 'Agent',
    });
  };

  return (
    <>
      <input ref={preuveInputRef} type="file" accept=".pdf,.jpg,.jpeg,.png" style={{ display: 'none' }} onChange={async (e) => {
        const fichier = e.target.files?.[0];
        if (!fichier || !sortiePourPreuve) return;
        try {
          await api.televerserPreuveSortie(sortiePourPreuve, fichier);
          alert('Document signé enregistré. Il est maintenant consultable depuis les mouvements.');
          reload();
        } catch (err) {
          alert('Téléversement impossible : ' + err.message);
        } finally {
          setSortiePourPreuve(null);
          e.target.value = '';
        }
      }} />
      <PageHeader titre="Mouvements" sousTitre="Historique complet : jamais supprimé, jamais modifié à la main." />
      <Card>
        <div className="filtres">
          <Field label="Type de mouvement">
            <select value={typeMouvement} onChange={(e) => setTypeMouvement(e.target.value)}>
              <option value="">Tous</option>
              {Object.entries(TYPES_MOUVEMENT)
                .filter(([valeur]) => !['retour', 'controle_retour', 'perte', 'correction'].includes(valeur))
                .map(([valeur, libelle]) => (
                <option key={valeur} value={valeur}>
                  {libelle}
                </option>
                ))}
            </select>
          </Field>
          <Field label="Entité concernée">
            <select value={entiteId} onChange={(e) => setEntiteId(e.target.value)}>
              <option value="">Toutes</option>
              {(entites || []).map((e) => (
                <option key={e.id} value={e.id}>
                  {e.nom_entite} ({e.sigle_entite}){e.type_entite_libelle ? ` — ${e.type_entite_libelle}` : ''}
                </option>
              ))}
            </select>
          </Field>
          <button type="button" className="btn" onClick={() => api.exporter('mouvements', 'excel', { type_mouvement: typeMouvement, entite: entiteId })}>Exporter Excel</button>
          <button type="button" className="btn" onClick={() => api.exporter('mouvements', 'pdf', { type_mouvement: typeMouvement, entite: entiteId })}>Exporter PDF</button>
          <button type="button" className="btn" onClick={reload}>
            Actualiser
          </button>
        </div>

        {loading && !data ? (
          <Loading />
        ) : error && !data ? (
          <ErreurChargement erreur={error} onRetry={reload} />
        ) : mouvementsGroupes.length === 0 ? (
          <Empty>Aucun mouvement.</Empty>
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Mouvement / Opération</th>
                    <th>Article / Type</th>
                    <th className="num">Quantité totale</th>
                    <th>Entité</th>
                    <th>Enregistré par</th>
                    <th>Document de sortie</th>
                  </tr>
                </thead>
                <tbody>
                  {mouvementsGroupes.slice(0, LIMITE).map((m) => (
                    <tr key={m.operation_ref || m.id}>
                      <td>{fmtDateHeure(m.date_mouvement)}</td>
                      <td>
                        {TYPES_MOUVEMENT[m.type_mouvement] || m.type_mouvement}
                        {m.operation_ref && (
                          <div style={{ color: '#64748b', fontSize: '0.8rem' }}>
                            {m.operation_ref}
                          </div>
                        )}
                      </td>
                      <td>
                        {m.cibles.length > 1
                          ? `${m.cibles.length} références : ${m.cibles.slice(0, 3).join(', ')}${m.cibles.length > 3 ? '…' : ''}`
                          : (m.cibles[0] || m.type_article_nom || '—')}
                      </td>
                      <td className="num">{m.quantite_totale}</td>
                      <td>{m.entite ? <Link to={`/entites/${m.entite}`}>{m.entite_nom}</Link> : '—'}</td>
                      <td>
                        <button
                          type="button"
                          onClick={() => handleAgentClick(m)}
                          style={{
                            background: 'none',
                            border: 'none',
                            color: '#0056b3',
                            cursor: 'pointer',
                            padding: 0,
                            fontWeight: 'bold',
                            textDecoration: 'underline',
                          }}
                        >
                          {m.utilisateur_nom_saisi || m.utilisateur_nom || '—'}
                        </button>
                      </td>
                      <td>
                        {m.sortie_id ? (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                            <a href={`/api/sorties/${m.sortie_id}/bon-physique/`} target="_blank" rel="noreferrer">Bon physique PDF</a>
                            {m.preuve_disponible ? (
                              <a href={`/api/sorties/${m.sortie_id}/preuve/`} target="_blank" rel="noreferrer">Consulter le bon signé</a>
                            ) : (user?.role === 'agent_came' || user?.role === 'admin' || user?.is_superuser) ? (
                              <button type="button" className="btn btn-sm" onClick={() => { setSortiePourPreuve(m.sortie_id); preuveInputRef.current?.click(); }}>Téléverser le scan signé</button>
                            ) : <span style={{ color: '#b45309' }}>Bon signé en attente</span>}
                          </div>
                        ) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {mouvementsGroupes.length > LIMITE && (
              <small>
                {LIMITE} opérations les plus récentes affichées sur {mouvementsGroupes.length}. Utilise les filtres pour affiner.
              </small>
            )}
          </>
        )}
      </Card>

      <Card titre="Décisions et refus sur les bons de sortie">
        {chargementDecisions && !interventions ? (
          <Loading />
        ) : erreurDecisions && !interventions ? (
          <ErreurChargement erreur={erreurDecisions} onRetry={reloadDecisions} />
        ) : (interventions || []).length === 0 ? (
          <Empty>Aucune décision enregistrée.</Empty>
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Bon</th>
                    <th>Article / Étape</th>
                    <th className="num">Quantité demandée</th>
                    <th>Décision</th>
                    <th>Motif</th>
                    <th>Décidée par</th>
                  </tr>
                </thead>
                <tbody>
                  {interventions.slice(0, LIMITE).map((i) => {
                    const refusee = i.quantite_decidee === 0;
                    const partielle =
                      !refusee && i.quantite_demandee != null && i.quantite_decidee < i.quantite_demandee;
                    return (
                      <tr key={i.id}>
                        <td>{fmtDateHeure(i.date_intervention)}</td>
                        <td>{i.bon_reference || '—'}</td>
                        <td>
                          {i.article_nom || '—'}
                          <div style={{ color: '#64748b', fontSize: '0.8rem' }}>
                            {i.role_intervention_libelle || i.role_intervention}
                          </div>
                        </td>
                        <td className="num">{i.quantite_demandee ?? '—'}</td>
                        <td>
                          {refusee ? (
                            <Badge ton="rouge">Refusée</Badge>
                          ) : partielle ? (
                            <Badge ton="jaune">{`Accordée partiellement : ${i.quantite_decidee}`}</Badge>
                          ) : (
                            <Badge ton="vert">{`Accordée : ${i.quantite_decidee}`}</Badge>
                          )}
                        </td>
                        <td>{i.motif || '—'}</td>
                        <td>{i.utilisateur_nom || '—'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {interventions.length > LIMITE && (
              <small>
                {LIMITE} décisions les plus récentes affichées sur {interventions.length}.
              </small>
            )}
          </>
        )}
      </Card>

      {selectedAgent && (
        <div style={{
          position: 'fixed', top: 0, left: 0, width: '100vw', height: '100vh',
          backgroundColor: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center',
          justifyContent: 'center', zIndex: 9999,
        }}>
          <div style={{
            backgroundColor: '#fff', padding: '24px', borderRadius: '8px', width: '380px',
            boxShadow: '0 4px 15px rgba(0,0,0,0.2)',
          }}>
            <h3 style={{ margin: '0 0 16px 0', color: '#1e293b', fontSize: '1.2rem' }}>
              Détails de l'Agent
            </h3>
            <div style={{ fontSize: '0.95rem', lineHeight: '1.6', color: '#334155', marginBottom: '20px' }}>
              
              <p><strong>Nom du compte :</strong> {selectedAgent.nomComplet}</p>
              <p><strong>Rôle :</strong> {selectedAgent.role}</p>
            </div>
            <div style={{ textAlign: 'right' }}>
              <button
                type="button"
                onClick={() => setSelectedAgent(null)}
                className="btn"
                style={{
                  backgroundColor: '#1e293b', color: '#fff', border: 'none',
                  padding: '8px 16px', borderRadius: '4px', cursor: 'pointer',
                }}
              >
                Fermer
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
