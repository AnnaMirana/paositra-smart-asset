# Le modèle de données : models.py

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Lire le fichier <code>backend/inventaire/models.py</code> sans se perdre. Pour chaque modèle, vous trouverez : à quoi il sert, ses champs importants, les règles qu'il impose, et ce qui casserait si on le supprimait ou le modifiait. C'est le socle de tout le reste : un modèle mal compris produit des règles mal comprises.</p></div>
:::

## Vue d'ensemble

Le fichier contient **15 modèles**, que l'on peut ranger en cinq familles :

| Famille | Modèles | Rôle |
|---|---|---|
| **Comptes** | `Utilisateur` | Qui se connecte et avec quel rôle |
| **Référentiels** | `Categorie`, `Fournisseur`, `Entite`, `TypeArticle` | Les listes stables du métier |
| **Entrées** | `Entree`, `LigneEntree`, `Article` | Ce qui entre et ce que l'on crée |
| **Sorties** | `BonSortie`, `LigneBSortie`, `Intervient`, `LigneSortie`, `Sortie` | Le circuit de la demande à la remise |
| **Traçabilité** | `Mouvement`, `Reparation` | L'historique et la maintenance |

::: note Un modèle, c'est trois choses à la fois
En Django, une classe de modèle définit : (1) la **table** en base de données, (2) la **validation** de surface via les champs (`max_length`, `choices`), et (3) une **API Python** pratique (`article.type_article.nom_type_article`). C'est ce triple rôle qui rend l'ORM si utile.
:::

## `Utilisateur` : le compte, pas la personne

```python
class Utilisateur(AbstractUser):
    role = models.CharField(max_length=30, choices=ROLE_CHOICES)
    actif = models.BooleanField(default=True)
    doit_changer_mot_de_passe = models.BooleanField(default=False)
    mot_de_passe_temporaire_expire_le = models.DateTimeField(null=True, blank=True)
    entites = models.ManyToManyField('Entite', related_name='utilisateurs', blank=True)

    def save(self, *args, **kwargs):
        self.is_active = self.actif
        super().save(*args, **kwargs)
```

### Ligne par ligne

| Élément | Ce qu'il fait | Pourquoi il est là |
|---|---|---|
| `AbstractUser` | Fournit `username`, `password`, `email`, `first_name`, `last_name`, `is_active`… | Ne pas réinventer l'authentification |
| `role` | Stocke le rôle métier | Un compte = un rôle, appliqué côté serveur |
| `actif` | Interrupteur métier visible dans l'application | Désactiver un compte sans le supprimer |
| `doit_changer_mot_de_passe` | Force le changement à la première connexion | Un mot de passe temporaire ne doit pas rester |
| `mot_de_passe_temporaire_expire_le` | Date limite du mot de passe temporaire | 24 heures de validité |
| `entites` | Plusieurs entités possibles pour un demandeur | Un compte Demandeur est rattaché à une entité |
| `save()` | Recopie `actif` dans `is_active` | Django bloque la connexion sur `is_active`, pas sur un champ personnalisé |

::: attention Pourquoi `actif` ET `is_active` ?
`is_active` est le champ que Django consulte réellement lors de la connexion. Le champ `actif` est celui que l'interface affiche et modifie. Sans la synchronisation dans `save()`, un compte pourrait apparaître « désactivé » dans l'application tout en pouvant se connecter. C'est un détail que peut vous demander un jury attentif.
:::

::: def Pourquoi un modèle utilisateur personnalisé ?
Django permet d'utiliser son modèle `User` standard, mais il est alors très difficile d'ajouter des champs personnalisés plus tard (il faut reconstruire la base). En définissant `Utilisateur` dès le départ et en configurant `AUTH_USER_MODEL`, on garde la possibilité d'enrichir le profil. C'est une bonne pratique recommandée par Django.
:::

`entites` est une relation **plusieurs-à-plusieurs** : un utilisateur peut être lié à plusieurs entités, et une entité à plusieurs utilisateurs. Dans les faits, la validation impose **une seule entité** pour un demandeur et **aucune** pour les autres rôles (voir `UtilisateurProfileSerializer`).

