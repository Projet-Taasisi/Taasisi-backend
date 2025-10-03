"""
Endpoints API pour les notifications consolidées.

Ce module expose les APIs pour la gestion centralisée des notifications
provenant de tous les microservices (school-service, evaluation-service, etc.).
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from datetime import datetime

from ..db.database import get_async_db
from ..services.notifications_consolidees import NotificationsConsolideesService
from ..schemas.notifications import (
    NotificationCreate, NotificationUpdate, Notification, NotificationDetail,
    NotificationList, StatistiquesNotifications, RapportNotifications,
    NotificationAbsenceRepetee, NotificationTauxPresenceCritique,
    NotificationIncidentDisciplinaire, NotificationBulletinDisponible,
    NotificationFraisImpaye
)
from ..models.communication import (
    TypeNotification, StatutNotification, PrioriteNotification, NiveauAlerte
)
from ..core.security import get_current_user, require_roles
from ..core.config import get_settings

router = APIRouter()
settings = get_settings()


@router.post("/", response_model=Notification, status_code=201)
async def creer_notification(
    notification_data: NotificationCreate,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Crée une nouvelle notification dans le système consolidé.
    
    Cette API permet aux autres microservices de créer des notifications
    centralisées dans le communication-service.
    """
    try:
        # Extraire le tenant_id depuis les headers ou l'utilisateur
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Tenant ID requis dans les headers (X-Tenant-ID)"
            )
        
        # Créer la notification
        notification = await NotificationsConsolideesService.creer_notification(
            db=db,
            notification_data=notification_data,
            tenant_id=tenant_id
        )
        
        return notification
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la création de la notification: {str(e)}"
        )


@router.get("/", response_model=NotificationList)
async def obtenir_notifications(
    request: Request,
    destinataire_id: Optional[str] = Query(None, description="ID du destinataire"),
    type_notification: Optional[TypeNotification] = Query(None, description="Type de notification"),
    statut: Optional[StatutNotification] = Query(None, description="Statut de la notification"),
    service_origine: Optional[str] = Query(None, description="Service d'origine"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à ignorer"),
    limit: int = Query(50, ge=1, le=100, description="Nombre d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
):
    """
    SÉCURISÉ: Récupère les notifications avec isolation multi-tenant stricte.
    
    Permet de filtrer par destinataire, type, statut, service d'origine, etc.
    SÉCURITÉ: Validation tenant_id obligatoire et filtrage strict.
    """
    try:
        # SÉCURITÉ CRITIQUE: Extraction tenant_id depuis middleware sécurisé
        tenant_id = getattr(request.state, 'tenant_id', None)
        
        if not tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Tenant ID manquant"
            )
        
        # SÉCURITÉ CRITIQUE: Validation que l'utilisateur appartient au tenant
        user_tenant = str(current_user.get("ecole_id") or current_user.get("tenant_id"))
        if user_tenant != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Violation isolation multi-tenant"
            )
        
        # SÉCURITÉ: Filtrage par utilisateur si pas admin
        user_roles = current_user.get("roles", [])
        is_admin = any(role in ["ADMIN", "DIRECTEUR", "PREFET"] for role in user_roles)
        
        if not is_admin and not destinataire_id:
            destinataire_id = current_user.get("user_id")
        elif not is_admin and destinataire_id != current_user.get("user_id"):
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Consultation notifications autres utilisateurs interdite"
            )
        
        notifications = await NotificationsConsolideesService.obtenir_notifications(
            db=db,
            tenant_id=tenant_id,
            destinataire_id=destinataire_id,
            type_notification=type_notification,
            statut=statut,
            service_origine=service_origine,
            skip=skip,
            limit=limit
        )
        
        return notifications
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération des notifications: {str(e)}"
        )


