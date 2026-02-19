"""
Schémas Pydantic pour le module SuperAdmin Taasisi.

Ce module définit les structures de données pour la gestion des écoles,
des abonnements, des utilisateurs et des fonctionnalités d'administration
réservées à l'équipe interne de la startup Taasisi.

Architecture des niveaux d'accès SuperAdmin :
- MASTER : Compte coffre-fort (fondateurs uniquement)
- CTO : Fondateur technique (accès complet)
- BACKEND : Backend Lead (accès BD + API)
- DEVOPS : DevOps / Support (Log-in As + lecture)
- FRONTEND : Frontend Dev (lecture seule)
"""

from datetime import datetime, date
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, EmailStr, Field, field_validator
import re


# =============================================================================
# ENUMS - Niveaux d'accès et types de données
# =============================================================================


class SuperAdminLevel(str, Enum):
    """
    Niveaux d'accès pour les membres de l'équipe SuperAdmin.

    Chaque niveau détermine les actions autorisées dans le système :
    - MASTER : Peut tout faire, y compris supprimer des écoles
    - CTO : Accès complet sauf certaines actions critiques
    - BACKEND : Gestion technique, peut créer des écoles
    - DEVOPS : Support client, peut faire du Log-in As
    - FRONTEND : Lecture seule pour le développement
    """

    MASTER = "LEVEL_MASTER"
    CTO = "LEVEL_CTO"
    BACKEND = "LEVEL_BACKEND"
    DEVOPS = "LEVEL_DEVOPS"
    FRONTEND = "LEVEL_FRONTEND"


class PackAbonnement(str, Enum):
    """
    Packs d'abonnement disponibles pour les écoles.

    Pricing recommandé pour la RDC :
    - STARTER : 15-25 USD/mois (< 200 élèves)
    - PRO : 40-60 USD/mois (200-500 élèves)
    - ENTERPRISE : 100+ USD/mois (500+ élèves, sur devis)
    """

    STARTER = "starter"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class StatutEcole(str, Enum):
    """
    Statuts possibles pour une école cliente.

    Cycle de vie :
    EN_ATTENTE -> ACTIF -> (SUSPENDU) -> (SUPPRIME)
    """

    EN_ATTENTE = "en_attente"  # École créée, pas encore activée
    ACTIF = "actif"  # École opérationnelle
    SUSPENDU = "suspendu"  # Suspendue (impayé, etc.)
    SUPPRIME = "supprime"  # Soft-delete (30 jours de grâce)


class TypeEcole(str, Enum):
    """Types d'établissements scolaires en RDC."""

    MATERNELLE = "maternelle"
    PRIMAIRE = "primaire"
    SECONDAIRE = "secondaire"
    TECHNIQUE = "technique"
    PROFESSIONNEL = "professionnel"
    COMPLEXE = "complexe"  # Plusieurs niveaux


class ProvinceRDC(str, Enum):
    """Les 26 provinces de la République Démocratique du Congo."""

    KINSHASA = "Kinshasa"
    KONGO_CENTRAL = "Kongo-Central"
    KWANGO = "Kwango"
    KWILU = "Kwilu"
    MAI_NDOMBE = "Mai-Ndombe"
    EQUATEUR = "Équateur"
    MONGALA = "Mongala"
    NORD_UBANGI = "Nord-Ubangi"
    SUD_UBANGI = "Sud-Ubangi"
    TSHUAPA = "Tshuapa"
    TSHOPO = "Tshopo"
    BAS_UELE = "Bas-Uélé"
    HAUT_UELE = "Haut-Uélé"
    ITURI = "Ituri"
    NORD_KIVU = "Nord-Kivu"
    SUD_KIVU = "Sud-Kivu"
    MANIEMA = "Maniema"
    HAUT_KATANGA = "Haut-Katanga"
    LUALABA = "Lualaba"
    HAUT_LOMAMI = "Haut-Lomami"
    TANGANYIKA = "Tanganyika"
    LOMAMI = "Lomami"
    KASAI = "Kasaï"
    KASAI_CENTRAL = "Kasaï-Central"
    KASAI_ORIENTAL = "Kasaï-Oriental"
    SANKURU = "Sankuru"


