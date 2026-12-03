# Ajouter des fonctionnalités : 3 simples, 3 avancées

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Apprendre à faire évoluer le projet seule. Chaque exemple donne la démarche, les fichiers à modifier, le code à ajouter et sa justification. Les trois premiers sont accessibles tout de suite ; les trois suivants touchent le métier et demandent plus de rigueur (tests, migrations, transactions).</p></div>
:::

::: note La méthode générale
1. **Écrire la règle en français** : qui, quoi, quand, quelles erreurs.
2. **Trouver la couche** : affichage (React), API (vue/serializer), métier (service), données (modèle + migration).
3. **Modifier du plus profond au plus visible** : modèle → migration → service → serializer → vue → frontend.
4. **Tester** : un test métier pour la règle, un essai manuel pour l'écran.
:::

## Simple 1 — Ajouter un champ « observation » au bon de sortie

**But.** Permettre au demandeur d'ajouter une note libre (« pour le service comptabilité »).

### Fichiers à modifier

| Fichier | Modification |
|---|---|
| `backend/inventaire/models.py` | Nouveau champ sur `BonSortie` |
| `backend/inventaire/migrations/` | Migration générée |
| `backend/inventaire/serializers.py` | Exposer le champ |
| `frontend/src/pages/BonsSortie.jsx` | Saisie + affichage |

### 1. Le modèle

```python
class BonSortie(models.Model):
    ...
    motif_cloture = models.TextField(blank=True, default='')
    # Note libre du demandeur, visible dans le détail.
    observation = models.TextField(blank=True, default='')
```

`blank=True` autorise le champ vide dans les formulaires ; `default=''` évite les `NULL` et simplifie l'affichage. On préfère une chaîne vide à `NULL` pour un texte libre.

### 2. La migration

```bash
cd backend
source venv/Scripts/activate
python manage.py makemigrations inventaire
python manage.py migrate
```

`makemigrations` compare les modèles au dernier état connu et génère un fichier `0019_...py`. `migrate` l'applique. **Ne modifiez jamais une migration déjà appliquée** : créez-en une nouvelle.

### 3. Le serializer

```python
class BonSortieSerializer(serializers.ModelSerializer):
    ...
    class Meta:
        model = BonSortie
        fields = [
            'id', 'reference_bs', 'date_bs', 'statut', 'statut_libelle',
            'document', 'document_fichier', 'entite', 'entite_nom',
            'utilisateur', 'utilisateur_nom', 'lignes',
            'autorite_choisie', 'autorite_choisie_libelle',
            'autorite_choisie_par', 'autorite_choisie_par_nom', 'autorite_choisie_le',
            'motif_cloture', 'cloture_par', 'cloture_par_nom', 'cloture_le',
            'observation',
        ]
```

Ne l'ajoutez **pas** à `read_only_fields` : le demandeur doit pouvoir l'écrire. Attention : `perform_update` n'autorise la modification que sur un brouillon. Pour modifier l'observation après soumission, il faudrait une action dédiée (voir « pour aller plus loin »).

### 4. L'écran

Dans le formulaire de création :

```jsx
<Field label="Observation (facultatif)">
  <textarea
    value={observation}
    onChange={(e) => setObservation(e.target.value)}
    rows={2}
    placeholder="Précisions pour le CAME ou l'autorité…"
  />
</Field>
```

Avec l'état correspondant :

```jsx
const [observation, setObservation] = useState('');
```

Puis dans l'appel :

```jsx
const bs = await api.create('bons-sortie', {
  reference_bs: reference.trim(),
  date_bs: today(),
  entite: entiteId || user?.entite_unique?.id,
  observation: observation.trim(),
});
```

Et dans la modale de détail :

```jsx
{bsSelectionne.observation && (
  <p style={{ gridColumn: '1 / -1' }}>
    <strong>Observation :</strong> {bsSelectionne.observation}
  </p>
)}
```

::: attention Pensez à vider l'état après création
Dans le bloc de succès de `creerBon`, ajoutez `setObservation('')`, sinon le texte reste pour le bon suivant. C'est un petit détail qui rend l'interface propre.
:::

## Simple 2 — Rechercher un bon par référence

**But.** Un champ de recherche « BS-2026 » filtre la liste côté serveur.

