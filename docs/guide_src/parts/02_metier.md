# Le métier : règles, rôles et cycle de vie

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Comprendre le fonctionnement réel du stock et du circuit de sortie avant de lire le code. C'est le chapitre le plus important pour l'oral : un jury pardonne une hésitation sur un nom de fichier, jamais une erreur sur une règle métier. Toutes les règles décrites ici sont implémentées dans <code>backend/inventaire/services.py</code> et vérifiées par les tests.</p></div>
:::

## Les objets du métier et leurs liens

Le système manipule quatorze objets métier. On peut les voir comme les pièces d'un jeu de construction, reliées par des flèches « un vers plusieurs ».

| Objet | Rôle | Relié à |
|---|---|---|
| **Entité** | Une direction, une agence ou un dépôt | Bons de sortie, articles détenus |
| **Catégorie** | Grande famille de produits (informatique, consommables…) | Types d'articles |
| **Type d'article** | Le modèle générique et son stock global | Lignes d'entrée, articles, lignes de bon |
| **Fournisseur** | L'origine d'un achat | Entrées |
| **Entrée** | Une livraison reçue au CAM | Lignes d'entrée (plusieurs) |
| **Ligne d'entrée** | Un produit et une quantité dans une entrée | Un type d'article, des articles créés |
| **Article** | Un exemplaire physique identifié | Un type, une ligne d'entrée, un détenteur |
| **Bon de sortie** | La demande d'une entité | Des lignes de bon |
| **Ligne de bon** | Un produit et une quantité demandés | Un type d'article, des interventions, des lignes de sortie |
| **Intervention** | La décision d'une autorité sur une ligne | Une ligne de bon, un utilisateur |
| **Sortie** | Une remise physique de matériel | Des lignes de sortie, des articles |
| **Ligne de sortie** | Ce qui a été livré pour une ligne de bon | Une ligne de bon, un type d'article |
| **Mouvement** | La trace d'un changement de stock | Un article **ou** un type d'article |
| **Réparation** | Un dossier d'envoi en réparation | Un article |

Trois chaînes suffisent à retenir l'essentiel :

- **Chaîne d'entrée** : Fournisseur → Entrée → Ligne d'entrée → Articles (si suivi individuel).
- **Chaîne de demande** : Entité → Bon de sortie → Lignes de bon → Interventions.
- **Chaîne de livraison** : Bon validé → Sortie → Lignes de sortie → Articles remis → Mouvements.

::: note Le cœur du modèle
Le **type d'article** porte le stock global (`quantite_stock`). L'**article** porte l'identité physique (numéro de série, clé de licence) et le détenteur (`entite_actuelle`). Cette séparation permet de gérer à la fois des produits comptés en vrac (cartouches d'encre) et des produits suivis un par un (ordinateurs).
:::

## Les quatre quantités d'une ligne de demande

C'est la notion qui déroute le plus souvent les débutants. Une ligne de bon de sortie porte **quatre quantités successives**, et il faut savoir les distinguer.

