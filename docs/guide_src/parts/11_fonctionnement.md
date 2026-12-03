# Le fonctionnement global : trois parcours complets

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Suivre trois opérations réelles de bout en bout : une réception d'entrée, un bon de sortie livré partiellement puis clôturé, et une réparation. Pour chaque étape : qui agit, quel écran, quel appel HTTP, quel service, quelles lignes en base, quel effet sur le stock. C'est le chapitre à relire la veille de l'oral.</p></div>
:::

## Parcours A — Une entrée de 10 ordinateurs, 8 reçus

**Contexte.** Le fournisseur annonce 10 ordinateurs portables. L'agent DSID saisit l'entrée. Le CAME réceptionne physiquement : il n'en trouve que 8.

::: raw
<div class="diagram">
<div class="diagram-title">Schéma 11.1 — Réception d'une entrée</div>
<div class="diagram-flow">
<div class="diagram-node">Agent DSID<br><small>crée l'entrée<br>statut « en attente »</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Ajoute 1 ligne<br><small>10 ordinateurs</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Téléverse<br><small>bon de commande</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">CAME ouvre<br><small>le détail</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Saisit 8 reçus<br><small>0 à 10 accepté</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Confirme<br><small>stock +8</small></div>
</div>
<div class="diagram-flow">
<div class="diagram-node">8 articles créés<br><small>réf. REF-...-001 à 008</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">8 mouvements<br><small>type « entree »</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Entrée<br><small>« réceptionnée »</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Badge<br><small>« réception partielle »</small></div>
</div>
</div>
:::

### Étape 1 — Créer l'entrée

**Écran.** Entrées → « + Nouvelle entrée ».
**Requête.** `POST /api/entrees/` avec `{ref_entree, date_entree, origine: "achat", fournisseur}`.
**Vue.** `EntreeViewSet` vérifie le rôle (`agent_dsid` ou `agent_came`), puis `perform_create` force `utilisateur = request.user`.
**Base.** Une ligne dans `Entree`, statut `en_attente_reception`.
**Stock.** Aucun changement : une annonce n'est pas une réception.

### Étape 2 — Ajouter la ligne

**Requête.** `POST /api/entrees/{id}/ajouter_ligne/` avec `{type_article, quantite: 10}`.
**Service.** `ajouter_ligne_entree_en_attente` vérifie que l'entrée est encore en attente, puis crée la `LigneEntree`.
**Base.** `LigneEntree(quantite=10, quantite_recue=NULL)`.
**Stock.** Toujours rien. `quantite_recue = NULL` signifie « pas encore compté ».

### Étape 3 — Téléverser le justificatif

**Requête.** `POST /api/entrees/{id}/televerser-document/` (multipart).
**Contrôles.** Rôle `agent_came`, extension PDF/PNG/JPG, taille ≤ 10 Mo.
**Base.** `document_fichier` enregistré dans `backend/media/documents/entrees/AAAA/MM/`.

### Étape 4 — Le CAME compte les cartons

**Écran.** Il ouvre le détail. Les champs de réception sont préremplis à 10 (la quantité attendue). Il corrige à **8**.
**Requête.** `POST /api/entrees/{id}/confirmer_reception/` avec `{receptions: [{ligne: 1, quantite_recue: 8}]}`.

### Étape 5 — Le service vérifie, puis écrit

`confirmer_reception_entree` exécute, dans une transaction :

| Contrôle | Résultat |
|---|---|
| Rôle CAME actif | OK |
| Entrée encore `en_attente_reception` | OK |
| Chaque ligne a une quantité | OK |
| `0 ≤ 8 ≤ 10` | OK |
| Somme > 0 | OK |
| Alors seulement : écriture | — |

Écritures :

1. `LigneEntree.quantite_recue = 8`.
2. `TypeArticle.quantite_stock += 8` → **10 → 18** (imaginons un stock initial de 10).
3. Huit `Article` créés : `REF-ENTREE-42-7-001` … `-008`, statut `en_stock`.
4. Huit `Mouvement` de type `entree`, `operation_ref = ENT-REF-ENTREE-42-L1`.
5. `Entree.statut = receptionnee`, `reception_confirmee_par = CAME`, `reception_confirmee_le = maintenant`.

**État final.**

