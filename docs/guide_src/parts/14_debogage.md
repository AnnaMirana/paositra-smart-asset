# Débogage et diagnostic

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Apprendre à trouver la cause d'une erreur sans paniquer, sans modifier la base au hasard et sans contourner les règles du projet. À la fin, vous saurez lire un message, réduire le problème à une seule hypothèse, vérifier cette hypothèse, puis corriger avec un test. C'est la compétence qui fait la différence entre « ça ne marche pas » et « voici ce qui se passe et pourquoi ».</p></div>
:::

## La méthode en cinq temps

Le débogage n'est pas une devinette. C'est une petite enquête.

1. **Reproduire** : noter l'écran, l'action exacte, le compte utilisé et le rôle.
2. **Lire le message** : ne pas cliquer sur « OK » sans l'avoir lu. Le message contient souvent la réponse.
3. **Localiser la couche** : navigateur, réseau, Django, PostgreSQL, fichier, ou test.
4. **Réduire** : une seule hypothèse à la fois. Si deux choses changent en même temps, on ne sait pas laquelle a produit l'effet.
5. **Corriger et verrouiller** : ajouter ou adapter un test, puis relancer toute la suite.

::: analogie Le médecin et le symptôme
Un patient dit « j'ai mal ». Le médecin ne donne pas un médicament au hasard : il pose des questions, examine une zone, élimine des causes. Un bon développeur fait pareil avec un « ça ne marche pas ». Le symptôme est une porte d'entrée, pas un diagnostic.
:::

::: attention Ne jamais corriger en supprimant la vérification
Quand une règle bloque une action, la tentation est de retirer la règle. C'est presque toujours une mauvaise idée : la règle protège le stock, l'historique ou la confidentialité. On corrige la **cause** du blocage, pas le garde-fou.
:::

## Les quatre zones à regarder

| Zone | Où la voir | Ce qu'elle révèle |
|---|---|---|
| Navigateur | Console (F12) et onglet Réseau | Erreurs JavaScript, requête envoyée, code HTTP, réponse JSON, cookies |
| Terminal Django | La fenêtre `runserver` | Trace Python, erreur SQL, message des services, e-mails en mode console |
| PostgreSQL | `psql`, logs du serveur | Connexion, tables, contraintes, verrous |
| Fichiers | `backend/media/` et la base | Document téléversé, chemin enregistré, preuve disponible |

Quand Django répond `500`, la cause est presque toujours dans le terminal Django. Quand le navigateur affiche une page blanche mais que le terminal est calme, la cause est souvent dans la console JavaScript. Quand une requête part et revient `403`, regardez l'onglet Réseau avant de toucher au code.

::: astuce La question qui fait gagner du temps
« Est-ce que la requête est **partie** ? » Si elle n'est pas partie, le problème est dans React. Si elle est partie et revient en erreur, le problème est dans Django ou dans les droits. Si elle part et ne revient jamais, regardez le proxy, le réseau ou un serveur bloqué.
:::

## Lire les codes HTTP du projet

| Code | Signification dans ce projet | Exemple |
|---|---|---|
| `200` | Lecture ou action réussie | `GET /api/auth/me/` |
| `201` | Objet créé | Création d'un bon, d'une entrée |
| `400` | La demande est incorrecte | Quantité supérieure au stock, motif manquant |
| `403` | Le rôle ne permet pas, ou mot de passe à changer, ou CSRF absent | Un demandeur tente de créer une entrée |
| `404` | Objet inexistant **ou invisible pour ce compte** | Un demandeur ouvre le bon d'une autre direction |
| `405` | Méthode interdite sur une ressource en lecture seule | `POST /api/mouvements/` |
| `409` | Suppression refusée car l'objet est utilisé | Supprimer une catégorie liée à un type |
| `500` | Erreur non prévue | Bug Python, erreur SQL, fichier introuvable |

Deux codes méritent une explication.

