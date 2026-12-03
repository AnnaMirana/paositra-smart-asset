# Le frontend React : de l'écran à l'API

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Suivre le chemin d'une action dans le code React : le point d'entrée, le routage, la communication avec l'API, l'état partagé de la session, les petits utilitaires, puis deux écrans complets (bons de sortie et entrées) lus bloc par bloc. À la fin, vous saurez où intervenir pour modifier un écran.</p></div>
:::

## Le trajet d'un clic

::: raw
<div class="diagram">
<div class="diagram-title">Schéma 10.1 — Le trajet d'une action, du clic à l'écran</div>
<div class="diagram-flow">
<div class="diagram-node">Clic dans <strong>BonsSortie.jsx</strong><br><small>ex. « Soumettre »</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">appel <strong>api.soumettre(id)</strong><br><small>src/api/index.js</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node"><strong>requete()</strong><br><small>fetch + CSRF<br>src/api/client.js</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Proxy Vite<br><small>/api → :8000</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Vue DRF<br><small>BonSortieViewSet</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Service<br><small>soumettre_bon_sortie</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">PostgreSQL<br><small>UPDATE statut</small></div>
</div>
<div class="diagram-flow">
<div class="diagram-node">Serializer → JSON</div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">fetch reçoit le JSON</div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">setState / reload()</div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">React re-rend l'écran</div>
</div>
</div>
:::

Tout ce chapitre décrit ce trajet, brique par brique.

## Point d'entrée : `main.jsx`

```jsx
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
```

| Élément | Rôle |
|---|---|
| `document.getElementById('root')` | Le `<div id="root">` de `index.html` |
| `createRoot(...).render(...)` | Démarre React 18 sur cette racine |
| `import './styles.css'` | Charge la feuille de style globale |
| `<React.StrictMode>` | Active des avertissements de développement |

::: note `StrictMode` exécute deux fois certains effets en développement
C'est **volontaire** : React vérifie que vos effets (`useEffect`) supportent d'être relancés. En production, ils s'exécutent une fois. Si vous voyez deux appels API au chargement en développement, ce n'est pas un bug de votre code.
:::

## Routage : `App.jsx`

```jsx
function Contenu() {
  const { user } = useAuth();

  if (user === undefined) {
    return <Loading texte="Vérification de la session…" />;
  }

  return (
    <Routes>
      <Route path="/changer-mot-de-passe" element={user ? <ChangerMotDePasse /> : <Navigate to="/login" replace />} />
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
      <Route path="/" element={user ? (user.doit_changer_mot_de_passe ? <Navigate to="/changer-mot-de-passe" replace /> : <Layout />) : <Navigate to="/login" replace />}>
        <Route index element={<Dashboard />} />
        <Route path="bons-sortie" element={<BonsSortie />} />
        ...
      </Route>
      <Route path="*" element={<Navigate to={user ? '/' : '/login'} replace />} />
    </Routes>
  );
}
```

### Trois états pour `user`

| Valeur de `user` | Signification | Affichage |
|---|---|---|
| `undefined` | On ne sait pas encore | Écran de chargement |
| `null` | Pas connecté | Redirection vers `/login` |
| objet | Connecté | Application complète |

Cette distinction `undefined` / `null` est essentielle : au premier rendu, la requête `/auth/me/` n'a pas encore répondu. Afficher le login immédiatement provoquerait un clignotement désagréable pour un utilisateur déjà connecté.

### Routes imbriquées

La route `/` rend `<Layout />`, et les routes enfants s'affichent **dans** son `<Outlet />`. Ainsi le menu latéral reste en place quand on navigue : seule la zone de contenu change. C'est le principe d'une **Single Page Application** : le navigateur ne recharge pas la page.

### La garde d'administration

```jsx
<Route path="utilisateurs" element={
  user && (user.role === 'admin' || user.is_superuser)
    ? <Utilisateurs />
    : <Navigate to="/" replace />
} />
```

Cette garde cache l'écran aux non-admins. **Ce n'est pas la sécurité** : le backend refuse de toute façon `UtilisateurViewSet` aux non-admins. C'est du confort d'interface. Un utilisateur qui forcerait l'URL n'obtiendrait que des erreurs 403.

