"""
API endpoints pour la gestion des préférences de notification des utilisateurs
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging

from ..db.database import get_db
from ..models.communication import (
    PreferenceNotification, TypeNotification
)
from ..schemas.communication import (
    PreferenceNotification as PreferenceNotificationSchema,
    PreferenceNotificationCreate,
    PreferenceNotificationUpdate
)
from ..utils.auth import verify_token
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant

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
    # Vérifier que l'utilisateur crée sa propre préférence
    user_id = token.get("user_id")
    if preference.utilisateur_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez pas créer des préférences pour un autre utilisateur"
        )
    
    # Vérifier si une préférence existe déjà pour ce type de notification
    existing = db.query(PreferenceNotification).filter(
        PreferenceNotification.utilisateur_id == preference.utilisateur_id,
        PreferenceNotification.type_notification == preference.type_notification
    ).first()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une préférence existe déjà pour ce type de notification"
        )
    
    try:
        # Créer la préférence
        db_preference = PreferenceNotification(**preference.dict())
        db.add(db_preference)
        db.commit()
        db.refresh(db_preference)
        
        return db_preference
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'une préférence: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la préférence"
        )

@router.get("/utilisateur/{utilisateur_id}", response_model=List[PreferenceNotificationSchema])
@tenant_aware_cache(expire=300)
async def get_preferences_utilisateur(
    utilisateur_id: int = Path(..., description="ID de l'utilisateur"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les préférences de notification d'un utilisateur
    """
    # Vérifier que l'utilisateur consulte ses propres préférences
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (user_id != utilisateur_id and 
        not any(role in ["directeur_discipline", "directeur_etudes", "prefet", "secretaire", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de voir les préférences de cet utilisateur"
        )
    
    # Récupérer les préférences
    preferences = db.query(PreferenceNotification).filter(
        PreferenceNotification.utilisateur_id == utilisateur_id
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
    db_preference = db.query(PreferenceNotification).filter(PreferenceNotification.id == preference_id).first()
    
    if not db_preference:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Préférence non trouvée"
        )
    
    # Vérifier que l'utilisateur modifie sa propre préférence
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_preference.utilisateur_id != user_id and 
        not any(role in ["admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez pas modifier les préférences d'un autre utilisateur"
        )
    
    # Mise à jour des champs
    update_data = preference_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_preference, key, value)
    
    try:
        db.commit()
        db.refresh(db_preference)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_preference.tenant_id, f"preferences*")
        
        return db_preference
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une préférence: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de la préférence"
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
    db_preference = db.query(PreferenceNotification).filter(PreferenceNotification.id == preference_id).first()
    
    if not db_preference:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Préférence non trouvée"
        )
    
    # Vérifier que l'utilisateur supprime sa propre préférence
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_preference.utilisateur_id != user_id and 
        not any(role in ["admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez pas supprimer les préférences d'un autre utilisateur"
        )
    
    try:
        db.delete(db_preference)
        db.commit()
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_preference.tenant_id, f"preferences*")
        
        return None
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la suppression d'une préférence: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la suppression de la préférence"
        )

@router.post("/par-defaut/{utilisateur_id}", status_code=status.HTTP_201_CREATED)
async def create_preferences_par_defaut(
    utilisateur_id: int = Path(..., description="ID de l'utilisateur"),
    type_utilisateur: str = Query(..., description="Type d'utilisateur (parent, eleve, enseignant)"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Crée les préférences de notification par défaut pour un utilisateur
    """
    # Vérifier que l'utilisateur crée ses propres préférences
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    tenant_id = token.get("tenant_id", "default")
    
    if (user_id != utilisateur_id and 
        not any(role in ["admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez pas créer des préférences pour un autre utilisateur"
        )
    
    try:
        # Définir les préférences par défaut selon le type d'utilisateur
        preferences_par_defaut = []
        
        if type_utilisateur == "parent":
            # Parents : recevoir toutes les notifications importantes par tous les canaux
            preferences_par_defaut = [
                # Notifications liées à la discipline
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.ABSENCE,
                    canal="app,email,sms",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.RETARD,
                    canal="app,email,sms",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.COMPORTEMENT,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Notifications liées aux résultats
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.RESULTAT,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Notifications liées aux événements et communiqués
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.EVENEMENT,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.COMMUNIQUE,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Messages directs
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.MESSAGE,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                )
            ]
        elif type_utilisateur == "eleve":
            # Élèves : recevoir principalement via l'application
            preferences_par_defaut = [
                # Notifications liées à la discipline
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.ABSENCE,
                    canal="app",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.RETARD,
                    canal="app",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Notifications liées aux résultats
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.RESULTAT,
                    canal="app",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Notifications liées aux événements et communiqués
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.EVENEMENT,
                    canal="app",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.COMMUNIQUE,
                    canal="app",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Messages directs
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.MESSAGE,
                    canal="app",
                    est_active=True,
                    tenant_id=tenant_id
                )
            ]
        elif type_utilisateur == "enseignant":
            # Enseignants : recevoir par application et email
            preferences_par_defaut = [
                # Notifications liées aux événements et communiqués
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.EVENEMENT,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.COMMUNIQUE,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Messages directs
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.MESSAGE,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                )
            ]
        else:
            # Administrateurs et autres rôles
            preferences_par_defaut = [
                # Notifications liées aux événements et communiqués
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.EVENEMENT,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.COMMUNIQUE,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                ),
                # Messages directs
                PreferenceNotification(
                    utilisateur_id=utilisateur_id,
                    type_notification=TypeNotification.MESSAGE,
                    canal="app,email",
                    est_active=True,
                    tenant_id=tenant_id
                )
            ]
        
        # Supprimer les préférences existantes
        db.query(PreferenceNotification).filter(
            PreferenceNotification.utilisateur_id == utilisateur_id
        ).delete()
        
        # Ajouter les nouvelles préférences
        for preference in preferences_par_defaut:
            db.add(preference)
        
        db.commit()
        
        return {
            "message": f"Préférences par défaut créées pour l'utilisateur {utilisateur_id}",
            "count": len(preferences_par_defaut)
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création des préférences par défaut: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création des préférences par défaut"
        )