::: raw
<div class="diagram">
<svg viewBox="0 0 760 210" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">
  <defs><marker id="f2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#1f4e79"/></marker></defs>
  <rect x="15" y="45" width="150" height="70" rx="6" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="90" y="68" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0c4a6e">Demandée</text>
  <text x="90" y="86" text-anchor="middle" font-size="8.6" fill="#0c4a6e">saisie par le demandeur</text>
  <text x="90" y="101" text-anchor="middle" font-size="8.6" fill="#0c4a6e">quantite_demandee</text>

  <line x1="168" y1="80" x2="196" y2="80" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f2)"/>
  <text x="182" y="70" text-anchor="middle" font-size="7.6" fill="#334155">décision</text>

  <rect x="200" y="45" width="150" height="70" rx="6" fill="#dcfce7" stroke="#16a34a"/>
  <text x="275" y="68" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#14532d">Autorisée</text>
  <text x="275" y="86" text-anchor="middle" font-size="8.6" fill="#14532d">décidée par l'autorité</text>
  <text x="275" y="101" text-anchor="middle" font-size="8.6" fill="#14532d">quantite_autorisee</text>

  <line x1="353" y1="80" x2="381" y2="80" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f2)"/>
  <text x="367" y="70" text-anchor="middle" font-size="7.6" fill="#334155">reprise</text>

  <rect x="385" y="45" width="150" height="70" rx="6" fill="#fef3c7" stroke="#d97706"/>
  <text x="460" y="68" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#78350f">Validée</text>
  <text x="460" y="86" text-anchor="middle" font-size="8.6" fill="#78350f">quantité à remettre</text>
  <text x="460" y="101" text-anchor="middle" font-size="8.6" fill="#78350f">quantite_validee</text>

  <line x1="538" y1="80" x2="566" y2="80" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f2)"/>
  <text x="552" y="70" text-anchor="middle" font-size="7.6" fill="#334155">remise</text>

  <rect x="570" y="45" width="175" height="70" rx="6" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="657" y="68" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#4c1d95">Livrée</text>
  <text x="657" y="86" text-anchor="middle" font-size="8.6" fill="#4c1d95">remise par le CAME</text>
  <text x="657" y="101" text-anchor="middle" font-size="8.6" fill="#4c1d95">somme des quantite_livree</text>

  <text x="380" y="150" text-anchor="middle" font-size="8.8" fill="#475569">Si l'autorité réduit la quantité ou refuse, un motif est obligatoire.</text>
  <text x="380" y="168" text-anchor="middle" font-size="8.8" fill="#475569">Depuis la suppression du circuit DCA, « autorisée » et « validée » portent la même valeur.</text>
  <text x="380" y="188" text-anchor="middle" font-size="9.2" font-weight="bold" fill="#17365d">Demandée &#8805; Autorisée = Validée &#8805; Livrée</text>
</svg>
<div class="legende">Schéma 2.1 — Les quatre quantités d'une ligne, de la demande à la remise.</div>
</div>
:::

Exemple concret. Une direction demande **10 imprimantes**. Le stock physique est de 12, mais 5 sont déjà réservées par un autre bon validé.

- Quantité demandée : **10**.
- Stock disponible pour autorisation : 12 − 5 = **7**.
- L'autorité autorise **7** et saisit un motif (« stock disponible insuffisant »).
- Le CAME remet **5** imprimantes le premier jour : la ligne passe en « partiellement sortie ».
- Le CAME remet **2** imprimantes le lendemain : la ligne passe à « sortie », et le bon à « sorti ».

::: piege Ne confondez pas « autorisée » et « disponible »
Une ligne autorisée **réserve** du stock, mais ne le diminue pas. Le stock physique ne baisse qu'au moment de la **sortie physique**. C'est ce qui permet d'imprimer un bon signé sans avoir vidé le magasin avant la remise réelle.
:::

## Le circuit du bon de sortie

Le bon de sortie est le document central du processus. Il avance dans un circuit à étapes, chaque étape ayant un acteur précis et un statut précis.

