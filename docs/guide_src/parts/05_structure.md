# La structure du projet, dossier par dossier

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Savoir où se trouve quoi, et pourquoi. Après ce chapitre, vous devriez pouvoir répondre à « où est la règle de stock ? », « où est la page des entrées ? », « où sont les migrations ? » sans chercher plus de dix secondes.</p></div>
:::

## L'arborescence générale

```text
PAOSITRA_SMART_ASSET_CORRIGE_LOT1/
├── backend/                  ← le serveur Django (Python)
├── frontend/                 ← l'application React (JavaScript)
├── docs/                     ← la documentation du projet
├── .gitignore                ← ce que Git ne doit jamais versionner
└── frontend.rar              ← archive de sauvegarde du frontend
```

Trois dossiers seulement portent du code exécutable : `backend`, `frontend`, et `docs` (scripts de génération de documents).

## Le dossier backend

```text
backend/
├── manage.py                          ← télécommande Django
├── requirements.txt                   ← dépendances Python
├── .env                               ← secrets locaux (non versionné)
├── .env.example                       ← modèle de configuration
├── config/                            ← le projet Django
│   ├── __init__.py
│   ├── settings.py                    ← tous les réglages
│   ├── settings_test.py               ← réglages et base dédiés aux tests
│   ├── urls.py                        ← routes principales
│   ├── wsgi.py                        ← interface serveur de production
│   └── asgi.py                        ← interface serveur asynchrone
├── inventaire/                        ← l'application métier
│   ├── models.py                      ← 15 modèles (tables)
│   ├── services.py                    ← toutes les règles métier
│   ├── serializers.py                 ← validation et traduction JSON
│   ├── views.py                       ← les guichets de l'API
│   ├── urls.py                        ← routes de l'API
│   ├── auth_api.py                    ← connexion, profil, mot de passe
│   ├── middleware.py                  ← changement de mot de passe obligatoire
│   ├── admin.py                       ← personnalisation de /admin/
│   ├── apps.py                        ← déclaration de l'application
│   ├── tests.py                       ← tests métier et API
│   ├── test_auth.py                   ← tests d'authentification
│   ├── test_parcours.py                ← parcours complet et isolation des directions
│   ├── migrations/                    ← l'histoire de la base (18 migrations)
│   └── management/commands/
│       └── nettoyer_donnees_demo.py   ← commande de nettoyage des données de test
├── media/                             ← fichiers téléversés (documents, preuves)
├── sauvegardes/                       ← sauvegardes de base (non versionnées)
└── purge_donnees_test.sql             ← script SQL de purge manuelle
```

### Les fichiers du projet Django

| Fichier | Rôle | Si on le supprime |
|---|---|---|
| `manage.py` | Point d'entrée de toutes les commandes | Plus aucune commande Django ne fonctionne |
| `config/settings.py` | Réglages : base, apps, sécurité, e-mail | Django ne démarre plus |
| `config/settings_test.py` | Base `paositra_test`, e-mails en mémoire, hachage rapide | Les tests utilisent la configuration de développement |
| `config/urls.py` | Routes principales | Plus d'accès à `/api/` ni à `/admin/` |
| `config/wsgi.py` | Point d'entrée pour un serveur de production | Le déploiement échoue |
| `config/asgi.py` | Point d'entrée asynchrone | Sans effet ici (non utilisé) |

### Les fichiers de l'application métier

| Fichier | Rôle | Taille approximative |
|---|---|---|
| `models.py` | Structure des données et contraintes | 400 lignes |
| `services.py` | Règles métier, transactions, stock | 660 lignes |
| `serializers.py` | Validation des entrées, format des sorties | 710 lignes |
| `views.py` | Endpoints, filtres par rôle, exports | 870 lignes |
| `urls.py` | Branchement des routes DRF | 60 lignes |
| `auth_api.py` | Connexion, profil, changement de mot de passe | 200 lignes |
| `middleware.py` | Blocage tant que le mot de passe temporaire n'est pas changé | 30 lignes |
| `admin.py` | Administration technique en lecture seule | 200 lignes |
| `tests.py` | 83 tests métier et API | 1 326 lignes |
| `test_auth.py` | 14 tests d'authentification | 522 lignes |
| `test_parcours.py` | 7 tests de parcours complet et d'isolation | 603 lignes |

