"""Référentiel de pannes et solutions courantes, par famille de matériel.

Les fiches sont volontairement génériques : elles servent de base de travail à
l'agent de maintenance, qui confirme, infirme ou enrichit le diagnostic.
Sources principales : guides de dépannage constructeurs (HP, Epson, Canon),
Microsoft Support, supports ESET/Kaspersky et guides UPS/projecteurs.
"""

import unicodedata


def _normaliser(texte):
    texte = unicodedata.normalize('NFKD', texte or '')
    texte = ''.join(c for c in texte if not unicodedata.combining(c))
    return texte.lower()


# (famille, mots-clés) — l'ordre compte : les familles les plus spécifiques
# (cartouche, antivirus...) doivent être testées avant les familles générales.
FAMILLES = [
    ('consommable', ('cartouche', 'toner', 'encre', 'consommable')),
    ('logiciel', ('antivirus', 'licence', 'logiciel', 'office', 'microsoft', 'abonnement')),
    ('scanner', ('scanner', 'numeris', 'numerisation')),
    ('imprimante', ('imprimante', 'printer', 'multifonction', 'photocopieur', 'copieur')),
    ('projecteur', ('projecteur', 'videoprojecteur', 'video projecteur')),
    ('onduleur', ('onduleur', 'ups')),
    ('ecran', ('ecran', 'moniteur', 'monitor', 'affichage')),
    ('reseau', ('routeur', 'switch', 'commutateur', 'modem', 'wifi', 'reseau', 'firewall')),
    ('stockage', ('disque', 'stockage', 'nas', 'cle usb', 'ssd', 'sauvegarde')),
    ('ordinateur', ('ordinateur', 'laptop', 'portable', 'desktop', 'unite centrale', 'pc ')),
]


def famille_pour_type(nom_type_article):
    """Retourne la clé de famille correspondant au libellé d'un type d'article."""
    nom = _normaliser(nom_type_article)
    for famille, mots_cles in FAMILLES:
        if any(mot in nom for mot in mots_cles):
            return famille
    return 'generique'


