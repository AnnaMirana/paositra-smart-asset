# L'API : serializers.py et views.py

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Comprendre comment le backend parle au frontend : les <strong>serializers</strong> traduisent les objets Python en JSON et valident les entrées ; les <strong>vues</strong> reçoivent les requêtes HTTP, appliquent les permissions, appellent les services et renvoient les réponses. C'est la couche « accueil » de l'application.</p></div>
:::

## Le rôle des serializers

Un serializer fait trois métiers :

1. **Sortie (lecture)** : transformer un objet Django (`BonSortie`) en dictionnaire JSON que React comprend.
2. **Entrée (écriture)** : vérifier et convertir les données reçues (`{"quantite": 3}`) en types Python sûrs.
3. **Bouclier** : marquer certains champs en lecture seule pour que le client ne puisse pas les falsifier (stock, statut, quantités décidées…).

::: analogie Le douanier du format
Le serializer est un **douanier** posté entre le monde Python (objets, dates, relations) et le monde JSON (texte). À l'aller, il emballe proprement les objets pour le transport. Au retour, il vérifie que le colis est conforme avant de le laisser entrer : bonnes clés, bons types, valeurs autorisées.
:::

## La validation des fichiers téléversés

```python
def verifier_document(fichier):
    """Contrôle minimal du nom, du type déclaré et de la taille d'un document."""
    if not fichier:
        return

    extensions_autorisees = {'.pdf', '.png', '.jpg', '.jpeg'}
    extension = Path(fichier.name).suffix.lower()

    if extension not in extensions_autorisees:
        raise serializers.ValidationError(
            "Format non autorisé. Utilisez un fichier PDF, PNG ou JPG."
        )

    taille_max = 10 * 1024 * 1024
    if fichier.size > taille_max:
        raise serializers.ValidationError(
            "Le fichier dépasse la taille maximale autorisée de 10 Mo."
        )
```

