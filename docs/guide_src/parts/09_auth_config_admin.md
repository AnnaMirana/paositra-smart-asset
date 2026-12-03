# Authentification, configuration et administration

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Comprendre comment un agent se connecte, comment le système l'oblige à changer son mot de passe temporaire, comment le projet est configuré, et pourquoi l'interface d'administration elle-même respecte les règles métier. Ce sont les fichiers <code>auth_api.py</code>, <code>middleware.py</code>, <code>config/settings.py</code>, <code>config/urls.py</code> et <code>admin.py</code>.</p></div>
:::

## `auth_api.py` : se connecter avec son nom

```python
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def login_view(request):
    nom_complet = str(request.data.get('nom') or '').strip()
    password = str(request.data.get('password') or '')
```

Trois décorateurs, trois rôles :

| Décorateur | Effet | Pourquoi |
|---|---|---|
| `@authentication_classes([])` | Aucune authentification exigée | On se connecte justement parce qu'on ne l'est pas |
| `@permission_classes([AllowAny])` | Accès public | Idem |
| `@ensure_csrf_cookie` | Force l'envoi du cookie `csrftoken` | React pourra le renvoyer dans l'en-tête `X-CSRFToken` |

```python
morceaux = nom_complet.split()
if len(morceaux) < 2:
    return Response({'erreur': 'Veuillez saisir votre prénom et votre nom.'}, status=400)

first_name = morceaux[0]
last_name = ' '.join(morceaux[1:])

candidats = Utilisateur.objects.filter(
    first_name__iexact=first_name,
    last_name__iexact=last_name,
    actif=True,
    is_active=True,
)

user = None
for candidat in candidats:
    utilisateur_authentifie = authenticate(request, username=candidat.username, password=password)
    if utilisateur_authentifie is not None:
        user = utilisateur_authentifie
        break
```

Pourquoi ne pas demander le username ? Parce que les agents retiennent leur **prénom et nom**, pas un identifiant technique. Le serveur :

1. découpe la saisie : premier mot = prénom, le reste = nom (gère les noms composés) ;
2. cherche les comptes actifs qui correspondent (`iexact` = insensible à la casse) ;
3. essaie le mot de passe sur chacun : un seul doit correspondre.

::: analogy Le vestiaire
Plusieurs manteaux peuvent porter la même étiquette « Jean Rakoto ». Pour savoir lequel est le vôtre, le vestiaire demande la clé (le mot de passe). Le nom identifie un groupe de manteaux, la clé identifie le bon.
:::

::: attention Deux personnes au même nom
Si deux comptes ont exactement le même prénom et nom et que leurs mots de passe sont différents, la connexion fonctionne : le mot de passe départage. Si les deux avaient le **même** mot de passe, le premier compte trouvé serait connecté. C'est un cas limite à connaître ; une règle d'unicité sur le nom complet serait une amélioration possible.
:::

### L'expiration du mot de passe temporaire

```python
if (
    user.doit_changer_mot_de_passe
    and user.mot_de_passe_temporaire_expire_le
    and timezone.now() > user.mot_de_passe_temporaire_expire_le
):
    return Response({
        'erreur': "Le mot de passe temporaire a expiré. Contactez l'administrateur pour en recevoir un nouveau."
    }, status=400)

django_login(request, user)
return Response(_profil(user))
```

- Mot de passe temporaire **expiré** → connexion refusée, même si le mot de passe est correct.
- Sinon → `django_login` crée la **session** et le cookie `sessionid`.
- La réponse renvoie le profil complet (`_profil`), que React stocke dans son contexte.

Le message d'erreur de connexion est le même pour « nom inconnu », « mot de passe faux » et « compte désactivé » : `Nom ou mot de passe incorrect, ou compte désactivé.` Cela évite de révéler si un compte existe (énumération).

### `_profil` : ce que le frontend reçoit

```python
return {
    'id': user.id,
    'nom_complet': f'{user.first_name} {user.last_name}'.strip(),
    'email': user.email,
    'role': user.role,
    'role_libelle': _role_libelle(user),
    'entites': [entite.id for entite in entites],
    'entite_unique': entite_unique,
    'authentifie': True,
    'is_staff': user.is_staff,
    'is_superuser': user.is_superuser,
    'doit_changer_mot_de_passe': user.doit_changer_mot_de_passe,
}
```