class ActionAudit(str, Enum):
    """Types d'actions enregistrées dans les logs d'audit."""

    ECOLE_CREEE = "ECOLE_CREEE"
    ECOLE_MODIFIEE = "ECOLE_MODIFIEE"
    ECOLE_SUSPENDUE = "ECOLE_SUSPENDUE"
    ECOLE_REACTIVEE = "ECOLE_REACTIVEE"
    ECOLE_SUPPRIMEE = "ECOLE_SUPPRIMEE"
    IMPERSONNALISATION = "IMPERSONNALISATION"
    PASSWORD_RESET = "PASSWORD_RESET"
    ABONNEMENT_MODIFIE = "ABONNEMENT_MODIFIE"
    PAIEMENT_ENREGISTRE = "PAIEMENT_ENREGISTRE"
    BROADCAST_ENVOYE = "BROADCAST_ENVOYE"
    LOGIN_SUPERADMIN = "LOGIN_SUPERADMIN"
    TEAM_MEMBER_CREATED = "TEAM_MEMBER_CREATED"
    TENTATIVE_NON_AUTORISEE = "TENTATIVE_NON_AUTORISEE"


class CriticiteAudit(str, Enum):
    """Niveaux de criticité des actions loggées."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


# =============================================================================
# SCHÉMAS - Administrateur d'École (lors du provisioning)
# =============================================================================


class AdminEcoleCreate(BaseModel):
    """
    Informations de l'administrateur principal de l'école lors du provisioning.

    Cet admin recevra :
    - Un compte avec le rôle ROLE_ADMIN_ECOLE
    - Un mot de passe temporaire par SMS/Email
    - Les accès complets à son établissement
    """

    prenom: str = Field(
        ..., min_length=2, max_length=50, description="Prénom de l'admin"
    )
    nom: str = Field(..., min_length=2, max_length=50, description="Nom de l'admin")
    email: EmailStr = Field(..., description="Email professionnel de l'admin")
    telephone: str = Field(
        ...,
        pattern=r"^\+243\d{9}$",
        description="Numéro de téléphone RDC au format +243XXXXXXXXX",
    )

    @field_validator("telephone")
    @classmethod
    def valider_telephone_rdc(cls, v: str) -> str:
        """Valide le format du numéro de téléphone congolais."""
        if not re.match(r"^\+243\d{9}$", v):
            raise ValueError(
                "Le numéro doit être au format +243XXXXXXXXX (9 chiffres après +243)"
            )
        return v


# =============================================================================
# SCHÉMAS - Gestion des Écoles
# =============================================================================


class EcoleCreate(BaseModel):
    """
    Schéma pour créer une nouvelle école (Provisioning).

    Ce endpoint est réservé aux niveaux : MASTER, CTO, BACKEND

    Actions automatiques lors de la création :
    1. Création de l'entrée Ecole dans la BD
    2. Création du compte Admin École
    3. Génération du mot de passe temporaire
    4. Création de l'abonnement
    5. Envoi SMS + Email d'activation
    6. Log dans AuditLog
    """

    # Informations de base
    nom: str = Field(
        ..., min_length=3, max_length=200, description="Nom officiel de l'établissement"
    )
    province: ProvinceRDC = Field(..., description="Province de la RDC")
    ville: str = Field(..., min_length=2, max_length=100, description="Ville")
    commune: Optional[str] = Field(
        None, max_length=100, description="Commune (optionnel)"
    )
    adresse: Optional[str] = Field(None, max_length=300, description="Adresse complète")

    # Type d'établissement
    type_ecole: TypeEcole = Field(
        default=TypeEcole.SECONDAIRE, description="Type d'établissement scolaire"
    )
    options: List[str] = Field(
        default=[],
        description="Options/sections (ex: scientifique, littéraire, commerciale)",
    )

    # Abonnement
    pack: PackAbonnement = Field(
        default=PackAbonnement.STARTER, description="Pack d'abonnement choisi"
    )
    date_debut_abonnement: date = Field(
        ..., description="Date de début de l'abonnement"
    )
    duree_mois: int = Field(
        default=12, ge=1, le=36, description="Durée de l'abonnement en mois (1-36)"
    )

    # Administrateur principal
    admin: AdminEcoleCreate = Field(
        ..., description="Informations de l'administrateur principal"
    )


class EcoleUpdate(BaseModel):
    """
    Schéma pour la mise à jour d'une école existante.

    Tous les champs sont optionnels pour permettre des mises à jour partielles.

    Restrictions par niveau :
    - DEVOPS : Peut modifier nom, adresse, contact
    - BACKEND/CTO : Peut tout modifier sauf supprimer
    - MASTER : Accès complet
    """

    nom: Optional[str] = Field(None, min_length=3, max_length=200)
    province: Optional[ProvinceRDC] = None
    ville: Optional[str] = Field(None, min_length=2, max_length=100)
    commune: Optional[str] = Field(None, max_length=100)
    adresse: Optional[str] = Field(None, max_length=300)
    type_ecole: Optional[TypeEcole] = None
    options: Optional[List[str]] = None
    logo_url: Optional[str] = None


class EcoleResponse(BaseModel):
    """Schéma de réponse pour une école (liste)."""

    id: int
    uuid: str
    nom: str
    province: str
    ville: str
    type_ecole: str
    statut: StatutEcole
    pack: PackAbonnement
    admin_email: Optional[str] = None
    admin_telephone: Optional[str] = None
    nombre_eleves: int = 0
    nombre_enseignants: int = 0
    date_creation: datetime
    date_expiration_abonnement: Optional[datetime] = None
    derniere_connexion: Optional[datetime] = None

    class Config:
        from_attributes = True


class EcoleDetailResponse(BaseModel):
    """Schéma de réponse détaillée pour une école spécifique."""

    ecole: Dict[str, Any]
    admin: Dict[str, Any]
    abonnement: Dict[str, Any]
    statistiques: Dict[str, Any]
    historique_paiements: List[Dict[str, Any]] = []


class EcoleListResponse(BaseModel):
    """Schéma de réponse paginée pour la liste des écoles."""

    total: int
    page: int
    limit: int
    ecoles: List[EcoleResponse]


class EcoleCreateResponse(BaseModel):
    """Schéma de réponse après création d'une école."""

    success: bool
    ecole: Dict[str, Any]
    admin_compte: Dict[str, Any]
    notifications_envoyees: Dict[str, bool]


