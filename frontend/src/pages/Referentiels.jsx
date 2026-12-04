import { useEffect, useState } from 'react';
import { api } from '../api';
import { useAuth } from '../auth/AuthContext';
import {
  Alert,
  Badge,
  Card,
  Empty,
  ErreurChargement,
  Field,
  Loading,
  PageHeader,
} from '../components/ui';
import { libelleExpiration, NATURES, TYPES_SOLUTION } from '../lib/format';

const ONGLET = [
  'entites',
  'categories',
  'types',
  'fournisseurs',
  'pannes',
];

const LIBELLES = {
  entites: 'Entités',
  categories: 'Catégories',
  types: 'Types d’articles',
  fournisseurs: 'Fournisseurs',
  pannes: 'Pannes & solutions',
};

const RESSOURCES = {
  entites: 'entites',
  categories: 'categories',
  types: 'types-article',
  fournisseurs: 'fournisseurs',
  pannes: 'problemes',
};

const FORMULAIRES = {
  entites: {
    nom_entite: '',
    sigle_entite: '',
    type_entite: 'direction',
  },
  categories: {
    nom_categorie: '',
  },
  types: {
    nom_type_article: '',
    categorie: '',
    marque: '',
    caracteristique: '',
    gestion_individuelle: false,
    nature: 'materiel',
    date_expiration: '',
    jours_alerte: 30,
    seuil_recidive: 3,
    fenetre_recidive_jours: 365,
  },
  fournisseurs: {
    nom_fournisseur: '',
    informations: '',
  },
};