CATALOGUE = {
    'ordinateur': [
        ('Ordinateur lent', [
            ('Nettoyer le système et désactiver les programmes au démarrage', 'conseil'),
            ('Remplacer le disque par un SSD', 'piece'),
            ('Réinstaller le système d’exploitation', 'conseil'),
        ]),
        ('Ne s’allume pas', [
            ('Vérifier l’alimentation et le chargeur', 'conseil'),
            ('Remplacer le bloc d’alimentation', 'piece'),
        ]),
        ('Surchauffe / arrêts intempestifs', [
            ('Nettoyer les ventilateurs et évacuer la poussière', 'conseil'),
            ('Remplacer le ventilateur', 'piece'),
        ]),
        ('Batterie ne tient plus la charge', [
            ('Remplacer la batterie', 'piece'),
            ('Vérifier le chargeur et les contacts', 'conseil'),
        ]),
        ('Écran noir / affichage absent', [
            ('Tester la sortie vidéo sur un écran externe', 'conseil'),
            ('Remplacer la nappe ou la dalle', 'piece'),
        ]),
        ('Clavier ou pavé tactile défectueux', [
            ('Nettoyer ou reconnecter le clavier', 'conseil'),
            ('Remplacer le clavier', 'piece'),
        ]),
        ('Bruits anormaux (disque ou ventilateur)', [
            ('Contrôler l’état du disque et des ventilateurs', 'conseil'),
            ('Remplacer le disque défaillant', 'piece'),
        ]),
        ('Erreurs système / écran bleu', [
            ('Mettre à jour les pilotes et tester la mémoire', 'conseil'),
            ('Réinstaller le système d’exploitation', 'conseil'),
        ]),
        ('Ne se connecte plus au réseau', [
            ('Vérifier le câble et la configuration réseau', 'conseil'),
            ('Remplacer la carte réseau', 'piece'),
        ]),
        ('Système d’exploitation corrompu', [
            ('Réinstaller le système d’exploitation', 'conseil'),
            ('Remplacer l’article s’il est obsolète', 'remplacement_article'),
        ]),
    ],
    'imprimante': [
        ('Bourrage papier', [
            ('Retirer les feuilles coincées et nettoyer le chemin papier', 'conseil'),
        ]),
        ('Impression pâle ou taches', [
            ('Nettoyer la tête ou le tambour et lancer la calibration', 'conseil'),
            ('Remplacer la cartouche ou le tambour', 'piece'),
        ]),
        ('Cartouche non reconnue', [
            ('Nettoyer les contacts et réinstaller la cartouche', 'conseil'),
            ('Remplacer la cartouche', 'piece'),
        ]),
        ('Impression bloquée dans la file', [
            ('Vider la file d’impression et redémarrer le spouleur', 'conseil'),
        ]),
        ('Imprimante hors ligne / non détectée', [
            ('Vérifier le câble ou le Wi-Fi et réinstaller le pilote', 'conseil'),
            ('Remplacer la carte réseau', 'piece'),
        ]),
        ('Bruit anormal à l’impression', [
            ('Vérifier les rouleaux et l’unité de fusion', 'conseil'),
            ('Remplacer les rouleaux d’entraînement', 'piece'),
        ]),
        ('Papier non fixé / erreur de fusion', [
            ('Remplacer l’unité de fusion', 'piece'),
        ]),
        ('Chargement papier impossible', [
            ('Remplacer le kit d’entraînement du papier', 'piece'),
        ]),
    ],
    'scanner': [
        ('Scanner non détecté', [
            ('Réinstaller le pilote et vérifier le câble', 'conseil'),
            ('Remplacer le câble ou la carte USB', 'piece'),
        ]),
        ('Traînées ou lignes sur les scans', [
            ('Nettoyer la vitre et les rouleaux', 'conseil'),
            ('Remplacer les rouleaux d’entraînement', 'piece'),
        ]),
        ('Bourrages de documents (ADF)', [
            ('Nettoyer les rouleaux et retirer les feuilles coincées', 'conseil'),
            ('Remplacer les rouleaux ADF', 'piece'),
        ]),
        ('Scans flous ou déformés', [
            ('Nettoyer la vitre et vérifier l’alignement', 'conseil'),
        ]),
        ('Pages blanches à la numérisation', [
            ('Vérifier le mode recto/verso et l’exposition', 'conseil'),
        ]),
    ],
    'logiciel': [
        ('Licence expirée', [
            ('Renouveler la licence', 'conseil'),
            ('Activer une nouvelle clé', 'conseil'),
        ]),
        ('Clé de licence invalide ou déjà utilisée', [
            ('Vérifier la clé et le nombre de postes autorisés', 'conseil'),
            ('Désactiver l’ancien poste puis réactiver', 'conseil'),
        ]),
        ('Activation impossible', [
            ('Vérifier la date système et la connexion Internet', 'conseil'),
            ('Contacter l’éditeur pour une réactivation', 'conseil'),
        ]),
        ('Mises à jour bloquées', [
            ('Vérifier la connexion et relancer la mise à jour', 'conseil'),
        ]),
        ('Protection désactivée', [
            ('Réactiver la protection et vérifier les stratégies', 'conseil'),
        ]),
        ('Erreur à l’installation', [
            ('Désinstaller l’ancienne version puis réinstaller', 'conseil'),
        ]),
    ],
    'onduleur': [
        ('Batterie ne prend plus le relais', [
            ('Remplacer les batteries de l’onduleur', 'piece'),
        ]),
        ('Alarme sonore permanente', [
            ('Réduire la charge connectée et vérifier la batterie', 'conseil'),
        ]),
        ('Ne s’allume pas / pas de sortie', [
            ('Vérifier le fusible et la prise', 'conseil'),
            ('Remplacer les batteries', 'piece'),
        ]),
        ('Surchauffe', [
            ('Dégager la ventilation et nettoyer les grilles', 'conseil'),
        ]),
        ('Autonomie très réduite', [
            ('Remplacer les batteries', 'piece'),
        ]),
        ('Bruit excessif du transformateur', [
            ('Faire contrôler l’onduleur', 'conseil'),
            ('Remplacer l’appareil', 'remplacement_article'),
        ]),
    ],
    'projecteur': [
        ('Image trop sombre', [
            ('Changer la lampe', 'piece'),
            ('Nettoyer la lentille et le filtre', 'conseil'),
        ]),
        ('Pas d’image', [
            ('Vérifier la source HDMI et le câble', 'conseil'),
            ('Remplacer le câble ou la lampe', 'piece'),
        ]),
        ('Arrêts intempestifs / surchauffe', [
            ('Nettoyer le filtre et les ventilateurs', 'conseil'),
            ('Remplacer le ventilateur', 'piece'),
        ]),
        ('Image floue', [
            ('Régler la mise au point et nettoyer la lentille', 'conseil'),
        ]),
        ('Lampe clignote / erreur lampe', [
            ('Remplacer la lampe', 'piece'),
        ]),
        ('Télécommande sans effet', [
            ('Vérifier les piles et le capteur infrarouge', 'conseil'),
        ]),
    ],
    'ecran': [
        ('Écran ne s’allume pas', [
            ('Vérifier le câble et l’alimentation', 'conseil'),
            ('Remplacer le bloc d’alimentation', 'piece'),
        ]),
        ('Image saccadée ou scintillement', [
            ('Vérifier le câble et la fréquence d’affichage', 'conseil'),
        ]),
        ('Pixels morts / taches', [
            ('Nettoyer l’écran', 'conseil'),
            ('Remplacer l’écran', 'remplacement_article'),
        ]),
        ('Pas de signal', [
            ('Vérifier l’entrée source et le câble', 'conseil'),
        ]),
    ],
    'reseau': [
        ('Pas de connexion Internet', [
            ('Vérifier les câbles et redémarrer l’équipement', 'conseil'),
        ]),
        ('Wi-Fi instable', [
            ('Repositionner l’équipement et limiter les interférences', 'conseil'),
        ]),
        ('Port réseau défectueux', [
            ('Tester un autre port ou un autre câble', 'conseil'),
            ('Remplacer le switch', 'remplacement_article'),
        ]),
        ('Redémarrages répétés', [
            ('Vérifier l’alimentation et la ventilation', 'conseil'),
        ]),
        ('Configuration perdue', [
            ('Restaurer la sauvegarde de configuration', 'conseil'),
        ]),
    ],
    'consommable': [
        ('Cartouche vide', [
            ('Remplacer la cartouche', 'piece'),
        ]),
        ('Impression pâle', [
            ('Remuer le toner puis remplacer la cartouche si nécessaire', 'conseil'),
        ]),
        ('Cartouche non reconnue', [
            ('Nettoyer les contacts', 'conseil'),
            ('Remplacer la cartouche', 'piece'),
        ]),
        ('Fuite de toner', [
            ('Nettoyer et remplacer la cartouche', 'piece'),
        ]),
    ],
    'stockage': [
        ('Disque non détecté', [
            ('Tester le câble et un autre port', 'conseil'),
            ('Remplacer le disque', 'remplacement_article'),
        ]),
        ('Bruit anormal / cliquetis', [
            ('Sauvegarder les données et remplacer le disque', 'piece'),
        ]),
        ('Capacité pleine', [
            ('Nettoyer ou archiver les données', 'conseil'),
        ]),
        ('Erreurs de lecture / écriture', [
            ('Vérifier le disque et sauvegarder les données', 'conseil'),
            ('Remplacer le disque', 'piece'),
        ]),
    ],
    'generique': [
        ('Ne s’allume plus', [
            ('Vérifier l’alimentation et le câble', 'conseil'),
            ('Faire contrôler l’appareil', 'conseil'),
        ]),
        ('Fonctionnement erratique', [
            ('Redémarrer et vérifier les connexions', 'conseil'),
        ]),
        ('Bruit anormal', [
            ('Identifier l’origine et faire contrôler l’appareil', 'conseil'),
        ]),
        ('Panne inconnue', [
            ('Diagnostic approfondi par l’agent de maintenance', 'conseil'),
        ]),
    ],
}


def fiches_pour_type(nom_type_article):
    """Retourne la liste (panne, solutions) applicable au type d'article."""
    return CATALOGUE[famille_pour_type(nom_type_article)]
