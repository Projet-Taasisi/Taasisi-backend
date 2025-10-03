"""
Service de migration des notifications depuis les autres microservices.

Ce module contient les utilitaires pour migrer les notifications existantes
depuis school-service et evaluation-service vers le communication-service centralisé.
"""
import logging
import httpx
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from ..services.notifications_consolidees import NotificationsConsolideesService
from ..schemas.notifications import NotificationCreate
from ..models.communication import (
    TypeNotification, PrioriteNotification, NiveauAlerte, CanalCommunication
)

logger = logging.getLogger("communication-service.migration-notifications")


class MigrationNotificationsService:
    """
    Service pour migrer les notifications depuis les autres microservices.
    
    Ce service permet de centraliser progressivement toutes les notifications
    dans le communication-service.
    """

    @staticmethod
    async def migrer_notifications_school_service(
        db: AsyncSession,
        tenant_id: str,
        school_service_url: str,
        auth_token: str
    ) -> Dict[str, Any]:
        """
        Migre les notifications du school-service vers le communication-service.
        
        Args:
            db: Session de base de données asynchrone
            tenant_id: ID du tenant
            school_service_url: URL du school-service
            auth_token: Token d'authentification
            
        Returns:
            Dict avec les statistiques de migration
        """
        try:
            logger.info(f"Début de la migration des notifications pour le tenant {tenant_id}")
            
            stats = {
                "total_recuperees": 0,
                "total_migrees": 0,
                "erreurs": 0,
                "types_migres": {}
            }
            
            # Récupérer les notifications d'absences répétées
            absences_stats = await MigrationNotificationsService._migrer_absences_repetees(
                db, tenant_id, school_service_url, auth_token
            )
            stats["total_recuperees"] += absences_stats["recuperees"]
            stats["total_migrees"] += absences_stats["migrees"]
            stats["erreurs"] += absences_stats["erreurs"]
            stats["types_migres"]["absences_repetees"] = absences_stats["migrees"]
            
            # Récupérer les notifications de taux de présence critique
            taux_stats = await MigrationNotificationsService._migrer_taux_presence_critique(
                db, tenant_id, school_service_url, auth_token
            )
            stats["total_recuperees"] += taux_stats["recuperees"]
            stats["total_migrees"] += taux_stats["migrees"]
            stats["erreurs"] += taux_stats["erreurs"]
            stats["types_migres"]["taux_presence_critique"] = taux_stats["migrees"]
            
            # Récupérer les notifications disciplinaires
            discipline_stats = await MigrationNotificationsService._migrer_incidents_disciplinaires(
                db, tenant_id, school_service_url, auth_token
            )
            stats["total_recuperees"] += discipline_stats["recuperees"]
            stats["total_migrees"] += discipline_stats["migrees"]
            stats["erreurs"] += discipline_stats["erreurs"]
            stats["types_migres"]["incidents_disciplinaires"] = discipline_stats["migrees"]
            
            logger.info(
                f"Migration terminée pour {tenant_id}: "
                f"{stats['total_migrees']}/{stats['total_recuperees']} notifications migrées"
            )
            
            return stats
            
        except Exception as e:
            logger.error(f"Erreur lors de la migration depuis school-service: {str(e)}")
            raise

    @staticmethod
    async def migrer_notifications_evaluation_service(
        db: AsyncSession,
        tenant_id: str,
        evaluation_service_url: str,
        auth_token: str
    ) -> Dict[str, Any]:
        """
        Migre les notifications de l'evaluation-service vers le communication-service.
        
        Args:
            db: Session de base de données asynchrone
            tenant_id: ID du tenant
            evaluation_service_url: URL de l'evaluation-service
            auth_token: Token d'authentification
            
        Returns:
            Dict avec les statistiques de migration
        """
        try:
            logger.info(f"Début de la migration des notifications evaluation pour {tenant_id}")
            
            stats = {
                "total_recuperees": 0,
                "total_migrees": 0,
                "erreurs": 0,
                "types_migres": {}
            }
            
            # Récupérer les notifications de bulletins disponibles
            bulletins_stats = await MigrationNotificationsService._migrer_bulletins_disponibles(
                db, tenant_id, evaluation_service_url, auth_token
            )
            stats["total_recuperees"] += bulletins_stats["recuperees"]
            stats["total_migrees"] += bulletins_stats["migrees"]
            stats["erreurs"] += bulletins_stats["erreurs"]
            stats["types_migres"]["bulletins_disponibles"] = bulletins_stats["migrees"]
            
            # Récupérer les notifications de notes saisies
            notes_stats = await MigrationNotificationsService._migrer_notes_saisies(
                db, tenant_id, evaluation_service_url, auth_token
            )
            stats["total_recuperees"] += notes_stats["recuperees"]
            stats["total_migrees"] += notes_stats["migrees"]
            stats["erreurs"] += notes_stats["erreurs"]
            stats["types_migres"]["notes_saisies"] = notes_stats["migrees"]
            
            # Récupérer les notifications de baisse de performance
            performance_stats = await MigrationNotificationsService._migrer_baisse_performance(
                db, tenant_id, evaluation_service_url, auth_token
            )
            stats["total_recuperees"] += performance_stats["recuperees"]
            stats["total_migrees"] += performance_stats["migrees"]
            stats["erreurs"] += performance_stats["erreurs"]
            stats["types_migres"]["baisse_performance"] = performance_stats["migrees"]
            
            logger.info(
                f"Migration evaluation terminée pour {tenant_id}: "
                f"{stats['total_migrees']}/{stats['total_recuperees']} notifications migrées"
            )
            
            return stats
            
        except Exception as e:
            logger.error(f"Erreur lors de la migration depuis evaluation-service: {str(e)}")
            raise

    @staticmethod
    async def _migrer_absences_repetees(
        db: AsyncSession,
        tenant_id: str,
        school_service_url: str,
        auth_token: str
    ) -> Dict[str, int]:
        """
        Migre les notifications d'absences répétées depuis school-service.
        """
        stats = {"recuperees": 0, "migrees": 0, "erreurs": 0}
        
        try:
            async with httpx.AsyncClient() as client:
                # Appeler l'API du school-service pour récupérer les absences répétées
                response = await client.get(
                    f"{school_service_url}/api/notifications/absences-repetees/{tenant_id}",
                    headers={
                        "Authorization": f"Bearer {auth_token}",
                        "X-Tenant-ID": tenant_id
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    absences_data = response.json()
                    stats["recuperees"] = len(absences_data.get("alertes", []))
                    
                    # Migrer chaque alerte d'absence
                    for alerte in absences_data.get("alertes", []):
                        try:
                            # Mapper le niveau d'alerte
                            niveau_alerte_map = {
                                "MODERE": NiveauAlerte.MODERE,
                                "ELEVE": NiveauAlerte.ELEVE,
                                "CRITIQUE": NiveauAlerte.CRITIQUE
                            }
                            
                            await NotificationsConsolideesService.creer_notification_absence_repetee(
                                db=db,
                                tenant_id=tenant_id,
                                eleve_id=alerte["eleve_id"],
                                eleve_nom=alerte["eleve_nom"],
                                classe_nom=alerte["classe_nom"],
                                nombre_absences=alerte["nombre_absences"],
                                periode_jours=alerte["periode_jours"],
                                absences_justifiees=alerte["absences_justifiees"],
                                absences_non_justifiees=alerte["absences_non_justifiees"],
                                niveau_alerte=niveau_alerte_map.get(
                                    alerte["niveau_alerte"], 
                                    NiveauAlerte.MODERE
                                ),
                                derniere_absence=datetime.fromisoformat(
                                    alerte["derniere_absence"]
                                ),
                                taux_presence=alerte["taux_presence"]
                            )
                            
                            stats["migrees"] += 1
                            
                        except Exception as e:
                            logger.error(f"Erreur lors de la migration d'une absence: {str(e)}")
                            stats["erreurs"] += 1
                
                else:
                    logger.warning(
                        f"Erreur lors de la récupération des absences: "
                        f"HTTP {response.status_code}"
                    )
                    
        except Exception as e:
            logger.error(f"Erreur lors de la migration des absences répétées: {str(e)}")
            stats["erreurs"] += 1
        
        return stats

    @staticmethod
    async def _migrer_taux_presence_critique(
        db: AsyncSession,
        tenant_id: str,
        school_service_url: str,
        auth_token: str
    ) -> Dict[str, int]:
        """
        Migre les notifications de taux de présence critique depuis school-service.
        """
        stats = {"recuperees": 0, "migrees": 0, "erreurs": 0}
        
        try:
            async with httpx.AsyncClient() as client:
                # Récupérer les classes avec taux critique
                response = await client.get(
                    f"{school_service_url}/api/notifications/taux-presence-critique/{tenant_id}",
                    headers={
                        "Authorization": f"Bearer {auth_token}",
                        "X-Tenant-ID": tenant_id
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    taux_data = response.json()
                    stats["recuperees"] = len(taux_data.get("classes_critiques", []))
                    
                    # Migrer chaque classe critique
                    for classe_critique in taux_data.get("classes_critiques", []):
                        try:
                            # Créer une notification générique pour le taux critique
                            notification_data = NotificationCreate(
                                tenant_id=tenant_id,
                                type_notification=TypeNotification.TAUX_PRESENCE_CRITIQUE,
                                priorite=PrioriteNotification.HAUTE,
                                niveau_alerte=NiveauAlerte.CRITIQUE,
                                titre=f"Taux de présence critique - {classe_critique['classe_nom']}",
                                message=(
                                    f"La classe {classe_critique['classe_nom']} "
                                    f"a un taux de présence critique de "
                                    f"{classe_critique['taux_presence']:.1f}% "
                                    f"({classe_critique['nombre_eleves_critiques']} élèves concernés)"
                                ),
                                donnees_contexte={
                                    "classe_id": classe_critique["classe_id"],
                                    "classe_nom": classe_critique["classe_nom"],
                                    "taux_presence": classe_critique["taux_presence"],
                                    "seuil_critique": classe_critique["seuil_critique"],
                                    "nombre_eleves_total": classe_critique["nombre_eleves_total"],
                                    "nombre_eleves_critiques": classe_critique["nombre_eleves_critiques"],
                                    "periode_analyse": classe_critique["periode_analyse"]
                                },
                                service_origine="school-service",
                                entite_source_id=str(classe_critique["classe_id"]),
                                entite_source_type="classe",
                                destinataire_principal_id=f"directeur_{tenant_id}",
                                destinataire_principal_type="directeur",
                                canal_prefere=CanalCommunication.APP,
                                necessite_action=True,
                                action_requise="Analyser les causes et prendre des mesures"
                            )
                            
                            await NotificationsConsolideesService.creer_notification(
                                db=db,
                                notification_data=notification_data,
                                tenant_id=tenant_id
                            )
                            
                            stats["migrees"] += 1
                            
                        except Exception as e:
                            logger.error(f"Erreur lors de la migration d'un taux critique: {str(e)}")
                            stats["erreurs"] += 1
                
        except Exception as e:
            logger.error(f"Erreur lors de la migration des taux critiques: {str(e)}")
            stats["erreurs"] += 1
        
        return stats

    @staticmethod
    async def _migrer_incidents_disciplinaires(
        db: AsyncSession,
        tenant_id: str,
        school_service_url: str,
        auth_token: str
    ) -> Dict[str, int]:
        """
        Migre les notifications d'incidents disciplinaires depuis school-service.
        """
        stats = {"recuperees": 0, "migrees": 0, "erreurs": 0}
        
        try:
            async with httpx.AsyncClient() as client:
                # Récupérer les incidents récents
                response = await client.get(
                    f"{school_service_url}/api/discipline/incidents",
                    headers={
                        "Authorization": f"Bearer {auth_token}",
                        "X-Tenant-ID": tenant_id
                    },
                    params={"limit": 100, "recent": True},
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    incidents_data = response.json()
                    stats["recuperees"] = len(incidents_data.get("items", []))
                    
                    # Migrer chaque incident
                    for incident in incidents_data.get("items", []):
                        try:
                            # Déterminer la priorité selon la gravité
                            priorite_map = {
                                "LEGERE": PrioriteNotification.NORMALE,
                                "MODEREE": PrioriteNotification.HAUTE,
                                "GRAVE": PrioriteNotification.URGENTE
                            }
                            
                            notification_data = NotificationCreate(
                                tenant_id=tenant_id,
                                type_notification=TypeNotification.INCIDENT_DISCIPLINAIRE,
                                priorite=priorite_map.get(
                                    incident.get("gravite", "MODEREE"),
                                    PrioriteNotification.HAUTE
                                ),
                                titre=f"Incident disciplinaire - {incident.get('eleve_nom', 'Élève')}",
                                message=(
                                    f"Incident disciplinaire signalé pour "
                                    f"{incident.get('eleve_nom', 'un élève')} "
                                    f"({incident.get('classe_nom', 'classe inconnue')}): "
                                    f"{incident.get('description', 'Description non disponible')}"
                                ),
                                donnees_contexte={
                                    "incident_id": incident.get("id"),
                                    "eleve_id": incident.get("eleve_id"),
                                    "eleve_nom": incident.get("eleve_nom"),
                                    "classe_nom": incident.get("classe_nom"),
                                    "type_incident": incident.get("type_incident"),
                                    "gravite": incident.get("gravite"),
                                    "description": incident.get("description"),
                                    "date_incident": incident.get("date_incident"),
                                    "signale_par": incident.get("signale_par"),
                                    "necessite_sanction": incident.get("necessite_sanction", False)
                                },
                                service_origine="school-service",
                                entite_source_id=str(incident.get("id")),
                                entite_source_type="incident",
                                destinataire_principal_id=f"parent_{incident.get('eleve_id')}",
                                destinataire_principal_type="parent",
                                canal_prefere=CanalCommunication.APP,
                                necessite_action=incident.get("necessite_sanction", False),
                                action_requise="Prendre connaissance de l'incident" if not incident.get("necessite_sanction") else "Incident grave - Rendez-vous requis"
                            )
                            
                            await NotificationsConsolideesService.creer_notification(
                                db=db,
                                notification_data=notification_data,
                                tenant_id=tenant_id
                            )
                            
                            stats["migrees"] += 1
                            
                        except Exception as e:
                            logger.error(f"Erreur lors de la migration d'un incident: {str(e)}")
                            stats["erreurs"] += 1
                
        except Exception as e:
            logger.error(f"Erreur lors de la migration des incidents: {str(e)}")
            stats["erreurs"] += 1
        
        return stats

    @staticmethod
    async def _migrer_bulletins_disponibles(
        db: AsyncSession,
        tenant_id: str,
        evaluation_service_url: str,
        auth_token: str
    ) -> Dict[str, int]:
        """
        Migre les notifications de bulletins disponibles depuis evaluation-service.
        """
        stats = {"recuperees": 0, "migrees": 0, "erreurs": 0}
        
        try:
            async with httpx.AsyncClient() as client:
                # Récupérer les bulletins récemment publiés
                response = await client.get(
                    f"{evaluation_service_url}/api/bulletins/publies-recents",
                    headers={
                        "Authorization": f"Bearer {auth_token}",
                        "X-Tenant-ID": tenant_id
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    bulletins_data = response.json()
                    stats["recuperees"] = len(bulletins_data.get("bulletins", []))
                    
                    # Migrer chaque bulletin
                    for bulletin in bulletins_data.get("bulletins", []):
                        try:
                            await NotificationsConsolideesService.creer_notification_bulletin_disponible(
                                db=db,
                                tenant_id=tenant_id,
                                bulletin_id=bulletin["id"],
                                eleve_id=bulletin["eleve_id"],
                                eleve_nom=bulletin["eleve_nom"],
                                classe_nom=bulletin["classe_nom"],
                                periode=bulletin["periode"],
                                moyenne_generale=bulletin["moyenne_generale"],
                                rang=bulletin.get("rang")
                            )
                            
                            stats["migrees"] += 1
                            
                        except Exception as e:
                            logger.error(f"Erreur lors de la migration d'un bulletin: {str(e)}")
                            stats["erreurs"] += 1
                
        except Exception as e:
            logger.error(f"Erreur lors de la migration des bulletins: {str(e)}")
            stats["erreurs"] += 1
        
        return stats

    @staticmethod
    async def _migrer_notes_saisies(
        db: AsyncSession,
        tenant_id: str,
        evaluation_service_url: str,
        auth_token: str
    ) -> Dict[str, int]:
        """
        Migre les notifications de notes saisies depuis evaluation-service.
        """
        stats = {"recuperees": 0, "migrees": 0, "erreurs": 0}
        
        # Implémentation similaire pour les notes saisies
        # (simplifié pour l'exemple)
        
        return stats

    @staticmethod
    async def _migrer_baisse_performance(
        db: AsyncSession,
        tenant_id: str,
        evaluation_service_url: str,
        auth_token: str
    ) -> Dict[str, int]:
        """
        Migre les notifications de baisse de performance depuis evaluation-service.
        """
        stats = {"recuperees": 0, "migrees": 0, "erreurs": 0}
        
        # Implémentation similaire pour la baisse de performance
        # (simplifié pour l'exemple)
        
        return stats
