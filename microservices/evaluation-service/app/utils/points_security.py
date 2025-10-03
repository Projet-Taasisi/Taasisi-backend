"""
Utilitaires pour la sécurité renforcée des points
Implémente les règles de sécurité spécifiques à la gestion des points.

Règles implémentées:
1. Vérification des droits de modification des points selon le rôle
2. Restrictions spéciales après clôture de période (seul le directeur des études peut modifier)
3. Vérification du statut de paiement des frais scolaires pour l'accès aux points
"""
import os
import requests
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Dict, Optional
import logging

from ..db.database import get_db
from ..models.evaluation import Periode, StatutPeriode, Note, Evaluation
from ..utils.auth import verify_token, directeur_etudes_or_higher

# Configuration du logger
logger = logging.getLogger("evaluation-service.points_security")

# URL du service de comptabilité
COMPTABILITE_SERVICE_URL = os.getenv("COMPTABILITE_SERVICE_URL", "http://comptabilite-service:8006")

async def check_note_modification_allowed(
    note_id: int,
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
) -> bool:
    """
    Vérifie si l'utilisateur a le droit de modifier une note spécifique
    
    Règles:
    1. Si la période est clôturée, seul le directeur des études peut modifier
    2. Si la période est ouverte, l'enseignant du cours ou un utilisateur avec un rôle supérieur peut modifier
    
    Returns:
    - True si la modification est autorisée
    - False sinon (lance une exception HTTPException)
    """
    # Récupérer la note et son évaluation associée
    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note non trouvée"
        )
    
    # Récupérer l'évaluation associée
    evaluation = db.query(Evaluation).filter(Evaluation.id == note.evaluation_id).first()
    if not evaluation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # Récupérer la période associée
    periode = db.query(Periode).filter(Periode.id == evaluation.periode_id).first()
    if not periode:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Vérifier si la période est clôturée
    if periode.est_cloturee:
        # Si période clôturée, vérifier si l'utilisateur est directeur des études
        user_roles = token.get("roles", [])
        if "directeur_etudes" not in user_roles and "admin" not in user_roles and "super_admin" not in user_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Seul le directeur des études peut modifier les notes après clôture de la période"
            )
    else:
        # Si période non clôturée, vérifier si l'utilisateur est l'enseignant du cours ou a un rôle supérieur
        user_id = token.get("user_id")
        if evaluation.enseignant_id != user_id:
            # Si l'utilisateur n'est pas l'enseignant, vérifier s'il a un rôle supérieur
            user_roles = token.get("roles", [])
            if not any(role in user_roles for role in ["titulaire", "directeur_etudes", "admin", "super_admin"]):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Vous n'avez pas les droits nécessaires pour modifier cette note"
                )
    
    return True

async def check_student_payment_status(
    eleve_id: int,
    ecole_id: int,
    token: dict = Depends(verify_token)
) -> bool:
    """
    Vérifie si l'élève est en règle avec ses frais de scolarité
    
    Returns:
    - True si l'élève est en règle ou si l'utilisateur a des droits administratifs
    - False sinon (lance une exception HTTPException pour les parents)
    """
    # Les administrateurs, directeurs et enseignants peuvent toujours voir les points
    user_roles = token.get("roles", [])
    if any(role in user_roles for role in ["enseignant", "titulaire", "directeur_etudes", "admin", "super_admin"]):
        return True
    
    # Pour les parents, vérifier le statut de paiement
    try:
        # Appel au service de comptabilité
        response = requests.get(
            f"{COMPTABILITE_SERVICE_URL}/api/paiements/status",
            params={"eleve_id": eleve_id, "ecole_id": ecole_id},
            headers={"Authorization": f"Bearer {token.get('token')}"}
        )
        
        if response.status_code == 200:
            payment_status = response.json()
            if payment_status.get("en_regle", False):
                return True
            else:
                # Si l'utilisateur est un parent, bloquer l'accès
                if "parent" in user_roles:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Les points ne sont pas disponibles car l'élève n'est pas en règle avec les frais de scolarité"
                    )
                return True  # Autoriser l'accès pour les autres rôles
        else:
            # En cas d'erreur, logger mais autoriser l'accès pour ne pas bloquer le fonctionnement
            logger.error(f"Erreur lors de la vérification du statut de paiement: {response.status_code}")
            return True
            
    except requests.RequestException as e:
        # En cas d'erreur de communication, logger mais autoriser l'accès
        logger.error(f"Erreur de communication avec le service de comptabilité: {str(e)}")
        return True
        
    return True
