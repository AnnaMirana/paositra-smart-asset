import { useMemo, useState } from 'react';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Alert, Badge, Card, Empty, ErreurChargement, Field, Loading, PageHeader } from '../components/ui';
import { libelleExpiration, NATURES } from '../lib/format';
import { useLoad } from '../lib/hooks';

// Pour chaque type : stock physique (en rayon au CAME), stock réservé par les bons autorisés ou validés
// pas encore sortis, et stock encore disponible pour de nouvelles autorisations.
export default function Stock() {
  const { user } = useAuth();
  const { data, loading, error, reload } = useLoad(async () => {
    const types = await api.list('types-article');
    const stocks = await Promise.all(types.map((t) => api.stock(t.id)));
    return types.map((t, i) => ({ ...t, ...stocks[i] }));
  }, []);
  const [recherche, setRecherche] = useState('');
  const [categorie, setCategorie] = useState('');
  const [referencesType, setReferencesType] = useState(null);
  const [referencesErreur, setReferencesErreur] = useState('');
  const [referencesChargement, setReferencesChargement] = useState(false);
  const peutConsulterReferences = Boolean(
    user && (user.role === 'admin' || user.role === 'agent_came' || user.is_superuser),
  );

  async function ouvrirReferences(type) {
    setReferencesType({ ...type, references: [] });
    setReferencesErreur('');
    setReferencesChargement(true);
    try {
      const resultat = await api.referencesCame(type.id);
      setReferencesType({ ...type, references: resultat.references || [] });
    } catch (e) {
      setReferencesErreur(e.message);
    } finally {
      setReferencesChargement(false);
    }
  }

  const lignes = useMemo(() => {
    const q = recherche.trim().toLowerCase();
    return (data || []).filter(
      (t) =>
        (!categorie || String(t.categorie) === categorie) &&
        (!q || `${t.nom_type_article} ${t.marque || ''}`.toLowerCase().includes(q)),
    );
  }, [data, recherche, categorie]);

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErreurChargement erreur={error} onRetry={reload} />;

  const categories = [...new Map(
    data.map((t) => [String(t.categorie), t.categorie_nom]),
  )].sort((a, b) => a[1].localeCompare(b[1]));
  const alertes = data.filter(
    (t) => t.date_expiration && t.etat_expiration && t.etat_expiration !== 'ok',
  );

  return (
    <>
      <PageHeader
        titre="Stock"
        sousTitre="Stock physique, quantités réservées par les bons en cours, et stock disponible pour de nouvelles autorisations."
      >
        <button type="button" className="btn" onClick={() => api.exporter('types-article', 'excel', { categorie, search: recherche })}>Excel</button>
        <button type="button" className="btn" onClick={() => api.exporter('types-article', 'pdf', { categorie, search: recherche })}>PDF</button>
        <button type="button" className="btn" onClick={reload}>
          Actualiser
        </button>
      </PageHeader>

      {alertes.length > 0 && (
        <Alert type="attention">
          {alertes.length} type(s) d’article à renouveler :{' '}
          {alertes
            .map((t) => `${t.nom_type_article} (${libelleExpiration(t)})`)
            .join(' — ')}
        </Alert>
      )}

      {referencesType && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <div className="card" style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px', width: '92%', maxWidth: '560px', maxHeight: '85vh', overflowY: 'auto' }}>
            <h2>Références au CAME — {referencesType.nom_type_article}</h2>
            {referencesErreur && <Alert type="erreur">{referencesErreur}</Alert>}
            {referencesChargement ? <Loading /> : referencesType.references.length ? (
              <ul>
                {referencesType.references.map((article) => (
                  <li key={article.id}>{article.ref_article}</li>
                ))}
              </ul>
            ) : <Empty>Aucun article de ce type n’est actuellement en stock au CAME.</Empty>}
            <button type="button" className="btn btn-secondary" onClick={() => setReferencesType(null)}>Fermer</button>
          </div>
        </div>
      )}

      <Card>
        <div className="filtres">
          <Field label="Rechercher">
            <input value={recherche} onChange={(e) => setRecherche(e.target.value)} placeholder="Nom ou marque…" />
          </Field>
          <Field label="Catégorie">
            <select value={categorie} onChange={(e) => setCategorie(e.target.value)}>
              <option value="">Toutes</option>
              {categories.map(([id, nom]) => (
                <option key={id} value={id}>{nom}</option>
              ))}
            </select>
          </Field>
        </div>
        {lignes.length === 0 ? (
          <Empty>Aucun type d’article à afficher.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Catégorie</th>
                  <th>Type</th>
                  <th>Nature</th>
                  <th>Marque</th>
                  <th>Suivi</th>
                  <th>Expiration</th>
                  <th className="num">Stock physique</th>
                  <th className="num">Réservé</th>
                  <th className="num">Disponible à l’autorisation</th>
                </tr>
              </thead>
              <tbody>
                {lignes.map((t) => (
                  <tr key={t.id}>
                    <td>{t.categorie_nom}</td>
                    <td>
                      {peutConsulterReferences && t.gestion_individuelle ? (
                        <button
                          type="button"
                          onClick={() => ouvrirReferences(t)}
                          style={{ background: 'none', border: 'none', color: '#0066cc', cursor: 'pointer', fontWeight: 'bold', padding: 0, textDecoration: 'underline' }}
                          title="Afficher les références actuellement présentes au CAME"
                        >
                          {t.nom_type_article}
                        </button>
                      ) : <strong>{t.nom_type_article}</strong>}
                    </td>
                    <td>{NATURES[t.nature] || t.nature}</td>
                    <td>{t.marque || '—'}</td>
                    <td>{t.gestion_individuelle ? 'Individuel' : 'Par quantité'}</td>
                    <td>
                      {t.date_expiration ? (
                        <Badge
                          ton={
                            t.etat_expiration === 'expire'
                              ? 'rouge'
                              : t.etat_expiration === 'bientot'
                                ? 'jaune'
                                : 'vert'
                          }
                        >
                          {libelleExpiration(t)}
                        </Badge>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="num">{t.quantite_stock}</td>
                    <td className="num">{t.quantite_reservee}</td>
                    <td className="num">
                      {t.stock_disponible_pour_autorisation === 0 ? (
                        <Badge ton="rouge">0</Badge>
                      ) : (
                        <strong>{t.stock_disponible_pour_autorisation}</strong>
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