::: raw
<div class="diagram">
<svg viewBox="0 0 760 300" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">
  <defs><marker id="f3" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#1f4e79"/></marker></defs>

  <text x="380" y="18" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#17365d">Les cinq étapes du bon de sortie</text>

  <rect x="12" y="45" width="136" height="86" rx="6" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="80" y="66" text-anchor="middle" font-size="9.6" font-weight="bold" fill="#0c4a6e">1. Brouillon</text>
  <text x="80" y="82" text-anchor="middle" font-size="8" fill="#0c4a6e">création du bon</text>
  <text x="80" y="95" text-anchor="middle" font-size="8" fill="#0c4a6e">et de ses lignes</text>
  <text x="80" y="112" text-anchor="middle" font-size="7.6" fill="#0369a1">statut : brouillon</text>

  <line x1="150" y1="88" x2="168" y2="88" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f3)"/>

  <rect x="170" y="45" width="136" height="86" rx="6" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="238" y="64" text-anchor="middle" font-size="9.6" font-weight="bold" fill="#0c4a6e">2. Soumission</text>
  <text x="238" y="80" text-anchor="middle" font-size="8" fill="#0c4a6e">le demandeur envoie</text>
  <text x="238" y="93" text-anchor="middle" font-size="8" fill="#0c4a6e">le bon au DSID</text>
  <text x="238" y="112" text-anchor="middle" font-size="7.2" fill="#0369a1">en_attente_choix_autorite</text>

  <line x1="308" y1="88" x2="326" y2="88" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f3)"/>

  <rect x="328" y="45" width="136" height="86" rx="6" fill="#fef3c7" stroke="#d97706"/>
  <text x="396" y="64" text-anchor="middle" font-size="9.6" font-weight="bold" fill="#78350f">3. Choix</text>
  <text x="396" y="80" text-anchor="middle" font-size="8" fill="#78350f">le DSID désigne</text>
  <text x="396" y="93" text-anchor="middle" font-size="8" fill="#78350f">DG, DGA ou Dir. DSID</text>
  <text x="396" y="112" text-anchor="middle" font-size="7.6" fill="#92400e">en_attente_autorisation</text>

  <line x1="466" y1="88" x2="484" y2="88" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f3)"/>

  <rect x="486" y="45" width="136" height="86" rx="6" fill="#dcfce7" stroke="#16a34a"/>
  <text x="554" y="64" text-anchor="middle" font-size="9.6" font-weight="bold" fill="#14532d">4. Décision</text>
  <text x="554" y="80" text-anchor="middle" font-size="8" fill="#14532d">ligne par ligne :</text>
  <text x="554" y="93" text-anchor="middle" font-size="8" fill="#14532d">accepter, réduire, refuser</text>
  <text x="554" y="112" text-anchor="middle" font-size="7.6" fill="#166534">valide ou refuse</text>

  <line x1="624" y1="88" x2="642" y2="88" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f3)"/>

  <rect x="644" y="45" width="104" height="86" rx="6" fill="#ede9fe" stroke="#7c3aed"/>
  <text x="696" y="64" text-anchor="middle" font-size="9.6" font-weight="bold" fill="#4c1d95">5. Sortie</text>
  <text x="696" y="80" text-anchor="middle" font-size="8" fill="#4c1d95">remise CAME</text>
  <text x="696" y="93" text-anchor="middle" font-size="8" fill="#4c1d95">puis clôture</text>
  <text x="696" y="112" text-anchor="middle" font-size="7.2" fill="#5b21b6">sorti / partiel</text>

  <rect x="12" y="155" width="136" height="34" rx="17" fill="#f1f5f9" stroke="#cbd5e1"/>
  <text x="80" y="176" text-anchor="middle" font-size="8.8" fill="#334155">Demandeur</text>
  <rect x="170" y="155" width="136" height="34" rx="17" fill="#f1f5f9" stroke="#cbd5e1"/>
  <text x="238" y="176" text-anchor="middle" font-size="8.8" fill="#334155">Demandeur</text>
  <rect x="328" y="155" width="136" height="34" rx="17" fill="#f1f5f9" stroke="#cbd5e1"/>
  <text x="396" y="176" text-anchor="middle" font-size="8.8" fill="#334155">Agent DSID</text>
  <rect x="486" y="155" width="136" height="34" rx="17" fill="#f1f5f9" stroke="#cbd5e1"/>
  <text x="554" y="176" text-anchor="middle" font-size="8.8" fill="#334155">Autorité choisie</text>
  <rect x="644" y="155" width="104" height="34" rx="17" fill="#f1f5f9" stroke="#cbd5e1"/>
  <text x="696" y="176" text-anchor="middle" font-size="8.8" fill="#334155">Agent CAME</text>

  <line x1="80" y1="137" x2="80" y2="152" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"/>
  <line x1="238" y1="137" x2="238" y2="152" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"/>
  <line x1="396" y1="137" x2="396" y2="152" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"/>
  <line x1="554" y1="137" x2="554" y2="152" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"/>
  <line x1="696" y1="137" x2="696" y2="152" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"/>

  <text x="380" y="226" text-anchor="middle" font-size="8.8" fill="#475569">Un bon dont toutes les lignes sont refusées devient « refusé ». Un bon partiellement livré peut être clôturé avec un motif, une fois les preuves signées déposées.</text>
  <text x="380" y="244" text-anchor="middle" font-size="8.8" fill="#475569">L'agent DSID ne peut pas décider à la place de l'autorité, même s'il est administrateur : le rôle doit correspondre exactement.</text>
  <text x="380" y="270" text-anchor="middle" font-size="9.2" font-weight="bold" fill="#17365d">Aucune étape ne peut être sautée : le serveur vérifie le statut avant chaque action.</text>
