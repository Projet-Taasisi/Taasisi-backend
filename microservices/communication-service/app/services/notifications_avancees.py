"""
Services avancés pour les fonctionnalités étendues de notifications.
"""
import logging
import asyncio
import aiohttp
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, or_, func, desc
from collections import defaultdict

from ..models.audit import JournalAuditNotification, ActionAudit, ConfigurationAudit
from ..models.preferences_avancees import (
    PreferencesNotificationAvancees, TemplateNotificationMultilingue, 
    ConfigurationAntiSpam
)
from ..models.analytics import MetriqueNotification, RapportPerformance, ConfigurationWebhook
from ..models.communication import Notification, TypeNotification, StatutNotification

logger = logging.getLogger("communication-service.notifications-avancees")


class AuditService:
    """Service pour la gestion du journal d'audit des notifications."""
    
    @staticmethod
    async def enregistrer_action(
        db: AsyncSession,
        tenant_id: str,
        action: ActionAudit,
        utilisateur_id: str,
        notification_id: Optional[int] = None,
        description: Optional[str] = None,
        donnees_avant: Optional[Dict] = None,
        donnees_apres: Optional[Dict] = None,
        adresse_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        endpoint_api: Optional[str] = None,
        methode_http: Optional[str] = None,
        succes: bool = True,
        code_erreur: Optional[str] = None,
        message_erreur: Optional[str] = None
    ) -> JournalAuditNotification:
        """Enregistre une action dans le journal d'audit."""
        try:
            audit_entry = JournalAuditNotification(
                tenant_id=tenant_id,
                action=action,
                notification_id=notification_id,
                utilisateur_id=utilisateur_id,
                description=description,
                donnees_avant=donnees_avant,
                donnees_apres=donnees_apres,
                adresse_ip=adresse_ip,
                user_agent=user_agent,
                endpoint_api=endpoint_api,
                methode_http=methode_http,
                succes="OUI" if succes else "NON",
                code_erreur=code_erreur,
                message_erreur=message_erreur
            )
            
            db.add(audit_entry)
            await db.commit()
            await db.refresh(audit_entry)
            
            logger.info(f"Action auditée: {action} par {utilisateur_id} (tenant: {tenant_id})")
            return audit_entry
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de l'audit: {str(e)}")
            raise

    @staticmethod
    async def detecter_activite_suspecte(
        db: AsyncSession,
        tenant_id: str,
        utilisateur_id: str,
        fenetre_minutes: int = 10
    ) -> Dict[str, Any]:
        """Détecte une activité suspecte basée sur les logs d'audit."""
        try:
            # Période d'analyse
            date_limite = datetime.utcnow() - timedelta(minutes=fenetre_minutes)
            
            # Compter les tentatives d'accès non autorisées
            query_tentatives = select(func.count()).where(
                and_(
                    JournalAuditNotification.tenant_id == tenant_id,
                    JournalAuditNotification.utilisateur_id == utilisateur_id,
                    JournalAuditNotification.action == ActionAudit.TENTATIVE_ACCES_NON_AUTORISE,
                    JournalAuditNotification.date_action >= date_limite
                )
            )
            
            result = await db.execute(query_tentatives)
            tentatives_suspectes = result.scalar() or 0
            
            # Obtenir la configuration d'audit
            config_query = select(ConfigurationAudit).where(
                ConfigurationAudit.tenant_id == tenant_id
            )
            config_result = await db.execute(config_query)
            config = config_result.scalar_one_or_none()
            
            seuil = config.seuil_tentatives_suspectes if config else 5
            
            return {
                "activite_suspecte": tentatives_suspectes >= seuil,
                "tentatives_detectees": tentatives_suspectes,
                "seuil_configure": seuil,
                "fenetre_analyse_minutes": fenetre_minutes
            }
            
        except Exception as e:
            logger.error(f"Erreur détection activité suspecte: {str(e)}")
            return {"activite_suspecte": False, "erreur": str(e)}


