# Fiches de révision

::: raw
<div class="chapter-intro"><p><strong>Objectif du chapitre.</strong> Dix fiches à relire la veille de l'oral, une par thème. Chacune tient sur une page ou deux et va à l'essentiel : ce qu'il faut savoir dire, et le chiffre ou le nom exact qui prouve que vous connaissez le projet. Ne les apprenez pas par cœur : utilisez-les comme check-list.</p></div>
:::

## Fiche 1 — L'architecture en une page

```text
Navigateur (React/Vite, port 3000)
    pages/*.jsx  →  api/index.js  →  api/client.js  →  fetch + CSRF
                              ↓  proxy /api
Django (port 8000)
    urls.py  →  views.py  →  serializers.py  →  services.py  →  models.py  →  PostgreSQL
                    ↑
             auth_api.py, middleware.py
```

| Couche | Son seul travail | Ne doit jamais |
|---|---|---|
| `pages/*.jsx` | Afficher, saisir, déclencher une action | Écrire une règle métier |
| `api/index.js` | Nommer les actions et construire les URL | Gérer le CSRF à la main |
| `api/client.js` | Envoyer la requête, gérer CSRF et erreurs | Connaître le métier |
| `views.py` | Lire la requête, filtrer par rôle, répondre | Calculer le stock |
| `serializers.py` | Valider les formats et traduire JSON | Décider du workflow |
| `services.py` | Appliquer les règles, les transactions, le stock | Parler HTTP |
| `models.py` | Décrire les tables et contraintes | Contenir un scénario |

::: def La phrase de l'architecture
« Le frontend ne décide rien, les vues ne calculent rien, les services ne parlent pas HTTP, et les modèles ne racontent pas d'histoire. »
:::

## Fiche 2 — Les 15 modèles

| Famille | Modèles | À retenir |
|---|---|---|
| Comptes (1) | `Utilisateur` | Rôle, entités, mot de passe temporaire |
| Référentiels (4) | `Categorie`, `Fournisseur`, `Entite`, `TypeArticle` | On les crée rarement, on les réutilise partout |
| Entrées (3) | `Entree`, `LigneEntree`, `Article` | Une entrée ne crédite le stock qu'à la réception |
| Sorties (5) | `BonSortie`, `LigneBSortie`, `Intervient`, `Sortie`, `LigneSortie` | La décision est ligne par ligne ; la sortie est physique |
| Suivi (2) | `Mouvement`, `Reparation` | L'historique ne se supprime pas |

Les relations à savoir dessiner :

```text
Entree 1 ── N LigneEntree 1 ── N Article
BonSortie 1 ── N LigneBSortie 1 ── N Intervient
                            1 ── N LigneSortie N ── 1 Sortie
Sortie N ── N Article
Mouvement N ── 1 Article   ou   N ── 1 TypeArticle
Reparation N ── 1 Article
Utilisateur N ── N Entite
```

| Chiffre | Valeur |
|---|---|
| Modèles | 15 |
| Migrations | 18 (`0001` à `0018`) |
| Rôles | 11 |
| Statuts de bon | 9 |
| États de ligne | 8 (dont 2 historiques) |
| Statuts d'article | 4 |
| Types de mouvement | 10 |

::: note Pourquoi garder des valeurs historiques ?
`agent_validation`, `en_attente_validation`, `autorisee`, `rejetee` ne sont plus produits par le circuit actuel. Ils restent lisibles pour les anciens bons et comptes. Les supprimer casserait l'historique ; les réutiliser créerait de l'ambiguïté.
:::

## Fiche 3 — Le circuit d'un bon de sortie

| Étape | Statut du bon | Qui agit | Action | Résultat |
|---|---|---|---|---|
| 1 | `brouillon` | Demandeur | Créer les lignes, puis soumettre | `en_attente_choix_autorite` |
| 2 | `en_attente_choix_autorite` | Agent DSID | Choisir **une** autorité (DG, DGA ou Directeur DSID) | `en_attente_autorisation` |
| 3 | `en_attente_autorisation` | L'autorité choisie | Autoriser ou refuser **chaque ligne** | Toutes traitées → `valide` ou `refuse` |
| 4 | `valide` | Agent CAME | Remettre physiquement | `sorti` ou `partiellement_sorti` |
| 5a | `partiellement_sorti` | Agent CAME | Livrer le reste | `sorti` |
| 5b | `partiellement_sorti` | Agent CAME | Clôturer le reliquat avec motif | `cloture` |

Cycle d'une ligne :