## Les référentiels

### `Categorie`

```python
class Categorie(models.Model):
    nom_categorie = models.CharField(max_length=100, unique=True)
```

Une catégorie est une grande famille : « Informatique », « Consommables », « Réseau ». `unique=True` empêche deux catégories du même nom. Le `__str__` renvoie le nom, ce qui rend l'admin lisible.

### `Fournisseur`

```python
class Fournisseur(models.Model):
    nom_fournisseur = models.CharField(max_length=150)
    informations = models.TextField(blank=True, null=True)
```

Le nom n'est **pas** unique : deux fournisseurs peuvent avoir des noms proches. `informations` est un champ libre (contact, adresse) facultatif.

### `Entite`

```python
class Entite(models.Model):
    TYPE_ENTITE_CHOICES = [
        ('direction', 'Direction'),
        ('agence', 'Agence'),
        ('depot', 'Dépôt'),
    ]

    nom_entite = models.CharField(max_length=150)
    sigle_entite = models.CharField(max_length=30, blank=True, null=True)
    type_entite = models.CharField(max_length=20, choices=TYPE_ENTITE_CHOICES)
```

Une entité remplace l'ancienne notion de « direction ». Elle peut être une direction, une agence ou un dépôt (dont le CAME). Le type est une **information**, pas une règle d'autorisation : c'est le code applicatif qui décide qui peut demander quoi, pas la simple existence de l'entité.

### `TypeArticle` : le stock et les caractéristiques

```python
class TypeArticle(models.Model):
    nom_type_article = models.CharField(max_length=150)
    quantite_stock = models.PositiveIntegerField(default=0)
    gestion_individuelle = models.BooleanField(default=False)
    marque = models.CharField(max_length=150, blank=True, null=True)
    caracteristique = models.TextField(blank=True, null=True)
    categorie = models.ForeignKey(Categorie, on_delete=models.PROTECT, related_name='types_article')
    nature = models.CharField(max_length=20, choices=NATURE_CHOICES, default='materiel')
    date_expiration = models.DateField(blank=True, null=True)
    jours_alerte = models.PositiveSmallIntegerField(default=30)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['nom_type_article', 'categorie'],
                name='unique_type_par_categorie',
            )
        ]
```

| Champ | Rôle | Remarque |
|---|---|---|
| `nom_type_article` | Nom générique | Peut se répéter dans deux catégories différentes |
| `quantite_stock` | **Le stock physique** du CAM | Positive : jamais négatif |
| `gestion_individuelle` | Suivi unitaire ou par quantité | Décide si des `Article` sont créés |
| `marque`, `caracteristique` | Informations communes à tous les exemplaires | Déplacées depuis `Article` au mois 2 |
| `categorie` | Famille | `PROTECT` : impossible de supprimer une catégorie utilisée |
| `nature` | Matériel, logiciel, licence, abonnement, service | Sert aux alertes et à l'affichage |
| `date_expiration` | Date de fin (licence, abonnement) | Facultative |
| `jours_alerte` | Fenêtre d'alerte avant expiration | 30 jours par défaut |

::: def La contrainte `UniqueConstraint`
Cette contrainte autorise deux types nommés « Imprimante » s'ils sont dans des catégories différentes, mais interdit le doublon exact dans la même catégorie. Elle est appliquée **par la base**, pas seulement par l'interface : même un script ne peut pas la violer.
:::

::: piege `quantite_stock` n'est pas mis à jour par l'interface
Aucun formulaire ne permet de modifier `quantite_stock` directement. Seuls les services (`_crediter_reception`, `effectuer_sortie`, réparations) y touchent. Si un écran proposait ce champ, n'importe qui pourrait inventer du stock. C'est pour cela que le stock est en lecture seule dans l'admin et absent des formulaires.
:::

## Entrées et articles

### `Entree`