class PreferencesAvanceesService:
    """Service pour la gestion avancée des préférences utilisateur."""
    
    @staticmethod
    async def obtenir_preferences_utilisateur(
        db: AsyncSession,
        tenant_id: str,
        utilisateur_id: str
    ) -> Optional[PreferencesNotificationAvancees]:
        """Récupère les préférences avancées d'un utilisateur."""
        try:
            query = select(PreferencesNotificationAvancees).where(
                and_(
                    PreferencesNotificationAvancees.tenant_id == tenant_id,
                    PreferencesNotificationAvancees.utilisateur_id == utilisateur_id
                )
            )
            
            result = await db.execute(query)
            return result.scalar_one_or_none()
            
        except Exception as e:
            logger.error(f"Erreur récupération préférences: {str(e)}")
            return None

    @staticmethod
    async def verifier_horaire_notification(
        preferences: PreferencesNotificationAvancees,
        maintenant: datetime = None
    ) -> bool:
        """Vérifie si l'heure actuelle est dans la plage autorisée pour les notifications."""
        if not preferences:
            return True  # Pas de restrictions si pas de préférences
            
        if maintenant is None:
            maintenant = datetime.now()
            
        heure_actuelle = maintenant.time()
        
        # Vérifier les horaires
        if not (preferences.heure_debut_notifications <= heure_actuelle <= preferences.heure_fin_notifications):
            return False
            
        # Vérifier le weekend
        if not preferences.notifications_weekend and maintenant.weekday() >= 5:  # Samedi = 5, Dimanche = 6
            return False
            
        return True


class AntiSpamService:
    """Service anti-spam et limitation des notifications."""
    
    @staticmethod
    async def verifier_limite_utilisateur(
        db: AsyncSession,
        tenant_id: str,
        utilisateur_id: str,
        type_notification: Optional[TypeNotification] = None
    ) -> Dict[str, Any]:
        """Vérifie si l'utilisateur a atteint ses limites de notifications."""
        try:
            # Obtenir la configuration anti-spam
            config_query = select(ConfigurationAntiSpam).where(
                ConfigurationAntiSpam.tenant_id == tenant_id
            )
            config_result = await db.execute(config_query)
            config = config_result.scalar_one_or_none()
            
            if not config:
                return {"autorise": True, "raison": "Pas de configuration anti-spam"}
            
            # Vérifier les limites quotidiennes
            aujourd_hui = datetime.utcnow().date()
            debut_jour = datetime.combine(aujourd_hui, datetime.min.time())
            
            query_jour = select(func.count()).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.destinataire_principal_id == utilisateur_id,
                    Notification.date_creation >= debut_jour
                )
            )
            
            if type_notification:
                query_jour = query_jour.where(Notification.type_notification == type_notification)
            
            result_jour = await db.execute(query_jour)
            notifications_jour = result_jour.scalar() or 0
            
            # Vérifier les limites horaires
            debut_heure = datetime.utcnow() - timedelta(hours=1)
            query_heure = select(func.count()).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.destinataire_principal_id == utilisateur_id,
                    Notification.date_creation >= debut_heure
                )
            )
            
            if type_notification:
                query_heure = query_heure.where(Notification.type_notification == type_notification)
            
            result_heure = await db.execute(query_heure)
            notifications_heure = result_heure.scalar() or 0
            
            # Vérifier les limites
            limite_jour = config.limite_notifications_par_utilisateur_jour
            limite_heure = config.limite_notifications_par_utilisateur_heure
            
            # Vérifier les limites spécifiques par type
            if type_notification and config.limites_par_type:
                type_str = type_notification.value if hasattr(type_notification, 'value') else str(type_notification)
                limites_type = config.limites_par_type.get(type_str, {})
                limite_jour = limites_type.get("jour", limite_jour)
                limite_heure = limites_type.get("heure", limite_heure)
            
            if notifications_jour >= limite_jour:
                return {
                    "autorise": False,
                    "raison": "Limite quotidienne atteinte",
                    "limite_jour": limite_jour,
                    "notifications_jour": notifications_jour
                }
            
            if notifications_heure >= limite_heure:
                return {
                    "autorise": False,
                    "raison": "Limite horaire atteinte",
                    "limite_heure": limite_heure,
                    "notifications_heure": notifications_heure
                }
            
            return {
                "autorise": True,
                "notifications_jour": notifications_jour,
                "limite_jour": limite_jour,
                "notifications_heure": notifications_heure,
                "limite_heure": limite_heure
            }
            
        except Exception as e:
            logger.error(f"Erreur vérification limite anti-spam: {str(e)}")
            return {"autorise": True, "erreur": str(e)}


