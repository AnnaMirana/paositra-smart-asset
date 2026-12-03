from django.db import migrations


def vers_decision_dsid(apps, schema_editor):
    """Les bons restés à l'ancienne étape « choix de l'autorité » n'avaient pas
    encore de décision par ligne : ils repartent à l'étape DSID du nouveau circuit."""
    BonSortie = apps.get_model('inventaire', 'BonSortie')
    BonSortie.objects.filter(statut='en_attente_choix_autorite').update(
        statut='en_attente_decision_dsid'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('inventaire', '0019_alter_bonsortie_statut_and_more'),
    ]

    operations = [
        migrations.RunPython(vers_decision_dsid, migrations.RunPython.noop),
    ]