React utilise ce profil pour :

- afficher le nom dans l'en-tête ;
- masquer les menus interdits (`role`) ;
- préremplir l'entité (`entite_unique`) ;
- forcer l'écran de changement de mot de passe (`doit_changer_mot_de_passe`).

::: note `role_libelle` est recalculé côté serveur
Le dictionnaire `_role_libelle` duplique les libellés du modèle. Pourquoi ne pas utiliser `get_role_display()` ? Pour forcer « Administrateur » même pour un superutilisateur dont le rôle stocké serait vide. C'est un cas particulier assumé.
:::

### `me`, `changer_mot_de_passe`, `logout`

```python
@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def me(request):
    if not request.user.is_authenticated:
        return Response({'authentifie': False})
    return Response(_profil(request.user))
```

`me` est **public** : au chargement de la page, React demande « qui suis-je ? ». La réponse `{"authentifie": false}` n'est pas une erreur : c'est une information.

```python
if not user.check_password(ancien):
    return Response({'erreur': 'Le mot de passe actuel est incorrect.'}, status=400)
if nouveau != confirmation:
    return Response({'erreur': 'Les deux nouveaux mots de passe ne correspondent pas.'}, status=400)
try:
    validate_password(nouveau, user)
except Exception as exc:
    messages = getattr(exc, 'messages', ['Mot de passe invalide.'])
    return Response({'erreur': ' '.join(messages)}, status=400)

user.set_password(nouveau)
user.doit_changer_mot_de_passe = False
user.mot_de_passe_temporaire_expire_le = None
user.save()

from django.contrib.auth import update_session_auth_hash
update_session_auth_hash(request, user)
```

Quatre contrôles puis trois effets :

| Contrôle | Pourquoi |
|---|---|
| Ancien mot de passe correct | Empêche quelqu'un qui a volé la session de changer le mot de passe |
| Nouveau = confirmation | Évite les fautes de frappe |
| `validate_password` | Longueur, mot de passe courant, similarité avec le nom… |
| — | Puis : changement, drapeaux remis à zéro, session maintenue |

::: attention `update_session_auth_hash` est indispensable
Changer le mot de passe **invalide** les sessions existantes (Django les relie au hash du mot de passe). Sans `update_session_auth_hash`, l'utilisateur serait déconnecté immédiatement après son changement. Cette ligne conserve la session courante tout en invalidant les autres.
:::

`logout_view` appelle `django_logout` et renvoie `{"deconnecte": true}`. Simple, mais indispensable.

## `middleware.py` : le portier du premier jour

```python
class ForcerChangementMotDePasseMiddleware:
    ROUTES_AUTORISEES = (
        "/api/auth/me/",
        "/api/auth/logout/",
        "/api/auth/changer-mot-de-passe/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (
            request.path.startswith("/api/")
            and user is not None
            and user.is_authenticated
            and getattr(user, "doit_changer_mot_de_passe", False)
            and request.path not in self.ROUTES_AUTORISEES
        ):
            return JsonResponse({
                "code": "password_change_required",
                "erreur": "Vous devez changer votre mot de passe avant de continuer.",
            }, status=403)
        return self.get_response(request)
```

Ce middleware s'exécute **après** `AuthenticationMiddleware` (qui a rempli `request.user`). Tant que le drapeau `doit_changer_mot_de_passe` est vrai, **toutes** les routes `/api/` sont bloquées sauf trois : consulter son profil, se déconnecter, changer le mot de passe.

Pourquoi un middleware et pas une vérification dans chaque vue ? Parce qu'il y a plus de 40 endpoints. Un oubli dans une seule vue ouvrirait une brèche. Le middleware est **impossible à contourner** depuis le code des vues.

::: note Le code `password_change_required`
Le JSON contient un champ `code` en plus du message. Le frontend peut ainsi distinguer « mot de passe à changer » d'un simple refus de droit (403), et rediriger vers le bon écran au lieu d'afficher « accès refusé ». C'est un contrat entre le backend et le frontend.
:::