::: analogie La porte vitrée
L'interface est une **porte vitrée** : elle indique visuellement où l'on peut aller. Le backend est le **vigile** derrière la porte : même si quelqu'un passe par une autre entrée, il contrôle le badge. Cacher un bouton ne remplace jamais un contrôle serveur.
:::

`<Navigate to="/" replace />` redirige sans ajouter d'entrée dans l'historique : le bouton « Retour » du navigateur ne ramène pas vers la page interdite.

## `client.js` : le seul endroit qui parle HTTP

On a déjà lu ce fichier en détail (chapitre 3). Retenons les quatre décisions structurantes :

1. **`BASE = '/api'`** : toutes les routes sont relatives. En développement, Vite les redirige vers Django ; en production, le même domaine sert l'API.
2. **`credentials: 'same-origin'`** : le cookie de session accompagne chaque requête.
3. **`X-CSRFToken`** lu dans le cookie `csrftoken` : indispensable pour toute méthode qui modifie (`POST`, `PATCH`, `DELETE`).
4. **`ApiError`** : une seule classe d'erreur, avec un message français construit par `aplatir` / `messageDepuis`.

```javascript
if (!reponse.ok) {
  if (reponse.status === 403 && donnee && donnee.detail && !donnee.erreur && surNonAutorise) {
    surNonAutorise();
  }
  throw new ApiError(reponse.status, donnee);
}
```

Ce bloc traite le cas « session expirée » : Django renvoie `{"detail": "Authentication credentials were not provided."}` ou `"Session expirée"`. Le gestionnaire `surNonAutorise` est branché par `AuthContext` sur `rafraichir` : l'application redemande le profil, constate que l'utilisateur n'est plus connecté et le renvoie au login. Une réponse métier à 403 (`{"erreur": "Votre rôle..."}`) ne déclenche **pas** cette reconnexion : c'est un refus de droit, pas une session perdue.

```javascript
function aplatir(donnee) {
  ...
  if (donnee.erreur) return aplatir(donnee.erreur);
  if (donnee.detail) return aplatir(donnee.detail);
  return Object.entries(donnee).map(([cle, valeur]) => {
    const txt = aplatir(valeur);
    if (cle === 'non_field_errors') return txt;
    return `${LIBELLES_CHAMPS[cle] || cle} : ${txt}`;
  }).join(' ');
}
```

Un serializer DRF renvoie souvent `{"quantite_demandee": ["Ce champ est obligatoire."]}`. Ce code produit « Quantité demandée : Ce champ est obligatoire. » : un message lisible, sans JSON brut.

## `api/index.js` : la façade

```javascript
export const api = {
  me: () => requete('GET', '/auth/me/'),
  login: (nom, password) => requete('POST', '/auth/login/', { nom, password }),
  ...
  list: (ressource, params) => requete('GET', `/${ressource}/${construireQuery(params)}`).then(asList),
  create: (ressource, donnees) => requete('POST', `/${ressource}/`, donnees),
  ...
};
```

Deux familles de fonctions :

- **Génériques** : `list`, `get`, `create`, `update` fonctionnent pour toutes les ressources (`types-article`, `entrees`, …). Elles évitent d'écrire vingt fois la même requête.
- **Spécifiques** : `soumettre`, `choisirAutorite`, `effectuerSortie`, `televerserPreuveSortie`… Elles portent la logique d'un endpoint particulier.

`.then(asList)` normalise la réponse : l'API renvoie aujourd'hui une liste simple, mais la fonction accepte aussi un format paginé `{results: [...]}`. Ainsi, activer la pagination un jour ne cassera pas les écrans.

```javascript
exporter: (ressource, format = 'excel', params = {}) => {
  window.open(`/api/${ressource}/export-${format}/${construireQuery(params)}`, '_blank', 'noopener,noreferrer');
},
```

L'export est un **téléchargement**, pas du JSON : on ouvre l'URL dans un nouvel onglet. `noopener,noreferrer` empêche la page ouverte d'accéder à `window.opener` (protection classique contre le tabnabbing).

