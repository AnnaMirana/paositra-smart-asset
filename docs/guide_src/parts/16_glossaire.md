# Glossaire

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Pouvoir définir chaque terme du projet en une phrase, sans hésitation. Le glossaire est classé par thème, puis alphabétique. Les termes marqués <em>métier</em> sont propres à Paositra ; les autres viennent du web et de Django.</p></div>
:::

## Le vocabulaire métier

| Terme | Définition | Où le voir |
|---|---|---|
| **Article** | Exemplaire physique suivi individuellement (un ordinateur précis, pas « les ordinateurs »). Il a un statut et une entité détentrice. | `models.py`, `Article` |
| **Article individualisé** | Article suivi un par un, parce que son type a `gestion_individuelle=True`. On connaît son numéro de série, son QR code, son détenteur. | `TypeArticle.gestion_individuelle` |
| **Autorisation** | Décision de l'autorité compétente sur une ligne : elle accorde une quantité, éventuellement inférieure à la demande. Elle **réserve** sans retirer du stock. | `services.autoriser_ligne` |
| **Autorité** | Personne qui décide : DG, DGA ou Directeur DSID. Elle est choisie **une fois** pour tout le bon par l'agent DSID. | `BonSortie.autorite_choisie` |
| **Bon de sortie (BS)** | Demande formelle de retirer du matériel du CAME. Il porte des lignes, un statut et un circuit d'approbation. | `models.py`, `BonSortie` |
| **CAME** | Structure qui détient le stock central, réceptionne les entrées et remet physiquement le matériel. | `Entite` de type `depot`, rôle `agent_came` |
| **Clôture** | Abandon officiel du reliquat non livré d'un bon, avec un motif. Exige aussi les preuves signées de toutes les sorties déjà effectuées. Les lignes concernées passent à `cloturee`. | `services.cloturer_reliquat` |
| **Demandeur** | Utilisateur qui crée et soumet un bon pour son entité. Il ne voit que les données de son entité. | rôle `demandeur` |
| **DSID** | Direction qui instruit la demande. L'agent DSID choisit l'autorité ; le Directeur DSID peut lui-même autoriser. | rôles `agent_dsid`, `directeur_dsid` |
| **Entité** | Structure de Paositra : direction, agence ou dépôt (dont le CAME). Remplace l'ancienne notion de « direction ». | `models.py`, `Entite` |
| **Entrée** | Opération d'approvisionnement (achat ou don), avec un fournisseur pour un achat. Elle ne crédite le stock qu'après réception. | `Entree` |
| **État de ligne** | Situation d'une ligne de bon : demandée, validée, refusée, partiellement sortie, sortie, clôturée. Les états `autorisee` et `rejetee` ne servent plus qu'à l'historique. | `LigneBSortie.etat_ligne` |
| **Gestion individuelle** | Mode de suivi où chaque exemplaire est un `Article`. Sinon, le suivi se fait par quantité. | `TypeArticle.gestion_individuelle` |
| **Justificatif / preuve signée** | Document signé prouvant la remise physique. Téléversé après la sortie ; son absence bloque la clôture du reliquat. | `Sortie.document_livraison`, `preuves_manquantes` |
| **Ligne de bon** | Une demande pour un type d'article et une quantité. Les décisions se prennent ligne par ligne. | `LigneBSortie` |
| **Ligne d'entrée** | Une quantité attendue pour un type lors d'une entrée, avec la quantité réellement reçue après confirmation. | `LigneEntree` |
| **Mouvement** | Écriture d'historique : entrée, sortie, retour, réparation, perte, correction… Il ne se supprime pas. | `Mouvement` |
| **Réception** | Confirmation par le CAME de ce qui est réellement arrivé. C'est elle qui crédite le stock. | `services.confirmer_reception_entree` |
| **Référentiel** | Donnée de base réutilisée : catégories, types d'articles, entités, fournisseurs. | `Referentiels.jsx` |
| **Reliquat** | Quantité autorisée mais jamais livrée. Elle reste réservée jusqu'à une nouvelle sortie ou une clôture. | statut `partiellement_sorti` |
| **Réparation** | Dossier de suivi d'un article envoyé chez un prestataire. Elle peut partir du stock CAME ou d'un article détenu, et finir par un retour au CAME ou une reprise directe par l'entité. | `Reparation` |
| **Reprise directe / restitution** | Issue d'une réparation où l'article retourne chez son entité d'origine sans repasser par le stock du CAME. Tracée par l'état `restituee_entite` et le mouvement `restitution`. | `services.restituer_a_entite` |
| **Entité d'origine** | Entité qui détenait un article avant son envoi en réparation. Vide pour un article du stock CAME ; obligatoire pour une reprise directe. | `Reparation.entite_origine` |
| **Expiration effective** | Date d'expiration retenue pour un exemplaire : la sienne si elle existe, sinon celle de son type. | `Article.date_expiration_effective` |
| **Réservation** | Quantité autorisée mais pas encore livrée. Elle réduit le stock **disponible**, pas le stock physique. | calcul dans `services.py` |
| **Sortie** | Remise physique réelle par le CAME. Elle décrémente le stock et crée les mouvements. | `Sortie`, `LigneSortie` |
| **Sortie partielle** | Remise d'une quantité inférieure à l'autorisée. La ligne et le bon restent ouverts pour le reliquat. | `services.effectuer_sortie` |
| **Stock physique** | Quantité réellement présente au CAME. | `TypeArticle.quantite_stock`, fonction `stock_disponible()` |
| **Stock réservé** | Somme des quantités autorisées non encore livrées. | fonction `stock_reserve()` |
| **Stock disponible pour autorisation** | Physique moins réservé : ce que l'autorité peut encore accorder. À ne pas confondre avec `stock_disponible()`, qui renvoie le physique. | fonction `stock_disponible_pour_autorisation()` |
| **Type d'article** | Modèle de matériel (marque, caractéristiques, catégorie, nature). Les exemplaires en héritent. | `TypeArticle` |