</svg>
<div class="legende">Schéma 2.2 — Circuit du bon de sortie, acteurs et statuts.</div>
</div>
:::

### Les neuf statuts du bon de sortie

| Statut | Signification | Qui le déclenche |
|---|---|---|
| `brouillon` | Le bon est en cours de préparation, modifiable | Demandeur / agent de direction |
| `en_attente_choix_autorite` | Le bon est soumis, le DSID doit choisir qui décide | Le créateur, par « Soumettre » |
| `en_attente_autorisation` | Une autorité est désignée, la décision est attendue | L'agent DSID, par « Choisir l'autorité » |
| `en_attente_validation` | Ancienne étape DCA, conservée pour l'historique | Plus utilisée |
| `valide` | Au moins une ligne a une quantité autorisée supérieure à zéro | Automatique, après décisions |
| `refuse` | Toutes les lignes ont été refusées | Automatique, après décisions |
| `partiellement_sorti` | Une partie des quantités validées a été remise | L'agent CAME |
| `sorti` | Toutes les quantités validées ont été remises | L'agent CAME |
| `cloture` | Le reliquat non livré est abandonné, avec un motif ; toutes les preuves signées doivent être déposées | L'agent CAME |

### Les huit états d'une ligne

| État | Signification |
|---|---|
| `demandee` | En attente de la décision de l'autorité |
| `autorisee` | Quantité acceptée (état historique, conservé pour compatibilité) |
| `refusee` | Quantité refusée (zéro), avec motif |
| `validee` | Quantité prête à être remise par le CAME |
| `rejetee` | Ancien état DCA, conservé pour l'historique |
| `partiellement_sortie` | Une partie de la quantité validée a été remise |
| `sortie` | Toute la quantité validée a été remise |
| `cloturee` | Le reliquat non remis est abandonné, avec motif (preuves des sorties existantes exigées) |

::: attention La règle de décision, à connaître par cœur
- Quantité autorisée **égale** à la quantité demandée : acceptation simple, aucun motif exigé.
- Quantité autorisée **inférieure** (y compris zéro) : **motif obligatoire**. Un refus s'enregistre comme une autorisation de quantité zéro avec motif.
- La quantité autorisée ne peut jamais **dépasser** la quantité demandée, ni dépasser le stock disponible pour autorisation.
:::

## L'entrée et sa réception physique

Une entrée suit deux étapes distinctes, et c'est volontaire :

1. **Enregistrement théorique** : on saisit ce que le fournisseur annonce (référence, date, origine, fournisseur, lignes de produits). Rien n'entre en stock.
2. **Réception physique** : le magasinier CAME compte ce qui est réellement arrivé, ligne par ligne, et confirme. **Seules les quantités reçues entrent en stock.**

Cette séparation évite un problème classique : le bon de livraison annonce 10 imprimantes, le camion en livre 8. Si l'on créditait le stock dès la saisie, le stock serait faux avant même l'ouverture des cartons.

