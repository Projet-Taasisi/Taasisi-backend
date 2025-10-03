"""
Service consolidé pour la gestion centralisée des notifications.

Ce service centralise toutes les notifications provenant des différents
microservices (school-service, evaluation-service, etc.) vers le
communication-service pour éliminer la redondance et améliorer les performances.
"""
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import and_, or_, func, desc

from ..models.communication import (
    Notification, TemplateNotification, HistoriqueNotification,
    ConfigurationNotifications, PreferenceNotificationUtilisateur,
    TypeNotification, PrioriteNotification, StatutNotification,
    CanalCommunication, NiveauAlerte
)
from ..schemas.notifications import (
    NotificationCreate, NotificationUpdate, NotificationList,
    TemplateNotificationCreate, ConfigurationNotificationsCreate,
    StatistiquesNotifications, RapportNotifications,
    NotificationAbsenceRepetee, NotificationTauxPresenceCritique,
    NotificationIncidentDisciplinaire, NotificationBulletinDisponible,
    NotificationFraisImpaye
)

# Configuration du logger
logger = logging.getLogger("communication-service.notifications-consolidees")


class NotificationsConsolideesService:
    """
    Service pour la gestion centralisée des notifications consolidées.
    
    Ce service remplace les systèmes de notifications distribués dans
    school-service et evaluation-service par un système centralisé.
    """

    @staticmethod
    async def creer_notification(
        db: AsyncSession,
        notification_data: NotificationCreate,
        tenant_id: str
    ) -> Notification:
        """
        Crée une nouvelle notification dans le système consolidé.
        
        Args:
            db: Session de base de données asynchrone
            notification_data: Données de la notification à créer
            tenant_id: ID du tenant pour l'isolation multi-tenant
            
        Returns:
            Notification: La notification créée
            
        Raises:
            IntegrityError: Si les données sont invalides
        """
        try:
            # Créer la notification
            db_notification = Notification(
                tenant_id=tenant_id,
                type_notification=notification_data.type_notification,
                priorite=notification_data.priorite,
                niveau_alerte=notification_data.niveau_alerte,
                titre=notification_data.titre,
                message=notification_data.message,
                donnees_contexte=notification_data.donnees_contexte,
                service_origine=notification_data.service_origine,
                entite_source_id=notification_data.entite_source_id,
                entite_source_type=notification_data.entite_source_type,
                destinataire_principal_id=notification_data.destinataire_principal_id,
                destinataire_principal_type=notification_data.destinataire_principal_type,
                canal_prefere=notification_data.canal_prefere,
                necessite_action=notification_data.necessite_action,
                action_requise=notification_data.action_requise,
                statut=StatutNotification.NOUVELLE,
                date_creation=datetime.utcnow()
            )
            
            db.add(db_notification)
            await db.commit()
            await db.refresh(db_notification)
            
            # Créer l'historique
            await NotificationsConsolideesService._creer_historique(
                db, db_notification.id, tenant_id, "CREATION",
                None, StatutNotification.NOUVELLE.value,
                notification_data.service_origine,
                "Notification créée automatiquement"
            )
            
            logger.info(
                f"Notification créée: {db_notification.id} "
                f"(type: {notification_data.type_notification}, "
                f"service: {notification_data.service_origine})"
            )
            
            return db_notification
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de la création de notification: {str(e)}")
            raise

    @staticmethod
    async def obtenir_notifications(
        db: AsyncSession,
        tenant_id: str,
        destinataire_id: Optional[str] = None,
        type_notification: Optional[TypeNotification] = None,
        statut: Optional[StatutNotification] = None,
        service_origine: Optional[str] = None,
        skip: int = 0,
        limit: int = 50
    ) -> NotificationList:
        """
        Récupère les notifications avec filtres et pagination.
        
        Args:
            db: Session de base de données asynchrone
            tenant_id: ID du tenant
            destinataire_id: ID du destinataire (optionnel)
            type_notification: Type de notification (optionnel)
            statut: Statut de la notification (optionnel)
            service_origine: Service d'origine (optionnel)
            skip: Nombre d'éléments à ignorer
            limit: Nombre maximum d'éléments à retourner
            
        Returns:
            NotificationList: Liste paginée des notifications
        """
        try:
            # Construire la requête de base
            query = select(Notification).where(
                Notification.tenant_id == tenant_id
            )
            
            # Appliquer les filtres
            if destinataire_id:
                query = query.where(
                    Notification.destinataire_principal_id == destinataire_id
                )
            
            if type_notification:
                query = query.where(
                    Notification.type_notification == type_notification
                )
            
            if statut:
                query = query.where(Notification.statut == statut)
            
            if service_origine:
                query = query.where(
                    Notification.service_origine == service_origine
                )
            
            # Compter le total
            count_query = select(func.count()).select_from(
                query.subquery()
            )
            total_result = await db.execute(count_query)
            total = total_result.scalar()
            
            # Appliquer l'ordre, la pagination et exécuter
            query = query.order_by(desc(Notification.date_creation))
            query = query.offset(skip).limit(limit)
            
            result = await db.execute(query)
            notifications = result.scalars().all()
            
            # Calculer le nombre de pages
            pages = (total + limit - 1) // limit
            
            return NotificationList(
                total=total,
                items=notifications,
                page=(skip // limit) + 1,
                size=limit,
                pages=pages
            )
            
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des notifications: {str(e)}")
            raise

    @staticmethod
    async def marquer_comme_lue(
        db: AsyncSession,
        notification_id: int,
        tenant_id: str,
        utilisateur_id: str
    ) -> bool:
        """
        Marque une notification comme lue.
        
        Args:
            db: Session de base de données asynchrone
            notification_id: ID de la notification
            tenant_id: ID du tenant
            utilisateur_id: ID de l'utilisateur
            
        Returns:
            bool: True si la notification a été marquée comme lue
        """
        try:
            # Récupérer la notification
            query = select(Notification).where(
                and_(
                    Notification.id == notification_id,
                    Notification.tenant_id == tenant_id,
                    Notification.destinataire_principal_id == utilisateur_id
                )
            )
            
            result = await db.execute(query)
            notification = result.scalar_one_or_none()
            
            if not notification:
                return False
            
            # Marquer comme lue si pas déjà fait
            if notification.statut == StatutNotification.NOUVELLE:
                ancien_statut = notification.statut.value
                notification.statut = StatutNotification.LUE
                notification.date_lecture = datetime.utcnow()
                
                await db.commit()
                
                # Créer l'historique
                await NotificationsConsolideesService._creer_historique(
                    db, notification_id, tenant_id, "LECTURE",
                    ancien_statut, StatutNotification.LUE.value,
                    utilisateur_id,
                    "Notification marquée comme lue"
                )
                
                logger.info(f"Notification {notification_id} marquée comme lue")
            
            return True
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors du marquage comme lue: {str(e)}")
            raise

    @staticmethod
    async def traiter_notification(
        db: AsyncSession,
        notification_id: int,
        tenant_id: str,
        traite_par: str,
        commentaire: Optional[str] = None
    ) -> bool:
        """
        Marque une notification comme traitée.
        
        Args:
            db: Session de base de données asynchrone
            notification_id: ID de la notification
            tenant_id: ID du tenant
            traite_par: ID de l'utilisateur qui traite
            commentaire: Commentaire optionnel
            
        Returns:
            bool: True si la notification a été traitée
        """
        try:
            # Récupérer la notification
            query = select(Notification).where(
                and_(
                    Notification.id == notification_id,
                    Notification.tenant_id == tenant_id
                )
            )
            
            result = await db.execute(query)
            notification = result.scalar_one_or_none()
            
            if not notification:
                return False
            
            # Marquer comme traitée
            ancien_statut = notification.statut.value
            notification.statut = StatutNotification.TRAITEE
            notification.date_traitement = datetime.utcnow()
            notification.traite_par = traite_par
            notification.commentaire_traitement = commentaire
            
            await db.commit()
            
            # Créer l'historique
            await NotificationsConsolideesService._creer_historique(
                db, notification_id, tenant_id, "TRAITEMENT",
                ancien_statut, StatutNotification.TRAITEE.value,
                traite_par,
                commentaire or "Notification traitée"
            )
            
            logger.info(f"Notification {notification_id} traitée par {traite_par}")
            
            return True
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors du traitement: {str(e)}")
            raise

    @staticmethod
    async def creer_notification_absence_repetee(
        db: AsyncSession,
        tenant_id: str,
        eleve_id: str,
        eleve_nom: str,
        classe_nom: str,
        nombre_absences: int,
        periode_jours: int,
        absences_justifiees: int,
        absences_non_justifiees: int,
        niveau_alerte: NiveauAlerte,
        derniere_absence: datetime,
        taux_presence: float
    ) -> Notification:
        """
        Crée une notification spécialisée pour les absences répétées.
        
        Cette méthode remplace la logique du school-service.
        """
        try:
            # Préparer les données contextuelles
            donnees_contexte = {
                "eleve_id": eleve_id,
                "eleve_nom": eleve_nom,
                "classe_nom": classe_nom,
                "nombre_absences": nombre_absences,
                "periode_jours": periode_jours,
                "absences_justifiees": absences_justifiees,
                "absences_non_justifiees": absences_non_justifiees,
                "derniere_absence": derniere_absence.isoformat(),
                "taux_presence": taux_presence
            }
            
            # Déterminer la priorité selon le niveau d'alerte
            priorite_map = {
                NiveauAlerte.MODERE: PrioriteNotification.NORMALE,
                NiveauAlerte.ELEVE: PrioriteNotification.HAUTE,
                NiveauAlerte.CRITIQUE: PrioriteNotification.URGENTE
            }
            
            # Créer la notification
            notification_data = NotificationCreate(
                tenant_id=tenant_id,
                type_notification=TypeNotification.ABSENCE_REPETEE,
                priorite=priorite_map[niveau_alerte],
                niveau_alerte=niveau_alerte,
                titre=f"Absences répétées - {eleve_nom}",
                message=(
                    f"L'élève {eleve_nom} de la classe {classe_nom} "
                    f"a accumulé {nombre_absences} absences "
                    f"sur les {periode_jours} derniers jours. "
                    f"Taux de présence: {taux_presence:.1f}%"
                ),
                donnees_contexte=donnees_contexte,
                service_origine="school-service",
                entite_source_id=eleve_id,
                entite_source_type="eleve",
                destinataire_principal_id=f"parent_{eleve_id}",
                destinataire_principal_type="parent",
                canal_prefere=CanalCommunication.APP,
                necessite_action=niveau_alerte == NiveauAlerte.CRITIQUE,
                action_requise="Justifier les absences" if niveau_alerte == NiveauAlerte.CRITIQUE else None
            )
            
            return await NotificationsConsolideesService.creer_notification(
                db, notification_data, tenant_id
            )
            
        except Exception as e:
            logger.error(f"Erreur lors de la création de notification d'absence: {str(e)}")
            raise

    @staticmethod
    async def creer_notification_bulletin_disponible(
        db: AsyncSession,
        tenant_id: str,
        bulletin_id: int,
        eleve_id: str,
        eleve_nom: str,
        classe_nom: str,
        periode: str,
        moyenne_generale: float,
        rang: Optional[int] = None
    ) -> Notification:
        """
        Crée une notification spécialisée pour les bulletins disponibles.
        
        Cette méthode remplace la logique de l'evaluation-service.
        """
        try:
            # Préparer les données contextuelles
            donnees_contexte = {
                "bulletin_id": bulletin_id,
                "eleve_id": eleve_id,
                "eleve_nom": eleve_nom,
                "classe_nom": classe_nom,
                "periode": periode,
                "moyenne_generale": moyenne_generale,
                "rang": rang,
                "date_publication": datetime.utcnow().isoformat()
            }
            
            # Message personnalisé selon la performance
            if moyenne_generale >= 16:
                message_performance = "Excellents résultats ! 🎉"
                priorite = PrioriteNotification.HAUTE
            elif moyenne_generale >= 14:
                message_performance = "Très bons résultats ! 👏"
                priorite = PrioriteNotification.NORMALE
            elif moyenne_generale >= 12:
                message_performance = "Bons résultats."
                priorite = PrioriteNotification.NORMALE
            elif moyenne_generale >= 10:
                message_performance = "Résultats satisfaisants."
                priorite = PrioriteNotification.NORMALE
            else:
                message_performance = "Résultats à améliorer."
                priorite = PrioriteNotification.HAUTE
            
            rang_text = f" (Rang: {rang})" if rang else ""
            
            # Créer la notification
            notification_data = NotificationCreate(
                tenant_id=tenant_id,
                type_notification=TypeNotification.BULLETIN_DISPONIBLE,
                priorite=priorite,
                titre=f"Bulletin disponible - {eleve_nom}",
                message=(
                    f"Le bulletin de {eleve_nom} ({classe_nom}) "
                    f"pour la période {periode} est disponible. "
                    f"Moyenne générale: {moyenne_generale:.2f}/20{rang_text}. "
                    f"{message_performance}"
                ),
                donnees_contexte=donnees_contexte,
                service_origine="evaluation-service",
                entite_source_id=str(bulletin_id),
                entite_source_type="bulletin",
                destinataire_principal_id=f"parent_{eleve_id}",
                destinataire_principal_type="parent",
                canal_prefere=CanalCommunication.APP,
                necessite_action=False
            )
            
            return await NotificationsConsolideesService.creer_notification(
                db, notification_data, tenant_id
            )
            
        except Exception as e:
            logger.error(f"Erreur lors de la création de notification de bulletin: {str(e)}")
            raise

    @staticmethod
    async def obtenir_statistiques(
        db: AsyncSession,
        tenant_id: str,
        date_debut: Optional[datetime] = None,
        date_fin: Optional[datetime] = None
    ) -> StatistiquesNotifications:
        """
        Génère des statistiques sur les notifications.
        
        Args:
            db: Session de base de données asynchrone
            tenant_id: ID du tenant
            date_debut: Date de début (optionnelle)
            date_fin: Date de fin (optionnelle)
            
        Returns:
            StatistiquesNotifications: Statistiques consolidées
        """
        try:
            # Définir la période par défaut (30 derniers jours)
            if not date_debut:
                date_debut = datetime.utcnow() - timedelta(days=30)
            if not date_fin:
                date_fin = datetime.utcnow()
            
            # Requête de base
            base_query = select(Notification).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.date_creation >= date_debut,
                    Notification.date_creation <= date_fin
                )
            )
            
            # Total des notifications
            count_query = select(func.count()).select_from(
                base_query.subquery()
            )
            total_result = await db.execute(count_query)
            total_notifications = total_result.scalar()
            
            # Notifications par type
            type_query = select(
                Notification.type_notification,
                func.count(Notification.id)
            ).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.date_creation >= date_debut,
                    Notification.date_creation <= date_fin
                )
            ).group_by(Notification.type_notification)
            
            type_result = await db.execute(type_query)
            notifications_par_type = {
                row[0].value: row[1] for row in type_result.fetchall()
            }
            
            # Notifications par statut
            statut_query = select(
                Notification.statut,
                func.count(Notification.id)
            ).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.date_creation >= date_debut,
                    Notification.date_creation <= date_fin
                )
            ).group_by(Notification.statut)
            
            statut_result = await db.execute(statut_query)
            notifications_par_statut = {
                row[0].value: row[1] for row in statut_result.fetchall()
            }
            
            # Notifications par priorité
            priorite_query = select(
                Notification.priorite,
                func.count(Notification.id)
            ).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.date_creation >= date_debut,
                    Notification.date_creation <= date_fin
                )
            ).group_by(Notification.priorite)
            
            priorite_result = await db.execute(priorite_query)
            notifications_par_priorite = {
                row[0].value: row[1] for row in priorite_result.fetchall()
            }
            
            # Calculer les taux
            notifications_lues = notifications_par_statut.get("lue", 0) + \
                               notifications_par_statut.get("traitee", 0)
            notifications_traitees = notifications_par_statut.get("traitee", 0)
            
            taux_lecture = (notifications_lues / total_notifications * 100) if total_notifications > 0 else 0
            taux_traitement = (notifications_traitees / total_notifications * 100) if total_notifications > 0 else 0
            
            # Temps moyen de traitement (en heures)
            temps_query = select(
                func.avg(
                    func.extract('epoch', Notification.date_traitement - Notification.date_creation) / 3600
                )
            ).where(
                and_(
                    Notification.tenant_id == tenant_id,
                    Notification.date_creation >= date_debut,
                    Notification.date_creation <= date_fin,
                    Notification.date_traitement.isnot(None)
                )
            )
            
            temps_result = await db.execute(temps_query)
            temps_moyen_traitement = temps_result.scalar()
            
            return StatistiquesNotifications(
                total_notifications=total_notifications,
                notifications_par_type=notifications_par_type,
                notifications_par_statut=notifications_par_statut,
                notifications_par_priorite=notifications_par_priorite,
                taux_lecture=round(taux_lecture, 2),
                taux_traitement=round(taux_traitement, 2),
                temps_moyen_traitement=round(temps_moyen_traitement, 2) if temps_moyen_traitement else None
            )
            
        except Exception as e:
            logger.error(f"Erreur lors du calcul des statistiques: {str(e)}")
            raise

    @staticmethod
    async def _creer_historique(
        db: AsyncSession,
        notification_id: int,
        tenant_id: str,
        action: str,
        ancien_statut: Optional[str],
        nouveau_statut: Optional[str],
        effectue_par: str,
        details: Optional[str] = None
    ) -> None:
        """
        Crée un enregistrement d'historique pour une notification.
        
        Args:
            db: Session de base de données asynchrone
            notification_id: ID de la notification
            tenant_id: ID du tenant
            action: Action effectuée
            ancien_statut: Ancien statut (optionnel)
            nouveau_statut: Nouveau statut (optionnel)
            effectue_par: ID de l'utilisateur qui effectue l'action
            details: Détails supplémentaires (optionnel)
        """
        try:
            historique = HistoriqueNotification(
                notification_id=notification_id,
                tenant_id=tenant_id,
                action=action,
                ancien_statut=ancien_statut,
                nouveau_statut=nouveau_statut,
                date_action=datetime.utcnow(),
                effectue_par=effectue_par,
                details_action=details
            )
            
            db.add(historique)
            await db.commit()
            
        except Exception as e:
            logger.error(f"Erreur lors de la création de l'historique: {str(e)}")
            # Ne pas faire échouer l'opération principale pour un problème d'historique
            pass
