# 46 questions d'oral et réponses modèles

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Vous entraîner à répondre en 30 à 90 secondes, avec des phrases simples, un exemple concret et une limite honnête. Les réponses ci-dessous ne sont pas à réciter mot à mot : comprenez la structure, puis dites-la avec vos mots. Un jury préfère une réponse claire et nuancée à une liste de mots techniques.</p></div>
:::

::: astuce Comment utiliser ce chapitre
Lisez la question, répondez à voix haute, puis comparez. Si votre réponse contient un mot que vous ne pouvez pas définir, arrêtez-vous : ce mot est une prochaine révision. Les questions sont classées par thème, pas par difficulté.
:::

## Le projet et le besoin

### Question 1 — En une phrase, que fait PAOSITRA SMART ASSET ?

C'est une application de gestion du matériel informatique de Paositra Malagasy. Elle suit les entrées en stock, les demandes de sortie, les décisions d'autorisation, la remise physique par le CAME, les articles individualisés, les réparations, les licences et les justificatifs. L'objectif est de remplacer un suivi dispersé par un circuit traçable, avec des droits par rôle et un historique.

### Question 2 — Quel problème concret le projet résout-il ?

Trois problèmes : savoir **où est le matériel** (stock CAME, articles confiés aux entités), savoir **qui a décidé quoi** (DSID, autorité, CAME), et **prouver la remise** (bon signé, preuve). Sans outil, ces informations vivent dans des fichiers Excel ou des échanges, avec des risques de double sortie, de stock faux et de perte de justificatif.

### Question 3 — Qui utilise l'application et pour quoi faire ?

Un demandeur crée et soumet ses bons. L'agent DSID choisit l'autorité compétente. Le DG, le DGA ou le Directeur DSID autorise ligne par ligne. Le CAME réceptionne les entrées, effectue les sorties et dépose les preuves. La maintenance suit les réparations. L'administrateur gère les comptes et les référentiels. L'auditeur consulte. Chaque rôle voit un périmètre différent.

### Question 4 — Pourquoi avoir séparé les rôles à ce point ?

Parce que le circuit d'approbation doit être **authentique**. Si la même personne pouvait demander, autoriser et remettre, le contrôle interne n'existerait pas. La séparation permet aussi de limiter les données visibles : un demandeur ne voit que son entité. C'est le principe du moindre privilège.

### Question 5 — Quelle est la règle métier la plus importante ?

Une sortie physique ne diminue le stock qu'au moment de la **remise réelle** par le CAME. Avant, l'autorisation **réserve** la quantité sans la retirer. Cette distinction évite de promettre deux fois le même matériel tout en restant fidèle à la réalité physique.

### Question 6 — Qu'est-ce qui rend ce projet « métier » et pas seulement technique ?

Les règles ne sont pas de simples formulaires : quantités réservées, lignes refusées, sorties partielles, reliquats, articles individualisés, réparations, preuves. Le code doit respecter ces règles même si l'utilisateur passe par l'admin ou devine une URL. C'est pour cela que la logique est centralisée dans `services.py`.

## Architecture et technologies

### Question 7 — Pourquoi PostgreSQL plutôt que SQLite ?

Le projet a besoin de **verrous de lignes** (`select_for_update`) et d'accès concurrents fiables. Deux agents peuvent autoriser ou sortir en même temps ; il faut sérialiser les opérations sur le stock. SQLite est un fichier, plus simple, mais moins adapté aux écritures concurrentes et aux contraintes d'une vraie gestion.

### Question 8 — Pourquoi Django et Django REST Framework ?

Django fournit l'ORM, les migrations, l'authentification, les sessions, l'admin et la sécurité CSRF. DRF ajoute les serializers, les vues API, les filtres et les codes HTTP. C'est un socle mature, documenté et cohérent avec PostgreSQL. On évite d'écrire à la main ce que le framework fait déjà bien.

### Question 9 — Pourquoi React plutôt qu'un rendu Django classique ?