| Donnée | Valeur |
|---|---|
| Entrée | `receptionnee` |
| Ligne | attendu 10, reçu 8 |
| Stock du type | +8 |
| Articles individuels | 8 |
| Mouvements | 8 |
| Badge interface | « réception partielle » |

::: note Les 2 manquants ne créent rien
Aucun stock, aucun article, aucun mouvement pour les 2 non reçus. Si le fournisseur livre plus tard, on crée une **nouvelle entrée** de 2. On ne modifie jamais une entrée réceptionnée : c'est la règle « on ne réécrit pas l'histoire ».
:::

## Parcours B — Un bon de sortie de 5, autorisé à 3, livré à 2, clôturé

**Contexte.** Le stock d'ordinateurs est de **10**. Un demandeur réclame **5** ordinateurs. Le DSID désigne le **DGA**. Le DGA autorise **3** (stock insuffisant pour 5, mais suffisant pour 3). Le CAME livre **2**, puis clôture le reliquat de **1** (rupture fournisseur).

::: raw
<div class="diagram">
<div class="diagram-title">Schéma 11.2 — Circuit complet du bon de sortie</div>
<div class="diagram-flow">
<div class="diagram-node">Demandeur<br><small>brouillon + 1 ligne de 5</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Soumettre<br><small>en attente du DSID</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Agent DSID<br><small>choisit le DGA</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">DGA décide<br><small>3 + motif</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Bon validé<br><small>réservé = 3</small></div>
</div>
<div class="diagram-flow">
<div class="diagram-node">CAME livre 2<br><small>sélectionne 2 articles</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Stock −2<br><small>8 restants</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Partiellement<br><small>sorti</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Clôture du reliquat<br><small>motif obligatoire</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Bon clôturé<br><small>réservé = 0</small></div>
</div>
</div>
:::

### Étape 1 — Le demandeur crée un brouillon

**Écran.** Bons de sortie → « + Nouveau bon ».
**Requête.** `POST /api/bons-sortie/` avec `{reference_bs, date_bs, entite}`.
**Vue.** `perform_create` **impose** l'entité du profil pour un demandeur (le champ envoyé est ignoré s'il diffère).
**Base.** `BonSortie` statut `brouillon`, `utilisateur = demandeur`.
**Stock.** Inchangé.

Puis, pour chaque ligne : `POST /api/bons-sortie/{id}/ajouter_ligne/` → `LigneBSortie(quantite_demandee=5, etat_ligne='demandee')`.

### Étape 2 — Soumission

**Écran.** Bouton « Soumettre » (visible seulement pour le créateur et un rôle de soumission).
**Service.** `soumettre_bon_sortie` vérifie : rôle, créateur, statut brouillon, au moins une ligne.
**Base.** `statut = en_attente_choix_autorite`.
**Stock.** Toujours inchangé : une demande n'engage rien.

### Étape 3 — Le DSID choisit l'autorité

**Écran.** Bouton « Choisir l'autorité » → modale avec trois choix.
**Requête.** `POST /api/bons-sortie/{id}/choisir_autorite/` avec `{autorite: "dga"}`.
**Service.** `choisir_autorite` exige le rôle **exact** `agent_dsid`, un code valide, et vérifie qu'aucune autorité n'a déjà été choisie.
**Base.** `autorite_choisie = dga`, `autorite_choisie_par`, `autorite_choisie_le`, `statut = en_attente_autorisation`.

### Étape 4 — Le DGA décide

**Écran.** Bouton « Traiter les lignes ». Pour chaque ligne, l'interface demande une quantité (préremplie au minimum entre la demande et le stock) et un motif si la quantité change.
**Requête.** `POST /api/lignes-bsortie/{id}/autoriser/` avec `{quantite: 3, motif: "stock insuffisant"}`.
**Service.** `autoriser_ligne` vérifie, dans l'ordre :

| # | Contrôle | Valeur du scénario |
|---|---|---|
| 1 | Compte actif | oui |
| 2 | Bon en attente + autorité choisie | oui |
| 3 | Rôle = autorité choisie (`dga`) | oui |
| 4 | Ligne encore `demandee` | oui |
| 5 | `0 ≤ 3 ≤ 5` | oui |
| 6 | Motif car 3 ≠ 5 | « stock insuffisant » |
| 7 | `3 ≤ stock disponible` (10 − 0) | oui |