# =============================================================================
# SCHÉMAS - Suspension et Réactivation
# =============================================================================


class SuspensionRequest(BaseModel):
    """Schéma pour suspendre une école."""

    raison: str = Field(
        ...,
        min_length=5,
        description="Raison de la suspension (ex: impaye, demande_client)",
    )
    message_client: Optional[str] = Field(
        None, description="Message à afficher aux utilisateurs de l'école"
    )
    notifier_admin: bool = Field(
        default=True, description="Envoyer une notification à l'admin de l'école"
    )


class ReactivationRequest(BaseModel):
    """Schéma pour réactiver une école suspendue."""

    note: Optional[str] = Field(None, description="Note interne")
    prolonger_abonnement_jours: int = Field(
        default=0, ge=0, description="Nombre de jours à ajouter à l'abonnement"
    )


class SuppressionRequest(BaseModel):
    """
    Schéma pour supprimer une école (DANGEREUX).

    Réservé aux niveaux : MASTER, CTO uniquement.

    Sécurités requises :
    - Header X-Confirm-Delete avec l'UUID de l'école
    - Header X-Master-Password avec le hash du mot de passe
    """

    raison: str = Field(
        ..., min_length=10, description="Raison détaillée de la suppression"
    )
    confirmer_backup: bool = Field(
        ..., description="Confirmation que le backup a été effectué"
    )


# =============================================================================
# SCHÉMAS - Impersonnalisation (Log-in As)
# =============================================================================


class ImpersonateRequest(BaseModel):
    """
    Schéma pour démarrer une session d'impersonnalisation.

    Cette fonctionnalité permet au support de se connecter
    "en tant que" l'admin d'une école pour résoudre un problème.

    Toutes les actions sont loggées avec le contexte "support".
    """

    ecole_id: int = Field(..., description="ID de l'école à impersonner")
    raison: str = Field(
        ...,
        min_length=10,
        description="Raison de l'impersonnalisation (obligatoire pour l'audit)",
    )


class ImpersonateResponse(BaseModel):
    """Schéma de réponse pour l'impersonnalisation."""

    success: bool
    token_impersonnalisation: str
    expire_dans_minutes: int = 30
    ecole: Dict[str, Any]
    avertissement: str = "Toutes vos actions seront enregistrées dans l'audit log."


# =============================================================================
# SCHÉMAS - Réinitialisation de mot de passe
# =============================================================================


