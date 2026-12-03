PAOSITRA SMART ASSET — PATCH « SORTIE PHYSIQUE AU CAME »

Contenu :
- Sélection explicite des articles individualisés par référence.
- Saisie de la quantité réelle pour les articles suivis par quantité.
- Livraisons partielles et répétées sur un même bon de demande.
- Calcul du reliquat encore réservé.
- Clôture du reliquat avec motif, identité et date de clôture.
- Génération du bon de sortie physique PDF avec deux emplacements de signature.
- Téléversement du scan signé après impression/signature.
- Accès au PDF et au scan signé depuis la page Mouvements.
- Tests de régression adaptés et migration 0014.

APPLICATION :
1. Faire une copie de sauvegarde du projet avant remplacement.
2. Extraire ce ZIP à la racine du projet PAOSITRA_SMART_ASSET_CORRIGE_LOT1 en conservant les chemins.
3. Dans le terminal, aller dans backend et activer le venv.
4. Exécuter : python manage.py makemigrations --check --dry-run
   Le résultat attendu est : No changes detected.
5. Exécuter : python manage.py migrate
6. Exécuter : python manage.py test inventaire
7. Lancer backend et frontend puis tester le parcours avec un compte agent_came.

IMPORTANT :
- Ne pas supprimer les migrations précédentes.
- La migration 0014 transforme les relations Sortie/BonSortie et LigneSortie/LigneBSortie pour permettre plusieurs livraisons physiques sur une même demande.
- Le PDF généré est le document à imprimer. Après signatures manuscrites, le scan/photo doit être téléversé depuis la page Mouvements.
- Le code a été vérifié syntaxiquement dans l'environnement de préparation. Les tests Django complets et le build Vite n'ont pas pu être exécutés ici : Django n'est pas installé dans cet environnement et le binaire Rollup Linux requis par l'archive n'est pas présent. Il faut donc exécuter les commandes de validation ci-dessus dans le venv et l'environnement Windows du projet avant tout commit.
