"""
Module de notifications pour le service d'évaluation.
Fournit des fonctions utilitaires pour envoyer des notifications.
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


async def send_evaluation_notification(
    notification_type: str,
    recipient_id: str,
    data: Dict[str, Any],
    tenant_id: Optional[str] = None
) -> bool:
    """
    Envoie une notification d'évaluation.
    
    Args:
        notification_type: Type de notification
        recipient_id: ID du destinataire
        data: Données de la notification
        tenant_id: ID du tenant
        
    Returns:
        bool: True si la notification a été envoyée avec succès
    """
    try:
        # Stub implementation - à remplacer par l'intégration réelle
        logger.info(
            f"Notification {notification_type} envoyée à {recipient_id}",
            extra={
                "tenant_id": tenant_id,
                "notification_type": notification_type,
                "recipient_id": recipient_id
            }
        )
        return True
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de notification: {str(e)}")
        return False


async def send_grade_notification(
    student_id: str,
    evaluation_id: int,
    grade: float,
    tenant_id: Optional[str] = None
) -> bool:
    """
    Envoie une notification de note.
    
    Args:
        student_id: ID de l'étudiant
        evaluation_id: ID de l'évaluation
        grade: Note obtenue
        tenant_id: ID du tenant
        
    Returns:
        bool: True si la notification a été envoyée avec succès
    """
    return await send_evaluation_notification(
        notification_type="grade_assigned",
        recipient_id=student_id,
        data={
            "evaluation_id": evaluation_id,
            "grade": grade
        },
        tenant_id=tenant_id
    )


async def send_evaluation_created_notification(
    teacher_id: str,
    evaluation_id: int,
    evaluation_title: str,
    tenant_id: Optional[str] = None
) -> bool:
    """
    Envoie une notification de création d'évaluation.
    
    Args:
        teacher_id: ID de l'enseignant
        evaluation_id: ID de l'évaluation
        evaluation_title: Titre de l'évaluation
        tenant_id: ID du tenant
        
    Returns:
        bool: True si la notification a été envoyée avec succès
    """
    return await send_evaluation_notification(
        notification_type="evaluation_created",
        recipient_id=teacher_id,
        data={
            "evaluation_id": evaluation_id,
            "title": evaluation_title
        },
        tenant_id=tenant_id
    )


async def notify_demande_modification_created(
    demande_id: int,
    teacher_id: str,
    note_id: int,
    tenant_id: Optional[str] = None
) -> bool:
    """
    Notifie la création d'une demande de modification.
    
    Args:
        demande_id: ID de la demande
        teacher_id: ID de l'enseignant
        note_id: ID de la note
        tenant_id: ID du tenant
        
    Returns:
        bool: True si la notification a été envoyée avec succès
    """
    return await send_evaluation_notification(
        notification_type="demande_modification_created",
        recipient_id=teacher_id,
        data={
            "demande_id": demande_id,
            "note_id": note_id
        },
        tenant_id=tenant_id
    )


async def notify_demande_modification_processed(
    demande_id: int,
    requester_id: str,
    status: str,
    tenant_id: Optional[str] = None
) -> bool:
    """
    Notifie le traitement d'une demande de modification.
    
    Args:
        demande_id: ID de la demande
        requester_id: ID du demandeur
        status: Statut de la demande
        tenant_id: ID du tenant
        
    Returns:
        bool: True si la notification a été envoyée avec succès
    """
    return await send_evaluation_notification(
        notification_type="demande_modification_processed",
        recipient_id=requester_id,
        data={
            "demande_id": demande_id,
            "status": status
        },
        tenant_id=tenant_id
    )
