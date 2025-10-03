"""
Configuration et documentation OpenAPI pour le service d'évaluation.

Ce module centralise toute la documentation des endpoints avec des exemples
complets, descriptions détaillées et schémas de réponse.
"""
from typing import Dict, Any

# Documentation des tags OpenAPI
TAGS_METADATA = [
    {
        "name": "Évaluations et Notes",
        "description": """
        **Gestion complète des évaluations et notes scolaires**
        
        Ce module permet de :
        - Créer et gérer des évaluations (contrôles, devoirs, examens)
        - Saisir et modifier les notes des élèves
        - Clôturer les évaluations pour validation
        - Suivre l'historique des modifications (audit)
        
        **Workflow typique :**
        1. L'enseignant crée une évaluation
        2. Il saisit les notes des élèves
        3. Il clôture l'évaluation
        4. Le système génère l'audit trail
        """,
        "externalDocs": {
            "description": "Guide des évaluations",
            "url": "/docs/evaluations-guide"
        }
    },
    {
        "name": "Bulletins Scolaires",
        "description": """
        **Génération et gestion des bulletins scolaires**
        
        Fonctionnalités principales :
        - Génération automatique des bulletins par période
        - Calcul des moyennes, rangs et mentions
        - Validation des bulletins par le directeur des études
        - Export PDF des bulletins
        - Statistiques de classe et de période
        
        **Intégrations :**
        - Vérification des frais scolaires (comptabilité-service)
        - Données élèves (school-service)
        """,
        "externalDocs": {
            "description": "Guide des bulletins",
            "url": "/docs/bulletins-guide"
        }
    },
    {
        "name": "Validations et Modifications",
        "description": """
        **Système de validation et contrôle qualité**
        
        Ce module assure :
        - Validation automatique des notes (cohérence, limites)
        - Détection d'anomalies et notes suspectes
        - Workflow de validation : enseignant → titulaire → directeur
        - Demandes de modification de notes avec justification
        - Rapports de validation et recommandations
        
        **Règles métier :**
        - Notes dans les limites définies
        - Pas de doublons pour un même élève
        - Justification obligatoire pour les modifications
        """,
        "externalDocs": {
            "description": "Guide des validations",
            "url": "/docs/validations-guide"
        }
    },
    {
        "name": "Périodes Académiques",
        "description": """
        **Gestion des périodes scolaires**
        
        Permet de :
        - Créer et configurer les périodes (trimestres, semestres)
        - Définir les dates de début/fin
        - Clôturer les périodes pour calculs finaux
        - Gérer les chevauchements et transitions
        
        **Types de périodes :**
        - Trimestres (3 par année)
        - Semestres (2 par année)
        - Périodes personnalisées
        """
    }
]

# Exemples de réponses pour la documentation
RESPONSE_EXAMPLES = {
    "evaluation_created": {
        "summary": "Évaluation créée avec succès",
        "value": {
            "id": 1,
            "titre": "Contrôle de Mathématiques",
            "description": "Évaluation sur les équations du second degré",
            "cours_id": 1,
            "classe_id": 1,
            "periode_id": 1,
            "date_evaluation": "2024-03-15",
            "note_max": 20.0,
            "coefficient": 2.0,
            "type_evaluation": "CONTROLE",
            "est_cloturee": False,
            "tenant_id": "ecole-001",
            "date_creation": "2024-03-01T10:00:00Z",
            "date_modification": "2024-03-01T10:00:00Z"
        }
    },
    "evaluation_list": {
        "summary": "Liste des évaluations",
        "value": [
            {
                "id": 1,
                "titre": "Contrôle de Mathématiques",
                "cours_id": 1,
                "classe_id": 1,
                "date_evaluation": "2024-03-15",
                "note_max": 20.0,
                "coefficient": 2.0,
                "est_cloturee": False
            },
            {
                "id": 2,
                "titre": "Devoir de Français",
                "cours_id": 2,
                "classe_id": 1,
                "date_evaluation": "2024-03-20",
                "note_max": 20.0,
                "coefficient": 1.5,
                "est_cloturee": True
            }
        ]
    },
    "bulletin_generated": {
        "summary": "Bulletin généré avec calculs",
        "value": {
            "id": 1,
            "eleve_id": 1,
            "classe_id": 1,
            "periode_id": 1,
            "moyenne_generale": 15.75,
            "rang": 3,
            "mention": "Assez Bien",
            "moyennes_matieres": {
                "Mathématiques": 16.5,
                "Français": 14.0,
                "Histoire": 17.0,
                "Sciences": 15.5
            },
            "commentaire_general": "Élève sérieux, peut encore progresser",
            "decision_conseil": "PASSAGE",
            "est_valide": False,
            "date_generation": "2024-03-25T14:30:00Z"
        }
    },
    "validation_report": {
        "summary": "Rapport de validation",
        "value": {
            "evaluation_id": 1,
            "statut": "VALIDE",
            "notes_valides": 25,
            "notes_invalides": 2,
            "erreurs": [
                {
                    "type": "NOTE_HORS_LIMITES",
                    "eleve_id": 15,
                    "valeur": 22.0,
                    "limite_max": 20.0,
                    "message": "Note supérieure à la limite maximale"
                }
            ],
            "recommandations": [
                "Vérifier les notes supérieures à 18/20",
                "Contrôler la cohérence des moyennes"
            ],
            "date_validation": "2024-03-25T16:45:00Z"
        }
    },
    "error_validation": {
        "summary": "Erreur de validation",
        "value": {
            "detail": [
                {
                    "loc": ["body", "note_max"],
                    "msg": "ensure this value is greater than 0",
                    "type": "value_error.number.not_gt",
                    "ctx": {"limit_value": 0}
                }
            ]
        }
    },
    "error_not_found": {
        "summary": "Ressource non trouvée",
        "value": {
            "detail": "Évaluation avec l'ID 999 non trouvée"
        }
    },
    "error_unauthorized": {
        "summary": "Accès non autorisé",
        "value": {
            "detail": "Token d'authentification manquant ou invalide"
        }
    },
    "error_forbidden": {
        "summary": "Permissions insuffisantes",
        "value": {
            "detail": "Permissions insuffisantes pour cette action. Rôle requis : directeur_etudes"
        }
    }
}