class ResetPasswordRequest(BaseModel):
    """Schéma pour réinitialiser le mot de passe d'un utilisateur."""

    envoyer_par: str = Field(
        default="sms",
        pattern="^(sms|email|both)$",
        description="Canal d'envoi du nouveau mot de passe",
    )
    raison: Optional[str] = Field(
        None, description="Raison de la réinitialisation (pour l'audit)"
    )


class ResetPasswordResponse(BaseModel):
    """Schéma de réponse pour la réinitialisation."""

    success: bool
    nouveau_mot_de_passe: str
    envoye_a: str
    methode: str


# =============================================================================
# SCHÉMAS - Abonnements et Facturation
# =============================================================================


class AbonnementResponse(BaseModel):
    """Schéma de réponse pour un abonnement."""

    ecole_id: int
    ecole_nom: str
    pack: PackAbonnement
    statut: str
    date_debut: date
    date_fin: date
    jours_restants: int
    montant_mensuel_usd: float
    paiement_en_retard: bool = False


class AbonnementListResponse(BaseModel):
    """Schéma de réponse paginée pour les abonnements."""

    total: int
    revenus_mensuels_usd: float
    abonnements: List[AbonnementResponse]
    alertes: Dict[str, int]


class AbonnementUpdate(BaseModel):
    """Schéma pour modifier un abonnement."""

    pack: Optional[PackAbonnement] = None
    date_fin: Optional[date] = None
    note_interne: Optional[str] = None


class PaiementCreate(BaseModel):
    """Schéma pour enregistrer un paiement."""

    ecole_id: int = Field(..., description="ID de l'école")
    montant: float = Field(..., gt=0, description="Montant du paiement")
    devise: str = Field(default="USD", pattern="^(USD|CDF)$")
    methode: str = Field(
        ..., description="Méthode de paiement (mobile_money, virement, especes)"
    )
    reference_externe: Optional[str] = Field(
        None, description="Référence de la transaction (ex: numéro Orange Money)"
    )
    date_paiement: date = Field(..., description="Date du paiement")
    note: Optional[str] = None


class PaiementResponse(BaseModel):
    """Schéma de réponse pour un paiement."""

    id: int
    ecole_id: int
    ecole_nom: str
    montant: float
    devise: str
    methode: str
    statut: str
    reference_externe: Optional[str] = None
    date_paiement: date
    date_creation: datetime
    note: Optional[str] = None

    class Config:
        from_attributes = True


class PaiementListResponse(BaseModel):
    """Schéma de réponse paginée pour les paiements."""

    total: int
    page: int
    limit: int
    paiements: List[PaiementResponse]
    statistiques: Dict[str, Any]  # revenus totaux, confirmés, en attente


class DashboardFacturationResponse(BaseModel):
    """Schéma de réponse pour le dashboard de facturation."""

    periode: str
    mrr_usd: float  # Monthly Recurring Revenue
    arr_usd: float  # Annual Recurring Revenue
    nouveaux_clients_mois: int
    churn_mois: int
    taux_renouvellement: float
    revenus_par_pack: Dict[str, float]
    top_provinces: List[Dict[str, Any]]


# =============================================================================
# SCHÉMAS - Audit Logs
# =============================================================================


class AuditLogEntry(BaseModel):
    """Schéma pour une entrée de log d'audit."""

    id: int
    timestamp: datetime
    acteur: Dict[str, Any]  # {id, email, niveau}
    action: ActionAudit
    cible: Optional[Dict[str, Any]]  # {type, id, nom}
    details: Dict[str, Any]
    ip_address: str
    user_agent: Optional[str] = None
    criticite: CriticiteAudit


class AuditLogListResponse(BaseModel):
    """Schéma de réponse paginée pour les audit logs."""

    total: int
    logs: List[AuditLogEntry]


# =============================================================================
# SCHÉMAS - Dashboard SuperAdmin
# =============================================================================


class DashboardSuperAdminResponse(BaseModel):
    """Schéma de réponse pour le dashboard global SuperAdmin."""

    timestamp: datetime
    kpis: Dict[str, Any]
    croissance: Dict[str, Any]
    alertes: Dict[str, int]
    repartition_geographique: List[Dict[str, Any]]
    ecoles_par_pack: Dict[str, int] = {}


# =============================================================================
# SCHÉMAS - Broadcast / Communication
# =============================================================================


