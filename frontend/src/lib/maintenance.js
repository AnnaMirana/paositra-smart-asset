export function articleEnReparation(reparation, articles) {
  return Boolean(articles?.some(
    (article) => article.id === reparation.article && article.statut === 'en_reparation',
  ));
}

export function reparationsHorsServiceAConfirmer(reparations, articles) {
  return reparations.filter((reparation) => (
    reparation.decision_admin_statut === 'approuvee'
    && !reparation.date_confirmation_hors_service
    && articleEnReparation(reparation, articles)
  ));
}