```text
demandee → validee  → partiellement_sortie → sortie
         ↘ refusee                    ↘ cloturee
```

| Règle | Conséquence |
|---|---|
| Une autorité déjà choisie ne change plus | Le circuit reste authentique |
| Seule l'autorité choisie décide | Ni l'admin ni le DSID ne peuvent décider à sa place |
| Quantité différente de la demande ⇒ motif obligatoire | Toute réduction ou refus est justifié |
| Toutes les lignes refusées ⇒ bon `refuse` | Pas de sortie possible |
| Bon `valide` ou `partiellement_sorti` seulement pour sortir | Pas de remise avant décision |
| Clôture uniquement depuis `partiellement_sorti` | Un bon jamais entamé ne se « clôture » pas |
| Clôture refusée sans preuve signée | Chaque sortie du bon doit avoir son justificatif déposé |

## Fiche 4 — Les trois stocks, avec un exemple

| Notion | Définition | Fonction |
|---|---|---|
| Stock physique | Ce qui est réellement au CAME | `stock_disponible()` |
| Stock réservé | Autorisé mais pas encore remis | `stock_reserve()` |
| Disponible pour autorisation | Physique − réservé | `stock_disponible_pour_autorisation()` |

Exemple complet, stock initial **10** :

| Événement | Physique | Réservé | Disponible |
|---|---|---|---|
| État initial | 10 | 0 | 10 |
| Autorisation de 6 | 10 | 6 | 4 |
| Remise de 2 (partielle) | 8 | 4 | 4 |
| Remise des 4 restants | 4 | 0 | 4 |
| Variante : clôture du reliquat 4 | 8 | 0 | 8 |

::: piege Les trois erreurs à ne pas dire
1. « L'autorisation diminue le stock » : faux, elle réserve.
2. « Le stock réservé est le stock physique moins les sorties » : incomplet, il faut retirer les livraisons partielles ligne par ligne.
3. « La clôture supprime la demande » : faux, elle abandonne le reliquat avec un motif et le laisse dans l'historique.
:::

## Fiche 5 — Qui peut quoi

| Rôle | Créer/soumettre | Choisir l'autorité | Autoriser | Réception | Sortie/clôture | Réparations | Comptes |
|---|---|---|---|---|---|---|---|
| `demandeur` | Oui, ses bons | — | — | — | — | — | — |
| `agent_direction` | Oui, son entité | — | — | — | — | — | — |
| `agent_dsid` | — | Oui | — | — | — | — | — |
| `dg` / `dga` / `directeur_dsid` | — | — | Oui, si choisi | — | — | — | — |
| `agent_came` | — | — | — | Oui | Oui | Oui | — |
| `agent_maintenance` | — | — | — | — | — | Oui | — |
| `auditeur` | — | — | — | — | — | — | — |
| `admin` | Oui | **Non** | **Non** | Oui | Oui | Oui | Oui |

L'auditeur consulte les données que son périmètre autorise, sans aucune action d'écriture.

::: note Deux colonnes volontairement fermées à l'admin
`choisir_autorite` et `autoriser_ligne` comparent directement le rôle, sans le contournement administrateur utilisé ailleurs. Un admin ne peut donc pas se substituer au DSID ni à l'autorité. C'est une décision de contrôle interne, pas un oubli.
:::

## Fiche 6 — La sécurité en huit points

| Point | Mécanisme | Où |
|---|---|---|
| 1. Session | Cookie de session Django, `IsAuthenticated` | `settings.py`, vues DRF |
| 2. CSRF | Jeton exigé sur les écritures, envoyé par `client.js` | `client.js`, Django |
| 3. Rôles | `_exiger_roles`, `_verifier_role`, rôle exact pour le circuit | `views.py`, `services.py` |
| 4. Isolation | Querysets filtrés par entité ; `404` hors périmètre | `views.py` |
| 5. Comptes | Création API uniquement, mot de passe temporaire 24 h | `serializers.py`, `auth_api.py` |
| 6. Premier login | Middleware bloque tout sauf `me`, `logout`, changement | `middleware.py` |
| 7. Admin | Création de compte et mot de passe fermés | `admin.py` |
| 8. Secrets | `.env` hors Git, `SECRET_KEY` obligatoire en production | `settings.py`, `.gitignore` |

Limites connues à citer honnêtement : pas de limitation des tentatives de connexion, pas de 2FA, pas de vérification du contenu réel des fichiers.

## Fiche 7 — Les 104 tests