class BroadcastCreate(BaseModel):
    """Schéma pour envoyer une annonce à toutes les écoles."""

    titre: str = Field(..., min_length=5, max_length=200)
    message: str = Field(..., min_length=20, max_length=2000)
    type: str = Field(default="info", pattern="^(maintenance|info|urgent)$")
    toutes_ecoles: bool = Field(default=True, description="Envoyer à toutes les écoles")
    provinces: Optional[List[ProvinceRDC]] = Field(
        None, description="Limiter aux provinces spécifiques"
    )
    ecoles_ids: Optional[List[int]] = Field(
        None, description="Limiter à des écoles spécifiques"
    )
    canaux: List[str] = Field(
        default=["in_app"], description="Canaux d'envoi (in_app, email, sms)"
    )
    afficher_jusqua: Optional[datetime] = Field(
        None, description="Date de fin d'affichage du message"
    )


class BroadcastResponse(BaseModel):
    """Schéma de réponse après envoi d'un broadcast."""

    success: bool
    broadcast_id: str
    destinataires: Dict[str, int]
    statut_envoi: Dict[str, str]


# =============================================================================
# SCHÉMAS - Gestion Équipe SuperAdmin
# =============================================================================


class TeamMemberCreate(BaseModel):
    """
    Schéma pour créer un nouveau membre de l'équipe SuperAdmin.

    RÉSERVÉ AU NIVEAU MASTER UNIQUEMENT.

    Le nouveau membre sera :
    - Créé en tant qu'Utilisateur avec rôle SUPER_ADMINISTRATEUR
    - Ajouté à la table superadmins avec le niveau spécifié
    - Recevra un email avec ses credentials
    """

    email: EmailStr = Field(..., description="Email professionnel du membre")
    prenom: str = Field(..., min_length=2, max_length=50, description="Prénom")
    nom: str = Field(..., min_length=2, max_length=50, description="Nom")
    niveau: SuperAdminLevel = Field(
        ..., description="Niveau d'accès (MASTER, CTO, BACKEND, DEVOPS, FRONTEND)"
    )
    telephone: Optional[str] = Field(
        None,
        pattern=r"^\+243\d{9}$",
        description="Numéro optionnel au format +243XXXXXXXXX",
    )
    note_interne: Optional[str] = Field(
        None,
        max_length=500,
        description="Note interne sur ce membre (ex: date de départ prévue)",
    )


class TeamMemberUpdate(BaseModel):
    """Schéma pour mettre à jour un membre de l'équipe."""

    niveau: Optional[SuperAdminLevel] = Field(
        None, description="Nouveau niveau d'accès"
    )
    est_actif: Optional[bool] = Field(None, description="Activer/désactiver le compte")
    note_interne: Optional[str] = Field(None, max_length=500)


class TeamMemberResponse(BaseModel):
    """Schéma de réponse pour un membre de l'équipe."""

    id: int
    utilisateur_id: int
    email: str
    prenom: str
    nom: str
    nom_complet: str
    niveau: SuperAdminLevel
    est_actif: bool = True
    date_creation: datetime
    derniere_action: Optional[datetime] = None
    note_interne: Optional[str] = None

    class Config:
        from_attributes = True


class TeamMemberListResponse(BaseModel):
    """Schéma de réponse pour la liste de l'équipe."""

    total: int
    membres: List[TeamMemberResponse]
    par_niveau: Dict[str, int]  # Comptage par niveau


class TeamMemberCreateResponse(BaseModel):
    """Schéma de réponse après création d'un membre."""

    success: bool
    membre: TeamMemberResponse
    mot_de_passe_temporaire: str
    message: str = (
        "Membre créé avec succès. Mot de passe à transmettre de façon sécurisée."
    )


# =============================================================================
# SCHÉMAS - Changement de Mot de Passe SuperAdmin
# =============================================================================


class ChangePasswordRequest(BaseModel):
    """
    Schéma pour le changement de mot de passe d'un SuperAdmin.

    Le SuperAdmin doit fournir son mot de passe actuel pour vérification,
    puis le nouveau mot de passe (minimum 12 caractères) et sa confirmation.
    """

    mot_de_passe_actuel: str = Field(
        ..., min_length=1, description="Mot de passe actuel pour vérification"
    )
    nouveau_mot_de_passe: str = Field(
        ...,
        min_length=12,
        description="Nouveau mot de passe (minimum 12 caractères)",
    )
    confirmation_mot_de_passe: str = Field(
        ..., description="Confirmation du nouveau mot de passe"
    )


