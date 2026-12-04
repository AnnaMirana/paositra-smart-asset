"""
Tests de l'import CSV des entrées.
DONNÉES DE TEST — FICTIVES.

Lancer avec : python manage.py test inventaire --settings=config.settings_test
"""
import shutil
import tempfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from . import services
from .models import Article, Categorie, Entree, LigneEntree, Mouvement, TypeArticle
from .tests import BaseTest

MEDIA_TESTS = tempfile.mkdtemp(prefix='paositra_import_')


@override_settings(MEDIA_ROOT=MEDIA_TESTS)
class ImportCSVTests(BaseTest):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TESTS, ignore_errors=True)

    # --- fabriques ---

    def _fichier(self, contenu, nom='import.csv'):
        return SimpleUploadedFile(nom, contenu.encode('utf-8'), content_type='text/csv')

    def _csv(self, lignes):
        entete = 'type_article;ref_article;qr_code;num_serie;quantite'
        return entete + '\n' + '\n'.join(lignes) + '\n'

    def _post(self, user, fichier, verifier=False, **extra):
        client = APIClient()
        client.force_authenticate(user)
        donnees = {
            'ref_entree': 'IMP-001',
            'date_entree': date.today().isoformat(),
            'origine': 'achat',
            'fournisseur': self.fournisseur.id,
            'fichier': fichier,
        }
        donnees.update(extra)
        chemin = '/api/entrees/importer-csv/' + ('?verifier=1' if verifier else '')
        return client.post(chemin, donnees, format='multipart')

    def _csv_ordinateurs(self, nombre):
        return self._csv([
            f'Ordinateur portable;PC-{index:04d};;SN-{index:04d};1'
            for index in range(1, nombre + 1)
        ])

    # --- import complet par le CAME ---

    def test_import_500_exemplaires_receptionnes(self):
        reponse = self._post(self.came, self._fichier(self._csv_ordinateurs(500)))
        self.assertEqual(reponse.status_code, 201, reponse.data)

        entree = Entree.objects.get(ref_entree='IMP-001')
        self.assertEqual(entree.statut, 'receptionnee')
        self.assertEqual(entree.reception_confirmee_par, self.came)
        self.assertTrue(entree.document_fichier)

        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 500)
        self.assertEqual(Article.objects.filter(type_article=self.type_ordi).count(), 500)
        self.assertEqual(
            Mouvement.objects.filter(type_mouvement='entree', article__isnull=False).count(), 500
        )
        self.assertTrue(Article.objects.filter(
            ref_article='PC-0001', qr_code='PC-0001', num_serie='SN-0001'
        ).exists())

        self.assertTrue(reponse.data['rapport']['valide'])
        self.assertEqual(reponse.data['rapport']['lignes'], 500)
        self.assertTrue(reponse.data['rapport']['receptionnee'])

    # --- import par le DSID : entrée en attente, fichier joint ---

    def test_import_dsid_laisse_en_attente_puis_came_confirme(self):
        fichier = self._fichier(self._csv([
            'Ordinateur portable;PC-0101;;SN-0101;1',
            'Ordinateur portable;PC-0102;;SN-0102;1',
        ]))
        reponse = self._post(self.dsid, fichier)
        self.assertEqual(reponse.status_code, 201, reponse.data)

        entree = Entree.objects.get(ref_entree='IMP-001')
        self.assertEqual(entree.statut, 'en_attente_reception')
        self.assertTrue(entree.document_fichier.name.endswith('.csv'))
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 0)
        self.assertEqual(Article.objects.count(), 0)

        ligne = entree.lignes.get()
        client = APIClient()
        client.force_authenticate(self.came)
        confirmation = client.post(
            f'/api/entrees/{entree.id}/confirmer_reception/',
            {
                'receptions': [{
                    'ligne': ligne.id,
                    'quantite_recue': 2,
                    'articles': [
                        {'ref_article': 'PC-0101', 'num_serie': 'SN-0101'},
                        {'ref_article': 'PC-0102', 'num_serie': 'SN-0102'},
                    ],
                }],
            },
            format='json',
        )
        self.assertEqual(confirmation.status_code, 200, confirmation.data)
        entree.refresh_from_db()
        self.type_ordi.refresh_from_db()
        self.assertEqual(entree.statut, 'receptionnee')
        self.assertEqual(self.type_ordi.quantite_stock, 2)

    # --- vérification sans écriture ---

    def test_verifier_ne_cree_rien(self):
        reponse = self._post(self.came, self._fichier(self._csv_ordinateurs(3)), verifier=True)
        self.assertEqual(reponse.status_code, 200, reponse.data)
        self.assertTrue(reponse.data['rapport']['valide'])
        self.assertEqual(Entree.objects.count(), 0)
        self.assertEqual(Article.objects.count(), 0)

    def test_verifier_signale_les_erreurs_sans_ecrire(self):
        reponse = self._post(
            self.came,
            self._fichier(self._csv(['Type fantôme;X1;;;1'])),
            verifier=True,
        )
        self.assertEqual(reponse.status_code, 400)
        self.assertFalse(reponse.data['rapport']['valide'])
        self.assertEqual(reponse.data['rapport']['erreurs'][0]['ligne'], 2)
        self.assertEqual(Entree.objects.count(), 0)

    # --- contrôles ligne par ligne ---

    def test_doublon_reference_dans_le_fichier(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Ordinateur portable;PC-0201;;;1',
            'Ordinateur portable;PC-0201;;;1',
        ])))
        self.assertEqual(reponse.status_code, 400)
        erreur = reponse.data['rapport']['erreurs'][0]
        self.assertEqual(erreur['ligne'], 3)
        self.assertIn('déjà présente ligne 2', erreur['message'])
        self.assertEqual(Entree.objects.count(), 0)

    def test_qr_fourni_dans_csv_est_ignore_et_genere_depuis_la_reference(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Ordinateur portable;PC-0301;QR-MANUEL;SN-0301;1',
            'Ordinateur portable;PC-0302;QR-MANUEL;SN-0302;1',
        ])))
        self.assertEqual(reponse.status_code, 201, reponse.data)
        self.assertEqual(
            list(Article.objects.filter(ref_article__startswith='PC-03')
                 .order_by('ref_article').values_list('ref_article', 'qr_code')),
            [('PC-0301', 'PC-0301'), ('PC-0302', 'PC-0302')],
        )

    def test_reference_deja_presente_en_stock(self):
        self._entrer(self.type_ordi, 1)
        Article.objects.filter(type_article=self.type_ordi).update(ref_article='PC-EXISTANT')

        reponse = self._post(self.came, self._fichier(self._csv([
            'Ordinateur portable;PC-EXISTANT;;;1',
        ])))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('existe déjà dans le stock', reponse.data['rapport']['erreurs'][0]['message'])
        self.assertEqual(Entree.objects.count(), 1)  # seule l'entrée du fixture

    def test_type_inconnu(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Imprimante laser;IMP-01;;;1',
        ])))
        self.assertEqual(reponse.status_code, 400)
        erreur = reponse.data['rapport']['erreurs'][0]
        self.assertEqual(erreur['colonne'], 'type_article')
        self.assertIn('inconnu', erreur['message'])

    def test_type_ambigu_exige_la_categorie(self):
        autre = TypeArticle.objects.create(
            nom_type_article='Ordinateur portable',
            categorie=Categorie.objects.create(nom_categorie='Bureautique'),
            gestion_individuelle=True,
        )
        reponse = self._post(self.came, self._fichier(self._csv([
            'Ordinateur portable;PC-0401;;;1',
        ])))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('(catégorie)', reponse.data['rapport']['erreurs'][0]['message'])

        reponse = self._post(
            self.came,
            self._fichier(self._csv(['Ordinateur portable (Informatique);PC-0402;;;1'])),
            ref_entree='IMP-002',
        )
        self.assertEqual(reponse.status_code, 201, reponse.data)
        self.assertEqual(Article.objects.get(ref_article='PC-0402').type_article, self.type_ordi)

    def test_reference_obligatoire_meme_si_qr_fourni(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Ordinateur portable;;;SN-0501;1',
        ])))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('référence unique', reponse.data['rapport']['erreurs'][0]['message'])

    def test_quantite_sur_type_individuel_refusee(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Ordinateur portable;PC-0601;;;5',
        ])))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('une ligne par exemplaire', reponse.data['rapport']['erreurs'][0]['message'])

    # --- consommables ---

    def test_import_consommable_par_quantite(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Cartouche encre;;;;10',
        ])))
        self.assertEqual(reponse.status_code, 201, reponse.data)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 10)
        self.assertEqual(Article.objects.count(), 0)
        mouvement = Mouvement.objects.get(type_mouvement='entree')
        self.assertEqual(mouvement.quantite, 10)
        self.assertIsNone(mouvement.article)

    def test_identite_interdite_sur_consommable(self):
        reponse = self._post(self.came, self._fichier(self._csv([
            'Cartouche encre;REF-01;;;2',
        ])))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("n'est pas géré individuellement", reponse.data['rapport']['erreurs'][0]['message'])

    # --- fichiers et droits ---

    def test_fichier_vide(self):
        reponse = self._post(self.came, self._fichier(''))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('vide', reponse.data['erreur'])

    def test_entete_sans_type_article(self):
        reponse = self._post(self.came, self._fichier('ref_article;quantite\nPC-1;1\n'))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('type_article', reponse.data['erreur'])

    def test_colonne_inconnue(self):
        reponse = self._post(self.came, self._fichier(
            'type_article;ref_article;couleur\nOrdinateur portable;PC-0701;noir\n'
        ))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('couleur', reponse.data['erreur'])

    def test_fichier_non_csv_refuse(self):
        reponse = self._post(self.came, self._fichier('x', nom='import.xlsx'))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('CSV', str(reponse.data))

    def test_achat_sans_fournisseur_refuse(self):
        reponse = self._post(
            self.came, self._fichier(self._csv_ordinateurs(1)),
            fournisseur='',
        )
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('fournisseur', reponse.data)

    def test_role_demandeur_refuse(self):
        reponse = self._post(self.demandeur, self._fichier(self._csv_ordinateurs(1)))
        self.assertEqual(reponse.status_code, 403)

    def test_reference_entree_deja_utilisee(self):
        self._entree(ref='IMP-001')
        reponse = self._post(self.came, self._fichier(self._csv_ordinateurs(1)))
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('ref_entree', reponse.data)

    def test_admin_peut_importer_et_receptionne(self):
        reponse = self._post(self.root, self._fichier(self._csv_ordinateurs(2)))
        self.assertEqual(reponse.status_code, 201, reponse.data)
        entree = Entree.objects.get(ref_entree='IMP-001')
        self.assertEqual(entree.statut, 'receptionnee')
