from django.core.management.base import BaseCommand

from inventaire.models import Reparation


class Command(BaseCommand):
    help = (
        "Liste les mises hors service approuvées, non confirmées, dont l’article "
        "n’est plus en réparation. Cette commande est en lecture seule."
    )

    def handle(self, *args, **options):
        dossiers = Reparation.objects.select_related('article').filter(
            decision='hors_service',
            decision_partagee=True,
            decision_admin_statut='approuvee',
            date_confirmation_hors_service__isnull=True,
        ).exclude(
            article__statut='en_reparation',
        ).order_by('ref_reparation')

        if not dossiers.exists():
            self.stdout.write('Aucune incohérence de mise hors service trouvée.')
            return

        for dossier in dossiers:
            article = dossier.article
            self.stdout.write(
                f'{dossier.ref_reparation} | Article : {article.ref_article} | '
                f'Statut article : {article.get_statut_display()} ({article.statut}) | '
                f'Décision admin : {dossier.get_decision_admin_statut_display()} '
                f'({dossier.decision_admin_statut})'
            )
