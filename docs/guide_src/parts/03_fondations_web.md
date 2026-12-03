# Les fondations : le Web, HTML, CSS, JavaScript et React

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Poser les fondations, sans supposer aucune connaissance préalable. Chaque technologie est présentée de la même façon : ce que c'est, une analogie, pourquoi elle a été choisie dans ce projet, puis un vrai mini-cours avec des exemples. Si vous connaissez déjà une section, sautez-la : les encadrés « À retenir » donnent l'essentiel en trois lignes.</p></div>
:::

## La carte des technologies

| Technologie | Famille | Rôle dans le projet | Où la trouver |
|---|---|---|---|
| **HTTP / JSON** | Protocole et format | Langage commun entre le navigateur et le serveur | Toutes les requêtes API |
| **HTML** | Langage de structure | Structure de la page | `frontend/index.html` |
| **CSS** | Langage de style | Apparence : couleurs, tableaux, mise en page | `frontend/src/styles.css` |
| **JavaScript** | Langage de programmation | Logique du navigateur | `frontend/src/**/*.js(x)` |
| **Node.js / npm** | Environnement et gestionnaire de paquets | Faire tourner les outils frontend, installer React | `frontend/package.json` |
| **React** | Bibliothèque d'interface | Construire des écrans à partir de composants | `frontend/src/pages`, `components` |
| **React Router** | Bibliothèque de navigation | Passer d'une page à l'autre sans recharger | `frontend/src/App.jsx` |
| **Vite** | Outil de développement | Serveur local rapide et compilation | `frontend/vite.config.js` |
| **Python** | Langage de programmation | Logique du serveur | `backend/**/*.py` |
| **Django** | Framework web | Structurer le serveur : modèles, vues, sécurité | `backend/config`, `backend/inventaire` |
| **Django REST Framework** | Extension de Django | Exposer une API JSON | `serializers.py`, `views.py` |
| **ORM Django** | Traducteur | Écrire du Python au lieu de SQL | `models.py`, requêtes |
| **PostgreSQL** | Base de données | Stocker les données durablement | `settings.py` |
| **psycopg** | Pilote | Connecter Python à PostgreSQL | `requirements.txt` |
| **Git / GitHub** | Gestion de versions | Historique du code et sauvegarde | Dépôt du projet |
| **VS Code** | Éditeur de code | Écrire et naviguer dans le code | Votre poste |
| **SMTP** | Protocole | Envoyer les e-mails de connexion | `settings.py` |
| **openpyxl / reportlab** | Bibliothèques Python | Exports Excel et PDF | `views.py` |

::: note Un projet, deux mondes
Le frontend et le backend utilisent des langages différents : JavaScript et Python. C'est normal et même souhaitable : chacun est excellent dans son domaine. Le navigateur ne comprend que JavaScript ; le serveur peut utiliser n'importe quel langage, et Python a été choisi pour sa lisibilité et la richesse de Django.
:::

## Le vocabulaire de base, une fois pour toutes

Avant les cours, huit mots reviennent sans arrêt :

| Mot | Définition simple | Analogie |
|---|---|---|
| **Programme** | Une suite d'instructions exécutées par une machine | Une recette de cuisine |
| **Code source** | Le texte lisible que vous écrivez | La recette écrite sur papier |
| **Exécuter** | Faire tourner le programme | Cuisiner la recette |
| **Client** | Le programme qui demande un service | Le client au restaurant |
| **Serveur** | Le programme qui répond aux demandes | La cuisine |
| **Requête** | Le message envoyé par le client | La commande |
| **Réponse** | Le message renvoyé par le serveur | Le plat servi |
| **Bibliothèque** | Du code déjà écrit que l'on réutilise | Des ingrédients préparés d'avance |
| **Framework** | Une bibliothèque qui impose une structure et appelle votre code | Un moule à gâteau |
| **Dépendance** | Un paquet externe dont le projet a besoin | Un ingrédient acheté |
| **Runtime** | Le logiciel qui exécute un programme | La cuisinière |
| **Terminal** | Une fenêtre pour taper des commandes | Le volant de la voiture |
| **IDE / éditeur** | Un logiciel pour écrire du code | Le bureau du cuisinier |

