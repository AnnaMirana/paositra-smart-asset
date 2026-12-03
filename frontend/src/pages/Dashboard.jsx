import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Badge, Card, Empty, ErreurChargement, Loading, PageHeader, StatutBadge } from '../components/ui';
import { ETATS_REPARATION, fmtDate, fmtDateHeure, libelleExpiration, TYPES_MOUVEMENT } from '../lib/format';
import { useLoad } from '../lib/hooks';
import { peutChoisirAutorite, peutAutoriserRole, peutDeciderDsid, peutMaintenir, peutSoumettreRole, peutSortir } from '../lib/roles';

function ListeBons({ bons, vide }) {
  if (bons.length === 0) return <Empty>{vide}</Empty>;
  return (
    <div className="table-wrap">
      <table className="table">
        <tbody>
          {bons.slice(0, 8).map((b) => (
            <tr key={b.id}>
              <td>
                <Link to={`/bons-sortie/${b.id}`}>{b.reference_bs}</Link>
              </td>
              <td>{b.entite_nom}</td>
              <td>{fmtDate(b.date_bs)}</td>
              <td className="num">{b.lignes.length} ligne(s)</td>
              <td>
                <StatutBadge statut={b.statut} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {bons.length > 8 && <small>… et {bons.length - 8} autre(s). Voir « Bons de sortie ».</small>}
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const maintenance = peutMaintenir(user);
  const { data, loading, error, reload } = useLoad(async () => {
    const [bons, types, articles, mouvements, reparations] = await Promise.all([
      api.list('bons-sortie'),
      api.list('types-article'),
      api.list('articles'),
      api.list('mouvements'),
      maintenance ? api.list('reparations') : Promise.resolve([]),
    ]);
    return { bons, types, articles, mouvements, reparations };
  }, []);

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErreurChargement erreur={error} onRetry={reload} />;

  const { bons, types, articles, mouvements, reparations } = data;
  const stockVisible = user.role !== 'demandeur' || user.is_superuser;
  const parStatut = (s) => bons.filter((b) => b.statut === s);
  const sansStock = stockVisible ? types.filter((t) => t.quantite_stock === 0).length : 0;
  const aRenouveler = types.filter(
    (t) => t.date_expiration && t.etat_expiration && t.etat_expiration !== 'ok',
  );
  // Seules les dates propres à un exemplaire sont ajoutées : les dates héritées
  // du type sont déjà couvertes par l'alerte ci-dessus.
  const exemplairesARenouveler = articles.filter(
    (a) => a.date_expiration && a.etat_expiration && a.etat_expiration !== 'ok',
  );
  const reparationsOuvertes = reparations.filter((r) => r.etat !== 'remise_en_stock');

  // Sections « à traiter » : seulement celles qui concernent le rôle de la personne connectée.
  const sections = [];
  const decisionDsidEnCours = parStatut('en_attente_decision_dsid');
  if (peutDeciderDsid(user)) {
    sections.push({
      titre: 'Quantités à décider (DSID)',
      bons: decisionDsidEnCours.filter((b) => b.lignes.some((l) => l.etat_ligne === 'demandee')),
      vide: 'Aucun bon en attente de décision du DSID.',
    });
  }
  if (peutChoisirAutorite(user)) {
    sections.push({
      titre: 'Autorité à désigner (DSID)',
      bons: decisionDsidEnCours.filter(
        (b) => b.lignes.length > 0
          && b.lignes.every((l) => l.etat_ligne !== 'demandee')
          && b.lignes.some((l) => l.etat_ligne === 'autorisee'),
      ),
      vide: 'Aucun bon prêt pour le choix de l’autorité.',
    });
  }
  if (peutAutoriserRole(user)) {
    sections.push({ titre: 'À autoriser (DG / DGA / Directeur DSID)', bons: parStatut('en_attente_autorisation'), vide: 'Aucun bon en attente de votre décision.' });
  }
  if (peutSortir(user)) {
    sections.push({ titre: 'À sortir (CAME)', bons: parStatut('valide'), vide: 'Aucun bon validé en attente de sortie.' });
  }
  if (peutSoumettreRole(user)) {
    sections.push({
      titre: 'Mes brouillons',
      bons: bons.filter((b) => b.statut === 'brouillon' && (user.is_superuser || b.utilisateur === user.id)),
      vide: 'Aucun brouillon.',
    });
  }

  return (
    <>
      <PageHeader titre={`Bonjour ${user.nom_complet}`} sousTitre={user.role_libelle || 'Tableau de bord'} />

      <div className="grille">
        <div className="kpi">
          <div className="valeur">{parStatut('en_attente_autorisation').length}</div>
          <div className="libelle">Bons en attente d’autorisation</div>
        </div>
        <div className="kpi">
          <div className="valeur">{parStatut('en_attente_decision_dsid').length}</div>
          <div className="libelle">Bons en attente de décision du DSID</div>
        </div>
        <div className="kpi">
          <div className="valeur">{parStatut('valide').length}</div>
          <div className="libelle">Bons validés, à sortir</div>
        </div>
        {stockVisible && (
          <div className="kpi">
            <div className="valeur">{sansStock}</div>
            <div className="libelle">Type(s) d’article sans stock</div>
          </div>
        )}
        <div className="kpi">
          <div className="valeur">{aRenouveler.length + exemplairesARenouveler.length}</div>
          <div className="libelle">Licence(s) / abonnement(s) à renouveler</div>
        </div>
      </div>

      {aRenouveler.length > 0 && (
        <Card titre="Alertes de renouvellement">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Type d’article</th>
                  <th>Catégorie</th>
                  <th>Expiration</th>
                </tr>
              </thead>
              <tbody>
                {aRenouveler.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <Link to={stockVisible ? '/stock' : '/mon-stock'}>{t.nom_type_article}</Link>
                    </td>
                    <td>{t.categorie_nom}</td>
                    <td>
                      <Badge ton={t.etat_expiration === 'expire' ? 'rouge' : 'jaune'}>
                        {libelleExpiration(t)}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {exemplairesARenouveler.length > 0 && (
        <Card titre="Licences suivies individuellement">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Exemplaire</th>
                  <th>Type d’article</th>
                  <th>Expiration</th>
                </tr>
              </thead>
              <tbody>
                {exemplairesARenouveler.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <Link to="/articles">{a.ref_article}</Link>
                    </td>
                    <td>{a.type_article_nom}</td>
                    <td>
                      <Badge ton={a.etat_expiration === 'expire' ? 'rouge' : 'jaune'}>
                        {libelleExpiration({
                          date_expiration: a.date_expiration_effective,
                          jours_restants: a.jours_restants,
                        })}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {maintenance && reparationsOuvertes.length > 0 && (
        <Card titre="Réparations à suivre" actions={<Link to="/maintenance">Tout voir</Link>}>
          <div className="table-wrap">
            <table className="table">
              <tbody>
                {reparationsOuvertes.slice(0, 6).map((r) => (
                  <tr key={r.id}>
                    <td>{r.ref_reparation}</td>
                    <td>{r.article_ref} — {r.type_article_nom}</td>
                    <td>{ETATS_REPARATION[r.etat] || r.etat_libelle || r.etat}</td>
                    <td>{fmtDateHeure(r.date_envoi)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {sections.length === 0 && (
        <Card>
          <Empty>Utilise le menu pour consulter les bons de sortie, le stock et les mouvements.</Empty>
        </Card>
      )}
      <div className="deux-colonnes">
        {sections.map((s) => (
          <Card key={s.titre} titre={s.titre}>
            <ListeBons bons={s.bons} vide={s.vide} />
          </Card>
        ))}
      </div>

      <Card titre="Derniers mouvements" actions={<Link to="/mouvements">Tout voir</Link>}>
        {mouvements.length === 0 ? (
          <Empty>Aucun mouvement pour l’instant.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <tbody>
                {mouvements.slice(0, 6).map((m) => (
                  <tr key={m.id}>
                    <td>{fmtDateHeure(m.date_mouvement)}</td>
                    <td>{TYPES_MOUVEMENT[m.type_mouvement] || m.type_mouvement}</td>
                    <td>{m.cible}</td>
                    <td>{m.entite_nom || '—'}</td>
                    <td>{m.utilisateur_nom}</td>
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