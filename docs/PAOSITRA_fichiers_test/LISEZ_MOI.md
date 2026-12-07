# Fichiers de test — PAOSITRA SMART ASSET

Tous les fichiers de ce dossier sont des données fictives destinées aux tests locaux.
Ne les utilisez pas comme justificatifs administratifs réels.

## Justificatifs

- `01_justificatif_PDF_valide.pdf` : vrai PDF généré par ReportLab. Il possède une structure PDF et la signature `%PDF`.
- `02_faux_PDF_a_refuser.pdf` : fichier texte renommé en `.pdf`. Il ne possède pas la signature PDF ; l'application doit le refuser.
- `03_justificatif_JPEG_valide.jpg` : vraie image JPEG.
- `04_justificatif_PNG_valide.png` : vraie image PNG.

## CSV

Les trois CSV sont des exemples pédagogiques construits autour des champs métier visibles dans le projet :
`categorie`, `nom_type_article`, `marque`, `caracteristique`, `gestion_individuelle`, `quantite`, `ref_article`, `num_serie`.

- `05_import_CSV_exemple_valide.csv` : exemple cohérent avec deux articles individualisés ayant chacun une référence, et une ligne de stock géré en quantité.
- `06_import_CSV_exemple_invalide.csv` : contient un nom de type manquant et des quantités non valides.
- `07_import_CSV_reference_dupliquee.csv` : réutilise la même référence pour deux articles individualisés.

**Attention importante :** je n'ai pas pu inspecter le code actuel de l'importeur CSV de ta version locale ni son modèle de téléchargement. Les en-têtes et le séparateur exacts peuvent donc différer. Avant de tester l'import, compare la première ligne du CSV avec le modèle CSV téléchargeable dans ton application. Si les colonnes ne correspondent pas exactement, ne force pas l'import : envoie-moi le modèle CSV de l'application ou le fichier `backend/inventaire/test_import_csv.py` et je te préparerai des CSV conformes au parseur réel.

## Comment tester

1. Teste d'abord le PDF valide : il doit être accepté.
2. Teste ensuite le faux PDF : il doit être refusé même si son extension est `.pdf`.
3. Teste les fichiers JPEG et PNG : ils doivent être acceptés si le formulaire concerné autorise ces formats.
4. Pour les CSV, utilise d'abord le modèle exact de l'application. Les fichiers de ce pack servent à illustrer les cas valides et invalides, pas à garantir la compatibilité avec un parseur que je n'ai pas pu inspecter.
