# Installation et lancement pas à pas

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Installer le projet sur un poste vierge et le lancer, sans rien supposer. Chaque commande est expliquée. À la fin, vous aurez l'application dans le navigateur, un compte administrateur, et vous saurez refaire l'installation devant un jury.</p></div>
:::

## Ce qu'il faut installer avant

| Outil | Version conseillée | À quoi il sert | Vérification |
|---|---|---|---|
| Python | 3.12 ou plus | Langage du backend | `python --version` |
| PostgreSQL | 16 ou plus | Base de données | `psql --version` |
| Node.js | 20 ou plus | Construire le frontend | `node --version` |
| npm | fourni avec Node | Installer les bibliothèques JS | `npm --version` |
| Git | optionnel | Versionner le code | `git --version` |

::: note Pourquoi PostgreSQL et pas SQLite ?
SQLite est un simple fichier, pratique pour un exercice, mais il ne gère pas bien les accès concurrents et les verrous de lignes (`select_for_update`). Or tout le circuit de stock repose sur ces verrous. Le projet impose PostgreSQL, comme une vraie application de gestion.
:::

## Étape 1 — Récupérer le projet

Le dossier du projet contient deux parties :

```
PAOSITRA_SMART_ASSET_CORRIGE_LOT1/
├── backend/      ← Django
├── frontend/     ← React
├── docs/         ← documentation et ce guide
└── .gitignore
```

Ouvrez un terminal **à la racine du projet**. Sous Windows, Git Bash est pratique ; PowerShell fonctionne aussi avec des commandes adaptées.

## Étape 2 — Créer la base de données

Ouvrez `psql` en tant que superutilisateur PostgreSQL :

```bash
psql -U postgres
```

Puis, dans la console SQL (choisissez un mot de passe solide, notez-le) :

```sql
CREATE DATABASE paositra_asset WITH ENCODING 'UTF8';
CREATE USER paositra_user WITH PASSWORD 'changez_ce_mot_de_passe';
GRANT ALL PRIVILEGES ON DATABASE paositra_asset TO paositra_user;
ALTER DATABASE paositra_asset OWNER TO paositra_user;
\q
```

| Commande | Rôle |
|---|---|
| `CREATE DATABASE` | Crée la base vide |
| `CREATE USER` | Crée un compte dédié (pas `postgres`) |
| `GRANT` / `ALTER ... OWNER` | Donne les droits nécessaires à Django |

::: attention Noms et mots de passe
Les valeurs ci-dessus sont des **exemples**. Utilisez les vôtres, et ne les mettez jamais dans un dépôt Git. Le fichier `backend/.env` est exclu par `.gitignore` précisément pour cela.
:::

## Étape 3 — Installer le backend

```bash
cd backend
python -m venv venv
```

| Commande | Ce qu'elle fait |
|---|---|
| `cd backend` | Entre dans le dossier Django |
| `python -m venv venv` | Crée un **environnement virtuel** dans `backend/venv` |

Un environnement virtuel est un dossier isolé qui contient sa propre copie de Python et des bibliothèques. Pourquoi ? Pour que les versions installées pour ce projet ne perturbent pas les autres projets de la machine.

Activez-le :

```bash
# Git Bash
source venv/Scripts/activate

# PowerShell
venv\Scripts\Activate.ps1
```

Le prompt affiche `(venv)` au début : c'est bon signe. Installez les dépendances :

```bash
pip install -r requirements.txt
```

Le fichier `requirements.txt` liste les bibliothèques et leurs versions :

| Bibliothèque | Rôle |
|---|---|
| `Django` | Framework web |
| `djangorestframework` | API JSON |
| `django-cors-headers` | Autorise le frontend à appeler l'API |
| `psycopg[binary]` | Pilote PostgreSQL |
| `python-dotenv` | Lit le fichier `.env` |
| `openpyxl` | Exports Excel |
| `reportlab` | Exports PDF et bon physique |

## Étape 4 — Configurer le fichier `.env`

Dans `backend/`, créez un fichier nommé **`.env`** (attention au point initial). Il contient les secrets. Voici les **noms** des variables attendues, avec des valeurs d'exemple à remplacer :

```dotenv
DJANGO_SECRET_KEY=une-longue-chaine-aleatoire
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=paositra_asset
DB_USER=paositra_user
DB_PASSWORD=votre_mot_de_passe
DB_HOST=127.0.0.1
DB_PORT=5432

EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
EMAIL_HOST=smtp.exemple.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=adresse@exemple.com
EMAIL_HOST_PASSWORD=mot_de_passe_smtp
DEFAULT_FROM_EMAIL=adresse@exemple.com
```

