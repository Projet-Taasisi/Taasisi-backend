"""
API endpoints pour la gestion des événements scolaires
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging
from datetime import date

from app.db.database import get_db
from app.models.communication import TypeEvenement, StatutCommunication
from app.schemas.communication import (
    Evenement as EvenementSchema,
    EvenementCreate,
    EvenementUpdate,
    EvenementDetail
)
from app.utils.auth import verify_token, secretaire_or_higher
from app.utils.error_handling import NotFoundError, ForbiddenError
from app.utils.cache import tenant_aware_cache
from app.services.evenement_service import EvenementService

# Configuration du logger
logger = logging.getLogger("communication-service.evenements")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=EvenementDetail, status_code=status.HTTP_201_CREATED)
async def create_evenement(
    evenement: EvenementCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(secretaire_or_higher)
):
    """
    Crée un nouvel événement scolaire
    Nécessite le rôle de secrétaire ou supérieur
    """
    try:
        # Utiliser le service pour créer l'événement
        result = await EvenementService.create_evenement(
            db=db,
            evenement=evenement,
            user_id=token.get("user_id"),
            tenant_id=token.get("tenant_id")
        )
        
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création de l'événement"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'un événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la création de l'événement: {str(e)}"
        )


@router.get("/", response_model=List[EvenementSchema])
@tenant_aware_cache(prefix="evenements_list", ttl=300)
async def get_evenements(
    type_evenement: Optional[TypeEvenement] = Query(None, description="Filtrer par type d'événement"),
    date_debut: Optional[date] = Query(None, description="Filtrer par date de début"),
    date_fin: Optional[date] = Query(None, description="Filtrer par date de fin"),
    lieu: Optional[str] = Query(None, description="Filtrer par lieu"),
    organisateur: Optional[str] = Query(None, description="Filtrer par organisateur"),
    mots_cles: Optional[str] = Query(None, description="Filtrer par mots-clés"),
    a_venir: Optional[bool] = Query(None, description="Si vrai, renvoie seulement les événements à venir"),
    expediteur_id: Optional[int] = Query(None, description="Filtrer par expéditeur"),
    statut: Optional[StatutCommunication] = Query(None, description="Filtrer par statut"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Récupère la liste des événements avec filtrage possible
    
    Cette route permet de récupérer tous les événements avec des options de filtrage.
    
    Paramètres de filtrage :
    - **type_evenement**: Type d'événement (REUNION, SORTIE, etc.)
    - **date_debut**: Date de début minimum (format YYYY-MM-DD)
    - **date_fin**: Date de fin maximum (format YYYY-MM-DD)
    - **lieu**: Recherche par lieu (partiel)
    - **organisateur**: Recherche par organisateur (partiel)
    - **mots_cles**: Recherche par mots-clés (séparés par des virgules)
    - **a_venir**: Si true, uniquement les événements à venir
    - **expediteur_id**: Filtrer par ID d'expéditeur
    - **statut**: Filtrer par statut de communication
    
    Pagination :
    - **skip**: Nombre d'éléments à sauter
    - **limit**: Nombre maximum d'éléments à retourner
    
    Exemple de requête :
    ```
    GET /api/evenements/?type_evenement=REUNION&a_venir=true&limit=10
    ```
    
    Exemple de réponse :
    ```json
    [
        {
            "id": 1,
            "communication": {
                "id": 1,
                "titre": "Réunion parents-professeurs",
                "statut": "ENVOYE",
                "expediteur": {
                    "id": 1,
                    "nom": "Dupont",
                    "prenom": "Jean"
                }
            },
            "date_debut": "2025-06-15",
            "date_fin": "2025-06-15",
            "heure_debut": "18:00:00",
            "heure_fin": "21:00:00",
            "lieu": "Salle polyvalente",
            "type_evenement": "REUNION"
        }
    ]
    ```
    """
    try:
        # Utiliser le service pour récupérer les événements
        evenements = await EvenementService.get_evenements(
            db=db,
            tenant_id=token.get("tenant_id"),
            type_evenement=type_evenement,
            date_debut=date_debut,
            date_fin=date_fin,
            lieu=lieu,
            organisateur=organisateur,
            mots_cles=mots_cles,
            a_venir=a_venir,
            expediteur_id=expediteur_id,
            statut=statut,
            skip=skip,
            limit=limit
        )
        
        return evenements
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des événements: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la récupération des événements: {str(e)}"
        )