::: piege L'ordre des middlewares compte
Dans `settings.py`, `ForcerChangementMotDePasseMiddleware` est placé **après** `AuthenticationMiddleware` et **avant** `MessageMiddleware`. S'il était avant l'authentification, `request.user` serait un utilisateur anonyme et le blocage ne fonctionnerait jamais. L'ordre est une règle de dépendance, pas un détail.
:::

## `config/settings.py` : des réglages pilotés par l'environnement

### Les secrets et le mode viennent du `.env`

```python
def _env_bool(nom, defaut=False):
    valeur = os.environ.get(nom)
    if valeur is None:
        return defaut
    return valeur.strip().lower() in {'1', 'true', 'yes', 'on'}

def _env_list(nom, defaut):
    valeur = os.environ.get(nom)
    if valeur is None:
        return list(defaut)
    return [element.strip() for element in valeur.split(',') if element.strip()]

DEBUG = _env_bool('DJANGO_DEBUG', True)

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '').strip()
if not SECRET_KEY:
    if os.environ.get('SECRET_KEY'):
        warnings.warn(
            "La variable SECRET_KEY est ignorée par ce projet ; "
            "utilisez DJANGO_SECRET_KEY.",
            RuntimeWarning,
        )
    if not DEBUG:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY est obligatoire lorsque DJANGO_DEBUG=False."
        )
    SECRET_KEY = 'dev-only-insecure-key-change-before-deployment'

ALLOWED_HOSTS = _env_list('DJANGO_ALLOWED_HOSTS', ['localhost', '127.0.0.1'])
CSRF_TRUSTED_ORIGINS = _env_list('DJANGO_CSRF_TRUSTED_ORIGINS', [...])
CORS_ALLOWED_ORIGINS = _env_list('DJANGO_CORS_ALLOWED_ORIGINS', [...])
```

Ce bloc est le cœur de la configuration. Trois comportements sont volontaires :

1. **En développement**, `DEBUG` vaut `True` par défaut et une clé de secours permet de démarrer immédiatement. C'est confortable, mais cette clé est publiquement connue.
2. **En production**, il faut écrire `DJANGO_DEBUG=False`. Si `DJANGO_SECRET_KEY` manque alors, Django **refuse de démarrer** avec `ImproperlyConfigured`. Mieux vaut un serveur qui ne démarre pas qu'un serveur qui tourne avec une clé publique.
3. L'ancien nom `SECRET_KEY` est détecté pour éviter un faux sentiment de sécurité : le projet émet un avertissement et continue avec la clé de développement. Le nom officiel est bien `DJANGO_SECRET_KEY`.

Les fonctions `_env_bool` et `_env_list` évitent de répéter la conversion. `_env_bool` accepte `1`, `true`, `yes`, `on` (insensible à la casse). `_env_list` découpe une liste séparée par des virgules, par exemple `DJANGO_ALLOWED_HOSTS=paositra.mg,www.paositra.mg`.