- `Path(...).suffix.lower()` : récupère l'extension (`.PDF` devient `.pdf`).
- Liste blanche stricte : PDF, PNG, JPG/JPEG. Pas de Word, pas de ZIP.
- Limite de 10 Mo : `10 * 1024 * 1024` octets.
- La fonction est appelée par les trois endpoints de téléversement (document d'entrée, justificatif de bon, preuve de sortie).

::: attention Ce contrôle est « minimal »
Le code fait confiance à l'extension et au type déclaré par le navigateur. Un fichier malveillant renommé en `.pdf` passerait ce filtre. Pour une mise en production réelle, on ajouterait une vérification du **contenu** (signature binaire) et un stockage hors du serveur web. C'est une amélioration à mentionner si le jury creuse la sécurité.
:::

## Les serializers de référentiels

```python
class TypeArticleSerializer(serializers.ModelSerializer):
    categorie_nom = serializers.CharField(source='categorie.nom_categorie', read_only=True)
    stock_physique = serializers.IntegerField(source='quantite_stock', read_only=True)
    stock_reserve = serializers.SerializerMethodField()
    stock_disponible_pour_autorisation = serializers.SerializerMethodField()
    jours_restants = serializers.SerializerMethodField()
    etat_expiration = serializers.SerializerMethodField()
```

Trois techniques à retenir :

| Technique | Exemple | Ce qu'elle fait |
|---|---|---|
| `source='...'` | `categorie.nom_categorie` | Va chercher une valeur dans une relation |
| `read_only=True` | `stock_physique` | Champ calculé, jamais accepté en écriture |
| `SerializerMethodField` | `stock_reserve` | Appelle une méthode `get_<champ>` pour calculer |

```python
def get_stock_reserve(self, obj):
    from . import services
    return services.stock_reserve(obj)

def get_jours_restants(self, obj):
    if not obj.date_expiration:
        return None
    from django.utils import timezone
    return (obj.date_expiration - timezone.localdate()).days

def get_etat_expiration(self, obj):
    ...
    if jours < 0:
        return 'expire'
    if jours <= obj.jours_alerte:
        return 'bientot'
    return 'ok'
```

Le **import local** de `services` évite un import circulaire (`services` importe `models`, les serializers importent `services`). `etat_expiration` produit trois valeurs (`expire`, `bientot`, `ok`) que l'interface utilise pour colorer les alertes.

`ArticleSerializer` reprend la même logique pour l'expiration, mais au niveau de l'**exemplaire** :

```python
date_expiration_effective = serializers.SerializerMethodField()
date_expiration_source = serializers.SerializerMethodField()
jours_alerte = serializers.IntegerField(source='type_article.jours_alerte', read_only=True)
jours_restants = serializers.SerializerMethodField()
etat_expiration = serializers.SerializerMethodField()
```

La date effective est celle de l'article si elle existe, sinon celle du type. `date_expiration_source` vaut `article` ou `type` : l'interface peut ainsi afficher « date propre à cet exemplaire » ou « date héritée du type ». Les exports Excel/PDF héritent automatiquement de ces champs, puisqu'ils partent des données du serializer.

::: note `read_only_fields` protège les stocks
`quantite_stock` figure dans `fields` **et** dans `read_only_fields`. Résultat : l'API renvoie le stock, mais ignore toute tentative de le modifier. Sans cela, un appel `PATCH /types-article/5/ {"quantite_stock": 999}` inventerait du stock.
:::

## `EntreeSerializer` : un document et ses lignes

```python
class EntreeSerializer(serializers.ModelSerializer):
    lignes = LigneEntreeSerializer(many=True, read_only=True)
    fournisseur_nom = serializers.CharField(source='fournisseur.nom_fournisseur', read_only=True)
    utilisateur_nom = serializers.SerializerMethodField()
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)
    reception_confirmee_par_nom = serializers.SerializerMethodField()
    document_fichier_url = serializers.SerializerMethodField()
    reception_partielle = serializers.SerializerMethodField()
```

- `lignes` imbriquées en lecture : une entrée arrive avec ses lignes, jamais on ne les écrit via ce serializer.
- `get_<champ>_display` : Django fournit automatiquement le libellé lisible d'un champ à `choices` (`en_attente_reception` → « En attente de réception CAME »).
- `get_document_fichier_url` construit une URL **absolue** (`http://serveur/media/...`) à partir de la requête, pour que React puisse télécharger le fichier.
- `reception_partielle` :

```python
def get_reception_partielle(self, obj):
    if obj.statut != 'receptionnee':
        return False
    return any(
        (ligne.quantite_recue or 0) < ligne.quantite
        for ligne in obj.lignes.all()
    )
```

Une entrée réceptionnée est « partielle » si au moins une ligne a reçu moins que prévu. Le frontend s'en sert pour afficher un badge d'avertissement.

```python
def validate(self, attrs):
    origine = attrs.get('origine', getattr(self.instance, 'origine', None))
    fournisseur = attrs.get('fournisseur', getattr(self.instance, 'fournisseur', None))
    if origine == 'achat' and fournisseur is None:
        raise serializers.ValidationError({
            'fournisseur': "Un fournisseur est obligatoire pour un achat."
        })
    return attrs
```

La méthode `validate` s'exécute après la validation champ par champ. Elle répète la règle du modèle, mais au niveau API : le client reçoit une erreur claire **400** avec le nom du champ fautif, au lieu d'une erreur de base.

## Les serializers du workflow

### `DecisionLigneSerializer`

```python
class DecisionLigneSerializer(serializers.Serializer):
    quantite = serializers.IntegerField(min_value=0)
    motif = serializers.CharField(required=False, allow_blank=True, allow_null=True)
```

C'est un serializer « d'entrée » pur (pas de modèle) : il valide juste le corps de la requête `POST /lignes-bsortie/{id}/autoriser/`. `min_value=0` autorise le refus. Le motif est facultatif ici mais rendu obligatoire par le service dans certains cas : **la règle métier reste dans le service**, pas dans le serializer.

::: note Une validation, deux endroits ?
Le serializer protège la **forme** (un entier ≥ 0). Le service protège le **fond** (pas plus que demandé, motif si réduction, stock suffisant). Cette séparation est saine : la forme est propre à l'API, le fond est commun à tous les canaux (web, mobile, script).
:::

### `BonSortieSerializer`

```python
class BonSortieSerializer(serializers.ModelSerializer):
    lignes = LigneBSortieSerializer(many=True, read_only=True)
    entite_nom = serializers.CharField(source='entite.nom_entite', read_only=True)
    statut_libelle = serializers.CharField(source='get_statut_display', read_only=True)
    autorite_choisie_libelle = serializers.CharField(
        source='get_autorite_choisie_display', read_only=True, allow_null=True)
    ...
    class Meta:
        read_only_fields = [
            'id', 'statut', 'utilisateur', 'lignes', 'autorite_choisie',
            'autorite_choisie_par', 'autorite_choisie_le',
            'motif_cloture', 'cloture_par', 'cloture_par_nom', 'cloture_le',
        ]
```

Le champ `statut` est **en lecture seule** : le client ne peut pas décider que son bon est validé. Seuls les services changent le statut. Idem pour `autorite_choisie` et la clôture. C'est la traduction, dans le serializer, du principe « le serveur est l'autorité ».

Le détail d'un bon expose aussi `preuves_manquantes` : la liste des références de sorties dont le justificatif signé n'a pas encore été déposé. Le frontend s'en sert pour désactiver ou expliquer le refus de clôture, et le service `cloturer_reliquat` applique la même règle côté serveur.

## `SortieInputSerializer` : le cas multipart

```python
class SortieInputSerializer(serializers.Serializer):
    bon_sortie = serializers.PrimaryKeyRelatedField(queryset=BonSortie.objects.all())
    date_sortie = serializers.DateField()
    livraisons = LivraisonLigneInputSerializer(many=True, required=False)

    def to_internal_value(self, data):
        if hasattr(data, 'getlist'):
            data = {key: data.get(key) for key in data.keys()}
        elif hasattr(data, 'copy'):
            data = data.copy()

        livraisons = data.get('livraisons') if hasattr(data, 'get') else None
        if isinstance(livraisons, str):
            try:
                data['livraisons'] = json.loads(livraisons)
            except json.JSONDecodeError:
                raise serializers.ValidationError({
                    'livraisons': 'Le format des livraisons doit être une liste JSON valide.'
                })
        return super().to_internal_value(data)
```

Pourquoi cette gymnastique ? L'endpoint accepte à la fois du **JSON** et du **multipart/form-data** (parce qu'on peut joindre une preuve). En multipart, une liste de dictionnaires ne peut pas être transmise directement : le frontend l'envoie sérialisée en texte JSON. Ce code détecte une chaîne, la décode, et la remplace par une vraie liste Python. `QueryDict.getlist` sert à repérer le format formulaire.