**Pourquoi `403` et pas `401` ?** Le projet utilise l'authentification par **session Django**. DRF répond `403` quand la session est absente ou quand le rôle ne convient pas. Le code `401` est réservé aux mécanismes qui envoient un en-tête d'authentification (`Basic`, token). À l'oral, dites : « 401 signifie "identifiez-vous", 403 signifie "je vous connais, mais vous n'avez pas le droit" ». Ici, l'utilisateur anonyme reçoit `403` car le navigateur n'envoie pas d'en-tête d'authentification.

**Pourquoi `404` pour une autre direction ?** Si un demandeur devine l'URL d'un bon qui existe mais appartient à une autre entité, le serveur renvoie `404` et non `403`. C'est volontaire : un `403` confirmerait que l'objet existe. Le `404` protège l'information autant que la donnée.

::: note `400` n'est pas toujours un bug
Une quantité refusée, un motif manquant, un document d'un mauvais format sont des **erreurs métier attendues**. Elles doivent être lisibles et testées. Un `500`, lui, est une erreur non prévue : c'est un défaut du code ou de l'environnement.
:::

## Les commandes de diagnostic

À lancer dans `backend/`, avec l'environnement virtuel activé.

| Commande | À quoi elle sert |
|---|---|
| `python manage.py check` | Vérifie la configuration Django sans lancer le serveur |
| `python manage.py check --settings=config.settings_test` | Vérifie la configuration de test |
| `python manage.py showmigrations` | Montre les migrations appliquées (`[X]`) ou non (`[ ]`) |
| `python manage.py sqlmigrate inventaire 0018` | Affiche le SQL d'une migration sans l'exécuter |
| `python manage.py shell` | Ouvre une console Python connectée à la base |
| `python manage.py dbshell` | Ouvre `psql` avec les paramètres du projet |
| `python manage.py test ... --verbosity 2` | Affiche le nom de chaque test |
| `pg_isready` | Vérifie que PostgreSQL répond |
| `psql -l` | Liste les bases existantes |

Dans `shell`, restez en **lecture** quand vous diagnostiquez :

```python
from inventaire.models import TypeArticle, Article, BonSortie

for t in TypeArticle.objects.order_by('nom_type_article'):
    print(t.id, t.nom_type_article, t.quantite_stock)

for a in Article.objects.filter(statut='en_stock').order_by('id')[:10]:
    print(a.id, a.ref_article, a.type_article.nom_type_article)

for b in BonSortie.objects.order_by('-id')[:5]:
    print(b.id, b.reference_bs, b.statut, b.entite.nom_entite)
```

::: piege Ne modifiez pas le stock dans le shell pour « réparer »
Écrire `type.quantite_stock = 999; type.save()` contourne les services et crée un stock incohérent avec les mouvements. Si vous devez absolument corriger une donnée de **test**, faites-le dans la base `paositra_test`, jamais dans la base de démonstration. En production, une correction de stock passe par une opération tracée, pas par le shell.
:::

## Les erreurs de démarrage

### PostgreSQL ne répond pas

Message typique :

```text
django.db.utils.OperationalError: connection to server at "127.0.0.1", port 5432 failed: Connection refused
```

Causes possibles :

1. Le service PostgreSQL est arrêté.
2. Le port n'est pas 5432.
3. `DB_HOST` ou `DB_PORT` est vide ou faux dans `.env`.

Vérifiez d'abord le service, puis la connexion :

```bash
pg_isready
psql -U votre_utilisateur -d votre_base -h 127.0.0.1 -p 5432
```

Ne montrez jamais le mot de passe dans un terminal partagé. Si `psql` demande le mot de passe, tapez-le sans l'afficher.

### L'authentification PostgreSQL échoue

```text
FATAL: password authentication failed for user "..."
```

