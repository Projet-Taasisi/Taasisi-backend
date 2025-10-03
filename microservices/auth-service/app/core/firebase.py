import os
import firebase_admin
from firebase_admin import auth, credentials
from app.core.config import settings

# Le chemin vers le fichier de clé est fourni par la variable d'environnement.
# C'est la méthode recommandée par Google pour le développement et la production.
SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

cred = None
if SERVICE_ACCOUNT_FILE:
    try:
        cred = credentials.Certificate(SERVICE_ACCOUNT_FILE)
    except Exception as e:
        print(f"ERREUR: Impossible de charger le fichier de credentials Firebase: {e}")
else:
    print("AVERTISSEMENT: 'GOOGLE_APPLICATION_CREDENTIALS' n'est pas définie.")

# Initialiser l'app Firebase Admin uniquement si les credentials sont valides
if not firebase_admin._apps:
    if cred and settings.FIREBASE_PROJECT_ID:
        try:
            firebase_admin.initialize_app(
                cred, {"projectId": settings.FIREBASE_PROJECT_ID}
            )
            print("Firebase Admin SDK initialisé avec succès.")
        except Exception as e:
            print(f"ERREUR: Impossible d'initialiser Firebase Admin SDK: {e}")
    else:
        print(
            "AVERTISSEMENT: Initialisation de Firebase Admin sautée. "
            "Les credentials ou le FIREBASE_PROJECT_ID sont manquants."
        )

# Exporter le module d'authentification pour un accès facile dans l'application
firebase_auth = auth
