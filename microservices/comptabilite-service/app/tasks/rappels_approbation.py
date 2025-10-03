"""
Tâches planifiées pour gérer les rappels de demandes d'approbation en attente
"""
import asyncio
import logging
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, func

from app.db.database import get_async_session_context
from app.models.approbations import DemandeApprobation
from app.utils.notifications import (
    envoyer_notification,
    creer_notification_rappel_approbation
)
from app.utils.security import log_security_event
from app.utils.auth import get_system_token

# Configuration du logger
logger = logging.getLogger("comptabilite-service.rappels_approbation")

async def envoyer_rappels_approbations_en_attente():
    """
    Envoie des rappels pour les demandes d'approbation en attente depuis trop longtemps
    Cette fonction est conçue pour être exécutée périodiquement comme une tâche planifiée
    """
    try:
        logger.info("Début de l'envoi des rappels pour les demandes d'approbation en attente")
        
        # Obtenir un token système pour les notifications
        token = await get_system_token()
        
        if not token:
            logger.error("Impossible d'obtenir un token système pour les notifications")
            return
        
        # Utiliser le contexte de session asynchrone
        async with get_async_session_context() as session:
            # Définir les seuils pour les rappels
            maintenant = datetime.utcnow()
            seuil_1_jour = maintenant - timedelta(days=1)  # En attente depuis 1 jour
            seuil_3_jours = maintenant - timedelta(days=3)  # En attente depuis 3 jours
            seuil_7_jours = maintenant - timedelta(days=7)  # En attente depuis 7 jours
            
            # Récupérer les demandes en attente regroupées par tenant
            query = select(DemandeApprobation).where(
                and_(
                    DemandeApprobation.statut == "en_attente",
                    DemandeApprobation.date_creation <= seuil_1_jour
                )
            )
            
            result = await session.execute(query)
            demandes = result.scalars().all()
            
            # Compteurs pour les statistiques
            total_rappels = 0
            rappels_reussis = 0
            rappels_echoues = 0
            
            # Traiter chaque demande en attente
            for demande in demandes:
                try:
                    # Déterminer l'ancienneté de la demande
                    delta = maintenant - demande.date_creation
                    jours_attente = delta.days
                    
                    # Ne pas envoyer de rappel tous les jours, seulement à des seuils précis
                    # Pour éviter de spammer les approbateurs
                    if demande.date_creation <= seuil_7_jours and jours_attente % 7 == 0:
                        # Rappel pour les demandes de plus d'une semaine (tous les 7 jours)
                        priorite_rappel = "haute"
                    elif demande.date_creation <= seuil_3_jours and jours_attente % 3 == 0:
                        # Rappel pour les demandes de plus de 3 jours (tous les 3 jours)
                        priorite_rappel = "normale"
                    elif demande.date_creation <= seuil_1_jour and jours_attente in [1, 2]:
                        # Rappel pour les demandes de plus d'un jour (le 1er et 2ème jour)
                        priorite_rappel = "normale"
                    else:
                        # Pas de rappel pour cette demande aujourd'hui
                        continue
                    
                    # Créer la notification de rappel
                    notification = creer_notification_rappel_approbation(
                        demande_id=demande.id,
                        demandeur_id=demande.demandeur_id,
                        approbateur_role=demande.approbateur_role,
                        type_operation=demande.type_operation,
                        entite_type=demande.entite_type,
                        date_demande=demande.date_creation,
                        tenant_id=demande.tenant_id
                    )
                    
                    # Envoyer la notification
                    await envoyer_notification(notification, token)
                    
                    # Incrémenter le compteur
                    rappels_reussis += 1
                    
                    # Log de sécurité
                    log_security_event(
                        "APPROVAL_REMINDER_SENT",
                        {
                            "demande_id": demande.id,
                            "jours_attente": jours_attente,
                            "approbateur_role": demande.approbateur_role,
                            "priorite": priorite_rappel
                        },
                        "INFO"
                    )
                    
                    # Attendre un peu pour ne pas surcharger le service de notifications
                    await asyncio.sleep(0.5)
                    
                except Exception as e:
                    logger.error(f"Erreur lors de l'envoi du rappel pour la demande {demande.id}: {str(e)}")
                    rappels_echoues += 1
                    
                    # Log de sécurité
                    log_security_event(
                        "APPROVAL_REMINDER_FAILED",
                        {
                            "demande_id": demande.id,
                            "error": str(e)
                        },
                        "ERROR"
                    )
                
                # Incrémenter le compteur total
                total_rappels += 1
            
            # Log des statistiques
            logger.info(f"Fin de l'envoi des rappels: {rappels_reussis} réussis, {rappels_echoues} échoués sur {total_rappels} rappels")
            
    except Exception as e:
        logger.error(f"Erreur générale lors de l'envoi des rappels d'approbation: {str(e)}")
        
        # Log de sécurité
        log_security_event(
            "APPROVAL_REMINDER_TASK_FAILED",
            {
                "error": str(e)
            },
            "ERROR"
        )

# Pour exécuter la tâche manuellement (à des fins de test)
if __name__ == "__main__":
    import asyncio
    asyncio.run(envoyer_rappels_approbations_en_attente())