### Backend : `BonSortieViewSet.get_queryset`

```python
def get_queryset(self):
    qs = super().get_queryset()
    ...
    qs = _filtrer(qs, self.request, ['statut', 'entite'])
    recherche = (self.request.query_params.get('recherche') or '').strip()
    if recherche:
        qs = qs.filter(reference_bs__icontains=recherche)
    return qs
```

- `icontains` produit un `ILIKE '%...%'` : insensible à la casse et cherche n'importe où dans la chaîne.
- On filtre **après** les règles de rôle : un demandeur ne peut pas trouver le bon d'un autre, même en cherchant sa référence. L'ordre des filtres est une question de sécurité.

### Frontend

```jsx
const [recherche, setRecherche] = useState('');
const { data: bons, loading, error, reload } = useLoad(
  () => api.list('bons-sortie', { recherche }),
  [recherche],
);
```

```jsx
<input
  type="search"
  placeholder="Rechercher une référence…"
  value={recherche}
  onChange={(e) => setRecherche(e.target.value)}
  style={{ minWidth: '220px' }}
/>
```

`useLoad` relance la requête à chaque frappe, car `recherche` est dans les dépendances. Pour un vrai confort, ajoutez un **anti-rebond** (attendre 300 ms après la dernière frappe) :

```jsx
const [recherche, setRecherche] = useState('');
const [rechercheAppliquee, setRechercheAppliquee] = useState('');

useEffect(() => {
  const t = setTimeout(() => setRechercheAppliquee(recherche), 300);
  return () => clearTimeout(t);
}, [recherche]);
```

Puis utilisez `rechercheAppliquee` dans `useLoad`. Sans anti-rebond, une frappe de 10 lettres déclenche 10 requêtes : inutile et coûteux.

::: note Pourquoi pas `_filtrer` ?
`_filtrer` fait des égalités exactes (`filter(champ=valeur)`). Une recherche partielle demande `icontains`, spécifique. C'est pour cela qu'on l'écrit explicitement.
:::

## Simple 3 — Signaler les bons en attente depuis plus de 7 jours

**But.** Un badge rouge attire l'œil sur les dossiers qui dorment. Aucun changement de base : c'est un calcul d'affichage.

### `frontend/src/lib/format.js`

```javascript
export function joursDepuis(texte) {
  if (!texte) return null;
  const d = new Date(`${String(texte).slice(0, 10)}T00:00:00`);
  const now = new Date();
  const debut = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.floor((debut - d) / 86400000);
}
```

Pourquoi `T00:00:00` et une date « début de journée » ? Pour comparer des **jours calendaires locaux**, sans décalage UTC ni heure d'été. `Math.floor` sur une différence en millisecondes donne un nombre de jours entiers.

### `frontend/src/pages/BonsSortie.jsx`

```jsx
import { Badge, ... } from '../components/ui';
import { fmtDate, fmtDateHeure, joursDepuis } from '../lib/format';
```

Dans la cellule « Statut » :

```jsx
<td>
  <StatutBadge statut={b.statut} />
  {['en_attente_choix_autorite', 'en_attente_autorisation'].includes(b.statut)
    && joursDepuis(b.date_bs) > 7 && (
      <div style={{ marginTop: '0.35rem' }}>
        <Badge ton="rouge">En attente depuis {joursDepuis(b.date_bs)} j</Badge>
      </div>
    )}
</td>
```

::: astuce Pourquoi `date_bs` et pas la date de soumission ?
Le modèle ne stocke pas la date de soumission. `date_bs` est la date du bon : elle approximate l'ancienneté. Pour être exact, ajoutez un champ `soumise_le` renseigné dans `soumettre_bon_sortie`. C'est une petite évolution de modèle, mais elle rend l'alerte fiable. Sachez expliquer cette limite.
:::

## Avancé 1 — Enregistrer le retour d'un article au CAME

**But.** Un article sorti chez une entité revient au CAME. Aujourd'hui, le type de mouvement `retour` et `SENS_STOCK_ENTITE` existent déjà, mais aucune action ne les utilise. On va combler ce manque pour les articles individualisés.

