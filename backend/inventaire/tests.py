"""
Tests PAOSITRA SMART ASSET — Mois 1 (adaptés) + Mois 2 (workflow par ligne, réservation).
DONNÉES DE TEST — FICTIVES.

Lancer avec : python manage.py test inventaire
"""
from datetime import date, timedelta
from io import BytesIO, StringIO
import json
import os
import re
import shutil
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core import mail

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import load_workbook
from rest_framework.test import APIClient

from . import etiquettes, services
from .models import (
    Article, BonSortie, Categorie, Entite, Entree, Fournisseur, Intervient,
    LigneBSortie, LigneEntree, LigneSortie, Mouvement, ProblemeReparation,
    Reparation, SolutionReparation, Sortie, TypeArticle, Utilisateur,
    HistoriqueJustificatif,
)


class BaseTest(TestCase):
    @classmethod
    def setUpClass(cls):
        # Les justificatifs PDF générés pendant les tests ne doivent pas polluer media/.
        cls._media_tmp = tempfile.mkdtemp(prefix='paositra-tests-media-')
        cls._media_override = override_settings(MEDIA_ROOT=cls._media_tmp)
        cls._media_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._media_override.disable()
        shutil.rmtree(cls._media_tmp, ignore_errors=True)

    def setUp(self):
        mk = Utilisateur.objects.create_user
        self.root = Utilisateur.objects.create_superuser('root', 'r@test.mg', 'x')
        self.demandeur = mk('dem', password='x', role='demandeur')
        self.dsid = mk('dsid', password='x', role='agent_dsid')
        self.autorite = mk('directeur-dsid', password='x', role='directeur_dsid')
        self.dg = mk('dg', password='x', role='dg')
        self.dga = mk('dga', password='x', role='dga')
        self.dca = mk('dca', password='x', role='agent_validation')  # ancien rôle conservé, sans action de validation
        self.came = mk('came', password='x', role='agent_came')
        self.user = self.dsid  # utilisateur "neutre" pour les entrées

        self.categorie = Categorie.objects.create(nom_categorie='Informatique')
        self.fournisseur = Fournisseur.objects.create(nom_fournisseur='Fournisseur Test')
        self.entite = Entite.objects.create(nom_entite='Direction Test', sigle_entite='DT', type_entite='direction')
        self.demandeur.entites.add(self.entite)
        self.type_ordi = TypeArticle.objects.create(
            nom_type_article='Ordinateur portable', categorie=self.categorie,
            gestion_individuelle=True, marque='HP',
        )
        self.type_encre = TypeArticle.objects.create(
            nom_type_article='Cartouche encre', categorie=self.categorie, gestion_individuelle=False,
        )
        self._n = 0

    # --- fabriques ---
    def _entree(self, ref=None):
        self._n += 1
        return Entree.objects.create(
            date_entree=date.today(), ref_entree=ref or f'E{self._n}', origine='achat',
            fournisseur=self.fournisseur, utilisateur=self.user,
        )

    def _entrer(self, type_article, quantite):
        return services.enregistrer_ligne_entree(self._entree(), type_article, quantite, self.user)

    def _bs(self, lignes, soumettre=False, preparer=True):
        """lignes : liste de (type_article, quantite_demandee).

        preparer=True reproduit le parcours courant : soumission, décision du
        DSID sur toutes les lignes puis choix du Directeur DSID. Les tests qui
        veulent tester l'étape DSID elle-même passent preparer=False.
        """
        self._n += 1
        bs = BonSortie.objects.create(
            reference_bs=f'BS{self._n}', date_bs=date.today(), entite=self.entite, utilisateur=self.demandeur,
        )
        for t, q in lignes:
            LigneBSortie.objects.create(bon_sortie=bs, type_article=t, quantite_demandee=q)
        if soumettre:
            services.soumettre_bon_sortie(bs, self.demandeur)
            if preparer:
                for ligne in bs.lignes.all():
                    services.decider_ligne_dsid(
                        ligne, self.dsid, ligne.quantite_demandee,
                    )
                services.choisir_autorite(bs, self.dsid, 'directeur_dsid')
                bs.refresh_from_db()
        return bs

    def _valide(self, lignes):
        """Parcours complet : soumission, décision DSID, choix puis validation de l'autorité."""
        bs = self._bs(lignes, soumettre=True)
        for l in bs.lignes.filter(etat_ligne='autorisee'):
            services.autoriser_ligne(l, self.autorite, l.quantite_autorisee)
        bs.refresh_from_db()
        return bs

    def _sortir(self, bs, livraisons=None):
        lignes = list(bs.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).order_by('id'))
        donnees = {}
        livraisons = livraisons or {}
        for ligne in lignes:
            quantite = livraisons.get(ligne.id, max(0, (ligne.quantite_validee or 0) - sum(x.quantite_livree for x in ligne.lignes_sortie.all())))
            ids = []
            if ligne.type_article.gestion_individuelle and quantite:
                deja_ids = Article.objects.filter(sorties__bon_sortie=bs, type_article=ligne.type_article).values_list('id', flat=True)
                ids = list(Article.objects.filter(type_article=ligne.type_article).exclude(sorties__isnull=False).exclude(id__in=deja_ids).order_by('id').values_list('id', flat=True)[:quantite])
            donnees[ligne.id] = {'quantite_livree': quantite, 'articles_ids': ids}
        return services.effectuer_sortie(bs, date.today(), self.came, donnees)


# =====================================================================
# SOCLE MOIS 1 (adapté au nouveau modèle et au workflow)
# =====================================================================
class SocleMois1Tests(BaseTest):

    def test_01_entree_individualisee_cree_articles(self):
        _, articles = self._entrer(self.type_ordi, 3)
        self.assertEqual(len(articles), 3)
        self.assertEqual(Article.objects.filter(type_article=self.type_ordi).count(), 3)

    def test_02_entree_consommable_ne_cree_pas_articles(self):
        _, articles = self._entrer(self.type_encre, 50)
        self.assertEqual(len(articles), 0)
        self.assertEqual(Article.objects.filter(type_article=self.type_encre).count(), 0)

    def test_03_stock_global_individualise(self):
        self._entrer(self.type_ordi, 3)
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 3)
        self._entrer(self.type_ordi, 3)
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 6)

    def test_04_stock_consommable(self):
        self._entrer(self.type_encre, 50)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 50)

    def test_05_sortie_individualisee_via_workflow(self):
        self._entrer(self.type_ordi, 5)
        sortie = self._sortir(self._valide([(self.type_ordi, 2)]))
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 3, "5 entrés - 2 sortis = 3")
        self.assertEqual(sortie.articles.count(), 2)
        self.assertEqual(Mouvement.objects.filter(type_mouvement='sortie', article__in=sortie.articles.all()).count(), 2)

    def test_06_sortie_consommable_via_workflow(self):
        self._entrer(self.type_encre, 50)
        self._sortir(self._valide([(self.type_encre, 5)]))
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 45)

    def test_07_stock_insuffisant_bloque_a_l_autorisation(self):
        self._entrer(self.type_encre, 10)
        bs = self._bs([(self.type_encre, 999)], soumettre=True, preparer=False)
        ligne = bs.lignes.get()
        with self.assertRaises(ValidationError):
            services.decider_ligne_dsid(ligne, self.dsid, 999)
        ligne.refresh_from_db()
        self.assertEqual(ligne.etat_ligne, 'demandee', "la ligne ne doit pas avoir bougé")
        self.assertEqual(Intervient.objects.count(), 0, "aucune décision ne doit être enregistrée")
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 10)

    def test_07bis_stock_insuffisant_individualise(self):
        self._entrer(self.type_ordi, 2)
        bs = self._bs([(self.type_ordi, 5)], soumettre=True, preparer=False)
        with self.assertRaises(ValidationError):
            services.decider_ligne_dsid(bs.lignes.get(), self.dsid, 5)
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 2)

    def test_08_double_sortie_d_un_meme_article_impossible(self):
        self._entrer(self.type_ordi, 2)
        self._sortir(self._valide([(self.type_ordi, 2)]))
        # On simule un stock incohérent qui annoncerait encore 2 disponibles :
        self.type_ordi.refresh_from_db()
        self.type_ordi.quantite_stock = 2
        self.type_ordi.save(update_fields=['quantite_stock'])
        bs2 = self._valide([(self.type_ordi, 2)])
        with self.assertRaises(ValidationError):
            self._sortir(bs2)
        self.assertEqual(Article.objects.filter(sorties__isnull=False).distinct().count(), 2)
        bs2.refresh_from_db()
        self.assertEqual(bs2.statut, 'valide', "le BS reste validé, rien n'a été écrit")

    def test_09_mouvements_crees_correctement(self):
        _, articles = self._entrer(self.type_ordi, 1)
        mvt = Mouvement.objects.get(article=articles[0])
        self.assertEqual(mvt.type_mouvement, 'entree')
        self.assertEqual(mvt.utilisateur, self.user)
        self.assertIsNone(mvt.type_article)
        self.assertIsNone(mvt.quantite)
        self._entrer(self.type_encre, 20)
        mvt2 = Mouvement.objects.get(type_article=self.type_encre, type_mouvement='entree')
        self.assertEqual(mvt2.quantite, 20)
        self.assertIsNone(mvt2.article)

    def test_10_utilisateur_enregistre_et_synchronise(self):
        entree = self._entree()
        self.assertEqual(entree.utilisateur, self.user)
        self.user.actif = False
        self.user.save()
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_11_rollback_complet_si_erreur_en_cours_de_sortie(self):
        self._entrer(self.type_encre, 10)
        self._entrer(self.type_ordi, 3)
        bs = self._valide([(self.type_encre, 5), (self.type_ordi, 3)])
        # Les articles réels des ordinateurs sont déjà tous sortis alors que le stock les annonce encore :
        for a in Article.objects.filter(type_article=self.type_ordi):
            s = Sortie.objects.create(bon_sortie=self._bs([(self.type_ordi, 1)]), date_sortie=date.today(),
                                      quantite=1, ref_sortie=f'X{a.id}')
            s.articles.add(a)
        with self.assertRaises(ValidationError):
            self._sortir(bs)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 10, "la ligne consommable ne doit pas être sortie à moitié")
        self.assertFalse(Sortie.objects.filter(bon_sortie=bs).exists())
        self.assertFalse(Mouvement.objects.filter(type_mouvement='sortie', type_article=self.type_encre).exists())
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'valide')


# =====================================================================
# RÈGLES MOIS 2 : modèle
# =====================================================================
class ModeleMois2Tests(BaseTest):

    def test_categorie_unique(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Categorie.objects.create(nom_categorie='Informatique')

    def test_type_unique_par_categorie_mais_autorise_dans_une_autre(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            TypeArticle.objects.create(nom_type_article='Ordinateur portable', categorie=self.categorie)
        autre = Categorie.objects.create(nom_categorie='Mobilier')
        TypeArticle.objects.create(nom_type_article='Ordinateur portable', categorie=autre)  # autorisé

    def test_fournisseur_facultatif_pour_don_et_obligatoire_pour_achat(self):
        don = Entree.objects.create(
            date_entree=date.today(), ref_entree='DON-SANS-F', origine='don',
            utilisateur=self.user,
        )
        self.assertIsNone(don.fournisseur)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Entree.objects.create(
                date_entree=date.today(), ref_entree='ACHAT-SANS-F', origine='achat',
                utilisateur=self.user,
            )

    def test_marque_sur_type_pas_sur_article(self):
        _, articles = self._entrer(self.type_ordi, 1)
        self.assertEqual(self.type_ordi.marque, 'HP')
        self.assertFalse(hasattr(articles[0], 'marque'))
        self.assertFalse(hasattr(articles[0], 'caracteristique'))

    def test_mouvement_article_xor_type_article(self):
        _, articles = self._entrer(self.type_ordi, 1)
        regles = [
            dict(article=articles[0], type_article=self.type_ordi),          # les deux
            dict(),                                                           # aucun
            dict(type_article=self.type_encre),                              # type sans quantité
            dict(article=articles[0], quantite=2),                           # article avec quantité
        ]
        for champs in regles:
            with self.assertRaises(ValidationError):
                Mouvement(type_mouvement='entree', utilisateur=self.user, **champs).clean()
        Mouvement(type_mouvement='entree', utilisateur=self.user, article=articles[0]).clean()
        Mouvement(type_mouvement='entree', utilisateur=self.user, type_article=self.type_encre, quantite=3).clean()

    def test_mouvement_peut_ne_pas_avoir_d_entite(self):
        self._entrer(self.type_encre, 5)
        self.assertIsNone(Mouvement.objects.get(type_mouvement='entree').entite)

    def test_entite_types(self):
        for t in ('direction', 'agence', 'depot'):
            Entite.objects.create(nom_entite=f'{t} x', sigle_entite='X', type_entite=t)


# =====================================================================
# WORKFLOW DU BON DE SORTIE (ligne par ligne)
# =====================================================================
class WorkflowTests(BaseTest):

    def test_soumission_exige_au_moins_une_ligne(self):
        bs = self._bs([])
        with self.assertRaises(ValidationError):
            services.soumettre_bon_sortie(bs, self.demandeur)

    def test_soumission_brouillon_vers_attente_decision_dsid(self):
        bs = self._bs([(self.type_encre, 3)])
        self.assertEqual(bs.statut, 'brouillon')
        services.soumettre_bon_sortie(bs, self.demandeur)
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'en_attente_decision_dsid')
        with self.assertRaises(ValidationError):  # déjà soumis
            services.soumettre_bon_sortie(bs, self.demandeur)

    def test_seul_le_createur_soumet(self):
        bs = self._bs([(self.type_encre, 3)])
        autre = Utilisateur.objects.create_user('dem2', password='x', role='demandeur')
        with self.assertRaises(PermissionDenied):
            services.soumettre_bon_sortie(bs, autre)

    def test_choix_autorite_est_trace_et_non_modifiable(self):
        self._entrer(self.type_encre, 2)
        bs = self._bs([(self.type_encre, 2)])
        services.soumettre_bon_sortie(bs, self.demandeur)
        with self.assertRaises(ValidationError):
            services.choisir_autorite(bs, self.dsid, 'dg')  # lignes non décidées
        for ligne in bs.lignes.all():
            services.decider_ligne_dsid(ligne, self.dsid, ligne.quantite_demandee)
        with self.assertRaises(PermissionDenied):
            services.choisir_autorite(bs, self.demandeur, 'dg')
        services.choisir_autorite(bs, self.dsid, 'dg')
        bs.refresh_from_db()
        self.assertEqual(bs.autorite_choisie, 'dg')
        self.assertEqual(bs.autorite_choisie_par, self.dsid)
        self.assertIsNotNone(bs.autorite_choisie_le)
        with self.assertRaises(ValidationError):
            services.choisir_autorite(bs, self.dsid, 'dga')

    def test_seule_autorite_choisie_peut_decider(self):
        self._entrer(self.type_encre, 10)
        bs = self._bs([(self.type_encre, 3)])
        services.soumettre_bon_sortie(bs, self.demandeur)
        ligne = bs.lignes.get()
        services.decider_ligne_dsid(ligne, self.dsid, 3)
        services.choisir_autorite(bs, self.dsid, 'dg')
        with self.assertRaises(PermissionDenied):
            services.autoriser_ligne(ligne, self.autorite, 3)
        services.autoriser_ligne(ligne, self.dg, 3)
        self.assertEqual(
            Intervient.objects.get(
                ligne_bsortie=ligne, role_intervention='autorisation',
            ).utilisateur,
            self.dg,
        )

    def test_decision_dsid_partielle_exige_un_motif_et_est_tracee(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 10)], soumettre=True, preparer=False)
        ligne = bs.lignes.get()
        with self.assertRaises(ValidationError):
            services.decider_ligne_dsid(ligne, self.dsid, 7)  # sans motif
        services.decider_ligne_dsid(ligne, self.dsid, 7, motif='stock limité')
        services.choisir_autorite(bs, self.dsid, 'directeur_dsid')
        services.autoriser_ligne(ligne, self.autorite, 7)
        ligne.refresh_from_db()
        self.assertEqual((ligne.quantite_autorisee, ligne.quantite_validee, ligne.etat_ligne), (7, 7, 'validee'))
        iv = Intervient.objects.get(
            ligne_bsortie=ligne, role_intervention='decision_dsid',
        )
        self.assertEqual((iv.quantite_decidee, iv.motif, iv.utilisateur),
                         (7, 'stock limité', self.dsid))
        self.assertIsNotNone(iv.date_intervention)
        iv_autorite = Intervient.objects.get(
            ligne_bsortie=ligne, role_intervention='autorisation',
        )
        self.assertEqual(iv_autorite.utilisateur, self.autorite)

    def test_autorisation_ne_depasse_pas_la_demande(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 5)], soumettre=True)
        with self.assertRaises(ValidationError):
            services.autoriser_ligne(bs.lignes.get(), self.autorite, 6, motif='trop')

    def test_refus_autorite_quantite_zero_avec_motif(self):
        self._entrer(self.type_encre, 5)
        bs = self._bs([(self.type_encre, 5)], soumettre=True)
        ligne = bs.lignes.get()
        with self.assertRaises(ValidationError):
            services.autoriser_ligne(ligne, self.autorite, 0)  # refus sans motif
        services.autoriser_ligne(ligne, self.autorite, 0, motif='non justifié')
        ligne.refresh_from_db()
        self.assertEqual(
            (ligne.etat_ligne, ligne.quantite_autorisee, ligne.quantite_validee),
            ('rejetee', 5, 0),
        )
        self.assertEqual(
            Intervient.objects.get(role_intervention='autorisation').quantite_decidee, 0,
        )

    def test_toutes_lignes_refusees_par_dsid_refuse_le_bs_sans_autorite(self):
        bs = self._bs(
            [(self.type_encre, 5), (self.type_ordi, 2)],
            soumettre=True, preparer=False,
        )
        for l in bs.lignes.all():
            services.decider_ligne_dsid(l, self.dsid, 0, motif='refus')
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'refuse')
        with self.assertRaises(ValidationError):
            services.choisir_autorite(bs, self.dsid, 'dg')

    def test_lignes_refusees_ne_bloquent_pas_les_autres(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 5)
        bs = self._bs([(self.type_encre, 5), (self.type_ordi, 2)], soumettre=True)
        l_encre, l_ordi = bs.lignes.order_by('id')
        services.autoriser_ligne(l_encre, self.autorite, 0, motif='refus')
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'en_attente_autorisation', "il reste une ligne à traiter par l'autorité")
        services.autoriser_ligne(l_ordi, self.autorite, 2)
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'valide')

    def test_ligne_refusee_par_autorite_ne_bloque_pas_les_autres(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 5)
        bs = self._bs([(self.type_encre, 5), (self.type_ordi, 2)], soumettre=True)
        l_encre, l_ordi = bs.lignes.order_by('id')
        services.autoriser_ligne(l_encre, self.autorite, 0, motif='refus')
        services.autoriser_ligne(l_ordi, self.autorite, 2)
        bs.refresh_from_db()
        l_encre.refresh_from_db()
        l_ordi.refresh_from_db()
        self.assertEqual(bs.statut, 'valide')
        self.assertEqual(l_encre.etat_ligne, 'rejetee')
        self.assertEqual(l_ordi.etat_ligne, 'validee')
    def test_autorite_ne_peut_pas_modifier_la_quantite_du_dsid(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 10)], soumettre=True)
        ligne = bs.lignes.get()
        with self.assertRaises(ValidationError):
            services.autoriser_ligne(ligne, self.autorite, 6, motif='budget')
        services.autoriser_ligne(ligne, self.autorite, 10)
        ligne.refresh_from_db()
        self.assertEqual((ligne.quantite_autorisee, ligne.quantite_validee, ligne.etat_ligne), (10, 10, 'validee'))
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'valide')
        self.assertEqual(
            Intervient.objects.filter(role_intervention='autorisation').get().quantite_decidee,
            10,
        )

    def test_autorite_refuse_tout_donne_bs_refuse(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 5)], soumettre=True)
        ligne = bs.lignes.get()
        services.autoriser_ligne(ligne, self.autorite, 0, motif='refus')
        ligne.refresh_from_db()
        bs.refresh_from_db()
        self.assertEqual(ligne.etat_ligne, 'rejetee')
        self.assertEqual(bs.statut, 'refuse')
    def test_ligne_refusee_ne_bloque_pas_la_sortie_des_autres(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 5)
        bs = self._bs([(self.type_encre, 5), (self.type_ordi, 2)], soumettre=True)
        l_encre, l_ordi = bs.lignes.order_by('id')
        services.autoriser_ligne(l_encre, self.autorite, 0, motif='refus')
        services.autoriser_ligne(l_ordi, self.autorite, 2)
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'valide')
        sortie = self._sortir(bs)
        self.assertEqual(sortie.quantite, 2)
        self.assertEqual(sortie.lignes.count(), 1)
        l_encre.refresh_from_db()
        self.assertEqual(l_encre.etat_ligne, 'rejetee', "reste dans l'historique")
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 20, "la ligne refusée n'a rien sorti")
    def test_decisions_hors_etape_refusees(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 5)])  # brouillon
        ligne = bs.lignes.get()
        with self.assertRaises(ValidationError):
            services.decider_ligne_dsid(ligne, self.dsid, 5)  # pas encore soumis
        services.soumettre_bon_sortie(bs, self.demandeur)
        with self.assertRaises(ValidationError):
            services.autoriser_ligne(ligne, self.autorite, 5)  # DSID n'a pas décidé
        services.decider_ligne_dsid(ligne, self.dsid, 5)
        with self.assertRaises(ValidationError):
            services.autoriser_ligne(ligne, self.autorite, 5)  # autorité non choisie
        services.choisir_autorite(bs, self.dsid, 'directeur_dsid')
        with self.assertRaises(PermissionDenied):
            services.valider_ligne(ligne, self.dca, 5)  # étape DCA retirée
        services.autoriser_ligne(ligne, self.autorite, 5)
        with self.assertRaises(ValidationError):
            services.autoriser_ligne(ligne, self.autorite, 5)  # déjà traitée

    def test_roles_respectes(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 5)], soumettre=True)
        ligne = bs.lignes.get()
        with self.assertRaises(PermissionDenied):
            services.autoriser_ligne(ligne, self.demandeur, 5)
        with self.assertRaises(PermissionDenied):
            services.autoriser_ligne(ligne, self.dca, 5)
        services.autoriser_ligne(ligne, self.autorite, 5)
        with self.assertRaises(PermissionDenied):
            services.valider_ligne(ligne, self.dca, 5)  # étape DCA retirée
        with self.assertRaises(PermissionDenied):
            services.effectuer_sortie(bs, date.today(), self.dca)
        self._sortir(bs)

    def test_compte_desactive_ne_peut_pas_agir(self):
        self._entrer(self.type_encre, 5)
        self.autorite.actif = False
        self.autorite.save()
        bs = self._bs([(self.type_encre, 5)], soumettre=True)
        with self.assertRaises(PermissionDenied):
            services.autoriser_ligne(bs.lignes.get(), self.autorite, 5)