L'interface est un tableau de bord avec des rôles, des filtres, des formulaires et des mises à jour fréquentes. React permet de découper l'écran en composants, de gérer l'état et de recharger seulement les données utiles. Vite accélère le développement et le proxy `/api` évite les problèmes de CORS en local.

### Question 10 — Pourquoi une API REST ?

REST donne des URLs et des méthodes prévisibles (`GET`, `POST`, `PATCH`), des codes HTTP et des réponses JSON. Le frontend et le backend sont indépendants : on peut tester l'API avec DRF ou `curl`, et plus tard ajouter un autre client. C'est aussi plus simple à expliquer et à maintenir.

### Question 11 — Pourquoi `services.py` séparé de `views.py` ?

Les vues s'occupent du HTTP : lire la requête, vérifier le rôle, renvoyer une réponse. Les services s'occupent des **règles** : stock, transactions, workflow. Cette séparation permet de réutiliser la même règle dans l'API, l'admin et les tests. Si toutes les règles vivaient dans les vues, l'admin pourrait les contourner et les tests seraient fragiles.

### Question 12 — Que fait exactement `transaction.atomic` ?

Il enveloppe plusieurs écritures dans une seule transaction : soit tout réussit, soit tout est annulé. Par exemple, une sortie crée une `Sortie`, des `LigneSortie`, des `Mouvement` et met à jour le stock. Si une étape échoue, on ne doit pas garder une sortie à moitié écrite.

### Question 13 — À quoi sert `select_for_update` ?

Il pose un verrou sur une ligne pendant la transaction. Deux agents qui tentent d'autoriser ou de sortir le même type en même temps sont sérialisés : le second lit l'état mis à jour par le premier, au lieu de travailler sur une valeur périmée. C'est essentiel pour éviter la double réservation ou la double sortie.

### Question 14 — Pourquoi un modèle utilisateur personnalisé ?

Parce que les comptes ont des besoins propres : rôle, entité(s), indicateur `actif`, mot de passe temporaire et date d'expiration. `AbstractUser` fournit la base Django (username, mot de passe haché, permissions) et on ajoute les champs métier. On bénéficie de l'authentification standard sans la réécrire.

### Question 15 — Pourquoi `Entite` et non `Direction` ?

Paositra n'a pas seulement des directions : il y a des agences, des dépôts, dont le CAME. `Entite` est un référentiel plus général, avec un type (`direction`, `agence`, `depot`). Cela évite de créer une table différente pour chaque structure et permet d'évoluer sans migration lourde.

### Question 16 — Pourquoi les statuts sont-ils si nombreux ?

Un bon de sortie ne passe pas directement de « créé » à « sorti ». Il attend le choix de l'autorité, puis la décision, puis la remise. Les statuts rendent ces étapes visibles et empêchent une action hors séquence. Les états de ligne permettent en plus de refuser une ligne, d'en sortir une partie et de clôturer un reliquat.

## Données et stock

### Question 17 — Quels sont les trois stocks affichés ?

Le **stock physique** est la quantité réellement présente au CAME (`TypeArticle.quantite_stock`). Le **stock réservé** est la somme des quantités autorisées mais pas encore livrées. Le **stock disponible pour autorisation** est la différence : physique moins réservé. C'est ce dernier que l'autorité peut encore accorder.

### Question 18 — Comment calculez-vous le stock réservé ?

On parcourt les lignes de bons dont l'état est `autorisee`, `validee` ou `partiellement_sortie`. Pour chacune, on prend la quantité autorisée (ou validée) et on retire ce qui a déjà été livré. On additionne le reste. Les lignes refusées, rejetées ou entièrement sorties ne réservent plus rien.

### Question 19 — Pourquoi réserver à l'autorisation et décrémenter à la sortie ?

Réserver à l'autorisation évite qu'une deuxième demande promette le même matériel. Décrémenter seulement à la sortie respecte la réalité : tant que l'article est au CAME, il est physiquement en stock. Cette séparation explique pourquoi le stock physique ne bouge pas quand on autorise.

### Question 20 — Comment évitez-vous une double sortie du même article individualisé ?