Le compte existe peut-être, mais le mot de passe ne correspond pas. Corrigez `DB_PASSWORD` dans `.env`, puis relancez `python manage.py check`. Ne modifiez pas le mot de passe de l'utilisateur PostgreSQL sans prévenir : d'autres applications peuvent l'utiliser.

### La base n'existe pas

```text
FATAL: database "..." does not exist
```

La base n'a pas été créée, ou `DB_NAME` ne correspond pas. Revenez à l'étape 2 du chapitre 12. Pour les tests, vérifiez que vous utilisez bien `--settings=config.settings_test` : la base s'appelle alors `paositra_test`, pas le nom de la base de développement.

### Django refuse de démarrer en production

```text
django.core.exceptions.ImproperlyConfigured: DJANGO_SECRET_KEY est obligatoire lorsque DJANGO_DEBUG=False.
```

C'est un **garde-fou volontaire**. En production, une clé secrète vide permettrait de falsifier des sessions et des jetons. Ajoutez `DJANGO_SECRET_KEY` dans l'environnement, puis relancez. Ne mettez jamais la clé dans le code source ni dans un dépôt Git.

### Un avertissement sur `SECRET_KEY`

```text
RuntimeWarning: La variable SECRET_KEY est ignorée par ce projet ; utilisez DJANGO_SECRET_KEY.
```

Le `.env` contient encore l'ancien nom. Le projet continue avec la clé de développement, mais la clé prévue pour la production n'est pas utilisée. Renommez la variable dans `.env` (sans afficher sa valeur), puis redémarrez Django.

### `ModuleNotFoundError`

```text
ModuleNotFoundError: No module named 'django'
```

L'environnement virtuel n'est pas activé, ou les dépendances ne sont pas installées. Vérifiez le préfixe `(venv)` dans le terminal, puis :

```bash
pip install -r requirements.txt
```

### Le port est déjà utilisé

```text
Error: That port is already in use.
```

Un autre `runserver` tourne peut-être. Sous Windows, vous pouvez lancer sur un autre port :

```bash
python manage.py runserver 8001
```

Mais le proxy Vite pointe vers 8000 : si vous changez le port Django, changez aussi `vite.config.js`, sinon le frontend ne trouvera plus l'API.

### `Invalid HTTP_HOST header`

```text
DisallowedHost: Invalid HTTP_HOST header: '...'. You may need to add '...' to ALLOWED_HOSTS.
```

Le nom d'hôte utilisé par le navigateur n'est pas dans `DJANGO_ALLOWED_HOSTS`. En développement, utilisez `127.0.0.1` ou `localhost`. En production, ajoutez le domaine réel, sans joker inutile.

## Les erreurs d'authentification

### « Nom ou mot de passe incorrect, ou compte désactivé »

C'est le message **unique** du login. Il ne dit pas si le nom existe. Vérifiez dans l'ordre :

1. Le nom saisi contient bien **prénom et nom** séparés par un espace.
2. Le compte est `actif=True` et `is_active=True` (la méthode `save` synchronise les deux).
3. Le mot de passe temporaire n'a pas expiré (24 heures).
4. Le compte n'a pas déjà changé de mot de passe.

Pour un compte créé par l'application, le mot de passe temporaire est dans l'e-mail. En développement avec `EMAIL_BACKEND=console`, il s'affiche dans le terminal Django.

### `403` avec `password_change_required`

```json
{
  "code": "password_change_required",
  "erreur": "Vous devez changer votre mot de passe avant de continuer."
}
```

Ce n'est pas un problème de rôle : c'est le middleware de première connexion. Le frontend doit rediriger vers l'écran de changement. Si vous testez avec `client.force_authenticate(user)` dans un test, le middleware n'est **pas** traversé : utilisez `force_login(user)` ou une vraie connexion pour tester ce comportement.

### `403` CSRF sur une écriture

Le navigateur envoie la requête, mais Django refuse car le jeton CSRF manque ou ne correspond pas. Vérifiez :

