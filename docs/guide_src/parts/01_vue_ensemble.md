# Vue d'ensemble : ce que fait le projet

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Comprendre en quelques pages pourquoi le logiciel existe, quel problème il résout, qui l'utilise et comment ses grandes pièces s'assemblent. C'est le chapitre à relire la veille de la soutenance : il donne la vision d'ensemble, celle que le jury attend en premier.</p></div>
:::

## Le problème de départ

Paositra Malagasy est l'entreprise postale de Madagascar. Elle réceptionne du matériel — ordinateurs, imprimantes, consommables, mais aussi licences et abonnements logiciels —, le stocke dans un magasin central appelé **CAM** (centre d'approvisionnement et de matériel), puis le distribue aux différentes directions qui en font la demande.

Avant le logiciel, ce suivi se fait souvent avec des registres papier, des fichiers Excel séparés et des échanges de messages. Cette organisation fonctionne… jusqu'au jour où quelqu'un pose une question simple : « Où est passé l'ordinateur portable HP arrivé en mars ? »

Sans système central, quatre problèmes apparaissent :

| Problème | Conséquence concrète |
|---|---|
| Le stock est calculé à la main | Erreurs de comptage, stock théorique différent du stock réel |
| Les sorties ne sont pas toujours tracées | On ne sait pas qui a reçu quoi, ni quand |
| Les corrections effacent l'historique | Impossible de savoir ce qui s'est réellement passé |
| Les responsabilités sont floues | Personne ne peut dire qui a autorisé une sortie |

::: analogie Le carnet de la bibliothèque
Imaginez une bibliothèque où l'on note les prêts sur un cahier, sans jamais barrer les lignes : au bout de six mois, le cahier est illisible. Le logiciel remplace le cahier par un registre numérique où **chaque ligne reste, même quand elle est corrigée**. On peut toujours reconstituer l'histoire.
:::

## La solution en une phrase

**PAOSITRA SMART ASSET est une application web qui suit chaque produit depuis son arrivée au CAM jusqu'à sa fin d'utilisation, en enregistrant qui a fait quoi, quand, et avec quelle autorisation.**

Sept capacités concrètes découlent de cette phrase :