En développement, `DJANGO_DEBUG=True` et l'`EMAIL_BACKEND` console suffisent. En production, ajoutez les origines réelles et les options HTTPS :

```dotenv
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=paositra.mg,www.paositra.mg
DJANGO_CSRF_TRUSTED_ORIGINS=https://paositra.mg,https://www.paositra.mg
DJANGO_CORS_ALLOWED_ORIGINS=https://paositra.mg,https://www.paositra.mg
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SESSION_COOKIE_SECURE=True
DJANGO_CSRF_COOKIE_SECURE=True
DJANGO_SECURE_HSTS_SECONDS=31536000
```

Ces noms sont exactement ceux lus par `settings.py`. `DJANGO_SECRET_KEY` devient obligatoire dès que `DJANGO_DEBUG=False` : le serveur refuse de démarrer s'il manque.

::: attention Ne jamais afficher les vraies valeurs
Dans un rapport, une capture d'écran ou un oral, montrez uniquement **les noms** des variables. Si vous devez partager le projet, fournissez un `.env.example` avec des valeurs factices, jamais votre `.env`.
:::

### Astuce pour le développement sans serveur mail

Créer un compte envoie un e-mail contenant le mot de passe temporaire. Sans SMTP configuré, la création échoue (et le compte est supprimé). Pour travailler en local, gardez la ligne suivante :

```dotenv
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```

Le contenu de l'e-mail s'affiche alors **dans le terminal Django**, mot de passe compris. C'est parfait pour tester, et sans risque : rien ne part sur Internet.

::: piege L'ordre des variables n'a pas d'importance, les noms si
`DB_NAME`, `DB_PASSWORD`, etc. sont lus exactement par `settings.py`. Une faute de frappe (`DB_PASSORD`) donne une valeur vide, donc une erreur de connexion PostgreSQL. En cas d'échec, vérifiez d'abord les noms.
:::

## Étape 5 — Créer les tables

```bash
python manage.py migrate
```

Cette commande applique les **migrations** : les fichiers Python du dossier `inventaire/migrations/` décrivent les tables, colonnes, contraintes et index. Django les exécute dans l'ordre (0001, 0002, … 0018). À la fin, PostgreSQL contient toutes les tables.

| Commande utile | Effet |
|---|---|
| `python manage.py showmigrations` | Liste les migrations appliquées (`[X]`) ou non (`[ ]`) |
| `python manage.py makemigrations` | Génère une migration après un changement de modèle |
| `python manage.py sqlmigrate inventaire 0018` | Affiche le SQL d'une migration, sans l'exécuter |

::: note Faut-il lancer `makemigrations` à l'installation ?
Non. Les migrations sont déjà versionnées dans le projet. `makemigrations` sert quand **vous** modifiez un modèle. À l'installation, on ne fait qu'appliquer l'existant : `migrate`.
:::

## Étape 6 — Créer un compte administrateur

```bash
python manage.py createsuperuser
```

Django demande un **username**, un e-mail et un mot de passe. Deux remarques propres à ce projet :

1. Le champ `role` n'est pas demandé : un superutilisateur est traité comme administrateur par le code (`is_superuser`), même sans rôle.
2. Pour créer des comptes **métier** (demandeur, CAME…), utilisez **uniquement l'écran « Utilisateurs »** de l'application. L'API génère un mot de passe temporaire aléatoire, l'envoie par e-mail et impose son changement à la première connexion. La création est volontairement désactivée dans l'admin Django.

::: attention L'admin ne crée plus de comptes
`UtilisateurAdmin.has_add_permission` renvoie `False` et le champ mot de passe a été retiré. Si vous cherchez « Ajouter un utilisateur » dans `/admin/`, vous ne le trouverez pas : c'est normal. L'admin sert à consulter et corriger un compte existant, pas à l'ouvrir.
:::

## Étape 7 — Lancer le backend

```bash
python manage.py runserver
```

Sortie attendue :

```
Starting development server at http://127.0.0.1:8000/
```

Vérifiez dans un navigateur : `http://127.0.0.1:8000/api/auth/me/` doit répondre :

```json
{"authentifie": false}
```

Si vous voyez cette réponse, Django tourne, la base répond et les URLs fonctionnent. C'est le premier test de santé du projet.

::: attention Laissez ce terminal ouvert
Le serveur Django occupe le terminal. Ouvrez un **second** terminal pour le frontend. Pour arrêter Django : `Ctrl + C`.
:::

## Étape 8 — Installer et lancer le frontend

