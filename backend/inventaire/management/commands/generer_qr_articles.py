from django.core.management.base import BaseCommand

from inventaire import services


class Command(BaseCommand):
    help = (
        "Génère automatiquement le QR code (égal à ref_article) pour les articles "
        "individualisés qui n'en ont pas encore. N'écrase jamais un QR existant et "
        "ignore les articles gérés en quantité. Relançable sans risque."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help="Simule l'opération et affiche le rapport sans modifier la base.",
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        rapport = services.generer_qr_retroactifs(dry_run=dry_run)
        prefixe = '[SIMULATION] ' if dry_run else ''

        self.stdout.write(
            self.style.SUCCESS(
                f"{prefixe}{rapport['generes']} QR code(s) "
                f"{'à générer' if dry_run else 'généré(s)'} "
                f"(traités : {rapport['traites']}, "
                f"déjà présents : {rapport['deja_presents']}, "
                f"ignorés non individuels : {rapport['ignores_non_individuels']})."
            )
        )

        if rapport['anomalies']:
            self.stdout.write(self.style.WARNING(
                f"Anomalies ({len(rapport['anomalies'])}) :"
            ))
            for item in rapport['anomalies']:
                self.stdout.write(f"  - Article #{item['article_id']} : {item['raison']}")

        if rapport['conflits']:
            self.stdout.write(self.style.WARNING(
                f"Conflits d'unicité ({len(rapport['conflits'])}) :"
            ))
            for item in rapport['conflits']:
                self.stdout.write(
                    f"  - Article #{item['article_id']} ({item['ref_article']}) : {item['raison']}"
                )