```python
class Entree(models.Model):
    ORIGINE_CHOICES = [('achat', 'Achat'), ('don', 'Don')]
    STATUT_CHOICES = [
        ('en_attente_reception', 'En attente de réception CAME'),
        ('receptionnee', 'Réception confirmée'),
    ]

    date_entree = models.DateField()
    statut = models.CharField(max_length=30, choices=STATUT_CHOICES, default='en_attente_reception')
    reception_confirmee_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, blank=True, null=True, related_name='receptions_entrees')
    reception_confirmee_le = models.DateTimeField(blank=True, null=True)
    document = models.CharField(max_length=255, blank=True, null=True)
    document_fichier = models.FileField(upload_to='documents/entrees/%Y/%m/', blank=True, null=True)
    ref_entree = models.CharField(max_length=100, unique=True)
    origine = models.CharField(max_length=20, choices=ORIGINE_CHOICES)
    fournisseur = models.ForeignKey(Fournisseur, on_delete=models.PROTECT, related_name='entrees', null=True, blank=True)
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='entrees_enregistrees')

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(origine='don') | models.Q(fournisseur__isnull=False),
                name='entree_achat_exige_fournisseur',
            ),
        ]
```

Trois idées à retenir :

1. **Deux statuts** seulement : en attente, puis réceptionnée. Pas de statut « annulée » : une erreur se corrige par une nouvelle entrée.
2. **Deux champs de document** : `document` (ancien texte, conservé pour l'historique) et `document_fichier` (fichier réel). On ne supprime pas l'ancien champ, même inutilisé : il contient des données historiques.
3. **Une contrainte de cohérence** : un achat doit avoir un fournisseur ; un don peut ne pas en avoir. La contrainte SQL et la méthode `clean()` appliquent la même règle, à deux niveaux.

::: note Pourquoi deux niveaux de validation ?
La contrainte `CheckConstraint` protège même contre un script ou l'admin. La méthode `clean()` donne un message d'erreur lisible dans les formulaires Django. Les deux sont utiles : l'une est un filet de sécurité, l'autre une aide à la saisie.
:::

### `LigneEntree`

```python
class LigneEntree(models.Model):
    quantite = models.PositiveIntegerField()
    quantite_recue = models.PositiveIntegerField(blank=True, null=True)
    entree = models.ForeignKey(Entree, on_delete=models.CASCADE, related_name='lignes')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='lignes_entree')
```

- `quantite` : ce que le fournisseur annonce.
- `quantite_recue` : ce que le CAME a réellement compté. `null` signifie « pas encore confirmée ». Une valeur `0` signifie « ligne confirmée avec zéro reçu », ce qui est différent.
- `CASCADE` sur l'entrée : supprimer une entrée supprime ses lignes. Cela ne devrait jamais arriver en pratique, mais la base reste cohérente.
- `PROTECT` sur le type : impossible de supprimer un type utilisé dans une entrée.

### `Article`

```python
class Article(models.Model):
    STATUT_CHOICES = [
        ('en_stock', 'En stock (CAME)'),
        ('sorti', 'Sorti (chez le demandeur)'),
        ('en_reparation', 'En réparation'),
        ('hors_service', 'Hors service'),
    ]

    qr_code = models.CharField(max_length=255, unique=True, blank=True, null=True)
    num_serie = models.CharField(max_length=150, blank=True, null=True)
    ref_article = models.CharField(max_length=150)
    cle_licence = models.CharField(max_length=255, blank=True, null=True)
    # Surcharge facultative d'une licence : vide = date d'expiration du TypeArticle.
    date_expiration = models.DateField(blank=True, null=True)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_stock')
    entite_actuelle = models.ForeignKey(Entite, on_delete=models.PROTECT, blank=True, null=True, related_name='articles_detenus')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='articles')
    ligne_entree = models.ForeignKey(LigneEntree, on_delete=models.PROTECT, related_name='articles')

    @property
    def date_expiration_effective(self):
        return self.date_expiration or self.type_article.date_expiration
```

| Champ | Rôle |
|---|---|
| `qr_code` | Identifiant unique scannable (proposé, pas encore imprimé) |
| `num_serie` | Numéro de série du fabricant, facultatif |
| `ref_article` | Référence interne générée à la réception |
| `cle_licence` | Clé d'activation pour un logiciel |
| `date_expiration` | Surcharge facultative de la date du type (licence renouvelée à une autre date) |
| `date_expiration_effective` | Propriété calculée : la date de l'exemplaire si elle existe, sinon celle du type |
| `statut` | Position dans le cycle de vie |
| `entite_actuelle` | Qui détient physiquement l'article |
| `type_article` | Modèle générique |
| `ligne_entree` | Provenance : d'où vient cet exemplaire |

::: attention `ref_article` n'est pas unique
Contrairement à `qr_code`, `ref_article` n'a pas `unique=True`. La raison est historique : la génération automatique garantit l'unicité en pratique, mais la base ne l'impose pas. Si vous devez un jour saisir des références à la main, ajoutez une contrainte d'unicité — ce serait une évolution utile.
:::

## Le circuit de sortie

### `BonSortie`

```python
class BonSortie(models.Model):
    STATUT_CHOICES = [
        ('brouillon', 'Brouillon'),
        ('en_attente_choix_autorite', "En attente du choix de l'autorité par le DSID"),
        ('en_attente_autorisation', "En attente de la décision de l'autorité"),
        ('en_attente_validation', 'Ancienne étape de validation DCA'),
        ('valide', 'Validé'),
        ('refuse', 'Refusé'),
        ('partiellement_sorti', 'Partiellement sorti'),
        ('sorti', 'Sorti'),
        ('cloture', 'Clôturé avec reliquat non livré'),
    ]

    reference_bs = models.CharField(max_length=100, unique=True)
    document = models.CharField(max_length=255, blank=True, null=True)
    document_fichier = models.FileField(upload_to='documents/bons-sortie/%Y/%m/', blank=True, null=True)
    date_bs = models.DateField()
    statut = models.CharField(max_length=30, choices=STATUT_CHOICES, default='brouillon')
    entite = models.ForeignKey(Entite, on_delete=models.PROTECT, related_name='bons_sortie')
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='bons_sortie_crees')

    AUTORITE_CHOICES = [
        ('dg', 'Directeur Général (DG)'),
        ('dga', 'Directeur Général Adjoint (DGA)'),
        ('directeur_dsid', 'Directeur DSID'),
    ]
    autorite_choisie = models.CharField(max_length=30, choices=AUTORITE_CHOICES, blank=True, null=True)
    autorite_choisie_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, blank=True, null=True, related_name='choix_autorite_bons_sortie')
    autorite_choisie_le = models.DateTimeField(blank=True, null=True)
    motif_cloture = models.TextField(blank=True, default='')
    cloture_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, blank=True, null=True, related_name='bons_sortie_clotures')
    cloture_le = models.DateTimeField(blank=True, null=True)
```

Trois blocs fonctionnels :

1. **Identification** : référence unique, date, entité destinataire, créateur.
2. **Circuit** : statut, autorité choisie et trace du choix (qui, quand).
3. **Clôture** : motif, auteur, date.

::: note `utilisateur` est le créateur, pas l'autorité
Le champ `utilisateur` désigne la personne qui a créé le bon. L'autorité qui décide est enregistrée dans `Intervient`, ligne par ligne. Cette séparation permet à un même bon d'avoir plusieurs décisions, potentiellement par la même autorité mais à des dates différentes.
:::

### `LigneBSortie` : les quatre quantités

```python
class LigneBSortie(models.Model):
    ETAT_CHOICES = [
        ('demandee', 'Demandée'),
        ('autorisee', 'Autorisée'),
        ('refusee', 'Refusée'),
        ('validee', 'Validée'),
        ('rejetee', 'Rejetée'),
        ('partiellement_sortie', 'Partiellement sortie'),
        ('cloturee', 'Reliquat clôturé non livré'),
        ('sortie', 'Sortie'),
    ]

    quantite_demandee = models.PositiveIntegerField()
    quantite_autorisee = models.PositiveIntegerField(blank=True, null=True)
    quantite_validee = models.PositiveIntegerField(blank=True, null=True)
    etat_ligne = models.CharField(max_length=20, choices=ETAT_CHOICES, default='demandee')

    bon_sortie = models.ForeignKey(BonSortie, on_delete=models.CASCADE, related_name='lignes')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='lignes_bsortie')
```

- `quantite_demandee` : obligatoire, saisie par le demandeur.
- `quantite_autorisee` : remplie par la décision de l'autorité.
- `quantite_validee` : recopiée depuis l'autorisée (le circuit DCA a été retiré).
- `etat_ligne` : la position de la ligne dans le circuit.

::: attention Trois quantités qui semblent redondantes
`quantite_autorisee` et `quantite_validee` portent aujourd'hui la même valeur. Pourquoi garder les deux ? Parce que le circuit historique avait deux étapes (autorisation DSID puis validation DCA). Supprimer un champ casserait les données et l'historique. On conserve donc les deux, avec une règle claire : l'autorité écrit dans les deux. C'est un exemple concret de compatibilité ascendante.
:::

### `Intervient` : la mémoire des décisions

```python
class Intervient(models.Model):
    ROLE_CHOICES = [
        ('autorisation', 'Autorisation DSID'),
        ('validation', 'Ancienne validation DCA'),
    ]

    ligne_bsortie = models.ForeignKey(LigneBSortie, on_delete=models.CASCADE, related_name='interventions')
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='interventions')
    role_intervention = models.CharField(max_length=20, choices=ROLE_CHOICES)
    date_intervention = models.DateTimeField(auto_now_add=True)
    quantite_decidee = models.PositiveIntegerField(default=0)
    motif = models.TextField(blank=True, null=True)
```

Chaque décision est une **ligne d'historique** : qui, quand, combien, pourquoi. `quantite_decidee=0` encode un refus, avec un motif obligatoire. On ne modifie jamais une intervention : une correction créerait une nouvelle ligne (ou passerait par un nouveau bon).

### `Sortie` et `LigneSortie`

```python
class Sortie(models.Model):
    date_sortie = models.DateField()
    document_livraison = models.FileField(upload_to='documents/livraisons/%Y/%m/', blank=True, null=True)
    quantite = models.PositiveIntegerField()
    ref_sortie = models.CharField(max_length=150, unique=True)
    bon_sortie = models.ForeignKey(BonSortie, on_delete=models.PROTECT, related_name='sorties')
    articles = models.ManyToManyField(Article, related_name='sorties')

class LigneSortie(models.Model):
    quantite_livree = models.PositiveIntegerField()
    sortie = models.ForeignKey('Sortie', on_delete=models.CASCADE, related_name='lignes')
    ligne_bsortie = models.ForeignKey(LigneBSortie, on_delete=models.PROTECT, related_name='lignes_sortie')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='lignes_sortie')
```

- Une **Sortie** représente un événement de remise physique, daté, avec un document de livraison facultatif.
- `quantite` est la somme des quantités livrées de ses lignes (maintenue par le service).
- `articles` est une relation **plusieurs-à-plusieurs** : une sortie peut contenir plusieurs articles, et un article peut être sorti plusieurs fois au cours de sa vie (même si une seule sortie à la fois le concerne).
- `LigneSortie` relie la remise à la ligne de demande d'origine : c'est ce lien qui permet de calculer le restant à livrer.

::: note Pourquoi ne pas stocker directement la quantité livrée sur la ligne de bon ?
Parce qu'il peut y avoir **plusieurs remises** pour une même ligne (livraisons partielles). Si l'on écrasait une quantité, on perdrait l'historique des remises. Chaque remise a donc sa ligne de sortie, et le total se calcule par somme. C'est un choix de traçabilité.
:::

## La traçabilité : `Mouvement`

```python
class Mouvement(models.Model):
    TYPE_MOUVEMENT_CHOICES = [
        ('entree', 'Entrée en stock'),
        ('sortie', 'Sortie'),
        ('retour', 'Retour'),
        ('controle_retour', 'Contrôle de retour'),
        ('reintegration', 'Réintégration en stock'),
        ('reparation', 'Envoi en réparation'),
        ('mise_hors_service', 'Mise hors service'),
        ('perte', 'Perte déclarée'),
        ('restitution', 'Restitution à l’entité'),
        ('correction', 'Correction'),
    ]

    date_mouvement = models.DateTimeField(auto_now_add=True)
    type_mouvement = models.CharField(max_length=30, choices=TYPE_MOUVEMENT_CHOICES)
    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name='mouvements', null=True, blank=True)
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='mouvements', null=True, blank=True)
    quantite = models.PositiveIntegerField(null=True, blank=True)
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='mouvements_enregistres')
    utilisateur_nom_saisi = models.CharField(max_length=150, blank=True, default='')
    utilisateur_role_saisi = models.CharField(max_length=100, blank=True, default='')
    operation_ref = models.CharField(max_length=150, blank=True, default='', db_index=True)
    entite = models.ForeignKey(Entite, on_delete=models.PROTECT, related_name='mouvements', null=True, blank=True)
```

### Le `clean()` : une règle exclusive

```python
def clean(self):
    if self.article and self.type_article:
        raise ValidationError("Un mouvement ne peut pas concerner à la fois un article individualisé et un type par quantité.")
    if not self.article and not self.type_article:
        raise ValidationError("Un mouvement doit concerner soit un article, soit un type_article — jamais aucun des deux.")
    if self.type_article and not self.quantite:
        raise ValidationError("La quantité est obligatoire pour un mouvement portant sur un type_article.")
    if self.article and self.quantite:
        raise ValidationError("La quantité ne doit pas être renseignée pour un mouvement d'article individualisé.")
```

Cette règle s'appelle un **OU exclusif** (XOR) : soit un article précis, soit un type avec une quantité. Jamais les deux, jamais aucun. Pourquoi ? Parce qu'un mouvement d'article vaut implicitement 1 (l'article lui-même), tandis qu'un mouvement de consommable a besoin d'une quantité.

