import assert from 'node:assert/strict';
import test from 'node:test';
import { reparationsHorsServiceAConfirmer } from './maintenance.js';

test('exclut les décisions approuvées déjà confirmées ou dont l’article a quitté la réparation', () => {
  const dossiers = [
    { id: 1, article: 11, decision_admin_statut: 'approuvee' },
    { id: 2, article: 12, decision_admin_statut: 'approuvee' },
    { id: 3, article: 13, decision_admin_statut: 'approuvee', date_confirmation_hors_service: '2026-12-01' },
    { id: 4, article: 14, decision_admin_statut: 'refusee' },
  ];
  const articles = [
    { id: 11, statut: 'en_reparation' },
    { id: 12, statut: 'en_stock' },
    { id: 13, statut: 'hors_service' },
    { id: 14, statut: 'en_reparation' },
  ];

  assert.deepEqual(
    reparationsHorsServiceAConfirmer(dossiers, articles).map((dossier) => dossier.id),
    [1],
  );
});