Le service verrouille le bon et les lignes, vérifie que l'article est encore `en_stock`, et l'action de sortie change son statut. Un article déjà sorti ne peut pas être choisi une seconde fois. Le test `test_08_double_sortie_d_un_meme_article_impossible` simule même un stock incohérent pour vérifier que la protection tient.

### Question 21 — Comment fonctionne une sortie partielle ?

Le CAME indique, ligne par ligne, la quantité réellement remise. Si elle est inférieure à la quantité autorisée, la ligne devient `partiellement_sortie` et le bon aussi. Le reliquat reste réservé. Une sortie ultérieure peut livrer le reste, ou une clôture peut abandonner le reliquat avec un motif.

### Question 22 — Comment clôture-t-on un reliquat ?

Le CAME appelle l'action de clôture avec un motif. Le serveur vérifie d'abord que **chaque sortie déjà effectuée possède sa preuve de livraison signée** ; sinon la clôture est refusée avec la liste des sorties concernées. Une fois les preuves déposées, les lignes non livrées passent à `cloturee`, le bon passe à `cloture`, et la réservation est libérée. L'opération est tracée : on ne supprime pas une demande, on explique pourquoi elle ne sera pas entièrement livrée.

### Question 23 — Pourquoi les entrées ne créditent-elles pas le stock immédiatement ?

Parce qu'une ligne d'entrée est d'abord **théorique**. Le CAME doit confirmer la réception réelle, ligne par ligne, avec les quantités effectivement reçues. C'est seulement à cette confirmation que le stock est crédité et que les articles individualisés sont créés. Cela évite de faire confiance à une commande qui n'est pas arrivée.

### Question 24 — Pourquoi le CAME confirme-t-il la réception ?

Pour séparer la commande de la constatation physique. Le DSID peut saisir une entrée, mais c'est le CAME qui voit les cartons et compte les articles. Cette séparation est un contrôle interne : celui qui commande n'est pas forcément celui qui réceptionne.

### Question 25 — Comment gérez-vous les articles individualisés ?

Un type d'article peut avoir `gestion_individuelle=True`. À la réception, le service crée un `Article` par exemplaire, avec une référence et éventuellement un numéro de série ou un QR code. À la sortie, le CAME doit choisir explicitement quels articles il remet. On sait donc précisément quel exemplaire est chez quelle entité.

### Question 26 — Comment fonctionne une réparation ?