::: def Bibliothèque ou framework ?
Une **bibliothèque** est un outil que vous appelez quand vous en avez besoin (vous gardez le contrôle). Un **framework** est une structure qui vous appelle à des moments précis (il garde le contrôle du déroulement). Django est un framework : vous remplissez des fonctions, Django décide quand les exécuter. React est plutôt une bibliothèque d'interface : vous composez des composants, React se charge de les afficher.
:::

## Cours express : les huit notions communes à tous les langages

Que vous lisiez du JavaScript ou du Python, vous retrouverez les mêmes briques. Voici les huit premières, avec les deux syntaxes côte à côte.

### 1. La variable : une boîte étiquetée

Une variable stocke une valeur sous un nom.

```javascript
const nom = 'Rakoto';        // constante : ne change pas
let compteur = 0;            // variable : peut changer
compteur = compteur + 1;     // maintenant 1
```

```python
nom = "Rakoto"               # pas de mot-clé obligatoire
compteur = 0
compteur = compteur + 1      # maintenant 1
```

::: analogie Une boîte avec une étiquette
Une variable est une boîte sur une étagère. L'étiquette est le nom (`compteur`), le contenu est la valeur (`0`). `compteur = compteur + 1` signifie : « prends le contenu, ajoute 1, remets-le dans la boîte ».
:::

### 2. Le type : la nature du contenu

| Type | Exemple | Sens |
|---|---|---|
| Nombre | `5`, `3.14` | Une quantité |
| Chaîne de caractères | `"Bonjour"` | Du texte |
| Booléen | `true` / `false`, `True` / `False` | Vrai ou faux |
| Liste / tableau | `[1, 2, 3]` | Plusieurs valeurs ordonnées |
| Objet / dictionnaire | `{ nom: "HP", stock: 4 }` | Des paires clé → valeur |
| Nul / vide | `null` / `None` | Absence de valeur |

### 3. La condition : choisir

```javascript
if (stock > 0) {
  console.log('Disponible');
} else {
  console.log('Rupture de stock');
}
```

```python
if stock > 0:
    print("Disponible")
else:
    print("Rupture de stock")
```

::: attention L'indentation en Python
En Python, les espaces en début de ligne ne sont pas décoratifs : ils délimitent les blocs. Un décalage de 4 espaces signifie « ceci appartient au `if` ». Mal indenté, le programme ne compile même pas.
:::

### 4. La boucle : répéter

```javascript
for (const article of articles) {
  console.log(article.ref_article);
}
```

```python
for article in articles:
    print(article.ref_article)
```

### 5. La fonction : une recette réutilisable

Une fonction reçoit des **paramètres**, fait un travail, et **retourne** un résultat.

```javascript
function stockDisponible(physique, reserve) {
  return physique - reserve;
}
const reste = stockDisponible(10, 4); // 6
```

```python
def stock_disponible(physique, reserve):
    return physique - reserve

reste = stock_disponible(10, 4)  # 6
```

::: def Paramètre, argument, retour
Le **paramètre** est le nom prévu dans la recette (`physique`, `reserve`). L'**argument** est la valeur réellement passée (`10`, `4`). Le **retour** est ce que la fonction renvoie (`6`). Une fonction sans retour fait une action (écrire, envoyer) sans donner de résultat.
:::

### 6. L'objet : une fiche avec des champs

Un objet regroupe des informations liées.

```javascript
const article = {
  ref_article: 'ENT-2026-001-4-001',
  statut: 'en_stock',
  num_serie: 'SN-99812',
};
console.log(article.statut); // en_stock
```

