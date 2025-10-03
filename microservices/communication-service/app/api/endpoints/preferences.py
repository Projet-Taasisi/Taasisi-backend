"""
API endpoints pour la gestion des préférences de notification des utilisateurs
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging

from app.db.database import get_db
from app.models.communication import (
    PreferenceNotification, TypeNotification
)
from app.schemas.communication import (
    PreferenceNotification as PreferenceNotificationSchema,
    PreferenceNotificationCreate,
    PreferenceNotificationUpdate
)
from app.utils.auth import verify_token
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant

# Configuration du logger
logger = logging.getLogger("communication-service.preferences")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=PreferenceNotificationSchema, status_code=status.HTTP_201_CREATED)
async def create_preference(
    preference: PreferenceNotificationCreate,
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Crée une nouvelle préférence de notification pour un utilisateur
    """
    try:
        # Vérifier que l'utilisateur a le droit de créer des préférences pour cet utilisateur
        if preference.utilisateur_id != token.get("user_id") and token.get("role") not in ["admin", "directeur"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Vous n'êtes pas autorisé à gérer les préférences de cet utilisateur"
            )
        
        # Vérifier si la préférence existe déjà
        existing = db.query(PreferenceNotification).filter(
            PreferenceNotification.utilisateur_id == preference.utilisateur_id,
            PreferenceNotification.type_notification == preference.type_notification,
            PreferenceNotification.tenant_id == preference.tenant_id
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Une préférence pour ce type de notification existe déjà pour cet utilisateur"
            )
        
        # Créer la préférence
        db_preference = PreferenceNotification(**preference.dict())
        
        db.add(db_preference)
        db.commit()
        db.refresh(db_preference)
        
        return db_preference
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création de la préférence"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'une préférence: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la création de la préférence: {str(e)}"
        )

@router.get("/utilisateur/{utilisateur_id}", response_model=List[PreferenceNotificationSchema])
@tenant_aware_cache(prefix="preferences_utilisateur", ttl=300)
async def get_preferences_utilisateur(
    utilisateur_id: int = Path(..., description="ID de l'utilisateur"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les préférences de notification d'un utilisateur
    """
    # Vérifier que l'utilisateur a le droit de consulter ces préférences
    if utilisateur_id != token.get("user_id") and token.get("role") not in ["admin", "directeur"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'êtes pas autorisé à consulter les préférences de cet utilisateur"
        )
    
    preferences = db.query(PreferenceNotification).filter(
        PreferenceNotification.utilisateur_id == utilisateur_id,
        PreferenceNotification.tenant_id == token.get("tenant_id")
    ).all()
    
    return preferences

@router.put("/{preference_id}", response_model=PreferenceNotificationSchema)
async def update_preference(
    preference_id: int = Path(..., description="ID de la préférence"),
    preference_update: PreferenceNotificationUpdate = Depends(),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Met à jour une préférence de notification existante
    """
    # Récupérer la préférence
    preference = db.query(PreferenceNotification).filter(
        PreferenceNotification.id == preference_id,
        PreferenceNotification.tenant_id == token.get("tenant_id")
    ).first()
    
    if not preference:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Préférence avec l'ID {preference_id} non trouvée"
        )
    
    # Vérifier que l'utilisateur a le droit de modifier cette préférence
    if preference.utilisateur_id != token.get("user_id") and token.get("role") not in ["admin", "directeur"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'êtes pas autorisé à modifier les préférences de cet utilisateur"
        )
    
    try:
        # Mettre à jour la préférence
        for key, value in preference_update.dict(exclude_unset=True).items():
            setattr(preference, key, value)
        
        preference.date_mise_a_jour = datetime.now()
        
        db.commit()
        db.refresh(preference)
        
        # Invalider le cache
        invalidate_cache_for_tenant(
            f"preferences_utilisateur:{preference.utilisateur_id}", token.get("tenant_id")
        )
        
        return preference
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une préférence: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la mise à jour de la préférence: {str(e)}"
        )

