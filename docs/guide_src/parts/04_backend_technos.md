# Le backend : Python, Django, l'ORM, DRF et PostgreSQL

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Comprendre les technologies du serveur, avec le même principe : définition, analogie, raison du choix, mini-cours, puis exemple réel du projet. À la fin, vous saurez expliquer ce qui se passe entre le clic d'un utilisateur et l'écriture en base de données.</p></div>
:::

## Python : le langage du serveur

Python est un langage de programmation créé en 1991, réputé pour sa lisibilité. Il est **interprété** : un programme appelé interpréteur lit le fichier `.py` et l'exécute ligne par ligne, sans étape de compilation séparée.

::: analogie La recette lue à voix haute
Un langage compilé, c'est une recette traduite entièrement en langue étrangère avant d'être lue. Un langage interprété, c'est un cuisinier qui lit la recette et la traduit au fur et à mesure. Python est plus lent à l'exécution, mais plus rapide à écrire et à corriger.
:::

### Mini-cours Python en huit notions

**1. L'indentation fait partie du code.**

```python
def verifier_stock(quantite):
    if quantite <= 0:
        raise ValueError("Quantité invalide")
    return True
```

Les quatre espaces après `def` et `if` délimitent les blocs. Il n'y a pas d'accolades.

**2. Les types de base.**

```python
reference = "BS-2026-012"     # chaîne
quantite = 5                   # entier
prix = 1250.50                 # décimal
actif = True                   # booléen
absent = None                  # absence de valeur
```

**3. Les listes et les dictionnaires.**

```python
statuts = ["brouillon", "valide", "sorti"]
statuts.append("cloture")            # ajouter
premier = statuts[0]                 # lire par position

article = {"ref": "A-001", "statut": "en_stock"}
article["num_serie"] = "SN-99"       # ajouter une clé
```

**4. Les fonctions.**

```python
def stock_disponible(physique: int, reserve: int) -> int:
    """Stock physique moins stock réservé."""
    return physique - reserve
```

Les annotations `int` et `-> int` sont des indications de type : elles documentent, mais Python ne les impose pas à l'exécution.

**5. Les f-strings.**

```python
reference = "SOR-001"
message = f"Sortie {reference} enregistrée"
```

Le `f` devant les guillemets permet d'insérer des variables entre accolades. Ce projet en utilise partout pour les messages et les références.

**6. Les classes.**

```python
class Article:
    def __init__(self, reference, statut="en_stock"):
        self.reference = reference
        self.statut = statut

    def est_disponible(self):
        return self.statut == "en_stock"


mon_article = Article("A-001")
print(mon_article.est_disponible())  # True
```

Une classe est un **moule** ; une instance est un **objet** fabriqué avec ce moule. `self` désigne l'objet lui-même.

**7. L'héritage.**

```python
class Utilisateur(AbstractUser):
    role = models.CharField(max_length=30, choices=ROLE_CHOICES)
```

`Utilisateur` **hérite** de `AbstractUser` : il reçoit gratuitement les champs `username`, `password`, `email`, `first_name`… et ajoute `role`, `actif`, `entites`. C'est exactement ce que fait le projet : un utilisateur Django standard, enrichi.

**8. Les exceptions.**

```python
from django.core.exceptions import ValidationError

if quantite > disponible:
    raise ValidationError(
        f"Quantité {quantite} > stock disponible {disponible}."
    )
```

On **lève** une exception pour signaler une règle violée. La vue la transformera en réponse HTTP 400.

### L'environnement virtuel et pip

Un **environnement virtuel** est un dossier contenant une copie isolée de Python et des dépendances du projet. Il évite les conflits entre projets.

```bash
# Créer l'environnement (une seule fois)
python -m venv venv

# L'activer (Windows, Git Bash)
source venv/Scripts/activate

# Installer les dépendances listées
pip install -r requirements.txt
```

| Commande | Rôle |
|---|---|
| `pip install paquet` | Installe une bibliothèque |
| `pip freeze` | Liste les versions installées |
| `requirements.txt` | La liste officielle des dépendances du projet |
| `venv/` | Le dossier de l'environnement (jamais versionné) |

::: piege `python` ne trouve pas Django
Si `python manage.py runserver` échoue avec « No module named django », c'est que vous utilisez le Python global au lieu de celui du venv. Utilisez `backend/venv/Scripts/python.exe manage.py runserver`, ou activez le venv avant. C'est l'erreur numéro un du projet.
:::