1. Le cookie `csrftoken` existe (onglet Application/Stockage du navigateur).
2. Le frontend lit ce cookie et envoie l'en-tête `X-CSRFToken`.
3. La requête utilise `credentials: 'include'`.
4. L'origine est dans `CSRF_TRUSTED_ORIGINS`.
5. Après une connexion, le jeton peut changer : relisez le cookie à chaque écriture, ne le mettez pas en cache une fois pour toutes.

Le fichier `frontend/src/api/client.js` centralise normalement ces règles. Si une page appelle `fetch` directement sans passer par lui, c'est une cause fréquente.

### La session semble perdue après chaque rechargement

Vérifiez que le frontend et le backend sont bien sur la **même origine apparente** grâce au proxy Vite, et que `CORS_ALLOW_CREDENTIALS = True`. Si vous appelez `http://127.0.0.1:8000` directement depuis `http://localhost:3000`, le cookie de session peut être bloqué ou séparé. En développement, gardez le proxy `/api`.

## Les erreurs métier

### « Quantité ... > stock disponible pour autorisation ... »

Le message donne trois nombres : la quantité demandée, le stock physique et le stock déjà réservé. La formule est :

```text
stock disponible pour autorisation = stock physique - stock réservé
```

Le stock réservé correspond aux lignes déjà autorisées mais pas encore livrées. Vérifiez si un autre bon attend une sortie. Ne corrigez pas `quantite_stock` à la main : cherchez la sortie ou l'autorisation qui explique la réservation.

### « La décision est impossible : le DSID doit d'abord choisir l'autorité »

L'étape `choisir_autorite` n'a pas été faite, ou le bon n'est pas dans le statut `en_attente_autorisation`. Rechargez le bon et regardez son statut. L'ordre du circuit est :

```text
brouillon → en_attente_choix_autorite → en_attente_autorisation → valide
```

### « Seul le compte de l'autorité choisie par le DSID peut autoriser... »

Le compte connecté a le bon rôle (`dg`, `dga` ou `directeur_dsid`), mais ce n'est pas **celui que le DSID a désigné**. Le service compare le rôle exact à `autorite_choisie`. Même un administrateur ne peut pas décider à la place de l'autorité : c'est une protection du circuit d'approbation.

### « Cette ligne a déjà été traitée par l'autorité »

Un autre onglet ou un autre utilisateur a déjà pris la décision. Rechargez la page. Le service utilise `select_for_update` pour éviter que deux décisions simultanées écrasent la première ; la seconde reçoit une erreur claire.

### « La sortie n'est possible que pour un bon validé ou partiellement sorti »

Le bon n'est pas encore validé, ou il est déjà clôturé. Une sortie ne se fait jamais sur un brouillon. Vérifiez le statut et les lignes autorisées.

### « Aucune ligne autorisée ne reste à livrer »

Toutes les lignes sont refusées, déjà sorties ou clôturées. Ce n'est pas un bug : le bon n'a plus rien à livrer.

### « Un motif est obligatoire quand la quantité autorisée diffère... »

Si l'autorité autorise moins que demandé, ou refuse, elle doit expliquer pourquoi. Ajoutez un motif lisible : il sera conservé dans `Intervient`.

### Un objet renvoie `404` alors qu'il existe

C'est souvent l'**isolation par entité**. Le queryset de la vue filtre les objets avant `get_object`. Un demandeur qui ouvre le bon, l'article, la sortie ou le mouvement d'une autre direction reçoit `404`. Pour diagnostiquer, connectez-vous avec l'administrateur ou vérifiez `entite_actuelle_id` / `bon_sortie.entite_id`.

### Une suppression renvoie `409`

L'objet est utilisé par une autre table (`PROTECT`). Par exemple, une catégorie liée à un type d'article, une entité liée à un bon. La bonne réaction n'est pas de forcer la suppression : il faut d'abord comprendre ce qui dépend de l'objet. L'historique ne se supprime pas.

