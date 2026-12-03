# Kit de démonstration — PAOSITRA SMART ASSET

Soutenance du 2 décembre 2026 — parcours : entrée, import CSV, bon de sortie, réparation.

Ce dossier contient les fichiers à utiliser pendant la démonstration et le déroulé pas-à-pas. Les mots de passe ne figurent pas ici.

## 1. Contenu du dossier

| Fichier | Usage |
|---|---|
| `01_import_500_ordinateurs.csv` | Import de 500 ordinateurs (premier passage) |
| `02_import_500_ordinateurs_varianteB.csv` | Même import avec d'autres références (deuxième passage) |
| `03_import_12_lignes_mixte.csv` | Import rapide : 2 imprimantes + 10 cartouches |
| `03_import_12_lignes_mixte_varianteB.csv` | Import rapide, deuxième passage (IMP-DEMO-03 et 04) |
| `04_import_avec_erreurs.csv` | Rapport d'erreurs : 8 erreurs, import bloqué |
| `05_preuve_livraison_demo.pdf` | Preuve à téléverser sur la sortie |
| `05_preuve_livraison_varianteB.pdf` | Preuve pour le second bon (BS-DEMO-002) |
| `06_justificatif_bon_demo.pdf` | Demande de sortie à joindre au bon (réutilisable) |
| `07_facture_entree_demo.pdf` | Facture à joindre à l'entrée manuelle (réutilisable) |
| `GUIDE_DEMO_SOUTENANCE.docx` | Ce guide, version imprimable |

## 2. Avant de commencer

1. Serveur : `cd backend`, puis `venv\Scripts\activate`, puis `python manage.py runserver`.
2. Interface : `cd frontend`, puis `npm run dev`, puis ouvrir http://localhost:5173.
3. Vérifier l'état de départ sur le tableau de bord : **Ordinateur portable HP = 9**, **Imprimante HP LaserJet = 3**, **Cartouche toner HP = 20**. Si un chiffre diffère d'un ou deux, les écarts attendus plus bas restent valables.
4. Les courriels partent réellement (SMTP configuré) : chaque décision envoie un message aux comptes concernés. Le dire au jury, c'est un point fort.
5. Ne pas ouvrir le fichier `.env` devant le jury.

### Comptes de démonstration

| Nom à saisir | Rôle | Sert à |
|---|---|---|
| Mia Luna | Demandeur | Créer et soumettre le bon |
| Jakot DSID | Agent DSID | Créer l'entrée, instruire le bon, importer un CSV |
| Mami DDSID | Directeur DSID | Supervision (facultatif) |
| Copaha DG | Directeur Général | Autoriser le bon |
| Xadih CAME | Agent CAME | Réceptionner, importer, remettre, téléverser la preuve, clôturer |
| Jareyi Main | Agent maintenance | Réparation (facultatif) |
| Rakoto admin | Administrateur | Secours |