::: piege `live` ou `livraisons` ?
Le nom exact du champ compte : `livraisons` (avec un seul « i » après le « r »). Une faute de frappe produit une liste vide, donc une erreur « Sélectionnez au moins un article » côté service. En cas de bug de sortie, vérifiez d'abord les clés envoyées par le frontend.
:::

## `MouvementSerializer` : relier un mouvement à sa sortie

```python
def _sortie_associee(self, obj):
    if not obj.operation_ref:
        return None
    return Sortie.objects.filter(ref_sortie=obj.operation_ref).only('id', 'ref_sortie', 'document_livraison').first()
```

Les mouvements de sortie portent `operation_ref = SOR-...`, qui est la référence de la sortie. Le serializer retrouve ainsi la sortie associée pour afficher un bouton « preuve ». `only(...)` limite les colonnes lues.

```python
def get_utilisateur_nom(self, obj):
    nom_snapshot = (obj.utilisateur_nom_saisi or '').strip()
    if nom_snapshot and nom_snapshot != 'Nom non renseigné':
        return nom_snapshot
    if obj.utilisateur:
        return obj.utilisateur.get_full_name().strip() or obj.utilisateur.username
    return nom_snapshot or 'Nom non renseigné'
```

Priorité au **snapshot** (le nom au moment de l'opération), avec repli sur le compte si le snapshot est vide ou générique. C'est la traduction dans l'API de la double identité.

::: attention Coût des requêtes
`_sortie_associee` est appelée trois fois par mouvement (`sortie_id`, `sortie_ref`, `preuve_disponible`), soit jusqu'à trois requêtes par ligne affichée. Pour un gros journal, cela peut être lent. Une optimisation consisterait à annoter le queryset dans la vue. C'est un compromis assumé : simplicité d'abord, optimisation si besoin.
:::

## Les comptes utilisateurs

```python
def validate(self, attrs):
    role = attrs.get('role', getattr(self.instance, 'role', None))
    entites = attrs.get('entites')
    if entites is None:
        entites = list(self.instance.entites.all()) if self.instance else []

    if role == 'demandeur' and len(entites) != 1:
        raise serializers.ValidationError({
            'entites': "Un compte Demandeur doit être associé à exactement une entité."
        })
    if role != 'demandeur' and entites:
        raise serializers.ValidationError({
            'entites': "Seuls les comptes Demandeur peuvent être associés à une entité."
        })
    return attrs
```

Règle symétrique : **demandeur = exactement une entité**, **tout autre rôle = aucune entité**. Cette règle est vérifiée à la création **et** à la modification. Elle explique aussi pourquoi la vue des bons force l'entité du bon à partir du profil : impossible de demander pour une autre entité.

### Le mot de passe temporaire

```python
base = slugify(f'{first_name}.{last_name}') or email.split('@')[0]
username = base
suffix = 1
while Utilisateur.objects.filter(username=username).exists():
    suffix += 1
    suffix_text = str(suffix)
    username = f'{base[:150-len(suffix_text)]}{suffix_text}'

alphabet = string.ascii_letters + string.digits + '!@#$%_-'
temporary_password = ''.join(secrets.choice(alphabet) for _ in range(20))
```

- Le **nom de connexion** (interne) est un slug : `jean.rakoto`. En cas de doublon, un suffixe : `jean.rakoto2`.
- Le mot de passe temporaire fait 20 caractères tirés avec `secrets` (générateur cryptographiquement sûr, pas `random`).
- 24 heures de validité, changement obligatoire à la première connexion.

```python
with transaction.atomic():
    utilisateur = Utilisateur(**validated_data)
    ...
    utilisateur.set_password(temporary_password)
    utilisateur.save()
    utilisateur.entites.set(entites)
    ...  # préparation du message

try:
    sent = send_mail(..., [email], fail_silently=False)
    if sent != 1:
        raise RuntimeError('Envoi du message non confirmé.')
except Exception:
    logger.exception(...)
    utilisateur.delete()
    raise serializers.ValidationError({
        'email': "Le compte n'a pas été créé car l'envoi du mot de passe temporaire a échoué."
    })
```

L'ordre est réfléchi :

1. La transaction crée le compte **puis se termine** (commit).
2. L'e-mail est envoyé **après** le commit : un envoi lent ne garde pas la base verrouillée.
3. Si l'envoi échoue, le compte est **supprimé** et une erreur 400 explique pourquoi. Sans cette suppression, un compte existerait avec un mot de passe que personne ne connaît.

::: attention Un compte supprimé peut laisser des traces
Ici la suppression est sans danger : le compte vient d'être créé et n'a encore rien fait. Dans le reste du projet, les utilisateurs ne sont jamais supprimés (`PROTECT`), seulement désactivés. Ne généralisez pas ce `delete()` à d'autres cas.
:::

## Les vues : fines, mais vigilantes

::: def Une vue DRF en une phrase
Une vue reçoit une requête déjà authentifiée, choisit le **queryset visible** pour cet utilisateur, valide les données via un serializer, appelle **un** service, et renvoie une réponse HTTP. Elle ne contient aucune règle de stock.
:::

### `gerer_erreurs_metier` : le traducteur d'exceptions

```python
def gerer_erreurs_metier(vue):
    @functools.wraps(vue)
    def enveloppe(*args, **kwargs):
        try:
            return vue(*args, **kwargs)
        except DjangoValidationError as e:
            return Response({'erreur': ' '.join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoPermissionDenied as e:
            return Response({'erreur': str(e) or 'Action non autorisée.'}, status=status.HTTP_403_FORBIDDEN)
    return enveloppe
```

Les services lèvent des exceptions Django **pures** (sans connaître HTTP). Ce décorateur les convertit : `ValidationError` → 400 avec `{"erreur": "..."}`, `PermissionDenied` → 403. Sans lui, une exception métier produirait une erreur 500 illisible.

::: note `functools.wraps`
Ce décorateur recopie le nom et la docstring de la fonction d'origine. DRF s'en sert pour nommer les routes (`soumettre`, `effectuer`…). Sans lui, toutes les actions s'appelleraient `enveloppe` et le routeur serait perdu.
:::

### `_filtrer` : filtres de liste robustes

```python
def _filtrer(queryset, request, champs):
    champs_booleens = {'gestion_individuelle'}
    for champ in champs:
        valeur = request.query_params.get(champ)
        if valeur is None or valeur == '':
            continue
        if champ in champs_booleens:
            normalisee = valeur.strip().lower()
            if normalisee in {'true', '1', 'oui'}:
                valeur = True
            elif normalisee in {'false', '0', 'non'}:
                valeur = False
            else:
                raise DRFValidationError({champ: 'Valeur booléenne invalide. Utilise true ou false.'})
        queryset = queryset.filter(**{champ: valeur})
    return queryset
```

Les paramètres d'URL arrivent toujours en **texte**. `?gestion_individuelle=false` deviendrait la chaîne `"false"`, considérée comme vraie en Python ! Ce code convertit explicitement, et refuse une valeur ambiguë. Les autres filtres passent tels quels à l'ORM (`?statut=sorti`).

### `_exiger_roles` : le portier des vues

```python
def _exiger_roles(request, *roles):
    user = request.user
    if not user.is_authenticated or not getattr(user, 'actif', True):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Compte inactif ou non authentifié.')
    if not (_est_admin(user) or _role(user) in roles):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Votre rôle ne permet pas cette action.')
```

Même logique que `_verifier_role` côté service, mais pour les actions qui ne passent pas par un service (téléversements, options de sortie). `getattr(..., True)` : si l'objet utilisateur n'a pas d'attribut `actif` (cas Anonyme), on considère actif et c'est `is_authenticated` qui tranche.

### `_reponse_fichier` : servir un document

```python
def _reponse_fichier(fichier):
    if not fichier:
        raise Http404('Document non disponible.')
    try:
        fichier.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404('Fichier introuvable sur le stockage.')
    nom = fichier.name.rsplit('/', 1)[-1]
    content_type = mimetypes.guess_type(nom)[0] or 'application/octet-stream'
    return FileResponse(fichier, as_attachment=False, filename=nom, content_type=content_type)
```

- Fichier absent en base → 404.
- Fichier présent en base mais disparu du disque → 404 aussi (message distinct).
- `rsplit('/', 1)[-1]` : extrait le nom sans le chemin.
- `as_attachment=False` : le PDF s'ouvre dans le navigateur au lieu d'être téléchargé.
- Le `content_type` est deviné à partir de l'extension ; à défaut, `application/octet-stream`.

### `ExporterMixin` : Excel et PDF

```python
def _lignes_export(self):
    serializer = self.get_serializer(self.filter_queryset(self.get_queryset()), many=True)
    data = serializer.data
    ...
    def valeur_export(value):
        texte = str(value if value is not None else '')
        if texte.startswith(('=', '+', '-', '@')):
            texte = "'" + texte
        return texte
```

::: attention La protection contre l'injection de formules
Dans Excel, une cellule qui commence par `=`, `+`, `-` ou `@` est interprétée comme une **formule**. Un nom d'article malveillant comme `=HYPERLINK("http://pirate")` s'exécuterait à l'ouverture du fichier. Le préfixe apostrophe force Excel à traiter la valeur comme du texte. C'est une vraie protection de sécurité, souvent oubliée dans les projets étudiants : mentionnez-la à l'oral.
:::

`export_excel` utilise **openpyxl** : création d'un classeur, écriture des lignes, largeur de colonnes calculée puis bornée (12 à 45 caractères). `export_pdf` utilise **reportlab** : tableau paysage, en-tête bleu, lignes alternées. Les deux exports héritent automatiquement des **permissions** : `get_queryset()` renvoie déjà seulement ce que l'utilisateur a le droit de voir.

::: note `pdf_safe`
`str(value).encode('latin-1', 'replace').decode('latin-1')` remplace les caractères non latins (é, è, …) pour les polices PDF standard. Les accents sont donc parfois remplacés : c'est une limite connue de reportlab sans police Unicode. Les PDF générés par `bon_physique` utilisent `escape()` mais restent en Helvetica standard.
:::

### `SuppressionProtegeeMixin` : 409 au lieu de 500

```python
class SuppressionProtegeeMixin:
    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {'erreur': "Suppression impossible : cet élément est utilisé par d'autres données (historique conservé)."},
                status=status.HTTP_409_CONFLICT,
            )
```

Sans ce mixin, supprimer une catégorie utilisée par un type d'article lèverait `ProtectedError` → **500**. Ici, l'utilisateur reçoit un **409 Conflict** et un message compréhensible. Le code HTTP 409 signifie « conflit avec l'état actuel de la ressource ».

## Les querysets filtrés par rôle : la sécurité centrale

La règle d'or est dans les vues : **chaque rôle ne voit que ce qui le concerne**. Exemple avec `BonSortieViewSet` :

```python
def get_queryset(self):
    qs = super().get_queryset()
    user = self.request.user
    role = _role(user)
    if role == 'agent_validation' and not _est_admin(user):
        return qs.none()
    if role == 'demandeur' and not _est_admin(user):
        entite_ids = list(user.entites.values_list('id', flat=True))
        if len(entite_ids) != 1:
            return qs.none()
        qs = qs.filter(entite_id=entite_ids[0], utilisateur=user)
    elif role == 'agent_came' and not _est_admin(user):
        qs = qs.filter(statut__in=['valide', 'partiellement_sorti', 'sorti', 'cloture'])
    elif role in ('dg', 'dga', 'directeur_dsid') and not _est_admin(user):
        qs = qs.filter(autorite_choisie=role)
    qs = _filtrer(qs, self.request, ['statut', 'entite'])
    return qs
```

| Rôle | Voit |
|---|---|
| `agent_validation` (ancien) | Rien (`qs.none()`) |
| `demandeur` | Uniquement **ses propres** bons, dans **son** entité |
| `agent_came` | Uniquement les bons déjà validés ou traités |
| `dg` / `dga` / `directeur_dsid` | Uniquement les bons où **il est l'autorité choisie** |
| `agent_dsid` | Tous (il doit choisir l'autorité) |
| `admin` / superuser | Tous |

::: attention `qs.none()` plutôt qu'une erreur
Un demandeur sans entité unique reçoit une **liste vide**, pas une erreur. C'est volontaire : l'utilisateur ne voit rien, et l'administrateur corrige son profil. Une erreur 403 révélerait des informations sur l'existence de données. Le principe de moindre privilège s'applique aussi à l'information.
:::

Le même schéma est répété pour `LigneBSortieViewSet`, `IntervientViewSet`, `SortieViewSet` et `MouvementViewSet`. La règle est dupliquée, ce qui est un point d'attention : une évolution du circuit doit être répercutée dans plusieurs vues. Une factorisation serait une amélioration possible.

### Forcer l'entité côté serveur

```python
def perform_create(self, serializer):
    user = self.request.user
    if _role(user) == 'demandeur' and not _est_admin(user):
        ids = list(user.entites.values_list('id', flat=True))
        if len(ids) != 1:
            raise DRFValidationError({'entite': 'Le compte demandeur doit être associé à exactement une entité par l’administrateur.'})
        serializer.save(utilisateur=user, entite_id=ids[0])
    else:
        serializer.save(utilisateur=user)
```

Un demandeur ne peut **pas** choisir l'entité : elle est imposée par son profil. Même s'il fabrique une requête à la main avec une autre entité, `perform_create` écrase la valeur. C'est une protection contre la falsification d'identité (IDOR).

### Modifier ou supprimer un bon

```python
def perform_update(self, serializer):
    if not _est_admin(self.request.user) and serializer.instance.utilisateur_id != self.request.user.id:
        raise DRFValidationError('Vous ne pouvez modifier que vos propres bons.')
    if serializer.instance.statut != 'brouillon':
        raise DRFValidationError("Un bon de sortie soumis ne peut plus être modifié.")
    ...

def perform_destroy(self, instance):
    if instance.statut != 'brouillon':
        raise DRFValidationError("Seul un brouillon peut être supprimé.")
    instance.delete()
```

- Seul le **créateur** modifie son bon (admin excepté).
- Seul un **brouillon** est modifiable ou supprimable.
- Un bon soumis est **figé** : son contenu est désormais une demande officielle.

## Les actions personnalisées

Le routeur DRF crée automatiquement `list`, `retrieve`, `create`… Les actions `@action` ajoutent des routes métier :

| Endpoint | Méthode | Rôle requis | Service appelé | Réponse |
|---|---|---|---|---|
| `POST /entrees/{id}/ajouter-ligne/` | POST | agent_dsid, agent_came | `ajouter_ligne_entree_en_attente` | 201 + ligne |
| `POST /entrees/{id}/confirmer-reception/` | POST | agent_came (service) | `confirmer_reception_entree` | entrée mise à jour |
| `POST /entrees/{id}/televerser-document/` | POST | agent_came | — | entrée mise à jour |
| `POST /bons-sortie/{id}/soumettre/` | POST | demandeur, agent_direction | `soumettre_bon_sortie` | bon mis à jour |
| `POST /bons-sortie/{id}/choisir-autorite/` | POST | agent_dsid | `choisir_autorite` | bon mis à jour |
| `POST /lignes-bsortie/{id}/autoriser/` | POST | autorité choisie (service) | `autoriser_ligne` | ligne mise à jour |
| `GET /sorties/options/?bon_sortie=` | GET | agent_came | — | lignes livrables + articles dispo |
| `POST /sorties/effectuer/` | POST | agent_came (service) | `effectuer_sortie` | sortie créée (201) |
| `POST /sorties/cloturer-reliquat/` | POST | agent_came (service) | `cloturer_reliquat` | bon clôturé |
| `GET /sorties/{id}/bon-physique/` | GET | authentifié | — | PDF signable |
| `POST /sorties/{id}/televerser-preuve/` | POST | agent_came | — | sortie mise à jour |
| `POST /reparations/envoyer/` | POST | maintenance/CAME (service) | `envoyer_en_reparation` | 201 + dossier |
| `POST /reparations/{id}/terminer/` | POST | maintenance/CAME (service) | `terminer_reparation` | dossier mis à jour |
| `POST /reparations/{id}/remettre-en-stock/` | POST | maintenance/CAME (service) | `remettre_en_stock` | dossier mis à jour |
| `POST /reparations/{id}/restituer-entite/` | POST | maintenance/CAME (service) | `restituer_a_entite` | dossier restitué à l'entité d'origine |
| `POST /utilisateurs/{id}/renvoyer-mot-de-passe/` | POST | admin | — | e-mail envoyé |

::: note Deux niveaux de contrôle
Certaines actions vérifient le rôle dans la **vue** (`_exiger_roles`), d'autres dans le **service** (`_verifier_role`). Pourquoi ? Les téléversements ne passent pas par un service : la vue doit contrôler. Les décisions passent par un service : le contrôle y est centralisé. Certaines actions font les deux : ce n'est pas grave, la sécurité est redondante.
:::

### `options_sortie` : préparer la remise

```python
_exiger_roles(request, 'agent_came')
...
for ligne in bon.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).select_related('type_article'):
    deja = sum(x.quantite_livree for x in ligne.lignes_sortie.all())
    restant = max(0, (ligne.quantite_validee or 0) - deja)
    ...
    if t.gestion_individuelle:
        articles = list(Article.objects.filter(type_article=t, statut='en_stock').order_by('ref_article').values(...))
```

Cet endpoint alimente l'écran du CAME : pour chaque ligne, la quantité encore livrable et la liste des articles physiques disponibles. C'est une **lecture** : aucun verrou, car rien n'est modifié. Le service `effectuer_sortie` revérifiera tout au moment de l'écriture, car entre l'affichage et la validation, un autre agent a pu prendre un article.

### `bon_physique` : le PDF à signer

```python
mouvement_came = Mouvement.objects.filter(operation_ref=sortie.ref_sortie).first()
nom_came = (mouvement_came.utilisateur_nom_saisi if mouvement_came else '') or 'Agent CAME'
...
autorite = bs.get_autorite_choisie_display() if bs.autorite_choisie else 'Non désignée'
...
decision = Intervient.objects.filter(ligne_bsortie__bon_sortie=bs, role_intervention='autorisation').select_related('utilisateur').order_by('-date_intervention').first()
```

Le PDF reprend : référence de sortie, bon d'origine, date, entité, demandeur, autorité désignée et qui l'a désignée, dernière décision enregistrée, tableau des lignes avec références physiques, puis un bloc de signatures. Toutes les valeurs textuelles passent par `escape()` (fourni par `xml.sax.saxutils`) : un nom contenant `<` ou `&` ne casse pas le PDF.

::: note La décision affichée est la dernière
`order_by('-date_intervention').first()` prend la décision la plus récente. Si plusieurs lignes ont été décidées, le PDF n'en montre qu'une : c'est une simplification. Un document par ligne, ou un tableau des décisions, serait plus complet.
:::

## `MonStockView` : le stock vu par l'entité

```python
est_demandeur = _role(user) == 'demandeur' and not _est_admin(user)

if est_demandeur:
    disponibles = user.entites.order_by('nom_entite')
    entite_ids = list(disponibles.values_list('id', flat=True))
else:
    disponibles = entites
    entite_ids = list(user.entites.values_list('id', flat=True))
    if not entite_ids:
        entite_ids = list(disponibles.values_list('id', flat=True))
    param = request.query_params.get('entite')
    if param:
        ...
```

- Un **demandeur** ne voit que son entité, quoi qu'il demande dans l'URL.
- Un autre rôle voit son entité s'il en a une ; sinon toutes les entités.
- Le paramètre `?entite=` permet de changer d'entité **pour les rôles qui ont le droit**.

Le calcul est ensuite délégué à `services.stock_par_entite(entite_ids)`. La vue ajoute la liste des entités disponibles pour alimenter le sélecteur.

## `UtilisateurViewSet` : réservé à l'admin

```python
def initial(self, request, *args, **kwargs):
    super().initial(request, *args, **kwargs)
    _exiger_roles(request, 'admin')

def get_serializer_class(self):
    if self.action == 'create':
        return UtilisateurCreationSerializer
    return UtilisateurProfileSerializer
```

Toutes les méthodes, y compris `list` et `retrieve`, exigent le rôle admin. Deux serializers : création (avec mot de passe temporaire) et profil (sans mot de passe). La méthode `renvoyer_mot_de_passe` :

1. génère un mot de passe de 20 caractères ;
2. **envoie l'e-mail d'abord** ;
3. si l'envoi échoue → 503, **le compte n'est pas modifié** ;
4. si l'envoi réussit → change le mot de passe et remet les drapeaux (24 h, changement obligatoire).

Cet ordre évite de bloquer un utilisateur si le serveur mail est en panne.

::: attention Les adresses e-mail dans le message
Le texte envoyé contient `utilisateur.get_full_name()` comme « nom de connexion ». C'est cohérent avec l'écran de connexion, qui demande le **nom complet** (prénom + nom), pas le username interne. Si deux agents ont le même nom complet, le mot de passe les distingue.
:::

## Le routeur d'URL

```python
router = DefaultRouter()
router.register('categories', views.CategorieViewSet)
router.register('fournisseurs', views.FournisseurViewSet)
router.register('entites', views.EntiteViewSet)
router.register('types-article', views.TypeArticleViewSet)
router.register('articles', views.ArticleViewSet)
router.register('entrees', views.EntreeViewSet)
router.register('bons-sortie', views.BonSortieViewSet)
router.register('lignes-bsortie', views.LigneBSortieViewSet)
router.register('interventions', views.IntervientViewSet)
router.register('sorties', views.SortieViewSet)
router.register('mouvements', views.MouvementViewSet)
router.register('reparations', views.ReparationViewSet)
router.register('utilisateurs', views.UtilisateurViewSet, basename='utilisateur')

urlpatterns = [
    path('mon-stock/', views.MonStockView.as_view()),
    path('auth/me/', auth_api.me),
    path('auth/login/', auth_api.login_view),
    path('auth/logout/', auth_api.logout_view),
    path('auth/changer-mot-de-passe/', auth_api.changer_mot_de_passe),
    path('', include(router.urls)),
]
```

Le `DefaultRouter` génère pour chaque viewset :

| URL | Méthodes | Signification |
|---|---|---|
| `/api/categories/` | GET, POST | Liste, création |
| `/api/categories/{id}/` | GET, PUT, PATCH, DELETE | Détail, modification, suppression |
| `/api/types-article/{id}/stock/` | GET | Action personnalisée |
| `/api/categories/export-excel/` | GET | Export |

Le préfixe `/api/` vient de `config/urls.py` (`path('api/', include('inventaire.urls'))`). Le frontend, servi sur le port 3000, appelle `/api/...` ; Vite redirige vers Django sur le port 8000.

## Ce qui casserait si…

| Suppression / modification | Conséquence |
|---|---|
| Retirer `statut` des `read_only_fields` | Un client pourrait valider son propre bon |
| Retirer `get_queryset` de `BonSortieViewSet` | Chaque rôle verrait tous les bons (fuite de données) |
| Retirer `perform_create` du bon | Un demandeur pourrait créer un bon pour une autre entité |
| Supprimer `gerer_erreurs_metier` | Les erreurs métier deviendraient des 500 |
| Supprimer `verifier_document` | Téléversement de n'importe quel fichier, sans limite de taille |
| Retirer le préfixe `'` dans l'export Excel | Injection de formules dans les fichiers exportés |
| Supprimer `to_internal_value` de `SortieInputSerializer` | L'upload multipart de sortie ne fonctionnerait plus |
| Donner `list` à `UtilisateurViewSet` sans contrôle admin | Tout le monde verrait les comptes |

## Ce qu'il faut retenir

::: def Les cinq idées du chapitre
1. Les **serializers** traduisent et valident ; les champs sensibles sont en lecture seule.
2. Les **vues** sont fines : elles filtrent par rôle, valident la forme, appellent un service.
3. Le **queryset filtré** est la première barrière de sécurité de chaque vue.
4. Les exceptions métier sont **traduites** en 400/403 par un décorateur commun.
5. Les **exports** héritent des permissions et sont protégés contre l'injection de formules.
:::