@router.get("/{notification_id}", response_model=NotificationDetail)
async def obtenir_notification(
    notification_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
):
    """
    SÉCURISÉ: Récupère une notification spécifique avec isolation multi-tenant stricte.
    """
    try:
        # SÉCURITÉ CRITIQUE: Extraction tenant_id depuis middleware sécurisé
        tenant_id = getattr(request.state, 'tenant_id', None)
        
        if not tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Tenant ID manquant"
            )
        
        # SÉCURITÉ CRITIQUE: Validation que l'utilisateur appartient au tenant
        user_tenant = str(current_user.get("ecole_id") or current_user.get("tenant_id"))
        if user_tenant != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Violation isolation multi-tenant"
            )
        
        # SÉCURITÉ: Récupérer la notification avec validation tenant_id
        notification = await NotificationsConsolideesService.obtenir_notification_par_id(
            db=db,
            notification_id=notification_id,
            tenant_id=tenant_id
        )
        
        if not notification:
            raise HTTPException(
                status_code=404,
                detail="Notification non trouvée ou accès non autorisé"
            )
        
        # SÉCURITÉ: Vérifier que l'utilisateur peut accéder à cette notification
        user_roles = current_user.get("roles", [])
        is_admin = any(role in ["ADMIN", "DIRECTEUR", "PREFET"] for role in user_roles)
        
        if not is_admin and notification.destinataire_id != current_user.get("user_id"):
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Consultation notification autre utilisateur interdite"
            )
        
        return notification
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération de la notification: {str(e)}"
        )


@router.put("/{notification_id}/marquer-lue", response_model=dict)
async def marquer_notification_lue(
    notification_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
):
    """
    SÉCURISÉ: Marque une notification comme lue avec isolation multi-tenant stricte.
    """
    try:
        # SÉCURITÉ CRITIQUE: Extraction tenant_id depuis middleware sécurisé
        tenant_id = getattr(request.state, 'tenant_id', None)
        utilisateur_id = current_user.get("user_id")
        
        if not tenant_id or not utilisateur_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Tenant ID ou utilisateur manquant"
            )
        
        # SÉCURITÉ CRITIQUE: Validation que l'utilisateur appartient au tenant
        user_tenant = str(current_user.get("ecole_id") or current_user.get("tenant_id"))
        if user_tenant != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Violation isolation multi-tenant"
            )
        
        # SÉCURITÉ: Vérifier d'abord que la notification existe et appartient au tenant
        notification = await NotificationsConsolideesService.obtenir_notification_par_id(
            db=db,
            notification_id=notification_id,
            tenant_id=tenant_id
        )
        
        if not notification:
            raise HTTPException(
                status_code=404,
                detail="Notification non trouvée ou accès non autorisé"
            )
        
        # SÉCURITÉ: Seul le destinataire peut marquer sa notification comme lue
        if notification.destinataire_id != utilisateur_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Seul le destinataire peut marquer comme lue"
            )
        
        success = await NotificationsConsolideesService.marquer_comme_lue(
            db=db,
            notification_id=notification_id,
            tenant_id=tenant_id,
            utilisateur_id=utilisateur_id
        )
        
        if not success:
            raise HTTPException(
                status_code=500,
                detail="Erreur lors du marquage de la notification"
            )
        
        return {"message": "Notification marquée comme lue", "success": True}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors du marquage comme lue: {str(e)}"
        )


@router.put("/{notification_id}/traiter", response_model=dict)
async def traiter_notification(
    notification_id: int,
    commentaire: Optional[str] = None,
    request: Request = None,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(require_roles(["ADMIN", "DIRECTEUR", "PREFET", "SECRETAIRE"]))
):
    """
    SÉCURISÉ: Marque une notification comme traitée avec isolation multi-tenant stricte.
    
    Réservé aux utilisateurs avec des rôles administratifs.
    """
    try:
        # SÉCURITÉ CRITIQUE: Extraction tenant_id depuis middleware sécurisé
        tenant_id = getattr(request.state, 'tenant_id', None)
        traite_par = current_user.get("user_id")
        
        if not tenant_id or not traite_par:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Tenant ID ou utilisateur manquant"
            )
        
        # SÉCURITÉ CRITIQUE: Validation que l'utilisateur appartient au tenant
        user_tenant = str(current_user.get("ecole_id") or current_user.get("tenant_id"))
        if user_tenant != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Violation isolation multi-tenant"
            )
        
        # SÉCURITÉ: Vérifier d'abord que la notification existe et appartient au tenant
        notification = await NotificationsConsolideesService.obtenir_notification_par_id(
            db=db,
            notification_id=notification_id,
            tenant_id=tenant_id
        )
        
        if not notification:
            raise HTTPException(
                status_code=404,
                detail="Notification non trouvée ou accès non autorisé"
            )
        
        # SÉCURITÉ: Vérifier les permissions pour traiter la notification
        user_roles = current_user.get("roles", [])
        authorized_roles = ["ADMIN", "DIRECTEUR", "PREFET", "SECRETAIRE"]
        
        if not any(role in authorized_roles for role in user_roles):
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Rôle insuffisant pour traiter les notifications"
            )
        
        success = await NotificationsConsolideesService.traiter_notification(
            db=db,
            notification_id=notification_id,
            tenant_id=tenant_id,
            traite_par=traite_par,
            commentaire=commentaire
        )
        
        if not success:
            raise HTTPException(
                status_code=500,
                detail="Erreur lors du traitement de la notification"
            )
        
        return {"message": "Notification traitée avec succès", "success": True}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors du traitement: {str(e)}"
        )