Dans un second terminal, à la racine du projet :

```bash
cd frontend
npm install
npm run dev
```

| Commande | Effet |
|---|---|
| `npm install` | Télécharge React, Vite, React Router… dans `node_modules/` |
| `npm run dev` | Démarre le serveur de développement Vite |

Sortie attendue :

```
  VITE v5.x  ready in ... ms
  ➜  Local:   http://localhost:3000/
```

Ouvrez `http://localhost:3000`. Vous devez voir l'écran de connexion.

### Pourquoi le port 3000 et le proxy ?

`vite.config.js` :

```javascript
server: {
  port: 3000,
  proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } }
}
```

Le frontend appelle `/api/...` **sur son propre port**. Vite intercepte ces requêtes et les transmet à Django sur 8000. Pour le navigateur, tout semble venir du même site : pas de problème CORS, cookies et CSRF fonctionnent naturellement.

::: note `changeOrigin: true`
Cette option réécrit l'en-tête `Host` vers la cible (`127.0.0.1:8000`). Django voit une requête cohérente avec son propre hôte. C'est le réglage standard d'un proxy de développement.
:::

## Étape 9 — Premier parcours de test

1. Connectez-vous avec le **nom complet** (prénom + nom) et le mot de passe.
   - Pour un compte créé via l'écran Utilisateurs : le mot de passe temporaire est dans l'e-mail (ou dans le terminal si `EMAIL_BACKEND=console`).
2. L'application force l'écran **Changer le mot de passe**. C'est le middleware qui agit.
3. Choisissez un mot de passe solide, validez : vous arrivez sur le tableau de bord.
4. Créez les référentiels dans l'ordre : **Catégorie** → **Type d'article**, **Entité**, **Fournisseur**.
5. Créez une **entrée** avec une ligne, puis confirmez la réception en tant qu'agent CAME.
6. Créez un **bon de sortie** en tant que demandeur, soumettez-le, choisissez l'autorité (DSID), autorisez (autorité), effectuez la sortie (CAME).
7. Vérifiez le **stock**, les **articles**, les **mouvements** et le **PDF** du bon physique.

::: astuce Si vous êtes seul pour tester
Créez plusieurs comptes (admin, agent_dsid, dga, agent_came, demandeur, agent_maintenance) et connectez-vous successivement. Un compte Demandeur doit être rattaché à **une** entité. C'est la manière la plus simple de parcourir tout le circuit sans attendre des collègues.
:::

## Étape 10 — Lancer les tests automatiques

```bash
cd backend
source venv/Scripts/activate
python manage.py test --settings=config.settings_test --keepdb --noinput
```

Le projet contient **104 tests** qui couvrent les règles critiques : réception, quantités, rôles, stock réservé, sorties partielles, clôture avec preuve signée, expirations par exemplaire, réparations et reprises directes, comptes, isolation entre directions et parcours complet avec mot de passe temporaire. Tous doivent passer. C'est votre meilleur indicateur que le code est sain.

Trois options méritent une explication :

| Option | Effet |
|---|---|
| `--settings=config.settings_test` | Utilise la base `paositra_test`, les e-mails en mémoire et un hachage rapide |
| `--keepdb` | Conserve la base de test entre deux exécutions : les tests suivants démarrent plus vite |
| `--noinput` | Ne pose aucune question (utile quand la base existe déjà) |

Sans `--settings=config.settings_test`, Django utilise la configuration normale et crée une base dont le nom commence par `test_`. Avec ce fichier, la base s'appelle `paositra_test` et deux garde-fous vérifient qu'elle ne peut pas être la base réelle.

::: note Que testent-ils exactement ?
Des scénarios métier : « un demandeur ne peut pas soumettre le bon d'un autre », « on ne peut pas autoriser plus que le stock disponible », « une sortie partielle ne clôture pas le bon », « un demandeur ne voit pas les articles d'une autre direction », etc. Le module `test_parcours.py` va plus loin : il crée un compte par l'API, lit le mot de passe temporaire dans `mail.outbox`, le change, puis déroule entrée, bon, autorisation, sortie et preuve signée.
:::

::: astuce Voir le détail des tests exécutés
Ajoutez `--verbosity 2` à la commande : Django affiche le nom de chaque test avant son résultat. C'est utile pour retrouver le test qui correspond à une règle avant de modifier le code.
:::

## Les commandes du quotidien