@router.get("/{evenement_id}", response_model=EvenementDetail)
@tenant_aware_cache(prefix="evenement_detail", ttl=300)
async def get_evenement(
    evenement_id: int,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Récupère les détails d'un événement spécifique
    
    Cette route permet d'obtenir toutes les informations détaillées d'un événement.
    
    Paramètres :
    - **evenement_id**: ID de l'événement à récupérer (entier)
    
    Exemple de requête :
    ```
    GET /api/evenements/42
    ```
    
    Exemple de réponse :
    ```json
    {
        "id": 42,
        "communication": {
            "id": 65,
            "titre": "Fête de fin d'année",
            "contenu": "Nous vous invitons à la fête de fin d'année de l'école...",
            "statut": "ENVOYE",
            "date_creation": "2025-04-15T10:30:00",
            "date_envoi": "2025-04-15T10:35:00",
            "expediteur": {
                "id": 5,
                "nom": "Martin",
                "prenom": "Sophie"
            },
            "destinataires": [
                {
                    "groupe_id": 3,
                    "nom_groupe": "Parents d'élèves",
                    "type_destinataire": "GROUPE"
                }
            ],
            "pieces_jointes": [
                {
                    "id": 12,
                    "nom": "programme.pdf",
                    "type": "application/pdf",
                    "taille": 245789
                }
            ]
        },
        "date_debut": "2025-06-30",
        "date_fin": "2025-06-30",
        "heure_debut": "14:00:00",
        "heure_fin": "18:00:00",
        "lieu": "Cour de l'école",
        "type_evenement": "EVENEMENT_SCOLAIRE",
        "organisateur": "Comité des fêtes",
        "capacite": 500,
        "frais": 0.0,
        "est_public": true,
        "inscription_requise": false,
        "url_inscription": null,
        "mots_cles": ["fête", "fin d'année", "spectacle"]
    }
    ```
    """
    try:
        # Utiliser le service pour récupérer l'événement
        evenement = await EvenementService.get_evenement(
            db=db,
            evenement_id=evenement_id,
            tenant_id=token.get("tenant_id")
        )
        
        return evenement
    except NotFoundError as e:
        logger.error(f"Evénement non trouvé: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evénement {evenement_id} non trouvé"
        )
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de l'événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la récupération de l'événement: {str(e)}"
        )

@router.put("/{evenement_id}", response_model=EvenementDetail)
async def update_evenement(
    evenement_id: int,
    evenement_update: EvenementUpdate,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(secretaire_or_higher)
):
    """
    Met à jour un événement existant
    
    Cette route permet de modifier les informations d'un événement existant.
    Nécessite au minimum le rôle "secrétaire" ou supérieur.
    
    Paramètres :
    - **evenement_id**: ID de l'événement à mettre à jour (entier)
    - **evenement_update**: Données de mise à jour de l'événement (corps de la requête)
    
    Exemple de requête :
    ```
    PUT /api/evenements/42
    ```
    
    Corps de la requête :
    ```json
    {
        "lieu": "Gymnase municipal",
        "heure_debut": "15:30:00",
        "heure_fin": "19:00:00",
        "communication": {
            "titre": "Fête de fin d'année (mise à jour)",
            "contenu": "Nous vous informons que la fête de fin d'année a été déplacée au gymnase..."
        }
    }
    ```
    
    Exemple de réponse :
    ```json
    {
        "id": 42,
        "communication": {
            "id": 65,
            "titre": "Fête de fin d'année (mise à jour)",
            "contenu": "Nous vous informons que la fête de fin d'année a été déplacée au gymnase...",
            "statut": "ENVOYE",
            "expediteur": {
                "id": 5,
                "nom": "Martin",
                "prenom": "Sophie"
            }
        },
        "date_debut": "2025-06-30",
        "date_fin": "2025-06-30",
        "heure_debut": "15:30:00",
        "heure_fin": "19:00:00",
        "lieu": "Gymnase municipal",
        "type_evenement": "EVENEMENT_SCOLAIRE",
        "organisateur": "Comité des fêtes",
        "capacite": 500,
        "frais": 0.0,
        "est_public": true,
        "inscription_requise": false,
        "url_inscription": null,
        "mots_cles": ["fête", "fin d'année", "spectacle"]
    }
    ```
    """
    try:
        # Utiliser le service pour mettre à jour l'événement
        evenement = await EvenementService.update_evenement(
            db=db,
            evenement_id=evenement_id,
            update_data=evenement_update,
            user_id=token.get("user_id"),
            tenant_id=token.get("tenant_id"),
            user_role=token.get("role")
        )
        
        # Invalider le cache pour cet événement
        # Note: L'invalidation du cache est gérée par le service
        
        return evenement
    except NotFoundError as e:
        logger.error(f"Evénement non trouvé: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evénement {evenement_id} non trouvé"
        )
    except ForbiddenError as e:
        logger.error(f"Accès refusé pour la mise à jour de l'événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la mise à jour de l'événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la mise à jour de l'événement: {str(e)}"
        )

@router.delete("/{evenement_id}", status_code=status.HTTP_200_OK)
async def delete_evenement(
    evenement_id: int,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(secretaire_or_higher)
):
    """
    Supprime un événement existant
    
    Cette route permet de supprimer définitivement un événement.
    Nécessite le rôle de directeur ou admin. Attention : cette action est irréversible.
    
    Paramètres :
    - **evenement_id**: ID de l'événement à supprimer (entier)
    
    Exemple de requête :
    ```
    DELETE /api/evenements/42
    ```
    
    Exemple de réponse :
    ```json
    {
        "success": true,
        "message": "Événement 42 supprimé avec succès"
    }
    ```
    
    Codes d'erreur possibles :
    - **404**: Événement non trouvé
    - **403**: Accès refusé (rôle insuffisant)
    - **500**: Erreur interne du serveur
    """
    try:
        # Utiliser le service pour supprimer l'événement
        result = await EvenementService.delete_evenement(
            db=db,
            evenement_id=evenement_id,
            user_id=token.get("user_id"),
            tenant_id=token.get("tenant_id"),
            user_role=token.get("role")
        )
        
        return result
    except NotFoundError as e:
        logger.error(f"Evénement non trouvé: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evénement {evenement_id} non trouvé"
        )
    except ForbiddenError as e:
        logger.error(f"Accès refusé pour la suppression de l'événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la suppression de l'événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la suppression de l'événement: {str(e)}"
        )