La base reste lue de la même manière :

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME'),
        'USER': os.environ.get('DB_USER'),
        'PASSWORD': os.environ.get('DB_PASSWORD'),
        'HOST': os.environ.get('DB_HOST'),
        'PORT': os.environ.get('DB_PORT'),
        'OPTIONS': {'client_encoding': 'UTF8'},
    }
}
```

::: attention Ne jamais lire ni afficher `backend/.env`
Ce fichier contient les identifiants PostgreSQL et SMTP. Il est exclu de Git par `.gitignore`. Dans un rapport, un oral ou une capture d'écran, on montre les **noms** des variables, jamais leurs valeurs. Le projet fournit normalement un `.env.example` avec des valeurs factices.
:::

Si le `.env` manque, Django peut démarrer en développement avec les valeurs par défaut, mais la connexion à PostgreSQL échouera à la première requête. Le message pointe vers la base, pas vers le `.env` manquant : pensez-y lors du débogage. Le chapitre 12 donne la liste complète des variables.

### Les options de production, désactivées par défaut

```python
SECURE_SSL_REDIRECT = _env_bool('DJANGO_SECURE_SSL_REDIRECT', False)
SESSION_COOKIE_SECURE = _env_bool('DJANGO_SESSION_COOKIE_SECURE', False)
CSRF_COOKIE_SECURE = _env_bool('DJANGO_CSRF_COOKIE_SECURE', False)
SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_SECURE_HSTS_SECONDS', '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = SECURE_HSTS_SECONDS > 0
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
```

| Réglage | Effet | Pourquoi il est désactivé en développement |
|---|---|---|
| `SECURE_SSL_REDIRECT` | Redirige HTTP vers HTTPS | Le serveur local n'a pas de certificat |
| `SESSION_COOKIE_SECURE` | Le cookie de session ne part que par HTTPS | Sinon, pas de connexion en `http://localhost` |
| `CSRF_COOKIE_SECURE` | Même règle pour le cookie CSRF | Les écritures échoueraient en local |
| `SECURE_HSTS_SECONDS` | Demande au navigateur de toujours utiliser HTTPS | Difficile à annuler pendant les tests |
| `SECURE_CONTENT_TYPE_NOSNIFF` | Empêche le navigateur de deviner un type de fichier | Toujours actif, sans gêne |
| `SECURE_PROXY_SSL_HEADER` | Fait confiance à `X-Forwarded-Proto` derrière un proxy | Utile seulement derrière Nginx/Waitress |

En production, ces valeurs s'activent **ensemble**, après avoir vérifié que HTTPS fonctionne. Activer `SECURE_SSL_REDIRECT` trop tôt coupe l'accès au site et rend le diagnostic plus difficile.

### Les applications et le modèle utilisateur

```python
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'inventaire',
]

AUTH_USER_MODEL = 'inventaire.Utilisateur'
```

- Les six applications `django.contrib.*` fournissent admin, authentification, sessions, messages et fichiers statiques.
- `rest_framework` active l'API.
- `corsheaders` autorise le frontend (port 3000) à appeler le backend (port 8000).
- `inventaire` est l'application métier.
- `AUTH_USER_MODEL` indique à Django d'utiliser **notre** modèle utilisateur partout (admin, `request.user`, `authenticate`…).

### CORS et CSRF

```python
CSRF_TRUSTED_ORIGINS = _env_list('DJANGO_CSRF_TRUSTED_ORIGINS', [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
])

CORS_ALLOWED_ORIGINS = _env_list('DJANGO_CORS_ALLOWED_ORIGINS', [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
])

CORS_ALLOW_CREDENTIALS = True
```

| Réglage | Ce qu'il autorise |
|---|---|
| `CORS_ALLOWED_ORIGINS` | Le navigateur accepte les réponses de l'API pour ces origines |
| `CORS_ALLOW_CREDENTIALS` | Les cookies de session sont envoyés avec les requêtes |
| `CSRF_TRUSTED_ORIGINS` | Django accepte le jeton CSRF venant de ces origines |

En développement, Vite utilise le port 3000 (et parfois 5173). En production, ces deux listes doivent contenir **uniquement** les domaines réels, par exemple `https://paositra.mg`. On ne met jamais `*` avec `CORS_ALLOW_CREDENTIALS = True` : cela reviendrait à laisser n'importe quel site utiliser la session de l'agent.

Sans le proxy Vite, le navigateur verrait deux origines différentes (3000 et 8000) et bloquerait les requêtes. Le proxy évite ce problème en développement, mais ces réglages restent nécessaires si l'on appelle l'API directement.

::: note `CORS` et `CSRF` ne protègent pas la même chose
**CORS** est une règle du **navigateur** : quels sites peuvent lire les réponses d'un autre site. **CSRF** est une protection du **serveur** : un site tiers ne peut pas faire agir l'utilisateur à son insu. Les deux sont complémentaires, pas redondants.
:::

### Le reste des réglages