class ChangePasswordResponse(BaseModel):
    """Schéma de réponse après changement de mot de passe."""

    success: bool
    message: str


# =============================================================================
# SCHÉMAS - Suppression d'École (Soft-Delete)
# =============================================================================


class EcoleDeleteRequest(BaseModel):
    """
    Schéma pour la suppression (archivage) d'une école.

    RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.

    La suppression est un soft-delete :
    - L'école passe en statut SUPPRIME
    - Les données sont conservées pour audit
    - L'accès est bloqué pour tous les utilisateurs de l'école
    """

    raison: str = Field(
        ...,
        min_length=10,
        max_length=500,
        description="Raison détaillée de la suppression",
    )
    confirmation_nom: str = Field(
        ...,
        description="Nom exact de l'école pour confirmation (évite les erreurs)",
    )


class EcoleDeleteResponse(BaseModel):
    """Schéma de réponse après archivage d'une école."""

    success: bool
    ecole_id: int
    ecole_nom: str
    statut: str = "supprime"
    date_suppression: datetime
    message: str


# =============================================================================
# SCHÉMAS - Réinitialisation Mot de Passe Admin
# =============================================================================


class CanalNotification(str, Enum):
    """Canaux de notification disponibles."""

    EMAIL = "email"
    WHATSAPP = "whatsapp"


class ResetPasswordRequest(BaseModel):
    """
    Schéma pour réinitialiser le mot de passe d'un admin d'école.

    Le nouveau mot de passe sera envoyé via les canaux spécifiés.
    Les canaux supportés sont : email, whatsapp (pas de SMS pour l'instant).
    """

    canaux: List[CanalNotification] = Field(
        default=[CanalNotification.EMAIL],
        description="Canaux d'envoi : email, whatsapp",
    )


class ResetPasswordResponse(BaseModel):
    """Schéma de réponse après réinitialisation de mot de passe."""

    success: bool
    ecole_id: int
    admin_email: str
    nouveau_password: str = Field(
        ..., description="Mot de passe temporaire (affiché une seule fois)"
    )
    canaux_envoyes: List[str]
    canaux_echoues: List[str] = []
    message: str


# =============================================================================
# SCHÉMAS - Mode Maintenance Global
# =============================================================================


class MaintenanceRequest(BaseModel):
    """
    Schéma pour activer/désactiver le mode maintenance.

    RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.

    Quand le mode maintenance est actif :
    - Toutes les requêtes non-SuperAdmin retournent une erreur 503
    - Un message personnalisé est affiché aux utilisateurs
    """

    actif: bool = Field(..., description="True pour activer, False pour désactiver")
    message: Optional[str] = Field(
        default="Maintenance en cours. Veuillez réessayer dans quelques minutes.",
        max_length=500,
        description="Message affiché aux utilisateurs",
    )
    duree_estimee_minutes: Optional[int] = Field(
        default=60,
        ge=5,
        le=1440,
        description="Durée estimée en minutes (5 min - 24h)",
    )


class MaintenanceResponse(BaseModel):
    """Schéma de réponse pour le statut de maintenance."""

    actif: bool
    message: Optional[str] = None
    duree_estimee_minutes: Optional[int] = None
    active_depuis: Optional[datetime] = None
    active_par: Optional[str] = None


# =============================================================================
# SCHÉMAS - Modification d'Abonnement
# =============================================================================


class AbonnementUpdateRequest(BaseModel):
    """
    Schéma pour modifier un abonnement existant.

    RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.

    Permet :
    - Changer le pack (upgrade/downgrade)
    - Prolonger la durée de l'abonnement
    """

    pack: Optional[PackAbonnement] = Field(
        None, description="Nouveau pack (starter, pro, enterprise)"
    )
    extension_mois: Optional[int] = Field(
        None,
        ge=1,
        le=24,
        description="Nombre de mois à ajouter à l'abonnement (1-24)",
    )
    notes: Optional[str] = Field(
        None,
        max_length=500,
        description="Notes internes sur cette modification",
    )


class AbonnementUpdateResponse(BaseModel):
    """Schéma de réponse après modification d'abonnement."""

    success: bool
    abonnement_id: int
    ecole_id: int
    ecole_nom: str
    ancien_pack: Optional[str] = None
    nouveau_pack: str
    ancienne_expiration: Optional[datetime] = None
    nouvelle_expiration: datetime
    message: str


# =============================================================================
# SCHÉMAS - Envoi de Facture
# =============================================================================


