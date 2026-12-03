"""Configuration réservée aux tests automatisés.

Utilisation :
    python manage.py test --settings=config.settings_test --noinput
    python manage.py migrate --settings=config.settings_test

La base ciblée doit être une base dédiée dont le nom commence par ``test_``
ou se termine par ``_test``. Le contrôle ci-dessous empêche d'utiliser la base
de développement par erreur.
"""
import os

from django.core.exceptions import ImproperlyConfigured

# Valeur de test uniquement : elle ne doit jamais servir en production.
os.environ.setdefault('DJANGO_SECRET_KEY', 'test-only-secret-not-for-production')

from .settings import *  # noqa: F401,F403,E402


TEST_DB_NAME = os.environ.get('TEST_DB_NAME', 'paositra_test')

if not (TEST_DB_NAME.startswith('test_') or TEST_DB_NAME.endswith('_test')):
    raise ImproperlyConfigured(
        "TEST_DB_NAME doit commencer par 'test_' ou se terminer par '_test'."
    )

if TEST_DB_NAME == DATABASES['default']['NAME']:
    raise ImproperlyConfigured(
        "TEST_DB_NAME doit être différent de DB_NAME (base de développement)."
    )

DEBUG = False
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']

# Toutes les commandes lancées avec cette configuration ciblent la base de test.
DATABASES['default']['NAME'] = TEST_DB_NAME
DATABASES['default']['TEST'] = {'NAME': TEST_DB_NAME}

# Les e-mails ne partent pas : ils restent en mémoire pour les assertions.
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Hachage rapide, réservé aux tests.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