::: analogie Le colis commandé en ligne
Vous commandez 3 livres. Le suivi affiche « expédié » (l'entrée théorique), mais votre étagère ne contient encore rien. Le jour où le facteur sonne, vous ouvrez le colis et vous constatez qu'il n'y a que 2 livres (la réception physique). C'est ce comptage réel qui compte, pas l'annonce du vendeur.
:::

| Statut d'entrée | Signification |
|---|---|
| `en_attente_reception` | Enregistrée, en attente du comptage physique par le CAME |
| `receptionnee` | Réception confirmée ; le stock a été crédité des quantités reçues |

Règles appliquées par `confirmer_reception_entree` :

- Chaque ligne doit recevoir une quantité, comprise entre **0** et la quantité annoncée.
- La somme des quantités reçues doit être **strictement positive** : on ne confirme pas une réception vide.
- Les quantités reçues peuvent être **inférieures** aux quantités annoncées : un écart de livraison est donc possible sans blocage.
- Une entrée déjà réceptionnée ne peut plus être modifiée ; un complément se saisit dans une **nouvelle entrée**.
- Pour un produit à suivi individuel, chaque exemplaire reçu crée un **article** avec une référence automatique : `REF-ENTREE-IDTYPE-001`.

::: note Forme de la référence d'article
Pour l'entrée `ENT-2026-001`, le type d'article numéro 4, le premier exemplaire reçu s'appelle `ENT-2026-001-4-001`. Cette référence est lisible, unique et reconstituable : elle raconte d'où vient l'article.
:::

## Le calcul du stock

Trois formules suffisent. Elles sont implémentées dans les fonctions `stock_disponible`, `stock_reserve` et `stock_disponible_pour_autorisation`.

```
stock_physique   = TypeArticle.quantite_stock
stock_reserve    = somme, pour chaque ligne autorisée ou validée ou partiellement sortie,
                   de (quantite_autorisee - quantites déjà livrées)
stock_disponible = stock_physique - stock_reserve
```

Démonstration chiffrée, avec des imprimantes :

| Étape | Stock physique | Réservé | Disponible pour autorisation |
|---|---|---|---|
| Réception de 10 imprimantes | 10 | 0 | 10 |
| Bon A validé pour 6 | 10 | 6 | 4 |
| Bon B demande 5 | 10 | 6 | 4 → **refusé**, 5 > 4 |
| Bon B réduit à 4 | 10 | 10 | 0 |
| Sortie physique de 2 imprimantes pour A | 8 | 8 | 0 |
| Sortie physique des 4 restantes pour A | 4 | 4 | 0 |
| Sortie des 4 de B | 0 | 0 | 0 |

::: attention Pourquoi le stock physique ne baisse pas à l'autorisation ?
Parce qu'une autorisation est une **promesse**, pas une remise. Si le stock baissait à l'autorisation, le magasin afficherait zéro alors que les imprimantes sont encore sur l'étagère. La réserve, elle, empêche de promettre deux fois le même objet.
:::

## La sortie physique

La sortie physique est **la seule opération qui diminue réellement le stock**. Elle est exécutée par un agent CAME, sur un bon validé ou partiellement sorti.

Le principe : le CAME indique, ligne par ligne, **ce qu'il remet réellement**. Il peut remettre moins que la quantité validée. La différence restante pourra être remise plus tard, ou abandonnée par une clôture de reliquat.

Pour un produit à suivi individuel (ordinateur, licence), le CAME doit **cocher les articles précis** remis. Le serveur vérifie que :

- le nombre d'articles cochés est exactement égal à la quantité remise ;
- chaque article appartient bien au type demandé ;
- chaque article est encore au statut « en stock » ;
- aucun article n'est sélectionné deux fois, ni dans deux lignes différentes ;
- le stock physique du type est suffisant.

À chaque sortie, le système :

1. crée une **Sortie** avec une référence `SOR-REF-BS-NN` (NN = numéro de la sortie pour ce bon) ;
2. crée les **lignes de sortie** correspondantes ;
3. **décrémente** le stock physique du type ;
4. passe chaque article remis au statut `sorti` et lui affecte l'entité destinataire ;
5. crée un **mouvement** par article ou par type, avec l'agent et l'entité ;
6. met à jour l'état des lignes (`sortie` ou `partiellement_sortie`) et le statut du bon (`sorti` ou `partiellement_sorti`).

Le bon de sortie physique peut être imprimé en PDF, avec les zones de signature. Une **preuve de livraison** (document scanné) peut être téléversée après la remise.

### La clôture du reliquat

Si une partie de la quantité validée n'est jamais remise (produit épuisé, demande annulée), le CAME peut **clôturer le reliquat**. Cette action est irréversible et exige un **motif écrit**. Les lignes concernées passent à `cloturee`, le bon passe à `cloture`, et la quantité non livrée cesse d'être réservée.

Avant d'autoriser cette clôture, le serveur vérifie que **chaque sortie déjà enregistrée possède sa preuve de livraison signée** (`document_livraison`). S'il en manque une, la clôture est refusée et la réponse liste les références concernées (`preuves_manquantes`). Le CAME doit donc téléverser les preuves manquantes d'abord. Cette règle ferme administrativement le bon : aucune quantité ne reste « en attente » sans justificatif.

::: piege La clôture n'est pas une suppression
On ne supprime ni la ligne, ni la quantité autorisée. On indique simplement que le reste ne sera pas livré, avec un motif et l'auteur de la décision. L'historique reste complet.
:::

## Le cycle de vie d'un article individuel

Les produits à suivi individuel possèdent une fiche Article et un statut propre.

::: raw
<div class="diagram">
<svg viewBox="0 0 760 205" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">
  <defs><marker id="f4" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#1f4e79"/></marker></defs>
  <rect x="20" y="65" width="150" height="60" rx="6" fill="#dcfce7" stroke="#16a34a"/>
  <text x="95" y="90" text-anchor="middle" font-size="10" font-weight="bold" fill="#14532d">En stock</text>
  <text x="95" y="108" text-anchor="middle" font-size="8" fill="#14532d">au CAME, disponible</text>

  <rect x="305" y="65" width="150" height="60" rx="6" fill="#e0f2fe" stroke="#0284c7"/>
  <text x="380" y="90" text-anchor="middle" font-size="10" font-weight="bold" fill="#0c4a6e">Sorti</text>
  <text x="380" y="108" text-anchor="middle" font-size="8" fill="#0c4a6e">chez l'entité</text>

  <rect x="590" y="65" width="150" height="60" rx="6" fill="#fef3c7" stroke="#d97706"/>
  <text x="665" y="90" text-anchor="middle" font-size="10" font-weight="bold" fill="#78350f">En réparation</text>
  <text x="665" y="108" text-anchor="middle" font-size="8" fill="#78350f">dossier REP-…</text>

  <line x1="173" y1="95" x2="302" y2="95" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f4)"/>
  <text x="237" y="85" text-anchor="middle" font-size="7.6" fill="#334155">sortie</text>

  <line x1="458" y1="95" x2="587" y2="95" stroke="#1f4e79" stroke-width="1.6" marker-end="url(#f4)"/>
  <text x="522" y="85" text-anchor="middle" font-size="7.2" fill="#334155">envoi (origine mémorisée)</text>

  <path d="M665,65 L665,24 L95,24 L95,62" fill="none" stroke="#16a34a" stroke-width="1.3" marker-end="url(#f4)"/>
  <text x="380" y="19" text-anchor="middle" font-size="7.6" fill="#166534">remise en stock (réintègre le CAME)</text>

  <path d="M95,65 L95,42 L665,42 L665,62" fill="none" stroke="#d97706" stroke-width="1.3" marker-end="url(#f4)"/>
  <text x="380" y="56" text-anchor="middle" font-size="7.6" fill="#92400e">envoi en réparation (stock CAME)</text>

  <path d="M665,125 L665,178 L380,178 L380,128" fill="none" stroke="#1f4e79" stroke-width="1.3" marker-end="url(#f4)"/>
  <text x="522" y="173" text-anchor="middle" font-size="7.6" fill="#334155">reprise directe par l'entité d'origine</text>