La connexion se fait avec le **nom complet** et le mot de passe (pas de nom d'utilisateur technique).

### Références : première passe → seconde passe

- Bon de sortie : `BS-DEMO-001` → `BS-DEMO-002`
- Entrée manuelle : `ENT-DEMO-0001` → `ENT-DEMO-0002` (même facture 07)
- Import 12 lignes : fichier 03 → 03 varianteB ; entrée `IMP-DEMO-0001` → `IMP-DEMO-0003`
- Import 500 lignes : fichier 01 → 02 ; entrée `IMP-DEMO-0002` → `IMP-DEMO-0004`
- Import en erreurs : fichier 04 identique aux deux passes (aucune écriture)

## 3. Déroulé conseillé

| Ordre | Parcours | Durée | Intérêt à montrer |
|---|---|---|---|
| 1 | Entrée manuelle + réception | 4 min | Circuit classique DSID → CAME |
| 2 | Import CSV rapide (12 lignes) | 3 min | Import simple, regroupement par type |
| 3 | Import de 500 ordinateurs | 6 min | La demande du cahier des charges |
| 4 | Import avec erreurs | 2 min | Contrôle ligne par ligne, refus en bloc |
| 5 | Bon de sortie complet | 9 min | Décision, autorité, remise, preuve, clôture |
| 6 | Réparation (facultatif) | 4 min | Retour d'un article réparé |

Version courte (10 minutes) : parcours 3, 4 et 5 seulement.

## 4. Parcours A — Entrée manuelle et réception

1. **Jakot DSID** → Entrées → créer une entrée : référence `ENT-DEMO-0001` (ou `ENT-DEMO-0002` à la seconde passe), date du jour, origine **Achat**, fournisseur **TECHNO DISTRIBUTION DEMO**, document joint `07_facture_entree_demo.pdf`.
2. Ajouter une ligne : **Cartouche toner HP**, quantité **10**. L'entrée reste **en attente**.
3. **Xadih CAME** → Entrées → ouvrir `ENT-DEMO-0001` → saisir la quantité reçue **10** → confirmer.

Attendu : cartouches **20 → 30**, mouvement d'entrée créé, entrée réceptionnée, courriel envoyé.

## 5. Parcours B — Import rapide de 12 lignes (CAME)

1. **Xadih CAME** → Entrées → bouton **« Importer un CSV »**.
2. Renseigner : référence `IMP-DEMO-0001` (ou `IMP-DEMO-0003` à la seconde passe), date du jour, origine **Achat**, fournisseur **TECHNO DISTRIBUTION DEMO**, fichier `03_import_12_lignes_mixte.csv` (seconde passe : `03_import_12_lignes_mixte_varianteB.csv`).
3. Cliquer sur **« Vérifier le fichier »** : le rapport annonce 12 lignes et 2 types (Imprimante HP LaserJet : 2 ; Cartouche toner HP : 10), sans erreur. Rien n'est encore écrit.
4. Cliquer sur **« Importer »**.

Attendu : imprimantes **3 → 5** (articles `IMP-DEMO-01` et `IMP-DEMO-02`), cartouches +10. Les dix lignes de cartouches sont regroupées en une seule ligne d'entrée de quantité 10 : c'est le regroupement par type.

## 6. Parcours C — Import de 500 ordinateurs

1. **Jakot DSID** → Entrées → **« Importer un CSV »** : référence `IMP-DEMO-0002`, origine **Achat**, fournisseur **TECHNO DISTRIBUTION DEMO**, fichier `01_import_500_ordinateurs.csv` → **Vérifier** puis **Importer**.
2. L'entrée est créée **en attente** et le fichier CSV est joint au dossier. Expliquer au jury : le DSID enregistre, le CAME réceptionne.
3. **Xadih CAME** → Entrées → ouvrir `IMP-DEMO-0002` → bouton **« Pré-remplir la réception depuis le fichier importé »** : la ligne « Ordinateur portable HP — 500 » est pré-remplie sans ressaisie.
4. Confirmer la réception.

Attendu : ordinateurs **9 → 509**, 500 articles `PC-DEMO-0001` à `PC-DEMO-0500`, 500 mouvements d'entrée (quelques secondes).

Si ce parcours a déjà été joué avant la soutenance, prendre `02_import_500_ordinateurs_varianteB.csv` (références `DEMO2`) et la référence d'entrée `IMP-DEMO-0004`.

Pourquoi deux fichiers de 500 lignes : les références d'articles sont uniques en base. Le premier fichier sert aux répétitions de la veille, la variante B à la démonstration du jour, sans avoir à vider la base entre les deux essais.

## 7. Parcours D — Import avec erreurs

1. **Xadih CAME** → Entrées → **« Importer un CSV »** → fichier `04_import_avec_erreurs.csv` → **« Vérifier le fichier »**.
2. Le rapport affiche **8 erreurs**, chacune avec son numéro de ligne, la colonne et le message :

| Ligne | Problème |
|---|---|
| 2 | Type d'article inconnu : « Ordinateur quantique » |
| 3 | Référence et code QR absents sur un matériel individualisé |
| 4 | Quantité 2 sur un matériel géré individuellement (quantité 1 attendue) |
| 6 | Référence `PC-DUP-01` déjà présente ligne 5 |
| 7 | Code QR `QR-DUP-01` déjà présent ligne 5 |
| 8 | Référence fournie sur un consommable (quantité seule attendue) |
| 9 | Quantité nulle |
| 10 | Référence `ENT-2026-001-10-001` déjà en stock |

3. L'import est **refusé en bloc** : aucune ligne n'est écrite. C'est la garantie « tout ou rien ».

## 8. Parcours E — Bon de sortie complet

1. **Mia Luna** (demandeur) → Bons de sortie → **« + Nouveau bon de sortie »** : référence `BS-DEMO-001` (ou `BS-DEMO-002` à la seconde passe), justificatif `06_justificatif_bon_demo.pdf`, deux lignes : **Ordinateur portable HP × 2** et **Cartouche toner HP × 8** → **Enregistrer en brouillon** → **Soumettre**.
2. **Jakot DSID** → instruire le bon : ordinateur **2 → 1** avec motif « Un seul poste à équiper » ; cartouches **8 → 5** avec motif « Réapprovisionnement en cours » → enregistrer les décisions → **Choisir l'autorité** → **Copaha DG**.
3. **Copaha DG** → valider les deux lignes.
4. **Xadih CAME** → remise réelle : cocher **1 ordinateur** (par exemple `PC-DEMO-0001`), saisir **3 cartouches**, date réelle → **« Confirmer la remise réelle »** → téléverser `05_preuve_livraison_demo.pdf` (ou `05_preuve_livraison_varianteB.pdf` pour le second bon) sur la sortie créée.
5. **« Clôturer le reliquat »** des 2 cartouches avec le motif « Reliquat non réclamé ».

Attendu : bon **clôturé** ; ordinateurs **509 → 508** ; cartouches **40 → 37** (si les parcours A et B ont été faits) ; mouvements de sortie et de clôture ; preuve consultable ; courriels réels envoyés à chaque étape.

## 9. Parcours F — Réparation (facultatif)

1. **Jareyi Main** → Maintenance → choisir l'ordinateur remis (article sorti chez Tsarlalana) → envoyer en réparation, motif « Carte mère défectueuse », prestataire **TECHNO DISTRIBUTION DEMO**. Nouveauté : **Mia Luna** (demandeur) peut aussi envoyer elle-même en réparation un article détenu par son entité depuis son menu Maintenance ; la clôture et le choix du retour restent à la maintenance.
2. Clôturer la réparation (date de retour, commentaire).
3. **Restituer à l'entité** : l'article retourne chez Tsarlalana, un mouvement de restitution est créé. L'alternative **remise en stock** réintègre l'article au CAME et prévient par courriel les demandeurs de l'entité. Dans les deux cas, une **raison du choix** est demandée, puis un **justificatif PDF** (article, dates d'envoi et de retour, intervention, décision, raison) est généré automatiquement et consultable dans la colonne « Justificatif de sortie ».