### Les trois champs d'identité

| Champ | Contenu | Pourquoi |
|---|---|---|
| `utilisateur` | Lien vers le compte | Traçabilité technique, intégrité référentielle |
| `utilisateur_nom_saisi` | Copie du nom au moment de l'opération | Le nom affiché ne change pas si le profil change |
| `utilisateur_role_saisi` | Copie du rôle au moment de l'opération | Un changement de rôle ne réécrit pas l'histoire |

::: attention Un mouvement n'est jamais modifié ni supprimé
Il n'existe aucun endpoint de modification ou de suppression des mouvements. L'admin les rend en lecture seule. C'est la garantie que le journal reste fiable. Une correction crée un **nouveau** mouvement de type `correction`, elle ne réécrit pas l'ancien.
:::

### `operation_ref`

Plusieurs mouvements peuvent appartenir à une même opération : une sortie de 3 ordinateurs génère 3 mouvements, tous marqués `SOR-BS-2026-012-01`. Ce champ indexé permet de regrouper les mouvements d'une opération dans l'interface et les exports.

## `Reparation`

```python
class Reparation(models.Model):
    ETAT_CHOICES = [
        ('en_cours', 'En cours de réparation'),
        ('terminee', 'Réparation effectuée'),
        ('remise_en_stock', 'Remise en stock'),
        ('restituee_entite', 'Restituée à l’entité'),
    ]

    ref_reparation = models.CharField(max_length=150, unique=True)
    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name='reparations')
    # Entité qui détenait l'article avant l'envoi ; null = article du stock CAME.
    entite_origine = models.ForeignKey(Entite, on_delete=models.PROTECT, blank=True, null=True, related_name='reparations_origine')
    motif = models.TextField()
    prestataire = models.CharField(max_length=150, blank=True, null=True)
    commentaire = models.TextField(blank=True, default='')
    etat = models.CharField(max_length=20, choices=ETAT_CHOICES, default='en_cours')
    date_envoi = models.DateTimeField(auto_now_add=True)
    envoyee_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='reparations_envoyees')
    date_retour = models.DateTimeField(blank=True, null=True)
    terminee_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, blank=True, null=True, related_name='reparations_terminees')
    date_remise_en_stock = models.DateTimeField(blank=True, null=True)
    remise_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, blank=True, null=True, related_name='reparations_remises')
    date_restitution = models.DateTimeField(blank=True, null=True)
    restituee_par = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, blank=True, null=True, related_name='reparations_restituees')
```