</svg>
<div class="legende">Schéma 2.3 — Cycle de vie d'un article individuel : deux origines de réparation, deux issues tracées.</div>
</div>
:::

Quatre statuts existent dans le modèle : `en_stock`, `sorti`, `en_reparation`, `hors_service`. Le circuit implémenté est le suivant :

- Une **sortie physique** passe l'article de `en_stock` à `sorti` et renseigne `entite_actuelle`.
- Un **envoi en réparation** est possible depuis `en_stock` (article du CAME) **ou** depuis `sorti` (article détenu par une entité). Dans le premier cas, le stock physique diminue de 1 ; dans le second, le stock du CAME ne bouge pas, mais l'entité d'origine est mémorisée dans `entite_origine` et l'article perd son détenteur courant (`entite_actuelle = null`). Dans les deux cas, l'article passe à `en_reparation` et un mouvement `reparation` est créé.
- La **remise en stock** après réparation repasse l'article à `en_stock`, efface le détenteur et **réintègre une unité** au stock physique du CAME. C'est l'issue par défaut.
- La **reprise directe par l'entité** n'est possible que si l'article venait d'une entité (`entite_origine` renseignée). L'article repasse à `sorti` chez cette même entité, l'état devient `restituee_entite`, et un mouvement `restitution` est créé. Le stock du CAME n'est pas modifié : l'article n'y est jamais revenu.
- Le statut `hors_service` existe comme valeur, mais aucun écran ne le déclenche aujourd'hui : c'est une piste d'évolution naturelle.

