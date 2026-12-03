from django.core.management.base import BaseCommand
from django.db import transaction

from inventaire.catalogue_pannes import famille_pour_type, fiches_pour_type
from inventaire.models import ProblemeReparation, SolutionReparation, TypeArticle


class Command(BaseCommand):
    help = (
        "Crée les pannes et solutions courantes du catalogue pour chaque type "
        "d'article, selon sa famille (ordinateur, imprimante, antivirus…). "
        "Commande idempotente : relançable sans créer de doublon."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help="Affiche ce qui serait créé sans rien enregistrer.",
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        types = list(TypeArticle.objects.order_by('nom_type_article'))
        if not types:
            self.stdout.write(self.style.WARNING(
                "Aucun type d'article : créez d'abord les types dans Référentiels."
            ))
            return

        crees_problemes = 0
        crees_solutions = 0
        familles = {}

        with transaction.atomic():
            for type_article in types:
                famille = famille_pour_type(type_article.nom_type_article)
                familles[famille] = familles.get(famille, 0) + 1
                for ordre_panne, (libelle_panne, solutions) in enumerate(
                    fiches_pour_type(type_article.nom_type_article), start=1,
                ):
                    probleme, cree = ProblemeReparation.objects.get_or_create(
                        type_article=type_article,
                        libelle=libelle_panne,
                        defaults={'ordre': ordre_panne},
                    )
                    if cree:
                        crees_problemes += 1
                    for ordre_solution, (libelle_solution, type_action) in enumerate(
                        solutions, start=1,
                    ):
                        _, cree = SolutionReparation.objects.get_or_create(
                            probleme=probleme,
                            libelle=libelle_solution,
                            defaults={
                                'type_action': type_action,
                                'ordre': ordre_solution,
                            },
                        )
                        if cree:
                            crees_solutions += 1

            if dry_run:
                transaction.set_rollback(True)

        prefixe = 'Simulation : ' if dry_run else ''
        self.stdout.write(self.style.SUCCESS(
            f"{prefixe}{len(types)} type(s) traité(s) — "
            f"{crees_problemes} panne(s) et {crees_solutions} solution(s) "
            f"{'à créer' if dry_run else 'créée(s)'}."
        ))
        for famille, nombre in sorted(familles.items()):
            self.stdout.write(f"  · {famille} : {nombre} type(s)")