## Django : le framework du serveur

Django est un framework web Python créé en 2005. Sa devise : « Le framework web pour perfectionnistes avec des délais ». Il fournit d'un coup : un ORM, un panneau d'administration, un système d'authentification, des migrations, une protection CSRF, un serveur de développement.

::: analogie Le kit de construction complet
Avec un langage seul, vous achetez le ciment, les briques et les plans séparément. Avec Django, vous recevez une maison pré-équipée : murs porteurs, électricité, plomberie. Vous décorez et ajoutez des pièces, mais vous ne réinventez pas les fondations. C'est pour cela qu'il est qualifié de « batteries included ».
:::

### Projet et application

- Un **projet** Django est le contenant : réglages, routes principales, serveur. Ici : `backend/config/`.
- Une **application** Django est un module fonctionnel réutilisable. Ici : `backend/inventaire/`, qui contient les modèles, services, vues et tests du métier.

```text
backend/
├── config/          ← le projet (réglages, urls, wsgi)
└── inventaire/      ← l'application métier
```

### Le fichier `manage.py`

C'est la télécommande du projet. Les commandes essentielles :

| Commande | Rôle |
|---|---|
| `python manage.py runserver` | Lance le serveur de développement |
| `python manage.py makemigrations` | Prépare un fichier de migration |
| `python manage.py migrate` | Applique les migrations à la base |
| `python manage.py createsuperuser` | Crée un compte administrateur |
| `python manage.py shell` | Ouvre une console Python connectée à la base |
| `python manage.py test` | Lance les tests |
| `python manage.py check` | Vérifie la configuration |

### Le cycle d'une requête Django

::: raw
<div class="diagram">
<svg viewBox="0 0 760 250" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">
  <defs><marker id="f5" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#1f4e79"/></marker></defs>

  <rect x="10" y="55" width="105" height="58" rx="5" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="62" y="78" text-anchor="middle" font-size="9" font-weight="bold" fill="#0c4a6e">Requête</text>
  <text x="62" y="94" text-anchor="middle" font-size="8" fill="#0c4a6e">HTTP</text>

  <line x1="118" y1="84" x2="134" y2="84" stroke="#1f4e79" stroke-width="1.5" marker-end="url(#f5)"/>

  <rect x="137" y="55" width="105" height="58" rx="5" fill="#f1f5f9" stroke="#94a3b8"/>
  <text x="189" y="74" text-anchor="middle" font-size="8.4" font-weight="bold" fill="#334155">Middleware</text>
  <text x="189" y="89" text-anchor="middle" font-size="7.6" fill="#475569">session, CSRF,</text>
  <text x="189" y="101" text-anchor="middle" font-size="7.6" fill="#475569">mot de passe</text>

  <line x1="245" y1="84" x2="261" y2="84" stroke="#1f4e79" stroke-width="1.5" marker-end="url(#f5)"/>

  <rect x="264" y="55" width="105" height="58" rx="5" fill="#fef3c7" stroke="#d97706"/>
  <text x="316" y="74" text-anchor="middle" font-size="8.4" font-weight="bold" fill="#78350f">URLconf</text>
  <text x="316" y="89" text-anchor="middle" font-size="7.6" fill="#92400e">urls.py choisit</text>
  <text x="316" y="101" text-anchor="middle" font-size="7.6" fill="#92400e">la vue</text>

  <line x1="372" y1="84" x2="388" y2="84" stroke="#1f4e79" stroke-width="1.5" marker-end="url(#f5)"/>

  <rect x="391" y="55" width="105" height="58" rx="5" fill="#dcfce7" stroke="#16a34a"/>
  <text x="443" y="74" text-anchor="middle" font-size="8.4" font-weight="bold" fill="#14532d">Vue</text>
  <text x="443" y="89" text-anchor="middle" font-size="7.6" fill="#166534">droits, validation</text>
  <text x="443" y="101" text-anchor="middle" font-size="7.6" fill="#166534">serializer</text>

  <line x1="499" y1="84" x2="515" y2="84" stroke="#1f4e79" stroke-width="1.5" marker-end="url(#f5)"/>

  <rect x="518" y="55" width="105" height="58" rx="5" fill="#ffedd5" stroke="#ea580c"/>
  <text x="570" y="74" text-anchor="middle" font-size="8.4" font-weight="bold" fill="#7c2d12">Service</text>
  <text x="570" y="89" text-anchor="middle" font-size="7.6" fill="#9a3412">règle métier</text>
  <text x="570" y="101" text-anchor="middle" font-size="7.6" fill="#9a3412">transaction</text>

  <line x1="626" y1="84" x2="642" y2="84" stroke="#1f4e79" stroke-width="1.5" marker-end="url(#f5)"/>

  <rect x="645" y="55" width="105" height="58" rx="5" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="697" y="74" text-anchor="middle" font-size="8.4" font-weight="bold" fill="#4c1d95">ORM</text>
  <text x="697" y="89" text-anchor="middle" font-size="7.6" fill="#5b21b6">SQL</text>
  <text x="697" y="101" text-anchor="middle" font-size="7.6" fill="#5b21b6">PostgreSQL</text>

  <path d="M 697 118 C 697 160, 62 160, 62 120" fill="none" stroke="#94a3b8" stroke-width="1.3" stroke-dasharray="4 3" marker-end="url(#f5)"/>
  <text x="380" y="176" text-anchor="middle" font-size="8.4" fill="#475569">Réponse JSON : 200, 201, 400, 403…</text>

  <text x="380" y="205" text-anchor="middle" font-size="8.6" fill="#64748b">Les middlewares entourent toute la requête : ils peuvent la bloquer avant la vue.</text>
  <text x="380" y="222" text-anchor="middle" font-size="8.6" fill="#64748b">C'est là que le changement de mot de passe obligatoire est vérifié.</text>