1. **Référencer** les produits (catégories, types d'articles, fournisseurs, entités).
2. **Enregistrer les entrées** de matériel et **confirmer leur réception** ligne par ligne, avec un document justificatif.
3. **Tenir un stock central** au CAM, avec une distinction entre stock physique, stock réservé et stock disponible.
4. **Faire circuler une demande de sortie** (le « bon de sortie ») dans un circuit d'autorisation à plusieurs acteurs.
5. **Exécuter la sortie physique** : le magasinier CAME choisit les articles réellement remis, imprime un bon signé, et le stock diminue.
6. **Suivre les articles individuels** (numéro de série, clé de licence, entité qui les détient) et leur cycle de vie : en stock, sorti, en réparation, hors service.
7. **Tracer tous les mouvements** dans un journal immuable, y compris les corrections et les retours.

## Qui utilise le logiciel ?

Le projet distingue les **comptes** (la personne qui se connecte) et les **rôles** (ce qu'elle a le droit de faire). Un compte a un seul rôle. Voici les rôles actifs du système :

| Rôle | Ce qu'il fait dans le logiciel |
|---|---|
| **Administrateur** (`admin`) | Gère les comptes utilisateurs et les référentiels (entités, catégories, types, fournisseurs) |
| **Agent DSID** (`agent_dsid`) | Crée et fait avancer les bons de sortie ; choisit l'autorité compétente ; peut enregistrer des entrées |
| **Agent CAME** (`agent_came`) | Confirme la réception des entrées, effectue les sorties physiques, gère les réparations et remet les articles en stock |
| **Demandeur** (`demandeur`) | Crée les demandes de sortie pour son entité et suit leur avancement |
| **Agent de direction** (`agent_direction`) | Même chose, côté direction (création de demandes) |
| **DG, DGA, Directeur DSID** | Autorisation : acceptent, réduisent ou refusent les quantités demandées |
| **Agent de maintenance** (`agent_maintenance`) | Envoie un article en réparation (stock CAME ou détenu), clôture la réparation, le remet au CAME ou le restitue à l'entité d'origine |
| **Auditeur** (`auditeur`) | Consulte les données et les mouvements, sans modifier |
| **Agent de validation** (`agent_validation`) | Ancien rôle du circuit DCA, conservé pour l'historique, sans pouvoir actif |

::: note Pourquoi un rôle « ancien agent de validation » ?
Les comptes existants ne sont jamais supprimés : si un rôle disparaît du circuit, on garde sa trace pour ne pas casser l'historique. C'est la même philosophie que pour les données : on n'efface pas, on désactive ou on marque.
:::

## Le vocabulaire minimal

Avant d'entrer dans le code, six mots suffisent :

| Mot | Sens dans ce projet | Analogie |
|---|---|---|
| **Article** | Un exemplaire physique identifié (un PC précis, avec son numéro de série) | Un livre avec son code-barres |
| **Type d'article** | Le modèle générique (par exemple « Ordinateur portable HP ») | Le titre du livre, indépendamment des exemplaires |
| **Entrée** | La réception d'une livraison au CAM, avec ses lignes | Le bordereau de livraison du fournisseur |
| **Bon de sortie** | La demande de sortie d'une entité, qui suit un circuit d'autorisation | Une commande de lecture à valider |
| **Sortie physique** | La remise effective du matériel par le CAME, contre signature | Le prêt réel, quand le lecteur repart avec le livre |
| **Mouvement** | La trace unitaire d'un changement de stock (entrée, sortie, retour…) | La ligne du registre, écrite au stylo |

## L'architecture globale

Le projet est construit en **deux applications séparées qui discutent par messages** : une application dans le navigateur (le frontend, en React) et une application sur le serveur (le backend, en Django). Elles ne partagent pas de mémoire : elles s'échangent des messages textuels au format JSON, en respectant le protocole HTTP.

::: raw
<div class="diagram">
<svg viewBox="0 0 760 350" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">
  <defs>
    <marker id="fleche" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#1f4e79"/>
    </marker>
    <marker id="flecheGrise" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8"/>
    </marker>
  </defs>

  <text x="380" y="18" text-anchor="middle" font-size="12" font-weight="bold" fill="#17365d">Architecture en quatre couches</text>

  <rect x="15" y="35" width="160" height="70" rx="6" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="95" y="58" text-anchor="middle" font-size="11" font-weight="bold" fill="#0c4a6e">Navigateur</text>
  <text x="95" y="74" text-anchor="middle" font-size="9" fill="#0c4a6e">React + Vite</text>
  <text x="95" y="88" text-anchor="middle" font-size="9" fill="#0c4a6e">12 pages, 5 composants</text>

  <line x1="178" y1="70" x2="201" y2="70" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#fleche)"/>
  <line x1="201" y1="70" x2="178" y2="70" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#fleche)"/>
  <text x="190" y="58" text-anchor="middle" font-size="8" fill="#334155">HTTP</text>
  <text x="190" y="90" text-anchor="middle" font-size="8" fill="#334155">JSON</text>

  <rect x="205" y="35" width="160" height="70" rx="6" fill="#dcfce7" stroke="#16a34a"/>
  <text x="285" y="58" text-anchor="middle" font-size="11" font-weight="bold" fill="#14532d">Django + DRF</text>
  <text x="285" y="74" text-anchor="middle" font-size="9" fill="#14532d">vues, serializers</text>
  <text x="285" y="88" text-anchor="middle" font-size="9" fill="#14532d">règles métier (services)</text>

  <line x1="368" y1="70" x2="391" y2="70" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#fleche)"/>
  <text x="380" y="58" text-anchor="middle" font-size="8" fill="#334155">ORM</text>

  <rect x="395" y="35" width="150" height="70" rx="6" fill="#fef3c7" stroke="#d97706"/>
  <text x="470" y="58" text-anchor="middle" font-size="11" font-weight="bold" fill="#78350f">Django ORM</text>
  <text x="470" y="74" text-anchor="middle" font-size="9" fill="#78350f">traduit les objets</text>
  <text x="470" y="88" text-anchor="middle" font-size="9" fill="#78350f">en requêtes SQL</text>

  <line x1="548" y1="70" x2="571" y2="70" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#fleche)"/>
  <text x="560" y="58" text-anchor="middle" font-size="8" fill="#334155">SQL</text>

  <rect x="575" y="35" width="170" height="70" rx="6" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="660" y="58" text-anchor="middle" font-size="11" font-weight="bold" fill="#4c1d95">PostgreSQL</text>
  <text x="660" y="74" text-anchor="middle" font-size="9" fill="#4c1d95">base de données</text>
  <text x="660" y="88" text-anchor="middle" font-size="9" fill="#4c1d95">15 tables</text>

  <text x="95" y="130" text-anchor="middle" font-size="8.6" fill="#475569">Ce que voit l'utilisateur :</text>
  <text x="95" y="144" text-anchor="middle" font-size="8.6" fill="#475569">pages, boutons, tableaux,</text>
  <text x="95" y="158" text-anchor="middle" font-size="8.6" fill="#475569">formulaires, messages d'erreur</text>

  <text x="285" y="130" text-anchor="middle" font-size="8.6" fill="#475569">Le cerveau :</text>
  <text x="285" y="144" text-anchor="middle" font-size="8.6" fill="#475569">vérifie les droits, applique les règles,</text>
  <text x="285" y="158" text-anchor="middle" font-size="8.6" fill="#475569">calcule le stock, écrit l'historique</text>

  <text x="470" y="130" text-anchor="middle" font-size="8.6" fill="#475569">Le traducteur :</text>
  <text x="470" y="144" text-anchor="middle" font-size="8.6" fill="#475569">Python d'un côté,</text>
  <text x="470" y="158" text-anchor="middle" font-size="8.6" fill="#475569">tables SQL de l'autre</text>

  <text x="660" y="130" text-anchor="middle" font-size="8.6" fill="#475569">La mémoire durable :</text>
  <text x="660" y="144" text-anchor="middle" font-size="8.6" fill="#475569">les données survivent</text>
  <text x="660" y="158" text-anchor="middle" font-size="8.6" fill="#475569">à l'extinction du serveur</text>

  <rect x="15" y="185" width="360" height="60" rx="6" fill="#f8fafc" stroke="#cbd5e1"/>
  <text x="195" y="207" text-anchor="middle" font-size="10" font-weight="bold" fill="#334155">Fichiers media (stockage disque)</text>
  <text x="195" y="223" text-anchor="middle" font-size="8.6" fill="#475569">documents d'entrée, preuves de livraison,</text>
  <text x="195" y="236" text-anchor="middle" font-size="8.6" fill="#475569">bons de sortie PDF générés</text>
  <line x1="285" y1="182" x2="285" y2="110" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#flecheGrise)"/>

  <rect x="395" y="185" width="350" height="60" rx="6" fill="#f8fafc" stroke="#cbd5e1"/>
  <text x="570" y="207" text-anchor="middle" font-size="10" font-weight="bold" fill="#334155">Serveur e-mail SMTP</text>
  <text x="570" y="223" text-anchor="middle" font-size="8.6" fill="#475569">envoi des identifiants de connexion</text>
  <text x="570" y="236" text-anchor="middle" font-size="8.6" fill="#475569">et des mots de passe temporaires</text>
  <line x1="330" y1="35" x2="450" y2="182" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#flecheGrise)"/>

  <text x="380" y="285" text-anchor="middle" font-size="9" fill="#64748b">Une seule base de données, PostgreSQL, dès le premier jour de développement.</text>
  <text x="380" y="302" text-anchor="middle" font-size="9" fill="#64748b">Le frontend ne parle jamais directement à la base : il passe toujours par l'API.</text>
  <text x="380" y="325" text-anchor="middle" font-size="9.4" font-weight="bold" fill="#17365d">React &#8594; API HTTP &#8594; Django + DRF &#8594; ORM &#8594; PostgreSQL</text>
</svg>
<div class="legende">Schéma 1.1 — Les couches du système et leurs responsabilités.</div>
</div>
:::

### Pourquoi séparer le frontend et le backend ?

::: analogie Le restaurant
Le **frontend** est la salle du restaurant : la carte, les tables, la présentation des plats. Le **backend** est la cuisine : il connaît les recettes, les stocks d'ingrédients et les règles d'hygiène. Un client ne va pas fouiller dans la cuisine : il passe commande au serveur, qui transmet un message clair. Cette séparation permet de changer la décoration de la salle (l'interface) sans reconstruire la cuisine, et de vérifier les commandes au même endroit.
:::

Concrètement, cette séparation apporte trois choses :

- **La sécurité** : les règles ne vivent pas dans le navigateur. Un utilisateur ne peut pas « bricoler » l'interface pour obtenir un droit qu'il n'a pas, car le serveur revalide tout.
- **La clarté** : l'interface s'occupe de l'affichage, le serveur s'occupe du métier. Chacun a un rôle unique.
- **L'évolutivité** : demain, une application mobile ou un tableau de bord externe pourraient utiliser la même API sans rien changer au backend.

### Le trajet d'une action, en résumé

Quand l'utilisatrice clique sur « Enregistrer », voici ce qui se passe, en cinq temps :

1. **React** met à jour l'écran et prépare un objet JavaScript, par exemple `{ quantite: 5 }`.
2. **Le client API** envoie cet objet à une adresse du backend, au format JSON, accompagné du cookie de session.
3. **Django** vérifie l'identité (session), les droits (rôle), puis **DRF** transforme le JSON en données Python validées.
4. **Les services** appliquent la règle métier dans une transaction : vérifier le stock, décrémenter, créer le mouvement, changer le statut.
5. **L'ORM** écrit en base. La réponse (succès ou erreur) revient en JSON ; React affiche un message ou met à jour le tableau.

::: astuce Le réflexe à avoir devant un bug
Demandez-vous toujours : « le problème est-il dans l'affichage (React), dans le transport (API), dans la règle (services) ou dans la donnée (base) ? » Cette question divise par deux le temps de recherche. Le chapitre 13 en fait une méthode complète.
:::

## Les quatre principes de conception

Ces principes reviennent partout dans le code. Les citer à l'oral montre que vous avez compris l'esprit du projet, pas seulement les fichiers.

### 1. Le serveur est l'autorité

L'interface masque les boutons non autorisés pour le confort, mais **chaque action est revalidée côté serveur**. Le fichier `frontend/src/lib/roles.js` le rappelle en commentaire : l'interface n'est qu'une aide visuelle. La vraie sécurité est dans `backend/inventaire/services.py` et dans les vues.

### 2. On ne supprime pas, on trace

Une correction ne remplace jamais l'ancienne valeur : elle ajoute une nouvelle donnée correcte, et l'ancienne est marquée comme erronée. Un mouvement de stock n'est jamais modifié ni supprimé. Cette règle est une décision validée du projet, pas un choix technique.

### 3. Toute opération qui écrit est transactionnelle

Une sortie de stock touche plusieurs tables : la ligne de sortie, le stock du type d'article, l'article, le mouvement, le bon. Si une étape échoue, **tout est annulé**. En base de données, cela s'appelle une transaction : « tout ou rien ».

::: analogie Le virement bancaire
Quand vous virez 100 euros, le compte source est débité et le compte destination est crédité. Il serait inacceptable que le débit passe et que le crédit échoue. La transaction garantit que les deux opérations réussissent ensemble, ou qu'aucune ne s'applique.
:::

### 4. Le stock a trois visages

Le mot « stock » cache trois notions différentes, souvent confondues :

- **Stock physique** : ce qui est réellement présent au CAM (`quantite_stock`).
- **Stock réservé** : ce qui est déjà autorisé mais pas encore remis (quantités autorisées moins quantités livrées).
- **Stock disponible pour autorisation** : stock physique moins stock réservé.

Cette distinction évite le scénario classique : deux directions demandent chacune 8 imprimantes alors qu'il n'y en a que 10. Le chapitre 2 explique le calcul en détail.

## Ce que le projet ne fait pas

Dire clairement ce qui est hors périmètre protège d'une question piège du type « pourquoi n'avez-vous pas fait X ? ».

| Hors périmètre | Raison |
|---|---|
| L'acceptation administrative des demandes | Le circuit administratif existe ailleurs ; le logiciel ne traite que les quantités confirmées |
| La compatibilité produit / équipement | Sujet métier distinct, non validé pour cette version |
| La suppression définitive de données | Contraire à l'exigence de traçabilité |
| Une application mobile | Le web responsive suffit pour le périmètre validé |
| L'inventaire physique complet avec écarts automatisés | Prévu dans la feuille de route, pas encore implémenté |

::: attention Formulation à retenir
« Ce n'est pas un oubli, c'est un choix de périmètre validé avec le maître de stage. Le système doit d'abord être fiable sur le cœur du flux : entrée, stock, sortie, traçabilité. »
:::

## Le projet en chiffres

| Élément | Nombre | Détail |
|---|---|---|
| Modèles de données | 15 | 14 entités métier + le modèle utilisateur personnalisé |
| Migrations | 18 | De la création initiale aux évolutions licences et maintenance |
| Écrans React | 12 | Connexion, changement de mot de passe, tableau de bord, entrées, bons de sortie, stock, articles, maintenance, mon stock, mouvements, référentiels, utilisateurs |
| Rôles actifs | 9 (+1 hérité) | Chaque rôle a un périmètre précis |
| Tests automatisés | 104 | Backend : règles métier, droits, API, authentification, isolation, parcours complet |
| Tables PostgreSQL | 15 | Plus les tables techniques de Django (sessions, permissions) |

## Le pitch de trente secondes

À l'oral, si l'on vous dit « présentez le projet en une minute », vous pouvez dire :

> « PAOSITRA SMART ASSET est une application web de gestion et de traçabilité des stocks pour Paositra Malagasy. Elle suit chaque produit depuis sa livraison au magasin central jusqu'à sa fin d'utilisation dans les directions. Le système gère les entrées avec réception confirmée, un stock central avec réserve et disponibilité, un circuit d'autorisation des sorties à plusieurs niveaux, la sortie physique avec bon signé, le suivi individuel des articles, les réparations et les retours. Il est construit avec React pour l'interface, Django et Django REST Framework pour le serveur, et PostgreSQL pour les données. Sa règle centrale est la traçabilité : aucune donnée n'est supprimée, chaque mouvement est conservé avec son auteur, sa date et son motif. »

::: astuce Entraînez-vous à voix haute
Chronométrez-vous. Si vous dépassez une minute, coupez la liste des fonctions et gardez : objectif, périmètre, technologies, principe de traçabilité. Les détails viendront avec les questions.
:::

## Ce qu'il faut retenir

::: def Les trois idées du chapitre
1. Le projet résout un problème de **confiance dans les données de stock** : savoir où est chaque produit et qui a fait quoi.
2. Il sépare **interface (React)** et **cerveau (Django)**, reliés par une **API HTTP en JSON**, avec **PostgreSQL** comme mémoire durable.
3. Quatre principes gouvernent le code : **autorité du serveur**, **traçabilité sans suppression**, **transactions**, **stock physique / réservé / disponible**.
:::