::: attention Les noms de routes doivent correspondre exactement
`/entrees/${id}/ajouter_ligne/` utilise un **underscore**, parce que l'action DRF s'appelle `ajouter_ligne` sans `url_path`. À l'inverse, `televerser-document` utilise un **tiret**, car la vue déclare `url_path='televerser-document'`. Si vous renommez une action côté backend, cherchez son nom dans `api/index.js`.
:::

## `AuthContext.jsx` : l'état de session partagé

```jsx
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);
  const [erreurServeur, setErreurServeur] = useState('');
  ...
}
```

Le **contexte React** permet de partager `user` avec tous les composants sans passer la valeur de parent en enfant à chaque niveau (le « prop drilling »).

```jsx
const rafraichir = useCallback(async () => {
  try {
    const profil = await api.me();
    setUser(profil.authentifie ? profil : null);
    setErreurServeur('');
  } catch (e) {
    setUser(null);
    setErreurServeur(messageErreur(e));
  }
}, []);

useEffect(() => {
  definirGestionnaireNonAutorise(rafraichir);
  rafraichir();
}, [rafraichir]);
```

- Au montage, l'application demande « qui suis-je ? ».
- `definirGestionnaireNonAutorise(rafraichir)` branche le filet de sécurité de `client.js`.
- En cas d'erreur réseau, `user` devient `null` et le message est conservé : l'écran de connexion peut l'afficher.

```jsx
const valeur = useMemo(() => ({ user, erreurServeur, login, logout, changerMotDePasse, rafraichir }),
  [user, erreurServeur, login, logout, changerMotDePasse, rafraichir]);
```

`useMemo` évite de recréer l'objet à chaque rendu : sinon, tous les composants consommateurs se re-rendraient inutilement. `useCallback` fait de même pour les fonctions. Ce sont des **optimisations**, pas des obligations.

::: note Pourquoi `login` renvoie le profil
`Login.jsx` peut ainsi naviguer immédiatement vers `/changer-mot-de-passe` si `profil.doit_changer_mot_de_passe` est vrai, sans attendre un second appel à `/auth/me/`.
:::

## `useLoad` : charger des données sans douleur

```jsx
export function useLoad(chargeur, deps = []) {
  const [etat, setEtat] = useState({ loading: true, data: null, error: null });
  const [top, setTop] = useState(0);
  const dernier = useRef(chargeur);
  dernier.current = chargeur;

  useEffect(() => {
    let annule = false;
    setEtat((e) => ({ ...e, loading: true, error: null }));
    dernier.current()
      .then((data) => { if (!annule) setEtat({ loading: false, data, error: null }); })
      .catch((error) => { if (!annule) setEtat((e) => ({ loading: false, data: e.data, error })); });
    return () => { annule = true; };
  }, [top, ...deps]);

  return { ...etat, reload: () => setTop((t) => t + 1) };
}
```

Trois problèmes résolus :

| Problème | Solution |
|---|---|
| Recharger après une action | `reload()` incrémente `top`, ce qui relance l'effet |
| Réponse arrivée après démontage | Drapeau `annule` dans le nettoyage |
| Fonction `chargeur` recréée à chaque rendu | `useRef` garde toujours la dernière version sans relancer l'effet |

L'utilisation typique :

```jsx
const { data: bons, loading, error, reload } = useLoad(() => api.list('bons-sortie'), []);
```

En cas d'erreur, les données précédentes sont **conservées** (`data: e.data`) : l'écran ne se vide pas brutalement, il affiche l'erreur au-dessus des anciennes données.

## Les utilitaires d'affichage

### `format.js`

```javascript
export const STATUTS_BS = {
  brouillon: 'Brouillon',
  en_attente_choix_autorite: "En attente du choix de l'autorité",
  ...
};
```

Ces dictionnaires **dupliquent** les `choices` du backend. Pourquoi ? Parce que certains libellés de l'interface diffèrent volontairement (`sorti` → « Sorti », `refuse` → « Refusé », mais l'article `sorti` devient « Chez le demandeur »). L'API fournit aussi `statut_libelle` ; le frontend garde ses propres tables pour les cas où il n'a que le code (badges, filtres).