### Une méthode renvoie `405`

La ressource est en lecture seule. C'est volontaire pour `Article`, `Mouvement`, `Sortie`, `Intervention`, `LigneBSortie`. Ces objets naissent uniquement des services. On ne crée pas un mouvement à la main.

## Les erreurs de stock

Le stock est la partie la plus sensible. Avant de conclure à un bug, vérifiez ces quatre points :

1. **L'entrée a-t-elle été réceptionnée ?** Une ligne d'entrée théorique ne crédite rien. Seule la confirmation CAME crédite le stock.
2. **Le bon est-il autorisé ?** Une ligne `demandee` ne réserve rien. Une ligne `validee` réserve.
3. **La sortie a-t-elle été effectuée ?** L'autorisation réserve, mais ne diminue pas le stock physique. Seule `effectuer_sortie` diminue `quantite_stock`.
4. **Le type est-il le bon ?** Un consommable et un article individualisé n'ont pas le même circuit.

Un contrôle utile en lecture :

```python
from inventaire.models import TypeArticle
from inventaire.services import stock_reserve

t = TypeArticle.objects.get(pk=1)
print('physique', t.quantite_stock)
print('réservé', stock_reserve(t))
print('disponible', t.quantite_stock - stock_reserve(t))
```

::: attention Le stock n'est jamais recalculé à partir des mouvements
`TypeArticle.quantite_stock` est la source de vérité du stock physique. Les mouvements racontent l'histoire, mais le stock courant est maintenu par les services. Si vous « recalculez » à la main, vous risquez de compter deux fois. En cas d'incohérence, cherchez l'opération qui n'a pas été tracée, ne réécrivez pas le stock au hasard.
:::

## Les erreurs de fichiers et de preuves

### Le téléversement est refusé

Le projet vérifie l'**extension** (`.pdf`, `.png`, `.jpg`, `.jpeg`) et la taille (10 Mo). Un fichier `.docx` est refusé même s'il est lisible. Le message doit indiquer le format attendu. La vérification du type MIME réel est une amélioration possible : aujourd'hui, un fichier renommé pourrait passer.

### La preuve n'apparaît pas dans les mouvements

Vérifiez :

1. La sortie existe et possède un `document_livraison`.
2. Vous interrogez le bon mouvement (`operation_ref` = `ref_sortie`).
3. Le compte a le droit de voir la sortie (isolation).
4. Le fichier est bien dans `backend/media/` et le chemin en base n'est pas vide.

Le champ `preuve_disponible` est calculé à la lecture, il n'est pas stocké. Il vaut `True` seulement si le document est présent.

### « Clôture impossible : le justificatif signé doit être déposé »

C'est la règle actuelle, et c'est voulu : la clôture d'un reliquat est refusée tant qu'une sortie du bon n'a pas sa preuve de livraison. Le message cite les références des sorties concernées (`preuves_manquantes` dans le détail du bon). Téléversez chaque preuve via `POST /api/sorties/{id}/televerser-preuve/`, puis relancez la clôture. Si vous voyez cette erreur alors que la preuve semble présente, vérifiez `document_livraison` en base : un champ vide (`''` ou `null`) compte comme absent.

## Les erreurs côté React

### Page blanche

Ouvrez la console (F12). Les causes classiques :