::: note Pourquoi commencer par les articles individualisés ?
Parce qu'un article a une identité : on sait exactement lequel revient. Pour un consommable, il faudrait savoir **combien** reviennent et rattacher le retour à une sortie d'origine ; cela demande un modèle `Retour` dédié. On commence par le cas sûr, puis on généralise.
:::

### Le service (`services.py`)

```python
ROLES_RETOUR = {'agent_came'}


def retourner_article(article, utilisateur, motif='', nom_agent=''):
    """Réintègre un article individualisé sorti, chez le CAME."""
    _verifier_role(utilisateur, ROLES_RETOUR, "enregistrer le retour d'un article")
    motif = (motif or '').strip()

    with transaction.atomic():
        art = Article.objects.select_for_update().select_related('type_article').get(pk=article.pk)
        if not art.type_article.gestion_individuelle:
            raise ValidationError("Seuls les articles individualisés peuvent faire l'objet d'un retour nominatif.")
        if art.statut != 'sorti':
            raise ValidationError(
                f"Cet article n'est pas sorti (statut : {art.get_statut_display()})."
            )

        ancienne_entite = art.entite_actuelle
        type_verrouille = _verrouiller_type(art.type_article)

        art.statut = 'en_stock'
        art.entite_actuelle = None
        art.save(update_fields=['statut', 'entite_actuelle'])

        type_verrouille.quantite_stock += 1
        type_verrouille.save(update_fields=['quantite_stock'])

        base = f"RET-{art.id}-{art.ref_article}"[:135]
        numero = Mouvement.objects.filter(
            type_mouvement='retour', article=art
        ).count() + 1
        Mouvement.objects.create(
            type_mouvement='retour',
            article=art,
            utilisateur=utilisateur,
            utilisateur_nom_saisi=_nom_agent(utilisateur, nom_agent),
            utilisateur_role_saisi=utilisateur.get_role_display(),
            entite=ancienne_entite,
            operation_ref=f"{base}-{numero:02d}",
        )
    return art
```

Points importants :

1. **Verrou sur l'article et sur le type** : deux retours simultanés du même article sont sérialisés.
2. **`entite=ancienne_entite`** sur le mouvement : le stock de l'entité baisse (−1 via `SENS_STOCK_ENTITE['retour']`), celui du CAME remonte (+1).
3. La référence de mouvement est unique par article et par numéro de retour.

### Le serializer d'entrée

```python
class RetourArticleInputSerializer(serializers.Serializer):
    motif = serializers.CharField(required=False, allow_blank=True)
```

### La vue (`views.py`)

```python
@action(detail=True, methods=['post'], serializer_class=RetourArticleInputSerializer)
@gerer_erreurs_metier
def retourner(self, request, pk=None):
    article = self.get_object()
    donnees = self.get_serializer(data=request.data)
    donnees.is_valid(raise_exception=True)
    article = services.retourner_article(
        article, request.user, donnees.validated_data.get('motif', ''),
    )
    return Response(ArticleSerializer(article).data)
```

À ajouter dans `ArticleViewSet` — qui est aujourd'hui en **lecture seule**. Une action `@action` est justement le bon outil : elle ajoute un comportement sans ouvrir le CRUD.

### L'écran

Dans `Articles.jsx`, pour un article `sorti`, si l'utilisateur est CAME ou admin :

```jsx
{article.statut === 'sorti' && (user?.role === 'agent_came' || user?.is_superuser || user?.role === 'admin') && (
  <button
    type="button"
    className="btn btn-sm"
    onClick={async () => {
      const motif = prompt('Motif du retour (facultatif) :') || '';
      try {
        await api.retournerArticle(article.id, motif);
        reload();
      } catch (err) {
        alert('Retour impossible : ' + err.message);
      }
    }}
  >
    Retour au CAME
  </button>
)}
```

Et dans `api/index.js` :

```javascript
retournerArticle: (id, motif) =>
  requete('POST', `/articles/${id}/retourner/`, { motif }),
```

### Le test

```python
def test_retour_article_sorti(self):
    # ... créer une entrée individuelle, autoriser, sortir ...
    stock_avant = self.type.quantite_stock
    services.retourner_article(self.article, self.agent_came, motif='fin de mission')
    self.article.refresh_from_db()
    self.type.refresh_from_db()
    self.assertEqual(self.article.statut, 'en_stock')
    self.assertIsNone(self.article.entite_actuelle)
    self.assertEqual(self.type.quantite_stock, stock_avant + 1)
    self.assertTrue(
        Mouvement.objects.filter(article=self.article, type_mouvement='retour').exists()
    )
```