# Descriptions détaillées des paramètres
PARAMETER_DESCRIPTIONS = {
    "evaluation_id": "Identifiant unique de l'évaluation",
    "classe_id": "Identifiant de la classe concernée",
    "periode_id": "Identifiant de la période scolaire",
    "cours_id": "Identifiant du cours/matière",
    "eleve_id": "Identifiant de l'élève",
    "skip": "Nombre d'éléments à ignorer pour la pagination (défaut: 0)",
    "limit": "Nombre maximum d'éléments à retourner (défaut: 100, max: 500)",
    "date_debut": "Date de début pour filtrer les résultats (format: YYYY-MM-DD)",
    "date_fin": "Date de fin pour filtrer les résultats (format: YYYY-MM-DD)",
    "tenant_id": "Identifiant de l'école (tenant) pour l'isolation multi-tenant"
}

# Configuration OpenAPI personnalisée
OPENAPI_CONFIG = {
    "title": "API Service d'Évaluation",
    "description": """
    ## 🎓 Service de Gestion des Évaluations Scolaires
    
    API complète pour la gestion des évaluations, notes, bulletins et validations 
    dans un environnement scolaire multi-tenant.
    
    ### 🚀 Fonctionnalités Principales
    
    - **Évaluations** : Création, gestion et suivi des évaluations
    - **Notes** : Saisie, modification et audit des notes
    - **Bulletins** : Génération automatique avec calculs de moyennes
    - **Validations** : Contrôle qualité et workflow de validation
    - **Multi-tenant** : Isolation complète des données par école
    
    ### 🔐 Authentification
    
    Toutes les routes nécessitent une authentification JWT avec les rôles appropriés :
    - `enseignant` : Gestion des évaluations et notes
    - `titulaire` : Validation des notes de classe
    - `directeur_etudes` : Supervision et validation finale
    - `admin` : Accès complet
    
    ### 🏗️ Architecture
    
    - **Asynchrone** : Toutes les opérations sont non-bloquantes
    - **Cache Redis** : Optimisation des performances
    - **Base PostgreSQL** : Stockage robuste et ACID
    - **RabbitMQ** : Traitement asynchrone des tâches
    
    ### 📊 Monitoring
    
    - Métriques Prometheus intégrées
    - Logs structurés avec corrélation
    - Health checks complets
    - Tracing distribué
    """,
    "version": "1.0.0",
    "contact": {
        "name": "Équipe Technique École",
        "email": "tech@ecole-project.com",
        "url": "https://github.com/ecole-project/evaluation-service"
    },
    "license_info": {
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT"
    },
    "servers": [
        {
            "url": "http://localhost:8000",
            "description": "Environnement de développement"
        },
        {
            "url": "https://api-staging.ecole-project.com",
            "description": "Environnement de test"
        },
        {
            "url": "https://api.ecole-project.com",
            "description": "Environnement de production"
        }
    ]
}

# Schémas de sécurité
SECURITY_SCHEMES = {
    "BearerAuth": {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": "Token JWT obtenu via le service d'authentification"
    },
    "TenantHeader": {
        "type": "apiKey",
        "in": "header",
        "name": "X-Tenant-ID",
        "description": "Identifiant de l'école pour l'isolation multi-tenant"
    }
}

def get_openapi_schema() -> Dict[str, Any]:
    """
    Génère le schéma OpenAPI personnalisé avec toute la documentation.
    """
    return {
        **OPENAPI_CONFIG,
        "tags": TAGS_METADATA,
        "components": {
            "securitySchemes": SECURITY_SCHEMES,
            "examples": RESPONSE_EXAMPLES
        }
    }