export default function Referentiels() {
  const { user } = useAuth();

  const [onglet, setOnglet] = useState('entites');

  const [donnees, setDonnees] = useState({
    entites: [],
    categories: [],
    types: [],
    fournisseurs: [],
    problemes: [],
  });

  const [loading, setLoading] = useState(true);
  const [erreur, setErreur] = useState('');
  const [message, setMessage] = useState('');

  const [form, setForm] = useState({ ...FORMULAIRES.entites });
  const [elementModifie, setElementModifie] = useState(null);

  // Onglet « Pannes & solutions » : deux formulaires distincts.
  const [modePannes, setModePannes] = useState(null); // 'panne' | 'solution'
  const [panneEdition, setPanneEdition] = useState(null);
  const [solutionEdition, setSolutionEdition] = useState(null);
  const [formPanne, setFormPanne] = useState({
    type_article: '', libelle: '', ordre: 0, actif: true,
  });
  const [formSolution, setFormSolution] = useState({
    probleme: '', libelle: '', type_action: 'conseil', ordre: 0, actif: true,
  });

  const estAdmin = Boolean(
    user && (user.role === 'admin' || user.is_superuser)
  );
  const peutGererCatalogue = estAdmin || Boolean(user && user.role === 'agent_maintenance');

  async function charger() {
    setLoading(true);
    setErreur('');

    try {
      const [entites, categories, types, fournisseurs, problemes] =
        await Promise.all([
          api.list('entites'),
          api.list('categories'),
          api.list('types-article'),
          api.list('fournisseurs'),
          api.list('problemes'),
        ]);

      setDonnees({
        entites,
        categories,
        types,
        fournisseurs,
        problemes,
      });
    } catch (e) {
      setErreur(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    charger();
  }, []);

  function changer(cle, valeur) {
    setForm((ancien) => ({
      ...ancien,
      [cle]: valeur,
    }));
  }

  function changerOnglet(nouvelOnglet) {
    setOnglet(nouvelOnglet);
    setForm({ ...FORMULAIRES[nouvelOnglet] });
    setElementModifie(null);
    setModePannes(null);
    setPanneEdition(null);
    setSolutionEdition(null);
    setErreur('');
    setMessage('');
  }

  // ----- Pannes & solutions -----

  function changerPanne(cle, valeur) {
    setFormPanne((ancien) => ({ ...ancien, [cle]: valeur }));
  }

  function changerSolution(cle, valeur) {
    setFormSolution((ancien) => ({ ...ancien, [cle]: valeur }));
  }

  function nouvellePanne() {
    setModePannes('panne');
    setPanneEdition(null);
    setFormPanne({
      type_article: donnees.types[0]?.id || '',
      libelle: '',
      ordre: 0,
      actif: true,
    });
    setErreur('');
    setMessage('');
  }

  function modifierPanne(panne) {
    setModePannes('panne');
    setPanneEdition(panne.id);
    setFormPanne({
      type_article: panne.type_article,
      libelle: panne.libelle || '',
      ordre: panne.ordre ?? 0,
      actif: Boolean(panne.actif),
    });
    setErreur('');
    setMessage('');
  }

  function nouvelleSolution(panne) {
    setModePannes('solution');
    setSolutionEdition(null);
    setFormSolution({
      probleme: panne.id,
      libelle: '',
      type_action: 'conseil',
      ordre: 0,
      actif: true,
    });
    setErreur('');
    setMessage('');
  }

  function modifierSolution(solution) {
    setModePannes('solution');
    setSolutionEdition(solution.id);
    setFormSolution({
      probleme: solution.probleme,
      libelle: solution.libelle || '',
      type_action: solution.type_action || 'conseil',
      ordre: solution.ordre ?? 0,
      actif: Boolean(solution.actif),
    });
    setErreur('');
    setMessage('');
  }

  async function enregistrerPanne(e) {
    e.preventDefault();
    setErreur('');
    setMessage('');
    if (!formPanne.libelle.trim() || !formPanne.type_article) {
      setErreur('Choisis le type d’article et saisis le libellé de la panne.');
      return;
    }
    const donneesPanne = {
      type_article: Number(formPanne.type_article),
      libelle: formPanne.libelle.trim(),
      ordre: Number(formPanne.ordre) || 0,
      actif: Boolean(formPanne.actif),
    };
    try {
      if (panneEdition !== null) {
        await api.update('problemes', panneEdition, donneesPanne);
        setMessage('Panne modifiée.');
      } else {
        await api.create('problemes', donneesPanne);
        setMessage('Panne ajoutée au catalogue.');
      }
      setModePannes(null);
      setPanneEdition(null);
      await charger();
    } catch (err) {
      setErreur(err.message);
    }
  }

  async function enregistrerSolution(e) {
    e.preventDefault();
    setErreur('');
    setMessage('');
    if (!formSolution.libelle.trim() || !formSolution.probleme) {
      setErreur('Choisis la panne et saisis le libellé de la solution.');
      return;
    }
    const donneesSolution = {
      probleme: Number(formSolution.probleme),
      libelle: formSolution.libelle.trim(),
      type_action: formSolution.type_action,
      ordre: Number(formSolution.ordre) || 0,
      actif: Boolean(formSolution.actif),
    };
    try {
      if (solutionEdition !== null) {
        await api.update('solutions', solutionEdition, donneesSolution);
        setMessage('Solution modifiée.');
      } else {
        await api.create('solutions', donneesSolution);
        setMessage('Solution ajoutée.');
      }
      setModePannes(null);
      setSolutionEdition(null);
      await charger();
    } catch (err) {
      setErreur(err.message);
    }
  }

  function preparerModification(element) {
    setElementModifie(element.id);

    if (onglet === 'entites') {
      setForm({
        nom_entite: element.nom_entite || '',
        sigle_entite: element.sigle_entite || '',
        type_entite: element.type_entite || 'direction',
      });
    }

    if (onglet === 'categories') {
      setForm({
        nom_categorie: element.nom_categorie || '',
      });
    }

    if (onglet === 'types') {
      setForm({
        nom_type_article: element.nom_type_article || '',
        categorie: element.categorie || '',
        marque: element.marque || '',
        caracteristique: element.caracteristique || '',
        gestion_individuelle: Boolean(element.gestion_individuelle),
        nature: element.nature || 'materiel',
        date_expiration: element.date_expiration || '',
        jours_alerte: element.jours_alerte ?? 30,
        seuil_recidive: element.seuil_recidive ?? 3,
        fenetre_recidive_jours: element.fenetre_recidive_jours ?? 365,
      });
    }

    if (onglet === 'fournisseurs') {
      setForm({
        nom_fournisseur: element.nom_fournisseur || '',
        informations: element.informations || '',
      });
    }

    setErreur('');
    setMessage('');
  }

  function annulerModification() {
    setElementModifie(null);
    setForm({ ...FORMULAIRES[onglet] });
    setErreur('');
    setMessage('');
  }

  function construireDonnees() {
    if (onglet === 'entites') {
      return {
        nom_entite: form.nom_entite.trim(),
        sigle_entite: form.sigle_entite.trim(),
        type_entite: form.type_entite,
      };
    }

    if (onglet === 'categories') {
      return {
        nom_categorie: form.nom_categorie.trim(),
      };
    }

    if (onglet === 'types') {
      return {
        nom_type_article: form.nom_type_article.trim(),
        categorie: Number(form.categorie),
        marque: form.marque.trim(),
        caracteristique: form.caracteristique.trim(),
        gestion_individuelle: Boolean(form.gestion_individuelle),
        nature: form.nature,
        date_expiration: form.date_expiration || null,
        jours_alerte: Number(form.jours_alerte) || 30,
        seuil_recidive: Number(form.seuil_recidive) || 3,
        fenetre_recidive_jours: Number(form.fenetre_recidive_jours) || 365,
      };
    }

    return {
      nom_fournisseur: form.nom_fournisseur.trim(),
      informations: form.informations.trim(),
    };
  }

  async function enregistrer(e) {
    e.preventDefault();

    setErreur('');
    setMessage('');

    try {
      const ressource = RESSOURCES[onglet];
      const donneesFormulaire = construireDonnees();

      if (elementModifie !== null) {
        await api.update(
          ressource,
          elementModifie,
          donneesFormulaire
        );

        setMessage('Modification enregistrée.');
      } else {
        await api.create(
          ressource,
          donneesFormulaire
        );

        setMessage('Enregistrement effectué.');
      }

      setElementModifie(null);
      setForm({ ...FORMULAIRES[onglet] });

      await charger();
    } catch (err) {
      setErreur(err.message);
    }
  }

  function exporter(format) {
    api.exporter(RESSOURCES[onglet], format);
  }

  if (loading) {
    return <Loading />;
  }

  if (
    erreur &&
    !Object.values(donnees).some((liste) => liste.length > 0)
  ) {
    return (
      <ErreurChargement
        erreur={erreur}
        onRetry={charger}
      />
    );
  }

  return (
    <>
      <PageHeader
        titre="Référentiels"
        sousTitre="Gestion des entités, catégories, types d’articles, fournisseurs et du catalogue des pannes de maintenance."
      >
        <button
          type="button"
          className="btn"
          onClick={() => exporter('excel')}
        >
          Excel
        </button>

        <button
          type="button"
          className="btn"
          onClick={() => exporter('pdf')}
        >
          PDF
        </button>
      </PageHeader>

      <div className="onglets">
        {ONGLET.map((nom) => (
          <button
            key={nom}
            type="button"
            className={`onglet ${onglet === nom ? 'actif' : ''}`}
            onClick={() => changerOnglet(nom)}
          >
            {LIBELLES[nom]}
          </button>
        ))}
      </div>

      {erreur && (
        <Alert type="erreur">
          {erreur}
        </Alert>
      )}

      {message && (
        <Alert type="ok">
          {message}
        </Alert>
      )}

      {estAdmin && (
        <Card
          titre={
            elementModifie !== null
              ? `Modifier : ${LIBELLES[onglet]}`
              : `Ajouter : ${LIBELLES[onglet]}`
          }
        >
          <form onSubmit={enregistrer}>
            {onglet === 'entites' && (
              <div className="form-grille">
                <Field label="Nom de l’entité">
                  <input
                    required
                    value={form.nom_entite}
                    onChange={(e) =>
                      changer('nom_entite', e.target.value)
                    }
                  />
                </Field>

                <Field label="Sigle du service (obligatoire)">
                  <input
                    required
                    value={form.sigle_entite}
                    onChange={(e) =>
                      changer('sigle_entite', e.target.value)
                    }
                  />
                </Field>

                <Field label="Type d’entité">
                  <select
                    value={form.type_entite}
                    onChange={(e) =>
                      changer('type_entite', e.target.value)
                    }
                  >
                    <option value="direction">Direction</option>
                    <option value="agence">Agence</option>
                    <option value="depot">Dépôt</option>
                  </select>
                </Field>
              </div>
            )}

            {onglet === 'categories' && (
              <Field label="Nom de la catégorie">
                <input
                  required
                  value={form.nom_categorie}
                  onChange={(e) =>
                    changer('nom_categorie', e.target.value)
                  }
                />
              </Field>
            )}

            {onglet === 'types' && (
              <div className="form-grille">
                <Field label="Nom du type d’article">
                  <input
                    required
                    value={form.nom_type_article}
                    onChange={(e) =>
                      changer('nom_type_article', e.target.value)
                    }
                  />
                </Field>

                <Field label="Catégorie">
                  <select
                    required
                    value={form.categorie}
                    onChange={(e) =>
                      changer('categorie', e.target.value)
                    }
                  >
                    <option value="">— Choisir une catégorie —</option>

                    {donnees.categories.map((categorie) => (
                      <option
                        key={categorie.id}
                        value={categorie.id}
                      >
                        {categorie.nom_categorie}
                      </option>
                    ))}
                  </select>
                </Field>

                <Field label="Nature">
                  <select
                    value={form.nature}
                    onChange={(e) =>
                      changer('nature', e.target.value)
                    }
                  >
                    {Object.entries(NATURES).map(([valeur, libelle]) => (
                      <option key={valeur} value={valeur}>
                        {libelle}
                      </option>
                    ))}
                  </select>
                </Field>

                <Field label="Date d’expiration (facultatif)">
                  <input
                    type="date"
                    value={form.date_expiration}
                    onChange={(e) =>
                      changer('date_expiration', e.target.value)
                    }
                  />
                </Field>

                <Field label="Jours d’alerte avant expiration">
                  <input
                    type="number"
                    min="1"
                    max="365"
                    value={form.jours_alerte}
                    onChange={(e) =>
                      changer('jours_alerte', e.target.value)
                    }
                  />
                </Field>

                <Field label="Seuil de récidive (occurrences)">
                  <input
                    type="number"
                    min="1"
                    value={form.seuil_recidive}
                    onChange={(e) =>
                      changer('seuil_recidive', e.target.value)
                    }
                  />
                </Field>

                <Field label="Fenêtre de récidive (jours)">
                  <input
                    type="number"
                    min="1"
                    value={form.fenetre_recidive_jours}
                    onChange={(e) =>
                      changer('fenetre_recidive_jours', e.target.value)
                    }
                  />
                </Field>

                <Field label="Marque">
                  <input
                    value={form.marque}
                    onChange={(e) =>
                      changer('marque', e.target.value)
                    }
                  />
                </Field>

                <Field label="Caractéristiques">
                  <textarea
                    value={form.caracteristique}
                    onChange={(e) =>
                      changer('caracteristique', e.target.value)
                    }
                  />
                </Field>

                <label>
                  <input
                    type="checkbox"
                    checked={form.gestion_individuelle}
                    onChange={(e) =>
                      changer(
                        'gestion_individuelle',
                        e.target.checked
                      )
                    }
                  />
                  Gestion individuelle (un article par exemplaire)
                </label>
              </div>
            )}

            {onglet === 'fournisseurs' && (
              <div className="form-grille">
                <Field label="Nom du fournisseur">
                  <input
                    required
                    value={form.nom_fournisseur}
                    onChange={(e) =>
                      changer('nom_fournisseur', e.target.value)
                    }
                  />
                </Field>

                <Field label="Informations">
                  <textarea
                    value={form.informations}
                    onChange={(e) =>
                      changer('informations', e.target.value)
                    }
                  />
                </Field>
              </div>
            )}

            <div className="form-actions">
              <button
                type="submit"
                className="btn btn-primary"
              >
                {elementModifie !== null
                  ? 'Enregistrer les modifications'
                  : 'Ajouter'}
              </button>

              {elementModifie !== null && (
                <button
                  type="button"
                  className="btn"
                  onClick={annulerModification}
                >
                  Annuler
                </button>
              )}
            </div>
          </form>
        </Card>
      )}

      {onglet === 'pannes' && peutGererCatalogue && (
        <Card titre="Catalogue des pannes">
          {modePannes === null && (
            <div className="form-actions" style={{ marginTop: 0 }}>
              <button type="button" className="btn btn-primary" onClick={nouvellePanne}>
                Ajouter une panne
              </button>
            </div>
          )}

          {modePannes === 'panne' && (
            <form onSubmit={enregistrerPanne}>
              <div className="form-grille">
                <Field label="Type d’article">
                  <select
                    required
                    value={formPanne.type_article}
                    onChange={(e) => changerPanne('type_article', e.target.value)}
                  >
                    <option value="">— Choisir un type —</option>
                    {donnees.types.map((type) => (
                      <option key={type.id} value={type.id}>
                        {type.nom_type_article}
                      </option>
                    ))}
                  </select>
                </Field>

                <Field label="Libellé de la panne">
                  <input
                    required
                    value={formPanne.libelle}
                    onChange={(e) => changerPanne('libelle', e.target.value)}
                    placeholder="Ex. : batterie ne tient plus la charge"
                  />
                </Field>

                <Field label="Ordre d’affichage">
                  <input
                    type="number"
                    min="0"
                    value={formPanne.ordre}
                    onChange={(e) => changerPanne('ordre', e.target.value)}
                  />
                </Field>
              </div>

              <label className="case" style={{ marginTop: '12px' }}>
                <input
                  type="checkbox"
                  checked={formPanne.actif}
                  onChange={(e) => changerPanne('actif', e.target.checked)}
                />
                Panne active
              </label>

              <div className="form-actions">
                <button type="submit" className="btn btn-primary">
                  {panneEdition !== null ? 'Enregistrer les modifications' : 'Ajouter'}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => { setModePannes(null); setPanneEdition(null); }}
                >
                  Annuler
                </button>
              </div>
            </form>
          )}

          {modePannes === 'solution' && (
            <form onSubmit={enregistrerSolution}>
              <div className="form-grille">
                <Field label="Panne concernée">
                  <select
                    required
                    value={formSolution.probleme}
                    onChange={(e) => changerSolution('probleme', e.target.value)}
                  >
                    <option value="">— Choisir une panne —</option>
                    {donnees.problemes.map((panne) => (
                      <option key={panne.id} value={panne.id}>
                        {panne.type_article_nom} — {panne.libelle}
                      </option>
                    ))}
                  </select>
                </Field>

                <Field label="Libellé de la solution">
                  <input
                    required
                    value={formSolution.libelle}
                    onChange={(e) => changerSolution('libelle', e.target.value)}
                    placeholder="Ex. : remplacer la batterie"
                  />
                </Field>

                <Field label="Type d’action">
                  <select
                    value={formSolution.type_action}
                    onChange={(e) => changerSolution('type_action', e.target.value)}
                  >
                    {Object.entries(TYPES_SOLUTION).map(([valeur, libelle]) => (
                      <option key={valeur} value={valeur}>{libelle}</option>
                    ))}
                  </select>
                </Field>

                <Field label="Ordre d’affichage">
                  <input
                    type="number"
                    min="0"
                    value={formSolution.ordre}
                    onChange={(e) => changerSolution('ordre', e.target.value)}
                  />
                </Field>
              </div>

              <label className="case" style={{ marginTop: '12px' }}>
                <input
                  type="checkbox"
                  checked={formSolution.actif}
                  onChange={(e) => changerSolution('actif', e.target.checked)}
                />
                Solution active
              </label>

              <div className="form-actions">
                <button type="submit" className="btn btn-primary">
                  {solutionEdition !== null ? 'Enregistrer les modifications' : 'Ajouter'}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => { setModePannes(null); setSolutionEdition(null); }}
                >
                  Annuler
                </button>
              </div>
            </form>
          )}
        </Card>
      )}

      <Card titre={`Liste des ${LIBELLES[onglet].toLowerCase()}`}>
        {onglet === 'entites' && (
          donnees.entites.length > 0 ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Nom</th>
                    <th>Sigle</th>
                    <th>Type</th>
                    {estAdmin && <th>Actions</th>}
                  </tr>
                </thead>

                <tbody>
                  {donnees.entites.map((entite) => (
                    <tr key={entite.id}>
                      <td>{entite.nom_entite}</td>
                      <td>{entite.sigle_entite || '—'}</td>
                      <td>{entite.type_entite}</td>

                      {estAdmin && (
                        <td>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() =>
                              preparerModification(entite)
                            }
                          >
                            Modifier
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>Aucune entité.</Empty>
          )
        )}

        {onglet === 'categories' && (
          donnees.categories.length > 0 ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Catégorie</th>
                    {estAdmin && <th>Actions</th>}
                  </tr>
                </thead>

                <tbody>
                  {donnees.categories.map((categorie) => (
                    <tr key={categorie.id}>
                      <td>{categorie.nom_categorie}</td>

                      {estAdmin && (
                        <td>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() =>
                              preparerModification(categorie)
                            }
                          >
                            Modifier
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>Aucune catégorie.</Empty>
          )
        )}

        {onglet === 'types' && (
          donnees.types.length > 0 ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Type</th>
                    <th>Catégorie</th>
                    <th>Nature</th>
                    <th>Marque</th>
                    <th>Stock</th>
                    <th>Gestion</th>
                    <th>Expiration</th>
                    {estAdmin && <th>Actions</th>}
                  </tr>
                </thead>

                <tbody>
                  {donnees.types.map((type) => (
                    <tr key={type.id}>
                      <td>{type.nom_type_article}</td>
                      <td>{type.categorie_nom}</td>
                      <td>{NATURES[type.nature] || type.nature}</td>
                      <td>{type.marque || '—'}</td>
                      <td>{type.quantite_stock}</td>
                      <td>
                        {type.gestion_individuelle
                          ? 'Individuelle'
                          : 'Quantité'}
                      </td>
                      <td>
                        {type.date_expiration ? (
                          <Badge
                            ton={
                              type.etat_expiration === 'expire'
                                ? 'rouge'
                                : type.etat_expiration === 'bientot'
                                  ? 'jaune'
                                  : 'vert'
                            }
                          >
                            {libelleExpiration(type)}
                          </Badge>
                        ) : (
                          '—'
                        )}
                      </td>

                      {estAdmin && (
                        <td>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() =>
                              preparerModification(type)
                            }
                          >
                            Modifier
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>Aucun type d’article.</Empty>
          )
        )}

        {onglet === 'fournisseurs' && (
          donnees.fournisseurs.length > 0 ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Fournisseur</th>
                    <th>Informations</th>
                    {estAdmin && <th>Actions</th>}
                  </tr>
                </thead>

                <tbody>
                  {donnees.fournisseurs.map((fournisseur) => (
                    <tr key={fournisseur.id}>
                      <td>{fournisseur.nom_fournisseur}</td>
                      <td>{fournisseur.informations || '—'}</td>

                      {estAdmin && (
                        <td>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() =>
                              preparerModification(fournisseur)
                            }
                          >
                            Modifier
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>Aucun fournisseur.</Empty>
          )
        )}

        {onglet === 'pannes' && (
          donnees.problemes.length > 0 ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Type d’article</th>
                    <th>Panne</th>
                    <th>Solutions proposées</th>
                    <th>État</th>
                    {peutGererCatalogue && <th>Actions</th>}
                  </tr>
                </thead>

                <tbody>
                  {donnees.problemes.map((panne) => (
                    <tr key={panne.id}>
                      <td>{panne.type_article_nom}</td>
                      <td>
                        <strong>{panne.libelle}</strong>
                        <div><small>Ordre : {panne.ordre}</small></div>
                      </td>
                      <td>
                        {panne.solutions?.length ? (
                          <ul className="liste-solutions">
                            {panne.solutions.map((solution) => (
                              <li key={solution.id}>
                                {solution.libelle}{' '}
                                <small>
                                  ({TYPES_SOLUTION[solution.type_action] || solution.type_action_libelle})
                                </small>{' '}
                                {!solution.actif && <Badge ton="gris">Inactive</Badge>}
                                {peutGererCatalogue && (
                                  <button
                                    type="button"
                                    className="btn btn-sm"
                                    style={{ marginLeft: '0.4rem' }}
                                    onClick={() => modifierSolution(solution)}
                                  >
                                    Modifier
                                  </button>
                                )}
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <small>Aucune solution.</small>
                        )}
                      </td>
                      <td>
                        <Badge ton={panne.actif ? 'vert' : 'gris'}>
                          {panne.actif ? 'Active' : 'Inactive'}
                        </Badge>
                      </td>

                      {peutGererCatalogue && (
                        <td>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() => modifierPanne(panne)}
                          >
                            Modifier
                          </button>
                          <button
                            type="button"
                            className="btn btn-sm"
                            style={{ marginLeft: '0.35rem' }}
                            onClick={() => nouvelleSolution(panne)}
                          >
                            + Solution
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>Aucune panne référencée.</Empty>
          )
        )}
      </Card>
    </>
  );
}