::: attention Risque de divergence
Si vous ajoutez un statut dans `models.py`, pensez à l'ajouter ici **et** dans `TON_STATUT` de `ui.jsx`. Sinon, le badge affichera le code brut (`nouveau_statut`) en gris. C'est un point de maintenance à connaître.
:::

```javascript
export const asList = (donnee) => (Array.isArray(donnee) ? donnee : donnee?.results ?? []);
```

Gère la liste simple et le format paginé.

```javascript
export function today() {
  const d = new Date();
  return `${d.getFullYear()}-${deuxChiffres(d.getMonth() + 1)}-${deuxChiffres(d.getDate())}`;
}
```

Construit la date **locale** au format `AAAA-MM-JJ`. On n'utilise **pas** `toISOString()` ici, car il convertit en UTC : à 23 h à Madagascar, on obtiendrait parfois la date de la veille. C'est un piège classique des dates en JavaScript.

```javascript
export function fmtDate(texte) {
  if (!texte) return '—';
  const [a, m, j] = String(texte).slice(0, 10).split('-');
  return a && m && j ? `${j}/${m}/${a}` : String(texte);
}
```

Découpe la chaîne `2026-11-16` **sans** passer par `Date` : aucune conversion de fuseau, donc aucune surprise. `fmtDateHeure` utilise en revanche `new Date(...)` car un horodatage complet doit être converti à l'heure locale.

### `roles.js` : les boutons visibles

```javascript
const a = (utilisateur, roles) =>
  Boolean(utilisateur && (utilisateur.is_superuser || utilisateur.role === 'admin' || roles.includes(utilisateur.role)));

export const peutChoisirAutorite = (u) => Boolean(u && ROLES_CHOIX_AUTORITE.includes(u.role));

export const peutAutoriserLigne = (u, bon) =>
  Boolean(u && bon && bon.autorite_choisie && u.role === bon.autorite_choisie);
```

Le fichier le dit lui-même en commentaire : ces fonctions **n'autorisent rien**, elles décident seulement d'afficher ou non un bouton. Deux fonctions sont volontairement strictes, sans exemption admin, pour refléter le backend : `peutChoisirAutorite` et `peutAutoriserLigne`.

`peutEcrire(u)` est utilisé pour le bouton « Nouvelle entrée » : admin, CAME (et superutilisateur). Un auditeur ne voit pas le bouton, et s'il appelait l'API directement, il recevrait un 403.

## Les composants réutilisables

`ui.jsx` fournit les briques d'affichage :

| Composant | Rôle |
|---|---|
| `Badge` / `StatutBadge` / `EtatBadge` | Pastilles colorées selon le statut |
| `Alert` | Message d'erreur, d'info ou de succès |
| `Loading` / `Empty` | Chargement, liste vide |
| `PageHeader` | Titre + sous-titre + zone d'actions |
| `Card` | Bloc avec en-tête et contenu |
| `Field` | Libellé + champ + aide |
| `ErreurChargement` | Erreur + bouton « Réessayer » |

```jsx
const TON_STATUT = {
  brouillon: 'gris',
  en_attente_choix_autorite: 'bleu',
  en_attente_autorisation: 'jaune',
  valide: 'vert',
  refuse: 'rouge',
  partiellement_sorti: 'jaune',
  sorti: 'marine',
  cloture: 'gris',
};
```

Ce dictionnaire associe un **ton** (couleur CSS) à chaque statut. `StatutBadge` fait un double repli : si le statut est inconnu, ton gris et code brut. L'interface ne casse donc jamais si un statut est ajouté côté serveur.

### `LignesEditor` : le composant contrôlé

```jsx
export default function LignesEditor({ types = [], lignes, onChange, champQuantite = 'quantite', libelleQuantite = 'Quantité' }) {
  const maj = (index, patch) => onChange(lignes.map((l, i) => (i === index ? { ...l, ...patch } : l)));
  const retirer = (index) => onChange(lignes.filter((_, i) => i !== index));
  const ajouter = () => onChange([...lignes, { type_article: '', [champQuantite]: '' }]);
  ...
}
```

C'est un composant **contrôlé sans état interne** : il ne connaît que `lignes` et `onChange`, fournis par le parent. Avantages : le parent peut vider, préremplir ou valider la liste ; il n'y a pas deux sources de vérité.