class FactureRequest(BaseModel):
    """
    Schéma pour envoyer une facture à une école.

    RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.

    La facture est envoyée sous forme d'email texte simple.
    """

    periode: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}$",
        description="Période de facturation au format YYYY-MM",
    )
    montant: float = Field(
        ...,
        gt=0,
        description="Montant en USD",
    )
    devise: str = Field(default="USD", description="Devise (USD, CDF)")
    notes: Optional[str] = Field(
        None,
        max_length=1000,
        description="Notes ou détails supplémentaires",
    )
    canaux: List[CanalNotification] = Field(
        default=[CanalNotification.EMAIL],
        description="Canaux d'envoi : email, whatsapp",
    )


class FactureResponse(BaseModel):
    """Schéma de réponse après envoi de facture."""

    success: bool
    ecole_id: int
    ecole_nom: str
    periode: str
    montant: float
    devise: str
    canaux_envoyes: List[str]
    canaux_echoues: List[str] = []
    message: str


# =============================================================================
# SCHÉMAS - Gestion des Impayés
# =============================================================================


class EcoleImpaye(BaseModel):
    """Représentation d'une école en impayé."""

    id: int
    nom: str
    province: str
    pack: str
    admin_email: Optional[str] = None
    admin_telephone: Optional[str] = None
    date_expiration: datetime
    jours_impayes: int
    action_recommandee: str  # "rappel" | "limitation" | "suspension"


class ImpayesCheckResponse(BaseModel):
    """Schéma de réponse pour la vérification des impayés."""

    total_impayes: int
    ecoles_rappel: List[EcoleImpaye] = []  # J+1 à J+14
    ecoles_limitation: List[EcoleImpaye] = []  # J+15 à J+30
    ecoles_suspension: List[EcoleImpaye] = []  # J+31+
    montant_total_du: float
    devise: str = "USD"


class ActionImpaye(str, Enum):
    """Actions possibles sur les impayés."""

    RAPPEL = "rappel"
    LIMITATION = "limitation"
    SUSPENSION = "suspension"


class ImpayesProcessRequest(BaseModel):
    """Schéma pour traiter les impayés."""

    action: ActionImpaye = Field(..., description="Action à exécuter")
    ecole_ids: Optional[List[int]] = Field(
        None, description="IDs des écoles à traiter (None = toutes celles concernées)"
    )


class ImpayesProcessResponse(BaseModel):
    """Schéma de réponse après traitement des impayés."""

    success: bool
    action: str
    ecoles_traitees: int
    ecoles_echouees: int
    details: List[Dict[str, Any]] = []
    message: str


# =============================================================================
# SCHÉMAS - Export CSV/Excel
# =============================================================================


class ExportFormat(str, Enum):
    """Formats d'export disponibles."""

    CSV = "csv"
    EXCEL = "xlsx"


class ExportDataType(str, Enum):
    """Types de données exportables."""

    ECOLES = "ecoles"
    PAIEMENTS = "paiements"
    ABONNEMENTS = "abonnements"
    AUDIT_LOGS = "audit_logs"


class ExportRequest(BaseModel):
    """Schéma pour demander un export de données."""

    data_type: ExportDataType = Field(..., description="Type de données à exporter")
    format: ExportFormat = Field(
        default=ExportFormat.CSV, description="Format du fichier"
    )
    filtres: Optional[Dict[str, Any]] = Field(
        None, description="Filtres optionnels (province, pack, statut...)"
    )
    date_debut: Optional[date] = Field(None, description="Date de début (YYYY-MM-DD)")
    date_fin: Optional[date] = Field(None, description="Date de fin (YYYY-MM-DD)")


class ExportResponse(BaseModel):
    """Schéma de réponse pour un export."""

    success: bool
    filename: str
    data_type: str
    format: str
    total_lignes: int
    taille_bytes: int
    message: str


# =============================================================================
# SCHÉMAS - Broadcast (Notifications globales)
# =============================================================================


class BroadcastType(str, Enum):
    """Types de broadcasts."""

    INFORMATION = "information"
    MAINTENANCE = "maintenance"
    URGENT = "urgent"
    PROMOTION = "promotion"