::: attention Ce qui est implémenté, ce qui est prévu
Le document de contexte prévoit aussi une **table Opérateur** avec saisie libre du nom à chaque opération. Dans le code actuel, la double identité est assurée autrement : chaque **mouvement** conserve le compte connecté (`utilisateur`) **et** une copie du nom et du rôle au moment de l'opération (`utilisateur_nom_saisi`, `utilisateur_role_saisi`). Si le compte change de nom ou de rôle plus tard, l'historique ne change pas. La table Opérateur séparée reste un objectif à valider — sachez le dire honnêtement au jury.
:::

## Les réparations

Le cycle de maintenance est volontairement simple, en trois temps :

1. **Envoi en réparation** — un agent de maintenance ou un agent CAME choisit un article individualisé `en_stock` (stock CAME) ou `sorti` (détenu par une entité), saisit un motif obligatoire et, facultativement, un prestataire. L'article passe à `en_reparation`, un mouvement `reparation` est créé et un dossier `REP-...` est ouvert. Pour un article du CAME, le stock physique diminue de 1 ; pour un article détenu, le stock du CAME est inchangé et l'entité d'origine est conservée dans le dossier.
2. **Réparation effectuée** — l'agent marque le dossier terminé et peut ajouter un commentaire. L'article n'est pas encore en stock : il attend l'issue.
3. **Issue** — deux choix, tous deux tracés :
   - **Retour au CAME** (par défaut) : l'article revient à `en_stock`, le stock physique augmente de 1, et un mouvement `reintegration` est créé.
   - **Reprise directe par l'entité** : possible seulement si l'article venait d'une entité. Il repasse à `sorti` chez cette entité, l'état du dossier devient `restituee_entite`, et un mouvement `restitution` est créé. Le stock du CAME ne change pas.

::: note Pourquoi trois étapes et non une seule ?
Parce qu'entre « réparé » et « rendu à qui le détenait », il peut s'écouler du temps, et l'issue n'est pas toujours la même. Séparer l'envoi, la réparation et l'issue permet de savoir qu'un article est réparé mais pas encore rendu. C'est une exigence de traçabilité : chaque changement d'état a sa date et son auteur.
:::

## Le stock détenu par les entités (« Mon stock »)

Quand un demandeur se connecte, il voit ce que **son entité détient**, et non le stock du CAM. Deux mécanismes alimentent cette vue :

