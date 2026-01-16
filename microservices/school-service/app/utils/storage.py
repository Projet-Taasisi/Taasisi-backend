"""
Utilitaire pour la gestion du stockage des fichiers (justificatifs, etc.).
"""

import os
import shutil
import uuid
from datetime import datetime
from fastapi import UploadFile

UPLOAD_DIR = "uploads/justificatifs"

# S'assurer que le dossier existe
os.makedirs(UPLOAD_DIR, exist_ok=True)


async def save_upload_file(upload_file: UploadFile) -> str:
    """
    Sauvegarde un fichier uploadé localement et retourne son chemin/URL.
    """
    # Générer un nom unique
    extension = os.path.splitext(upload_file.filename)[1]
    filename = (
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex}{extension}"
    )
    file_path = os.path.join(UPLOAD_DIR, filename)

    # Écrire le fichier
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)

    # Retourner l'URL relative (simulée pour l'instant)
    return f"/static/uploads/justificatifs/{filename}"


def delete_file(file_path: str):
    """
    Supprime un fichier physique.
    """
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        print(f"Erreur lors de la suppression du fichier {file_path}: {e}")