Le CAME ou la maintenance envoie un article individualisé en réparation, qu'il soit **en stock au CAME** ou **sorti chez une entité**. Un dossier `Reparation` est créé ; s'il venait d'une entité, son `entite_origine` est mémorisée. L'article passe `en_reparation` et, pour un article du CAME seulement, le stock physique diminue de 1. La maintenance marque ensuite le dossier `terminee`, puis choisit l'issue : **retour au CAME** (`en_stock`, stock +1, mouvement `reintegration`) ou **reprise directe par l'entité** (`sorti` chez son entité d'origine, état `restituee_entite`, mouvement `restitution`, sans toucher au stock CAME). Chaque étape est tracée avec l'utilisateur et la date.

### Question 27 — Comment gérez-vous les licences et les expirations ?

La date d'expiration et le délai d'alerte sont portés par le **type** d'article (`TypeArticle.date_expiration`, `jours_alerte`). Chaque exemplaire peut en plus porter sa **propre date** (`Article.date_expiration`) : elle surcharge celle du type. La date retenue est `date_expiration_effective`, et l'API indique sa source (`article` ou `type`). Les états calculés (`ok`, `bientot`, `expire`) alimentent les badges des écrans, et le tableau de bord ajoute une carte « Licences suivies individuellement ».

### Question 28 — Pourquoi ne pas supprimer les mouvements ou les sorties ?

Parce qu'ils constituent l'**historique**. Supprimer un mouvement rendrait le stock incompréhensible et permettrait de masquer une erreur. Les modèles utilisent `PROTECT` et l'admin est en lecture seule pour ces objets. Une correction doit être une nouvelle opération tracée, pas une suppression.

## Authentification et sécurité

### Question 29 — Quelle est la différence entre authentification et autorisation ?

L'authentification répond « qui êtes-vous ? » : nom + mot de passe, session. L'autorisation répond « avez-vous le droit ? » : rôle, entité, statut, propriétaire. Le projet fait les deux : `IsAuthenticated` pour la session, puis des querysets filtrés et `_exiger_roles` pour les droits.

### Question 30 — Pourquoi se connecter avec le nom complet et pas un username ?

Les agents connaissent leur prénom et leur nom, pas forcément un identifiant technique. Le login cherche les comptes dont le prénom et le nom correspondent, puis teste le mot de passe sur chacun. Le `username` reste interne à Django, généré à partir du nom. C'est plus simple pour les utilisateurs, sans exposer l'identifiant technique.

### Question 31 — Pourquoi un mot de passe temporaire ?

Pour qu'un administrateur ne choisisse jamais le mot de passe d'un agent. L'application génère un mot de passe aléatoire, l'envoie par e-mail, impose son changement à la première connexion et fixe une expiration de 24 heures. Si l'e-mail échoue, le compte est supprimé : on ne laisse pas un compte sans moyen d'accès.

### Question 32 — Comment bloquez-vous les fonctionnalités avant le changement de mot de passe ?

Un middleware s'exécute après l'authentification. Si `doit_changer_mot_de_passe` est vrai, toutes les routes `/api/` sont bloquées sauf `me`, `logout` et `changer-mot-de-passe`. La réponse est un `403` avec un code `password_change_required`, que le frontend sait reconnaître pour rediriger vers le bon écran.

### Question 33 — Différence entre CSRF et CORS ?

CORS est une règle du **navigateur** : quels sites peuvent lire les réponses d'un autre site. CSRF est une protection du **serveur** : un site tiers ne peut pas faire agir l'utilisateur à son insu avec sa session. Les deux sont complémentaires. Le projet utilise des cookies de session, donc CSRF est indispensable.

### Question 34 — Comment protégez-vous les données entre directions ?

Les querysets des vues filtrent les demandeurs sur leur entité unique : bons, sorties, mouvements, articles, stock. Les réparations internes ne leur sont pas accessibles. Les objets des autres directions renvoient `404`, ce qui évite même de confirmer leur existence. Des tests dédiés vérifient ces règles.

### Question 35 — Pourquoi renvoyer `404` et pas `403` pour un objet d'une autre direction ?

Un `403` dirait « cet objet existe, mais vous n'avez pas le droit ». Un `404` ne donne aucune information. Pour un attaquant qui devine des identifiants, la différence compte. C'est un choix de confidentialité, cohérent avec le principe du moindre privilège.

### Question 36 — Pourquoi l'admin Django ne peut-il pas créer de compte ni changer un mot de passe ?

Pour garantir un **chemin unique** : l'API génère le mot de passe temporaire, l'envoie, pose l'expiration et impose le changement. Si l'admin créait un compte à la main, ces règles seraient contournées. L'admin reste utile pour corriger un rôle, une entité, une adresse e-mail ou désactiver un compte.

### Question 37 — Pourquoi ne pas utiliser JWT ?

Parce que l'application est une SPA servie sur la même origine apparente que l'API, avec des cookies de session et CSRF. JWT ajouterait une gestion de stockage, de expiration et de révocation plus complexe, sans besoin métier immédiat. La session Django est bien adaptée à ce contexte. JWT serait un choix possible pour une API multi-clients, mais ce n'est pas le nôtre aujourd'hui.

### Question 38 — Quelles sont les limites de sécurité restantes ?

Il n'y a pas de limitation de tentatives de connexion, pas de double authentification, ni de vérification du type MIME réel des fichiers. Le projet est solide sur les rôles, les sessions, CSRF, l'isolation et le blocage de la clôture sans preuve, mais une mise en production demanderait ces compléments et une revue de sécurité.

## Qualité, tests et déploiement

### Question 39 — Comment testez-vous le projet ?

Avec les tests Django (`TestCase`, `APIClient`) : 83 tests métier et API, 14 tests d'authentification, 7 tests de parcours et d'isolation, soit 104. Les tests utilisent une base séparée `paositra_test`, des e-mails en mémoire et un hachage rapide. Le parcours complet crée un compte via l'API, lit le mot de passe temporaire dans `mail.outbox`, le change, puis déroule entrée, bon, autorisation, sortie et preuve.

### Question 40 — Comment vérifiez-vous qu'une règle n'a pas été cassée ?

Chaque règle importante a un test qui la nomme : stock insuffisant, double sortie, ligne déjà traitée, entité imposée, isolation entre directions. Quand je modifie un service ou une vue, je lance la suite complète. Un test qui échoue n'est pas un obstacle : c'est le signal qu'une règle a bougé.

### Question 41 — Que feriez-vous avant une mise en production ?

Je passerais `DJANGO_DEBUG=False`, je fournirais une vraie `DJANGO_SECRET_KEY`, je listerais les domaines réels dans `ALLOWED_HOSTS`, CSRF et CORS, j'activerais HTTPS et les cookies sécurisés, je lancerais `collectstatic`, je placerais l'application derrière Gunicorn/Nginx, je planifierais des sauvegardes PostgreSQL testées, et je restreindrais `/admin/` par IP ou VPN. Je relancerais les 104 tests et un parcours réel.

### Question 42 — Quelle évolution proposeriez-vous en premier ?

Les trois orientations métier discutées sont désormais implémentées et testées : date d'expiration par défaut au niveau du type avec surcharge par exemplaire, retour au CAME par défaut pour la maintenance avec reprise directe tracée, et blocage de la clôture tant que la preuve signée manque. Ensuite, j'ajouterais une limitation des tentatives de connexion et une vérification du type MIME des fichiers.

## Questions pièges

### Question 43 — « Si je suis administrateur, je peux tout faire, non ? »

Presque, mais pas tout : l'administrateur ne peut pas choisir l'autorité à la place du DSID ni décider à la place de l'autorité choisie. Ces deux services comparent directement le rôle, sans le contournement administrateur. C'est volontaire : le circuit d'approbation doit rester authentique. L'admin peut en revanche gérer les comptes, les référentiels et intervenir sur les autres opérations.

### Question 44 — « Le stock est faux, je le corrige dans l'admin ? »

Non. Le stock est maintenu par les services, jamais saisi. Une correction manuelle casserait la cohérence avec les mouvements et les réservations. On cherche l'opération manquante ou erronée, puis on la corrige par une opération tracée. En test, on peut réinitialiser la base de test, pas la base de démonstration.

### Question 45 — « Pourquoi ne pas simplement faire confiance au frontend pour cacher les boutons ? »

Cacher un bouton améliore l'expérience, mais ne protège rien : n'importe qui peut appeler l'API directement. La sécurité réelle est côté serveur : rôles, querysets, services. Le frontend est une aide visuelle, pas une barrière de sécurité.

### Question 46 — « Votre projet est-il terminé ? »

Il est fonctionnel et testé sur le périmètre du stage, y compris les trois évolutions métier (licences par exemplaire, maintenance avec reprise directe, preuve obligatoire pour clôturer), mais je ne le considère pas comme figé. Certaines limites techniques sont connues : pas de 2FA, pas de limitation des tentatives, pas de vérification MIME. Dire ce qui reste à faire est une force, pas un aveu de faiblesse.

::: def Les cinq phrases à retenir
1. « Le stock physique diminue seulement à la remise réelle ; l'autorisation réserve. »
2. « Les règles vivent dans `services.py`, pas dans les vues ni dans l'admin. »
3. « Un demandeur ne voit que son entité ; le reste renvoie `404`. »
4. « Le mot de passe temporaire impose un changement à la première connexion. »
5. « 104 tests couvrent le métier, l'authentification, l'isolation et le parcours complet. »
:::