**Écritures.** Une `Intervient` (qui, quand, 3, motif), `quantite_autorisee = 3`, `quantite_validee = 3`, `etat_ligne = validee`, puis `_recalculer_statut` : plus aucune ligne `demandee`, au moins une `validee` → `statut = valide`.

**Trois stocks après décision.**

| Stock | Valeur | Calcul |
|---|---|---|
| Physique | 10 | Rien n'est sorti |
| Réservé | 3 | Ligne validée, rien de livré |
| Disponible pour autorisation | 7 | 10 − 3 |

::: attention Un bon validé ne sort rien
C'est la confusion la plus fréquente : « validé » signifie **promis**, pas **livré**. Le stock physique ne baisse qu'à la sortie physique du CAME. En attendant, les 3 unités sont **réservées** : un autre bon ne pourra pas les promettre.
:::

### Étape 5 — Le CAME prépare la remise

**Écran.** Bouton « Effectuer sortie physique ».
**Requête.** `GET /api/sorties/options/?bon_sortie={id}`.
**Réponse.** Pour la ligne : autorisé 3, déjà livré 0, restant 3, stock actuel 10, et la liste des articles `en_stock` avec leurs références.

### Étape 6 — Le CAME sélectionne 2 articles

Dans la modale, il coche **deux** références physiques (par exemple `...-001` et `...-003`). La quantité se déduit du nombre de cases : **2**.
**Requête.** `POST /api/sorties/effectuer/` avec :

```json
{
  "bon_sortie": 12,
  "date_sortie": "2026-11-16",
  "livraisons": [
    {"ligne_bsortie": 34, "quantite_livree": 2, "articles_ids": [101, 103]}
  ]
}
```

### Étape 7 — `effectuer_sortie` écrit

Contrôles majeurs : rôle CAME, bon `valide`, ligne livrable, `2 ≤ restant 3`, exactement 2 articles, articles du bon type, `en_stock`, distincts, stock suffisant (2 ≤ 10). Puis, dans une transaction :

1. `Sortie` créée : `SOR-BS-2026-012-01`, quantité 2.
2. `LigneSortie(quantite_livree=2)`.
3. `TypeArticle.quantite_stock -= 2` → **8**.
4. Les articles 101 et 103 passent `sorti`, `entite_actuelle = entité du bon`.
5. Deux `Mouvement` de type `sortie`, `operation_ref = SOR-BS-2026-012-01`.
6. Ligne : déjà livré 2 < validé 3 → `etat_ligne = partiellement_sortie`.
7. Bon : `statut = partiellement_sorti`.

**Stocks après livraison partielle.**

| Stock | Valeur | Calcul |
|---|---|---|
| Physique | 8 | 10 − 2 |
| Réservé | 1 | 3 autorisés − 2 livrés |
| Disponible pour autorisation | 7 | 8 − 1 |

Le disponible pour autorisation **reste 7** : on a libéré 2 unités physiques mais on a aussi consommé 2 unités de réservation. C'est cohérent : la promesse restante n'a pas changé.

### Étape 8 — Imprimer, signer, archiver

**PDF.** `GET /api/sorties/{id}/bon-physique/` génère le document avec les deux références, l'autorité et sa décision.
**Scan.** `POST /api/sorties/{id}/televerser-preuve/` archive le bon signé.
**Consultation.** Le lien « Consulter le bon signé » apparaît dans les mouvements.

### Étape 9 — Clôturer le reliquat

Le CAME décide que l'unité restante ne sera pas livrée.
**Requête.** `POST /api/sorties/cloturer-reliquat/` avec `{bon_sortie: 12, motif: "rupture fournisseur"}`.
**Service.** Vérifie rôle, motif non vide, bon `partiellement_sorti`, et **preuve signée de chaque sortie déjà effectuée**. Si une preuve manque, la clôture est refusée avec la liste des sorties concernées ; il faut d'abord téléverser le justificatif. Puis :

- `BonSortie.statut = cloture`, `motif_cloture`, `cloture_par`, `cloture_le` ;
- la ligne passe `cloturee` ;
- **le réservé tombe à 0** ; le stock physique reste **8**.

**Bilan final.**

| Donnée | Valeur |
|---|---|
| Demandé | 5 |
| Autorisé | 3 |
| Livré | 2 |
| Clôturé non livré | 1 |
| Stock physique | 8 |
| Réservé | 0 |
| Statut du bon | `cloture` |
| Statut de la ligne | `cloturee` |
| Sorties | 1 (`SOR-...-01`) |
| Mouvements de sortie | 2 |
| Décision | 1 ligne `Intervient` |