## 10. États du stock attendus

| Étape | Ordinateurs | Imprimantes | Cartouches |
|---|---|---|---|
| Départ | 9 | 3 | 20 |
| Après A | 9 | 3 | 30 |
| Après B | 9 | 5 | 40 |
| Après C | 509 | 5 | 40 |
| Après E | 508 | 5 | 37 |

Si la démonstration est répétée après un premier essai, les stocks de départ incluent déjà les quantités du premier passage : raisonner en écarts (+10, +2, +500, -1, -3), pas en valeurs absolues.

## 11. Si un imprévu arrive

- **Références déjà utilisées** : prendre la variante B (`02_...`).
- **CSV modifié dans Excel** : réenregistrer en « CSV UTF-8 », sinon les accents provoquent un refus de lecture.
- **Messagerie lente ou coupée** : l'opération métier est validée quand même (tolérance SMTP), les courriels sont seulement journalisés.
- **Bouton d'import absent** : le compte connecté n'est pas DSID, CAME ou administrateur.
- **Preuve non consultable** : vérifier que `npm run dev` tourne, car c'est Vite qui relaie les fichiers média en développement.
- **Deux entités nommées « Analakely »** (agence et direction) : choisir celle qui correspond au cas montré.

## 12. Checklist express

- [ ] Serveur Django et Vite démarrés
- [ ] Stock de départ relevé
- [ ] Connexion demandeur, bon créé et soumis
- [ ] DSID : décisions avec motifs, choix du DG
- [ ] DG : autorisation
- [ ] CAME : remise, preuve, clôture du reliquat
- [ ] Import 12 lignes vérifié puis importé
- [ ] Import 500 lignes : DSID en attente, CAME pré-remplit et confirme
- [ ] Import en erreur refusé en bloc
- [ ] Mouvements et tableau de bord montrés au jury