| Réglage | Valeur par défaut | Commentaire |
|---|---|---|
| `DEBUG` | `DJANGO_DEBUG`, sinon `True` | À passer explicitement à `False` en production |
| `ALLOWED_HOSTS` | `localhost`, `127.0.0.1` | En production, lister les domaines réels via `DJANGO_ALLOWED_HOSTS` |
| `CSRF_TRUSTED_ORIGINS` | origines locales | Liste séparée par virgules, pilotée par l'environnement |
| `CORS_ALLOWED_ORIGINS` | origines locales | Même principe, sans joker en production |
| `LANGUAGE_CODE` | `en-us` | Interface Django en anglais, messages applicatifs en français |
| `TIME_ZONE` | `UTC` | Les dates sont stockées en UTC, converties à l'affichage |
| `USE_TZ` | `True` | Recommandé : évite les ambiguïtés d'heure |
| `MEDIA_ROOT` | `backend/media` | Dossier des fichiers téléversés |
| `EMAIL_TIMEOUT` | `20` | Évite un blocage si le serveur SMTP ne répond pas |
| `AUTH_PASSWORD_VALIDATORS` | 4 validateurs | Similarité, longueur minimale, mots de passe courants, tout numérique |

::: attention `DEBUG = True` expose des informations
En cas d'erreur, Django affiche la trace complète, les requêtes SQL et les réglages. C'est parfait en développement, **dangereux** en production. C'est pourquoi le projet refuse de démarrer en mode production sans `DJANGO_SECRET_KEY`, et pourquoi `DEBUG` ne doit jamais rester à `True` sur un serveur accessible.
:::

### Un fichier de réglages réservé aux tests

Le projet contient aussi `config/settings_test.py`. Il hérite de `settings.py`, puis change uniquement ce qui doit être différent pendant les tests :

```python
os.environ.setdefault('DJANGO_SECRET_KEY', 'test-only-secret-not-for-production')
from .settings import *

TEST_DB_NAME = os.environ.get('TEST_DB_NAME', 'paositra_test')
if not (TEST_DB_NAME.startswith('test_') or TEST_DB_NAME.endswith('_test')):
    raise ImproperlyConfigured("La base de test doit être nommée test_... ou ..._test.")
if TEST_DB_NAME == DATABASES['default']['NAME']:
    raise ImproperlyConfigured("La base de test ne doit jamais être la base réelle.")

DEBUG = False
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']
DATABASES['default']['NAME'] = TEST_DB_NAME
DATABASES['default']['TEST'] = {'NAME': TEST_DB_NAME}
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
```

Trois garde-fous méritent d'être retenus :

- **Le nom de la base est vérifié** : elle doit commencer par `test_` ou finir par `_test`, et être différente de la base de développement. Une faute de frappe ne peut donc pas vider les données réelles.
- **Les e-mails restent en mémoire** (`locmem`) : les tests peuvent lire `mail.outbox` sans envoyer de message.
- **Le hachage des mots de passe est allégé** (`MD5`) uniquement pour aller plus vite. Ce réglage ne doit jamais servir en production.

Le chapitre 12 montre la commande exacte pour lancer les tests avec ce fichier.

## `config/urls.py` : trois portes

```python
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('inventaire.urls')),
    path('api-auth/', include('rest_framework.urls')),
]
```

| Chemin | Destination |
|---|---|
| `/admin/` | Interface d'administration Django |
| `/api/` | Toute l'API de l'application |
| `/api-auth/` | Connexion/déconnexion de l'API navigable DRF (outil de développement) |

En production, `/api-auth/` et `/admin/` sont souvent restreints par adresse IP ou désactivés.

## `admin.py` : l'administration qui obéit aux règles

L'admin Django est une interface puissante… trop puissante. Sans précaution, un administrateur pourrait créer un mouvement à la main, modifier un stock, valider un bon : toutes les règles du projet seraient contournées. Le fichier `admin.py` verrouille donc l'essentiel.

### La base : lecture seule

```python
class LectureSeuleAdmin(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
```

Appliquée à `LigneBSortie`, `Intervient`, `Sortie`, `LigneSortie`, `Mouvement` et `Reparation`. Ces objets naissent **uniquement** des services. L'admin les consulte, ne les fabrique pas.