```python
article = {
    "ref_article": "ENT-2026-001-4-001",
    "statut": "en_stock",
    "num_serie": "SN-99812",
}
print(article["statut"])  # en_stock
```

En Django, les objets sont encore plus pratiques : `article.statut` fonctionne directement sur une ligne de base de données.

### 7. L'erreur : prévoir l'imprévu

```javascript
try {
  await api.create('entrees', donnees);
} catch (erreur) {
  setErreur(erreur.message);
}
```

```python
from django.core.exceptions import ValidationError

if quantite <= 0:
    raise ValidationError("La quantité doit être strictement positive.")
```

Une erreur **levée** (`raise`) interrompt le traitement et remonte jusqu'à un endroit qui sait la gérer. Dans ce projet, les services lèvent des erreurs métier, les vues les traduisent en réponses HTTP 400 ou 403, et React les affiche en français.

### 8. Le module : ranger son code

Un module est un fichier qui exporte des fonctions ou des objets.

```javascript
// api/index.js
export const api = { list, create, update };
// ailleurs
import { api } from '../api';
```

```python
# services.py
def effectuer_sortie(...):
    ...

# views.py
from .services import effectuer_sortie
```

::: astuce Le réflexe de lecture
Quand vous ouvrez un fichier inconnu, cherchez d'abord ses `import` : ils indiquent de quoi il dépend. Puis cherchez ce qu'il `export` (JS) ou définit (Python) : c'est ce qu'il offre aux autres.
:::

## Le Web : comment une page parle à un serveur

### Client et serveur

Le **client** est le navigateur (Chrome, Edge, Firefox) qui exécute l'application React. Le **serveur** est la machine qui exécute Django et détient la base de données. Ils sont séparés physiquement : votre navigateur peut être à Antananarivo et le serveur ailleurs.