```jsx
const parCategorie = types.reduce((acc, t) => {
  const catNom = t.categorie_nom || t.categorie || 'Autres';
  (acc[catNom] ||= []).push(t);
  return acc;
}, {});
```

Regroupe les types par catégorie pour les afficher en `<optgroup>`. `(acc[catNom] ||= [])` est l'opérateur d'affectation logique : si la clé n'existe pas, on crée un tableau vide, puis on ajoute.

```jsx
{lignes.map((ligne, i) => {
  const type = types.find((t) => String(t.id) === String(ligne.type_article));
  ...
  {type && <small>{type.gestion_individuelle ? 'Suivi individuel : un article par unité' : 'Suivi par quantité : pas d’article individuel'} · stock physique {type.quantite_stock ?? 0}</small>}
```

Sous le sélecteur, un texte explique le mode de suivi et rappelle le stock. C'est une aide à la saisie : l'utilisateur comprend immédiatement pourquoi certains articles demandent des références physiques à la sortie.

`key={i}` (l'index) est acceptable ici car la liste est courte et les éléments sont remplacés en bloc. Pour une liste réordonnable, il faudrait un identifiant stable.

## L'écran « Bons de sortie » : le circuit complet

`BonsSortie.jsx` est le plus gros écran (669 lignes). Il concentre toutes les étapes du circuit. Structure :

### 1. Les états

```jsx
const [nouveauMode, setNouveauMode] = useState(false);
const [lignes, setLignes] = useState([{ type_article: '', quantite_demandee: '' }]);
const [erreur, setErreur] = useState('');
const [sortieModal, setSortieModal] = useState(null);
const [selectionSortie, setSelectionSortie] = useState({});
const [sortieCreee, setSortieCreee] = useState(null);
const [choixAutoriteModal, setChoixAutoriteModal] = useState(null);
const [bsSelectionne, setBsSelectionne] = useState(null);
```

Chaque modale a son état (objet ou `null`). C'est un patron simple : **une modale = une variable**. On évite une bibliothèque de modales pour ce projet.

### 2. Les chargements

```jsx
const { data: entites } = useLoad(() => api.list('entites'), []);
const { data: types } = useLoad(() => api.list('types-article'), []);
const { data: bons, loading, error, reload } = useLoad(() => api.list('bons-sortie'), []);
```

Trois requêtes en parallèle au montage. Chacune a son état ; seul le chargement des bons bloque l'écran principal.

### 3. Créer un brouillon

```jsx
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
    ...
    reload();
  } catch (err) {
    setErreur(err.message);
    reload();
  }
}
```

La création est une **séquence de requêtes** : le bon d'abord (il faut son `id`), puis le fichier, puis les lignes une par une. Pourquoi ne pas tout envoyer d'un coup ? Parce que l'API a été conçue en endpoints simples, réutilisables par d'autres clients.

::: attention Pas de transaction entre plusieurs requêtes HTTP
Si l'ajout d'une ligne échoue après la création du bon, le bon existe **sans cette ligne**. Le `catch` recharge la liste (`reload()`) pour montrer l'état réel, et l'utilisateur peut compléter son brouillon. Une vraie transaction globale demanderait un endpoint unique qui reçoit le bon complet. C'est une évolution possible, pas un oubli : le choix privilégie des endpoints simples.
:::

Notez `new Date().toISOString().slice(0, 10)` : ici, on accepte le décalage UTC pour la date du jour, car le pire cas est « hier » si l'on crée un bon juste après minuit. Une amélioration simple serait d'utiliser `today()` de `format.js`, qui existe déjà. C'est exactement le genre de détail qu'un jury peut repérer : sachez expliquer que les deux fonctions existent et que l'écran devrait converger vers `today()`.

### 4. Le détail d'un bon

```jsx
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
}
```

`Promise.all` lance les deux requêtes **en parallèle** : le détail s'ouvre plus vite qu'en séquence. Le filtrage côté client (`sorties.filter`) évite un filtre serveur non prévu ; les interventions, elles, sont filtrées par l'API via le paramètre `ligne_bsortie__bon_sortie`.

En cas d'erreur, le détail s'ouvre quand même avec les données déjà connues : l'écran reste utilisable.

### 5. Les boutons dépendent du statut

```jsx
{(b.statut === 'brouillon' || b.statut === 'Brouillon') && peutSoumettre(user, b) && (
  <button ... onClick={async () => { await api.soumettre(b.id); reload(); }}>Soumettre</button>
)}

{b.statut === 'en_attente_choix_autorite' && peutChoisirAutorite(user) && (...)}
{b.statut === 'en_attente_autorisation' && peutAutoriserLigne(user, b) && (...)}
{(b.statut === 'valide' || b.statut === 'partiellement_sorti') && peutSortir(user) && (...)}
{b.statut === 'partiellement_sorti' && peutSortir(user) && (... clôturer ...)}
```

Chaque ligne du tableau n'affiche **que les actions possibles à ce stade**. C'est une double condition : le statut (où en est le bon) et le rôle (qui peut agir). Le backend revérifie les deux.

### 6. Traiter les lignes : la boucle de `prompt`

```jsx
for (const ligne of lignesDemandees) {
  ...
  while (true) {
    const qteSaisie = prompt(messagePrompt, Math.min(ligne.quantite_demandee, ...));
    if (qteSaisie === null) return;
    quantite = parseInt(qteSaisie, 10);
    if (isNaN(quantite) || quantite < 0) { alert(...); continue; }
    if (typeof stockActuel === 'number' && quantite > stockActuel) { alert(...); continue; }
    if (quantite !== ligne.quantite_demandee) {
      motif = prompt(...) || "";
      if (!motif.trim()) { alert(...); continue; }
    }
    break;
  }
  await api.autoriser(ligne.id, quantite, motif);
}
```

Cette approche est **fonctionnelle mais rudimentaire** : des `prompt()` et `alert()` du navigateur, une ligne à la fois, sans possibilité de revenir en arrière. Elle a le mérite d'être simple et de valider côté client les mêmes règles que le serveur (quantité ≥ 0, pas plus que le stock, motif obligatoire).

::: piege Si le stock change entre l'affichage et la validation
`stockActuel` est lu **avant** la boucle. Un autre agent peut avoir autorisé une sortie entre-temps. Le `prompt` laisserait alors passer une quantité devenue trop grande ; le **service** refusera avec un message 400, affiché par le `catch`. C'est exactement pourquoi la règle critique reste côté serveur.
:::

Une amélioration naturelle (et un bon sujet d'évolution) : remplacer cette boucle par une modale avec une saisie par ligne, un motif par ligne, et un récapitulatif avant envoi.

### 7. La sortie physique

```jsx
async function ouvrirSortiePhysique(bon) {
  const options = await api.optionsSortie(bon.id);
  setSelectionSortie(Object.fromEntries((options.lignes || []).map((l) => [l.ligne_bsortie, { articles_ids: [], quantite_livree: 0 }])));
  setDateSortie(new Date().toISOString().slice(0, 10));
  setSortieModal(options);
}
```

`Object.fromEntries(... .map(...))` construit un dictionnaire initial : une entrée par ligne, avec zéro article et zéro quantité. L'interface peut ensuite modifier chaque ligne indépendamment.

```jsx
const livraisons = sortieModal.lignes.map((l) => {
  const choix = selectionSortie[l.ligne_bsortie] || { articles_ids: [], quantite_livree: 0 };
  const quantite = l.gestion_individuelle ? choix.articles_ids.length : Number(choix.quantite_livree || 0);
  return { ligne_bsortie: l.ligne_bsortie, quantite_livree: quantite, articles_ids: l.gestion_individuelle ? choix.articles_ids : [] };
}).filter((l) => l.quantite_livree > 0);
```

Pour un article individuel, la quantité est **le nombre de cases cochées** : l'utilisateur ne peut pas mentir sur le nombre, il choisit des références. Pour un consommable, c'est la quantité saisie. Les lignes à zéro sont filtrées : le serveur accepte les zéros, mais autant ne pas envoyer de bruit.

```jsx
const limite = Math.min(l.quantite_restante, l.stock_physique);
...
<input type="checkbox" checked={checked} disabled={!checked && choix.articles_ids.length >= limite} ... />
```

La limite combine deux plafonds : ce qui reste à livrer sur la ligne et le stock physique actuel. Les cases au-delà sont **désactivées** (et grisées), ce qui guide l'utilisateur sans erreur.

Pour un consommable :

```jsx
<input type="number" min="0" max={Math.min(l.quantite_restante, l.stock_physique)} value={choix.quantite_livree}
  onChange={(e) => setSelectionSortie((old) => ({ ...old, [l.ligne_bsortie]: { ...choix,
    quantite_livree: Math.max(0, Math.min(Number(e.target.value || 0), l.quantite_restante, l.stock_physique)) } }))} />
```

La valeur est **bornée à la saisie** : impossible de taper plus que le maximum. C'est une validation de confort ; le service revérifie.

### 8. Après la sortie : imprimer et archiver

```jsx
const sortie = await api.effectuerSortie({ bon_sortie: sortieModal.bon_sortie, date_sortie: dateSortie, livraisons });
setSortieCreee(sortie);
setSortieModal(null);
reload();
```

La modale « Sortie enregistrée » propose alors :

- ouvrir le PDF `bon-physique` à imprimer ;
- téléverser le scan signé (`televerserPreuveSortie`) ;
- consulter la preuve une fois déposée.

C'est le seul endroit où le circuit quitte le numérique : signature physique, puis archivage du scan.

### 9. Le détail ligne par ligne

```jsx
const decisions = (bsSelectionne.interventions || []).filter((i) => i.ligne_bsortie === l.id);
const derniere = decisions[0];
const qteSortie = quantiteSortieLigne(l.id);
```

`interventions` arrive trié du plus récent au plus ancien (l'API trie par `-date_intervention`), donc `decisions[0]` est la dernière décision. `quantiteSortieLigne` additionne les quantités livrées des sorties déjà chargées, pour afficher « N sorti(s) ».

### 10. Les petits défauts assumés

| Défaut | Effet | Amélioration |
|---|---|---|
| `alert()` / `prompt()` | Peu élégant, bloquant | Modales maison, déjà utilisées ailleurs |
| Styles en ligne (`style={{...}}`) | Difficiles à maintenir | Classes CSS dans `styles.css` |
| `date_bs` en UTC | Risque de décalage d'un jour | Utiliser `today()` |
| Boucle de décision sans récapitulatif | Pas de retour arrière | Modale de décision groupée |
| Rechargement complet après action | Simple mais coûteux | Mise à jour locale de l'état |

À l'oral, assumez ces choix : « le projet privilégie la simplicité et la lisibilité ; voici comment je l'améliorerais ». C'est plus fort que de prétendre que tout est parfait.

## L'écran « Entrées » : réception ligne par ligne

### Création

```jsx
const entree = await api.create('entrees', {
  ref_entree: refEntree.trim(),
  date_entree: new Date().toISOString().slice(0, 10),
  origine,
  fournisseur: fournisseurId,
});
await api.televerserDocumentEntree(entree.id, documentEntree);
for (const l of lignes) { ... api.ajouterLigneEntree(...) }
```

Même schéma que le bon : créer, téléverser, ajouter les lignes. Le document est obligatoire côté client (`if (!documentEntree) throw ...`), mais **ce n'est pas le serveur** qui l'impose à la création : l'entrée existe avant le téléversement. Si le téléversement échoue, l'entrée reste sans document. C'est une limite du découpage en endpoints ; le détail de l'entrée permet de téléverser plus tard (agent CAME).

### Réception

```jsx
setReceptions(Object.fromEntries((entree.lignes || []).map((l) => [l.id, String(l.quantite)])));
```

À l'ouverture, chaque champ est **prérempli** avec la quantité attendue : dans la majorité des cas, tout est reçu. Le CAME corrige seulement les écarts. C'est une bonne ergonomie.

```jsx
const saisies = entreeSelectionnee.lignes.map((l) => {
  const brut = receptions[l.id];
  return { ligne: l, quantite_recue: brut === '' || brut === undefined ? NaN : Number(brut) };
});
const invalide = saisies.find((s) => Number.isNaN(s.quantite_recue) || s.quantite_recue < 0 || s.quantite_recue > s.ligne.quantite);
if (invalide) { setErreurReception(`Quantité reçue invalide pour « ${invalide.ligne.type_article_nom} » : indique un nombre entre 0 et ${invalide.ligne.quantite}.`); return; }
```

Validation **avant** l'appel : champ vide, négatif ou supérieur à l'attendu. Le serveur refait le contrôle. L'utilisateur obtient un message précis sans aller-retour réseau.

```jsx
const maj = await api.confirmerReceptionEntree(entreeSelectionnee.id,
  saisies.map((s) => ({ ligne: s.ligne.id, quantite_recue: s.quantite_recue })));
setEntreeSelectionnee(maj);
reload();
```

La réponse est l'entrée mise à jour : la modale affiche immédiatement les quantités reçues et le nom du confirmer, sans recharger tout.

### Voir les exemplaires d'une ligne

```jsx
const tousArticles = await api.list('articles');
const articlesFiltres = (tousArticles || []).filter((a) => String(a.ligne_entree) === String(ligneEntreeId));
```

Les articles sont filtrés par `ligne_entree` : on voit exactement les exemplaires créés par cette ligne de réception, pas ceux d'un autre lot du même type. C'est la bonne manière de répondre à « quels numéros de série sont arrivés dans ce lot ? ».

## Les autres écrans, en un coup d'œil

| Écran | Rôle | Particularité de code |
|---|---|---|
| `Dashboard.jsx` | Synthèse : compteurs, alertes | Agrège plusieurs `api.list` |
| `Stock.jsx` | Vue du stock physique/réservé/disponible | Utilise `libelleExpiration` |
| `MonStock.jsx` | Stock détenu par l'entité | Appelle `api.monStock` |
| `Articles.jsx` | Liste des exemplaires physiques | Lecture seule ; affiche l'expiration effective (propre à l'exemplaire ou héritée du type) |
| `Maintenance.jsx` | Réparations | Quatre actions : envoyer, terminer, remettre au CAME, restituer à l'entité d'origine |
| `Mouvements.jsx` | Journal | Affiche la preuve de sortie si disponible |
| `Referentiels.jsx` | Catégories, fournisseurs, entités, types | CRUD admin |
| `Utilisateurs.jsx` | Comptes | Création + renvoi de mot de passe |
| `Login.jsx` | Connexion | Nom complet + mot de passe |
| `ChangerMotDePasse.jsx` | Premier changement | Bloqué par le middleware tant qu'il n'est pas fait |

## Ce qui casserait si…

| Suppression / modification | Conséquence |
|---|---|
| Retirer `credentials: 'same-origin'` | Aucune requête authentifiée ne fonctionnerait |
| Retirer `X-CSRFToken` | Tous les POST/PATCH seraient refusés (403 CSRF) |
| Enlever l'état `undefined` dans `AuthContext` | Clignotement login/app à chaque rechargement |
| Enlever `reload()` après une action | L'écran montrerait l'ancien état |
| Enlever `<Outlet />` dans `Layout` | Aucune page ne s'afficherait |
| Retirer la garde admin sur `/utilisateurs` | L'écran apparaîtrait (mais l'API refuserait) |
| Utiliser `toISOString()` pour une date locale | Date parfois décalée d'un jour |
| Enlever `Math.min(restant, stock)` dans la modale | L'utilisateur pourrait sélectionner l'impossible |
| Passer `types` non chargés à `LignesEditor` | Liste déroulante vide, sans erreur |

## Ce qu'il faut retenir

::: def Les six idées du chapitre
1. `main.jsx` démarre React ; `App.jsx` garde les routes selon l'état de session.
2. `client.js` centralise HTTP, CSRF et erreurs ; `api/index.js` expose des fonctions lisibles.
3. `AuthContext` partage l'utilisateur ; `useLoad` gère chargement, erreur et rechargement.
4. Les permissions frontend **cachent** des boutons ; le serveur **décide**.
5. Les écrans suivent le statut : chaque étape du circuit a son bouton et sa modale.
6. Les imperfections (`prompt`, styles en ligne, dates UTC) sont connues et améliorables : sachez les nommer.
:::