Chaque étape a son auteur et sa date :

| Étape | Champs renseignés |
|---|---|
| Envoi | `date_envoi`, `envoyee_par`, `motif`, `prestataire`, `entite_origine` si l'article était détenu |
| Réparation terminée | `date_retour`, `terminee_par`, `commentaire` |
| Remise en stock (retour CAME) | `date_remise_en_stock`, `remise_par`, `etat` |
| Reprise directe par l'entité | `date_restitution`, `restituee_par`, `etat` |

`ordering = ['-date_envoi', '-id']` affiche les réparations les plus récentes en premier.

::: note Pourquoi `PROTECT` partout sur l'utilisateur ?
Supprimer un compte ne doit pas effacer ses traces. `PROTECT` empêche la suppression d'un utilisateur qui a enregistré des entrées, des mouvements ou des décisions. La bonne pratique est de **désactiver** le compte (`actif=False`), pas de le supprimer.
:::

## Les règles appliquées par la base

| Règle | Où | Effet |
|---|---|---|
| Référence d'entrée unique | `Entree.ref_entree` | Pas deux entrées avec la même référence |
| Référence de bon unique | `BonSortie.reference_bs` | Pas deux bons identiques |
| Référence de sortie unique | `Sortie.ref_sortie` | Pas deux sorties identiques |
| Référence de réparation unique | `Reparation.ref_reparation` | Pas deux dossiers identiques |
| Type unique par catégorie | `TypeArticle.Meta` | Pas de doublon dans une catégorie |
| Achat ⇒ fournisseur | `Entree.Meta` | Un achat sans fournisseur est refusé |
| Suppression protégée | `on_delete=PROTECT` | Impossible de casser une référence |
| Mouvement exclusif | `Mouvement.clean()` | Article XOR type |

