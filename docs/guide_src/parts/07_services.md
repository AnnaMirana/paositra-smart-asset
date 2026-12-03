# Le cœur du backend : services.py

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Comprendre, fonction par fonction, le fichier le plus important du projet : <code>backend/inventaire/services.py</code>. C'est ici que vivent les règles métier : stock, réception, workflow du bon de sortie, sortie physique, réparations et stock des entités. Si vous ne devez maîtriser qu'un seul fichier du backend pour votre oral, c'est celui-ci.</p></div>
:::

## Le principe : les vues ne décident de rien

```python
"""
Logique métier de PAOSITRA SMART ASSET (Mois 2).

Toutes les règles sensibles vivent ICI, jamais dans les vues ni dans l'admin :
- entrée en stock (individualisé / consommable) ;
- workflow du Bon de Sortie, ligne par ligne :
      Demande -> Choix du validateur par le DSID -> Décision DG/DGA/Directeur DSID -> Sortie physique CAME ;
- stock réservé / stock disponible pour autorisation ;
- sortie physique (seule opération qui diminue réellement le stock).

Chaque fonction qui écrit en base le fait dans UNE transaction : soit tout
réussit, soit rien n'est écrit. Les vérifications se font AVANT les écritures.
"""
```

Ce commentaire d'en-tête est un **contrat d'architecture**. Il dit trois choses :

1. **Un seul endroit pour les règles.** Une vue peut appeler un service, jamais le contourner. Si demain on ajoute une API mobile, elle réutilisera les mêmes services.
2. **Une transaction par opération.** Une sortie qui échoue à mi-parcours ne doit pas laisser un stock à moitié décrémenté.
3. **Vérifier avant d'écrire.** On valide tout le plan, puis on écrit. C'est ce qui rend les messages d'erreur propres et les données cohérentes.

::: analogie La cuisine et le passe-plat
La vue est le **serveur** : elle prend la commande et l'apporte. Le service est la **cuisine** : c'est là que l'on décide si le plat est possible, qu'on prépare les ingrédients et qu'on dresse l'assiette. Un serveur ne doit jamais cuisiner lui-même, sinon deux serveurs peuvent préparer le même plat et se contredire.
:::

## Les rôles autorisés, en constantes

```python
ROLES_SOUMISSION = {'demandeur', 'agent_direction'}
ROLES_CHOIX_AUTORITE = {'agent_dsid'}
ROLES_AUTORISATION = {'dg', 'dga', 'directeur_dsid'}
ROLES_SORTIE = {'agent_came'}
ROLES_RECEPTION = {'agent_came'}
ROLES_MAINTENANCE = {'agent_maintenance', 'agent_came'}
```

Ces ensembles sont la **source de vérité** des permissions métier. Les vues s'en servent aussi pour filtrer les listes. En les regroupant ici, on évite qu'une règle soit écrite différemment à deux endroits.

::: attention Les étapes « exactes » ne sont pas contournables
Un superutilisateur ou un `admin` peut tout faire **sauf** choisir l'autorité à la place du DSID, ou décider à la place de l'autorité choisie. Ces deux fonctions n'utilisent pas `_verifier_role` : elles comparent directement le rôle. C'est volontaire : le circuit d'approbation doit rester authentique, même pour l'administrateur technique.
:::

## `_verifier_role` : le portier commun

```python
def _verifier_role(utilisateur, roles_autorises, action):
    if not utilisateur.actif:
        raise PermissionDenied("Compte désactivé.")
    if utilisateur.is_superuser or utilisateur.role == 'admin' or utilisateur.role in roles_autorises:
        return
    raise PermissionDenied(f"Votre rôle ne permet pas de {action}.")
```

Ligne par ligne :

| Ligne | Ce qu'elle fait | Pourquoi |
|---|---|---|
| `if not utilisateur.actif` | Refuse un compte désactivé, même superutilisateur | Un compte désactivé ne doit plus agir |
| `is_superuser or role == 'admin'` | Laisse passer l'administration technique | Dépannage et administration |
| `role in roles_autorises` | Vérifie le rôle métier | La règle principale |
| `raise PermissionDenied` | Erreur 403 avec message clair | L'utilisateur comprend pourquoi |

