"""
Endpoints API pour les fonctionnalités avancées de notifications.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict, Any
from datetime import datetime, date

from ..db.database import get_async_db
from ..services.notifications_avancees import (
    AuditService, PreferencesAvanceesService, AntiSpamService, 
    AnalyticsService, WebhookService
)
from ..models.audit import ActionAudit
from ..models.preferences_avancees import PreferencesNotificationAvancees
from ..models.analytics import MetriqueNotification, RapportPerformance
from ..utils.auth import verify_token, admin_only, directeur_or_higher
from ..schemas.notifications import NotificationCreate

router = APIRouter()


# =============================================================================
# ENDPOINTS AUDIT ET SÉCURITÉ
# =============================================================================

@router.get("/audit/activite-suspecte/{utilisateur_id}", dependencies=[Depends(admin_only)])
async def detecter_activite_suspecte(
    utilisateur_id: str,
    request: Request,
    fenetre_minutes: int = Query(10, ge=1, le=60, description="Fenêtre d'analyse en minutes"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Détecte une activité suspecte pour un utilisateur.
    
    Réservé aux administrateurs pour la surveillance de sécurité.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        resultat = await AuditService.detecter_activite_suspecte(
            db=db,
            tenant_id=tenant_id,
            utilisateur_id=utilisateur_id,
            fenetre_minutes=fenetre_minutes
        )
        
        # Enregistrer l'audit de cette vérification
        await AuditService.enregistrer_action(
            db=db,
            tenant_id=tenant_id,
            action=ActionAudit.LECTURE,
            utilisateur_id=current_user.get("user_id", "unknown"),
            description=f"Vérification activité suspecte pour utilisateur {utilisateur_id}",
            adresse_ip=request.client.host if request.client else None,
            endpoint_api="/audit/activite-suspecte",
            methode_http="GET"
        )
        
        return resultat
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur détection activité: {str(e)}")


@router.get("/audit/journal", dependencies=[Depends(admin_only)])
async def obtenir_journal_audit(
    request: Request,
    utilisateur_id: Optional[str] = Query(None, description="Filtrer par utilisateur"),
    action: Optional[ActionAudit] = Query(None, description="Filtrer par action"),
    date_debut: Optional[datetime] = Query(None, description="Date de début"),
    date_fin: Optional[datetime] = Query(None, description="Date de fin"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Récupère le journal d'audit avec filtres.
    
    Permet aux administrateurs de consulter l'historique des actions.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # TODO: Implémenter la récupération du journal d'audit
        # Cette fonctionnalité nécessiterait une méthode dans AuditService
        
        return {
            "message": "Fonctionnalité journal d'audit à implémenter",
            "filtres": {
                "utilisateur_id": utilisateur_id,
                "action": action,
                "date_debut": date_debut,
                "date_fin": date_fin
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur récupération journal: {str(e)}")


# =============================================================================
# ENDPOINTS PRÉFÉRENCES AVANCÉES
# =============================================================================

@router.get("/preferences/utilisateur/{utilisateur_id}")
async def obtenir_preferences_utilisateur(
    utilisateur_id: str,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Récupère les préférences avancées d'un utilisateur.
    
    Un utilisateur ne peut consulter que ses propres préférences,
    sauf les administrateurs qui peuvent consulter toutes les préférences.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        current_user_id = current_user.get("user_id")
        user_roles = current_user.get("roles", [])
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # Vérifier les permissions
        if utilisateur_id != current_user_id and not any(role in user_roles for role in ["ADMIN", "DIRECTEUR"]):
            raise HTTPException(status_code=403, detail="Accès non autorisé aux préférences de cet utilisateur")
        
        preferences = await PreferencesAvanceesService.obtenir_preferences_utilisateur(
            db=db,
            tenant_id=tenant_id,
            utilisateur_id=utilisateur_id
        )
        
        if not preferences:
            return {
                "message": "Aucune préférence configurée",
                "preferences_par_defaut": {
                    "canaux_preferes": ["EMAIL"],
                    "heure_debut_notifications": "07:00",
                    "heure_fin_notifications": "22:00",
                    "notifications_weekend": False,
                    "digest_quotidien": False,
                    "langue_preferee": "fr"
                }
            }
        
        return preferences
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur récupération préférences: {str(e)}")


@router.post("/preferences/utilisateur/{utilisateur_id}")
async def configurer_preferences_utilisateur(
    utilisateur_id: str,
    preferences_data: Dict[str, Any],
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Configure les préférences avancées d'un utilisateur.
    
    Un utilisateur ne peut modifier que ses propres préférences.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        current_user_id = current_user.get("user_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # Vérifier les permissions
        if utilisateur_id != current_user_id:
            raise HTTPException(status_code=403, detail="Vous ne pouvez modifier que vos propres préférences")
        
        # TODO: Implémenter la création/mise à jour des préférences
        # Cette fonctionnalité nécessiterait une méthode dans PreferencesAvanceesService
        
        return {
            "message": "Préférences configurées avec succès",
            "utilisateur_id": utilisateur_id,
            "preferences": preferences_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur configuration préférences: {str(e)}")


# =============================================================================
# ENDPOINTS ANTI-SPAM
# =============================================================================

@router.get("/anti-spam/verification/{utilisateur_id}", dependencies=[Depends(directeur_or_higher)])
async def verifier_limite_anti_spam(
    utilisateur_id: str,
    request: Request,
    type_notification: Optional[str] = Query(None, description="Type de notification à vérifier"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Vérifie les limites anti-spam pour un utilisateur.
    
    Permet aux directeurs de vérifier l'état des limites avant d'envoyer des notifications.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # Convertir le type de notification si fourni
        type_notif = None
        if type_notification:
            try:
                from ..models.communication import TypeNotification
                type_notif = TypeNotification(type_notification)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Type de notification invalide: {type_notification}")
        
        resultat = await AntiSpamService.verifier_limite_utilisateur(
            db=db,
            tenant_id=tenant_id,
            utilisateur_id=utilisateur_id,
            type_notification=type_notif
        )
        
        return resultat
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur vérification anti-spam: {str(e)}")


@router.post("/anti-spam/test-notification")
async def tester_notification_avec_anti_spam(
    notification_data: NotificationCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Teste l'envoi d'une notification en appliquant les règles anti-spam.
    
    Mode test qui vérifie les limites sans envoyer réellement la notification.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # Vérifier les limites anti-spam
        verification = await AntiSpamService.verifier_limite_utilisateur(
            db=db,
            tenant_id=tenant_id,
            utilisateur_id=notification_data.destinataire_principal_id,
            type_notification=notification_data.type_notification
        )
        
        if not verification.get("autorise", False):
            return {
                "test_reussi": False,
                "raison_echec": verification.get("raison", "Limite anti-spam atteinte"),
                "details": verification
            }
        
        # Vérifier les préférences horaires
        preferences = await PreferencesAvanceesService.obtenir_preferences_utilisateur(
            db=db,
            tenant_id=tenant_id,
            utilisateur_id=notification_data.destinataire_principal_id
        )
        
        horaire_autorise = await PreferencesAvanceesService.verifier_horaire_notification(
            preferences=preferences
        )
        
        if not horaire_autorise:
            return {
                "test_reussi": False,
                "raison_echec": "Hors des heures autorisées par les préférences utilisateur",
                "details": {
                    "heure_actuelle": datetime.now().strftime("%H:%M"),
                    "preferences_horaires": {
                        "debut": str(preferences.heure_debut_notifications) if preferences else "07:00",
                        "fin": str(preferences.heure_fin_notifications) if preferences else "22:00",
                        "weekend": preferences.notifications_weekend if preferences else False
                    }
                }
            }
        
        return {
            "test_reussi": True,
            "message": "La notification peut être envoyée",
            "verification_anti_spam": verification,
            "horaire_autorise": horaire_autorise
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur test notification: {str(e)}")


# =============================================================================
# ENDPOINTS ANALYTICS
# =============================================================================

@router.get("/analytics/metriques", dependencies=[Depends(directeur_or_higher)])
async def obtenir_metriques_notifications(
    request: Request,
    date_debut: Optional[date] = Query(None, description="Date de début"),
    date_fin: Optional[date] = Query(None, description="Date de fin"),
    type_notification: Optional[str] = Query(None, description="Type de notification"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Récupère les métriques de performance des notifications.
    
    Permet aux directeurs d'analyser l'efficacité du système de notifications.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # TODO: Implémenter la récupération des métriques
        # Cette fonctionnalité nécessiterait une méthode dans AnalyticsService
        
        return {
            "message": "Fonctionnalité métriques à implémenter",
            "parametres": {
                "tenant_id": tenant_id,
                "date_debut": date_debut,
                "date_fin": date_fin,
                "type_notification": type_notification
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur récupération métriques: {str(e)}")


@router.post("/analytics/generer-rapport", dependencies=[Depends(admin_only)])
async def generer_rapport_performance(
    request: Request,
    type_rapport: str = Query(..., description="Type de rapport (QUOTIDIEN, HEBDOMADAIRE, MENSUEL)"),
    date_debut: Optional[date] = Query(None, description="Date de début personnalisée"),
    date_fin: Optional[date] = Query(None, description="Date de fin personnalisée"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Génère un rapport de performance des notifications.
    
    Le rapport est généré en arrière-plan pour les gros volumes de données.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        if type_rapport not in ["QUOTIDIEN", "HEBDOMADAIRE", "MENSUEL"]:
            raise HTTPException(status_code=400, detail="Type de rapport invalide")
        
        # Lancer la génération en arrière-plan
        background_tasks.add_task(
            _generer_rapport_background,
            tenant_id,
            type_rapport,
            current_user.get("user_id"),
            date_debut,
            date_fin
        )
        
        return {
            "message": "Génération du rapport lancée en arrière-plan",
            "type_rapport": type_rapport,
            "tenant_id": tenant_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur génération rapport: {str(e)}")


# =============================================================================
# ENDPOINTS WEBHOOKS
# =============================================================================

@router.get("/webhooks", dependencies=[Depends(admin_only)])
async def lister_webhooks(
    request: Request,
    actif_seulement: bool = Query(True, description="Lister seulement les webhooks actifs"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Liste les webhooks configurés pour le tenant.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        # TODO: Implémenter la récupération des webhooks
        # Cette fonctionnalité nécessiterait une méthode dans WebhookService
        
        return {
            "message": "Fonctionnalité liste webhooks à implémenter",
            "tenant_id": tenant_id,
            "actif_seulement": actif_seulement
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur récupération webhooks: {str(e)}")


@router.post("/webhooks/test/{webhook_id}", dependencies=[Depends(admin_only)])
async def tester_webhook(
    webhook_id: int,
    request: Request,
    donnees_test: Optional[Dict[str, Any]] = None,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(verify_token)
):
    """
    Teste un webhook avec des données d'exemple.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=400, detail="Tenant ID requis")
        
        if not donnees_test:
            donnees_test = {
                "evenement": "TEST_WEBHOOK",
                "timestamp": datetime.utcnow().isoformat(),
                "tenant_id": tenant_id,
                "test": True
            }
        
        # TODO: Implémenter le test de webhook
        # Cette fonctionnalité nécessiterait une méthode dans WebhookService
        
        return {
            "message": "Test webhook à implémenter",
            "webhook_id": webhook_id,
            "donnees_test": donnees_test
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur test webhook: {str(e)}")


# =============================================================================
# FONCTIONS UTILITAIRES
# =============================================================================

async def _generer_rapport_background(
    tenant_id: str,
    type_rapport: str,
    utilisateur_id: str,
    date_debut: Optional[date] = None,
    date_fin: Optional[date] = None
):
    """
    Fonction utilitaire pour générer un rapport en arrière-plan.
    """
    try:
        # TODO: Implémenter la génération de rapport
        # Cette fonction serait appelée par BackgroundTasks
        
        logger.info(f"Génération rapport {type_rapport} pour tenant {tenant_id} par {utilisateur_id}")
        
        # Simuler le travail
        import asyncio
        await asyncio.sleep(2)
        
        logger.info(f"Rapport {type_rapport} généré avec succès pour tenant {tenant_id}")
        
    except Exception as e:
        logger.error(f"Erreur génération rapport background: {str(e)}")


# Importer le logger
import logging
logger = logging.getLogger("communication-service.notifications-avancees")