::: note Pourquoi ne pas avoir modifié la quantité demandée ?
Parce que l'histoire doit rester lisible : « il a demandé 5, on a accordé 3, on en a livré 2, on a abandonné 1 ». Si l'on réécrivait la demande à 2, on perdrait la trace de la réduction et du reliquat. Les quatre quantités racontent chacune une étape.
:::

## Parcours C — Une réparation

**Contexte.** L'article 101 est détenu par une entité. Il tombe en panne : l'agent de maintenance l'envoie en réparation, puis choisit l'issue — retour au CAME, ou reprise directe par l'entité d'origine.

::: raw
<div class="diagram">
<div class="diagram-title">Schéma 11.3 — Cycle d'une réparation</div>
<div class="diagram-flow">
<div class="diagram-node">Article<br><small>en stock ou sorti</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Envoyer<br><small>motif + prestataire</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">en réparation<br><small>CAME −1 si stock CAME</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Terminer<br><small>date retour</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">Remettre au CAME<br><small>stock +1</small></div>
<div class="diagram-arrow">ou</div>
<div class="diagram-node">Reprise directe<br><small>sorti chez l'entité</small></div>
</div>
</div>
:::

Le schéma montre les deux issues possibles après « terminer ». La remise au CAME est l'issue par défaut ; la reprise directe n'est proposée que si l'article venait d'une entité.

### Envoi

**Requête.** `POST /api/reparations/envoyer/` avec `{article, motif, prestataire}`.
**Service.** `envoyer_en_reparation` vérifie le rôle (maintenance ou CAME), le motif, le suivi individuel, le statut (`en_stock` ou `sorti`). Puis :

- crée `Reparation` avec une référence `REP-{article.id}-{ref_article}-NN` ;
- si l'article était `sorti`, mémorise son entité dans `entite_origine` ; sinon `entite_origine = null` ;
- article → `en_reparation`, `entite_actuelle = None` ;
- stock −1 **uniquement** pour un article du CAME ;
- mouvement `reparation` avec `operation_ref = ref_reparation` et, le cas échéant, l'entité d'origine.

### Fin de réparation

**Requête.** `POST /api/reparations/{id}/terminer/` avec `{commentaire}`.
**Service.** `terminer_reparation` exige l'état `en_cours` : état `terminee`, `date_retour`, `terminee_par`, commentaire ajouté (pas écrasé). L'article est **toujours** `en_reparation`, le stock toujours décrémenté : réparé ne veut pas dire rangé.

### Remise en stock

**Requête.** `POST /api/reparations/{id}/remettre-en-stock/`.
**Service.** `remettre_en_stock` exige l'état `terminee` et l'article `en_reparation` :

- stock +1 ;
- article → `en_stock`, `entite_actuelle = None` ;
- réparation → `remise_en_stock` ;
- mouvement `reintegration` avec la référence du dossier.

### Reprise directe par l'entité

**Requête.** `POST /api/reparations/{id}/restituer-entite/`.
**Service.** `restituer_a_entite` exige l'état `terminee`, et un `entite_origine` non nul. Si l'article venait du stock du CAME, la réponse est un 400 qui renvoie vers la remise en stock. Sinon :

- article → `sorti`, `entite_actuelle = entite_origine` ;
- réparation → `restituee_entite`, `date_restitution`, `restituee_par` ;
- mouvement `restitution` avec l'entité et la référence du dossier ;
- **aucun** changement de `quantite_stock` : l'article n'est jamais revenu au CAME.

::: attention Pourquoi l'article n'est-il pas remis en stock automatiquement à la fin de la réparation ?
Parce que la réparation peut être terminée au prestataire alors que l'article n'est pas encore **revenu physiquement** au CAME. Deux étapes distinctes = deux réalités distinctes. Le stock ne remonte que lorsqu'on est sûr que l'article est de retour et disponible — ou qu'il repart directement chez son entité, ce que la reprise directe enregistre.
:::

## Ce qui se passe côté écran

Pour chacune des actions, React suit le même cycle :