::: note `PermissionDenied` n'est pas `ValidationError`
`PermissionDenied` produit une réponse **403** (« vous n'avez pas le droit »). `ValidationError` produit une **400** (« votre demande est incorrecte »). Cette distinction est visible dans l'interface et dans les tests : un refus de rôle n'est pas une erreur de saisie.
:::

## `_verrouiller_type` : la clé des toilettes

```python
def _verrouiller_type(type_article):
    """Relit le type en base avec un verrou : sérialise les opérations de stock concurrentes."""
    return TypeArticle.objects.select_for_update().get(pk=type_article.pk)
```

`select_for_update()` demande à PostgreSQL de **verrouiller la ligne** jusqu'à la fin de la transaction. Si deux agents CAME tentent de sortir le dernier ordinateur au même moment, le second attend que le premier ait fini, puis relit le stock à jour et est refusé. Sans ce verrou, les deux liraient « stock = 1 », les deux décrémenteraient, et le stock passerait à −1.

::: analogie La clé des toilettes
Deux personnes veulent entrer dans des toilettes uniques. Sans clé, les deux poussent la porte en même temps et se retrouvent dedans. Avec une clé unique, la deuxième attend devant la porte. `select_for_update` est cette clé : il n'empêche pas la deuxième personne de faire la queue, il l'empêche d'entrer en même temps.
:::

::: piege Pourquoi relire le type au lieu d'utiliser l'objet reçu ?
L'objet Python `type_article` a été chargé **avant** le début de la transaction. Sa valeur `quantite_stock` peut être périmée. On relit donc la ligne, verrouillée, pour travailler sur la valeur la plus récente. Utiliser l'ancien objet serait la porte ouverte aux stocks faux.
:::

## Les trois stocks

### `stock_disponible` et `stock_reserve`

```python
def stock_disponible(type_article: TypeArticle) -> int:
    """Stock PHYSIQUE du type (TypeArticle.quantite_stock)."""
    return type_article.quantite_stock


def stock_reserve(type_article: TypeArticle) -> int:
    """Stock autorisé restant à remettre, après déduction des sorties partielles."""
    total = 0
    lignes = LigneBSortie.objects.filter(
        type_article=type_article,
        etat_ligne__in=('autorisee', 'validee', 'partiellement_sortie'),
    ).prefetch_related('lignes_sortie')
    for ligne in lignes:
        autorise = ligne.quantite_autorisee or ligne.quantite_validee or 0
        deja_livre = sum(ls.quantite_livree for ls in ligne.lignes_sortie.all())
        total += max(0, autorise - deja_livre)
    return total
```

Décomposons `stock_reserve` :

1. On cherche toutes les lignes de bons **encore en attente de livraison** : `autorisee`, `validee`, `partiellement_sortie`. Une ligne `sortie`, `refusee` ou `cloturee` ne réserve plus rien.
2. `prefetch_related('lignes_sortie')` charge en une seule requête toutes les remises de ces lignes : sans cela, la boucle ferait une requête par ligne (le fameux problème N+1).
3. `quantite_autorisee or quantite_validee or 0` : on prend l'autorisée si elle existe, sinon la validée, sinon zéro. C'est une lecture défensive pour les anciens bons.
4. `deja_livre` : la somme des quantités déjà remises.
5. `max(0, autorise - deja_livre)` : le restant à livrer, jamais négatif. Si une donnée historique est incohérente, on ne « rend » pas de stock négatif.

### `stock_disponible_pour_autorisation`

```python
def stock_disponible_pour_autorisation(type_article: TypeArticle) -> int:
    """Stock physique - stock réservé : ce que le DSID peut encore autoriser."""
    return type_article.quantite_stock - stock_reserve(type_article)
```

C'est **la** formule qui explique pourquoi un bon validé n'est pas encore une sortie :

| Situation | Stock physique | Réservé | Disponible pour autoriser |
|---|---|---|---|
| Stock initial 10, rien de réservé | 10 | 0 | 10 |
| Un bon autorise 4 (pas encore sorti) | 10 | 4 | 6 |
| Le CAME livre 4 | 6 | 0 | 6 |
| Le CAME livre 2 sur 4 autorisés | 8 | 2 | 6 |

::: note Trois visages du même stock
Le **stock physique** est ce qui est réellement dans les cartons. Le **stock réservé** est ce qui est promis à des bons validés. Le **stock disponible pour autorisation** est la différence : ce que l'on peut encore promettre sans mentir. Un bon validé ne diminue pas le stock physique, mais il diminue le disponible pour autorisation.
:::

## Les entrées

### `_crediter_reception` : le seul endroit qui crée du stock

```python
def _crediter_reception(ligne, quantite, utilisateur, nom_agent=''):
    type_verrouille = _verrouiller_type(ligne.type_article)
    ligne.quantite_recue = quantite
    ligne.save(update_fields=['quantite_recue'])

    type_verrouille.quantite_stock += quantite
    type_verrouille.save(update_fields=['quantite_stock'])

    if type_verrouille.gestion_individuelle:
        articles_crees = []
        for i in range(quantite):
            article = Article.objects.create(
                ref_article=f"{ligne.entree.ref_entree}-{type_verrouille.id}-{i + 1:03d}",
                type_article=type_verrouille,
                ligne_entree=ligne,
            )
            Mouvement.objects.create(...)
            articles_crees.append(article)
        return type_verrouille, articles_crees

    Mouvement.objects.create(...)
    return type_verrouille, []
```

L'ordre des opérations n'est pas anodin :

1. **Verrouiller** le type (clé des toilettes).
2. **Mémoriser** la quantité réellement reçue sur la ligne (`0` possible, voir plus loin).
3. **Incrémenter** le stock physique.
4. **Créer les articles** si le suivi est individuel, un par exemplaire, avec une référence construite : `REF-ENTREE-IDTYPE-001`, `-002`, etc. Le `i + 1:03d` produit `001`, `002`… pour un tri lisible.
5. **Créer un mouvement** par article (ou un seul mouvement groupé pour un consommable), avec `operation_ref = ENT-<ref>-L<id_ligne>` : tous les mouvements d'une même ligne de réception partagent la même référence d'opération.

::: attention Pourquoi un mouvement par article plutôt qu'un seul ?
Parce que chaque article a une vie indépendante : il sera peut-être sorti, réparé, perdu séparément. Le journal doit pouvoir raconter l'histoire de chacun. Pour un consommable, les exemplaires sont interchangeables : un seul mouvement avec une quantité suffit.
:::

### `ajouter_ligne_entree_en_attente`

```python
def ajouter_ligne_entree_en_attente(entree, type_article: TypeArticle, quantite: int):
    if quantite <= 0:
        raise ValidationError("La quantité doit être strictement positive.")

    with transaction.atomic():
        entree_db = Entree.objects.select_for_update().get(pk=entree.pk)
        if entree_db.statut != 'en_attente_reception':
            raise ValidationError(
                "Cette entrée a déjà été réceptionnée : créez une nouvelle entrée pour un complément."
            )
        return LigneEntree.objects.create(entree=entree_db, type_article=type_article, quantite=quantite)
```

Une entrée `en_attente_reception` est une **annonce** : le fournisseur va livrer 10 claviers. On peut encore ajouter des lignes. Une fois réceptionnée, elle est figée : un complément se saisit sur une nouvelle entrée. Cela évite de modifier un document déjà comptabilisé.

### `confirmer_reception_entree` : vérifier tout, puis écrire

```python
def confirmer_reception_entree(entree, utilisateur, receptions, nom_agent=''):
    _verifier_role(utilisateur, ROLES_RECEPTION, "confirmer la réception physique d'une entrée")
    receptions = {int(k): int(v) for k, v in (receptions or {}).items()}

    with transaction.atomic():
        entree_db = Entree.objects.select_for_update().get(pk=entree.pk)
        ...
        lignes = list(entree_db.lignes.select_for_update().select_related('type_article').order_by('id'))
        ...
        plan = []
        for ligne in lignes:
            if ligne.id not in receptions:
                raise ValidationError(...)
            recue = receptions[ligne.id]
            if recue < 0 or recue > ligne.quantite:
                raise ValidationError(...)
            plan.append((ligne, recue))

        if sum(recue for _, recue in plan) <= 0:
            raise ValidationError("Aucune quantité reçue : la réception ne peut pas être confirmée.")

        for ligne, recue in plan:
            if recue == 0:
                ligne.quantite_recue = 0
                ligne.save(update_fields=['quantite_recue'])
            else:
                _crediter_reception(ligne, recue, utilisateur, nom_agent)

        entree_db.statut = 'receptionnee'
        entree_db.reception_confirmee_par = utilisateur
        entree_db.reception_confirmee_le = timezone.now()
        entree_db.save(update_fields=['statut', 'reception_confirmee_par', 'reception_confirmee_le'])
```

C'est l'exemple parfait du « vérifier avant d'écrire » :

| Étape | Question posée |
|---|---|
| Rôle | Est-ce un agent CAME actif ? |
| Statut | L'entrée est-elle encore en attente ? |
| Exhaustivité | Chaque ligne a-t-elle une quantité ? |
| Bornes | La quantité est-elle entre 0 et la quantité annoncée ? |
| Global | Au moins une quantité strictement positive ? |
| Écriture | Alors seulement, on crédite ligne par ligne |

`receptions` arrive de l'interface sous forme de dictionnaire `{id_ligne: quantité}`. La conversion par compréhension `{int(k): int(v) ...}` protège contre des clés ou valeurs textuelles (les formulaires HTML envoient du texte).

::: note Recevoir zéro, c'est possible
Une ligne peut être confirmée avec `quantite_recue = 0` : le fournisseur n'a rien livré pour cet article. Ce n'est pas une erreur, c'est une information. En revanche, si **toutes** les lignes sont à zéro, la confirmation est refusée : une réception vide n'a pas de sens. La nullité (`null`) signifie « pas encore confirmée », le zéro signifie « confirmé, rien reçu » : deux états distincts.
:::

### `enregistrer_ligne_entree` : le raccourci pour les tests

```python
def enregistrer_ligne_entree(entree, type_article, quantite, utilisateur, nom_agent=''):
    ...
    with transaction.atomic():
        ligne = LigneEntree.objects.create(...)
        type_verrouille, articles = _crediter_reception(ligne, quantite, utilisateur, nom_agent)
        entree_db = Entree.objects.select_for_update().get(pk=entree.pk)
        entree_db.statut = 'receptionnee'
        ...
        type_article.quantite_stock = type_verrouille.quantite_stock
        return ligne, articles
```

Cette fonction crée une entrée d'une seule ligne et la réceptionne immédiatement. Elle sert aux **tests et aux scripts**. Notez la dernière ligne : l'objet `type_article` reçu est mis à jour en mémoire pour que l'appelant voie le nouveau stock. C'est une politesse d'API, pas une nécessité de base.

## Le workflow du bon de sortie

### `_recalculer_statut` : valide ou refusé, automatiquement

```python
def _recalculer_statut(bon_sortie):
    if bon_sortie.statut != 'en_attente_autorisation':
        return
    etats = list(bon_sortie.lignes.values_list('etat_ligne', flat=True))
    if 'demandee' in etats:
        return
    bon_sortie.statut = 'valide' if 'validee' in etats else 'refuse'
    bon_sortie.save(update_fields=['statut'])
```

Trois règles dans sept lignes :

1. On ne recalcule **que** si le bon est en attente de décision. Un bon brouillon ou déjà sorti ne doit pas changer de statut.
2. Tant qu'une ligne est encore `demandee`, le bon reste en attente : l'autorité n'a pas fini de traiter toutes les lignes.
3. Quand toutes les lignes sont traitées : si **au moins une** est `validee`, le bon est `valide` ; sinon (toutes refusées), il est `refuse`.

::: note Un bon partiellement accepté est « validé »
Si l'autorité refuse deux lignes et en accepte une, le bon devient `valide`. Le CAME ne livrera que ce qui a été validé. Un bon n'est `refuse` que si **toutes** les lignes sont refusées. C'est exactement ce que promet le commentaire du modèle.
:::

### `choisir_autorite` : le DSID verrouille la décision

```python
def choisir_autorite(bon_sortie, utilisateur, autorite):
    if not utilisateur.actif or utilisateur.role not in ROLES_CHOIX_AUTORITE:
        raise PermissionDenied("Seul un compte Agent DSID actif peut choisir l'autorité.")
    choix_valides = {code for code, _ in BonSortie.AUTORITE_CHOICES}
    if autorite not in choix_valides:
        raise ValidationError("Autorité invalide. Choisissez DG, DGA ou Directeur DSID.")

    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if bs.statut != 'en_attente_choix_autorite':
            raise ValidationError(...)
        if bs.autorite_choisie:
            raise ValidationError("Une autorité a déjà été choisie pour ce bon de sortie.")
        bs.autorite_choisie = autorite
        bs.autorite_choisie_par = utilisateur
        bs.autorite_choisie_le = timezone.now()
        bs.statut = 'en_attente_autorisation'
        bs.save(update_fields=['autorite_choisie', 'autorite_choisie_par', 'autorite_choisie_le', 'statut'])
```

Points remarquables :

- **Rôle exact**, pas `_verifier_role` : même l'admin ne peut pas choisir à la place du DSID.
- **Choix unique** : `if bs.autorite_choisie` bloque un second choix. On ne peut pas changer d'avis après coup, sinon l'historique des décisions n'aurait plus de sens.
- **Trois traces** : l'autorité choisie, qui l'a choisie, quand.
- `{code for code, _ in BonSortie.AUTORITE_CHOICES}` : on construit l'ensemble des codes valides **à partir du modèle**, donc si un choix est ajouté, la validation suit automatiquement.

### `soumettre_bon_sortie`

```python
def soumettre_bon_sortie(bon_sortie, utilisateur):
    _verifier_role(utilisateur, ROLES_SOUMISSION, "soumettre un bon de sortie")
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if not utilisateur.is_superuser and bs.utilisateur_id != utilisateur.id:
            raise PermissionDenied("Seul le créateur du bon de sortie peut le soumettre.")
        if bs.statut != 'brouillon':
            raise ValidationError(...)
        if not bs.lignes.exists():
            raise ValidationError("Un bon de sortie doit contenir au moins une ligne pour être soumis.")
        bs.statut = 'en_attente_choix_autorite'
        bs.save(update_fields=['statut'])
```

- Seuls un **demandeur** ou un **agent de direction** soumettent.
- Seul le **créateur** peut soumettre son propre bon (sauf superutilisateur).
- Un bon **vide** ne peut pas partir : c'est une règle de bon sens qui évite les bons fantômes.
- Le statut passe de `brouillon` à `en_attente_choix_autorite` : c'est le DSID qui prend le relais.

### `autoriser_ligne` : la décision, ligne par ligne

```python
def autoriser_ligne(ligne, utilisateur, quantite, motif=''):
    motif = (motif or '').strip()
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=ligne.bon_sortie_id)
        ligne_db = LigneBSortie.objects.select_for_update().get(pk=ligne.pk)

        if not utilisateur.actif:
            raise PermissionDenied("Compte désactivé.")
        if bs.statut != 'en_attente_autorisation' or not bs.autorite_choisie:
            raise ValidationError("La décision est impossible : le DSID doit d'abord choisir l'autorité.")
        if utilisateur.role not in ROLES_AUTORISATION or utilisateur.role != bs.autorite_choisie:
            raise PermissionDenied("Seul le compte de l'autorité choisie par le DSID peut autoriser ou refuser cette demande.")
        if ligne_db.etat_ligne != 'demandee':
            raise ValidationError("Cette ligne a déjà été traitée par l'autorité.")
        if quantite < 0 or quantite > ligne_db.quantite_demandee:
            raise ValidationError(...)
        if quantite != ligne_db.quantite_demandee and not motif:
            raise ValidationError("Un motif est obligatoire quand la quantité autorisée diffère de la quantité demandée (ou en cas de refus).")

        if quantite > 0:
            type_verrouille = _verrouiller_type(ligne_db.type_article)
            reserve = stock_reserve(type_verrouille)
            disponible = type_verrouille.quantite_stock - reserve
            if quantite > disponible:
                raise ValidationError(...)

        Intervient.objects.create(
            ligne_bsortie=ligne_db, utilisateur=utilisateur, role_intervention='autorisation',
            quantite_decidee=quantite, motif=motif or None,
        )
        ligne_db.quantite_autorisee = quantite
        ligne_db.quantite_validee = quantite
        ligne_db.etat_ligne = 'validee' if quantite > 0 else 'refusee'
        ligne_db.save(update_fields=['quantite_autorisee', 'quantite_validee', 'etat_ligne'])
        _recalculer_statut(bs)
    return ligne_db
```

C'est la fonction la plus **sensible** du projet. Elle mérite d'être lue comme une checklist :

| # | Vérification | Ce qui casserait sans elle |
|---|---|---|
| 1 | Compte actif | Un compte révoqué pourrait décider |
| 2 | Bon en attente + autorité choisie | Décision hors circuit |
| 3 | Rôle = autorité choisie | N'importe quel DG pourrait décider à la place du DGA désigné |
| 4 | Ligne encore `demandee` | Deux décisions sur la même ligne, la seconde écraserait la première |
| 5 | Quantité entre 0 et la demandée | On ne peut pas autoriser plus que demandé, ni une quantité négative |
| 6 | Motif si quantité différente ou refus | Une réduction sans justification serait invisible |
| 7 | Stock disponible suffisant | On promettrait plus que le stock réel |

Puis l'écriture :

- **`Intervient`** garde la trace : qui, quand, combien, pourquoi.
- **`quantite_autorisee` et `quantite_validee`** reçoivent la même valeur : il n'y a plus d'étape DCA, mais on conserve les deux champs pour les anciens bons.
- **`etat_ligne`** devient `validee` si la quantité est positive, `refusee` si elle vaut 0.
- **`_recalculer_statut`** met à jour le bon si toutes les lignes sont traitées.

::: analogie Le tampon unique
Imaginez un formulaire que trois directeurs peuvent signer, mais un seul est désigné pour ce dossier. La fonction vérifie que la personne qui tamponne est **bien celle qui a été désignée**, et que la case n'est pas déjà tamponnée. Le tampon `Intervient` est ensuite archivé dans le dossier.
:::

### `valider_ligne` : la porte fermée

```python
def valider_ligne(ligne, utilisateur, quantite, motif=''):
    """Ancienne étape DCA désactivée : l'autorité choisie décide désormais directement."""
    raise PermissionDenied("La validation DCA a été retirée du circuit. L'autorité désignée prend la décision finale.")
```

La fonction existe encore pour répondre aux anciens appels, mais elle refuse toujours. C'est un **vestige assumé** : les tests et l'historique peuvent encore la référencer. Une suppression pure aurait cassé des imports ; un refus explicite documente le changement de règle.

## `effectuer_sortie` : la seule opération qui diminue le stock

C'est la fonction la plus longue du projet (environ 130 lignes). On peut la découper en six phases.

### Phase 1 — Vérifier le bon

```python
_verifier_role(utilisateur, ROLES_SORTIE, "effectuer une sortie physique")
...
bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
if bs.statut not in ('valide', 'partiellement_sorti'):
    raise ValidationError(...)
lignes = list(bs.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).order_by('id'))
```

Seul le CAME sort physiquement, et seulement sur un bon validé ou déjà partiellement sorti. On ne considère que les lignes **encore livrables** : `validee` ou `partiellement_sortie`.

### Phase 2 — Construire le plan, ligne par ligne

```python
for ligne in lignes:
    deja_livre = sum(x.quantite_livree for x in ligne.lignes_sortie.all())
    restant = max(0, (ligne.quantite_validee or 0) - deja_livre)
    donnees = livraisons.get(ligne.id, {})
    quantite = int(donnees.get('quantite_livree', 0))
    articles_ids = [int(x) for x in donnees.get('articles_ids', [])]
    if quantite < 0 or quantite > restant:
        raise ValidationError(...)
    if ligne.type_article.gestion_individuelle:
        if quantite != len(articles_ids):
            raise ValidationError(...)
        if len(set(articles_ids)) != len(articles_ids):
            raise ValidationError(...)
    elif articles_ids:
        raise ValidationError(...)
    plan.append((ligne, quantite, articles_ids))
```

| Vérification | Signification |
|---|---|
| `restant` | Ce qui reste réellement à livrer sur cette ligne |
| `quantite` entre 0 et `restant` | On ne livre pas plus que validé, ni du négatif |
| Individuel : `quantite == len(articles_ids)` | Chaque exemplaire livré doit être nommé |
| Individuel : pas de doublon | Un même article ne peut pas être livré deux fois dans la même opération |
| Consommable : aucun `articles_ids` | Les consommables se comptent, ils ne s'identifient pas |

Une quantité à `0` est permise : le CAME peut livrer certaines lignes et laisser les autres pour plus tard.

### Phase 3 — Le total et les besoins agrégés

```python
total = sum(q for _, q, _ in plan)
if total <= 0:
    raise ValidationError("Sélectionnez au moins un article ou une quantité réellement remise.")

besoins = {}
for ligne, quantite, _ in plan:
    besoins[ligne.type_article_id] = besoins.get(ligne.type_article_id, 0) + quantite
types = {tid: TypeArticle.objects.select_for_update().get(pk=tid) for tid in sorted(besoins)}

for tid, besoin in besoins.items():
    if besoin > types[tid].quantite_stock:
        raise ValidationError(...)
```

Deux subtilités importantes :

1. **Agrégation.** Si deux lignes du même bon demandent le même type (3 puis 2), il faut vérifier le stock sur **5**, pas sur 3 puis 2 séparément. D'où le dictionnaire `besoins`.
2. **Tri des verrous.** On verrouille les types dans l'ordre de leur identifiant (`sorted(besoins)`). Cela évite les **interblocages** : si deux transactions verrouillaient deux types dans un ordre différent, elles pourraient s'attendre mutuellement indéfiniment.

### Phase 4 — Vérifier la disponibilité des articles physiques

```python
tous_ids = [aid for _, _, ids in plan for aid in ids]
if len(set(tous_ids)) != len(tous_ids):
    raise ValidationError("Un article physique ne peut apparaître que dans une seule ligne de cette sortie.")

for ligne, quantite, ids in plan:
    type_verrouille = types[ligne.type_article_id]
    if quantite > type_verrouille.quantite_stock:
        raise ValidationError(...)
    if type_verrouille.gestion_individuelle and ids:
        disponibles = list(
            Article.objects.select_for_update().filter(
                pk__in=ids, type_article=type_verrouille, statut='en_stock'
            )
        )
        if len(disponibles) != len(ids):
            raise ValidationError(...)
        articles_choisis[ligne.id] = disponibles
```

Trois contrôles :

- **Unicité globale** : le même article ne peut pas apparaître dans deux lignes de la même sortie. Le contrôle est refait ici car la première vérification était ligne par ligne.
- **Stock par ligne** : redondant avec l'agrégat, mais il produit un message plus précis en cas de problème.
- **Disponibilité réelle** : on relit les articles avec verrou et on vérifie qu'ils appartiennent bien au type, qu'ils sont en stock, et qu'ils sont **tous** trouvés (`len(disponibles) != len(ids)`). Si l'interface affichait une liste périmée, l'opération échoue proprement.

### Phase 5 — Créer la sortie et décrémenter

```python
numero = Sortie.objects.filter(bon_sortie=bs).count() + 1
sortie = Sortie.objects.create(
    bon_sortie=bs, date_sortie=date_sortie, quantite=total,
    ref_sortie=f"SOR-{bs.reference_bs}-{numero:02d}",
)
for ligne, quantite, _ in plan:
    if quantite == 0:
        continue
    type_verrouille = types[ligne.type_article_id]
    LigneSortie.objects.create(
        sortie=sortie, ligne_bsortie=ligne,
        type_article=type_verrouille, quantite_livree=quantite,
    )
    type_verrouille.quantite_stock -= quantite
    type_verrouille.save(update_fields=['quantite_stock'])
    ...
```

- La référence de sortie suit le format `SOR-<ref du bon>-<numéro>` : la première sortie d'un bon est `01`, la deuxième `02`. Un bon peut donc avoir plusieurs sorties partielles.
- Pour chaque ligne livrée : une `LigneSortie`, une décrémentation du stock physique, un mouvement.
- Si le type est individuel : les articles choisis sont ajoutés à la sortie, passent en statut `sorti`, reçoivent l'entité du bon, et chacun a son mouvement.
- Si le type est consommable : un seul mouvement avec la quantité, portant l'entité destinataire.
- Tous les mouvements partagent `operation_ref = sortie.ref_sortie` : on peut reconstituer l'opération complète.

### Phase 6 — Recalculer les états

```python
toutes_terminees = True
for ligne in lignes:
    deja_livre = sum(x.quantite_livree for x in ligne.lignes_sortie.all())
    if deja_livre >= (ligne.quantite_validee or 0):
        ligne.etat_ligne = 'sortie'
    else:
        ligne.etat_ligne = 'partiellement_sortie' if deja_livre > 0 else 'validee'
        toutes_terminees = False
    ligne.save(update_fields=['etat_ligne'])
bs.statut = 'sorti' if toutes_terminees else 'partiellement_sorti'
bs.save(update_fields=['statut'])
```

- Ligne entièrement livrée : `sortie`.
- Ligne partiellement livrée : `partiellement_sortie`.
- Ligne non livrée du tout : elle reste `validee` (elle attend une prochaine remise).
- Le bon est `sorti` seulement si **toutes** les lignes sont soldées ; sinon il est `partiellement_sorti`.

::: note Pourquoi relire `ligne.lignes_sortie.all()` ?
On vient de créer les lignes de sortie dans la base. L'`all()` refait la lecture et inclut les nouvelles remises. C'est la façon la plus simple d'avoir le total à jour sans recalcul manuel.
:::

::: piege Le verrou est pris après la vérification du rôle
`_verifier_role` s'exécute **avant** `transaction.atomic()`. C'est volontaire : inutile de verrouiller la base pour un utilisateur qui n'a pas le droit. En revanche, toutes les vérifications qui dépendent de l'état de la base (statut, stock) sont faites **dans** la transaction, après le verrou. Cet ordre est essentiel.
:::

## `cloturer_reliquat` : solder proprement

```python
def cloturer_reliquat(bon_sortie, utilisateur, motif):
    _verifier_role(utilisateur, ROLES_SORTIE, "clôturer le reliquat d'une demande")
    motif = (motif or '').strip()
    if not motif:
        raise ValidationError("Un motif est obligatoire pour clôturer le reliquat non livré.")
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if bs.statut != 'partiellement_sorti':
            raise ValidationError(...)
        sorties_sans_preuve = [
            sortie.ref_sortie for sortie in bs.sorties.all() if not sortie.document_livraison
        ]
        if sorties_sans_preuve:
            raise ValidationError(
                "Clôture impossible : le justificatif signé doit être déposé pour chaque sortie. "
                f"Sortie(s) sans preuve : {', '.join(sorties_sans_preuve)}."
            )
        bs.statut = 'cloture'
        bs.motif_cloture = motif
        bs.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).update(etat_ligne='cloturee')
        bs.cloture_par = utilisateur
        bs.cloture_le = timezone.now()
        bs.save(...)
```

Le CAME peut décider que le reste ne sera jamais livré (rupture, annulation…). La clôture :

- exige un **motif** : une décision aussi lourde doit être justifiée ;
- n'est possible que sur un bon **partiellement sorti** ;
- exige le **justificatif signé de chaque sortie déjà effectuée** : sans preuve, la clôture est refusée et le message cite les sorties concernées ;
- passe toutes les lignes restantes en `cloturee` ;
- libère donc le **stock réservé** : les quantités non livrées ne sont plus promises à personne.

::: attention Clôturer ne remet pas de stock physique
Les quantités n'ont jamais quitté le stock (elles étaient seulement réservées). La clôture les **dé-réserve**, c'est tout. Le stock physique reste inchangé, ce qui est correct : rien n'est sorti.
:::

## Les réparations

### `envoyer_en_reparation`

```python
art = Article.objects.select_for_update(of=('self',)).select_related(
    'type_article', 'entite_actuelle'
).get(pk=article.pk)
if not art.type_article.gestion_individuelle:
    raise ValidationError("Seuls les articles individualisés peuvent être envoyés en réparation.")
if art.statut not in ('en_stock', 'sorti'):
    raise ValidationError(...)

entite_origine = None
type_verrouille = None
if art.statut == 'sorti':
    if not art.entite_actuelle_id:
        raise ValidationError(...)
    entite_origine = art.entite_actuelle
else:
    type_verrouille = _verrouiller_type(art.type_article)
    if type_verrouille.quantite_stock <= 0:
        raise ValidationError("Stock incohérent : aucun exemplaire disponible pour cet article.")

base = f"REP-{art.id}-{art.ref_article}"[:135]
numero = Reparation.objects.filter(article=art).count() + 1
ref = f"{base}-{numero:02d}"
while Reparation.objects.filter(ref_reparation=ref).exists():
    numero += 1
    ref = f"{base}-{numero:02d}"
```

- Seuls les articles **individualisés** peuvent être réparés : un consommable n'a pas d'identité à réparer.
- L'article doit être **en stock** (il vient du CAME) ou **sorti** (il est détenu par une entité). Pour un article `sorti`, l'entité détentrice devient `entite_origine` : on saura à qui le rendre.
- Le stock du CAME n'est décrémenté que si l'article venait de ce stock. Un article détenu n'y était déjà plus : le décrémenter une seconde fois créerait une incohérence.
- La référence est construite à partir de l'identifiant et de la référence de l'article. On la **tronque à 135 caractères** pour laisser la place au suffixe `-NN` (la limite du champ est 150). La boucle `while` garantit l'unicité si un dossier précédent porte déjà ce numéro.

Puis :

```python
reparation = Reparation.objects.create(
    ref_reparation=ref, article=art, entite_origine=entite_origine,
    motif=motif, prestataire=..., envoyee_par=utilisateur,
)
art.statut = 'en_reparation'
art.entite_actuelle = None
art.save(update_fields=['statut', 'entite_actuelle'])
if type_verrouille is not None:
    type_verrouille.quantite_stock -= 1
    type_verrouille.save(update_fields=['quantite_stock'])
Mouvement.objects.create(
    type_mouvement='reparation', article=art, entite=entite_origine, ...
)
```

L'article sort du stock **disponible** : il n'est plus livrable pendant sa réparation. Le mouvement porte la référence du dossier et, le cas échéant, l'entité d'origine : on peut suivre le cycle complet.

### `terminer_reparation`

```python
rep = Reparation.objects.select_for_update().select_related('article').get(pk=reparation.pk)
if rep.etat != 'en_cours':
    raise ValidationError("Cette réparation n'est plus en cours.")
rep.etat = 'terminee'
rep.date_retour = timezone.now()
rep.terminee_par = utilisateur
if (commentaire or '').strip():
    rep.commentaire = (rep.commentaire + '\n' + commentaire.strip()).strip()
```

Une réparation terminée **ne remet pas** l'article en stock : c'est une étape distincte. Le commentaire s'**ajoute** au précédent (avec un saut de ligne) : on ne perd aucune note. L'article est toujours `en_reparation` ; pour un article du CAME, le stock reste décrémenté, et pour un article détenu, le stock du CAME n'a jamais bougé.

### `remettre_en_stock`

```python
rep = Reparation.objects.select_for_update().select_related('article__type_article').get(pk=reparation.pk)
if rep.etat != 'terminee':
    raise ValidationError("La réparation doit d'abord être marquée comme effectuée.")
art = Article.objects.select_for_update().get(pk=rep.article_id)
if art.statut != 'en_reparation':
    raise ValidationError(...)

type_verrouille = _verrouiller_type(art.type_article)
type_verrouille.quantite_stock += 1
type_verrouille.save(update_fields=['quantite_stock'])

art.statut = 'en_stock'
art.entite_actuelle = None
art.save(update_fields=['statut', 'entite_actuelle'])
...
Mouvement.objects.create(type_mouvement='reintegration', article=art, ..., operation_ref=rep.ref_reparation)
```

La remise en stock :

- exige une réparation `terminee` : on ne remet pas en stock un article encore chez le réparateur ;
- rend le stock au type (+1) ;
- remet l'article en `en_stock` et efface son entité détentrice;
- crée un mouvement `reintegration` portant la référence du dossier.

Un article venu d'une entité peut aussi être remis au CAME par cette voie : il redevient alors disponible au stock central. La reprise directe, ci-dessous, est l'autre issue.

### `restituer_a_entite`

```python
rep = Reparation.objects.select_for_update(of=('self',)).select_related(
    'article__type_article', 'entite_origine'
).get(pk=reparation.pk)
if rep.etat != 'terminee':
    raise ValidationError("La réparation doit d'abord être marquée comme effectuée.")
if not rep.entite_origine_id:
    raise ValidationError("Cet article vient du stock du CAME : utilisez la remise en stock.")

art = Article.objects.select_for_update().get(pk=rep.article_id)
if art.statut != 'en_reparation':
    raise ValidationError(...)

art.statut = 'sorti'
art.entite_actuelle = rep.entite_origine
art.save(update_fields=['statut', 'entite_actuelle'])

rep.etat = 'restituee_entite'
rep.date_restitution = timezone.now()
rep.restituee_par = utilisateur
rep.save(update_fields=['etat', 'date_restitution', 'restituee_par'])
Mouvement.objects.create(type_mouvement='restitution', article=art, entite=rep.entite_origine, ...)
```

La reprise directe :

- exige une réparation `terminee`, comme la remise en stock ;
- n'est possible **que** pour un article venu d'une entité — sinon, il n'y a personne à qui le rendre ;
- remet l'article à `sorti` chez **son entité d'origine**, sans passer par le stock du CAME ;
- ne modifie donc **pas** `quantite_stock` : l'unité n'est jamais revenue au CAME ;
- crée un mouvement `restitution` avec l'entité, la référence du dossier, l'auteur et la date.

::: note Trois états possibles après « terminée »
`terminee` → l'article attend son issue. `remise_en_stock` → il est revenu au CAME (mouvement `reintegration`). `restituee_entite` → il est reparti chez son entité (mouvement `restitution`). Chaque issue a son auteur et sa date, donc le dossier raconte toute l'histoire.
:::

## Le stock détenu par les entités

### `SENS_STOCK_ENTITE`

```python
SENS_STOCK_ENTITE = {
    'sortie': 1,
    'retour': -1,
    'reintegration': -1,
    'perte': -1,
    'mise_hors_service': -1,
}
```

Ce dictionnaire dit **dans quel sens** chaque type de mouvement modifie le stock détenu par une entité :

- `sortie` : l'entité **reçoit** → +1.
- `retour` : elle **rend** → −1.
- `reintegration` : elle rend un article réparé ou réaffecté → −1.
- `perte` : elle déclare une perte → −1.
- `mise_hors_service` : elle retire de l'usage → −1.

Les autres types (`entree`, `controle_retour`, `correction`…) ne sont pas comptés ici : ils ne concernent pas la détention par une entité.

### `stock_par_entite` : calculé, jamais stocké

```python
mouvements = (
    Mouvement.objects
    .filter(entite_id__in=entite_ids, type_article__isnull=False)
    .select_related('type_article__categorie')
    .order_by('id')
)
for mouvement in mouvements:
    sens = SENS_STOCK_ENTITE.get(mouvement.type_mouvement)
    if sens is None:
        continue
    entree = totaux.setdefault(mouvement.type_article_id, {...})
    entree['quantite'] += sens * (mouvement.quantite or 0)
```

L'idée forte : **on ne stocke pas un solde par entité**. On le recalcule à partir du journal des mouvements. Avantages :

1. **Une seule source de vérité** : le journal. Impossible d'avoir un solde qui contredit les mouvements.
2. **Corrigeable** : un mouvement de correction ajuste le solde.
3. **Auditable** : on peut expliquer chaque unité détenue par une suite de mouvements.

Ensuite, le calcul des articles individualisés ne passe pas par les mouvements, mais par l'état courant :

```python
articles = list(
    Article.objects
    .filter(statut='sorti', entite_actuelle_id__in=entite_ids)
    ...
)
```

C'est cohérent : pour un article individualisé, l'état (`statut` + `entite_actuelle`) est la source de vérité ; pour un consommable, il n'existe pas d'individu, donc on additionne les mouvements.

::: analogie Le relevé bancaire
Votre « solde » n'est pas stocké dans une case mise à jour à chaque achat : il se recalcule à partir de l'historique des opérations. Si une opération est contestée, on l'ajoute au relevé, on ne réécrit pas les anciennes. Le stock par entité fonctionne exactement comme un relevé bancaire.
:::

Les zéros sont filtrés (`if entree['quantite'] == 0: continue`) pour ne pas afficher des lignes inutiles. Les champs `nature`, `date_expiration` et `jours_alerte` sont inclus pour que l'écran « Mon stock » puisse afficher les alertes d'expiration sans requête supplémentaire. Pour les articles détenus, `date_expiration` porte la date **effective** de l'exemplaire et `date_expiration_source` indique si elle vient de l'article ou du type.

## Tableau récapitulatif des services

| Fonction | Qui | Écrit | Garde principale | Si on la supprime |
|---|---|---|---|---|
| `_crediter_reception` | interne | stock, articles, mouvements | verrou du type | Plus aucune entrée en stock |
| `ajouter_ligne_entree_en_attente` | CAME/admin | ligne d'entrée | entrée non réceptionnée | Impossible de préparer une réception |
| `confirmer_reception_entree` | CAME | stock, articles, mouvements, statut | rôle + quantités | Le stock n'entre jamais |
| `choisir_autorite` | Agent DSID | bon | rôle exact + choix unique | Le circuit ne démarre pas |
| `soumettre_bon_sortie` | Demandeur | bon | créateur + ≥1 ligne | Aucun bon ne part |
| `autoriser_ligne` | Autorité choisie | ligne + intervention | 7 vérifications | Aucune décision possible |
| `effectuer_sortie` | CAME | stock, sortie, articles, mouvements | plan complet + verrous | Le stock ne diminue jamais |
| `cloturer_reliquat` | CAME | bon + lignes | motif + statut partiel + preuves signées | Les reliquats restent réservés à vie |
| `envoyer_en_reparation` | Maintenance/CAME | article, stock, mouvement | article en stock ou sorti | Pas de maintenance |
| `terminer_reparation` | Maintenance/CAME | réparation | état en cours | Pas de fin de réparation |
| `remettre_en_stock` | Maintenance/CAME | stock, article, mouvement | réparation terminée | L'article reste bloqué |
| `restituer_a_entite` | Maintenance/CAME | article, mouvement | réparation terminée + entité d'origine | Retour au CAME imposé à tous |
| `stock_par_entite` | lecture | rien | — | L'écran Mon stock est vide |

## Ce qu'il faut retenir

::: def Les six idées du chapitre
1. **Toutes les règles vivent dans les services**, les vues ne font que traduire HTTP.
2. **Une transaction par opération** : tout réussit ou rien n'est écrit.
3. **`select_for_update`** sérialise les accès concurrents au stock ; on verrouille toujours les types dans un ordre stable.
4. **Trois stocks** : physique, réservé, disponible pour autorisation. La sortie est la seule opération qui diminue le physique.
5. **On vérifie le plan complet avant d'écrire** : c'est ce qui évite les états à moitié modifiés.
6. **Le journal des mouvements est la source de vérité** du stock des entités ; on ne stocke pas de solde séparé.
:::