- un import qui ne pointe pas vers le bon fichier ;
- un composant exporté par défaut puis importé entre accolades (ou l'inverse) ;
- une propriété lue sur `undefined` (`user.role` alors que `user` est `null`) ;
- une erreur dans un `useEffect` qui empêche le rendu ;
- une route mal déclarée dans `App.jsx`.

Le terminal Vite affiche aussi les erreurs de compilation. Une page blanche sans erreur visible est souvent une erreur JavaScript silencieuse dans la console.

### Les données ne se rafraîchissent pas

Un `useEffect` ne se déclenche que lorsque ses dépendances changent. Si vous modifiez un filtre sans l'ajouter aux dépendances, la liste reste celle d'avant. À l'inverse, un objet créé dans le rendu (`{}` ou `[]`) change à chaque rendu et peut provoquer une boucle infinie. Utilisez `useMemo` ou sortez les constantes du composant.

### Le tableau affiche `undefined`

Le champ n'existe pas dans la réponse API, ou son nom a changé. Regardez l'onglet Réseau : la réponse JSON est la vérité. Un serializer qui n'inclut pas un champ ne l'invente pas côté React.

### Les dates sont décalées

Le backend stocke en UTC (`USE_TZ=True`), le navigateur affiche en heure locale. Un décalage d'une heure peut venir de là. Utilisez les fonctions de `frontend/src/lib/format.js` au lieu de découper une chaîne à la main.

### Une requête part sans cookie

Vérifiez `credentials: 'include'` dans le client API. Sans cela, le navigateur n'envoie pas le cookie de session, et Django voit un utilisateur anonyme. Le symptôme est un `403` alors que la connexion semblait réussie.

## Les erreurs de tests

### Le lancement demande « Type 'yes' to delete... »

Le runner veut supprimer une base de test existante. Utilisez :

```bash
python manage.py test --settings=config.settings_test --keepdb --noinput
```

`--keepdb` conserve la base, `--noinput` évite la question. Si le schéma a changé et que la base conservée est incompatible, relancez **une fois** sans `--keepdb` pour la reconstruire.

### `EOFError` ou test bloqué

Le runner attend une réponse interactive. C'est souvent la question de suppression de la base. `--noinput` règle le problème. Vérifiez aussi qu'aucun autre processus Django ne tourne sur la même base.

### Les tests échouent après une migration

1. `python manage.py showmigrations --settings=config.settings_test` : toutes les migrations doivent être `[X]`.
2. `python manage.py migrate --settings=config.settings_test`.
3. Relancez la suite.

Si la base de test a été créée avant une nouvelle migration, `--keepdb` peut conserver un schéma ancien. Une reconstruction propre règle le cas.

### `mail.outbox` est vide

Le backend d'e-mail n'est pas `locmem`. Le fichier `settings_test.py` le force. Si vous lancez les tests avec la configuration normale, ajoutez `@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')` ou utilisez `settings_test`. Videz `mail.outbox` dans `setUp` pour éviter qu'un test précédent pollue le suivant.

### Le middleware ne bloque pas dans un test

`force_authenticate(user)` court-circuite la session et ne passe pas par `AuthenticationMiddleware`. Pour tester le changement obligatoire, utilisez `force_login(user)` (session Django) ou le vrai endpoint de login, comme dans `test_parcours.py`.

### Un test passe seul mais échoue dans la suite

Une donnée globale a fuité : un `setUp` incomplet, un objet créé hors `TestCase`, un cache, un fichier non nettoyé. Chaque `TestCase` est enveloppé dans une transaction annulée à la fin. Si vous utilisez `TransactionTestCase`, le nettoyage est différent. Isolez le test avec `--verbosity 2` et vérifiez les objets créés.

### Connaître les 104 tests

La suite se compose de :

| Fichier | Nombre | Rôle |
|---|---|---|
| `tests.py` | 83 | Socle métier, workflow, API, admin |
| `test_auth.py` | 14 | Connexion, session, CSRF, première connexion |
| `test_parcours.py` | 7 | Parcours complet et isolation entre directions |
| **Total** | **104** | |

Pour lancer un seul module :

```bash
python manage.py test inventaire.test_parcours --settings=config.settings_test --keepdb --noinput
```

## Six scénarios guidés

### Scénario 1 — « Je ne peux pas me connecter »

1. Le nom contient-il un espace et le prénom/nom exacts ?
2. Le compte est-il actif ? (admin ou shell, en lecture)
3. Le mot de passe temporaire a-t-il moins de 24 heures ?
4. Le terminal Django affiche-t-il une erreur SMTP ? (le compte aurait été supprimé)
5. La réponse est-elle `400` avec le message unique, ou `403` avec `password_change_required` ?

Si c'est `403 password_change_required`, la connexion a réussi : c'est le changement de mot de passe qui est attendu. Ce n'est pas un échec de login.

### Scénario 2 — « 403 CSRF sur chaque création »

1. Onglet Réseau : la requête contient-elle `X-CSRFToken` ?
2. Onglet Application : le cookie `csrftoken` existe-t-il ?
3. Le frontend passe-t-il par `client.js` ?
4. L'origine est-elle dans `CSRF_TRUSTED_ORIGINS` ?
5. Le backend tourne-t-il derrière le proxy Vite ?

Ne désactivez pas `CsrfViewMiddleware` pour « tester ». Vous masqueriez un vrai problème de sécurité.

### Scénario 3 — « Le stock ne baisse pas après une sortie »

1. La sortie a-t-elle été créée ? (`GET /api/sorties/`)
2. Le bon était-il `valide` ou `partiellement_sorti` ?
3. La ligne était-elle `validee` ?
4. Le type affiché est-il celui de la ligne ?
5. Le stock physique est-il lu après la transaction ? (rechargez la page)

Rappel : l'autorisation **réserve**, la sortie **diminue**. Si le stock physique n'a pas bougé, la sortie n'a probablement pas été effectuée.

### Scénario 4 — « Un demandeur voit les données d'une autre direction »

1. Le compte a-t-il exactement une entité ?
2. La vue concernée filtre-t-elle les demandeurs ? (`BonSortie`, `Sortie`, `Mouvement`, `Article`, `Reparation`)
3. L'objet a-t-il une entité nulle ? (un mouvement d'entrée n'a pas d'entité, il n'est donc pas visible par ce filtre)
4. Le test `IsolationDirectionsTests` passe-t-il ?

Depuis la correction, `ArticleViewSet` filtre sur `entite_actuelle_id` et `ReparationViewSet` renvoie une liste vide au demandeur. Si un nouvel endpoint est ajouté, il doit appliquer la même règle.

### Scénario 5 — « La preuve signée n'apparaît pas »

1. La sortie a-t-elle un `document_livraison` non vide ?
2. L'URL de téléversement a-t-elle répondu `200` ?
3. Le fichier est-il dans `backend/media/` ?
4. Le mouvement interrogé est-il le bon (`operation_ref`) ?
5. Le compte peut-il voir la sortie ?

La preuve est attendue **après** la remise physique. Une sortie sans preuve reste une sortie enregistrée : c'est le comportement actuel, et le blocage de clôture est une évolution à valider.

### Scénario 6 — « L'admin ne propose pas d'ajouter un utilisateur »

C'est volontaire. La création passe par l'écran « Utilisateurs » de l'application, pour garantir le mot de passe temporaire, l'e-mail et l'expiration. L'admin sert à corriger un compte existant. Si vous cherchez le champ mot de passe dans la fiche admin, il a été retiré : utilisez « Renvoyer un mot de passe » dans l'application.

## Tableau symptôme → cause → action

| Symptôme | Cause probable | Action |
|---|---|---|
| `connection refused` | PostgreSQL arrêté ou mauvais port | Démarrer le service, vérifier `DB_HOST`/`DB_PORT` |
| `password authentication failed` | Mauvais identifiants base | Corriger `.env`, tester avec `psql` |
| `database ... does not exist` | Base non créée | Créer la base, vérifier `DB_NAME` |
| `ImproperlyConfigured` sur la clé | `DEBUG=False` sans `DJANGO_SECRET_KEY` | Ajouter la clé dans l'environnement |
| `ModuleNotFoundError` | venv non activé | `source venv/Scripts/activate` |
| `Invalid HTTP_HOST` | Hôte absent de `ALLOWED_HOSTS` | Ajouter le domaine |
| Login `400` | Nom, mot de passe, compte ou expiration | Vérifier les quatre points |
| `403 password_change_required` | Première connexion | Changer le mot de passe |
| `403` CSRF | Jeton absent ou origine refusée | Vérifier cookie, en-tête, origines |
| `403` rôle | Le rôle ne permet pas l'action | Changer de compte, ne pas contourner |
| `404` sur un objet existant | Isolation par entité | Vérifier l'entité de l'objet |
| `400` stock insuffisant | Réservation ou stock physique insuffisant | Lire les trois nombres du message |
| `400` motif obligatoire | Quantité différente de la demande | Ajouter un motif |
| `409` suppression | Objet utilisé (`PROTECT`) | Comprendre les dépendances |
| `405` création | Ressource en lecture seule | Passer par le service |
| Page blanche | Erreur JavaScript | Console F12 |
| Données `undefined` | Champ absent de la réponse | Vérifier le serializer |
| Tests bloqués | Question interactive | `--noinput` |
| `mail.outbox` vide | Mauvais backend e-mail | `settings_test` ou `locmem` |

## Ce qu'il ne faut jamais faire

- Supprimer `backend/.env` ou afficher ses valeurs pour « voir ».
- Mettre `DEBUG = True` sur un serveur accessible.
- Désactiver CSRF, CORS ou une vérification de rôle pour faire passer un test manuel.
- Modifier `quantite_stock` dans le shell ou l'admin.
- Éditer une migration déjà appliquée en production.
- Supprimer un mouvement, une sortie ou une intervention pour « nettoyer ».
- Utiliser `--no-verify` pour contourner un hook Git.
- Créer un compte à la main dans l'admin pour éviter l'e-mail.
- Corriger un test en supprimant son assertion : le test n'est pas le problème, il révèle le problème.

::: attention La correction minimale n'est pas toujours la bonne
Ajouter un `try/except` qui avale une erreur, ou renvoyer `200` pour masquer un `500`, rend le symptôme invisible sans corriger la cause. Une erreur doit rester visible, avec un message utile, et être traitée au bon endroit.
:::

## Checklist avant de demander de l'aide

1. Le message exact, copié sans le tronquer.
2. L'URL et la méthode HTTP.
3. Le compte utilisé et son rôle.
4. Les étapes pour reproduire, dans l'ordre.
5. Le résultat attendu et le résultat obtenu.
6. Ce que dit le terminal Django.
7. Ce que dit la console du navigateur.
8. Le test qui échoue, s'il y en a un.
9. `python manage.py check` : aucune erreur ?
10. Aucun secret affiché dans la capture.

::: astuce Le rapport de bug parfait
« En tant que demandeur rattaché à la Direction A, j'ouvre `/api/bons-sortie/12/` et je reçois `404`. Le bon 12 appartient à la Direction B. Attendu : `404` pour ne pas révéler son existence. » Ce rapport montre que vous avez compris le comportement attendu : c'est déjà la moitié du diagnostic.
:::

## Exercice de fin de chapitre

Dans la base de **test** uniquement :

1. Créez un type d'article, une entrée de 5 unités, réceptionnez-la.
2. Autorisez une ligne de 4 unités.
3. Observez les trois stocks : physique, réservé, disponible.
4. Effectuez une sortie de 3 unités.
5. Recalculez les trois stocks et expliquez chaque nombre.
6. Provoquez volontairement une autorisation de 99 unités et lisez le message.

Si vous pouvez expliquer chaque chiffre sans regarder le code, vous avez compris le cœur du projet.

::: def À retenir
Un bon diagnostic suit toujours le même ordre : **reproduire, lire, localiser, réduire, corriger avec un test**. Le code du projet est conçu pour vous aider : les services donnent des messages précis, les vues filtrent par rôle, les tests racontent les règles. Utilisez ces signaux avant de modifier quoi que ce soit.
:::