</svg>
<div class="legende">Schéma 4.1 — Le trajet d'une requête dans Django.</div>
</div>
:::

### Les fichiers de configuration

| Fichier | Rôle |
|---|---|
| `backend/config/settings.py` | Tous les réglages : base, applications, middlewares, e-mail, CORS |
| `backend/config/urls.py` | Les routes principales (`/admin/`, `/api/`) |
| `backend/inventaire/urls.py` | Les routes de l'API (routeur DRF + vues) |
| `backend/inventaire/apps.py` | La déclaration de l'application |
| `backend/manage.py` | Le point d'entrée des commandes |
| `backend/config/wsgi.py` | L'interface pour un serveur de production |

### Le panneau d'administration

Django fournit gratuitement une interface d'administration à l'adresse `/admin/`. Elle permet de consulter les tables, créer des comptes, corriger une donnée. Le projet l'a **personnalisée** : les modèles sensibles sont en lecture seule, les champs de workflow sont désactivés, et certaines actions passent par les services pour respecter les règles.

::: attention L'admin n'est pas l'application
L'interface `/admin/` sert au dépannage et à la gestion technique. Les utilisateurs métier passent par l'application React. Une modification faite dans l'admin peut contourner certaines règles : c'est pour cela que les champs critiques y sont rendus non modifiables.
:::

## L'ORM : parler aux tables en Python

L'**ORM** (Object-Relational Mapping) traduit les objets Python en requêtes SQL et inversement. Une classe = une table ; une instance = une ligne ; un attribut = une colonne.

```python
class Article(models.Model):
    qr_code = models.CharField(max_length=255, unique=True, blank=True, null=True)
    num_serie = models.CharField(max_length=150, blank=True, null=True)
    ref_article = models.CharField(max_length=150)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_stock')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='articles')
```

Ce bloc crée une table `inventaire_article` avec les colonnes correspondantes. La clé étrangère `type_article` devient une colonne `type_article_id` qui pointe vers la table des types.

::: analogie Le traducteur
Vous parlez français (Python), la base parle SQL. L'ORM est un traducteur assis entre vous : vous dites « donne-moi les articles en stock », il dit `SELECT * FROM article WHERE statut = 'en_stock'`. Vous n'avez pas besoin d'apprendre le SQL pour travailler, mais le comprendre aide à diagnostiquer les lenteurs.
:::

### Les querysets

```python
# Tous les articles en stock
Article.objects.filter(statut='en_stock')

# Les lignes autorisées ou validées d'un type
LigneBSortie.objects.filter(
    type_article=type_article,
    etat_ligne__in=('autorisee', 'validee', 'partiellement_sortie'),
)

# Une seule ligne précise
bon = BonSortie.objects.get(pk=bon_id)
```

