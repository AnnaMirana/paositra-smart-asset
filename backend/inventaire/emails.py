import logging
import smtplib
import socket
import time

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

TENTATIVES_ENVOI = 3
ERREURS_RESEAU = (
    socket.gaierror,
    TimeoutError,
    ConnectionError,
    smtplib.SMTPConnectError,
    smtplib.SMTPServerDisconnected,
)


def envoyer_email(sujet, message, destinataires):
    derniere_erreur = None

    for tentative in range(1, TENTATIVES_ENVOI + 1):
        try:
            envoyes = send_mail(
                sujet,
                message,
                settings.DEFAULT_FROM_EMAIL,
                destinataires,
                fail_silently=False,
            )
            if envoyes == 1:
                return
            derniere_erreur = RuntimeError("Envoi du message non confirmé.")
        except ERREURS_RESEAU as erreur:
            derniere_erreur = erreur
            logger.warning(
                "Tentative d'envoi e-mail %s/%s échouée (réseau) : %s",
                tentative,
                TENTATIVES_ENVOI,
                erreur,
            )
        except Exception:
            logger.exception("Échec de l'envoi de l'e-mail")
            raise

        if tentative < TENTATIVES_ENVOI:
            time.sleep(tentative)

    logger.error(
        "Échec de l'envoi de l'e-mail après %s tentatives",
        TENTATIVES_ENVOI,
        exc_info=derniere_erreur,
    )
    raise derniere_erreur
