"""
Utilitaires pour enrichir la documentation OpenAPI des endpoints.
Fournit des fonctions et constantes pour standardiser la documentation.
"""
from typing import Dict, List, Any, Optional
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

# Exemples de réponses pour chaque type de ressource
COMMUNICATION_EXAMPLE = {
    "id": 1,
    "titre": "Réunion des parents d'élèves",
    "contenu": "Une réunion des parents d'élèves aura lieu le 15 juin à 18h dans l'amphithéâtre.",
    "expediteur_id": 5,
    "type": "COMMUNICATION",
    "statut": "ENVOYE",
    "priorite": "NORMALE",
    "signature_requise": False,
    "portee": None,
    "date_creation": "2025-05-28T10:15:30",
    "date_envoi": "2025-05-28T10:15:35",
    "destinataires": [
        {"groupe_id": 3, "type_destinataire": "CLASSE"},
        {"groupe_id": 4, "type_destinataire": "CLASSE"}
    ],
    "pieces_jointes_ids": [12, 15],
    "tenant_id": "ecole-xyz"
}

MESSAGE_EXAMPLE = {
    "id": 2,
    "titre": "Question sur le devoir de mathématiques",
    "contenu": "Bonjour, pourriez-vous préciser les exercices à faire pour demain ?",
    "expediteur_id": 8,
    "conversation_id": "conv_8_12",
    "date_creation": "2025-05-28T14:22:15",
    "destinataires_ids": [12],
    "pieces_jointes_ids": [],
    "tenant_id": "ecole-xyz"
}

NOTIFICATION_EXAMPLE = {
    "id": 3,
    "communication": {
        "id": 100,
        "titre": "Nouvelle note disponible",
        "contenu": "Une nouvelle note a été ajoutée pour le cours de mathématiques.",
        "expediteur_id": 1,
        "type": "NOTIFICATION",
        "statut": "ENVOYE",
        "priorite": "NORMALE",
        "signature_requise": False,
        "date_creation": "2025-05-28T09:45:00",
        "date_envoi": "2025-05-28T09:45:00",
        "tenant_id": "ecole-xyz"
    },
    "type_notification": "NOTE",
    "source_id": 45,
    "source_type": "NOTE",
    "est_automatique": True,
    "contexte": {"cours_id": 23, "valeur": 16, "coefficient": 2},
    "tenant_id": "ecole-xyz"
}

PREFERENCE_EXAMPLE = {
    "id": 4,
    "utilisateur_id": 8,
    "type_notification": "NOTE",
    "email": True,
    "push": True,
    "sms": False,
    "date_creation": "2025-05-15T08:30:00",
    "date_mise_a_jour": "2025-05-28T16:20:00",
    "tenant_id": "ecole-xyz"
}

EVENEMENT_EXAMPLE = {
    "id": 5,
    "communication": {
        "id": 200,
        "titre": "Sortie scolaire au musée",
        "contenu": "Une sortie au musée d'histoire naturelle est organisée le 20 juin.",
        "expediteur_id": 3,
        "type": "EVENEMENT",
        "statut": "ENVOYE",
        "priorite": "NORMALE",
        "signature_requise": True,
        "date_creation": "2025-05-27T11:30:00",
        "date_envoi": "2025-05-27T11:35:00",
        "tenant_id": "ecole-xyz"
    },
    "date_debut": "2025-06-20T09:00:00",
    "date_fin": "2025-06-20T16:00:00",
    "lieu": "Musée d'histoire naturelle",
    "type_evenement": "SORTIE",
    "details_supplementaires": {"cout": 5, "transport": "Bus", "repas": "Pique-nique à prévoir"},
    "tenant_id": "ecole-xyz"
}

COMMUNIQUE_EXAMPLE = {
    "id": 6,
    "communication": {
        "id": 300,
        "titre": "Changement d'horaires à partir du 1er juin",
        "contenu": "Suite à une décision du conseil d'administration, les horaires d'ouverture de l'établissement seront modifiés.",
        "expediteur_id": 2,
        "type": "COMMUNIQUE",
        "statut": "ENVOYE",
        "priorite": "HAUTE",
        "signature_requise": False,
        "date_creation": "2025-05-25T16:00:00",
        "date_envoi": "2025-05-25T16:10:00",
        "tenant_id": "ecole-xyz"
    },
    "est_officiel": True,
    "type_communique": "ADMINISTRATIF",
    "date_application": "2025-06-01T00:00:00",
    "tenant_id": "ecole-xyz"
}

# Exemples de structures d'erreur
ERROR_EXAMPLES = {
    400: {
        "description": "Requête invalide",
        "content": {
            "application/json": {
                "example": {
                    "message": "Validation échouée pour le champ 'titre'",
                    "error_code": "VALIDATION_ERROR",
                    "details": {"field": "titre", "error": "Le titre ne peut pas être vide"}
                }
            }
        }
    },
    401: {
        "description": "Non authentifié",
        "content": {
            "application/json": {
                "example": {
                    "message": "Authentification requise",
                    "error_code": "UNAUTHORIZED"
                }
            }
        }
    },
    403: {
        "description": "Accès interdit",
        "content": {
            "application/json": {
                "example": {
                    "message": "Vous n'avez pas les droits pour effectuer cette action",
                    "error_code": "FORBIDDEN",
                    "details": {"required_role": "enseignant ou supérieur"}
                }
            }
        }
    },
    404: {
        "description": "Ressource non trouvée",
        "content": {
            "application/json": {
                "example": {
                    "message": "Communication avec l'ID 999 non trouvée",
                    "error_code": "NOT_FOUND",
                    "details": {"resource_type": "Communication", "resource_id": 999}
                }
            }
        }
    },
    409: {
        "description": "Conflit",
        "content": {
            "application/json": {
                "example": {
                    "message": "Une préférence pour ce type de notification existe déjà pour cet utilisateur",
                    "error_code": "ALREADY_EXISTS",
                    "details": {"resource_type": "PreferenceNotification", "identifier": {"utilisateur_id": 8, "type_notification": "NOTE"}}
                }
            }
        }
    },
    500: {
        "description": "Erreur serveur",
        "content": {
            "application/json": {
                "example": {
                    "message": "Une erreur inattendue s'est produite",
                    "error_code": "INTERNAL_SERVER_ERROR"
                }
            }
        }
    }
}