| Écriture | Sens |
|---|---|
| `filter(...)` | Toutes les lignes qui correspondent |
| `exclude(...)` | Toutes sauf celles qui correspondent |
| `get(...)` | Exactement une ligne (erreur sinon) |
| `order_by('-date')` | Tri décroissant |
| `count()` | Nombre de lignes |
| `exists()` | Vrai s'il y a au moins une ligne |
| `__in`, `__isnull`, `__gte` | Comparaisons avancées |

Un queryset est **paresseux** : il ne contacte la base qu'au moment où l'on utilise vraiment les données (boucle, conversion en liste, comptage). C'est une optimisation automatique, mais qui surprend au début.

### Les relations

| Relation | Exemple | Sens |
|---|---|---|
| Clé étrangère `ForeignKey` | `Article.type_article` | Plusieurs articles pour un type |
| `related_name` | `type_article.articles.all()` | Le chemin inverse |
| `ManyToManyField` | `Sortie.articles` | Plusieurs articles par sortie, et réciproquement |
| `on_delete=PROTECT` | Type utilisé par un article | Interdit la suppression du type |
| `on_delete=CASCADE` | Lignes d'un bon | Supprime les lignes avec le bon |

::: def PROTECT et CASCADE
`PROTECT` empêche la suppression d'un objet référencé : impossible de supprimer un type d'article tant qu'un article l'utilise. `CASCADE` supprime automatiquement les objets dépendants : supprimer un bon supprime ses lignes. Le projet utilise `PROTECT` partout où l'historique doit être conservé, et `CASCADE` uniquement pour les objets sans valeur historique propre.
:::

### `select_related` : éviter l'effet N+1

```python
Article.objects.select_related('type_article__categorie')
```

Sans `select_related`, afficher 100 articles puis le nom de leur type déclenche 1 requête pour les articles + 100 requêtes pour les types. C'est l'effet **N+1**. Avec `select_related`, Django fait une **jointure** et récupère tout en une requête. Le projet l'utilise dans les listes et les exports.

### Transactions et verrous

```python
with transaction.atomic():
    type_verrouille = TypeArticle.objects.select_for_update().get(pk=type_article.pk)
    type_verrouille.quantite_stock -= quantite
    type_verrouille.save(update_fields=['quantite_stock'])
```

- `transaction.atomic()` : tout ou rien. Si une exception survient, toutes les écritures du bloc sont annulées.
- `select_for_update()` : pose un **verrou** sur la ligne jusqu'à la fin de la transaction. Deux magasiniers qui valident en même temps ne peuvent pas lire le même stock de 1 et le décrémenter deux fois.

::: analogie Le vestiaire
Un seul casier, deux personnes qui tendent le ticket en même temps. Sans verrou, les deux croient le casier libre. Avec le verrou, la deuxième attend que la première ait fini. C'est exactement le rôle de `select_for_update`.
:::

## Les migrations : l'histoire de la base

Une **migration** est un fichier Python qui décrit une modification de la structure de la base. Django les applique dans l'ordre et garde une trace de celles déjà appliquées.

::: analogie Les plans de la maison
Chaque migration est un plan daté : « le 12 mars, on ajoute une porte ». Le maçon (Django) applique les plans dans l'ordre. Si vous ajoutez un plan, vous ne redessinez pas toute la maison : vous ajoutez la modification.
:::

| Type de migration | Contenu | Exemple du projet |
|---|---|---|
| **Schéma** | Ajout de colonne, de table, de contrainte | `0015_article_cle_licence...`, `0017_article_date_expiration`, `0018_reparation_date_restitution_and_more` |
| **Données** | Transformation de lignes existantes | `0016_donnees_lot4.py` |

### Le cycle de travail

```bash
# 1. Modifier models.py
# 2. Générer le fichier de migration
python manage.py makemigrations

# 3. Vérifier le fichier généré (toujours !)
# 4. Appliquer
python manage.py migrate
```

### Exemple : la migration de schéma 0015

```python
operations = [
    migrations.AddField(
        model_name='article',
        name='statut',
        field=models.CharField(
            choices=[('en_stock', 'En stock (CAME)'), ('sorti', 'Sorti (chez le demandeur)'),
                     ('en_reparation', 'En réparation'), ('hors_service', 'Hors service')],
            default='en_stock', max_length=20,
        ),
    ),
    ...
]
```

