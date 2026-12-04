import { useState } from 'react';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Badge, Card, Empty, ErreurChargement, Field, Loading, PageHeader } from '../components/ui';
import { libelleExpiration, ETATS_REPARATION, fmtDateHeure, NATURES } from '../lib/format';
import { useLoad } from '../lib/hooks';

const TON_ETAT_REPARATION = {
  en_cours: 'jaune',
  terminee: 'bleu',
  remise_en_stock: 'vert',
  restituee_entite: 'vert',
};

function BadgeExpiration({ date, joursAlerte }) {
  if (!date) return <span>—</span>;
  const cible = new Date(`${date}T00:00:00`);
  const aujourdhui = new Date();
  aujourdhui.setHours(0, 0, 0, 0);
  const jours = Math.round((cible - aujourdhui) / 86400000);
  const ton = jours < 0 ? 'rouge' : jours <= (joursAlerte ?? 30) ? 'jaune' : 'vert';
  return (
    <Badge ton={ton}>
      {libelleExpiration({ date_expiration: date, jours_restants: jours })}
    </Badge>
  );
}

export default function MonStock() {
  const { user } = useAuth();
  const [entiteId, setEntiteId] = useState('');

  const { data, loading, error, reload } = useLoad(
    () => api.monStock(entiteId || undefined),
    [entiteId],
  );

  // Suivi des réparations des articles de l'entité (le serveur filtre pour un demandeur).
  const { data: reparations } = useLoad(() => api.reparations(), []);

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErreurChargement erreur={error} onRetry={reload} />;

  const estDemandeur = user?.role === 'demandeur';
  const estAdmin = Boolean(user && (user.role === 'admin' || user.is_superuser));
  const entites = data?.entites || [];
  const libelleEntite =
    entites.length === 1
      ? `${entites[0].nom_entite}${entites[0].sigle_entite ? ` (${entites[0].sigle_entite})` : ''}`
      : null;

  return (
    <>
      <PageHeader
        titre={estAdmin ? 'Stock des entités' : 'Mon stock'}
        sousTitre="Articles physiques et consommables actuellement détenus par votre entité après attribution par le CAME."
      >
        <button type="button" className="btn" onClick={() => api.exporterMonStock('excel', entiteId || undefined)}>
          Excel
        </button>
        <button type="button" className="btn" onClick={() => api.exporterMonStock('pdf', entiteId || undefined)}>
          PDF
        </button>
        <button type="button" className="btn" onClick={reload}>Actualiser</button>
      </PageHeader>

      {estAdmin && data.synthese_entites?.length > 0 && (
        <Card titre="Synthèse du stock par entité">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Lieu</th>
                  <th>Service</th>
                  <th>Type</th>
                  <th className="num">Articles</th>
                  <th className="num">Consommables</th>
                  <th className="num">Total matériel</th>
                </tr>
              </thead>
              <tbody>
                {data.synthese_entites.map((entite) => (
                  <tr key={entite.entite_id}>
                    <td>{entite.nom_entite}</td>
                    <td>{entite.sigle_entite}</td>
                    <td>{entite.type_entite_libelle || entite.type_entite}</td>
                    <td className="num">{entite.nb_articles}</td>
                    <td className="num">{entite.quantite_consommables}</td>
                    <td className="num">{entite.total_materiel}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {!estDemandeur && entites.length > 0 && (
        <Card>
          <div className="filtres">
            <Field label="Entité">
              <select value={entiteId} onChange={(e) => setEntiteId(e.target.value)}>
                <option value="">Toutes les entités</option>
                {entites.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.nom_entite}
                    {e.sigle_entite ? ` (${e.sigle_entite})` : ''}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        </Card>
      )}

      <Card titre={libelleEntite ? `Consommables détenus — ${libelleEntite}` : 'Consommables détenus'}>
        {data.consommables.length === 0 ? (
          <Empty>Aucun consommable attribué.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Catégorie</th>
                  <th>Nature</th>
                  <th>Quantité</th>
                  <th>Expiration</th>
                </tr>
              </thead>
              <tbody>
                {data.consommables.map((c) => (
                  <tr key={c.type_article}>
                    <td><strong>{c.type_article_nom}</strong></td>
                    <td>{c.categorie_nom}</td>
                    <td>{NATURES[c.nature] || c.nature}</td>
                    <td className="num">{c.quantite}</td>
                    <td>
                      <BadgeExpiration date={c.date_expiration} joursAlerte={c.jours_alerte} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card titre={libelleEntite ? `Articles confiés — ${libelleEntite}` : 'Articles confiés'}>
        {data.articles.length === 0 ? (
          <Empty>Aucun article individualisé attribué.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Référence</th>
                  <th>N° de série</th>
                  <th>Clé de licence</th>
                  <th>Type</th>
                  <th>Nature</th>
                  <th>Expiration</th>
                </tr>
              </thead>
              <tbody>
                {data.articles.map((a) => (
                  <tr key={a.id}>
                    <td><strong>{a.ref_article}</strong></td>
                    <td>{a.num_serie || '—'}</td>
                    <td>{a.cle_licence || '—'}</td>
                    <td>{a.type_article_nom}</td>
                    <td>{NATURES[a.nature] || a.nature}</td>
                    <td>
                      <BadgeExpiration date={a.date_expiration} joursAlerte={a.jours_alerte} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {estDemandeur && (
        <Card titre="Suivi des réparations de mes articles">
          {(reparations || []).length === 0 ? (
            <Empty>Aucune réparation enregistrée pour les articles de votre entité.</Empty>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Référence</th>
                    <th>Article</th>
                    <th>Envoyé le</th>
                    <th>État</th>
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
                      </td>
                      <td>{fmtDateHeure(r.date_envoi)}</td>
                      <td>
                        <Badge ton={TON_ETAT_REPARATION[r.etat] || 'gris'}>
                          {ETATS_REPARATION[r.etat] || r.etat_libelle || r.etat}
                        </Badge>
                        {r.etat === 'remise_en_stock' && (
                          <div style={{ color: '#64748b', fontSize: '0.8rem' }}>
                            Remis au CAME : ne fait plus partie des avoirs de l’entité.
                          </div>
                        )}
                      </td>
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
                            Consulter
                          </a>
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
      )}
    </>
  );
}