1. L'utilisateur clique → une fonction `async` démarre.
2. Un indicateur peut passer à « en cours » (`receptionEnCours`, `enregistrementPreuve`).
3. `api.xxx()` envoie la requête.
4. En cas de succès : mise à jour locale de l'objet (la modale) et `reload()` de la liste.
5. En cas d'erreur : `catch` → `setErreur` ou `alert`, et l'état précédent est conservé.
6. React re-rend les composants dont l'état a changé.

::: note Pourquoi `reload()` plutôt qu'une mise à jour locale de la liste ?
Parce que l'opération peut avoir modifié **plusieurs** objets : un bon, ses lignes, une sortie, des articles. Recharger la liste garantit la cohérence. C'est moins « optimal » qu'une mise à jour fine, mais beaucoup plus sûr. Pour un projet de cette taille, c'est le bon compromis.
:::

## Les mécanismes transversaux

Chaque requête traverse la même chaîne, quel que soit le parcours :

| Couche | Ce qu'elle fait | Si elle échoue |
|---|---|---|
| Navigateur | Envoie cookie de session + CSRF | 403 CSRF |
| Middleware mot de passe | Bloque tout sauf 3 routes | 403 `password_change_required` |
| Authentification DRF | Charge l'utilisateur | 403 non authentifié |
| Vue | Filtre le queryset par rôle | Liste vide ou 404 |
| Serializer | Valide la forme | 400 avec message champ par champ |
| Service | Applique le fond, verrouille, écrit | 400 ou 403 avec message métier |
| Base | Contraintes, clés étrangères | Erreur transactionnelle annulée |

## Les refus, et pourquoi ils sont normaux

| Tentative | Réponse | Raison |
|---|---|---|
| Soumettre le bon d'un autre | 403 | Seul le créateur soumet |
| Décider quand on n'est pas l'autorité choisie | 403 | Rôle exact exigé |
| Autoriser 6 quand 5 sont demandés | 400 | Plafond de la demande |
| Autoriser sans motif une réduction | 400 | Justification obligatoire |
| Sortir plus que le restant | 400 | Calcul du restant |
| Sortir un article déjà sorti | 400 | Unicité et statut vérifiés |
| Livrer deux fois le même article | 400 | Doublon refusé |
| Confirmer deux fois une réception | 400 | Statut déjà `receptionnee` |
| Supprimer une catégorie utilisée | 409 | `PROTECT` |
| Modifier un bon soumis | 400 | Seul un brouillon est modifiable |
| Changer de mot de passe avec un mauvais ancien | 400 | Sécurité de session |
| Appeler l'API sans changer son mot de passe temporaire | 403 | Middleware |

::: astuce Comment répondre à « et si deux agents cliquent en même temps ? »
Réponse courte : PostgreSQL verrouille la ligne du type d'article (`SELECT ... FOR UPDATE`), donc la deuxième opération attend, relit le stock à jour et échoue proprement si le stock ne suffit plus. Aucun stock négatif n'est possible. C'est le rôle de `_verrouiller_type` et des transactions.
:::

## La carte des statuts

::: raw
<div class="diagram">
<div class="diagram-title">Schéma 11.4 — Les états d'un bon et d'une ligne</div>
<div class="diagram-flow">
<div class="diagram-node">brouillon<br><small>modifiable</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">attente choix<br><small>DSID</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">attente décision<br><small>autorité</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">validé<br><small>ou refusé</small></div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">partiellement<br>sorti</div>
<div class="diagram-arrow">→</div>
<div class="diagram-node">sorti<br><small>ou clôturé</small></div>
</div>
</div>
:::

Ligne : `demandee` → `validee` (ou `refusee`) → `partiellement_sortie` → `sortie` (ou `cloturee`). Les états `autorisee`, `rejetee`, `en_attente_validation` subsistent pour les données historiques.

## Ce qu'il faut retenir

::: def Les cinq idées du chapitre
1. Une **entrée** ne crée du stock qu'à la **confirmation CAME**, ligne par ligne ; le reliquat d'une réception se traite par une nouvelle entrée.
2. Un **bon validé réserve** sans sortir ; seule la **sortie physique** diminue le stock.
3. Le circuit est **linéaire et traçable** : chaque étape a son acteur, sa date et sa preuve.
4. Un **reliquat** se clôture avec un motif **et toutes les preuves signées** ; il libère la réservation sans toucher au stock physique.
5. Chaque refus correspond à une **règle explicite**, vérifiée dans le service, pas seulement dans l'interface.
:::
