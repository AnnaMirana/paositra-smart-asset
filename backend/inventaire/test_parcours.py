"""
Parcours complets et isolation des données PAOSITRA SMART ASSET.

Ce module complète inventaire.tests :
- un parcours réel depuis la création du compte par l'administrateur
  (mot de passe temporaire envoyé par e-mail, changement obligatoire)
  jusqu'à la sortie physique et au dépôt de la preuve signée ;
- l'isolation des données entre deux directions.

Lancer avec :
python manage.py test inventaire.test_parcours --settings=config.settings_test --keepdb
"""

import re
from datetime import date

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from . import services
from .models import Entite, Utilisateur
from .tests import BaseTest


def _liste(reponse):
    data = reponse.data
    if isinstance(data, dict) and 'results' in data:
        return data['results']
    return data


def _client(user):
    client = APIClient()
    client.force_login(user)
    return client


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='no-reply@test.mg',
)
class ParcoursCompletTests(BaseTest):
    """Un compte créé par l'admin doit pouvoir aller jusqu'à la preuve signée."""

    def setUp(self):
        super().setUp()
        mail.outbox = []

        self.admin = _client(self.root)
        self.dsid_client = _client(self.dsid)
        self.came_client = _client(self.came)
        self.autorite_client = _client(self.autorite)

    def _creer_demandeur(self):
        reponse = self.admin.post(
            '/api/utilisateurs/',
            {
                'email': 'parcours.demandeur@test.mg',
                'first_name': 'Parcours',
                'last_name': 'Demandeur',
                'role': 'demandeur',
                'entites': [self.entite.id],
            },
            format='json',
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)

        self.assertEqual(len(mail.outbox), 1)
        corps = mail.outbox[0].body
        mot_de_passe = re.search(
            r'Mot de passe temporaire : (\S+)',
            corps,
        )
        self.assertIsNotNone(
            mot_de_passe,
            "L'e-mail doit contenir le mot de passe temporaire.",
        )
        return mot_de_passe.group(1)

    def _entree_via_api(self):
        reponse = self.dsid_client.post(
            '/api/entrees/',
            {
                'date_entree': date.today().isoformat(),
                'ref_entree': 'E-PARCOURS',
                'origine': 'achat',
                'fournisseur': self.fournisseur.id,
            },
            format='json',
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)
        entree_id = reponse.data['id']

        lignes = {}
        for type_article, quantite in (
            (self.type_ordi, 2),
            (self.type_encre, 10),
        ):
            ligne = self.dsid_client.post(
                f'/api/entrees/{entree_id}/ajouter_ligne/',
                {
                    'type_article': type_article.id,
                    'quantite': quantite,
                },
                format='json',
            )
            self.assertEqual(ligne.status_code, 201, ligne.content)
            lignes[type_article.id] = ligne.data['ligne_id']

        document = SimpleUploadedFile(
            'entree.pdf',
            b'%PDF-1.4 entree de test',
            content_type='application/pdf',
        )
        depot = self.came_client.post(
            f'/api/entrees/{entree_id}/televerser-document/',
            {'document_fichier': document},
            format='multipart',
        )
        self.assertEqual(depot.status_code, 200, depot.content)

        reception = self.came_client.post(
            f'/api/entrees/{entree_id}/confirmer_reception/',
            {
                'receptions': [
                    {
                        'ligne': lignes[self.type_ordi.id],
                        'quantite_recue': 2,
                        'articles': [
                            {'ref_article': 'ORD-PARCOURS-1', 'num_serie': 'SN-P1'},
                            {'ref_article': 'ORD-PARCOURS-2'},
                        ],
                    },
                    {
                        'ligne': lignes[self.type_encre.id],
                        'quantite_recue': 10,
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(reception.status_code, 200, reception.content)
        self.assertEqual(reception.data['statut'], 'receptionnee')

        self.type_ordi.refresh_from_db()
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 2)
        self.assertEqual(self.type_encre.quantite_stock, 10)

    def test_parcours_complet_du_compte_a_la_preuve_signee(self):
        mot_de_passe_temporaire = self._creer_demandeur()

        self.demandeur_api = APIClient()
        connexion = self.demandeur_api.post(
            '/api/auth/login/',
            {
                'nom': 'Parcours Demandeur',
                'password': mot_de_passe_temporaire,
            },
            format='json',
        )
        self.assertEqual(connexion.status_code, 200, connexion.content)
        self.assertTrue(connexion.data['doit_changer_mot_de_passe'])
        self.assertEqual(connexion.data['role'], 'demandeur')

        bloque = self.demandeur_api.get('/api/types-article/')
        self.assertEqual(bloque.status_code, 403)
        self.assertEqual(bloque.json()['code'], 'password_change_required')

        nouveau_mot_de_passe = 'Xy9!Qw2#Lm7@Rt4'
        changement = self.demandeur_api.post(
            '/api/auth/changer-mot-de-passe/',
            {
                'ancien_mot_de_passe': mot_de_passe_temporaire,
                'nouveau_mot_de_passe': nouveau_mot_de_passe,
                'confirmation': nouveau_mot_de_passe,
            },
            format='json',
        )
        self.assertEqual(changement.status_code, 200, changement.content)
        self.assertFalse(changement.data['doit_changer_mot_de_passe'])
        self.assertEqual(
            self.demandeur_api.get('/api/types-article/').status_code,
            200,
        )
        types = _liste(self.demandeur_api.get('/api/types-article/'))
        self.assertTrue(types)
        self.assertTrue(all('quantite_stock' not in t for t in types))
        self.assertEqual(
            self.demandeur_api.get(
                f'/api/types-article/{self.type_encre.id}/stock/'
            ).status_code,
            403,
        )

        self._entree_via_api()

        bon = self.demandeur_api.post(
            '/api/bons-sortie/',
            {
                'reference_bs': 'BS-PARCOURS',
                'date_bs': date.today().isoformat(),
                'entite': self.entite.id,
            },
            format='json',
        )
        self.assertEqual(bon.status_code, 201, bon.content)
        self.assertEqual(bon.data['statut'], 'brouillon')
        self.assertEqual(bon.data['entite'], self.entite.id)
        bon_id = bon.data['id']

        lignes = {}
        for type_article, quantite in (
            (self.type_ordi, 1),
            (self.type_encre, 4),
        ):
            ligne = self.demandeur_api.post(
                f'/api/bons-sortie/{bon_id}/ajouter_ligne/',
                {
                    'type_article': type_article.id,
                    'quantite_demandee': quantite,
                },
                format='json',
            )
            self.assertEqual(ligne.status_code, 201, ligne.content)
            lignes[type_article.id] = ligne.data['id']

        soumission = self.demandeur_api.post(
            f'/api/bons-sortie/{bon_id}/soumettre/'
        )
        self.assertEqual(soumission.status_code, 200, soumission.content)
        self.assertEqual(
            soumission.data['statut'],
            'en_attente_decision_dsid',
        )

        for type_article, quantite in (
            (self.type_ordi, 1),
            (self.type_encre, 4),
        ):
            decision_dsid = self.dsid_client.post(
                f'/api/lignes-bsortie/{lignes[type_article.id]}/decider/',
                {'quantite': quantite},
                format='json',
            )
            self.assertEqual(decision_dsid.status_code, 200, decision_dsid.content)
            self.assertEqual(decision_dsid.data['etat_ligne'], 'autorisee')

        choix = self.dsid_client.post(
            f'/api/bons-sortie/{bon_id}/choisir_autorite/',
            {'autorite': 'directeur_dsid'},
            format='json',
        )
        self.assertEqual(choix.status_code, 200, choix.content)
        self.assertEqual(choix.data['autorite_choisie'], 'directeur_dsid')

        for type_article, quantite in (
            (self.type_ordi, 1),
            (self.type_encre, 4),
        ):
            decision = self.autorite_client.post(
                f'/api/lignes-bsortie/{lignes[type_article.id]}/autoriser/',
                {'quantite': quantite},
                format='json',
            )
            self.assertEqual(decision.status_code, 200, decision.content)
            self.assertEqual(decision.data['etat_ligne'], 'validee')

        options = self.came_client.get(
            f'/api/sorties/options/?bon_sortie={bon_id}'
        )
        self.assertEqual(options.status_code, 200, options.content)
        ligne_ordi = next(
            ligne
            for ligne in options.data['lignes']
            if ligne['type_article'] == self.type_ordi.id
        )
        self.assertTrue(ligne_ordi['gestion_individuelle'])
        article = ligne_ordi['articles_disponibles'][0]
        ligne_encre = next(
            ligne
            for ligne in options.data['lignes']
            if ligne['type_article'] == self.type_encre.id
        )

        sortie = self.came_client.post(
            '/api/sorties/effectuer/',
            {
                'bon_sortie': bon_id,
                'date_sortie': date.today().isoformat(),
                'livraisons': [
                    {
                        'ligne_bsortie': ligne_ordi['ligne_bsortie'],
                        'quantite_livree': 1,
                        'articles_ids': [article['id']],
                    },
                    {
                        'ligne_bsortie': ligne_encre['ligne_bsortie'],
                        'quantite_livree': 4,
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(sortie.status_code, 201, sortie.content)
        self.assertFalse(sortie.data['document_livraison_present'])
        sortie_id = sortie.data['id']

        preuve = SimpleUploadedFile(
            'preuve.pdf',
            b'%PDF-1.4 preuve signee',
            content_type='application/pdf',
        )
        depot = self.came_client.post(
            f'/api/sorties/{sortie_id}/televerser-preuve/',
            {'document_livraison': preuve},
            format='multipart',
        )
        self.assertEqual(depot.status_code, 200, depot.content)
        self.assertTrue(depot.data['document_livraison_present'])

        justificatif = self.demandeur_api.get(
            f'/api/sorties/{sortie_id}/preuve/'
        )
        self.assertEqual(justificatif.status_code, 200)

        self.type_ordi.refresh_from_db()
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 1)
        self.assertEqual(self.type_encre.quantite_stock, 6)

        mouvement_article = self.demandeur_api.get(
            f'/api/articles/{article["id"]}/'
        )
        self.assertEqual(mouvement_article.status_code, 200)
        self.assertEqual(mouvement_article.data['statut'], 'sorti')
        self.assertEqual(
            mouvement_article.data['entite_actuelle'],
            self.entite.id,
        )

        mon_stock = self.demandeur_api.get('/api/mon-stock/')
        self.assertEqual(mon_stock.status_code, 200, mon_stock.content)
        self.assertEqual(
            [
                (consommable['type_article_nom'], consommable['quantite'])
                for consommable in mon_stock.data['consommables']
            ],
            [('Cartouche encre', 4)],
        )
        self.assertEqual(
            [article_stock['ref_article']
             for article_stock in mon_stock.data['articles']],
            [article['ref_article']],
        )

        mouvements = _liste(
            self.demandeur_api.get('/api/mouvements/')
        )
        sorties = [
            mouvement
            for mouvement in mouvements
            if mouvement['type_mouvement'] == 'sortie'
        ]
        self.assertEqual(len(sorties), 2)
        self.assertTrue(
            all(mouvement['preuve_disponible'] for mouvement in sorties)
        )
        self.assertTrue(
            all(
                mouvement['entite'] == self.entite.id
                for mouvement in sorties
            )
        )

        self.assertEqual(
            self.demandeur_api.post(
                '/api/entrees/',
                {},
                format='json',
            ).status_code,
            403,
        )
        self.assertEqual(
            self.demandeur_api.get('/api/utilisateurs/').status_code,
            403,
        )
        self.assertEqual(
            self.came_client.post(
                '/api/bons-sortie/',
                {},
                format='json',
            ).status_code,
            403,
        )
        self.assertEqual(
            self.dsid_client.post(
                '/api/bons-sortie/',
                {},
                format='json',
            ).status_code,
            403,
        )


class IsolationDirectionsTests(BaseTest):
    """Deux directions ne doivent jamais voir les données de l'autre."""

    def setUp(self):
        super().setUp()
        self.entite_b = Entite.objects.create(
            nom_entite='Direction B',
            sigle_entite='DB',
            type_entite='direction',
        )
        self.dem_b = Utilisateur.objects.create_user(
            'dem-b',
            first_name='Deux',
            last_name='Direction',
            password='x',
            role='demandeur',
        )
        self.dem_b.entites.add(self.entite_b)

        self.dem_a_client = _client(self.demandeur)
        self.dem_b_client = _client(self.dem_b)
        self.came_client = _client(self.came)
        self.dsid_client = _client(self.dsid)
        self.admin_client = _client(self.root)

    def test_articles_filtres_par_entite(self):
        _, articles = self._entrer(self.type_ordi, 3)
        article_a, article_b, article_en_stock = articles

        for article, entite in (
            (article_a, self.entite),
            (article_b, self.entite_b),
        ):
            article.statut = 'sorti'
            article.entite_actuelle = entite
            article.save(update_fields=['statut', 'entite_actuelle'])

        self.assertEqual(
            {article['id'] for article in _liste(
                self.dem_a_client.get('/api/articles/')
            )},
            {article_a.id},
        )
        self.assertEqual(
            {article['id'] for article in _liste(
                self.dem_b_client.get('/api/articles/')
            )},
            {article_b.id},
        )
        self.assertEqual(
            {
                article['id']
                for article in _liste(
                    self.admin_client.get('/api/articles/')
                )
            },
            {article_a.id, article_b.id, article_en_stock.id},
        )
        self.assertEqual(
            self.dem_a_client.get(
                f'/api/articles/{article_b.id}/'
            ).status_code,
            404,
        )
        self.assertEqual(
            self.dem_b_client.get(
                f'/api/articles/{article_a.id}/'
            ).status_code,
            404,
        )

    def test_reparations_internes_inaccessibles_au_demandeur(self):
        _, articles = self._entrer(self.type_ordi, 1)
        reparation = services.envoyer_en_reparation(
            articles[0],
            self.came,
            'Diagnostic',
            prestataire='Atelier Test',
        )

        self.assertEqual(
            _liste(self.dem_a_client.get('/api/reparations/')),
            [],
        )
        self.assertEqual(
            _liste(self.dem_b_client.get('/api/reparations/')),
            [],
        )
        self.assertEqual(
            self.dem_a_client.get(
                f'/api/reparations/{reparation.id}/'
            ).status_code,
            404,
        )
        self.assertEqual(
            len(_liste(self.came_client.get('/api/reparations/'))),
            1,
        )
        self.assertEqual(
            len(_liste(self.dsid_client.get('/api/reparations/'))),
            1,
        )

    def test_bons_de_sortie_isoles_et_entite_forcee(self):
        bon_a = self.dem_a_client.post(
            '/api/bons-sortie/',
            {
                'reference_bs': 'BS-A',
                'date_bs': date.today().isoformat(),
                'entite': self.entite.id,
            },
            format='json',
        )
        self.assertEqual(bon_a.status_code, 201, bon_a.content)

        bon_b = self.dem_b_client.post(
            '/api/bons-sortie/',
            {
                'reference_bs': 'BS-B',
                'date_bs': date.today().isoformat(),
                'entite': self.entite.id,
            },
            format='json',
        )
        self.assertEqual(bon_b.status_code, 201, bon_b.content)
        self.assertEqual(
            bon_b.data['entite'],
            self.entite_b.id,
            "L'entité du demandeur doit toujours être imposée par le serveur.",
        )

        self.assertEqual(
            [bon['id'] for bon in _liste(
                self.dem_a_client.get('/api/bons-sortie/')
            )],
            [bon_a.data['id']],
        )
        self.assertEqual(
            [bon['id'] for bon in _liste(
                self.dem_b_client.get('/api/bons-sortie/')
            )],
            [bon_b.data['id']],
        )
        self.assertEqual(
            self.dem_a_client.get(
                f'/api/bons-sortie/{bon_b.data["id"]}/'
            ).status_code,
            404,
        )
        self.assertEqual(
            self.dem_b_client.get(
                f'/api/bons-sortie/{bon_a.data["id"]}/'
            ).status_code,
            404,
        )

    def test_sorties_et_mouvements_isoles(self):
        self._entrer(self.type_encre, 10)
        self._entrer(self.type_ordi, 2)
        bon = self._valide([(self.type_encre, 4)])
        sortie = self._sortir(bon)

        self.assertEqual(
            [element['id'] for element in _liste(
                self.dem_a_client.get('/api/sorties/')
            )],
            [sortie.id],
        )
        self.assertEqual(
            _liste(self.dem_b_client.get('/api/sorties/')),
            [],
        )

        mouvements_a = _liste(
            self.dem_a_client.get('/api/mouvements/')
        )
        self.assertTrue(mouvements_a)
        self.assertTrue(
            all(
                mouvement['entite'] == self.entite.id
                for mouvement in mouvements_a
            )
        )
        self.assertEqual(
            _liste(self.dem_b_client.get('/api/mouvements/')),
            [],
        )

    def test_entrees_inaccessibles_aux_demandeurs(self):
        self._entrer(self.type_encre, 5)

        for client in (self.dem_a_client, self.dem_b_client):
            self.assertEqual(
                _liste(client.get('/api/entrees/')),
                [],
            )

        self.assertEqual(
            len(_liste(self.came_client.get('/api/entrees/'))),
            1,
        )

    def test_gestion_des_comptes_reservee_a_l_admin(self):
        for client in (self.dem_a_client, self.dem_b_client, self.dsid_client):
            self.assertEqual(
                client.get('/api/utilisateurs/').status_code,
                403,
            )
            self.assertEqual(
                client.post(
                    '/api/utilisateurs/',
                    {},
                    format='json',
                ).status_code,
                403,
            )

        self.assertEqual(
            self.admin_client.get('/api/utilisateurs/').status_code,
            200,
        )