@router.delete("/{preference_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preference(
    preference_id: int = Path(..., description="ID de la préférence"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Supprime une préférence de notification
    """
    # Récupérer la préférence
    preference = db.query(PreferenceNotification).filter(
        PreferenceNotification.id == preference_id,
        PreferenceNotification.tenant_id == token.get("tenant_id")
    ).first()
    
    if not preference:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Préférence avec l'ID {preference_id} non trouvée"
        )
    
    # Vérifier que l'utilisateur a le droit de supprimer cette préférence
    if preference.utilisateur_id != token.get("user_id") and token.get("role") not in ["admin", "directeur"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'êtes pas autorisé à supprimer les préférences de cet utilisateur"
        )
    
    try:
        # Supprimer la préférence
        db.delete(preference)
        db.commit()
        
        # Invalider le cache
        invalidate_cache_for_tenant(
            f"preferences_utilisateur:{preference.utilisateur_id}", token.get("tenant_id")
        )
        
        return None
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la suppression d'une préférence: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la suppression de la préférence: {str(e)}"
        )

@router.post("/par-defaut/utilisateur/{utilisateur_id}", status_code=status.HTTP_201_CREATED)
async def create_preferences_par_defaut(
    utilisateur_id: int = Path(..., description="ID de l'utilisateur"),
    type_utilisateur: str = Query(..., description="Type d'utilisateur (parent, eleve, enseignant)"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Crée les préférences de notification par défaut pour un utilisateur
    """
    # Vérifier que l'utilisateur a le droit de créer des préférences pour cet utilisateur
    if utilisateur_id != token.get("user_id") and token.get("role") not in ["admin", "directeur"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'êtes pas autorisé à gérer les préférences de cet utilisateur"
        )
    
    # Vérifier si le type d'utilisateur est valide
    if type_utilisateur not in ["parent", "eleve", "enseignant", "personnel"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Type d'utilisateur invalide"
        )
    
    try:
        # Supprimer les préférences existantes
        db.query(PreferenceNotification).filter(
            PreferenceNotification.utilisateur_id == utilisateur_id,
            PreferenceNotification.tenant_id == token.get("tenant_id")
        ).delete()
        
        # Créer les préférences par défaut selon le type d'utilisateur
        preferences_par_defaut = []
        
        # Préférences communes à tous les types d'utilisateur
        preferences_communes = [
            {"type_notification": TypeNotification.SYSTEME, "email": True, "push": True, "sms": False},
            {"type_notification": TypeNotification.MAINTENANCE, "email": True, "push": True, "sms": False},
        ]
        
        # Préférences spécifiques selon le type d'utilisateur
        if type_utilisateur == "parent":
            preferences_specifiques = [
                {"type_notification": TypeNotification.ABSENCE, "email": True, "push": True, "sms": True},
                {"type_notification": TypeNotification.RETARD, "email": True, "push": True, "sms": True},
                {"type_notification": TypeNotification.NOTE, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.EVENEMENT, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.COMMUNIQUE, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.PAIEMENT, "email": True, "push": True, "sms": True},
            ]
        elif type_utilisateur == "eleve":
            preferences_specifiques = [
                {"type_notification": TypeNotification.ABSENCE, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.RETARD, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.NOTE, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.EVENEMENT, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.COMMUNIQUE, "email": True, "push": True, "sms": False},
            ]
        elif type_utilisateur == "enseignant":
            preferences_specifiques = [
                {"type_notification": TypeNotification.EVENEMENT, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.COMMUNIQUE, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.REUNION, "email": True, "push": True, "sms": True},
            ]
        else:  # personnel
            preferences_specifiques = [
                {"type_notification": TypeNotification.EVENEMENT, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.COMMUNIQUE, "email": True, "push": True, "sms": False},
                {"type_notification": TypeNotification.REUNION, "email": True, "push": True, "sms": True},
            ]
        
        # Fusionner les préférences communes et spécifiques
        preferences_par_defaut = preferences_communes + preferences_specifiques
        
        # Créer les préférences dans la base de données
        for pref in preferences_par_defaut:
            db_preference = PreferenceNotification(
                utilisateur_id=utilisateur_id,
                type_notification=pref["type_notification"],
                email=pref["email"],
                push=pref["push"],
                sms=pref["sms"],
                tenant_id=token.get("tenant_id")
            )
            db.add(db_preference)
        
        db.commit()
        
        # Invalider le cache
        invalidate_cache_for_tenant(
            f"preferences_utilisateur:{utilisateur_id}", token.get("tenant_id")
        )
        
        # Retourner les préférences créées
        return db.query(PreferenceNotification).filter(
            PreferenceNotification.utilisateur_id == utilisateur_id,
            PreferenceNotification.tenant_id == token.get("tenant_id")
        ).all()
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création des préférences par défaut: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la création des préférences par défaut: {str(e)}"
        )