- **Consommables** (suivi par quantité) : on additionne les mouvements d'entité. Une sortie compte +1, un retour ou une perte compte −1. Le résultat donne la quantité détenue par type.
- **Articles individualisés** : on liste les articles au statut `sorti` dont `entite_actuelle` est l'entité du demandeur.

C'est une vue calculée, pas un stock stocké séparément. Elle évite les incohérences entre deux compteurs.

## Les alertes d'expiration

Un type d'article peut porter une **date d'expiration** et un **nombre de jours d'alerte** (30 par défaut). Depuis l'évolution « licences », chaque **exemplaire** (`Article`) peut aussi porter sa propre date : elle **surcharge** celle du type. Le serveur calcule pour chaque exemplaire :

- la **date effective** : date de l'exemplaire si elle existe, sinon date du type (`date_expiration_effective`) ;
- la **source** de cette date : `article`, `type`, ou aucune ;
- les **jours restants** avant expiration ;
- un **état** : `expire` (date passée), `bientot` (dans la fenêtre d'alerte), `ok`.

Le tableau de bord, la liste des types et la fiche des articles affichent des badges colorés. Le tableau de bord ajoute une carte « Licences suivies individuellement », limitée aux exemplaires qui ont leur **propre** date, pour repérer les renouvellements à faire. Cette fonctionnalité concerne surtout les licences, abonnements et consommables périssables.

::: note Pourquoi une date par exemplaire ?
Un type « Licence antivirus » peut expirer le 31 décembre pour tout le monde. Mais une licence achetée séparément, ou renouvelée à une autre date, doit pouvoir expirer plus tôt ou plus tard sans créer un nouveau type. La surcharge par exemplaire évite de dupliquer les types pour un simple décalage de date.
:::

::: attention Les dates sont saisies à la main
Aucune date d'expiration n'est inventée par le système. Si l'information est inconnue, le champ reste vide et l'état affiche « — ». C'est une règle de vérité des données du projet : on n'invente jamais une information.
:::

## Les invariants : douze règles à ne jamais casser

Un **invariant** est une règle qui doit rester vraie en toute circonstance. Si un jury vous demande « quelles sont les règles métier garanties par votre système ? », citez-en cinq ou six :

1. Le stock physique ne diminue **que** lors d'une sortie physique ou d'un envoi en réparation.
2. Une réception ne crédite que les quantités **réellement reçues**.
3. Une autorisation ne peut jamais dépasser le **stock disponible pour autorisation**.
4. Une quantité autorisée ne peut jamais dépasser la quantité **demandée**.
5. Toute réduction ou tout refus exige un **motif**.
6. Une ligne ne peut être décidée que par **l'autorité choisie** par le DSID.
7. Aucun article ne peut être sélectionné **deux fois** dans une même sortie.
8. Un article envoyé en réparation doit être **individualisé** et **en stock ou sorti** ; une reprise directe n'est possible que si son **entité d'origine** est connue.
9. Une remise en stock ou une restitution exige une réparation **terminée**.
10. Une clôture de reliquat exige un **motif**, un bon **partiellement sorti** et **toutes les preuves signées** des sorties déjà effectuées.
11. Chaque écriture de stock se fait dans **une transaction** : tout ou rien.
12. Aucun mouvement n'est **modifié ni supprimé** ; les corrections s'ajoutent.

## Ce qu'il faut retenir

::: def Les cinq idées du chapitre
1. Le stock a trois visages : **physique**, **réservé**, **disponible pour autorisation**.
2. Une ligne de demande porte quatre quantités : **demandée ≥ autorisée = validée ≥ livrée**.
3. Le circuit du bon a cinq étapes : **brouillon → soumission → choix de l'autorité → décision → sortie**, puis clôture éventuelle.
4. Le stock ne baisse qu'à la **sortie physique** (ou à l'envoi en réparation), jamais à l'autorisation.
5. Tout est **tracé** : auteur, date, motif, statut ; rien n'est supprimé.
:::