## Les rôles en un tableau

| Rôle (code) | Ce qu'il peut faire | Ce qu'il ne peut pas |
|---|---|---|
| `admin` | Comptes, référentiels, consultation, plupart des opérations | Choisir l'autorité ou décider à la place de l'autorité |
| `demandeur` | Créer et soumettre ses bons, voir son entité, déposer une preuve | Voir les autres entités, autoriser, sortir |
| `agent_direction` | Comme le demandeur, pour son entité | Autoriser, sortir, administrer |
| `agent_dsid` | Choisir l'autorité, consulter les bons | Autoriser à la place de l'autorité |
| `dg`, `dga`, `directeur_dsid` | Autoriser les lignes quand ils sont l'autorité choisie | Choisir l'autorité, effectuer la sortie |
| `agent_came` | Réceptionner, sortir, clôturer, gérer les réparations | Créer un bon, autoriser |
| `agent_maintenance` | Suivre les réparations | Réceptionner, autoriser, sortir |
| `auditeur` | Consulter | Modifier |

::: note Le rôle n'est pas le seul contrôle
Un rôle autorisé ne suffit pas toujours : il faut aussi être **l'autorité choisie** sur ce bon, ou être rattaché à **la bonne entité**. Le rôle ouvre la porte ; les données et le workflow disent si l'action précise est permise.
:::

## Le vocabulaire du web

| Terme | Définition simple |
|---|---|
| **API** | Ensemble d'URL que le frontend appelle pour lire ou modifier des données. |
| **REST** | Style d'API où chaque ressource a une URL et où les méthodes HTTP expriment l'action. |
| **HTTP** | Protocole de communication du web : une requête, une réponse, un code. |
| **JSON** | Format texte pour échanger des données (`{"nom": "..."}`). |
| **Endpoint** | Une URL précise de l'API, par exemple `/api/bons-sortie/`. |
| **Requête / réponse** | Ce que le client envoie, ce que le serveur renvoie. |
| **Code HTTP** | Nombre qui résume le résultat : `200` OK, `201` créé, `400` données invalides, `403` interdit, `404` introuvable, `409` conflit. |
| **SPA** | Application d'une seule page : React change l'écran sans recharger la page. |
| **Composant** | Morceau d'interface réutilisable (un bouton, une carte, une page). |
| **Props** | Valeurs qu'un composant reçoit de son parent. |
| **État (state)** | Données internes d'un composant qui peuvent changer et provoquer un réaffichage. |
| **Hook** | Fonction React qui ajoute une capacité à un composant (`useState`, `useEffect`, `useLoad`). |
| **Proxy Vite** | Redirection locale de `/api` vers Django (`127.0.0.1:8000`). |
| **CORS** | Règle du navigateur qui limite la lecture des réponses entre origines différentes. |
| **CSRF** | Attaque où un site tiers fait agir l'utilisateur avec sa session ; le jeton CSRF l'empêche. |
| **Cookie** | Petite donnée stockée par le navigateur ; ici, la session et le jeton CSRF. |
| **Session** | Mémoire serveur de l'utilisateur connecté, identifiée par un cookie. |
| **Middleware** | Fonction Django qui s'exécute autour de chaque requête ; ici, le blocage du mot de passe temporaire. |
| **SPA / SSR** | SPA : rendu dans le navigateur. SSR : rendu sur le serveur. Ce projet est une SPA. |