def customize_openapi(app: FastAPI) -> Dict[str, Any]:
    """
    Personnalise la documentation OpenAPI avec des informations détaillées.
    
    Args:
        app: L'application FastAPI
        
    Returns:
        La documentation OpenAPI personnalisée
    """
    if app.openapi_schema:
        return app.openapi_schema
    
    openapi_schema = get_openapi(
        title="API du Service de Communication",
        version="1.0.0",
        description="""
        API pour le service de communication de la plateforme scolaire.
        
        Ce service gère :
        * Les communications générales
        * Les messages directs entre utilisateurs
        * Les communiqués officiels
        * Les événements scolaires
        * Les notifications
        * Les préférences de notification
        
        Tous les endpoints nécessitent une authentification avec un token JWT valide.
        """,
        routes=app.routes,
    )
    
    # Ajouter des tags avec descriptions
    openapi_schema["tags"] = [
        {
            "name": "communications",
            "description": "Opérations sur les communications générales"
        },
        {
            "name": "messages",
            "description": "Opérations sur les messages directs entre utilisateurs"
        },
        {
            "name": "communiques",
            "description": "Opérations sur les communiqués officiels"
        },
        {
            "name": "evenements",
            "description": "Opérations sur les événements scolaires"
        },
        {
            "name": "notifications",
            "description": "Opérations sur les notifications"
        },
        {
            "name": "preferences",
            "description": "Opérations sur les préférences de notification"
        }
    ]
    
    # Ajouter des composants de sécurité
    if "components" not in openapi_schema:
        openapi_schema["components"] = {}
    
    openapi_schema["components"]["securitySchemes"] = {
        "bearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT"
        }
    }
    
    # Appliquer la sécurité globalement
    openapi_schema["security"] = [{"bearerAuth": []}]
    
    # Personnaliser les chemins
    for path in openapi_schema["paths"]:
        for method in openapi_schema["paths"][path]:
            # Ajouter des exemples de réponses pour chaque endpoint
            if path.startswith("/communications") and method in ["get", "post"]:
                add_response_examples(
                    openapi_schema["paths"][path][method],
                    {"Communication": COMMUNICATION_EXAMPLE}
                )
            elif path.startswith("/messages") and method in ["get", "post"]:
                add_response_examples(
                    openapi_schema["paths"][path][method],
                    {"Message": MESSAGE_EXAMPLE}
                )
            elif path.startswith("/notifications") and method in ["get", "post"]:
                add_response_examples(
                    openapi_schema["paths"][path][method],
                    {"Notification": NOTIFICATION_EXAMPLE}
                )
            elif path.startswith("/preferences") and method in ["get", "post"]:
                add_response_examples(
                    openapi_schema["paths"][path][method],
                    {"Preference": PREFERENCE_EXAMPLE}
                )
            elif path.startswith("/evenements") and method in ["get", "post"]:
                add_response_examples(
                    openapi_schema["paths"][path][method],
                    {"Evenement": EVENEMENT_EXAMPLE}
                )
            elif path.startswith("/communiques") and method in ["get", "post"]:
                add_response_examples(
                    openapi_schema["paths"][path][method],
                    {"Communique": COMMUNIQUE_EXAMPLE}
                )
            
            # Ajouter des exemples d'erreurs pour tous les endpoints
            add_error_examples(openapi_schema["paths"][path][method])
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema


def add_response_examples(operation: Dict[str, Any], examples: Dict[str, Any]) -> None:
    """
    Ajoute des exemples de réponses à un endpoint.
    
    Args:
        operation: L'opération OpenAPI à modifier
        examples: Dictionnaire d'exemples par nom
    """
    if "responses" not in operation:
        return
    
    for status, response in operation["responses"].items():
        if status.startswith("2") and "content" in response:
            for content_type in response["content"]:
                if "examples" not in response["content"][content_type]:
                    response["content"][content_type]["examples"] = {}
                
                for example_name, example_value in examples.items():
                    response["content"][content_type]["examples"][example_name] = {
                        "summary": f"Exemple de {example_name}",
                        "value": example_value
                    }


def add_error_examples(operation: Dict[str, Any]) -> None:
    """
    Ajoute des exemples d'erreurs à un endpoint.
    
    Args:
        operation: L'opération OpenAPI à modifier
    """
    if "responses" not in operation:
        operation["responses"] = {}
    
    # Ajouter chaque exemple d'erreur pour les codes correspondants
    for status, error_example in ERROR_EXAMPLES.items():
        if str(status) not in operation["responses"]:
            operation["responses"][str(status)] = error_example