class AnalyticsService:
    """Service pour les analytics et métriques de notifications."""
    
    @staticmethod
    async def generer_metriques_quotidiennes(
        db: AsyncSession,
        tenant_id: str,
        date_cible: datetime = None
    ) -> MetriqueNotification:
        """Génère les métriques quotidiennes pour un tenant."""
        try:
            if date_cible is None:
                date_cible = datetime.utcnow().date()
            
            debut_jour = datetime.combine(date_cible, datetime.min.time())
            fin_jour = datetime.combine(date_cible, datetime.max.time())
            
            # Compter les notifications par statut
            query_stats = select(
                Notification.statut,
                func.count().label('total')
            ).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.date_creation >= debut_jour,
                    Notification.date_creation <= fin_jour
                )
            ).group_by(Notification.statut)
            
            result_stats = await db.execute(query_stats)
            stats_par_statut = {row.statut: row.total for row in result_stats}
            
            # Calculer les métriques
            total_envoyees = sum(stats_par_statut.values())
            total_lues = stats_par_statut.get(StatutNotification.LUE, 0)
            total_traitees = stats_par_statut.get(StatutNotification.TRAITEE, 0)
            
            # Créer la métrique
            metrique = MetriqueNotification(
                tenant_id=tenant_id,
                date_metrique=debut_jour,
                periode_type="JOUR",
                total_notifications_envoyees=total_envoyees,
                total_notifications_lues=total_lues,
                total_notifications_traitees=total_traitees,
                taux_ouverture=(total_lues / total_envoyees * 100) if total_envoyees > 0 else 0,
                taux_traitement=(total_traitees / total_envoyees * 100) if total_envoyees > 0 else 0
            )
            
            db.add(metrique)
            await db.commit()
            await db.refresh(metrique)
            
            logger.info(f"Métriques quotidiennes générées pour {tenant_id}: {total_envoyees} notifications")
            return metrique
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur génération métriques: {str(e)}")
            raise


class WebhookService:
    """Service pour la gestion des webhooks et intégrations externes."""
    
    @staticmethod
    async def declencher_webhooks(
        db: AsyncSession,
        tenant_id: str,
        evenement: str,
        donnees: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Déclenche les webhooks configurés pour un événement."""
        try:
            # Récupérer les webhooks actifs pour cet événement
            query = select(ConfigurationWebhook).where(
                and_(
                    ConfigurationWebhook.tenant_id == tenant_id,
                    ConfigurationWebhook.actif == True,
                    ConfigurationWebhook.evenements_declenches.contains([evenement])
                )
            )
            
            result = await db.execute(query)
            webhooks = result.scalars().all()
            
            resultats = []
            
            for webhook in webhooks:
                try:
                    # Vérifier les filtres si définis
                    if webhook.filtres and not WebhookService._verifier_filtres(webhook.filtres, donnees):
                        continue
                    
                    # Préparer les headers
                    headers = {"Content-Type": "application/json"}
                    
                    if webhook.authentification_type == "BEARER":
                        headers["Authorization"] = f"Bearer {webhook.token_authentification}"
                    elif webhook.authentification_type == "API_KEY":
                        headers["X-API-Key"] = webhook.token_authentification
                    
                    # Envoyer le webhook
                    async with aiohttp.ClientSession() as session:
                        async with session.request(
                            webhook.methode_http,
                            webhook.url_webhook,
                            json=donnees,
                            headers=headers,
                            timeout=aiohttp.ClientTimeout(total=30)
                        ) as response:
                            if response.status < 400:
                                resultats.append({
                                    "webhook_id": webhook.id,
                                    "nom": webhook.nom_webhook,
                                    "succes": True,
                                    "status_code": response.status
                                })
                                
                                # Mettre à jour la dernière exécution
                                webhook.derniere_execution = datetime.utcnow()
                                webhook.derniere_erreur = None
                            else:
                                error_text = await response.text()
                                resultats.append({
                                    "webhook_id": webhook.id,
                                    "nom": webhook.nom_webhook,
                                    "succes": False,
                                    "status_code": response.status,
                                    "erreur": error_text
                                })
                                
                                webhook.derniere_erreur = f"HTTP {response.status}: {error_text}"
                
                except Exception as e:
                    resultats.append({
                        "webhook_id": webhook.id,
                        "nom": webhook.nom_webhook,
                        "succes": False,
                        "erreur": str(e)
                    })
                    
                    webhook.derniere_erreur = str(e)
            
            await db.commit()
            return resultats
            
        except Exception as e:
            logger.error(f"Erreur déclenchement webhooks: {str(e)}")
            return []
    
    @staticmethod
    def _verifier_filtres(filtres: Dict[str, Any], donnees: Dict[str, Any]) -> bool:
        """Vérifie si les données correspondent aux filtres du webhook."""
        try:
            for cle, valeurs_attendues in filtres.items():
                if cle not in donnees:
                    return False
                
                valeur_donnee = donnees[cle]
                
                # Si valeurs_attendues est une liste, vérifier l'inclusion
                if isinstance(valeurs_attendues, list):
                    if valeur_donnee not in valeurs_attendues:
                        return False
                else:
                    if valeur_donnee != valeurs_attendues:
                        return False
            
            return True
            
        except Exception:
            return False