::: analogie Le restaurant, encore
Le client lit la carte (l'interface), passe commande (la requête HTTP), la cuisine prépare (le serveur), et le plat revient (la réponse). Le client ne voit jamais la cuisine : il ne voit que ce qu'on lui apporte.
:::

### L'anatomie d'une URL

Prenons l'adresse utilisée par le frontend pour exécuter une sortie :

```
http://127.0.0.1:8000/api/bons-sortie/5/effectuer/
└──┬─┘   └────┬────┘ └─┬─┘ └──────────┬──────────┘
 protocole    hôte    port        chemin
```

| Partie | Valeur | Sens |
|---|---|---|
| Protocole | `http` | Règles de communication (HTTPS = version chiffrée) |
| Hôte | `127.0.0.1` | La machine locale (votre ordinateur) |
| Port | `8000` | La « porte » du serveur Django |
| Chemin | `/api/bons-sortie/5/effectuer/` | La ressource et l'action demandées |

Dans le navigateur, le frontend utilise des chemins **relatifs** (`/api/...`). C'est Vite qui les redirige vers `127.0.0.1:8000` en développement.

### HTTP : les verbes et les codes

HTTP est le langage des échanges web. Chaque requête a une **méthode** (le verbe) et chaque réponse a un **code** (le résultat).

| Méthode | Sens | Exemple dans le projet |
|---|---|---|
| `GET` | Lire | Lister les bons de sortie |
| `POST` | Créer ou déclencher | Créer un bon, confirmer une réception |
| `PATCH` | Modifier partiellement | Désactiver un compte |
| `PUT` | Remplacer | Modifier un référentiel |
| `DELETE` | Supprimer | Rare : le projet privilégie la désactivation |

| Code | Sens | Quand il apparaît ici |
|---|---|---|
| `200` | OK | Lecture ou modification réussie |
| `201` | Créé | Nouveau bon, nouvelle entrée |
| `400` | Requête invalide | Quantité négative, motif manquant |
| `401` | Non authentifié | Session expirée |
| `403` | Interdit | Rôle insuffisant, compte désactivé |
| `404` | Introuvable | Mauvais identifiant |
| `409` | Conflit | Suppression d'un élément protégé |
| `500` | Erreur du serveur | Bug non prévu |

::: attention 401 et 403 ne sont pas la même chose
**401** signifie « je ne sais pas qui vous êtes » (il faut se connecter). **403** signifie « je sais qui vous êtes, mais vous n'avez pas le droit ». Cette distinction revient souvent à l'oral.
:::

### JSON : le format des messages

JSON (JavaScript Object Notation) est un format texte pour représenter des données. Il ressemble aux objets JavaScript, mais il est compris par tous les langages.

```json
{
  "id": 12,
  "reference_bs": "BS-2026-012",
  "statut": "en_attente_autorisation",
  "entite": 3,
  "lignes": [
    { "type_article": 4, "quantite_demandee": 5 }
  ]
}
```

::: astuce Lire du JSON sans stress
Les accolades `{}` encadrent un objet, les crochets `[]` une liste, les guillemets encadrent les noms de champs et les textes. Les deux-points séparent un nom de sa valeur. C'est tout.
:::

### API REST : un guichet unique

Une **API** (Application Programming Interface) est un ensemble de points d'entrée permettant à un programme d'utiliser un autre programme. Une API **REST** organise ces points d'entrée autour de **ressources** nommées par des URL.

Dans ce projet :

| URL | Méthode | Action |
|---|---|---|
| `/api/bons-sortie/` | GET | Lister les bons visibles par l'utilisateur |
| `/api/bons-sortie/` | POST | Créer un bon |
| `/api/bons-sortie/5/soumettre/` | POST | Soumettre le bon 5 |
| `/api/bons-sortie/5/choisir_autorite/` | POST | Choisir l'autorité du bon 5 |
| `/api/bons-sortie/5/effectuer_sortie/` | POST | Enregistrer une remise physique |
| `/api/mouvements/` | GET | Consulter l'historique |

::: note Action personnalisée
Les URL comme `/soumettre/` ne sont pas des ressources : ce sont des **actions** ajoutées par Django REST Framework. On les appelle des *actions personnalisées* (`@action` dans le code). Elles permettent d'exprimer un geste métier clair plutôt qu'une simple modification de champ.
:::

### Cookies et sessions : le bracelet du festival

HTTP est **sans état** : chaque requête est indépendante, le serveur ne se souvient de rien entre deux requêtes. Pour reconnaître un utilisateur connecté, on utilise un **cookie de session** : un petit jeton stocké par le navigateur et renvoyé à chaque requête.

::: analogie Le bracelet du festival
À l'entrée, on vous remet un bracelet (le cookie). À chaque stand, vous montrez le bracelet ; on ne vous redemande pas votre billet. Le bracelet est votre preuve de passage. Le cookie de session fonctionne pareil : il contient un identifiant, pas votre mot de passe.
:::

Ce projet utilise des **sessions Django** (cookies), pas des jetons JWT. Conséquence pratique : le client doit envoyer `credentials: 'same-origin'` avec chaque requête (voir `client.js`), sinon le navigateur n'envoie pas le cookie.

### CSRF : le faux formulaire

Le **CSRF** (Cross-Site Request Forgery) est une attaque où un site malveillant pousse votre navigateur à envoyer une action à votre insu. Django protège les requêtes d'écriture en exigeant un jeton **CSRF** : un code secret présent dans un cookie et répété dans un en-tête HTTP.

Le frontend lit le cookie `csrftoken` et l'envoie dans l'en-tête `X-CSRFToken` pour toute méthode autre que GET :

```javascript
if (!['GET', 'HEAD', 'OPTIONS'].includes(methode)) {
  options.headers['X-CSRFToken'] = lireCookie('csrftoken');
}
```

::: analogie Le cachet de cire
Un document officiel porte un cachet difficile à imiter. Le jeton CSRF joue ce rôle : le site malveillant ne peut pas le lire (les navigateurs interdisent l'accès aux cookies d'un autre site), donc il ne peut pas falsifier une requête valide.
:::

### CORS : la porte entre deux origines

Un navigateur interdit par défaut à une page servie par `localhost:3000` d'appeler une API sur `localhost:8000` : ce sont deux **origines** différentes (port différent). Le **CORS** (Cross-Origin Resource Sharing) est la règle qui autorise explicitement certaines origines. Ici, Django utilise `django-cors-headers` et autorise `localhost:3000` et `127.0.0.1:3000`, plus les ports Vite 5173.

::: piege CORS n'est pas CSRF
**CORS** décide quels sites peuvent appeler l'API (contrôle du navigateur). **CSRF** empêche un site malveillant de faire agir votre session (contrôle de Django). Les deux commencent par « C », mais ils répondent à des questions différentes. Si vous avez une erreur « blocked by CORS policy », c'est la configuration des origines ; si vous avez « CSRF verification failed », c'est le jeton.
:::

## HTML : la structure de la page

HTML (HyperText Markup Language) décrit la **structure** d'une page : titres, paragraphes, tableaux, formulaires. Ce n'est pas un langage de programmation : il n'y a ni calcul ni condition.

### Les balises

Une balise s'ouvre et se ferme : `<p>Mon texte</p>`. Certaines sont auto-fermantes : `<img src="logo.png" />`.

```html
<div class="carte">
  <h1>PAOSITRA SMART ASSET</h1>
  <p>Gestion et traçabilité des stocks.</p>
  <ul>
    <li>Entrées</li>
    <li>Sorties</li>
  </ul>
</div>
```

| Balise | Rôle |
|---|---|
| `<div>` | Conteneur générique |
| `<h1>` à `<h6>` | Titres de niveaux décroissants |
| `<p>` | Paragraphe |
| `<table>`, `<tr>`, `<td>` | Tableau, ligne, cellule |
| `<form>`, `<input>`, `<select>` | Formulaire et champs |
| `<button>` | Bouton |
| `<img>` | Image |

Les **attributs** ajoutent des informations : `class="btn"`, `type="email"`, `required`.

Dans ce projet, le fichier HTML est minimal : il contient seulement le conteneur où React s'installe.

```html
<!-- frontend/index.html -->
<div id="root"></div>
<script type="module" src="/src/main.jsx"></script>
```

::: note JSX, ce n'est pas du HTML
React utilise une syntaxe qui **ressemble** à du HTML, appelée JSX, mais c'est du JavaScript. Différences principales : `class` devient `className`, les attributs utilisent des accolades pour les valeurs dynamiques (`value={form.email}`), et chaque composant doit être fermé. Le navigateur ne lit jamais directement le JSX : Vite le transforme en JavaScript.
:::

## CSS : l'apparence

CSS (Cascading Style Sheets) décide de l'apparence : couleurs, tailles, marges, disposition. Une règle CSS cible des éléments et leur applique des propriétés.

```css
.btn {
  padding: 8px 14px;
  border-radius: 6px;
  background: #1f4e79;
  color: #fff;
}
```

### Les trois notions essentielles

1. **Sélecteur** : qui est ciblé. `.btn` cible tous les éléments ayant `class="btn"`. `#root` cible l'élément ayant `id="root"`. `button` cible toutes les balises bouton.
2. **Propriété / valeur** : ce que l'on change. `background: #1f4e79` met un fond bleu foncé.
3. **Cascade** : quand plusieurs règles s'appliquent, la plus précise ou la dernière gagne. D'où le nom « feuilles de style en cascade ».

### Le modèle de boîte

Chaque élément est une boîte composée de quatre couches, de l'intérieur vers l'extérieur : **contenu**, **padding** (espace intérieur), **border** (bordure), **margin** (espace extérieur).

::: analogie Le tableau encadré
Imaginez un tableau accroché au mur : la photo est le contenu, le passe-partout est le padding, le cadre est la bordure, et l'espace entre deux cadres est la marge. Comprendre cette image évite 80 % des problèmes de mise en page.
:::

### Flexbox : aligner sans se battre

```css
.form-grille {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
```

`display: flex` place les enfants sur une ligne ; `flex-wrap: wrap` les fait passer à la ligne quand il n'y a plus de place ; `gap` ajoute un espace régulier. C'est utilisé dans les formulaires et les cartes du projet.

::: piege Modifier le CSS sans comprendre la cascade
Si un changement de couleur ne s'applique pas, ce n'est pas que le CSS est « cassé » : une règle plus spécifique gagne probablement. Utilisez l'inspecteur du navigateur (F12) pour voir quelle règle s'applique réellement.
:::

## JavaScript : la logique du navigateur

JavaScript est le langage de programmation du navigateur. Il réagit aux clics, appelle l'API, met à jour l'écran.

### Les fonctions fléchées

```javascript
const doubler = (n) => n * 2;
```

C'est une écriture courte de `function doubler(n) { return n * 2; }`. Les fonctions fléchées sont partout dans React.

### Les méthodes de tableau : `map`, `filter`, `find`

Trois méthodes couvrent la majorité des besoins :

```javascript
const articles = [
  { ref: 'A-001', statut: 'en_stock' },
  { ref: 'A-002', statut: 'sorti' },
];

const references = articles.map((a) => a.ref);          // ['A-001', 'A-002']
const enStock = articles.filter((a) => a.statut === 'en_stock'); // [article 1]
const premier = articles.find((a) => a.ref === 'A-002'); // article 2
```

| Méthode | Résultat | Analogie |
|---|---|---|
| `map` | Une nouvelle liste de même longueur | Traduire chaque mot d'une phrase |
| `filter` | Une sous-liste | Garder les cartes d'une même couleur |
| `find` | Le premier élément qui correspond | Chercher la première place libre |

### Les objets et la déstructuration

```javascript
const utilisateur = { first_name: 'Soa', last_name: 'Rabe', role: 'agent_came' };

const { first_name, role } = utilisateur;
// first_name = 'Soa', role = 'agent_came'
```

La déstructuration extrait des champs dans des variables. On la retrouve dans les imports React : `import { useState } from 'react'`.

### Les modules : `import` / `export`

```javascript
// lib/format.js
export function fmtDate(valeur) { /* ... */ }

// pages/Entrees.jsx
import { fmtDate } from '../lib/format';
```

Un `export` rend une fonction visible ; un `import` la récupère depuis un autre fichier.

### L'asynchrone : `Promise`, `async`, `await`

Certaines opérations prennent du temps : appeler le serveur, lire un fichier. JavaScript ne bloque pas : il lance l'opération et continue, puis exécute la suite quand la réponse arrive. C'est la programmation **asynchrone**.

```javascript
async function charger() {
  const donnees = await api.list('entrees');
  setEntrees(donnees);
}
```

`await` signifie « attends le résultat avant de continuer, sans bloquer le reste de la page ». Une fonction qui utilise `await` doit être déclarée `async`.

::: analogie La commande au comptoir
Vous commandez un café, on vous donne un ticket (la promesse, *Promise*), et vous vous asseyez. Vous n'êtes pas obligé de rester debout à fixer le comptoir. Quand le café est prêt, on vous appelle (la promesse est résolue). `await` est le moment où vous allez chercher le café.
:::

### `fetch` : appeler le serveur

`fetch` est la fonction native du navigateur pour envoyer une requête HTTP.

```javascript
const reponse = await fetch('/api/entrees/');
if (!reponse.ok) {
  throw new Error('Erreur ' + reponse.status);
}
const donnees = await reponse.json();
```

Le projet encapsule `fetch` dans `src/api/client.js` pour ajouter le cookie, le jeton CSRF, la conversion JSON et des messages d'erreur en français. Vous n'appelez donc presque jamais `fetch` directement : vous utilisez l'objet `api`.

### Le DOM et les événements

Le **DOM** est la représentation de la page sous forme d'arbre d'éléments manipulables. Sans React, on écrirait `document.getElementById(...)` et on modifierait la page à la main. React s'en charge : vous décrivez l'état voulu, React met le DOM à jour.

## React : construire l'interface avec des composants

### Qu'est-ce qu'un composant ?

Un composant est une fonction JavaScript qui retourne du JSX. Il peut recevoir des données (**props**) et gérer un état interne (**state**).

```jsx
function Badge({ ton, children }) {
  return <span className={`badge badge-${ton}`}>{children}</span>;
}
```

```jsx
<Badge ton="vert">En stock</Badge>
```

::: analogie Les briques Lego
Un composant est une brique : vous la fabriquez une fois, puis vous la réutilisez partout. Les **props** sont les tenons : elles permettent d'emboîter les briques et de leur donner des caractéristiques différentes (une brique rouge, une brique bleue).
:::

### JSX : du HTML dans du JavaScript

JSX permet d'écrire la structure au milieu du code. Trois règles :

1. Une expression JavaScript se place entre accolades : `{utilisateur.email}`.
2. Un attribut de classe s'écrit `className`.
3. Un composant doit retourner **un seul élément racine** (ou un fragment `<>...</>`).

### Le state : la mémoire du composant

```jsx
const [form, setForm] = useState(FORM_INITIAL);
```

`useState` retourne deux choses : la valeur actuelle (`form`) et une fonction pour la changer (`setForm`). **Chaque appel à `setForm` provoque un nouveau rendu** du composant avec la nouvelle valeur.

::: attention Ne modifiez jamais l'état directement
`form.email = 'x'` ne déclenche aucun rendu et peut créer des bugs invisibles. Il faut toujours passer par la fonction : `setForm({ ...form, email: 'x' })`. Le `...` copie l'ancien objet pour n'en changer qu'un champ.
:::

### `useEffect` : réagir au montage

```jsx
useEffect(() => {
  charger();
}, []);
```

Le tableau final s'appelle les **dépendances**. Vide (`[]`), l'effet s'exécute une seule fois, après le premier affichage : c'est l'endroit idéal pour charger les données.

::: piege La boucle infinie
Si vous mettez `form` dans les dépendances d'un `useEffect` qui appelle `setForm`, l'effet se relance à chaque modification, qui modifie l'état, qui relance l'effet… C'est une boucle infinie. Le tableau vide évite ce piège pour un chargement initial.
:::

### Les hooks utilisés dans le projet

| Hook | Rôle | Exemple dans le projet |
|---|---|---|
| `useState` | Mémoriser une valeur entre deux rendus | Formulaire, liste, message |
| `useEffect` | Exécuter du code après le rendu | Charger les données au montage |
| `useContext` | Lire une valeur partagée | Utilisateur connecté (`AuthContext`) |
| `useMemo` | Recalculer seulement si nécessaire | Listes filtrées coûteuses |
| `useCallback` | Stabiliser une fonction | Gestionnaires passés aux enfants |
| `useRef` | Garder une valeur sans re-rendu | Référence à un élément, verrou |

### Le rendu conditionnel et les listes

```jsx
{erreur && <Alert type="erreur">{erreur}</Alert>}

{utilisateurs.map((u) => (
  <tr key={u.id}>
    <td>{u.email}</td>
  </tr>
))}
```

`condition && élément` affiche l'élément seulement si la condition est vraie. Pour une liste, `map` construit les lignes et `key` donne à React une identité stable pour chaque ligne ; sans `key`, React peut mal réutiliser les éléments.

### Les props : descendre des données

```jsx
<PageHeader titre="Référentiels" sousTitre="Gestion des entités.">
  <button className="btn">Excel</button>
</PageHeader>
```

Ici, `titre` et `sousTitre` sont des props, et le bouton est passé comme `children`. Un composant peut ainsi rester générique tout en acceptant du contenu.

### Le routeur : plusieurs pages, une seule application

```jsx
<Routes>
  <Route path="/login" element={<Login />} />
  <Route element={<Protege><Layout /></Protege>}>
    <Route path="/" element={<Dashboard />} />
    <Route path="/entrees" element={<Entrees />} />
  </Route>
</Routes>
```

React Router associe une URL à un composant. La route parente `Layout` affiche la barre latérale, et le composant enfant s'affiche dans son `Outlet`. Passer d'une page à l'autre ne recharge pas le navigateur : c'est une **application à page unique** (SPA).

### Les formulaires contrôlés

```jsx
<input
  value={form.email}
  onChange={(e) => changer('email', e.target.value)}
/>
```

La valeur affichée vient de l'état React, et chaque frappe met l'état à jour. On appelle cela un **champ contrôlé** : React est la source de vérité, ce qui facilite la validation et la réinitialisation.

::: astuce Comment lire une page React
Cherchez d'abord les `useState` : ils indiquent ce que la page mémorise. Puis les `useEffect` : ils indiquent ce qu'elle charge. Enfin le `return` : il montre ce qui est affiché. Cette grille de lecture fonctionne sur les douze pages du projet.
:::

## Vite : le serveur de développement

Vite est l'outil qui fait tourner le frontend pendant le développement. Il fait trois choses :

1. **Serveur local** : il sert l'application sur `http://localhost:3000`.
2. **Compilation à la volée** : il transforme le JSX en JavaScript compréhensible par le navigateur.
3. **Rechargement instantané** (HMR) : quand vous modifiez un fichier, la page se met à jour sans perdre l'état.

```javascript
// vite.config.js
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
});
```

Le **proxy** est essentiel : le navigateur croit appeler `localhost:3000/api/...`, et Vite transmet à Django sur le port 8000. Cela évite les problèmes de cookies et de CORS en développement.

::: note Vite et la production
En production, on lance `npm run build` : Vite produit un dossier `dist/` contenant des fichiers HTML, CSS et JavaScript optimisés. Un serveur web (Nginx, Apache) sert ce dossier, et l'API Django tourne séparément.
:::

## Node.js et npm : la boîte à outils du frontend

**Node.js** est un environnement qui permet d'exécuter JavaScript hors du navigateur. Il ne sert pas à faire tourner l'application en production ici, mais à exécuter les outils de développement (Vite).

**npm** (Node Package Manager) installe les **dépendances** listées dans `package.json`.

```json
{
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.26.2"
  }
}
```

| Élément | Rôle |
|---|---|
| `package.json` | La liste des dépendances et des commandes |
| `package-lock.json` | Les versions exactes installées (reproductibilité) |
| `node_modules/` | Le code téléchargé des dépendances (jamais versionné) |
| `npm install` | Télécharge les dépendances |
| `npm run dev` | Lance Vite |

::: analogie La liste de courses
`package.json` est votre liste de courses (« react 18, vite 5 »). `npm install` fait les courses et remplit le garde-manger `node_modules`. `package-lock.json` est le ticket de caisse détaillé : il garantit que tout le monde achète exactement les mêmes versions.
:::

## Ce qu'il faut retenir

::: def Les cinq idées du chapitre
1. Le Web repose sur un échange **requête / réponse** entre un client et un serveur, en HTTP, avec des données en **JSON**.
2. **HTML** structure, **CSS** habille, **JavaScript** anime : trois rôles distincts.
3. **React** découpe l'interface en composants, avec des **props** (données reçues) et un **state** (mémoire locale).
4. **Vite** sert et compile le frontend ; son **proxy** relie `/api` à Django.
5. Une session est un **cookie** ; le **CSRF** protège les écritures ; le **CORS** autorise les origines.
:::