::: def Validation par la base ou par Python ?
Les contraintes `Meta` et les clés étrangères sont appliquées **par PostgreSQL** : même un script mal écrit ne peut pas les violer. Les méthodes `clean()` sont appliquées par **Python**, uniquement si l'on appelle `full_clean()` ou via un formulaire. Les services du projet créent les objets directement, donc les règles critiques sont aussi revérifiées dans `services.py`. C'est une défense en profondeur.
:::

## Ce qui casserait si…

| Suppression / modification | Conséquence |
|---|---|
| Supprimer `quantite_stock` | Plus de stock physique : tout le métier s'effondre |
| Rendre `quantite_stock` modifiable par l'API | N'importe qui pourrait inventer du stock |
| Supprimer `Intervient` | Plus de preuve de qui a autorisé quoi |
| Passer `Article.type_article` en `CASCADE` | Supprimer un type effacerait ses articles et leur historique |
| Supprimer `Mouvement` | Plus aucun journal, donc plus de traçabilité |
| Enlever `unique=True` sur `ref_sortie` | Deux sorties pourraient porter la même référence |
| Enlever le `clean()` de `Mouvement` | Des mouvements incohérents pourraient être créés par script |
| Fusionner `quantite_autorisee` et `quantite_validee` | Les anciens bons ne seraient plus lisibles correctement |

## Ce qu'il faut retenir

::: def Les cinq idées du chapitre
1. **15 modèles** en cinq familles : comptes, référentiels, entrées, sorties, traçabilité.
2. Le **stock physique** vit sur `TypeArticle` ; l'**identité physique** vit sur `Article`.
3. Le bon de sortie porte **statut, autorité choisie et clôture** ; la ligne porte **quatre quantités**.
4. `Intervient` et `Mouvement` sont des **journaux** : on ajoute, on ne modifie pas.
5. `PROTECT` et les contraintes de base empêchent de casser l'historique, même par accident.
:::