@router.get("/statistiques/", response_model=StatistiquesNotifications)
async def obtenir_statistiques_notifications(
    request: Request,
    date_debut: Optional[datetime] = Query(None, description="Date de début"),
    date_fin: Optional[datetime] = Query(None, description="Date de fin"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(require_roles(["ADMIN", "DIRECTEUR", "PREFET", "SECRETAIRE"]))
):
    """
    SÉCURISÉ: Génère des statistiques sur les notifications avec isolation multi-tenant stricte.
    
    Réservé aux utilisateurs avec des rôles administratifs.
    """
    try:
        # SÉCURITÉ CRITIQUE: Extraction tenant_id depuis middleware sécurisé
        tenant_id = getattr(request.state, 'tenant_id', None)
        
        if not tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Tenant ID manquant"
            )
        
        # SÉCURITÉ CRITIQUE: Validation que l'utilisateur appartient au tenant
        user_tenant = str(current_user.get("ecole_id") or current_user.get("tenant_id"))
        if user_tenant != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Violation isolation multi-tenant"
            )
        
        # SÉCURITÉ: Vérifier les permissions pour accéder aux statistiques
        user_roles = current_user.get("roles", [])
        authorized_roles = ["ADMIN", "DIRECTEUR", "PREFET", "SECRETAIRE"]
        
        if not any(role in authorized_roles for role in user_roles):
            raise HTTPException(
                status_code=403,
                detail="Accès refusé - Rôle insuffisant pour consulter les statistiques"
            )
        
        statistiques = await NotificationsConsolideesService.obtenir_statistiques(
            db=db,
            tenant_id=tenant_id,
            date_debut=date_debut,
            date_fin=date_fin
        )
        
        return statistiques
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors du calcul des statistiques: {str(e)}"
        )


# Endpoints spécialisés pour les différents types de notifications

@router.post("/absences-repetees", response_model=Notification, status_code=201)
async def creer_notification_absence_repetee(
    notification_data: NotificationAbsenceRepetee,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Crée une notification spécialisée pour les absences répétées.
    
    Cette API remplace la logique du school-service pour centraliser
    les notifications d'absences répétées.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Tenant ID requis dans les headers (X-Tenant-ID)"
            )
        
        notification = await NotificationsConsolideesService.creer_notification_absence_repetee(
            db=db,
            tenant_id=tenant_id,
            eleve_id=notification_data.eleve_id,
            eleve_nom=notification_data.eleve_nom,
            classe_nom=notification_data.classe_nom,
            nombre_absences=notification_data.nombre_absences,
            periode_jours=notification_data.periode_jours,
            absences_justifiees=notification_data.absences_justifiees,
            absences_non_justifiees=notification_data.absences_non_justifiees,
            niveau_alerte=notification_data.niveau_alerte,
            derniere_absence=notification_data.derniere_absence,
            taux_presence=notification_data.taux_presence
        )
        
        return notification
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la création de la notification d'absence: {str(e)}"
        )


@router.post("/bulletins-disponibles", response_model=Notification, status_code=201)
async def creer_notification_bulletin_disponible(
    notification_data: NotificationBulletinDisponible,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Crée une notification spécialisée pour les bulletins disponibles.
    
    Cette API remplace la logique de l'evaluation-service pour centraliser
    les notifications de bulletins disponibles.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Tenant ID requis dans les headers (X-Tenant-ID)"
            )
        
        notification = await NotificationsConsolideesService.creer_notification_bulletin_disponible(
            db=db,
            tenant_id=tenant_id,
            bulletin_id=notification_data.bulletin_id,
            eleve_id=notification_data.eleve_id,
            eleve_nom=notification_data.eleve_nom,
            classe_nom=notification_data.classe_nom,
            periode=notification_data.periode,
            moyenne_generale=notification_data.moyenne_generale,
            rang=notification_data.rang
        )
        
        return notification
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la création de la notification de bulletin: {str(e)}"
        )