::: attention Le stock de l'entité diminue aussi
Via `SENS_STOCK_ENTITE['retour'] = -1`, l'écran « Mon stock » de l'entité retirera l'article. Vérifiez-le manuellement : c'est la preuve que les deux vues du stock restent cohérentes.
:::

::: note Généraliser aux consommables
Il faudrait un modèle `Retour` (date, entité, utilisateur) et des lignes avec `type_article` et `quantite`, puis vérifier que la quantité retournée ne dépasse pas la quantité sortie et non encore retournée. C'est un vrai mini-lot de développement : parlez-en comme d'une évolution planifiée, pas comme d'un oubli.
:::

## Avancé 2 — Paginer les listes et accélérer les filtres

**But.** Aujourd'hui, chaque liste charge **toutes** les lignes. Avec des milliers de mouvements, l'écran ralentit. On active la pagination serveur et on prépare les index.

### 1. Activer la pagination (`settings.py`)

```python
REST_FRAMEWORK = {
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 25,
}
```

Toutes les listes renvoient alors :

```json
{"count": 412, "next": "...?page=2", "previous": null, "results": [ ... ]}
```

::: attention Le frontend doit suivre
`asList` renvoie déjà `donnee.results` : les écrans continuent d'afficher les 25 premiers éléments, mais **sans boutons de page**, l'utilisateur ne verra jamais la suite. Il faut donc adapter l'interface (point 3).
:::

### 2. Ajouter des index utiles

Les colonnes filtrées ou triées souvent méritent un index :

```python
class BonSortie(models.Model):
    ...
    class Meta:
        indexes = [
            models.Index(fields=['statut']),
            models.Index(fields=['entite', 'statut']),
        ]
```

```python
class Mouvement(models.Model):
    ...
    class Meta:
        indexes = [
            models.Index(fields=['type_mouvement', 'date_mouvement']),
        ]
```

Puis :

```bash
python manage.py makemigrations inventaire
python manage.py migrate
```

Un index accélère la lecture mais ralentit un peu l'écriture. On indexe donc les colonnes réellement filtrées, pas toutes. Pour vérifier, utilisez `EXPLAIN ANALYZE` dans `psql` sur une requête lente.

### 3. Adapter l'API frontend

```javascript
// api/index.js — nouvelle fonction qui garde l'enveloppe complète
page: (ressource, params) => requete('GET', `/${ressource}/${construireQuery(params)}`),
```

Puis dans l'écran :

```jsx
const [page, setPage] = useState(1);
const { data, loading, error, reload } = useLoad(
  () => api.page('bons-sortie', { page }),
  [page],
);
const bons = data?.results || [];
const total = data?.count || 0;
```

```jsx
{data && (
  <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', justifyContent: 'flex-end' }}>
    <button className="btn btn-sm" disabled={!data.previous} onClick={() => setPage((p) => p - 1)}>Précédent</button>
    <span>{total} bon(s) — page {page}</span>
    <button className="btn btn-sm" disabled={!data.next} onClick={() => setPage((p) => p + 1)}>Suivant</button>
  </div>
)}
```

### 4. Les exports restent complets

`ExporterMixin._lignes_export` utilise `self.filter_queryset(self.get_queryset())` **sans** passer par la pagination : l'export Excel/PDF contient donc toutes les lignes visibles par l'utilisateur, pas seulement la page courante. C'est le comportement souhaité. Vérifiez-le après l'activation.

::: note Le coût réel de la pagination
Il faut adapter **chaque** écran de liste (bons, entrées, articles, mouvements, réparations, utilisateurs, référentiels). C'est mécanique mais long. Une approche progressive : commencer par `MouvementViewSet` (le plus volumineux), mesurer, puis généraliser.
:::

## Avancé 3 — Notifier les acteurs par e-mail

**But.** Quand le DSID choisit une autorité, l'autorité reçoit un e-mail. Quand l'autorité décide, le demandeur est informé. Le circuit ne dépend plus d'un appel téléphonique.

### 1. Un module dédié `inventaire/notifications.py`