## Le vocabulaire Django et base de données

| Terme | Définition simple |
|---|---|
| **Django** | Framework web Python qui fournit ORM, admin, authentification, migrations. |
| **DRF** | Django REST Framework : sérializers, vues API, filtres, codes HTTP. |
| **ORM** | Traduction des objets Python en SQL, sans écrire les requêtes à la main. |
| **Modèle** | Classe Python qui décrit une table (`Article`, `BonSortie`…). |
| **Champ** | Colonne d'une table (`quantite`, `statut`…). |
| **Clé étrangère** | Champ qui pointe vers une ligne d'une autre table (`bon_sortie_id`). |
| **Migration** | Fichier qui décrit une évolution de la base ; `migrate` l'applique. |
| **Queryset** | Ensemble de lignes préparé par l'ORM, filtrable et pas encore exécuté. |
| **Serializer** | Classe DRF qui convertit objets ↔ JSON et valide les données reçues. |
| **ViewSet** | Classe DRF qui regroupe les actions CRUD et les actions personnalisées. |
| **Transaction** | Groupe d'écritures tout-ou-rien (`transaction.atomic`). |
| **Verrou de ligne** | Blocage temporaire d'une ligne pendant une transaction (`select_for_update`). |
| **`PROTECT`** | Empêche la suppression d'une ligne référencée (un type utilisé ne peut pas être supprimé). |
| **`CASCADE`** | Supprime les enfants avec le parent (les lignes d'un bon supprimé). |
| **Contrainte** | Règle imposée par la base : unicité, fournisseur obligatoire pour un achat… |
| **Index** | Structure qui accélère certaines recherches. |
| **`venv`** | Environnement Python isolé, avec ses propres bibliothèques. |
| **`.env`** | Fichier local des secrets (base, e-mail, clé Django), exclu de Git. |
| **`requirements.txt`** | Liste des bibliothèques Python et de leurs versions. |
| **`npm`** | Gestionnaire de paquets JavaScript. |
| **`node_modules`** | Dossier des bibliothèques JavaScript installées. |
| **Build** | Version optimisée du frontend, générée par `npm run build`. |
| **`pg_dump`** | Commande PostgreSQL qui crée une sauvegarde de la base. |

## Les sigles

| Sigle | Signification |
|---|---|
| **BS** | Bon de sortie |
| **CAME** | Centre d'Approvisionnement et de Maintenance des Équipements (structure qui détient le stock) |
| **DG / DGA** | Directeur Général / Directeur Général Adjoint |
| **DSID** | Direction des Systèmes d'Information et du Digital |
| **DCA** | Ancienne étape de validation, conservée seulement pour l'historique |
| **DRF** | Django REST Framework |
| **MCD** | Modèle conceptuel de données |
| **SPA** | Single Page Application |
| **CSRF** | Cross-Site Request Forgery |
| **CORS** | Cross-Origin Resource Sharing |
| **HSTS** | HTTP Strict Transport Security (force HTTPS) |
| **JWT** | JSON Web Token (non utilisé ici) |

::: piege Trois confusions fréquentes
1. **Réservé** n'est pas **sorti** : réserver ne diminue pas le stock physique.
2. **Réceptionner** n'est pas **créer une entrée** : la création est théorique, la réception crédite le stock.
3. **Rôle autorisé** n'est pas **droit sur cet objet** : il faut aussi la bonne entité ou être l'autorité choisie.
:::