| Fichier | Nombre | Ce qu'il couvre |
|---|---|---|
| `tests.py` | 83 | Entrées, stock, workflow, permissions, sorties partielles, clôture avec preuve, expirations, réparations, exports |
| `test_auth.py` | 14 | Connexion, mot de passe temporaire, changement, comptes |
| `test_parcours.py` | 7 | Parcours complet de A à Z, isolation entre directions |
| **Total** | **104** | |

```bash
cd backend
python manage.py test --settings=config.settings_test --keepdb --noinput
```

| Option | Rôle |
|---|---|
| `--settings=config.settings_test` | Base `paositra_test`, e-mails en mémoire, hachage rapide |
| `--keepdb` | Réutilise la base de test |
| `--noinput` | Aucune question interactive |

Trois réflexes : un test qui échoue signale une règle cassée ; un test qui passe ne prouve pas l'interface ; un parcours manuel complète toujours la suite automatique.

## Fiche 8 — Les commandes utiles

| Besoin | Commande | Dossier |
|---|---|---|
| Activer Python isolé | `source venv/Scripts/activate` | `backend/` |
| Appliquer les migrations | `python manage.py migrate` | `backend/` |
| Vérifier la configuration | `python manage.py check` | `backend/` |
| Voir les migrations | `python manage.py showmigrations` | `backend/` |
| Lancer le backend | `python manage.py runserver` | `backend/` |
| Lancer les tests | `python manage.py test --settings=config.settings_test --keepdb --noinput` | `backend/` |
| Console Django | `python manage.py shell` | `backend/` |
| Lancer le frontend | `npm run dev` | `frontend/` |
| Construire le frontend | `npm run build` | `frontend/` |
| Reconstruire ce guide | `backend/venv/Scripts/python.exe docs/guide_src/build_guide.py` | racine |

## Fiche 9 — Le pitch de deux minutes

::: def À dire, avec vos mots
« PAOSITRA SMART ASSET est une application web de gestion du matériel informatique de Paositra. Le backend est en Django et PostgreSQL, le frontend en React. Le cœur du projet est le circuit du bon de sortie : un demandeur crée un bon pour son entité, l'agent DSID choisit une autorité, cette autorité décide ligne par ligne, puis le CAME remet physiquement le matériel et dépose la preuve. Le point clé est la séparation entre réserver et sortir : l'autorisation réserve la quantité, seule la remise diminue le stock physique. Les règles sont centralisées dans `services.py`, avec transactions et verrous, pour qu'elles s'appliquent aussi bien à l'API qu'à l'admin. Les droits sont contrôlés côté serveur : rôles, entités, et `404` hors périmètre. Les comptes sont créés uniquement par l'API, avec un mot de passe temporaire à changer. Enfin, 104 tests couvrent le métier, l'authentification, l'isolation et un parcours complet de la création du compte à la preuve signée. »
:::

Ordre de démonstration conseillé :

1. Connexion avec un compte créé par l'admin, changement de mot de passe imposé.
2. Référentiels : une catégorie, un type d'article, une entité.
3. Entrée : création, réception CAME, stock crédité.
4. Bon : soumission, choix DSID, autorisation ligne par ligne.
5. Sortie : remise partielle, stock et mouvements mis à jour.
6. Preuve : dépôt, consultation par le demandeur.
7. Isolation : connexion d'un demandeur d'une autre direction, données invisibles.

## Fiche 10 — Plan B et pièges

Si vous ne savez pas répondre :

1. Dites-le simplement : « Je ne l'ai pas vérifié, voici comment je le vérifierais. »
2. Proposez la méthode : chercher la fonction avec `Ctrl + Maj + F`, lire le service, lancer le test correspondant.
3. Distinguez ce qui est **implémenté**, ce qui est **historique** et ce qui est **prévu**.

| Piège | Réponse correcte |
|---|---|
| « Admin peut tout » | Non : pas le choix d'autorité ni la décision d'autorité |
| « Réserver = sortir » | Non : réserver ne diminue pas le physique |
| « Une entrée crédite le stock » | Seule la réception confirmée le fait |
| « Le frontend protège » | Non : la sécurité est côté serveur, le frontend cache seulement |
| « Supprimer un mouvement pour corriger » | Non : on trace une opération de correction |
| « C'est fini » | Non : trois évolutions métier restent à valider et implémenter |

::: astuce La dernière phrase qui sauve
« Le projet est fonctionnel et testé sur son périmètre ; je connais ses limites et je sais ce que je ferais ensuite. » Une réponse honnête et structurée vaut mieux qu'une affirmation fausse.
:::