# =====================================================================
# STOCK RÉSERVÉ
# =====================================================================
class ReservationTests(BaseTest):

    def test_exemple_du_cahier_des_charges(self):
        """Stock 20 ; BS1 autorisé 10 (pas sorti) -> réservé 10, disponible 10 ; BS2 de 15 bloqué."""
        self._entrer(self.type_encre, 20)
        bs1 = self._bs([(self.type_encre, 10)], soumettre=True)
        services.autoriser_ligne(bs1.lignes.get(), self.autorite, 10)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 20, "l'autorisation ne diminue pas le stock physique")
        self.assertEqual(services.stock_reserve(self.type_encre), 10)
        self.assertEqual(services.stock_disponible_pour_autorisation(self.type_encre), 10)

        bs2 = self._bs([(self.type_encre, 15)], soumettre=True, preparer=False)
        ligne2 = bs2.lignes.get()
        with self.assertRaises(ValidationError):
            services.decider_ligne_dsid(ligne2, self.dsid, 15)
        services.decider_ligne_dsid(
            ligne2, self.dsid, 10, motif='stock réservé par un autre BS',
        )
        self.assertEqual(services.stock_disponible_pour_autorisation(self.type_encre), 0)

    def test_decision_partielle_reserve_directement_la_quantite_decidee(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 10)], soumettre=True, preparer=False)
        ligne = bs.lignes.get()
        services.decider_ligne_dsid(ligne, self.dsid, 6, motif='budget')
        self.assertEqual(services.stock_reserve(self.type_encre), 6)
        self.assertEqual(services.stock_disponible_pour_autorisation(self.type_encre), 14)
    def test_refus_ne_reserve_rien(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 10)], soumettre=True)
        services.autoriser_ligne(bs.lignes.get(), self.autorite, 0, motif='refus')
        self.assertEqual(services.stock_reserve(self.type_encre), 0)
        self.assertEqual(services.stock_disponible_pour_autorisation(self.type_encre), 20)
    def test_sortie_reelle_diminue_le_stock_et_libere_la_reservation(self):
        self._entrer(self.type_encre, 20)
        bs = self._valide([(self.type_encre, 10)])
        self.assertEqual(services.stock_reserve(self.type_encre), 10)
        self._sortir(bs)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 10)
        self.assertEqual(services.stock_reserve(self.type_encre), 0)
        self.assertEqual(services.stock_disponible_pour_autorisation(self.type_encre), 10)

    def test_reservation_individualise_aussi(self):
        self._entrer(self.type_ordi, 5)
        bs1 = self._bs([(self.type_ordi, 4)], soumettre=True)
        services.autoriser_ligne(bs1.lignes.get(), self.autorite, 4)
        bs2 = self._bs([(self.type_ordi, 2)], soumettre=True, preparer=False)
        with self.assertRaises(ValidationError):
            services.decider_ligne_dsid(bs2.lignes.get(), self.dsid, 2)


# =====================================================================
# SORTIE PHYSIQUE (CAME)
# =====================================================================
class SortieTests(BaseTest):

    def test_sortie_impossible_tant_que_l_autorite_n_a_pas_traite_toutes_les_lignes(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 5)
        bs = self._bs([(self.type_encre, 5), (self.type_ordi, 2)], soumettre=True)
        l_encre, l_ordi = bs.lignes.order_by('id')
        services.autoriser_ligne(l_encre, self.autorite, 5)
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'en_attente_autorisation')
        with self.assertRaises(ValidationError):
            self._sortir(bs)
        self.assertFalse(Sortie.objects.exists())
        services.autoriser_ligne(l_ordi, self.autorite, 2)
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'valide')
        self._sortir(bs)
    def test_sortie_impossible_avant_decision_autorite(self):
        self._entrer(self.type_encre, 20)
        for etat in ('brouillon', 'en_attente_decision_dsid', 'en_attente_autorisation'):
            bs = self._bs([(self.type_encre, 5)])
            if etat != 'brouillon':
                services.soumettre_bon_sortie(bs, self.demandeur)
            if etat == 'en_attente_autorisation':
                for ligne in bs.lignes.all():
                    services.decider_ligne_dsid(ligne, self.dsid, 5)
                services.choisir_autorite(bs, self.dsid, 'directeur_dsid')
            bs.refresh_from_db()
            self.assertEqual(bs.statut, etat)
            with self.assertRaises(ValidationError):
                self._sortir(bs)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 20)
        self.assertEqual(Sortie.objects.count(), 0)
    def test_quantites_reelles_livrees_et_sortie_quantite_somme(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 5)
        bs = self._valide([(self.type_encre, 10), (self.type_ordi, 3)])
        l_encre, l_ordi = bs.lignes.order_by('id')
        sortie = self._sortir(bs, {l_encre.id: 8, l_ordi.id: 3})  # le CAME ne livre que 8 sur 10
        self.assertEqual(sortie.quantite, 11, "Sortie.quantite = somme des LigneSortie.quantite_livree")
        self.assertEqual(
            sorted(sortie.lignes.values_list('quantite_livree', flat=True)), [3, 8])
        self.type_encre.refresh_from_db()
        self.type_ordi.refresh_from_db()
        self.assertEqual((self.type_encre.quantite_stock, self.type_ordi.quantite_stock), (12, 2))
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'partiellement_sorti')
        self.assertEqual(bs.lignes.get(type_article=self.type_encre).etat_ligne, 'partiellement_sortie')
        self.assertEqual(bs.lignes.get(type_article=self.type_ordi).etat_ligne, 'sortie')

    def test_livraison_superieure_au_valide_refusee(self):
        self._entrer(self.type_encre, 20)
        bs = self._valide([(self.type_encre, 5)])
        with self.assertRaises(ValidationError):
            self._sortir(bs, {bs.lignes.get().id: 6})
        self.assertFalse(Sortie.objects.exists())

    def test_quantite_decidee_par_dsid_est_utilisee_par_defaut(self):
        self._entrer(self.type_encre, 20)
        bs = self._bs([(self.type_encre, 10)], soumettre=True, preparer=False)
        ligne = bs.lignes.get()
        services.decider_ligne_dsid(ligne, self.dsid, 6, motif='budget')
        services.choisir_autorite(bs, self.dsid, 'directeur_dsid')
        services.autoriser_ligne(ligne, self.autorite, 6)
        sortie = self._sortir(bs)
        self.assertEqual(sortie.quantite, 6)
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 14)
    def test_lien_ligne_sortie_vers_ligne_bsortie(self):
        self._entrer(self.type_encre, 20)
        bs = self._valide([(self.type_encre, 5)])
        sortie = self._sortir(bs)
        ls = sortie.lignes.get()
        self.assertEqual(ls.ligne_bsortie, bs.lignes.get())
        self.assertEqual(ls.quantite_livree, 5)
        self.assertFalse(hasattr(ls, 'quantite_demandee'))
        self.assertFalse(hasattr(ls, 'quantite_autorisee'))
        self.assertEqual(bs.lignes.get().lignes_sortie.get(), ls)

    def test_un_bs_peut_avoir_plusieurs_sorties_partielles(self):
        self._entrer(self.type_encre, 20)
        bs = self._valide([(self.type_encre, 5)])
        premiere = self._sortir(bs, {bs.lignes.get().id: 2})
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'partiellement_sorti')
        deuxieme = self._sortir(bs, {bs.lignes.get().id: 3})
        bs.refresh_from_db()
        self.assertEqual(Sortie.objects.filter(bon_sortie=bs).count(), 2)
        self.assertEqual((premiere.quantite, deuxieme.quantite), (2, 3))
        self.assertEqual(bs.statut, 'sorti')

    def test_articles_individualises_doivent_etre_choisis_explicitement(self):
        _, articles = self._entrer(self.type_ordi, 3)
        bs = self._valide([(self.type_ordi, 2)])
        ligne = bs.lignes.get()
        with self.assertRaises(ValidationError):
            services.effectuer_sortie(bs, date.today(), self.came, {ligne.id: {'quantite_livree': 2, 'articles_ids': []}})
        sortie = services.effectuer_sortie(bs, date.today(), self.came, {
            ligne.id: {'quantite_livree': 2, 'articles_ids': [articles[0].id, articles[2].id]}
        })
        self.assertEqual(set(sortie.articles.values_list('id', flat=True)), {articles[0].id, articles[2].id})

    def test_cloture_reliquat_exige_un_motif_et_conserve_la_trace(self):
        self._entrer(self.type_encre, 10)
        bs = self._valide([(self.type_encre, 5)])
        sortie = self._sortir(bs, {bs.lignes.get().id: 3})
        sortie.document_livraison = 'documents/livraisons/preuve.pdf'
        sortie.save(update_fields=['document_livraison'])
        with self.assertRaises(ValidationError):
            services.cloturer_reliquat(bs, self.came, '')
        cloture = services.cloturer_reliquat(bs, self.came, 'Le bénéficiaire ne souhaite plus les deux unités restantes.')
        self.assertEqual(cloture.statut, 'cloture')
        self.assertEqual(cloture.cloture_par, self.came)
        self.assertTrue(cloture.cloture_le)
        self.assertEqual(bs.lignes.get().etat_ligne, 'cloturee')
        self.assertEqual(services.stock_reserve(self.type_encre), 0)

    def test_cloture_reliquat_refusee_sans_justificatif(self):
        self._entrer(self.type_encre, 10)
        bs = self._valide([(self.type_encre, 5)])
        sortie = self._sortir(bs, {bs.lignes.get().id: 3})
        bs.refresh_from_db()

        with self.assertRaisesMessage(ValidationError, 'justificatif signé'):
            services.cloturer_reliquat(bs, self.came, 'Reliquat non livré.')

        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'partiellement_sorti')
        self.assertEqual(bs.lignes.get().etat_ligne, 'partiellement_sortie')
        self.assertEqual(services.stock_reserve(self.type_encre), 2)

        sortie.document_livraison = 'documents/livraisons/preuve.pdf'
        sortie.save(update_fields=['document_livraison'])
        cloture = services.cloturer_reliquat(bs, self.came, 'Reliquat non livré.')
        self.assertEqual(cloture.statut, 'cloture')

    def test_mouvements_de_sortie_portent_l_entite_et_l_utilisateur(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 3)
        bs = self._valide([(self.type_encre, 5), (self.type_ordi, 2)])
        self._sortir(bs)
        for m in Mouvement.objects.filter(type_mouvement='sortie'):
            self.assertEqual(m.entite, self.entite)
            self.assertEqual(m.utilisateur, self.came)
            m.clean()
        self.assertEqual(Mouvement.objects.filter(type_mouvement='sortie', article__isnull=False).count(), 2)
        self.assertEqual(
            Mouvement.objects.get(type_mouvement='sortie', type_article=self.type_encre).quantite, 5)

    def test_sortie_que_de_consommables_sans_article(self):
        self._entrer(self.type_encre, 20)
        sortie = self._sortir(self._valide([(self.type_encre, 5)]))
        self.assertEqual(sortie.articles.count(), 0)

    def test_stock_physique_corrige_a_la_baisse_bloque_la_sortie(self):
        self._entrer(self.type_encre, 20)
        bs = self._valide([(self.type_encre, 10)])
        TypeArticle.objects.filter(pk=self.type_encre.pk).update(quantite_stock=4)  # correction externe
        with self.assertRaises(ValidationError):
            self._sortir(bs)
        self.assertFalse(Sortie.objects.exists())