### Le stock n'est jamais saisi

```python
@admin.register(TypeArticle)
class TypeArticleAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom_type_article', 'marque', 'categorie', 'gestion_individuelle', 'quantite_stock')
    readonly_fields = ('quantite_stock',)
```

Le stock apparaît dans la liste mais est **non modifiable** dans le formulaire. Seuls les services y touchent.

### Les entrées passent par le service

```python
def save_formset(self, request, form, formset, change):
    if formset.model != LigneEntree:
        return super().save_formset(request, form, formset, change)
    for obj in formset.save(commit=False):
        if obj.pk is None:
            services.ajouter_ligne_entree_en_attente(
                entree=obj.entree, type_article=obj.type_article, quantite=obj.quantite,
            )
    formset.save_m2m()
```

C'est un point remarquable : même dans l'admin, une nouvelle ligne d'entrée ne crée **pas** de stock immédiatement. Elle passe par le service, exactement comme l'application React. Le stock n'est crédité qu'à la confirmation de réception par le CAME. **Une seule règle, deux interfaces.**

::: note Pourquoi ne pas appeler `LigneEntree.objects.create` ?
Parce que la règle « une entrée réceptionnée est figée » doit s'appliquer. `ajouter_ligne_entree_en_attente` vérifie le statut et lève une erreur claire. Écrire directement contournerait cette vérification. C'est le principe du **point d'entrée unique**.
:::

### Les bons de sortie dans l'admin

```python
def get_readonly_fields(self, request, obj=None):
    champs = ['statut', 'utilisateur', 'autorite_choisie', 'autorite_choisie_par', 'autorite_choisie_le']
    if obj is not None and obj.statut != 'brouillon':
        champs += ['reference_bs', 'document', 'date_bs', 'entite']
    return champs

def has_delete_permission(self, request, obj=None):
    return obj is None or obj.statut == 'brouillon'
```

- Le circuit (statut, autorité) n'est jamais saisi à la main.
- Un bon non brouillon devient **entièrement figé** (référence, date, entité).
- Seul un brouillon est supprimable.
- L'`Inline` des lignes applique la même règle : ajout/modification/suppression autorisés uniquement sur un brouillon.

### L'utilisateur dans l'admin : corriger, jamais créer ni changer le mot de passe

```python
class UtilisateurAdminForm(UserChangeForm):
    email = forms.EmailField(required=True, label="Adresse e-mail")
    password = None  # retiré : le mot de passe se gère uniquement via l'application

    class Meta(UserChangeForm.Meta):
        model = Utilisateur
        fields = '__all__'

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        comptes = Utilisateur.objects.filter(email__iexact=email)
        if self.instance.pk:
            comptes = comptes.exclude(pk=self.instance.pk)
        if comptes.exists():
            raise forms.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return email

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get('role')
        entites = cleaned.get('entites')
        if entites is None:
            entites = self.instance.entites.all() if self.instance.pk else []
        nombre_entites = len(entites)
        if role == 'demandeur' and nombre_entites != 1:
            self.add_error('entites',
                "Un compte Demandeur doit être associé à exactement une entité.")
        if role != 'demandeur' and nombre_entites:
            self.add_error('entites',
                "Seuls les comptes Demandeur peuvent être associés à une entité.")
        return cleaned


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    form = UtilisateurAdminForm
    list_display = ('username', 'email', 'role', 'actif',
                    'doit_changer_mot_de_passe', 'is_staff')
    fieldsets = (
        (None, {'fields': ('username',)}),
        ('Informations personnelles',
         {'fields': ('first_name', 'last_name', 'email')}),
        ('Permissions',
         {'fields': ('is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Paositra', {'fields': (
            'role', 'actif', 'entites',
            'doit_changer_mot_de_passe', 'mot_de_passe_temporaire_expire_le',
        )}),
    )
    readonly_fields = ('doit_changer_mot_de_passe',
                       'mot_de_passe_temporaire_expire_le')

    def has_add_permission(self, request):
        return False

    def user_change_password(self, request, id, form_url=''):
        raise PermissionDenied(
            "Le mot de passe se change depuis l'application, "
            "via le renvoi d'un mot de passe temporaire."
        )
```