::: note Pourquoi `services.py` séparé de `views.py` ?
Si toutes les règles vivaient dans les vues, elles seraient impossibles à réutiliser (par l'admin, par une commande, par un test) et difficiles à tester. Les services sont des fonctions Python pures, sans HTTP : on peut les appeler directement. C'est un choix d'architecture qui vous sera peut-être demandé à l'oral.
:::

### Le dossier des migrations

| Migration | Contenu |
|---|---|
| `0001_initial` | Création initiale des premières tables |
| `0002_typearticle` | Types d'articles |
| `0003_entree_ligneentree` | Entrées et lignes d'entrée |
| `0004_typearticle_gestion_individuelle` | Suivi individuel oui/non |
| `0005_...` | Utilisateurs, bons de sortie, interventions |
| `0006_...` | Entités remplacent les directions |
| `0007_...` | Référence d'opération sur les mouvements |
| `0008_documents_fichiers` | Téléversement de documents |
| `0009_...` | Mot de passe temporaire |
| `0010_fournisseur_optionnel_pour_don` | Fournisseur facultatif pour un don |
| `0011_achat_entree_exige_fournisseur` | Contrainte : achat ⇒ fournisseur |
| `0012_workflow_autorite_dsid` | Choix de l'autorité par le DSID |
| `0013_...` | Nouveaux statuts du bon de sortie |
| `0014_sorties_physiques_partielles` | Livraisons partielles |
| `0015_article_cle_licence...` | Statut d'article, réception, réparations |
| `0016_donnees_lot4` | Remplissage des données existantes |
| `0017_article_date_expiration` | Date d'expiration facultative par exemplaire (licence) |
| `0018_reparation_date_restitution_and_more` | Origine d'une réparation et restitution directe à l'entité |

### Les fichiers d'exploitation

| Fichier | Rôle |
|---|---|
| `requirements.txt` | Liste des dépendances Python avec versions |
| `.env.example` | Modèle des variables d'environnement (sans secrets) |
| `purge_donnees_test.sql` | Script SQL pour supprimer des données de test |
| `sauvegardes/*.dump` | Sauvegardes PostgreSQL (hors Git) |
| `backend/python` | Fichier vide, vestige d'une commande mal tapée ; sans effet, peut être supprimé |
| `media/` | Documents téléversés (entrées, bons, preuves), hors Git |

::: attention Ne versionnez jamais `media/` ni les `.dump`
Ils peuvent contenir des documents réels et des données personnelles. Le `.gitignore` les exclut déjà. Une sauvegarde se conserve sur un disque sécurisé, pas dans un dépôt Git.
:::

## Le dossier frontend

```text
frontend/
├── index.html                     ← page HTML minimale (conteneur React)
├── package.json                   ← dépendances et commandes npm
├── package-lock.json              ← versions exactes installées
├── vite.config.js                 ← port 3000 + proxy vers Django
├── public/
│   └── logo_paositra.png          ← logo statique
└── src/
    ├── main.jsx                   ← point de montage React
    ├── App.jsx                    ← routes et protection des pages
    ├── styles.css                 ← tout le style de l'application
    ├── api/
    │   ├── client.js              ← couche HTTP (fetch, CSRF, erreurs)
    │   └── index.js               ← objet `api` avec toutes les actions
    ├── auth/
    │   └── AuthContext.jsx        ← utilisateur connecté, login, logout
    ├── components/
    │   ├── ui.jsx                 ← briques d'interface réutilisables
    │   ├── Layout.jsx             ← barre latérale et contenu
    │   ├── LignesEditor.jsx       ← éditeur de lignes de produits
    │   └── Logo.jsx               ← logo dessiné en SVG
    ├── lib/
    │   ├── format.js              ← libellés, dates, listes
    │   ├── hooks.js               ← hook `useLoad` de chargement
    │   └── roles.js               ← aides d'affichage selon le rôle
    └── pages/
        ├── Login.jsx              ← connexion
        ├── ChangerMotDePasse.jsx  ← changement obligatoire
        ├── Dashboard.jsx          ← tableau de bord
        ├── Entrees.jsx            ← entrées et réception CAME
        ├── BonsSortie.jsx         ← circuit complet des bons
        ├── Stock.jsx              ← stock du CAM par type
        ├── Articles.jsx           ← articles individuels
        ├── Maintenance.jsx        ← réparations
        ├── MonStock.jsx           ← stock détenu par l'entité
        ├── Mouvements.jsx         ← journal des mouvements
        ├── Referentiels.jsx       ← entités, catégories, types, fournisseurs
        └── Utilisateurs.jsx       ← gestion des comptes (admin)
```

### Le rôle de chaque fichier frontend

| Fichier | Rôle | Analogie |
|---|---|---|
| `index.html` | Fournit le `<div id="root">` où React s'installe | Le cadre vide d'un tableau |
| `main.jsx` | Crée la racine React et monte `App` | Le clou qui accroche le tableau |
| `App.jsx` | Définit les URL et protège les pages | Le plan de circulation du bâtiment |
| `styles.css` | Toutes les classes visuelles | La peinture et le mobilier |
| `api/client.js` | Envoie les requêtes HTTP, gère CSRF et erreurs | Le service courrier |
| `api/index.js` | Liste les actions disponibles (`api.list`, `api.create`…) | L'annuaire des services |
| `auth/AuthContext.jsx` | Partage l'utilisateur connecté dans toute l'application | Le badge d'accès |
| `components/ui.jsx` | `Card`, `Alert`, `Field`, `Badge`, `Loading`… | Les meubles standard |
| `components/Layout.jsx` | Menu latéral + zone de contenu | Le hall d'entrée |
| `components/LignesEditor.jsx` | Ajout/suppression de lignes produit | Un formulaire dynamique réutilisable |
| `lib/format.js` | Traduit les codes en libellés français, formate les dates | Le traducteur d'affichage |
| `lib/hooks.js` | `useLoad` : charger des données avec état de chargement | Une recette de chargement |
| `lib/roles.js` | Petites fonctions `estCame(user)`, `peutAutoriser(user)`… | Des panneaux « accès réservé » |
| `pages/*.jsx` | Un écran = un fichier | Une salle du bâtiment |

::: note Pourquoi `ui.jsx` et non un dossier `components/ui/` ?
Pour un projet de cette taille, un seul fichier regroupant les petites briques évite d'avoir vingt fichiers de dix lignes. Si le projet grossit, on pourra scinder en `Card.jsx`, `Alert.jsx`, etc. Ce n'est pas une erreur d'architecture, c'est un choix de simplicité.
:::

## Les dépendances entre fichiers

::: raw
<div class="diagram">
<svg viewBox="0 0 760 330" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">
  <defs><marker id="f6" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b"/></marker></defs>

  <rect x="20" y="20" width="150" height="46" rx="5" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="95" y="40" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#0c4a6e">main.jsx</text>
  <text x="95" y="55" text-anchor="middle" font-size="7.8" fill="#0c4a6e">point de montage</text>

  <rect x="230" y="20" width="170" height="46" rx="5" fill="#dbeafe" stroke="#2563eb"/>
  <text x="315" y="40" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#1e3a8a">App.jsx</text>
  <text x="315" y="55" text-anchor="middle" font-size="7.8" fill="#1e3a8a">routes + protection</text>

  <rect x="460" y="20" width="150" height="46" rx="5" fill="#dcfce7" stroke="#16a34a"/>
  <text x="535" y="40" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#14532d">pages/*.jsx</text>
  <text x="535" y="55" text-anchor="middle" font-size="7.8" fill="#14532d">12 écrans</text>

  <rect x="460" y="115" width="150" height="46" rx="5" fill="#f3e8ff" stroke="#9333ea"/>
  <text x="535" y="135" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#581c87">lib/</text>
  <text x="535" y="150" text-anchor="middle" font-size="7.8" fill="#581c87">format, hooks, roles</text>

  <rect x="230" y="115" width="170" height="46" rx="5" fill="#fef3c7" stroke="#d97706"/>
  <text x="315" y="135" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#78350f">components/</text>
  <text x="315" y="150" text-anchor="middle" font-size="7.8" fill="#92400e">ui, Layout, LignesEditor</text>

  <rect x="20" y="115" width="150" height="46" rx="5" fill="#fce7f3" stroke="#db2777"/>
  <text x="95" y="135" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#831843">auth/</text>
  <text x="95" y="150" text-anchor="middle" font-size="7.8" fill="#831843">AuthContext</text>

  <rect x="20" y="220" width="150" height="46" rx="5" fill="#ffedd5" stroke="#ea580c"/>
  <text x="95" y="240" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#7c2d12">api/index.js</text>
  <text x="95" y="255" text-anchor="middle" font-size="7.8" fill="#9a3412">actions métier</text>

  <rect x="230" y="220" width="170" height="46" rx="5" fill="#fee2e2" stroke="#dc2626"/>
  <text x="315" y="240" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#7f1d1d">api/client.js</text>
  <text x="315" y="255" text-anchor="middle" font-size="7.8" fill="#991b1b">fetch + CSRF + erreurs</text>

  <rect x="470" y="220" width="270" height="46" rx="5" fill="#e2e8f0" stroke="#475569"/>
  <text x="605" y="240" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#1e293b">API Django (HTTP + JSON)</text>
  <text x="605" y="255" text-anchor="middle" font-size="7.8" fill="#334155">127.0.0.1:8000</text>

  <line x1="173" y1="43" x2="227" y2="43" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="403" y1="43" x2="457" y2="43" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="535" y1="69" x2="535" y2="112" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="457" y1="138" x2="403" y2="138" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="227" y1="138" x2="173" y2="138" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="95" y1="164" x2="95" y2="217" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="173" y1="243" x2="227" y2="243" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="403" y1="243" x2="467" y2="243" stroke="#64748b" stroke-width="1.3" marker-end="url(#f6)"/>
  <line x1="230" y1="138" x2="173" y2="232" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="4 3" marker-end="url(#f6)"/>

  <text x="380" y="305" text-anchor="middle" font-size="8.4" fill="#64748b">Toutes les pages passent par l'objet `api` ; personne n'appelle fetch directement.</text>
</svg>
<div class="legende">Schéma 5.1 — Qui utilise qui dans le frontend.</div>
</div>
:::

Côté backend, la chaîne est plus linéaire :

```text
urls.py  →  views.py  →  serializers.py  →  services.py  →  models.py  →  PostgreSQL
                ↑                                              ↑
             auth_api.py / middleware.py                  admin.py (accès technique)
```

| Fichier | Dépend de | Est utilisé par |
|---|---|---|
| `models.py` | Django ORM | tout le reste |
| `services.py` | `models.py` | `views.py`, `admin.py`, tests |
| `serializers.py` | `models.py`, DRF | `views.py` |
| `views.py` | `services.py`, `serializers.py` | `urls.py` |
| `urls.py` | `views.py` | `config/urls.py` |
| `auth_api.py` | `models.py`, Django auth | `urls.py` |
| `middleware.py` | session Django | toutes les requêtes |

::: astuce La règle de dépendance
Une couche ne doit dépendre que des couches inférieures : la vue peut appeler le service, mais le service ne doit jamais appeler la vue. Cette règle garantit que les règles métier restent testables et réutilisables. Si vous voyez un `import` de `views` dans `services.py`, c'est un signe de mauvaise architecture.
:::

## Les conventions de nommage

| Contexte | Convention | Exemple |
|---|---|---|
| Variables et fonctions Python | `snake_case` | `stock_disponible_pour_autorisation` |
| Classes Python | `PascalCase` | `BonSortieViewSet` |
| Variables et fonctions JavaScript | `camelCase` | `changerStatut`, `nomComplet` |
| Composants React | `PascalCase` | `LigneBSortie` |
| Champs d'API | `snake_case` | `quantite_demandee` |
| Fichiers de pages | `PascalCase.jsx` | `BonsSortie.jsx` |
| Fichiers utilitaires | `camelCase.js` | `format.js`, `hooks.js` |

::: note Pourquoi les champs restent en `snake_case` côté JavaScript ?
Parce que les noms de champs viennent du backend et du modèle de données. Les renommer côté frontend créerait une double nomenclature et des bugs de correspondance. On garde donc `quantite_demandee` partout, même si ce n'est pas la convention JavaScript.
:::

## Les cinq fichiers à connaître en priorité

Si vous ne devez retenir que cinq fichiers pour l'oral :

1. **`backend/inventaire/models.py`** : la structure des données, donc le cœur du métier.
2. **`backend/inventaire/services.py`** : les règles, les calculs de stock, les transactions.
3. **`backend/inventaire/views.py`** : les points d'entrée de l'API et les filtres par rôle.
4. **`frontend/src/App.jsx`** : la carte des écrans et la protection des routes.
5. **`frontend/src/pages/BonsSortie.jsx`** : le parcours métier le plus complet, de la création à la sortie physique.

::: astuce Comment naviguer vite dans VS Code
`Ctrl + P` ouvre un fichier par son nom. `Ctrl + Maj + F` cherche dans tout le projet. `F12` va à la définition d'une fonction. `Alt + ←` revient en arrière. Ces quatre raccourcis remplacent des heures de clics.
:::

## Ce qu'il faut retenir

::: def Les quatre idées du chapitre
1. Le projet a **trois zones** : `backend` (Django), `frontend` (React), `docs` (documentation).
2. Le backend suit une chaîne stricte : **urls → views → serializers → services → models → base**.
3. Le frontend suit une chaîne tout aussi stricte : **pages → api → client → HTTP**.
4. Cinq fichiers racontent l'essentiel : **models, services, views, App.jsx, BonsSortie.jsx**.
:::