Cette migration ajoute le statut des articles, leur détenteur, les champs de réception des entrées et le modèle `Reparation`.

### Exemple : la migration de données 0016

```python
def marquer_entrees_existantes_receptionnees(apps, schema_editor):
    """Les entrées antérieures ont déjà crédité le stock : elles sont réputées reçues."""
    Entree = apps.get_model('inventaire', 'Entree')
    LigneEntree = apps.get_model('inventaire', 'LigneEntree')

    Entree.objects.update(statut='receptionnee')
    LigneEntree.objects.filter(quantite_recue__isnull=True).update(
        quantite_recue=F('quantite')
    )
```

Une migration de données ne change pas la structure : elle **remplit** les nouvelles colonnes pour les lignes existantes. Ici, les anciennes entrées avaient déjà crédité le stock ; on les marque donc comme réceptionnées, sinon elles apparaîtraient comme « en attente » alors que leur stock est déjà compté.

### Les migrations 0017 et 0018

Deux migrations récentes illustrent les évolutions du projet, toutes deux purement structurelles :

- **`0017_article_date_expiration`** ajoute `date_expiration` sur `Article`. Une licence peut ainsi expirer à une date propre à son exemplaire, sans changer celle du type.
- **`0018_reparation_date_restitution_and_more`** ajoute `entite_origine`, `date_restitution` et `restituee_par` sur `Reparation`, puis met à jour les choix de `Mouvement.type_mouvement` (nouvelle valeur `restitution`) et de `Reparation.etat` (nouvelle valeur `restituee_entite`). Aucune donnée existante n'est réécrite : les nouveaux champs restent vides tant qu'ils ne sont pas utilisés.

::: attention Ne jamais modifier une migration déjà appliquée
Si vous éditez un fichier déjà appliqué en base, votre base et celle d'un collègue divergent. En cas d'erreur : créez une **nouvelle** migration corrective. La seule exception est une migration jamais appliquée nulle part, en début de développement.
:::

### Le graphe des migrations

Les 18 migrations forment une chaîne : `0001` dépend de rien, `0002` dépend de `0001`, etc. `0018` dépend de `0017`. Django refuse d'appliquer une migration si sa dépendance manque. Cette chaîne explique pourquoi on ne peut pas « sauter » une migration.

## Django REST Framework : exposer l'API

DRF est une extension de Django spécialisée dans les API. Elle apporte trois outils principaux : les **serializers**, les **viewsets** et le **routeur**.

::: analogie La douane
Un **serializer** est un agent de douane : il vérifie que les données entrantes sont valides (type, longueur, obligation), les traduit en objet Python, puis traduit l'objet sortant en JSON. Il refuse les passeports mal remplis avec un message clair.
:::

### Le serializer

```python
class DecisionLigneSerializer(serializers.Serializer):
    quantite = serializers.IntegerField(min_value=0)
    motif = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )
```

Ce serializer valide la décision d'une autorité : la quantité doit être un entier positif ou nul, le motif est facultatif. Si le client envoie `quantite: "abc"`, DRF répond automatiquement 400 avec un message précis.

Un `ModelSerializer` fait la même chose mais génère les champs à partir du modèle :

```python
class BonSortieSerializer(serializers.ModelSerializer):
    lignes = LigneBSortieSerializer(many=True, read_only=True)
    entite_nom = serializers.CharField(source='entite.nom_entite', read_only=True)
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)
```

Ici, `entite_nom` n'existe pas comme colonne : il est calculé à la lecture en suivant la relation. `statut_libelle` transforme `en_attente_autorisation` en texte lisible.

### Le viewset et le routeur

Un **viewset** regroupe les opérations CRUD d'une ressource dans une seule classe. Le **routeur** génère automatiquement les URL correspondantes.

```python
router = DefaultRouter()
router.register('bons-sortie', BonSortieViewSet, basename='bonsortie')
router.register('articles', ArticleViewSet, basename='article')
```

`router.register` crée sans effort : liste, détail, création, modification, suppression. Les actions personnalisées sont ajoutées avec `@action`.

### Une action personnalisée, expliquée ligne par ligne