# =====================================================================
# API REST
# =====================================================================
class ApiTests(BaseTest):

    def _client(self, user=None):
        c = APIClient()
        if user:
            c.force_authenticate(user)
        return c

    def test_validation_reelle_des_justificatifs(self):
        from rest_framework import serializers

        fichiers_valides = [
            SimpleUploadedFile('document.pdf', b'%PDF-1.4 test'),
            SimpleUploadedFile('photo.jpg', b'\xff\xd8\xff\xe0test'),
            SimpleUploadedFile('image.png', b'\x89PNG\r\n\x1a\ntest'),
        ]
        from .serializers import verifier_document
        for fichier in fichiers_valides:
            verifier_document(fichier)

        with self.assertRaises(serializers.ValidationError):
            from .serializers import verifier_document
            verifier_document(SimpleUploadedFile('faux.pdf', b'pas un pdf'))
        with self.assertRaises(serializers.ValidationError):
            from .serializers import verifier_document
            verifier_document(SimpleUploadedFile('vide.pdf', b''))
        from .serializers import verifier_document
        verifier_document(
            SimpleUploadedFile('import.csv', b'ref_entree,date_entree\nE1,2026-12-04'),
            autoriser_csv=True,
        )

    def test_liens_justificatifs_serialises_sont_relatifs(self):
        from .serializers import (
            BonSortieSerializer, EntreeSerializer, ReparationSerializer,
            SortieSerializer,
        )

        entree = self._entree()
        entree.document_fichier = 'documents/entrees/test.pdf'
        bon = self._bs([])
        bon.document_fichier = 'documents/bons-sortie/test.pdf'
        sortie = Sortie.objects.create(
            date_sortie=date.today(),
            quantite=0,
            ref_sortie='SORTIE-URL-TEST',
            bon_sortie=bon,
        )
        sortie.document_livraison = 'documents/livraisons/test.pdf'
        _, articles = self._entrer(self.type_ordi, 1)
        reparation = services.envoyer_en_reparation(
            articles[0], self.came, 'Test justificatif',
        )
        reparation.document_fichier = 'documents/reparations/test.pdf'

        champs_urls = [
            (EntreeSerializer(entree).data['document_fichier_url'], '/api/entrees/'),
            (BonSortieSerializer(bon).data['document_fichier_url'], '/api/bons-sortie/'),
            (SortieSerializer(sortie).data['document_livraison_url'], '/api/sorties/'),
            (ReparationSerializer(reparation).data['document_fichier_url'], '/api/reparations/'),
        ]
        for lien, prefixe in champs_urls:
            self.assertTrue(lien.startswith(prefixe), lien)
            self.assertNotIn('://', lien)
            self.assertNotIn('testserver', lien)

    def test_remplacement_justificatif_explicitement_trace(self):
        entree = self._entree()
        entree.document_fichier = SimpleUploadedFile(
            'ancien.pdf', b'%PDF-1.4 ancien',
        )
        entree.save(update_fields=['document_fichier'])

        r = self._client(self.dsid).post(
            f'/api/entrees/{entree.id}/remplacer-document/',
            {'document_fichier': SimpleUploadedFile(
                'nouveau.pdf', b'%PDF-1.4 nouveau',
            )},
            format='multipart',
        )
        self.assertEqual(r.status_code, 403, r.content)

        r = self._client(self.came).post(
            f'/api/entrees/{entree.id}/remplacer-document/',
            {'document_fichier': SimpleUploadedFile(
                'nouveau.pdf', b'%PDF-1.4 nouveau',
            )},
            format='multipart',
        )
        self.assertEqual(r.status_code, 200, r.content)
        entree.refresh_from_db()
        self.assertTrue(entree.document_fichier.name.endswith('nouveau.pdf'))
        historique = HistoriqueJustificatif.objects.filter(
            object_id=entree.id,
        )
        self.assertEqual(historique.count(), 1)
        self.assertEqual(historique.get().remplace_par, self.came)

    def test_api_protegee(self):
        self.assertEqual(self._client().get('/api/types-article/').status_code, 403)

    def test_scanner_et_impressions_qr_respectent_les_permissions(self):
        _, articles = self._entrer(self.type_ordi, 1)
        article = articles[0]
        admin = self._client(self.root)

        scan = admin.get(f'/api/articles/scanner/?code={article.ref_article}')
        self.assertEqual(scan.status_code, 200, scan.content)
        self.assertEqual(scan.data['article']['id'], article.id)
        self.assertEqual(scan.data['article']['qr_code'], article.ref_article)

        autre_entite = Entite.objects.create(
            nom_entite='Agence éloignée', sigle_entite='AE', type_entite='agence',
        )
        demandeur_autre = Utilisateur.objects.create_user(
            'dem-autre', password='x', role='demandeur',
        )
        demandeur_autre.entites.add(autre_entite)
        refuse = self._client(demandeur_autre).get(
            f'/api/articles/scanner/?code={article.ref_article}',
        )
        self.assertEqual(refuse.status_code, 403)

        qr_svg = admin.get(f'/api/articles/{article.id}/qr-svg/')
        self.assertEqual(qr_svg.status_code, 200)
        self.assertEqual(qr_svg['Content-Type'], 'image/svg+xml')

        etiquette = admin.get(f'/api/articles/etiquettes-qr/?ids={article.id}')
        self.assertEqual(etiquette.status_code, 200)
        self.assertEqual(etiquette['Content-Type'], 'application/pdf')
        self.assertTrue(etiquette.content.startswith(b'%PDF-'))
        self.assertTrue(etiquette.content.rstrip().endswith(b'%%EOF'))

    def test_qr_imprime_toujours_la_reference_meme_si_le_champ_qr_est_incoherent(self):
        _, articles = self._entrer(self.type_ordi, 1)
        article = articles[0]
        article.qr_code = 'https://exemple.invalid/article'
        article.save(update_fields=['qr_code'])
        admin = self._client(self.root)

        with patch('inventaire.views.etiquettes.generer_qr_svg', return_value=b'<svg/>') as generer:
            response = admin.get(f'/api/articles/{article.id}/qr-svg/')
        self.assertEqual(response.status_code, 200)
        generer.assert_called_once_with(article.ref_article)

        with patch(
            'inventaire.etiquettes._qr_drawing',
            wraps=etiquettes._qr_drawing,
        ) as dessin_qr:
            response = admin.get(f'/api/articles/etiquettes-qr/?ids={article.id}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(dessin_qr.call_args.args[0], article.ref_article)

    def test_references_came_et_types_par_quantite(self):
        _, articles = self._entrer(self.type_ordi, 2)
        came = self._client(self.came)
        admin = self._client(self.root)
        resultat = came.get(
            f'/api/types-article/{self.type_ordi.id}/references-came/',
        )
        self.assertEqual(resultat.status_code, 200, resultat.content)
        self.assertEqual(
            [reference['ref_article'] for reference in resultat.data['references']],
            [article.ref_article for article in articles],
        )
        sans_references = admin.get(
            f'/api/types-article/{self.type_encre.id}/references-came/',
        )
        self.assertEqual(sans_references.status_code, 200)
        self.assertFalse(sans_references.data['gestion_individuelle'])
        self.assertEqual(sans_references.data['references'], [])

    def test_entite_sigle_obligatoire_et_doublon_normalise_refuse(self):
        admin = self._client(self.root)
        sans_sigle = admin.post('/api/entites/', {
            'nom_entite': 'Nouveau lieu',
            'sigle_entite': '  ',
            'type_entite': 'direction',
        }, format='json')
        self.assertEqual(sans_sigle.status_code, 400)
        self.assertIn('sigle_entite', sans_sigle.data)

        doublon = admin.post('/api/entites/', {
            'nom_entite': '  direction   test ',
            'sigle_entite': ' dt ',
            'type_entite': 'direction',
        }, format='json')
        self.assertEqual(doublon.status_code, 400)

        autre_service = admin.post('/api/entites/', {
            'nom_entite': 'Direction Test',
            'sigle_entite': 'INFO',
            'type_entite': 'direction',
        }, format='json')
        self.assertEqual(autre_service.status_code, 201, autre_service.content)

    def test_impressions_detail_entree_et_bon_sortie(self):
        entree = self._entree('ENT-IMPRESSION')
        services.enregistrer_ligne_entree(entree, self.type_encre, 3, self.came)
        bon = self._bs([(self.type_encre, 2)])
        client = self._client(self.root)

        for ressource, identifiant in (
            ('entrees', entree.id),
            ('bons-sortie', bon.id),
        ):
            pdf = client.get(f'/api/{ressource}/{identifiant}/imprimer-pdf/')
            self.assertEqual(pdf.status_code, 200, pdf.content)
            self.assertEqual(pdf['Content-Type'], 'application/pdf')
            self.assertTrue(pdf.content.startswith(b'%PDF-'))
            self.assertTrue(pdf.content.rstrip().endswith(b'%%EOF'))
            excel = client.get(f'/api/{ressource}/{identifiant}/imprimer-excel/')
            self.assertEqual(excel.status_code, 200, excel.content)
            self.assertIn(
                'spreadsheetml',
                excel['Content-Type'],
            )
            classeur = load_workbook(BytesIO(excel.content), data_only=True)
            self.assertTrue(classeur.active.freeze_panes)
            self.assertTrue(classeur.active.auto_filter.ref)
            classeur.close()

    def test_exports_listes_aplatissent_et_respectent_les_filtres(self):
        _, articles = self._entrer(self.type_ordi, 1)
        article = articles[0]
        client = self._client(self.root)

        excel = client.get(
            f'/api/articles/export-excel/?statut=en_stock&search={article.ref_article}',
        )
        self.assertEqual(excel.status_code, 200, excel.content)
        classeur = load_workbook(BytesIO(excel.content), data_only=True)
        feuille = classeur.active
        colonnes = [cell.value for cell in feuille[5]]
        self.assertIn('Référence', colonnes)
        self.assertNotIn('qr_code', colonnes)
        self.assertNotIn('cle_licence', colonnes)
        self.assertEqual(feuille['A6'].value, article.ref_article)
        self.assertEqual(feuille.freeze_panes, 'A6')
        self.assertEqual(feuille.auto_filter.ref, f'A5:{feuille.cell(5, len(colonnes)).column_letter}6')
        classeur.close()

        filtre = client.get(
            f'/api/types-article/export-excel/?categorie={self.categorie.id}&search=Ordinateur',
        )
        self.assertEqual(filtre.status_code, 200, filtre.content)
        classeur = load_workbook(BytesIO(filtre.content), data_only=True)
        valeurs = [row[0] for row in classeur.active.iter_rows(min_row=6, values_only=True)]
        self.assertEqual(valeurs, ['Ordinateur portable'])
        classeur.close()

    def test_export_pdf_liste_est_valide_et_pagine(self):
        from .etiquettes import generer_pdf_export_liste

        pdf = generer_pdf_export_liste(
            'Rapport de test',
            ['Référence', 'Désignation'],
            [
                [f'REF-{index:04d}', f'Équipement administratif numéro {index}']
                for index in range(250)
            ] + [['REF-LONGUE', 'Référence article; ' * 2500]],
        )
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertTrue(pdf.rstrip().endswith(b'%%EOF'))
        self.assertGreaterEqual(len(re.findall(rb'/Type\s*/Page\b', pdf)), 2)

    def test_export_entree_volumineuse_est_aplati_et_pagine(self):
        _, articles = self._entrer(self.type_ordi, 120)
        client = self._client(self.root)

        pdf = client.get('/api/entrees/export-pdf/')
        self.assertEqual(pdf.status_code, 200, pdf.content)
        self.assertTrue(pdf.content.startswith(b'%PDF-'))
        self.assertTrue(pdf.content.rstrip().endswith(b'%%EOF'))
        self.assertGreaterEqual(
            len(re.findall(rb'/Type\s*/Page\b', pdf.content)),
            2,
        )

        excel = client.get('/api/entrees/export-excel/')
        self.assertEqual(excel.status_code, 200, excel.content)
        classeur = load_workbook(BytesIO(excel.content), data_only=True)
        feuille = classeur.active
        colonnes = [cell.value for cell in feuille[5]]
        index_reference = colonnes.index('Référence reçue / suivi') + 1
        references = {
            feuille.cell(row, index_reference).value
            for row in range(6, feuille.max_row + 1)
        }
        self.assertEqual(references, {article.ref_article for article in articles})
        classeur.close()

    def test_export_bon_sortie_presente_une_ligne_par_type(self):
        self._bs([(self.type_ordi, 2), (self.type_encre, 7)])
        excel = self._client(self.root).get('/api/bons-sortie/export-excel/')
        self.assertEqual(excel.status_code, 200, excel.content)
        classeur = load_workbook(BytesIO(excel.content), data_only=True)
        feuille = classeur.active
        colonnes = [cell.value for cell in feuille[5]]
        index_type = colonnes.index('Type d’article') + 1
        valeurs = [
            feuille.cell(row, index_type).value
            for row in range(6, feuille.max_row + 1)
        ]
        self.assertEqual(
            valeurs,
            ['Ordinateur portable', 'Cartouche encre'],
        )
        classeur.close()

    def test_export_mon_stock_reste_limite_a_l_entite_du_demandeur(self):
        autre_entite = Entite.objects.create(
            nom_entite='Agence non autorisée', sigle_entite='ANA', type_entite='agence',
        )
        excel = self._client(self.demandeur).get('/api/mon-stock/export-excel/')
        self.assertEqual(excel.status_code, 200, excel.content)
        classeur = load_workbook(BytesIO(excel.content), data_only=True)
        lignes = list(classeur.active.iter_rows(min_row=6, values_only=True))
        contenu = repr(lignes)
        self.assertIn(self.entite.nom_entite, contenu)
        self.assertNotIn(autre_entite.nom_entite, contenu)
        classeur.close()
        pdf = self._client(self.demandeur).get('/api/mon-stock/export-pdf/')
        self.assertEqual(pdf.status_code, 200, pdf.content)
        self.assertTrue(pdf.content.startswith(b'%PDF-'))
        self.assertTrue(pdf.content.rstrip().endswith(b'%%EOF'))

    def test_exports_appliquent_les_droits_et_masquent_les_decisions_privees(self):
        _, articles = self._entrer(self.type_ordi, 1)
        article = articles[0]
        demandeur_excel = self._client(self.demandeur).get('/api/articles/export-excel/')
        self.assertEqual(demandeur_excel.status_code, 200, demandeur_excel.content)
        classeur = load_workbook(BytesIO(demandeur_excel.content), data_only=True)
        self.assertNotIn(article.ref_article, [
            row[0] for row in classeur.active.iter_rows(min_row=6, values_only=True)
        ])
        classeur.close()

        dossier = Reparation.objects.create(
            ref_reparation='REP-EXPORT',
            article=article,
            motif='Panne de test',
            envoyee_par=self.demandeur,
            decision='remplacer',
            decision_raisons='Décision interne non partagée',
        )
        admin_excel = self._client(self.root).get('/api/reparations/export-excel/')
        self.assertEqual(admin_excel.status_code, 200, admin_excel.content)
        classeur = load_workbook(BytesIO(admin_excel.content), data_only=True)
        feuille = classeur.active
        colonnes = {cell.value: cell.column for cell in feuille[5]}
        self.assertIn(feuille.cell(6, colonnes['Décision']).value, (None, ''))
        self.assertIn(feuille.cell(6, colonnes['Raisons de la décision']).value, (None, ''))
        classeur.close()

        maintenance = Utilisateur.objects.create_user(
            'maintenance-export', password='x', role='agent_maintenance',
        )
        maintenance_excel = self._client(maintenance).get('/api/reparations/export-excel/')
        self.assertEqual(maintenance_excel.status_code, 200, maintenance_excel.content)
        classeur = load_workbook(BytesIO(maintenance_excel.content), data_only=True)
        feuille = classeur.active
        colonnes = {cell.value: cell.column for cell in feuille[5]}
        self.assertEqual(feuille.cell(6, colonnes['Décision']).value, 'Remplacer')
        self.assertEqual(
            feuille.cell(6, colonnes['Raisons de la décision']).value,
            dossier.decision_raisons,
        )
        classeur.close()

    def test_televersement_justificatif_entree_autorise_dsid_came_admin(self):
        for utilisateur, reference in (
            (self.dsid, 'ENT-JUSTIF-DSID'),
            (self.came, 'ENT-JUSTIF-CAME'),
            (self.root, 'ENT-JUSTIF-ADMIN'),
        ):
            entree = self._entree(reference)
            fichier_entree = SimpleUploadedFile(
                f'{reference}.pdf', b'%PDF-1.4 contenu',
                content_type='application/pdf',
            )
            response = self._client(utilisateur).post(
                f'/api/entrees/{entree.id}/televerser-document/',
                {'document_fichier': fichier_entree},
                format='multipart',
            )
            self.assertEqual(response.status_code, 200, response.content)

        bon = self._bs([(self.type_encre, 1)])
        autre_demandeur = Utilisateur.objects.create_user(
            'dem-autre-justif', password='x', role='demandeur',
        )
        fichier_bon = SimpleUploadedFile(
            'bon.pdf', b'%PDF-1.4 contenu', content_type='application/pdf',
        )
        self.assertEqual(
            self._client(autre_demandeur).post(
                f'/api/bons-sortie/{bon.id}/televerser-document/',
                {'document_fichier': fichier_bon},
                format='multipart',
            ).status_code,
            404,
        )

    def test_mouvements_exposent_la_cible_et_la_trace_des_refus(self):
        self._entrer(self.type_encre, 10)
        bs = self._bs([(self.type_encre, 5)], soumettre=True, preparer=False)
        ligne = bs.lignes.get()
        services.decider_ligne_dsid(ligne, self.dsid, 0, motif='Stock réservé')
        c = self._client(self.demandeur)

        mouvements = self._client(self.dsid).get('/api/mouvements/').data
        mouvements = mouvements['results'] if isinstance(mouvements, dict) else mouvements
        entree = next(m for m in mouvements if m['type_mouvement'] == 'entree')
        self.assertEqual(entree['cible'], 'Cartouche encre')

        interventions = c.get('/api/interventions/').data
        interventions = interventions['results'] if isinstance(interventions, dict) else interventions
        self.assertEqual(len(interventions), 1)
        decision = interventions[0]
        self.assertEqual((decision['role_intervention'], decision['quantite_decidee']), ('decision_dsid', 0))
        self.assertEqual(decision['motif'], 'Stock réservé')
        self.assertEqual(decision['bon_reference'], bs.reference_bs)
        self.assertEqual(decision['article_nom'], 'Cartouche encre')

        # Une autre entité ne voit pas ces refus ; l'auditeur voit tout.
        entite_b = Entite.objects.create(nom_entite='Direction B', sigle_entite='DB', type_entite='direction')
        autre = Utilisateur.objects.create_user('dem-b', password='x', role='demandeur')
        autre.entites.add(entite_b)
        c_autre = self._client(autre)
        self.assertEqual(c_autre.get('/api/interventions/').data, [])
        auditeur = Utilisateur.objects.create_user('aud', password='x', role='auditeur')
        c_aud = self._client(auditeur)
        interventions = c_aud.get('/api/interventions/').data
        interventions = interventions['results'] if isinstance(interventions, dict) else interventions
        self.assertEqual(len(interventions), 1)

    def test_sortie_visible_par_toute_entite_demandeuse(self):
        self._entrer(self.type_encre, 10)
        sortie = self._sortir(self._valide([(self.type_encre, 4)]))
        collegue = Utilisateur.objects.create_user('dem-collegue', password='x', role='demandeur')
        collegue.entites.add(self.entite)
        liste = self._client(collegue).get('/api/sorties/').data
        liste = liste['results'] if isinstance(liste, dict) else liste
        self.assertEqual([s['id'] for s in liste], [sortie.id])

    def test_demandeur_ne_voit_pas_le_stock_general(self):
        self._entrer(self.type_encre, 5)
        dem = self._client(self.demandeur)
        self.assertEqual(dem.get(f'/api/types-article/{self.type_encre.id}/stock/').status_code, 403)
        types = dem.get('/api/types-article/').data
        types = types['results'] if isinstance(types, dict) else types
        self.assertTrue(types)
        self.assertTrue(all('quantite_stock' not in t for t in types))
        # Un agent habilité conserve l'accès au stock général.
        self.assertEqual(
            self._client(self.dsid).get(f'/api/types-article/{self.type_encre.id}/stock/').status_code,
            200,
        )

    def test_utilisateur_desactive_refuse(self):
        self.dsid.actif = False
        self.dsid.save()
        c = APIClient()
        self.assertTrue(c.login(username='dsid', password='x') is False)

    def test_workflow_complet_via_api(self):
        self._entrer(self.type_encre, 20)
        self._entrer(self.type_ordi, 5)
        dem = self._client(self.demandeur)
        dsid = self._client(self.dsid)
        autorite = self._client(self.autorite)
        dca = self._client(self.dca)
        came = self._client(self.came)

        r = dem.post('/api/bons-sortie/', {'reference_bs': 'BS-API', 'date_bs': '2026-10-10',
                                            'entite': self.entite.id, 'statut': 'valide'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data['statut'], 'brouillon')
        bs_id = r.data['id']
        for t, q in ((self.type_encre, 10), (self.type_ordi, 2)):
            r = dem.post(f'/api/bons-sortie/{bs_id}/ajouter_ligne/', {'type_article': t.id, 'quantite_demandee': q}, format='json')
            self.assertEqual(r.status_code, 201, r.content)

        r = dem.post(f'/api/bons-sortie/{bs_id}/soumettre/')
        self.assertEqual((r.status_code, r.data['statut']), (200, 'en_attente_decision_dsid'))
        self.assertEqual(dem.post(f'/api/bons-sortie/{bs_id}/ajouter_ligne/',
                                  {'type_article': self.type_encre.id, 'quantite_demandee': 1}, format='json').status_code, 400)
        self.assertEqual(dem.patch(f'/api/bons-sortie/{bs_id}/', {'document': 'x'}, format='json').status_code, 400)

        # Le DSID fixe d'abord la quantité autorisée sur chaque ligne (motif si réduite).
        l_encre, l_ordi = LigneBSortie.objects.filter(bon_sortie_id=bs_id).order_by('id')
        self.assertEqual(autorite.post(f'/api/lignes-bsortie/{l_encre.id}/decider/', {'quantite': 7}, format='json').status_code, 404)
        self.assertEqual(dem.post(f'/api/lignes-bsortie/{l_encre.id}/decider/', {'quantite': 7}, format='json').status_code, 403)
        self.assertEqual(dsid.post(f'/api/lignes-bsortie/{l_encre.id}/decider/', {'quantite': 7}, format='json').status_code, 400)  # motif obligatoire
        r = dsid.post(f'/api/lignes-bsortie/{l_encre.id}/decider/', {'quantite': 7, 'motif': 'stock limité'}, format='json')
        self.assertEqual((r.status_code, r.data['etat_ligne'], r.data['quantite_autorisee']), (200, 'autorisee', 7))
        self.assertEqual(dem.post(f'/api/bons-sortie/{bs_id}/choisir_autorite/', {'autorite': 'dg'}, format='json').status_code, 403)
        self.assertEqual(dsid.post(f'/api/bons-sortie/{bs_id}/choisir_autorite/', {'autorite': 'dg'}, format='json').status_code, 400)  # toutes les lignes pas décidées
        self.assertEqual(dsid.post(f'/api/lignes-bsortie/{l_ordi.id}/decider/', {'quantite': 2}, format='json').status_code, 200)

        # Le DSID choisit ensuite une seule autorité pour tout le bon.
        self.assertEqual(autorite.post(f'/api/bons-sortie/{bs_id}/choisir_autorite/', {'autorite': 'dg'}, format='json').status_code, 403)
        r = dsid.post(f'/api/bons-sortie/{bs_id}/choisir_autorite/', {'autorite': 'directeur_dsid'}, format='json')
        self.assertEqual((r.status_code, r.data['statut'], r.data['autorite_choisie']), (200, 'en_attente_autorisation', 'directeur_dsid'))
        self.assertEqual(r.data['autorite_choisie_par'], self.dsid.id)
        self.assertIsNotNone(r.data['autorite_choisie_le'])
        self.assertEqual(dsid.post(f'/api/bons-sortie/{bs_id}/choisir_autorite/', {'autorite': 'dg'}, format='json').status_code, 400)

        self.assertEqual(dem.post(f'/api/lignes-bsortie/{l_encre.id}/autoriser/', {'quantite': 7}, format='json').status_code, 403)
        self.assertEqual(dca.post(f'/api/lignes-bsortie/{l_encre.id}/autoriser/', {'quantite': 7}, format='json').status_code, 404)
        self.assertEqual(self._client(self.dg).post(f'/api/lignes-bsortie/{l_encre.id}/autoriser/', {'quantite': 7}, format='json').status_code, 404)
        self.assertEqual(autorite.post(f'/api/lignes-bsortie/{l_encre.id}/autoriser/', {'quantite': 10, 'motif': 'je préfère'}, format='json').status_code, 400)
        r = autorite.post(f'/api/lignes-bsortie/{l_encre.id}/autoriser/', {'quantite': 7}, format='json')
        self.assertEqual((r.status_code, r.data['etat_ligne'], r.data['quantite_validee']), (200, 'validee', 7))
        r = autorite.post(f'/api/lignes-bsortie/{l_ordi.id}/autoriser/', {'quantite': 0, 'motif': 'refus'}, format='json')
        self.assertEqual(r.data['etat_ligne'], 'rejetee')
        self.assertEqual(autorite.get(f'/api/bons-sortie/{bs_id}/').data['statut'], 'valide')

        s = dsid.get(f'/api/types-article/{self.type_encre.id}/stock/').data
        self.assertEqual((s['quantite_stock'], s['quantite_reservee'], s['stock_disponible_pour_autorisation']), (20, 7, 13))
        corps = {'bon_sortie': bs_id, 'date_sortie': '2026-10-11', 'livraisons': json.dumps([{'ligne_bsortie': l_encre.id, 'quantite_livree': 5}])}
        self.assertEqual(dca.post('/api/sorties/effectuer/', corps, format='json').status_code, 403)
        r = came.post('/api/sorties/effectuer/', corps, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data['quantite'], 5)
        sortie_id = r.data['id']
        preuve = SimpleUploadedFile('preuve.pdf', b'%PDF-1.4 preuve', content_type='application/pdf')
        self.assertEqual(came.post(f'/api/sorties/{sortie_id}/televerser-preuve/', {'document_livraison': preuve}, format='multipart').status_code, 200)
        bon_physique = came.get(f'/api/sorties/{sortie_id}/bon-physique/')
        self.assertEqual(bon_physique.status_code, 200)
        self.assertTrue(bon_physique.content.startswith(b'%PDF-'))
        self.assertTrue(bon_physique.content.rstrip().endswith(b'%%EOF'))
        s = came.get(f'/api/types-article/{self.type_encre.id}/stock/').data
        self.assertEqual((s['quantite_stock'], s['quantite_reservee']), (15, 2))
        self.assertEqual(came.post('/api/sorties/effectuer/', corps, format='json').status_code, 400)

        iv = came.get(f'/api/interventions/?ligne_bsortie={l_encre.id}').data
        iv = iv['results'] if isinstance(iv, dict) else iv
        self.assertEqual([i['role_intervention'] for i in iv], ['autorisation', 'decision_dsid'])
        self.assertEqual(iv[0]['utilisateur'], self.autorite.id)
        self.assertEqual(iv[1]['utilisateur'], self.dsid.id)
        mv = came.get(f'/api/mouvements/?type_mouvement=sortie&entite={self.entite.id}').data
        mv = mv['results'] if isinstance(mv, dict) else mv
        self.assertEqual(len(mv), 1)
        self.assertEqual(mv[0]['sortie_id'], sortie_id)
        self.assertTrue(mv[0]['preuve_disponible'])

    def test_api_came_choisit_les_references_physiques(self):
        _, articles = self._entrer(self.type_ordi, 3)
        bs = self._valide([(self.type_ordi, 2)])
        came = self._client(self.came)
        options = came.get(f'/api/sorties/options/?bon_sortie={bs.id}')
        self.assertEqual(options.status_code, 200, options.content)
        ligne = options.data['lignes'][0]
        self.assertTrue(ligne['gestion_individuelle'])
        self.assertEqual({a['id'] for a in ligne['articles_disponibles']}, {a.id for a in articles})
        r = came.post('/api/sorties/effectuer/', {
            'bon_sortie': bs.id,
            'date_sortie': '2026-11-16',
            'livraisons': [{
                'ligne_bsortie': ligne['ligne_bsortie'],
                'quantite_livree': 2,
                'articles_ids': [articles[0].id, articles[2].id],
            }],
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        sortie = Sortie.objects.get(pk=r.data['id'])
        self.assertEqual(set(sortie.articles.values_list('id', flat=True)), {articles[0].id, articles[2].id})

    def test_effectuer_bs_non_valide_refuse(self):
        self._entrer(self.type_encre, 5)
        bs = self._bs([(self.type_encre, 5)], soumettre=True)
        r = self._client(self.came).post('/api/sorties/effectuer/', {'bon_sortie': bs.id, 'date_sortie': '2026-10-11', 'document_livraison': SimpleUploadedFile('preuve.pdf', b'%PDF-1.4 preuve', content_type='application/pdf')}, format='multipart')
        self.assertEqual(r.status_code, 400)

    def test_pas_de_creation_directe_de_sortie_ni_mouvement_ni_article(self):
        c = self._client(self.root)
        for url in ('/api/sorties/', '/api/mouvements/', '/api/articles/', '/api/interventions/'):
            self.assertEqual(c.post(url, {}, format='json').status_code, 405, url)

    def test_ligne_bsortie_non_modifiable_directement(self):
        bs = self._bs([(self.type_encre, 5)])
        c = self._client(self.root)
        self.assertEqual(c.patch(f'/api/lignes-bsortie/{bs.lignes.get().id}/', {'etat_ligne': 'validee'}, format='json').status_code, 405)

    def test_entree_via_api_fournisseur_obligatoire_et_lignes(self):
        c = self._client(self.dsid)
        base = {'date_entree': '2026-10-10', 'ref_entree': 'E-API', 'origine': 'achat'}
        self.assertEqual(c.post('/api/entrees/', base, format='json').status_code, 400)  # sans fournisseur
        r = c.post('/api/entrees/', {**base, 'fournisseur': self.fournisseur.id}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        eid = r.data['id']
        self.assertEqual(r.data['statut'], 'en_attente_reception')
        # Le DSID peut déposer le justificatif, mais ne peut pas le remplacer.
        fichier_dsid = SimpleUploadedFile('entree_dsid.pdf', b'%PDF-1.4 preuve', content_type='application/pdf')
        self.assertEqual(
            c.post(
                f'/api/entrees/{eid}/televerser-document/',
                {'document_fichier': fichier_dsid}, format='multipart',
            ).status_code,
            200,
        )
        fichier_second_depot = SimpleUploadedFile(
            'entree_remplacement.pdf', b'%PDF-1.4 autre preuve',
            content_type='application/pdf',
        )
        second_depot = c.post(
            f'/api/entrees/{eid}/televerser-document/',
            {'document_fichier': fichier_second_depot}, format='multipart',
        )
        self.assertEqual(second_depot.status_code, 400, second_depot.content)
        c_came = self._client(self.came)

        # Les lignes sont théoriques : aucun stock n'est crédité avant la confirmation CAME.
        r1 = c.post(f'/api/entrees/{eid}/ajouter_ligne/', {'type_article': self.type_ordi.id, 'quantite': 3}, format='json')
        self.assertEqual((r1.status_code, r1.data['statut_entree']), (201, 'en_attente_reception'))
        r2 = c.post(f'/api/entrees/{eid}/ajouter_ligne/', {'type_article': self.type_encre.id, 'quantite': 50}, format='json')
        self.assertEqual(r2.status_code, 201)
        self.type_ordi.refresh_from_db(); self.type_encre.refresh_from_db()
        self.assertEqual((self.type_ordi.quantite_stock, self.type_encre.quantite_stock), (0, 0))
        self.assertFalse(Article.objects.filter(type_article=self.type_ordi).exists())

        # Seul le CAME confirme, ligne par ligne, les quantités réellement reçues.
        receptions = {'receptions': [
            {'ligne': r1.data['ligne_id'], 'quantite_recue': 2, 'articles': [
                {'ref_article': 'ORD-API-1', 'num_serie': 'SN-1'},
                {'ref_article': 'ORD-API-2'},
            ]},
            {'ligne': r2.data['ligne_id'], 'quantite_recue': 50},
        ]}
        self.assertEqual(c.post(f'/api/entrees/{eid}/confirmer_reception/', receptions, format='json').status_code, 403)
        r = c_came.post(f'/api/entrees/{eid}/confirmer_reception/', receptions, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['statut'], 'receptionnee')
        self.assertTrue(r.data['reception_partielle'])
        self.assertEqual(r.data['reception_confirmee_par'], self.came.id)
        self.type_ordi.refresh_from_db(); self.type_encre.refresh_from_db()
        self.assertEqual((self.type_ordi.quantite_stock, self.type_encre.quantite_stock), (2, 50))
        self.assertEqual(Article.objects.filter(type_article=self.type_ordi).count(), 2)
        # Une réception ne peut être confirmée deux fois.
        self.assertEqual(c_came.post(f'/api/entrees/{eid}/confirmer_reception/', receptions, format='json').status_code, 400)
        self.assertEqual(c.delete(f'/api/entrees/{eid}/').status_code, 405, "jamais de suppression d'une entrée")

    def test_referentiels_unicite_via_api(self):
        # DSID consulte les référentiels mais ne peut pas les administrer.
        c_dsid = self._client(self.dsid)
        self.assertEqual(c_dsid.post('/api/categories/', {'nom_categorie': 'Autre'}, format='json').status_code, 403)
        self.assertEqual(c_dsid.post('/api/types-article/', {'nom_type_article': 'Autre', 'categorie': self.categorie.id}, format='json').status_code, 403)
        self.assertEqual(c_dsid.post('/api/entites/', {'nom_entite': 'Autre', 'sigle_entite': 'AUT', 'type_entite': 'agence'}, format='json').status_code, 403)
        self.assertEqual(c_dsid.post('/api/fournisseurs/', {'nom_fournisseur': 'Autre'}, format='json').status_code, 403)

        # L'administrateur peut créer et reçoit les erreurs de validation d'unicité.
        c_admin = self._client(self.root)
        self.assertEqual(c_admin.post('/api/categories/', {'nom_categorie': 'Informatique'}, format='json').status_code, 400)
        r = c_admin.post('/api/types-article/', {'nom_type_article': 'Ordinateur portable', 'categorie': self.categorie.id}, format='json')
        self.assertEqual(r.status_code, 400)
        r = c_admin.post('/api/entites/', {'nom_entite': 'Agence Tsaralalana', 'sigle_entite': '10102', 'type_entite': 'agence'}, format='json')
        self.assertEqual(r.status_code, 201)
        r = c_admin.post('/api/fournisseurs/', {'nom_fournisseur': 'Nouveau'}, format='json')
        self.assertEqual(r.status_code, 201)

    def test_suppression_d_un_element_utilise_est_refusee_proprement(self):
        r = self._client(self.root).delete(f'/api/categories/{self.categorie.id}/')
        self.assertEqual(r.status_code, 409)

    def test_quantite_stock_non_modifiable_par_api(self):
        c = self._client(self.root)
        c.patch(f'/api/types-article/{self.type_encre.id}/', {'quantite_stock': 999}, format='json')
        self.type_encre.refresh_from_db()
        self.assertEqual(self.type_encre.quantite_stock, 0)

    def test_api_cloture_exige_le_justificatif_signe(self):
        self._entrer(self.type_encre, 10)
        bs = self._valide([(self.type_encre, 5)])
        self._sortir(bs, {bs.lignes.get().id: 3})
        came = self._client(self.came)

        detail = came.get(f'/api/bons-sortie/{bs.id}/').data
        self.assertEqual(detail['statut'], 'partiellement_sorti')
        self.assertEqual(len(detail['preuves_manquantes']), 1)

        r = came.post(
            '/api/sorties/cloturer-reliquat/',
            {'bon_sortie': bs.id, 'motif': 'Reliquat non livré.'},
            format='json',
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn('justificatif', r.data['erreur'])
        bs.refresh_from_db()
        self.assertEqual(bs.statut, 'partiellement_sorti')

        sortie = bs.sorties.get()
        sortie.document_livraison = 'documents/livraisons/preuve.pdf'
        sortie.save(update_fields=['document_livraison'])
        detail = came.get(f'/api/bons-sortie/{bs.id}/').data
        self.assertEqual(detail['preuves_manquantes'], [])

        r = came.post(
            '/api/sorties/cloturer-reliquat/',
            {'bon_sortie': bs.id, 'motif': 'Reliquat non livré.'},
            format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['statut'], 'cloture')


# =====================================================================
# LOT 4 : réception physique, maintenance, licences, stock du demandeur
# =====================================================================
class Lot4Tests(BaseTest):

    def setUp(self):
        super().setUp()
        self.maintenance = Utilisateur.objects.create_user(
            'maint', password='x', role='agent_maintenance',
        )

    def _client(self, user=None):
        c = APIClient()
        if user:
            c.force_authenticate(user)
        return c

    def test_reception_ligne_par_ligne(self):
        entree = self._entree('REC-1')
        l1 = services.ajouter_ligne_entree_en_attente(entree, self.type_encre, 10)
        l2 = services.ajouter_ligne_entree_en_attente(entree, self.type_ordi, 2)
        self.type_encre.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual((self.type_encre.quantite_stock, self.type_ordi.quantite_stock), (0, 0))

        with self.assertRaises(PermissionDenied):
            services.confirmer_reception_entree(entree, self.dsid, {l1.id: 10, l2.id: 2})
        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree, self.came, {l1.id: 10})
        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree, self.came, {l1.id: 11, l2.id: 2})
        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree, self.came, {l1.id: 0, l2.id: 0})

        entree = services.confirmer_reception_entree(entree, self.came, {
            l1.id: 8,
            l2.id: {'quantite_recue': 1, 'articles': [{'ref_article': 'ORD-REC-1'}]},
        })
        l1.refresh_from_db(); l2.refresh_from_db()
        entree.refresh_from_db()
        self.type_encre.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual((l1.quantite_recue, l2.quantite_recue), (8, 1))
        self.assertEqual((self.type_encre.quantite_stock, self.type_ordi.quantite_stock), (8, 1))
        self.assertEqual(Article.objects.filter(type_article=self.type_ordi, ligne_entree=l2).count(), 1)
        self.assertEqual((entree.statut, entree.reception_confirmee_par), ('receptionnee', self.came))
        self.assertTrue(entree.reception_confirmee_le)
        self.assertEqual(Mouvement.objects.filter(type_mouvement='entree', operation_ref='ENT-REC-1-L%d' % l1.id).count(), 1)
        self.assertEqual(Mouvement.objects.filter(type_mouvement='entree', operation_ref='ENT-REC-1-L%d' % l2.id).count(), 1)

        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree, self.came, {l1.id: 8, l2.id: 1})
        with self.assertRaises(ValidationError):
            services.ajouter_ligne_entree_en_attente(entree, self.type_encre, 1)

    def test_reception_partielle_identifiee_10_attendus_2_recus(self):
        """Scénario du cahier des charges : 10 attendus, seuls 2 exemplaires identifiés."""
        entree = self._entree('REC-PARTIEL')
        ligne = services.ajouter_ligne_entree_en_attente(entree, self.type_ordi, 10)
        entree = services.confirmer_reception_entree(entree, self.came, {
            ligne.id: {'quantite_recue': 2, 'articles': [
                {'ref_article': 'PC-001', 'num_serie': 'SN-001'},
                {'ref_article': 'PC-002'},
            ]},
        })
        ligne.refresh_from_db()
        entree.refresh_from_db()
        self.type_ordi.refresh_from_db()
        self.assertEqual((ligne.quantite, ligne.quantite_recue), (10, 2), "la ligne conserve la quantité attendue")
        self.assertEqual((entree.statut, entree.reception_confirmee_par), ('receptionnee', self.came))
        self.assertEqual(self.type_ordi.quantite_stock, 2, "seuls les exemplaires reçus entrent en stock")
        articles = Article.objects.filter(type_article=self.type_ordi, ligne_entree=ligne).order_by('id')
        self.assertEqual(
            [(a.ref_article, a.qr_code, a.num_serie) for a in articles],
            [('PC-001', 'PC-001', 'SN-001'), ('PC-002', 'PC-002', None)],
        )
        ref = f'ENT-REC-PARTIEL-L{ligne.id}'
        self.assertEqual(Mouvement.objects.filter(operation_ref=ref).count(), 2)

        # Sans identités fournies, une réception individuelle est refusée.
        entree2 = self._entree('REC-PARTIEL-2')
        ligne2 = services.ajouter_ligne_entree_en_attente(entree2, self.type_ordi, 2)
        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree2, self.came, {ligne2.id: 2})
        # Identités en double ou réutilisées : refusées avant toute écriture.
        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree2, self.came, {ligne2.id: {
                'quantite_recue': 2,
                'articles': [{'ref_article': 'X-1'}, {'ref_article': 'X-1'}],
            }})
        with self.assertRaises(ValidationError):
            services.confirmer_reception_entree(entree2, self.came, {ligne2.id: {
                'quantite_recue': 2,
                'articles': [{'ref_article': 'PC-001'}, {'ref_article': 'X-2'}],
            }})
        entree2.refresh_from_db()
        self.assertEqual(entree2.statut, 'en_attente_reception')

    def test_justificatif_de_sortie_d_un_materiel_repare(self):
        self._entrer(self.type_ordi, 1)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()
        c_came = self._client(self.came)
        c_maint = self._client(self.maintenance)
        r = c_came.post('/api/reparations/envoyer/', {'article': article.id, 'motif': 'Panne'}, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        r = self._client(self.demandeur).post(
            '/api/reparations/envoyer/',
            {'article': article.id, 'motif': 'Panne'},
            format='json',
        )
        self.assertEqual(r.status_code, 201, r.content)
        rid = r.data['id']

        def justificatif_pdf():
            return SimpleUploadedFile('sortie.pdf', b'%PDF-1.4 justificatif', content_type='application/pdf')

        self.assertEqual(
            self._client(self.demandeur).post(
                f'/api/reparations/{rid}/televerser-document/',
                {'document_fichier': justificatif_pdf()}, format='multipart',
            ).status_code,
            403,
        )
        r = c_maint.post(
            f'/api/reparations/{rid}/televerser-document/',
            {'document_fichier': justificatif_pdf()}, format='multipart',
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.data['document_present'])
        self.assertEqual(r.data['document_televerse_par_nom'], 'maint')

        # Le demandeur de l'entité suit le dossier et consulte le justificatif.
        dem = self._client(self.demandeur)
        dossiers = dem.get('/api/reparations/').data
        dossiers = dossiers['results'] if isinstance(dossiers, dict) else dossiers
        self.assertEqual([d['id'] for d in dossiers], [rid])
        chemin = Reparation.objects.get(pk=rid).document_fichier.path
        justificatif = dem.get(f'/api/reparations/{rid}/document/')
        self.assertEqual(justificatif.status_code, 200)
        # Consommer le flux libère le fichier sans fermer la connexion de test.
        self.assertTrue(b''.join(justificatif.streaming_content))
        os.remove(chemin)

    def test_remise_au_came_notifie_les_demandeurs_de_l_entite(self):
        self.demandeur.email = 'dem@test.mg'
        self.demandeur.save(update_fields=['email'])
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()

        reparation = services.envoyer_en_reparation(article, self.demandeur, 'Panne')
        services.terminer_reparation(reparation, self.maintenance)
        mail.outbox = []
        services.remettre_en_stock(reparation, self.maintenance, 'Retour au CAME après réparation.')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['dem@test.mg'])
        self.assertIn(article.ref_article, mail.outbox[0].body)
        self.assertIn("ne fait plus partie", mail.outbox[0].body)

        # Un article du stock CAME n'appartient à aucune entité : aucune notification.
        stock = Article.objects.filter(type_article=self.type_ordi, statut='en_stock').first()
        autre = services.envoyer_en_reparation(stock, self.came, 'Entretien')
        services.terminer_reparation(autre, self.maintenance)
        services.remettre_en_stock(autre, self.maintenance, 'Retour au CAME après entretien.')
        self.assertEqual(len(mail.outbox), 1)

    def test_cycle_reparation(self):
        _, articles = self._entrer(self.type_ordi, 2)
        article = articles[0]

        with self.assertRaises(ValidationError):
            # Un demandeur ne peut envoyer en réparation qu'un article de son entité.
            services.envoyer_en_reparation(article, self.demandeur, 'Écran cassé')
        with self.assertRaises(PermissionDenied):
            # L'agent de maintenance ne crée pas de dossier : il le répare.
            services.envoyer_en_reparation(article, self.maintenance, 'Test')
        with self.assertRaises(ValidationError):
            services.envoyer_en_reparation(article, self.came, '   ')

        rep = services.envoyer_en_reparation(article, self.came, 'Écran cassé', 'Atelier Test')
        article.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual((rep.etat, rep.envoyee_par, rep.prestataire), ('en_cours', self.came, 'Atelier Test'))
        self.assertEqual((article.statut, self.type_ordi.quantite_stock), ('en_reparation', 1))
        self.assertTrue(Mouvement.objects.filter(
            type_mouvement='reparation', article=article, operation_ref=rep.ref_reparation).exists())

        with self.assertRaises(ValidationError):
            services.envoyer_en_reparation(article, self.came, 'Deuxième envoi')
        with self.assertRaises(ValidationError):
            services.remettre_en_stock(rep, self.maintenance)

        rep = services.terminer_reparation(rep, self.maintenance, 'Carte mère changée')
        self.assertEqual((rep.etat, rep.terminee_par), ('terminee', self.maintenance))
        self.assertTrue(rep.date_retour)
        self.assertIn('Carte mère changée', rep.commentaire)
        with self.assertRaises(ValidationError):
            services.terminer_reparation(rep, self.maintenance)

        rep = services.remettre_en_stock(rep, self.maintenance, 'Réintégration au stock CAME.')
        article.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual((rep.etat, article.statut, article.entite_actuelle_id), ('remise_en_stock', 'en_stock', None))
        self.assertEqual(self.type_ordi.quantite_stock, 2)
        self.assertTrue(Mouvement.objects.filter(
            type_mouvement='reintegration', article=article, operation_ref=rep.ref_reparation).exists())
        with self.assertRaises(ValidationError):
            services.remettre_en_stock(rep, self.maintenance)

        # Le CAME peut envoyer un article en réparation, mais ne peut pas clôturer.
        rep_came = services.envoyer_en_reparation(articles[1], self.came, 'Clavier HS')
        self.assertEqual(rep_came.etat, 'en_cours')
        with self.assertRaises(PermissionDenied):
            services.terminer_reparation(rep_came, self.came)
        # Seuls les articles individualisés sont concernés.
        ligne_fausse = LigneEntree.objects.create(
            entree=self._entree(), type_article=self.type_encre, quantite=1,
        )
        faux = Article.objects.create(
            ref_article='FAUX-1', type_article=self.type_encre, ligne_entree=ligne_fausse,
        )
        with self.assertRaises(ValidationError):
            services.envoyer_en_reparation(faux, self.came, 'Test')

    def test_reparation_d_un_article_detenu_puis_retour_came(self):
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 1)

        rep = services.envoyer_en_reparation(article, self.demandeur, 'Écran cassé')
        rep.refresh_from_db(); article.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual(rep.entite_origine, self.entite)
        self.assertEqual((article.statut, article.entite_actuelle_id), ('en_reparation', None))
        self.assertEqual(self.type_ordi.quantite_stock, 1, "le stock CAME ne doit pas être décrémenté deux fois")
        self.assertTrue(Mouvement.objects.filter(
            type_mouvement='reparation', article=article, entite=self.entite,
            operation_ref=rep.ref_reparation,
        ).exists())

        rep = services.terminer_reparation(rep, self.maintenance)
        rep = services.remettre_en_stock(rep, self.maintenance, 'Réintégration au stock CAME.')
        article.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual((rep.etat, article.statut, article.entite_actuelle_id), ('remise_en_stock', 'en_stock', None))
        self.assertEqual(self.type_ordi.quantite_stock, 2)

    def test_reprise_directe_par_l_entite_est_tracee(self):
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()

        rep = services.envoyer_en_reparation(article, self.demandeur, 'Batterie HS')
        rep = services.terminer_reparation(rep, self.maintenance, 'Batterie remplacée')
        rep = services.restituer_a_entite(rep, self.maintenance, 'Reprise directe par l’entité.')
        article.refresh_from_db(); self.type_ordi.refresh_from_db()
        self.assertEqual((rep.etat, article.statut, article.entite_actuelle_id), ('restituee_entite', 'sorti', self.entite.id))
        self.assertEqual(self.type_ordi.quantite_stock, 1)
        self.assertEqual(rep.restituee_par, self.maintenance)
        self.assertTrue(rep.date_restitution)
        self.assertTrue(Mouvement.objects.filter(
            type_mouvement='restitution', article=article, entite=self.entite,
            operation_ref=rep.ref_reparation,
        ).exists())

        _, articles = self._entrer(self.type_ordi, 1)
        rep_came = services.envoyer_en_reparation(articles[0], self.came, 'Clavier HS')
        rep_came = services.terminer_reparation(rep_came, self.maintenance)
        with self.assertRaises(ValidationError):
            services.restituer_a_entite(rep_came, self.maintenance)
        rep_came.refresh_from_db()
        self.assertEqual(rep_came.etat, 'terminee')
        rep_came = services.remettre_en_stock(rep_came, self.maintenance, 'Réintégration au stock CAME.')
        self.assertEqual(rep_came.etat, 'remise_en_stock')

    def test_api_reparation_et_reprise_directe(self):
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()

        c_came = self._client(self.came)
        c_maint = self._client(self.maintenance)
        r = c_came.post('/api/reparations/envoyer/', {
            'article': article.id, 'motif': 'Écran cassé',
        }, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        r = self._client(self.demandeur).post('/api/reparations/envoyer/', {
            'article': article.id, 'motif': 'Écran cassé',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data['entite_origine'], self.entite.id)
        self.assertEqual(r.data['entite_origine_nom'], 'Direction Test')
        rid = r.data['id']

        r = c_maint.post(f'/api/reparations/{rid}/terminer/', {'commentaire': 'OK'}, format='json')
        self.assertEqual((r.status_code, r.data['etat']), (200, 'terminee'))
        r = c_maint.post(
            f'/api/reparations/{rid}/restituer-entite/',
            {'motif': 'Reprise directe après réparation.'}, format='json',
        )
        self.assertEqual((r.status_code, r.data['etat']), (200, 'restituee_entite'), r.content)
        self.assertEqual(r.data['restituee_par_nom'], 'maint')
        self.assertTrue(r.data['date_restitution'])
        self.assertTrue(r.data['document_present'])
        self.assertEqual(r.data['motif_retour'], 'Reprise directe après réparation.')
        self.assertEqual(
            self._client(self.demandeur).post(
                f'/api/reparations/{rid}/restituer-entite/',
                {'motif': 'Test'}, format='json',
            ).status_code,
            403,
        )

    def test_api_reparations_et_mon_stock(self):
        _, articles = self._entrer(self.type_ordi, 3)
        self._entrer(self.type_encre, 20)
        bs = self._valide([(self.type_encre, 5), (self.type_ordi, 1)])
        sortie = self._sortir(bs)
        article_sorti = sortie.articles.get()
        article_sorti.refresh_from_db()
        self.assertEqual((article_sorti.statut, article_sorti.entite_actuelle), ('sorti', self.entite))

        c_dem = self._client(self.demandeur)
        r = c_dem.get('/api/mon-stock/')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual([e['id'] for e in r.data['entites']], [self.entite.id])
        self.assertEqual(
            [(c['type_article_nom'], c['quantite']) for c in r.data['consommables']],
            [('Cartouche encre', 5)],
        )
        self.assertEqual([a['ref_article'] for a in r.data['articles']], [article_sorti.ref_article])
        self.assertIn('date_expiration', r.data['articles'][0])

        autre = Entite.objects.create(nom_entite='Autre', sigle_entite='AUT', type_entite='agence')
        r = c_dem.get(f'/api/mon-stock/?entite={autre.id}')
        self.assertEqual(r.data['consommables'][0]['quantite'], 5)

        c_came = self._client(self.came)
        c_maint = self._client(self.maintenance)
        en_stock = Article.objects.filter(type_article=self.type_ordi, statut='en_stock').first()
        r = c_came.post('/api/reparations/envoyer/', {
            'article': en_stock.id, 'motif': 'Batterie HS', 'prestataire': 'Atelier Test',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.data['etat'], r.data['article_ref']), ('en_cours', en_stock.ref_article))
        rid = r.data['id']
        reste_stock = Article.objects.filter(type_article=self.type_ordi, statut='en_stock').first()
        r = c_dem.post('/api/reparations/envoyer/', {
            'article': reste_stock.id, 'motif': 'Test',
        }, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn('détenu par son entité', r.data['erreur'])

        r = c_maint.post(f'/api/reparations/{rid}/terminer/', {'commentaire': 'OK'}, format='json')
        self.assertEqual((r.status_code, r.data['etat']), (200, 'terminee'))
        r = c_maint.post(
            f'/api/reparations/{rid}/remettre-en-stock/',
            {'motif': 'Réintégration au stock CAME.'}, format='json',
        )
        self.assertEqual((r.status_code, r.data['etat']), (200, 'remise_en_stock'))
        en_stock.refresh_from_db()
        self.assertEqual(en_stock.statut, 'en_stock')
        liste = c_maint.get('/api/reparations/').data
        liste = liste['results'] if isinstance(liste, dict) else liste
        self.assertEqual(len(liste), 1)

    def test_demandeur_reparation_limitee_aux_articles_de_son_entite(self):
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 2)]))
        articles = list(sortie.articles.order_by('id'))
        self.assertEqual(len(articles), 2)

        autre_entite = Entite.objects.create(
            nom_entite='Agence Autre', sigle_entite='AUT', type_entite='agence',
        )
        articles[1].entite_actuelle = autre_entite
        articles[1].save(update_fields=['entite_actuelle'])

        c_dem = self._client(self.demandeur)
        r = c_dem.post('/api/reparations/envoyer/', {
            'article': articles[1].id, 'motif': 'Panne',
        }, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn('détenu par son entité', r.data['erreur'])

        r = c_dem.post('/api/reparations/envoyer/', {
            'article': articles[0].id, 'motif': 'Écran cassé',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data['entite_origine'], self.entite.id)
        rid = r.data['id']

        # Le demandeur suit le dossier de son entité, sans pouvoir le clôturer
        # ni choisir le retour (remise au CAME ou restitution).
        liste = c_dem.get('/api/reparations/').data
        liste = liste['results'] if isinstance(liste, dict) else liste
        self.assertEqual([d['id'] for d in liste], [rid])
        self.assertEqual(
            c_dem.post(f'/api/reparations/{rid}/terminer/', {'commentaire': 'OK'}, format='json').status_code,
            403,
        )
        self.assertEqual(
            c_dem.post(
                f'/api/reparations/{rid}/remettre-en-stock/',
                {'motif': 'Test'}, format='json',
            ).status_code,
            403,
        )
        self.assertEqual(
            c_dem.post(
                f'/api/reparations/{rid}/restituer-entite/',
                {'motif': 'Test'}, format='json',
            ).status_code,
            403,
        )

        # La maintenance reprend le dossier créé par le demandeur et le clôture.
        c_maint = self._client(self.maintenance)
        r = c_maint.post(
            f'/api/reparations/{rid}/terminer/', {'commentaire': 'Carte changée'}, format='json',
        )
        self.assertEqual((r.status_code, r.data['etat']), (200, 'terminee'), r.content)
        r = c_maint.post(
            f'/api/reparations/{rid}/remettre-en-stock/',
            {'motif': 'Réintégration au stock CAME.'}, format='json',
        )
        self.assertEqual((r.status_code, r.data['etat']), (200, 'remise_en_stock'), r.content)
        self.assertTrue(r.data['document_present'])

    def test_justificatif_automatique_avec_raison_du_retour(self):
        self._entrer(self.type_ordi, 3)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()
        rep = services.envoyer_en_reparation(article, self.demandeur, 'Écran cassé')
        rep = services.terminer_reparation(rep, self.maintenance, 'Dalle remplacée')
        c_maint = self._client(self.maintenance)

        # La raison du retour est maintenant obligatoire.
        r = c_maint.post(f'/api/reparations/{rep.id}/remettre-en-stock/', {}, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        with self.assertRaises(ValidationError):
            services.remettre_en_stock(rep, self.maintenance)

        r = c_maint.post(
            f'/api/reparations/{rep.id}/remettre-en-stock/',
            {'motif': 'Échange standard effectué, retour au stock mutualisé.'}, format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.data['document_present'])
        self.assertTrue(r.data['document_fichier_url'])
        self.assertEqual(r.data['motif_retour'], 'Échange standard effectué, retour au stock mutualisé.')
        rep.refresh_from_db()
        with open(rep.document_fichier.path, 'rb') as fichier:
            contenu = fichier.read()
        self.assertTrue(contenu.startswith(b'%PDF'))
        self.assertGreater(len(contenu), 1000)
        os.remove(rep.document_fichier.path)

        # Même justificatif automatique pour une reprise directe par l'entité.
        sortie2 = self._sortir(self._valide([(self.type_ordi, 1)]))
        article2 = sortie2.articles.get()
        rep2 = services.envoyer_en_reparation(article2, self.demandeur, 'Clavier HS')
        rep2 = services.terminer_reparation(rep2, self.maintenance, 'Clavier remplacé')
        with self.assertRaises(ValidationError):
            services.restituer_a_entite(rep2, self.maintenance)
        rep2 = services.restituer_a_entite(
            rep2, self.maintenance, 'Article toujours affecté au service.',
        )
        self.assertTrue(rep2.document_fichier)
        self.assertEqual(rep2.motif_retour, 'Article toujours affecté au service.')
        with open(rep2.document_fichier.path, 'rb') as fichier:
            self.assertTrue(fichier.read().startswith(b'%PDF'))
        os.remove(rep2.document_fichier.path)

    def test_expirations_et_filtre_nature(self):
        licence = TypeArticle.objects.create(
            nom_type_article='Antivirus', categorie=self.categorie,
            nature='licence', date_expiration=date.today() + timedelta(days=10),
            jours_alerte=30,
        )
        expire = TypeArticle.objects.create(
            nom_type_article='Abonnement fibre', categorie=self.categorie,
            nature='abonnement', date_expiration=date.today() - timedelta(days=1),
        )
        c = self._client(self.dsid)
        r = c.get(f'/api/types-article/{licence.id}/')
        self.assertEqual((r.data['nature'], r.data['etat_expiration'], r.data['jours_restants']), ('licence', 'bientot', 10))
        r = c.get(f'/api/types-article/{expire.id}/')
        self.assertEqual(r.data['etat_expiration'], 'expire')
        noms = c.get('/api/types-article/?nature=licence').data
        noms = noms['results'] if isinstance(noms, dict) else noms
        noms = {t['nom_type_article'] for t in noms}
        self.assertIn('Antivirus', noms)
        self.assertNotIn('Abonnement fibre', noms)

        c_admin = self._client(self.root)
        r = c_admin.post('/api/types-article/', {
            'nom_type_article': 'Suite bureautique', 'categorie': self.categorie.id,
            'nature': 'logiciel', 'date_expiration': '2027-01-31', 'jours_alerte': 15,
        }, format='json')
        self.assertEqual((r.status_code, r.data['nature'], r.data['jours_alerte']), (201, 'logiciel', 15))

    def test_expiration_par_exemplaire_heritee_puis_surchargee(self):
        licence = TypeArticle.objects.create(
            nom_type_article='Licence Office', categorie=self.categorie,
            gestion_individuelle=True, nature='licence',
            date_expiration=date.today() + timedelta(days=10), jours_alerte=30,
        )
        _, articles = self._entrer(licence, 2)
        herite, surcharge = articles

        c = self._client(self.root)
        r = c.get(f'/api/articles/{herite.id}/')
        self.assertEqual(r.data['date_expiration'], None)
        self.assertEqual(r.data['date_expiration_source'], 'type')
        self.assertEqual(
            r.data['date_expiration_effective'],
            (date.today() + timedelta(days=10)).isoformat(),
        )
        self.assertEqual((r.data['etat_expiration'], r.data['jours_restants']), ('bientot', 10))

        surcharge.date_expiration = date.today() - timedelta(days=2)
        surcharge.save(update_fields=['date_expiration'])
        r = c.get(f'/api/articles/{surcharge.id}/')
        self.assertEqual(r.data['date_expiration'], (date.today() - timedelta(days=2)).isoformat())
        self.assertEqual(r.data['date_expiration_source'], 'article')
        self.assertEqual(
            r.data['date_expiration_effective'],
            (date.today() - timedelta(days=2)).isoformat(),
        )
        self.assertEqual(r.data['etat_expiration'], 'expire')

        surcharge.statut = 'sorti'
        surcharge.entite_actuelle = self.entite
        surcharge.save(update_fields=['statut', 'entite_actuelle'])

        r = self._client(self.demandeur).get('/api/mon-stock/')
        self.assertEqual(r.status_code, 200, r.content)
        ligne = next(a for a in r.data['articles'] if a['id'] == surcharge.id)
        self.assertEqual(
            ligne['date_expiration'],
            (date.today() - timedelta(days=2)),
        )
        self.assertEqual(ligne['date_expiration_source'], 'article')


# =====================================================================
# MAINTENANCE INTELLIGENTE : mots-clés, diagnostic et récidive
# =====================================================================
class MaintenanceDiagnosticTests(BaseTest):

    def setUp(self):
        super().setUp()
        self.maintenance = Utilisateur.objects.create_user(
            'maint', password='x', role='agent_maintenance',
        )
        self.probleme = ProblemeReparation.objects.create(
            type_article=self.type_ordi, libelle='Batterie ne tient plus',
        )
        self.solution = SolutionReparation.objects.create(
            probleme=self.probleme, libelle='Remplacer la batterie',
            type_action='piece',
        )

    def _client(self, user=None):
        c = APIClient()
        if user:
            c.force_authenticate(user)
        return c

    def _ajouter_historique_probleme(self, article, nombre, probleme=None):
        probleme = probleme or self.probleme
        for index in range(nombre):
            historique = Reparation.objects.create(
                ref_reparation=f'REP-HIST-{article.id}-{index}',
                article=article,
                motif='Historique de récidive',
                envoyee_par=self.came,
            )
            historique.problemes_signales.add(probleme)

    def test_administrateur_ne_peut_pas_decider_ou_cloturer_maintenance(self):
        admin = Utilisateur.objects.create_user(
            'admin-maintenance', password='x', role='admin',
        )
        _, articles = self._entrer(self.type_ordi, 1)
        reparation = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        client = self._client(admin)
        actions = [
            (
                'diagnostiquer',
                {
                    'confirmation': 'confirme',
                    'probleme_constate': self.probleme.id,
                    'solution_proposee': self.solution.id,
                },
            ),
            ('terminer', {'commentaire': 'Fait'}),
            ('remettre-en-stock', {'motif': 'Retour'}),
            ('restituer-entite', {'motif': 'Retour'}),
        ]
        for action, donnees in actions:
            with self.subTest(action=action):
                response = client.post(
                    f'/api/reparations/{reparation.id}/{action}/',
                    donnees,
                    format='json',
                )
                self.assertEqual(response.status_code, 403, response.content)

    def test_envoi_avec_mots_cles_et_analyse(self):
        self._entrer(self.type_ordi, 2)
        article = Article.objects.filter(type_article=self.type_ordi, statut='en_stock').first()

        with self.assertRaises(ValidationError):
            services.envoyer_en_reparation(article, self.came, '   ')

        autre_type = ProblemeReparation.objects.create(
            type_article=self.type_encre, libelle='Cartouche vide',
        )
        with self.assertRaises(ValidationError):
            services.envoyer_en_reparation(
                article, self.came, '', problemes=[autre_type],
            )
        self.probleme.actif = False
        self.probleme.save(update_fields=['actif'])
        with self.assertRaises(ValidationError):
            services.envoyer_en_reparation(
                article, self.came, '', problemes=[self.probleme],
            )
        self.probleme.actif = True
        self.probleme.save(update_fields=['actif'])

        rep = services.envoyer_en_reparation(
            article, self.came, '', problemes=[self.probleme],
        )
        self.assertEqual(rep.motif, 'Batterie ne tient plus')
        self.assertEqual(list(rep.problemes_signales.all()), [self.probleme])

        analyse = services.analyser_reparation(rep)
        self.assertTrue(analyse['connu'])
        self.assertFalse(analyse['probleme_inconnu'])
        self.assertEqual(analyse['niveau'], 'aucun')
        self.assertEqual(analyse['decision_proposee'], 'reparer')
        self.assertEqual(analyse['problemes'][0]['solutions'][0]['libelle'], 'Remplacer la batterie')

    def test_recidive_critique_individualisee_propose_hors_service_au_seuil(self):
        self.type_ordi.seuil_recidive = 3
        self.type_ordi.save(update_fields=['seuil_recidive'])
        _, articles = self._entrer(self.type_ordi, 2)

        self._ajouter_historique_probleme(articles[0], 2)
        sous_seuil = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        analyse_sous_seuil = services.analyser_reparation(sous_seuil)
        self.assertEqual(analyse_sous_seuil['niveau'], 'vigilance')
        self.assertEqual(analyse_sous_seuil['problemes'][0]['occurrences'], 2)
        self.assertEqual(analyse_sous_seuil['decision_proposee'], 'reparer')

        self._ajouter_historique_probleme(articles[1], 3)
        au_seuil = services.envoyer_en_reparation(
            articles[1], self.came, '', problemes=[self.probleme],
        )
        analyse_au_seuil = services.analyser_reparation(au_seuil)
        self.assertEqual(analyse_au_seuil['niveau'], 'critique')
        self.assertEqual(analyse_au_seuil['problemes'][0]['occurrences'], 3)
        self.assertEqual(analyse_au_seuil['decision_proposee'], 'hors_service')

    def test_recidive_ignore_les_dossiers_hors_fenetre(self):
        from django.utils import timezone

        self.type_ordi.fenetre_recidive_jours = 30
        self.type_ordi.save(update_fields=['fenetre_recidive_jours'])
        _, articles = self._entrer(self.type_ordi, 1)
        self._ajouter_historique_probleme(articles[0], 1)
        Reparation.objects.filter(article=articles[0]).update(
            date_envoi=timezone.now() - timedelta(days=31),
        )

        courant = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        analyse = services.analyser_reparation(courant)
        self.assertEqual(analyse['problemes'][0]['occurrences'], 0)
        self.assertEqual(analyse['niveau'], 'aucun')

    def test_refus_admin_reinitialise_le_compteur_de_recidive(self):
        _, articles = self._entrer(self.type_ordi, 1)
        article = articles[0]
        self._ajouter_historique_probleme(article, 3)
        courant = services.envoyer_en_reparation(
            article, self.came, '', problemes=[self.probleme],
        )
        self.assertEqual(services.analyser_reparation(courant)['niveau'], 'critique')
        services.diagnostiquer_reparation(
            courant, self.maintenance, 'confirme',
            probleme_constate=self.probleme, solution_proposee=self.solution,
            decision='hors_service', decision_partagee=True,
        )
        admin = Utilisateur.objects.create_user(
            'admin-recicive-refus', password='x', role='admin',
        )
        courant = services.refuser_mise_hors_service(
            courant, admin, 'came', 'Refus administratif de test.',
        )
        services.terminer_reparation(courant, self.maintenance)
        services.remettre_en_stock(
            courant, self.maintenance, 'Retour après refus administratif.',
        )

        suivant = services.envoyer_en_reparation(
            article, self.came, '', problemes=[self.probleme],
        )
        analyse = services.analyser_reparation(suivant)
        self.assertEqual(analyse['problemes'][0]['occurrences'], 0)
        self.assertIn('Dernier refus administratif le', analyse['explication'])

    def test_compteurs_recidive_isoles_par_article_et_par_panne(self):
        _, articles = self._entrer(self.type_ordi, 2)
        self._ajouter_historique_probleme(articles[0], 3)
        autre_article = services.envoyer_en_reparation(
            articles[1], self.came, '', problemes=[self.probleme],
        )
        self.assertEqual(
            services.analyser_reparation(autre_article)['problemes'][0]['occurrences'],
            0,
        )

        autre_panne = ProblemeReparation.objects.create(
            type_article=self.type_ordi, libelle='Ventilateur bloqué',
        )
        _, un_article = self._entrer(self.type_ordi, 1)
        self._ajouter_historique_probleme(un_article[0], 3)
        dossier_autre_panne = services.envoyer_en_reparation(
            un_article[0], self.came, '', problemes=[autre_panne],
        )
        analyse_autre_panne = services.analyser_reparation(dossier_autre_panne)
        self.assertEqual(analyse_autre_panne['problemes'][0]['occurrences'], 0)

    def test_type_non_individualise_ne_propose_pas_hors_service(self):
        ligne = LigneEntree.objects.create(
            entree=self._entree(), type_article=self.type_encre, quantite=1,
        )
        article = Article.objects.create(
            ref_article='CONSOMMABLE-RECIDIVE',
            type_article=self.type_encre,
            ligne_entree=ligne,
        )
        probleme = ProblemeReparation.objects.create(
            type_article=self.type_encre, libelle='Défaut consommable',
        )
        solution = SolutionReparation.objects.create(
            probleme=probleme, libelle='Mise hors service', type_action='mise_hors_service',
        )
        self._ajouter_historique_probleme(article, 3, probleme)
        courant = Reparation.objects.create(
            ref_reparation='REP-CONSOMMABLE-COURANT',
            article=article,
            motif='Défaut',
            envoyee_par=self.came,
        )
        courant.problemes_signales.add(probleme)

        analyse = services.analyser_reparation(courant)
        self.assertEqual(analyse['niveau'], 'critique')
        self.assertEqual(analyse['decision_proposee'], 'reparer')

    def test_came_ne_peut_pas_envoyer_article_sorti_demandeur_et_admin_le_peuvent(self):
        _, articles = self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 2)]))
        articles_sortis = list(sortie.articles.order_by('id'))

        with self.assertRaisesMessage(ValidationError, 'article en stock CAME'):
            services.envoyer_en_reparation(
                articles_sortis[0], self.came, 'Panne signalée',
            )

        reparation_demandeur = services.envoyer_en_reparation(
            articles_sortis[0], self.demandeur, 'Panne signalée',
        )
        self.assertEqual(reparation_demandeur.entite_origine, self.entite)

        reparation_admin = services.envoyer_en_reparation(
            articles_sortis[1], self.root, 'Panne signalée',
        )
        self.assertEqual(reparation_admin.entite_origine, self.entite)

    def test_diagnostic_confirme_decision_et_notification(self):
        self.demandeur.email = 'dem@test.mg'
        self.demandeur.save(update_fields=['email'])
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()
        rep = services.envoyer_en_reparation(
            article, self.demandeur, '', problemes=[self.probleme],
        )

        with self.assertRaises(PermissionDenied):
            services.diagnostiquer_reparation(
                rep, self.came, 'confirme',
                probleme_constate=self.probleme, solution_proposee=self.solution,
            )
        with self.assertRaises(ValidationError):
            services.diagnostiquer_reparation(
                rep, self.maintenance, 'peut-etre',
                probleme_constate=self.probleme, solution_proposee=self.solution,
            )

        mail.outbox = []
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme, solution_proposee=self.solution,
            diagnostic_agent='Batterie gonflée', decision='remplacer',
            decision_raisons='Troisième panne identique', decision_partagee=True,
        )
        self.assertEqual(
            (rep.diagnostic_confirme, rep.probleme_constate, rep.solution_proposee),
            ('confirme', self.probleme, self.solution),
        )
        self.assertEqual((rep.decision, rep.decision_partagee), ('remplacer', True))
        self.assertTrue(rep.date_partage_decision)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['dem@test.mg'])
        self.assertIn('Remplacer', mail.outbox[0].body)

        rep = services.terminer_reparation(rep, self.maintenance)
        with self.assertRaises(ValidationError):
            services.diagnostiquer_reparation(
                rep, self.maintenance, 'confirme',
                probleme_constate=self.probleme, solution_proposee=self.solution,
            )

    def test_diagnostic_infirme_cree_nouveau_mot_cle_et_solution(self):
        _, articles = self._entrer(self.type_ordi, 2)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        mail.outbox = []
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'infirme',
            nouveau_probleme='Carte mère hors service',
            nouvelle_solution='Changer la carte mère', solution_type_action='piece',
            decision='reparer', decision_raisons='Pièce disponible',
            decision_partagee=False,
        )
        rep.refresh_from_db()
        self.assertEqual(rep.diagnostic_confirme, 'infirme')
        self.assertEqual(rep.probleme_constate.libelle, 'Carte mère hors service')
        self.assertEqual(rep.solution_proposee.libelle, 'Changer la carte mère')
        self.assertEqual(rep.solution_proposee.type_action, 'piece')
        self.assertEqual(rep.decision_partagee, False)
        self.assertIsNone(rep.date_partage_decision)
        self.assertEqual(len(mail.outbox), 0, "une décision non partagée n'est pas notifiée")

        # Réutilisation du même mot-clé (insensible à la casse), pas de doublon.
        avec_majuscules = 'CARTE MÈRE HORS SERVICE'
        rep2 = services.envoyer_en_reparation(
            articles[1], self.came, '', problemes=[self.probleme],
        )
        rep2 = services.diagnostiquer_reparation(
            rep2, self.maintenance, 'infirme',
            nouveau_probleme=avec_majuscules,
            nouvelle_solution='Changer la carte mère', solution_type_action='piece',
        )
        self.assertEqual(
            ProblemeReparation.objects.filter(
                type_article=self.type_ordi, libelle__iexact=avec_majuscules,
            ).count(),
            1,
        )
        self.assertEqual(rep2.probleme_constate.libelle, 'Carte mère hors service')

    def test_recidive_cumulee_malgre_les_decisions_transmises(self):
        self._entrer(self.type_ordi, 1)
        article = Article.objects.filter(type_article=self.type_ordi, statut='en_stock').first()

        def cycle():
            rep = services.envoyer_en_reparation(
                article, self.came, '', problemes=[self.probleme],
            )
            analyse = services.analyser_reparation(rep)
            services.diagnostiquer_reparation(
                rep, self.maintenance, 'confirme',
                probleme_constate=self.probleme, solution_proposee=self.solution,
                decision='reparer', decision_partagee=True,
            )
            services.terminer_reparation(rep, self.maintenance)
            services.remettre_en_stock(rep, self.maintenance, 'Retour au CAME.')
            return analyse

        self.assertEqual(cycle()['niveau'], 'aucun')
        self.assertEqual(cycle()['niveau'], 'info')
        self.assertEqual(cycle()['niveau'], 'vigilance')
        quatrieme = cycle()
        self.assertEqual(quatrieme['niveau'], 'critique')
        self.assertEqual(quatrieme['decision_proposee'], 'hors_service')

    def test_commande_liste_uniquement_les_hors_service_incoherents_sans_ecriture(self):
        from django.utils import timezone

        _, articles = self._entrer(self.type_ordi, 3)
        incoherent = Reparation.objects.create(
            ref_reparation='REP-INCOHERENT-READONLY',
            article=articles[0],
            motif='Panne',
            envoyee_par=self.came,
            decision='hors_service',
            decision_partagee=True,
            decision_admin_statut='approuvee',
        )
        articles[0].statut = 'en_stock'
        articles[0].save(update_fields=['statut'])

        coherent = Reparation.objects.create(
            ref_reparation='REP-COHERENT-READONLY',
            article=articles[1],
            motif='Panne',
            envoyee_par=self.came,
            decision='hors_service',
            decision_partagee=True,
            decision_admin_statut='approuvee',
        )
        articles[1].statut = 'en_reparation'
        articles[1].save(update_fields=['statut'])
        confirme = Reparation.objects.create(
            ref_reparation='REP-DEJA-CONFIRME-READONLY',
            article=articles[2],
            motif='Panne',
            envoyee_par=self.came,
            decision='hors_service',
            decision_partagee=True,
            decision_admin_statut='approuvee',
            date_confirmation_hors_service=timezone.now(),
        )
        articles[2].statut = 'hors_service'
        articles[2].save(update_fields=['statut'])
        self.type_ordi.refresh_from_db()
        stock_avant = self.type_ordi.quantite_stock
        sortie = StringIO()

        call_command('verifier_incoherences_hors_service', stdout=sortie)

        rapport = sortie.getvalue()
        self.assertIn(incoherent.ref_reparation, rapport)
        self.assertIn(articles[0].ref_article, rapport)
        self.assertIn('en_stock', rapport)
        self.assertIn('approuvée', rapport)
        self.assertNotIn(coherent.ref_reparation, rapport)
        self.assertNotIn(confirme.ref_reparation, rapport)
        incoherent.refresh_from_db()
        coherent.refresh_from_db()
        articles[0].refresh_from_db()
        self.type_ordi.refresh_from_db()
        self.assertEqual(incoherent.decision_admin_statut, 'approuvee')
        self.assertEqual(articles[0].statut, 'en_stock')
        self.assertEqual(self.type_ordi.quantite_stock, stock_avant)

    def test_api_analyse_diagnostic_et_visibilite_de_la_decision(self):
        self._entrer(self.type_ordi, 2)
        sortie = self._sortir(self._valide([(self.type_ordi, 1)]))
        article = sortie.articles.get()

        c_came = self._client(self.came)
        c_dem = self._client(self.demandeur)
        r = c_came.post('/api/reparations/envoyer/', {
            'article': article.id, 'problemes': [self.probleme.id],
        }, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        r = c_dem.post('/api/reparations/envoyer/', {
            'article': article.id, 'problemes': [self.probleme.id],
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        rid = r.data['id']
        self.assertEqual(r.data['problemes_signales'][0]['libelle'], self.probleme.libelle)

        c_maint = self._client(self.maintenance)
        r = c_maint.get(f'/api/reparations/{rid}/analyse/')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.data['connu'])

        # Le demandeur ne diagnostique pas ; il ne voit pas une décision non partagée.
        r = c_dem.post(f'/api/reparations/{rid}/diagnostiquer/', {
            'confirmation': 'confirme',
            'probleme_constate': self.probleme.id,
            'solution_proposee': self.solution.id,
        }, format='json')
        self.assertEqual(r.status_code, 403, r.content)

        r = c_maint.post(f'/api/reparations/{rid}/diagnostiquer/', {
            'confirmation': 'confirme',
            'probleme_constate': self.probleme.id,
            'solution_proposee': self.solution.id,
            'decision': 'remplacer',
            'decision_raisons': 'Récidive',
            'decision_partagee': False,
        }, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['decision_libelle'], 'Remplacer')

        r = c_dem.get('/api/reparations/')
        ligne = next(x for x in r.data if x['id'] == rid)
        self.assertIsNone(ligne['decision'])
        self.assertIsNone(ligne['decision_raisons'])

        r = c_maint.post(f'/api/reparations/{rid}/diagnostiquer/', {
            'confirmation': 'confirme',
            'probleme_constate': self.probleme.id,
            'solution_proposee': self.solution.id,
            'decision': 'remplacer',
            'decision_raisons': 'Récidive',
            'decision_partagee': True,
        }, format='json')
        self.assertEqual(r.status_code, 200, r.content)

        r = c_dem.get('/api/reparations/')
        ligne = next(x for x in r.data if x['id'] == rid)
        self.assertEqual(ligne['decision_libelle'], 'Remplacer')
        self.assertEqual(ligne['decision_raisons'], 'Récidive')

    def test_maintenance_ne_peut_pas_transmettre_mise_hors_service_non_proposee(self):
        _, articles = self._entrer(self.type_ordi, 1)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        with self.assertRaises(ValidationError):
            services.diagnostiquer_reparation(
                rep, self.maintenance, 'confirme',
                probleme_constate=self.probleme,
                solution_proposee=self.solution,
                decision='hors_service',
                decision_partagee=True,
            )

    def test_workflow_admin_hors_service_approbation_confirmation_came(self):
        _, articles = self._entrer(self.type_ordi, 1)
        article = articles[0]
        self._ajouter_historique_probleme(article, 3)
        self.type_ordi.refresh_from_db()
        stock_avant_envoi = self.type_ordi.quantite_stock
        self.assertEqual(stock_avant_envoi, 1)
        rep = services.envoyer_en_reparation(
            article, self.came, '', problemes=[self.probleme],
        )
        self.assertEqual(
            services.analyser_reparation(rep)['decision_proposee'],
            'hors_service',
        )
        self.type_ordi.refresh_from_db()
        stock_apres_envoi = self.type_ordi.quantite_stock
        self.assertEqual(stock_apres_envoi, 0)
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_raisons='Fréquence critique',
            decision_partagee=True,
        )

        admin = Utilisateur.objects.create_user(
            'admin-hs', password='x', role='admin',
        )
        c_admin = self._client(admin)
        r = c_admin.post(
            f'/api/reparations/{rep.id}/approuver-hors-service/',
            {'motif': 'Approbation administrative'},
            format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['decision_admin_statut'], 'approuvee')
        self.type_ordi.refresh_from_db()
        stock_apres_approbation = self.type_ordi.quantite_stock
        self.assertEqual(stock_apres_approbation, stock_apres_envoi)

        article.refresh_from_db()
        self.assertEqual(article.statut, 'en_reparation')
        r = c_admin.post(
            f'/api/reparations/{rep.id}/confirmer-hors-service/',
            {}, format='json',
        )
        self.assertEqual(r.status_code, 403, r.content)

        r = self._client(self.came).post(
            f'/api/reparations/{rep.id}/confirmer-hors-service/',
            {}, format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        article.refresh_from_db()
        rep.refresh_from_db()
        self.assertEqual(article.statut, 'hors_service')
        self.assertEqual(rep.etat, 'mise_hors_service')
        self.type_ordi.refresh_from_db()
        self.assertEqual(
            self.type_ordi.quantite_stock,
            stock_apres_approbation,
        )
        self.assertTrue(rep.date_confirmation_hors_service)
        self.assertEqual(rep.confirmation_hors_service_par, self.came)
        self.assertTrue(
            Mouvement.objects.filter(
                article=article,
                type_mouvement='mise_hors_service',
                utilisateur=self.came,
                operation_ref=rep.ref_reparation,
            ).exists()
        )
        self.assertTrue(Article.objects.filter(pk=article.pk).exists())

        r = self._client(self.came).post(
            f'/api/reparations/{rep.id}/confirmer-hors-service/',
            {}, format='json',
        )
        self.assertEqual(r.status_code, 400, r.content)
        self.assertEqual(
            Mouvement.objects.filter(
                article=article,
                type_mouvement='mise_hors_service',
            ).count(),
            1,
        )

    def test_decision_hors_service_transmise_bloque_les_actions_de_maintenance(self):
        self.solution.type_action = 'mise_hors_service'
        self.solution.save(update_fields=['type_action'])
        _, articles = self._entrer(self.type_ordi, 1)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_partagee=True,
        )

        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.terminer_reparation(rep, self.maintenance)
        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.remettre_en_stock(
                rep, self.maintenance, 'Tentative avant décision admin.',
            )
        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.restituer_a_entite(
                rep, self.maintenance, 'Tentative avant décision admin.',
            )
        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.diagnostiquer_reparation(
                rep, self.maintenance, 'confirme',
                probleme_constate=self.probleme,
                solution_proposee=self.solution,
                decision='reparer',
                decision_partagee=False,
            )

        admin = Utilisateur.objects.create_user(
            'admin-blocage-hs', password='x', role='admin',
        )
        rep = services.approuver_mise_hors_service(rep, admin)
        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.terminer_reparation(rep, self.maintenance)
        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.remettre_en_stock(
                rep, self.maintenance, 'Tentative après approbation.',
            )
        with self.assertRaisesMessage(ValidationError, 'bloquée'):
            services.restituer_a_entite(
                rep, self.maintenance, 'Tentative après approbation.',
            )

    def test_refus_admin_vers_came_et_entite(self):
        self.solution.type_action = 'mise_hors_service'
        self.solution.save(update_fields=['type_action'])
        admin = Utilisateur.objects.create_user(
            'admin-refus-hs', password='x', role='admin',
        )

        _, articles = self._entrer(self.type_ordi, 1)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_partagee=True,
        )
        r = self._client(admin).post(
            f'/api/reparations/{rep.id}/refuser-hors-service/',
            {'destination': 'came', 'motif': 'Réparation encore possible'},
            format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['decision_admin_statut'], 'refusee')
        self.assertEqual(r.data['destination_refus'], 'came')
        self.type_ordi.refresh_from_db()
        stock_apres_refus = self.type_ordi.quantite_stock
        rep = services.terminer_reparation(
            rep, self.maintenance, 'Réparation effectuée',
        )
        rep = services.remettre_en_stock(
            rep, self.maintenance, 'Retour au CAME après refus.',
        )
        self.type_ordi.refresh_from_db()
        self.assertEqual(stock_apres_refus, 0)
        self.assertEqual(self.type_ordi.quantite_stock, 1)
        article_came = rep.article
        article_came.refresh_from_db()
        self.assertEqual(article_came.statut, 'en_stock')
        with self.assertRaises(ValidationError):
            services.remettre_en_stock(
                rep, self.maintenance, 'Deuxième réintégration.',
            )
        self.type_ordi.refresh_from_db()
        self.assertEqual(self.type_ordi.quantite_stock, 1)

        _, articles_entite = self._entrer(self.type_ordi, 1)
        article_entite = articles_entite[0]
        article_entite.statut = 'sorti'
        article_entite.entite_actuelle = self.entite
        article_entite.save(update_fields=['statut', 'entite_actuelle'])
        rep_entite = services.envoyer_en_reparation(
            article_entite, self.demandeur, '',
            problemes=[self.probleme],
        )
        rep_entite = services.diagnostiquer_reparation(
            rep_entite, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_partagee=True,
        )
        r = self._client(admin).post(
            f'/api/reparations/{rep_entite.id}/refuser-hors-service/',
            {'destination': 'entite', 'motif': 'Retour préférable à l’entité'},
            format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['decision_admin_statut'], 'refusee')
        self.assertEqual(r.data['destination_refus'], 'entite')
        rep_entite = services.terminer_reparation(
            rep_entite, self.maintenance, 'Réparation effectuée',
        )
        rep_entite = services.restituer_a_entite(
            rep_entite,
            self.maintenance,
            'Retour à l’entité après refus.',
        )
        rep_entite.refresh_from_db()
        article_entite.refresh_from_db()
        self.assertEqual(rep_entite.etat, 'restituee_entite')
        self.assertEqual(article_entite.statut, 'sorti')
        self.assertEqual(article_entite.entite_actuelle, self.entite)

    def test_seconde_decision_administrative_refusee(self):
        self.solution.type_action = 'mise_hors_service'
        self.solution.save(update_fields=['type_action'])
        admin = Utilisateur.objects.create_user(
            'admin-deuxieme-decision', password='x', role='admin',
        )
        _, articles = self._entrer(self.type_ordi, 1)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_partagee=True,
        )
        r = self._client(admin).post(
            f'/api/reparations/{rep.id}/approuver-hors-service/',
            {'motif': 'Première décision'},
            format='json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        r = self._client(admin).post(
            f'/api/reparations/{rep.id}/refuser-hors-service/',
            {'destination': 'came', 'motif': 'Deuxième décision'},
            format='json',
        )
        self.assertEqual(r.status_code, 400, r.content)
        rep.refresh_from_db()
        self.assertEqual(rep.decision_admin_statut, 'approuvee')

    def test_superutilisateur_autre_role_refuse(self):
        superuser = Utilisateur.objects.create_superuser(
            'super-came', 'super-came@test.mg', 'x',
        )
        superuser.role = 'agent_came'
        superuser.save(update_fields=['role'])
        self.solution.type_action = 'mise_hors_service'
        self.solution.save(update_fields=['type_action'])
        _, articles = self._entrer(self.type_ordi, 1)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_partagee=True,
        )
        r = self._client(superuser).post(
            f'/api/reparations/{rep.id}/approuver-hors-service/',
            {'motif': 'Tentative non autorisée'},
            format='json',
        )
        self.assertEqual(r.status_code, 403, r.content)

    def test_visibilite_analyse_selon_role(self):
        self.solution.type_action = 'mise_hors_service'
        self.solution.save(update_fields=['type_action'])
        _, articles = self._entrer(self.type_ordi, 1)
        rep = services.envoyer_en_reparation(
            articles[0], self.came, '', problemes=[self.probleme],
        )
        rep = services.diagnostiquer_reparation(
            rep, self.maintenance, 'confirme',
            probleme_constate=self.probleme,
            solution_proposee=self.solution,
            decision='hors_service',
            decision_raisons='Récidive critique',
            decision_partagee=True,
        )
        admin = Utilisateur.objects.create_user(
            'admin-analyse', password='x', role='admin',
        )
        for utilisateur in (admin, self.came, self.maintenance):
            r = self._client(utilisateur).get(f'/api/reparations/{rep.id}/')
            self.assertEqual(r.status_code, 200, r.content)
            self.assertIsNotNone(r.data['analyse'])
            self.assertIn('explication', r.data['analyse'])
            self.assertIn('problemes', r.data['analyse'])

        r = self._client(self.demandeur).get(f'/api/reparations/{rep.id}/')
        if r.status_code == 200:
            self.assertIsNone(r.data['analyse'])

    def test_api_catalogue_ecriture_reservee(self):
        c_came = self._client(self.came)
        c_maint = self._client(self.maintenance)
        r = c_came.post('/api/problemes/', {
            'type_article': self.type_ordi.id, 'libelle': 'Clavier HS',
        }, format='json')
        self.assertEqual(r.status_code, 403, r.content)

        r = c_maint.post('/api/problemes/', {
            'type_article': self.type_ordi.id, 'libelle': 'Clavier HS',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        probleme_id = r.data['id']
        r = c_maint.post('/api/solutions/', {
            'probleme': probleme_id, 'libelle': 'Changer le clavier',
            'type_action': 'piece',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.content)

        r = self._client(self.demandeur).get('/api/problemes/')
        self.assertEqual(r.status_code, 200)
        self.assertIn(probleme_id, [p['id'] for p in r.data])


# =====================================================================
# CATALOGUE DE PANNES PAR FAMILLE D'ÉQUIPEMENT
# =====================================================================
class CataloguePannesTests(BaseTest):

    def test_detection_des_familles(self):
        from .catalogue_pannes import famille_pour_type
        attendus = {
            'Ordinateur portable HP': 'ordinateur',
            'Unité centrale Dell': 'ordinateur',
            'Imprimante HP LaserJet': 'imprimante',
            'Photocopieur Canon': 'imprimante',
            'Cartouche toner HP': 'consommable',
            'Licence antivirus': 'logiciel',
            'Onduleur APC 650 VA': 'onduleur',
            'Vidéoprojecteur Epson': 'projecteur',
            'Écran Dell 24 pouces': 'ecran',
            'Switch 24 ports': 'reseau',
            'Disque dur externe': 'stockage',
            'Scanner Fujitsu': 'scanner',
            'Chaise de bureau': 'generique',
        }
        for nom, famille in attendus.items():
            self.assertEqual(famille_pour_type(nom), famille, nom)

    def test_commande_idempotente_et_dry_run(self):
        from django.core.management import call_command
        from io import StringIO
        from .catalogue_pannes import CATALOGUE

        call_command('charger_catalogue_pannes', stdout=StringIO())

        problemes_ordi = ProblemeReparation.objects.filter(type_article=self.type_ordi)
        self.assertEqual(problemes_ordi.count(), len(CATALOGUE['ordinateur']))
        lent = problemes_ordi.get(libelle='Ordinateur lent')
        self.assertEqual(lent.solutions.count(), 3)
        self.assertTrue(
            lent.solutions.filter(type_action='piece').exists()
        )

        # « Cartouche encre » est un consommable, pas une imprimante.
        self.assertTrue(
            ProblemeReparation.objects.filter(
                type_article=self.type_encre, libelle='Cartouche vide',
            ).exists()
        )

        total_avant = ProblemeReparation.objects.count()
        solutions_avant = SolutionReparation.objects.count()
        call_command('charger_catalogue_pannes', stdout=StringIO())
        self.assertEqual(ProblemeReparation.objects.count(), total_avant)
        self.assertEqual(SolutionReparation.objects.count(), solutions_avant)

        autre = TypeArticle.objects.create(
            nom_type_article='Bac de rangement', categorie=self.categorie,
            gestion_individuelle=True,
        )
        call_command('charger_catalogue_pannes', '--dry-run', stdout=StringIO())
        self.assertEqual(
            ProblemeReparation.objects.filter(type_article=autre).count(), 0,
            "le mode simulation ne doit rien enregistrer",
        )
        call_command('charger_catalogue_pannes', stdout=StringIO())
        self.assertEqual(
            ProblemeReparation.objects.filter(type_article=autre).count(),
            len(CATALOGUE['generique']),
        )


# =====================================================================
# ADMIN (non-régression : le bug de l'admin qui contournait services.py)
# =====================================================================
class AdminTests(BaseTest):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.root)

    def test_toutes_les_pages_admin_s_affichent(self):
        from django.contrib import admin as dj_admin
        for modele, model_admin in dj_admin.site._registry.items():
            if modele._meta.app_label != 'inventaire':
                continue
            nom = f'admin:inventaire_{modele._meta.model_name}'
            r = self.client.get(reverse(f'{nom}_changelist'))
            self.assertEqual(r.status_code, 200, f'{nom}_changelist')
            if model_admin.has_add_permission(_FausseRequete(self.root)):
                r = self.client.get(reverse(f'{nom}_add'))
                self.assertEqual(r.status_code, 200, f'{nom}_add')

    def test_entree_admin_applique_la_logique_metier(self):
        data = {
            'date_entree': '2026-10-10', 'document': 'DOC', 'ref_entree': 'ADM-1', 'origine': 'achat',
            'fournisseur': self.fournisseur.id,
            'lignes-TOTAL_FORMS': '2', 'lignes-INITIAL_FORMS': '0',
            'lignes-MIN_NUM_FORMS': '0', 'lignes-MAX_NUM_FORMS': '1000',
            'lignes-0-type_article': self.type_ordi.id, 'lignes-0-quantite': '3',
            'lignes-1-type_article': self.type_encre.id, 'lignes-1-quantite': '50',
            '_save': 'Enregistrer',
        }
        r = self.client.post(reverse('admin:inventaire_entree_add'), data, follow=True)
        self.assertEqual(r.status_code, 200)
        entree = Entree.objects.get(ref_entree='ADM-1')
        self.assertEqual(entree.utilisateur, self.root, "le compte connecté est l'auteur")
        # L'admin enregistre une entrée théorique : le stock attend la confirmation CAME.
        self.assertEqual((entree.statut, entree.lignes.count()), ('en_attente_reception', 2))
        self.type_ordi.refresh_from_db()
        self.type_encre.refresh_from_db()
        self.assertEqual((self.type_ordi.quantite_stock, self.type_encre.quantite_stock), (0, 0))
        self.assertFalse(Mouvement.objects.exists())

        receptions = {}
        for l in entree.lignes.all():
            if l.type_article.gestion_individuelle:
                receptions[l.id] = {
                    'quantite_recue': l.quantite,
                    'articles': [
                        {'ref_article': f'ADM-ORD-{i}'} for i in range(1, l.quantite + 1)
                    ],
                }
            else:
                receptions[l.id] = l.quantite
        services.confirmer_reception_entree(entree, self.came, receptions)
        self.type_ordi.refresh_from_db()
        self.type_encre.refresh_from_db()
        self.assertEqual((self.type_ordi.quantite_stock, self.type_encre.quantite_stock), (3, 50))
        self.assertEqual(Article.objects.filter(ligne_entree__entree=entree).count(), 3)
        self.assertEqual(Mouvement.objects.count(), 4)  # 3 articles + 1 mouvement consommable

    def test_bon_sortie_admin_cree_un_brouillon_non_modifiable_a_la_main(self):
        data = {
            'reference_bs': 'ADM-BS', 'date_bs': '2026-10-10', 'entite': self.entite.id,
            'statut': 'valide',  # tentative de forcer le statut : doit être ignorée
            'lignes-TOTAL_FORMS': '1', 'lignes-INITIAL_FORMS': '0',
            'lignes-MIN_NUM_FORMS': '0', 'lignes-MAX_NUM_FORMS': '1000',
            'lignes-0-type_article': self.type_encre.id, 'lignes-0-quantite_demandee': '4',
            '_save': 'Enregistrer',
        }
        r = self.client.post(reverse('admin:inventaire_bonsortie_add'), data, follow=True)
        self.assertEqual(r.status_code, 200)
        bs = BonSortie.objects.get(reference_bs='ADM-BS')
        self.assertEqual((bs.statut, bs.utilisateur), ('brouillon', self.root))
        ligne = bs.lignes.get()
        self.assertEqual((ligne.quantite_demandee, ligne.etat_ligne), (4, 'demandee'))

    def test_historique_non_modifiable_dans_l_admin(self):
        for nom in ('sortie', 'lignesortie', 'mouvement', 'intervient', 'lignebsortie'):
            self.assertEqual(self.client.get(reverse(f'admin:inventaire_{nom}_add')).status_code, 403, nom)

    def test_admin_ne_cree_pas_de_compte_utilisateur(self):
        r = self.client.get(reverse('admin:inventaire_utilisateur_add'))
        self.assertEqual(r.status_code, 403)

    def test_admin_fiche_utilisateur_sans_champ_mot_de_passe(self):
        r = self.client.get(
            reverse('admin:inventaire_utilisateur_change', args=[self.came.pk])
        )
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('password', r.context['adminform'].form.fields)

    def test_admin_email_obligatoire(self):
        from .admin import UtilisateurAdminForm

        form = UtilisateurAdminForm(
            data={
                'username': self.came.username,
                'first_name': self.came.first_name,
                'last_name': self.came.last_name,
                'email': '',
                'role': self.came.role,
                'actif': 'on',
            },
            instance=self.came,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)

    def test_api_modification_sans_email_refusee(self):
        sans_email = Utilisateur.objects.create_user(
            'sans-email', password='x', role='agent_came', email='',
        )
        client = APIClient()
        client.force_authenticate(self.root)
        r = client.patch(
            reverse('utilisateur-detail', args=[sans_email.pk]),
            {'actif': False},
            format='json',
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn('email', r.data)

    def test_api_renvoi_mot_de_passe_sans_email_refuse(self):
        sans_email = Utilisateur.objects.create_user(
            'sans-email-2', password='x', role='agent_came', email='',
        )
        client = APIClient()
        client.force_authenticate(self.root)
        r = client.post(
            reverse('utilisateur-renvoyer-mot-de-passe', args=[sans_email.pk]),
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn('erreur', r.data)


class _FausseRequete:
    def __init__(self, user):
        self.user = user