@router.get("/types", response_model=List[dict])
async def obtenir_types_notifications():
    """
    Retourne la liste des types de notifications disponibles.
    
    Utile pour les interfaces utilisateur et la documentation.
    """
    types = [
        {
            "value": type_notif.value,
            "label": type_notif.value.replace("_", " ").title(),
            "description": _get_type_description(type_notif)
        }
        for type_notif in TypeNotification
    ]
    
    return types


@router.get("/statuts", response_model=List[dict])
async def obtenir_statuts_notifications():
    """
    Retourne la liste des statuts de notifications disponibles.
    """
    statuts = [
        {
            "value": statut.value,
            "label": statut.value.replace("_", " ").title(),
            "description": _get_statut_description(statut)
        }
        for statut in StatutNotification
    ]
    
    return statuts


@router.get("/priorites", response_model=List[dict])
async def obtenir_priorites_notifications():
    """
    Retourne la liste des priorités de notifications disponibles.
    """
    priorites = [
        {
            "value": priorite.value,
            "label": priorite.value.title(),
            "description": _get_priorite_description(priorite)
        }
        for priorite in PrioriteNotification
    ]
    
    return priorites


def _get_type_description(type_notif: TypeNotification) -> str:
    """Retourne une description pour un type de notification."""
    descriptions = {
        TypeNotification.ABSENCE: "Notification d'absence d'un élève",
        TypeNotification.ABSENCE_REPETEE: "Notification d'absences répétées",
        TypeNotification.RETARD: "Notification de retard d'un élève",
        TypeNotification.RETARD_FREQUENT: "Notification de retards fréquents",
        TypeNotification.TAUX_PRESENCE_CRITIQUE: "Taux de présence critique",
        TypeNotification.INCIDENT_DISCIPLINAIRE: "Incident disciplinaire",
        TypeNotification.SANCTION_APPLIQUEE: "Sanction disciplinaire appliquée",
        TypeNotification.COMPORTEMENT_PREOCCUPANT: "Comportement préoccupant",
        TypeNotification.NOTE_SAISIE: "Note saisie",
        TypeNotification.BULLETIN_DISPONIBLE: "Bulletin disponible",
        TypeNotification.EVALUATION_PROGRAMMEE: "Évaluation programmée",
        TypeNotification.BAISSE_PERFORMANCE: "Baisse de performance",
        TypeNotification.VALIDATION_REQUISE: "Validation requise",
        TypeNotification.FRAIS_IMPAYE: "Frais impayés",
        TypeNotification.PAIEMENT_RECU: "Paiement reçu",
        TypeNotification.EVENEMENT: "Événement scolaire",
        TypeNotification.COMMUNIQUE: "Communiqué officiel",
        TypeNotification.GENERAL: "Notification générale",
        TypeNotification.SYSTEME: "Notification système"
    }
    return descriptions.get(type_notif, "Description non disponible")


def _get_statut_description(statut: StatutNotification) -> str:
    """Retourne une description pour un statut de notification."""
    descriptions = {
        StatutNotification.NOUVELLE: "Notification nouvellement créée",
        StatutNotification.EN_ATTENTE: "En attente de traitement",
        StatutNotification.ENVOYEE: "Notification envoyée",
        StatutNotification.LUE: "Notification lue par le destinataire",
        StatutNotification.TRAITEE: "Notification traitée",
        StatutNotification.IGNOREE: "Notification ignorée",
        StatutNotification.ECHEC: "Échec d'envoi"
    }
    return descriptions.get(statut, "Description non disponible")


def _get_priorite_description(priorite: PrioriteNotification) -> str:
    """Retourne une description pour une priorité de notification."""
    descriptions = {
        PrioriteNotification.BASSE: "Priorité basse - Information",
        PrioriteNotification.NORMALE: "Priorité normale - Standard",
        PrioriteNotification.HAUTE: "Priorité haute - Important",
        PrioriteNotification.URGENTE: "Priorité urgente - Action immédiate requise"
    }
    return descriptions.get(priorite, "Description non disponible")