| Besoin | Commande | Dossier |
|---|---|---|
| Activer l'environnement | `source venv/Scripts/activate` | `backend/` |
| Démarrer le backend | `python manage.py runserver` | `backend/` |
| Appliquer des migrations | `python manage.py migrate` | `backend/` |
| Créer une migration | `python manage.py makemigrations` | `backend/` |
| Ouvrir une console Python/Django | `python manage.py shell` | `backend/` |
| Lancer les tests | `python manage.py test --settings=config.settings_test --keepdb --noinput` | `backend/` |
| Démarrer le frontend | `npm run dev` | `frontend/` |
| Construire la version de production | `npm run build` | `frontend/` |
| Prévisualiser le build | `npm run preview` | `frontend/` |

## Les erreurs de démarrage les plus courantes

| Message | Cause probable | Correction |
|---|---|---|
| `connection refused` sur PostgreSQL | Serveur PostgreSQL arrêté ou mauvais port | Démarrer le service, vérifier `DB_HOST`/`DB_PORT` |
| `password authentication failed` | Mauvais `DB_USER`/`DB_PASSWORD` | Corriger le `.env`, vérifier avec `psql` |
| `database "..." does not exist` | Base non créée | Refaire l'étape 2 |
| `ImproperlyConfigured: DJANGO_SECRET_KEY est obligatoire...` | `DJANGO_DEBUG=False` sans clé | Ajouter `DJANGO_SECRET_KEY` dans `.env` |
| `ModuleNotFoundError: django` | Environnement virtuel non activé | `source venv/Scripts/activate` |
| `No module named 'dotenv'` | Dépendances non installées | `pip install -r requirements.txt` |
| `Port 8000 is already in use` | Un autre Django tourne | `python manage.py runserver 8001` ou arrêter l'autre |
| `ECONNREFUSED` dans le navigateur | Backend non démarré | Lancer Django |
| `Invalid HTTP_HOST header` | Hôte absent de `DJANGO_ALLOWED_HOSTS` | Utiliser `127.0.0.1`/`localhost`, ou ajouter le domaine réel |
| 403 CSRF sur un POST | Cookie absent ou origine non autorisée | Recharger la page, vérifier `CSRF_TRUSTED_ORIGINS` |
| Écran blanc React | Erreur JavaScript | Ouvrir la console du navigateur (F12) |
| `npm install` très lent | Réseau ou cache | Réessayer, vérifier le proxy réseau |

Le chapitre 14 détaille le diagnostic de chaque famille d'erreurs.

## Vérifier que tout est en ordre

::: def Checklist d'installation
1. `python --version`, `psql --version`, `node --version` répondent.
2. La base existe et l'utilisateur dédié y accède.
3. `(venv)` apparaît dans le terminal backend.
4. `pip install -r requirements.txt` s'est terminé sans erreur.
5. `backend/.env` contient `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, les variables base et les variables mail.
6. `python manage.py migrate` affiche toutes les migrations appliquées.
7. `python manage.py runserver` répond sur `/api/auth/me/`.
8. `npm install` puis `npm run dev` affichent `http://localhost:3000`.
9. La connexion fonctionne, le changement de mot de passe aussi.
10. `python manage.py test --settings=config.settings_test --keepdb --noinput` : 104 tests OK.
:::

## Aller plus loin : ce qu'il faudrait pour la production

Le projet est configuré pour le **développement**. Pour une mise en production :

| Réglage | Développement | Production |
|---|---|---|
| `DJANGO_DEBUG` | `True` | `False` (obligatoire) |
| `DJANGO_SECRET_KEY` | clé de secours tolérée | obligatoire, longue et aléatoire |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | domaines réels |
| `CSRF_TRUSTED_ORIGINS` / `CORS_ALLOWED_ORIGINS` | origines locales | uniquement les domaines HTTPS réels |
| Cookies sécurisés | désactivés | `DJANGO_SESSION_COOKIE_SECURE=True`, `DJANGO_CSRF_COOKIE_SECURE=True` |
| HTTPS | non | `DJANGO_SECURE_SSL_REDIRECT=True` + certificat |
| Serveur | `runserver` | Gunicorn/Waitress derrière Nginx |
| Fichiers statiques | Vite dev | `collectstatic` + serveur web |
| Médias | Django sert `/media/` | stockage dédié ou serveur web |
| Sauvegardes | aucune | `pg_dump` planifié et testé |
| Secrets | `.env` local | gestionnaire de secrets |
| Admin | ouvert | restreint par IP/VPN |

::: attention Ne déployez jamais avec `DEBUG = True`
En cas d'erreur, Django afficherait la trace, les requêtes SQL et des extraits de configuration à n'importe quel visiteur. C'est la première chose à changer avant toute mise en ligne.
:::
