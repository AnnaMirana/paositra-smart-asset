from django.db import migrations
from django.db.models import F


def marquer_entrees_existantes_receptionnees(apps, schema_editor):
    """Les entrées antérieures ont déjà crédité le stock : elles sont réputées reçues."""
    Entree = apps.get_model('inventaire', 'Entree')
    LigneEntree = apps.get_model('inventaire', 'LigneEntree')

    Entree.objects.update(statut='receptionnee')
    LigneEntree.objects.filter(quantite_recue__isnull=True).update(
        quantite_recue=F('quantite')
    )


def initialiser_statut_articles(apps, schema_editor):
    """Un article déjà sorti est chez le demandeur ; les autres sont en stock au CAME."""
    Article = apps.get_model('inventaire', 'Article')
    Sortie = apps.get_model('inventaire', 'Sortie')

    for article in Article.objects.all().iterator():
        sortie = (
            Sortie.objects.filter(articles=article)
            .select_related('bon_sortie')
            .order_by('-date_sortie', '-id')
            .first()
        )
        if sortie:
            article.statut = 'sorti'
            article.entite_actuelle_id = sortie.bon_sortie.entite_id
            article.save(update_fields=['statut', 'entite_actuelle'])


class Migration(migrations.Migration):

    dependencies = [
        ('inventaire', '0015_article_cle_licence_article_entite_actuelle_and_more'),
    ]

    operations = [
        migrations.RunPython(
            marquer_entrees_existantes_receptionnees,
            migrations.RunPython.noop,
        ),
        migrations.RunPython(
            initialiser_statut_articles,
            migrations.RunPython.noop,
        ),
    ]
