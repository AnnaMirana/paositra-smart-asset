# Generated manually for the physical-delivery workflow.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('inventaire', '0013_alter_bonsortie_statut_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='bonsortie',
            name='motif_cloture',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='bonsortie',
            name='cloture_le',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='bonsortie',
            name='cloture_par',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='bons_sortie_clotures', to='inventaire.utilisateur'),
        ),
        migrations.AlterField(
            model_name='bonsortie',
            name='statut',
            field=models.CharField(choices=[('brouillon', 'Brouillon'), ('en_attente_choix_autorite', "En attente du choix de l'autorité par le DSID"), ('en_attente_autorisation', "En attente de la décision de l'autorité"), ('en_attente_validation', 'Ancienne étape de validation DCA'), ('valide', 'Validé'), ('refuse', 'Refusé'), ('partiellement_sorti', 'Partiellement sorti'), ('sorti', 'Sorti'), ('cloture', 'Clôturé avec reliquat non livré')], default='brouillon', max_length=30),
        ),
        migrations.AlterField(
            model_name='lignebsortie',
            name='etat_ligne',
            field=models.CharField(choices=[('demandee', 'Demandée'), ('autorisee', 'Autorisée'), ('refusee', 'Refusée'), ('validee', 'Validée'), ('rejetee', 'Rejetée'), ('partiellement_sortie', 'Partiellement sortie'), ('cloturee', 'Reliquat clôturé non livré'), ('sortie', 'Sortie')], default='demandee', max_length=20),
        ),
        migrations.AlterField(
            model_name='lignesortie',
            name='ligne_bsortie',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lignes_sortie', to='inventaire.lignebsortie'),
        ),
        migrations.AlterField(
            model_name='sortie',
            name='ref_sortie',
            field=models.CharField(max_length=150, unique=True),
        ),
        migrations.AlterField(
            model_name='sortie',
            name='bon_sortie',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='sorties', to='inventaire.bonsortie'),
        ),
    ]