```python
@action(detail=True, methods=['post'], serializer_class=BonSortieSerializer)
@gerer_erreurs_metier
def soumettre(self, request, pk=None):
    """BROUILLON -> EN_ATTENTE_CHOIX_AUTORITE."""
    bon_sortie = services.soumettre_bon_sortie(self.get_object(), request.user)
    return Response(BonSortieSerializer(bon_sortie).data)
```

- `@action(detail=True, methods=['post'])` : crée l'URL `/api/bons-sortie/{id}/soumettre/`, accessible en POST uniquement.
- `@gerer_erreurs_metier` : convertit les erreurs métier en réponses 400 ou 403 (voir chapitre 8).
- `self.get_object()` : récupère le bon, en vérifiant les droits de lecture.
- `services.soumettre_bon_sortie(...)` : applique la règle métier dans une transaction.
- `Response(...)` : renvoie le bon à jour en JSON.

::: note La vue est mince, le service est gros
Vous remarquerez que la vue ne contient presque aucune règle. C'est volontaire : la vue s'occupe du transport (HTTP, JSON, droits d'accès), le service s'occupe du métier. Cette séparation rend les règles testables sans passer par HTTP.
:::

### Les permissions

DRF propose des classes de permission (`IsAuthenticated`, `IsAdminUser`). Le projet va plus loin : il filtre les querysets selon le rôle et vérifie les rôles dans les services.

| Niveau | Question posée | Où |
|---|---|---|
| Authentification | « Qui es-tu ? » | Session Django |
| Permission de vue | « Peux-tu accéder à cette famille d'objets ? » | `permission_classes` |
| Filtrage du queryset | « Quels objets peux-tu voir ? » | `get_queryset` |
| Règle métier | « As-tu le droit de faire cette action précise ? » | `services._verifier_role` |

## PostgreSQL : la base de données

PostgreSQL est un système de gestion de base de données **relationnel** : les données sont rangées dans des tables reliées par des clés.

::: analogie Le classeur à intercalaires
Une base de données est un classeur. Chaque table est un intercalaire. Chaque ligne est une fiche. La clé primaire est le numéro de fiche ; la clé étrangère est une note « voir fiche n° 42 ». Les contraintes sont les règles du classeur : pas deux fiches avec le même numéro, pas de fiche qui renvoie à une fiche inexistante.
:::

### Mini-cours SQL en une page

| Concept | Définition | Exemple |
|---|---|---|
| **Table** | Un ensemble de lignes de même structure | `inventaire_article` |
| **Colonne** | Un attribut | `ref_article`, `statut` |
| **Clé primaire** | Identifiant unique d'une ligne | `id` |
| **Clé étrangère** | Référence vers une ligne d'une autre table | `type_article_id` |
| **Index** | Un annuaire pour accélérer les recherches | Index sur `operation_ref` |
| **Contrainte** | Une règle vérifiée par la base | `unique`, `NOT NULL`, `CHECK` |
| **Transaction** | Un groupe d'opérations tout ou rien | Sortie de stock |
| **Jointure (JOIN)** | Combiner deux tables sur une clé | Article + son type |

L'équivalent SQL d'un queryset Django :

```python
# Python / ORM
Article.objects.filter(statut='en_stock').count()
```

```sql
-- SQL généré (simplifié)
SELECT COUNT(*) FROM inventaire_article WHERE statut = 'en_stock';
```

### Pourquoi PostgreSQL et pas SQLite ?

SQLite est un fichier unique, pratique pour les prototypes. PostgreSQL est un vrai serveur de base de données, avec :

- des **transactions** robustes et des **verrous** fiables (essentiels pour le stock) ;
- des **contraintes** vérifiées (unicité, clés étrangères, règles CHECK) ;
- la gestion de **plusieurs utilisateurs simultanés** ;
- des types avancés (dates, JSON, texte) et de bonnes performances.

La décision du projet est explicite : **PostgreSQL dès le développement**, jamais SQLite. Travailler dès le début sur la même technologie que la production évite les mauvaises surprises.

### La connexion depuis Django

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'paositra_smart_asset'),
        'USER': os.getenv('DB_USER', 'postgres'),
        'PASSWORD': os.getenv('DB_PASSWORD', ''),
        'HOST': os.getenv('DB_HOST', '127.0.0.1'),
        'PORT': os.getenv('DB_PORT', '5432'),
    }
}
```

Le pilote `psycopg` fait le lien entre Python et PostgreSQL. Les identifiants viennent de variables d'environnement, jamais du code versionné.

## La sécurité, en six notions

| Notion | Ce que c'est | Dans le projet |
|---|---|---|
| **Hachage** | Transformation irréversible d'un mot de passe | Django hache avec PBKDF2 ; on ne stocke jamais le mot de passe en clair |
| **Session** | Un identifiant stocké dans un cookie | Cookie `sessionid`, renvoyé à chaque requête |
| **CSRF** | Protection contre les formulaires falsifiés | Jeton `csrftoken` + en-tête `X-CSRFToken` |
| **CORS** | Autorisation d'appels entre origines | `CORS_ALLOWED_ORIGINS` limité à localhost |
| **Permissions** | Contrôle des droits par rôle | Vérifications dans `services.py` et `views.py` |
| **Secrets** | Identifiants hors du code | Fichier `.env`, ignoré par Git |

::: analogie Le hachage, c'est le hachoir à viande
On peut transformer un steak en haché, jamais l'inverse. Un mot de passe haché ne peut pas être « dé-haché ». Pour vérifier un mot de passe, on hache celui saisi et on compare les empreintes. Même si la base fuite, les mots de passe restent protégés (si les mots de passe sont solides).
:::

### Les règles de mot de passe

Django impose par défaut : une longueur minimale, une complexité, l'interdiction des mots de passe trop communs et des similitudes avec les informations personnelles. Le projet ajoute :

- un **mot de passe temporaire** généré à la création du compte ;
- une **expiration de 24 heures** ;
- un **changement obligatoire** à la première connexion, garanti par un middleware ;
- un renvoi de mot de passe temporaire par e-mail.

### Injection SQL et XSS

- **Injection SQL** : un utilisateur malveillant tente d'insérer du SQL dans un champ. L'ORM de Django **paramètre** les requêtes, ce qui neutralise l'attaque. Il ne faut jamais construire du SQL à la main avec des chaînes concaténées.
- **XSS** : un utilisateur tente d'insérer du JavaScript dans une page vue par d'autres. React **échappe** les valeurs affichées ; il faut éviter `dangerouslySetInnerHTML`.

## Git et GitHub : l'historique du code

**Git** enregistre des instantanés du projet appelés **commits**. **GitHub** héberge ces instantanés en ligne.

| Commande | Rôle |
|---|---|
| `git status` | Voir les fichiers modifiés |
| `git add fichier` | Préparer un fichier pour le prochain commit |
| `git commit -m "message"` | Enregistrer un instantané |
| `git log` | Voir l'historique |
| `git push` | Envoyer vers GitHub |
| `git pull` | Récupérer les modifications distantes |

Le fichier `.gitignore` liste ce qui ne doit **jamais** être versionné : `venv/`, `node_modules/`, `__pycache__/`, `*.pyc`, `backend/.env`, les fichiers `media/` et les sauvegardes. Un secret poussé sur GitHub est un secret compromis : il faut le changer immédiatement.

::: attention `.env` n'est pas un fichier de configuration comme les autres
Il contient les mots de passe de la base et du serveur e-mail. Il est ignoré par Git et fourni séparément à chaque poste, à partir du modèle `.env.example`. Ne le collez jamais dans un chat, un rapport ou une capture d'écran.
:::

## Les bibliothèques annexes

| Bibliothèque | Rôle | Où |
|---|---|---|
| `python-dotenv` | Lire le fichier `.env` | `settings.py` |
| `django-cors-headers` | Autoriser les origines du frontend | `settings.py` |
| `openpyxl` | Générer des fichiers Excel | `views.py` (exports) |
| `reportlab` | Générer des PDF | Bons de sortie, exports |
| `psycopg` | Pilote PostgreSQL | Connexion à la base |

## Ce qu'il faut retenir

::: def Les cinq idées du chapitre
1. **Python** est le langage du serveur ; **Django** fournit la structure, l'ORM, l'admin et la sécurité.
2. L'**ORM** traduit les objets Python en SQL ; les **migrations** font évoluer la base de façon versionnée.
3. **DRF** expose l'API avec des **serializers** (validation/traduction) et des **viewsets** (guichets).
4. **PostgreSQL** garantit les transactions et les contraintes ; le stock ne peut pas être corrompu par deux clics simultanés.
5. La sécurité repose sur **sessions, CSRF, permissions, hachage et secrets hors du code**.
:::
