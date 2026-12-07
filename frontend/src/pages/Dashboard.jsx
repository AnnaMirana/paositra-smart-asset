import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import { Badge, Card, Empty, ErreurChargement, Loading, PageHeader, StatutBadge } from '../components/ui';
import { ETATS_REPARATION, fmtDate, fmtDateHeure, libelleExpiration, TYPES_MOUVEMENT } from '../lib/format';
import { useLoad } from '../lib/hooks';
import { peutChoisirAutorite, peutAutoriserRole, peutDeciderDsid, peutMaintenir, peutSoumettreRole, peutSortir } from '../lib/roles';
import { reparationsHorsServiceAConfirmer } from '../lib/maintenance';

function ListeBons({ bons, vide }) {
  if (bons.length === 0) return <Empty>{vide}</Empty>;
  return (
    <div className="table-wrap">
      <table className="table">
        <tbody>
          {bons.slice(0, 8).map((b) => (
            <tr key={b.id}>
              <td><Link to={`/bons-sortie/${b.id}`}>{b.reference_bs}</Link></td>
              <td>{b.entite_nom}</td>
              <td>{fmtDate(b.date_bs)}</td>
              <td className="num">{b.lignes?.length || 0} ligne(s)</td>
              <td><StatutBadge statut={b.statut} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {bons.length > 8 && <small>… et {bons.length - 8} autre(s). Voir « Bons de sortie ».</small>}
    </div>
  );
}

function ListeReparations({ dossiers, vide }) {
  if (dossiers.length === 0) return <Empty>{vide}</Empty>;
  return (
    <div className="table-wrap">
      <table className="table">
        <tbody>
          {dossiers.slice(0, 8).map((r) => (
            <tr key={r.id}>
              <td>{r.article_ref} — {r.type_article_nom}</td>
              <td>{ETATS_REPARATION[r.etat] || r.etat_libelle || r.etat}</td>
              <td>{fmtDateHeure(r.date_envoi)}</td>
              {r.analyse?.niveau && (
                <td>
                  <Badge ton={r.analyse.niveau === 'critique' ? 'rouge' : 'jaune'}>
                    {r.analyse.niveau === 'critique' ? 'Récidive critique' : 'Récidive — vigilance'}
                  </Badge>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {dossiers.length > 8 && <small>… et {dossiers.length - 8} autre(s).</small>}
    </div>
  );
}

function ListeEntrees({ entrees }) {
  if (entrees.length === 0) return <Empty>Aucune entrée à réceptionner.</Empty>;
  return (
    <div className="table-wrap">
      <table className="table">
        <tbody>
          {entrees.slice(0, 8).map((e) => (
            <tr key={e.id}>
              <td><Link to="/entrees">{e.ref_entree}</Link></td>
              <td>{e.fournisseur_nom || '—'}</td>
              <td>{fmtDate(e.date_entree)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {entrees.length > 8 && <small>… et {entrees.length - 8} autre(s).</small>}
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const role = user.role;
  const estAdmin = role === 'admin' || user.is_superuser;
  const demandeur = role === 'demandeur' && !estAdmin;
  const came = role === 'agent_came' && !estAdmin;
  const maintenance = peutMaintenir(user);
  const { data, loading, error, reload } = useLoad(async () => {
    const [bons, types, articles, mouvements, entrees, reparations] = await Promise.all([
      api.list('bons-sortie'),
      api.list('types-article'),
      api.list('articles'),
      api.list('mouvements'),
      came ? api.list('entrees') : Promise.resolve([]),
      estAdmin || maintenance || came || demandeur ? api.list('reparations') : Promise.resolve([]),
    ]);
    return { bons, types, articles, mouvements, entrees, reparations };
  }, []);

  if (loading && !data) return <Loading />;
  if (error && !data) return <ErreurChargement erreur={error} onRetry={reload} />;

  const { bons, types, articles, mouvements, entrees, reparations } = data;
  const stockVisible = role !== 'demandeur' || estAdmin;
  const parStatut = (s) => bons.filter((b) => b.statut === s);
  const bonsUtilisateur = bons.filter((b) => estAdmin || b.utilisateur === user.id);
  const brouillonsUtilisateur = bonsUtilisateur.filter((b) => b.statut === 'brouillon');
  const bonsEnCoursUtilisateur = bonsUtilisateur.filter(
    (b) => !['brouillon', 'refuse', 'sorti', 'cloture'].includes(b.statut),
  );
  const sansStock = stockVisible ? types.filter((t) => t.quantite_stock === 0).length : 0;
  const aRenouveler = types.filter(
    (t) => t.date_expiration && t.etat_expiration && t.etat_expiration !== 'ok',
  );
  const exemplairesARenouveler = articles.filter(
    (a) => a.date_expiration && a.etat_expiration && a.etat_expiration !== 'ok',
  );
  const reparationsOuvertes = reparations.filter((r) => ['en_cours', 'terminee'].includes(r.etat));
  const reparationsADiagnostiquer = reparations.filter(
    (r) => r.etat === 'en_cours' && r.diagnostic_confirme === 'en_attente',
  );
  const alertesRecidive = reparations.filter(
    (r) => r.etat === 'en_cours' && ['vigilance', 'critique'].includes(r.analyse?.niveau),
  );
  const entreesAReceptionner = entrees.filter((e) => e.statut === 'en_attente_reception');
  const reparationsARetourner = reparations.filter((r) => r.etat === 'terminee');
  const horsServiceAConfirmer = reparationsHorsServiceAConfirmer(reparations, articles);
  const horsServiceADecider = reparations.filter(
    (r) => r.decision === 'hors_service' && r.decision_partagee && !r.decision_admin_statut,
  );
  const typesSansStock = types.filter((t) => t.quantite_stock === 0);

  const kpis = demandeur
    ? [
      { valeur: brouillonsUtilisateur.length, libelle: 'Mes brouillons' },
      { valeur: bonsEnCoursUtilisateur.length, libelle: 'Mes bons en cours' },
      { valeur: reparationsOuvertes.length, libelle: 'Mes articles en réparation' },
    ]
    : role === 'agent_dsid'
      ? [{ valeur: parStatut('en_attente_decision_dsid').length, libelle: 'Bons en attente de votre décision' }]
      : peutAutoriserRole(user)
        ? [{ valeur: parStatut('en_attente_autorisation').length, libelle: 'Bons en attente de votre autorisation' }]
        : came
          ? [
            { valeur: parStatut('valide').length, libelle: 'Bons à sortir' },
            { valeur: entreesAReceptionner.length, libelle: 'Entrées à réceptionner' },
            { valeur: reparationsARetourner.length, libelle: 'Retours de réparation' },
            { valeur: horsServiceAConfirmer.length, libelle: 'Mises hors service à confirmer' },
            { valeur: typesSansStock.length, libelle: 'Types sans stock' },
          ]
          : maintenance
            ? [
              { valeur: reparationsADiagnostiquer.length, libelle: 'Réparations à diagnostiquer' },
              { valeur: reparationsOuvertes.length, libelle: 'Réparations à suivre' },
              { valeur: alertesRecidive.length, libelle: 'Alertes de récidive' },
            ]
            : estAdmin
              ? [
                { valeur: bons.length, libelle: 'Bons de sortie' },
                { valeur: types.length, libelle: 'Types d’articles' },
                { valeur: sansStock, libelle: 'Types sans stock' },
                { valeur: aRenouveler.length + exemplairesARenouveler.length, libelle: 'Licences à renouveler' },
                { valeur: horsServiceADecider.length, libelle: 'Mises hors service à décider' },
              ]
              : [
                { valeur: parStatut('en_attente_autorisation').length, libelle: 'Bons en attente d’autorisation' },
                { valeur: parStatut('en_attente_decision_dsid').length, libelle: 'Bons en attente de décision du DSID' },
                { valeur: parStatut('valide').length, libelle: 'Bons validés, à sortir' },
              ];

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
    sections.push({
      titre: 'À autoriser',
      bons: parStatut('en_attente_autorisation'),
      vide: 'Aucun bon en attente de votre décision.',
    });
  }
  if (peutSortir(user)) {
    sections.push({
      titre: 'À sortir (CAME)',
      bons: parStatut('valide'),
      vide: 'Aucun bon validé en attente de sortie.',
    });
  }
  if (peutSoumettreRole(user)) {
    sections.push({
      titre: 'Mes brouillons',
      bons: brouillonsUtilisateur,
      vide: 'Aucun brouillon.',
    });
  }

  return (
    <>
      <PageHeader titre={`Bonjour ${user.nom_complet}`} sousTitre={user.role_libelle || 'Tableau de bord'} />

      <div className="grille">
        {kpis.map((kpi) => (
          <div className="kpi" key={kpi.libelle}>
            <div className="valeur">{kpi.valeur}</div>
            <div className="libelle">{kpi.libelle}</div>
          </div>
        ))}
      </div>

      {demandeur && (
        <div className="deux-colonnes">
          <Card titre="Mes bons en cours">
            <ListeBons
              bons={bonsEnCoursUtilisateur}
              vide="Aucun bon de sortie en cours."
            />
          </Card>
          <Card titre="Mes articles en réparation" actions={<Link to="/maintenance">Voir le suivi</Link>}>
            <ListeReparations dossiers={reparationsOuvertes} vide="Aucun article de votre entité en réparation." />
          </Card>
        </div>
      )}

      {came && (
        <div className="deux-colonnes">
          <Card titre="Entrées à réceptionner" actions={<Link to="/entrees">Toutes les entrées</Link>}>
            <ListeEntrees entrees={entreesAReceptionner} />
          </Card>
          <Card titre="Retours de réparation" actions={<Link to="/maintenance">Suivi des réparations</Link>}>
            <ListeReparations dossiers={reparationsARetourner} vide="Aucun retour de réparation à traiter." />
          </Card>
          <Card titre="Mises hors service à confirmer" actions={<Link to="/maintenance">Ouvrir la maintenance</Link>}>
            <ListeReparations dossiers={horsServiceAConfirmer} vide="Aucune mise hors service à confirmer." />
          </Card>
          <Card titre="Types sans stock" actions={<Link to="/stock">Consulter le stock</Link>}>
            {typesSansStock.length === 0 ? <Empty>Aucun type d’article sans stock.</Empty> : (
              <ul>{typesSansStock.slice(0, 8).map((t) => <li key={t.id}>{t.nom_type_article}</li>)}</ul>
            )}
          </Card>
        </div>
      )}

      {maintenance && (
        <div className="deux-colonnes">
          <Card titre="Réparations à diagnostiquer" actions={<Link to="/maintenance">Ouvrir la maintenance</Link>}>
            <ListeReparations dossiers={reparationsADiagnostiquer} vide="Aucune réparation en attente de diagnostic." />
          </Card>
          <Card titre="Réparations à suivre" actions={<Link to="/maintenance">Tout voir</Link>}>
            <ListeReparations dossiers={reparationsOuvertes} vide="Aucune réparation en cours de suivi." />
          </Card>
          <Card titre="Alertes de récidive" actions={<Link to="/maintenance">Voir les diagnostics</Link>}>
            <ListeReparations dossiers={alertesRecidive} vide="Aucune alerte de récidive active." />
          </Card>
        </div>
      )}

      {estAdmin && (
        <div className="deux-colonnes">
          <Card titre="Mises hors service à décider" actions={<Link to="/maintenance">Ouvrir la maintenance</Link>}>
            <ListeReparations dossiers={horsServiceADecider} vide="Aucune mise hors service en attente de décision." />
          </Card>
        </div>
      )}

      {aRenouveler.length > 0 && (
        <Card titre="Alertes de renouvellement">
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Type d’article</th><th>Catégorie</th><th>Expiration</th></tr></thead>
              <tbody>
                {aRenouveler.map((t) => (
                  <tr key={t.id}>
                    <td><Link to={stockVisible ? '/stock' : '/mon-stock'}>{t.nom_type_article}</Link></td>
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
              <thead><tr><th>Exemplaire</th><th>Type d’article</th><th>Expiration</th></tr></thead>
              <tbody>
                {exemplairesARenouveler.map((a) => (
                  <tr key={a.id}>
                    <td><Link to="/articles">{a.ref_article}</Link></td>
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

      {sections.length === 0 && !demandeur && !came && !maintenance && !estAdmin && (
        <Card><Empty>Utilise le menu pour consulter les bons de sortie, le stock et les mouvements.</Empty></Card>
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