class BroadcastCreate(BaseModel):
    """Schéma pour créer un broadcast."""

    titre: str = Field(
        ..., min_length=5, max_length=200, description="Titre du broadcast"
    )
    contenu: str = Field(..., min_length=10, description="Contenu du message")
    type: BroadcastType = Field(
        default=BroadcastType.INFORMATION, description="Type de notification"
    )
    ecoles_cibles: Optional[List[int]] = Field(
        None, description="IDs des écoles cibles (None = toutes)"
    )


class BroadcastResponse(BaseModel):
    """Schéma de réponse pour un broadcast."""

    id: int
    titre: str
    contenu: str
    type: str
    date_creation: datetime
    date_envoi: Optional[datetime] = None
    envoye: bool
    nombre_destinataires: int
    cree_par_id: int
    cree_par_nom: Optional[str] = None


class BroadcastListResponse(BaseModel):
    """Schéma de réponse pour la liste des broadcasts."""

    total: int
    broadcasts: List[BroadcastResponse]


class BroadcastSendResponse(BaseModel):
    """Schéma de réponse après envoi d'un broadcast."""

    success: bool
    broadcast_id: int
    ecoles_notifiees: int
    ecoles_echouees: int
    message: str


# =============================================================================
# SCHÉMAS - Configurations globales système
# =============================================================================


class SystemConfigUpdate(BaseModel):
    """Schéma pour modifier une configuration système."""

    valeur: str = Field(..., max_length=500, description="Nouvelle valeur")
    description: Optional[str] = Field(
        None, max_length=200, description="Description optionnelle"
    )


class SystemConfigResponse(BaseModel):
    """Schéma de réponse pour une configuration système."""

    cle: str
    valeur: str
    description: Optional[str] = None
    modifie_le: Optional[datetime] = None
    modifie_par: Optional[str] = None


class SystemConfigListResponse(BaseModel):
    """Schéma de réponse pour la liste des configurations."""

    total: int
    configs: List[SystemConfigResponse]


# =============================================================================
# SCHÉMAS - Statistiques d'utilisation par école
# =============================================================================


class EcoleStatsResponse(BaseModel):
    """Schéma de réponse pour les statistiques d'une école."""

    ecole_id: int
    nom: str
    province: str

    # Métriques d'utilisation
    nombre_utilisateurs: int = 0
    nombre_eleves: int = 0
    nombre_classes: int = 0
    nombre_enseignants: int = 0

    # Activité
    derniere_connexion: Optional[datetime] = None
    connexions_30_jours: int = 0
    actions_30_jours: int = 0

    # Abonnement
    pack: str
    statut_abonnement: str
    date_debut_abonnement: Optional[datetime] = None
    date_fin_abonnement: Optional[datetime] = None
    jours_restants: int = 0

    # Financier
    paiements_total: float = 0.0
    dernier_paiement: Optional[datetime] = None
    devise: str = "USD"


# =============================================================================
# SCHÉMAS - Promotion Essai Gratuit
# =============================================================================


class PromotionEssaiGratuitRequest(BaseModel):
    """
    Schéma pour attribuer un essai gratuit à une ou plusieurs écoles.

    RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.

    Permet d'offrir un accès complet gratuit pendant une durée définie.
    L'abonnement passe en statut ESSAI avec montant à 0 USD.
    """

    ecole_ids: List[int] = Field(
        ...,
        min_length=1,
        description="Liste des IDs des écoles bénéficiaires (1 ou plusieurs)",
    )
    duree_jours: int = Field(
        ...,
        ge=1,
        le=365,
        description="Durée de l'essai en jours (1-365)",
    )
    pack: PackAbonnement = Field(
        default=PackAbonnement.PRO,
        description="Pack offert pendant l'essai (défaut : PRO pour montrer toute la valeur)",
    )
    raison: str = Field(
        ...,
        min_length=5,
        max_length=500,
        description="Raison de la promotion (pour l'audit log)",
    )
    notifier_ecoles: bool = Field(
        default=True,
        description="Envoyer une notification aux écoles bénéficiaires",
    )


class PromotionEcoleResultat(BaseModel):
    """Résultat de l'attribution d'essai gratuit pour une école."""

    ecole_id: int
    ecole_nom: str
    success: bool
    message: str
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    pack: Optional[str] = None


class PromotionEssaiGratuitResponse(BaseModel):
    """Schéma de réponse globale après attribution d'essai gratuit."""

    success: bool
    total_ecoles: int
    ecoles_traitees: int
    ecoles_echouees: int
    raison: str
    duree_jours: int
    resultats: List[PromotionEcoleResultat]
    message: str