Ce bloc illustre une décision forte : **un seul chemin de création de compte**. L'écran « Utilisateurs » de l'application appelle l'API, qui génère un mot de passe temporaire aléatoire, l'envoie par e-mail, marque le compte comme devant changer ce mot de passe, et supprime le compte si l'envoi échoue. Si l'admin Django créait un compte à la main, ce circuit serait contourné : mot de passe inconnu, e-mail absent, expiration non posée.

L'admin reste utile pour **corriger** un compte : rôle, entité, adresse e-mail, activation/désactivation, statut `is_staff`. Mais :

- `has_add_permission` renvoie `False` : pas de création manuelle ;
- le champ `password` est retiré du formulaire (`password = None`) ;
- `user_change_password` lève `PermissionDenied` : même l'URL directe `/admin/.../password/` est fermée ;
- l'e-mail est obligatoire et unique sans tenir compte de la casse ;
- un demandeur doit avoir exactement une entité, les autres rôles aucune ;
- les drapeaux de mot de passe temporaire sont en lecture seule : ils sont pilotés par l'application.

::: attention `role` et entité : une cohérence vérifiée aux deux portes
Le formulaire admin et le serializer de l'API appliquent la même règle : demandeur ⇒ une entité, autres rôles ⇒ zéro entité. Une correction faite dans l'admin ne peut donc pas créer un compte incohérent que l'API refuserait. C'est le principe « une règle, deux interfaces ».
:::

::: note Et `createsuperuser` ?
La commande `python manage.py createsuperuser` reste disponible pour créer le **premier** compte technique, avant que l'application ne soit accessible. C'est un outil d'amorçage, pas le chemin normal de création des comptes métier.
:::

## Récapitulatif sécurité

| Menace | Protection | Fichier |
|---|---|---|
| Accès sans connexion | Session + `IsAuthenticated` | settings, views |
| Accès hors rôle | Querysets filtrés + `_exiger_roles` + services | views, services |
| Lecture des données d'une autre direction | Filtre par entité sur bons, sorties, mouvements, articles, stock | views |
| Réparations internes visibles par un demandeur | `ReparationViewSet` renvoie une liste vide au demandeur | views |
| Falsification d'entité | Entité imposée par `perform_create` | views |
| Modification du statut | `read_only_fields` | serializers |
| Première connexion non sécurisée | Middleware de changement obligatoire | middleware |
| Mot de passe temporaire éternel | Expiration 24 h + vérification au login | auth_api |
| Création de compte hors circuit | Création admin désactivée, API uniquement | admin, serializers |
| Modification du mot de passe via l'admin | Champ retiré + URL refusée | admin |
| E-mail manquant ou dupliqué | Validation formulaire + serializer | admin, serializers |
| Vol de session après changement de mot de passe | `update_session_auth_hash` + invalidation | auth_api |
| Fichiers dangereux | Extension + taille | serializers |
| Injection de formules Excel | Préfixe apostrophe | views |
| Suppression de données utilisées | `PROTECT` + 409 | models, views |
| Suppression d'historique | Admin en lecture seule | admin |
| Énumération de comptes | Message de connexion unique | auth_api |
| Fuite de secrets | `.env` non versionné | settings, `.gitignore` |

## Ce qu'il faut retenir

::: def Les six idées du chapitre
1. La connexion se fait par **nom complet + mot de passe**, avec session et CSRF.
2. Le **middleware** bloque tout tant que le mot de passe temporaire n'est pas changé.
3. Les réglages sensibles viennent du **`.env`**, jamais du code versionné ; en production, l'absence de `DJANGO_SECRET_KEY` empêche le démarrage.
4. L'**admin** est bridé : lecture seule sur l'historique, services obligatoires pour les entrées, aucune création de compte ni changement de mot de passe.
5. La sécurité est **en couches** : session, rôle, queryset, serializer, service, base.
6. L'**isolation par entité** est une règle de lecture : un demandeur ne voit que les données de son entité, même s'il devine une URL.
:::