```python
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

logger = logging.getLogger(__name__)


def notifier_apres_commit(destinataires, sujet, message):
    emails = [e for e in destinataires if e]
    if not emails:
        return

    def envoyer():
        try:
            send_mail(
                sujet,
                message,
                settings.DEFAULT_FROM_EMAIL,
                emails,
                fail_silently=False,
            )
        except Exception:
            # Une notification ne doit jamais annuler une opération métier.
            logger.exception("Échec de notification à %s", emails)

    transaction.on_commit(envoyer)
```

Trois principes :

1. **`transaction.on_commit`** : l'e-mail part seulement si la transaction est validée. Sinon, on annoncerait une décision qui a été annulée.
2. **`try/except` interne** : un serveur mail en panne ne doit pas faire échouer une sortie de matériel.
3. **Aucune donnée sensible** dans le message : pas de mot de passe, pas de secret. Un lien vers l'application suffit.

### 2. Brancher sur le choix de l'autorité

Dans `choisir_autorite`, juste après la transaction :

```python
from .notifications import notifier_apres_commit
from .models import Utilisateur

...

    destinataires = list(
        Utilisateur.objects
        .filter(role=bs.autorite_choisie, actif=True)
        .exclude(email='')
        .values_list('email', flat=True)
    )
    notifier_apres_commit(
        destinataires,
        f"Bon de sortie {bs.reference_bs} à décider",
        f"Le DSID vous a désigné pour décider du bon {bs.reference_bs} "
        f"({bs.entite.nom_entite}). Connectez-vous à PAOSITRA SMART ASSET.",
    )
    bon_sortie.refresh_from_db()
    return bon_sortie
```

### 3. Brancher sur la décision

Dans `autoriser_ligne`, après la transaction :

```python
    decision = "refusée" if quantite == 0 else f"autorisée pour {quantite}"
    notifier_apres_commit(
        [bs.utilisateur.email],
        f"Décision sur votre bon {bs.reference_bs}",
        f"Votre demande a été {decision} par l'autorité désignée. "
        f"Consultez le détail dans l'application.",
    )
```

Ici, `bs` est déjà chargé dans la transaction. Après la transaction, ses attributs restent valables pour la lecture.

### 4. Tester sans envoyer d'e-mails

```python
from django.core import mail
from django.test import override_settings

@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
def test_email_choix_autorite(self):
    services.choisir_autorite(self.bon, self.agent_dsid, 'dga')
    self.assertEqual(len(mail.outbox), 1)
    self.assertIn(self.bon.reference_bs, mail.outbox[0].subject)
```

`locmem` stocke les messages en mémoire : aucun e-mail ne part, et on peut vérifier destinataire, sujet et contenu.

::: attention Les tests et `on_commit`
En test, une transaction est parfois enveloppée et n'est jamais « commitée » au sens strict. Si vos notifications ne partent pas dans les tests, utilisez `django.test.TestCase` (qui exécute `on_commit` via `captureOnCommitCallbacks`) ou appelez explicitement les callbacks. C'est un piège classique.
:::

::: note Et si l'envoi est lent ?
`send_mail` bloque la requête HTTP jusqu'à la réponse du serveur SMTP. `EMAIL_TIMEOUT = 20` limite l'attente. Pour aller plus loin : file d'attente (Celery/RQ) et envoi asynchrone. C'est la suite logique de cette évolution, pas un prérequis.
:::

## Récapitulatif

| Évolution | Couches touchées | Migration | Difficulté | Risque |
|---|---|---|---|---|
| Observation du bon | modèle, serializer, React | oui | ★ | faible |
| Recherche par référence | vue, React | non | ★ | faible |
| Alerte 7 jours | React seulement | non | ★ | aucun |
| Retour d'article | service, serializer, vue, React, tests | non | ★★★ | moyen (stock) |
| Pagination + index | settings, React, modèles | oui (index) | ★★ | moyen (tous les écrans) |
| Notifications | module, services, tests | non | ★★ | faible si `on_commit` |

::: def La règle d'or des évolutions
Toute évolution qui touche au **stock** ou au **statut** passe par un **service**, dans une **transaction**, avec un **verrou**, et un **test**. Toute évolution purement visuelle peut rester dans React. C'est ce qui protège le projet quand il grandit.
:::
