"""
Modèles SQLAlchemy pour la gestion des écoles et abonnements (Module SuperAdmin).

Ce module définit les entités principales pour le SaaS multi-tenant Taasisi :
- Ecole : Représente un établissement scolaire client
- Abonnement : Gère la facturation et les packs
- AuditLog : Trace toutes les actions SuperAdmin

Architecture multi-tenant :
- Chaque école a un UUID unique servant de tenant_id
- Les données sont isolées par ecole_id dans les autres services
- Le SuperAdmin a une vue cross-tenant
"""

import enum
import uuid as uuid_lib
from datetime import datetime, timedelta

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

# Importer la Base depuis le fichier user.py existant
from .user import Base


# =============================================================================
# ENUMS - Statuts et types
# =============================================================================


class StatutEcoleEnum(enum.Enum):
    """
    Statuts possibles pour une école cliente.

    Cycle de vie typique :
    EN_ATTENTE -> ACTIF -> (SUSPENDU pour impayé) -> ACTIF (après régularisation)
                        -> SUPPRIME (après demande client)
    """

    EN_ATTENTE = "en_attente"  # Créée mais pas encore activée
    ACTIF = "actif"  # Opérationnelle
    SUSPENDU = "suspendu"  # Suspendue (impayé, etc.)
    SUPPRIME = "supprime"  # Soft-deleted (données conservées 30 jours)


class TypeEcoleEnum(enum.Enum):
    """Types d'établissements scolaires en RDC."""

    MATERNELLE = "maternelle"
    PRIMAIRE = "primaire"
    SECONDAIRE = "secondaire"
    TECHNIQUE = "technique"
    PROFESSIONNEL = "professionnel"
    COMPLEXE = "complexe"  # Plusieurs niveaux


class PackAbonnementEnum(enum.Enum):
    """
    Packs d'abonnement disponibles.

    Pricing suggéré pour la RDC :
    - STARTER : 15-25 USD/mois (< 200 élèves)
    - PRO : 40-60 USD/mois (200-500 élèves)
    - ENTERPRISE : 100+ USD/mois (500+ élèves)
    """

    STARTER = "starter"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class StatutAbonnementEnum(enum.Enum):
    """Statuts d'un abonnement."""

    ESSAI = "essai"  # Période d'essai gratuite
    ACTIF = "actif"  # Payé et actif
    LIMITE = "limite"  # Fonctionnalités limitées (impayé)
    EXPIRE = "expire"  # Non renouvelé
    ANNULE = "annule"  # Annulé par le client


class ActionAuditEnum(enum.Enum):
    """Types d'actions enregistrées dans les logs d'audit SuperAdmin."""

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
    TEAM_MEMBER_DELETED = "TEAM_MEMBER_DELETED"
    TENTATIVE_NON_AUTORISEE = "TENTATIVE_NON_AUTORISEE"
    # Nouvelles actions gouvernance
    ECOLE_ARCHIVEE = "ECOLE_ARCHIVEE"
    PASSWORD_RESET_ADMIN = "PASSWORD_RESET_ADMIN"
    FACTURE_ENVOYEE = "FACTURE_ENVOYEE"
    MAINTENANCE_ACTIVEE = "MAINTENANCE_ACTIVEE"
    MAINTENANCE_DESACTIVEE = "MAINTENANCE_DESACTIVEE"
    RAPPEL_IMPAYE = "RAPPEL_IMPAYE"
    LIMITATION_APPLIQUEE = "LIMITATION_APPLIQUEE"
    # Nouvelles actions Sprint 10
    EXPORT_DONNEES = "EXPORT_DONNEES"
    BROADCAST_CREE = "BROADCAST_CREE"
    BROADCAST_SUPPRIME = "BROADCAST_SUPPRIME"
    CONFIG_MODIFIEE = "CONFIG_MODIFIEE"
    ECOLE_STATS_CONSULTEES = "ECOLE_STATS_CONSULTEES"
    PROMOTION_ESSAI_GRATUIT = "PROMOTION_ESSAI_GRATUIT"
    TEAM_MEMBER_UPDATED = "TEAM_MEMBER_UPDATED"


class CriticiteAuditEnum(enum.Enum):
    """Niveaux de criticité des actions loggées."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class SuperAdminLevelEnum(enum.Enum):
    """
    Niveaux d'accès pour les membres de l'équipe SuperAdmin.

    Hiérarchie des permissions :
    - MASTER : Accès total (fondateurs uniquement)
    - CTO : Accès complet sauf actions critiques
    - BACKEND : Gestion technique, création d'écoles
    - DEVOPS : Support client, Log-in As
    - FRONTEND : Lecture seule
    """

    MASTER = "LEVEL_MASTER"
    CTO = "LEVEL_CTO"
    BACKEND = "LEVEL_BACKEND"
    DEVOPS = "LEVEL_DEVOPS"
    FRONTEND = "LEVEL_FRONTEND"


# =============================================================================
# MODÈLE - École (Tenant)
# =============================================================================


class Ecole(Base):
    """
    Modèle représentant une école cliente dans le SaaS Taasisi.

    Chaque école est un tenant isolé :
    - Possède son propre admin (ROLE_ADMIN_ECOLE)
    - Ses données sont filtrées par ecole_id dans tous les services
    - Le SuperAdmin peut voir toutes les écoles (cross-tenant)

    Relations :
    - Un abonnement actif (one-to-one via backref)
    - Un admin principal (FK vers Utilisateur)
    - Des paiements historiques (one-to-many)
    """

    __tablename__ = "ecoles"

    # -------------------------------------------------------------------------
    # Identifiants
    # -------------------------------------------------------------------------
    id = Column(Integer, primary_key=True, index=True)
    uuid = Column(
        String(36),
        unique=True,
        default=lambda: str(uuid_lib.uuid4()),
        nullable=False,
        index=True,
        comment="UUID unique servant de tenant_id pour l'isolation des données",
    )

    # -------------------------------------------------------------------------
    # Informations de base
    # -------------------------------------------------------------------------
    nom = Column(
        String(200),
        nullable=False,
        index=True,
        comment="Nom officiel de l'établissement",
    )
    province = Column(
        String(50), nullable=False, index=True, comment="Province de la RDC"
    )
    ville = Column(String(100), nullable=False)
    commune = Column(String(100), nullable=True)
    adresse = Column(String(300), nullable=True)

    # -------------------------------------------------------------------------
    # Type et configuration
    # -------------------------------------------------------------------------
    type_ecole = Column(
        Enum(TypeEcoleEnum), default=TypeEcoleEnum.SECONDAIRE, nullable=False
    )
    options = Column(
        JSON,
        default=[],
        comment="Liste des sections/options (ex: scientifique, littéraire)",
    )
    logo_url = Column(String(500), nullable=True)

    # -------------------------------------------------------------------------
    # Statut et dates
    # -------------------------------------------------------------------------
    statut = Column(
        Enum(StatutEcoleEnum),
        default=StatutEcoleEnum.EN_ATTENTE,
        nullable=False,
        index=True,
    )
    date_creation = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    date_activation = Column(DateTime(timezone=True), nullable=True)
    date_suspension = Column(DateTime(timezone=True), nullable=True)
    date_suppression = Column(DateTime(timezone=True), nullable=True)

    # -------------------------------------------------------------------------
    # Administrateur principal
    # -------------------------------------------------------------------------
    admin_id = Column(
        Integer,
        ForeignKey("utilisateurs.id"),
        nullable=True,
        comment="ID de l'administrateur principal de l'école",
    )

    # -------------------------------------------------------------------------
    # Métriques (dénormalisées pour performance du dashboard)
    # -------------------------------------------------------------------------
    nombre_eleves = Column(Integer, default=0)
    nombre_enseignants = Column(Integer, default=0)
    nombre_classes = Column(Integer, default=0)
    derniere_activite = Column(DateTime(timezone=True), nullable=True)

    # -------------------------------------------------------------------------
    # Relations
    # -------------------------------------------------------------------------
    admin = relationship(
        "Utilisateur", foreign_keys=[admin_id], backref="ecole_administree"
    )
    abonnements = relationship(
        "Abonnement", back_populates="ecole", cascade="all, delete-orphan"
    )
    paiements = relationship(
        "Paiement", back_populates="ecole", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Ecole(id={self.id}, nom='{self.nom}', statut={self.statut.value})>"

    @property
    def abonnement_actif(self):
        """Retourne l'abonnement actuellement actif, s'il existe."""
        for abo in self.abonnements:
            if abo.statut == StatutAbonnementEnum.ACTIF:
                return abo
        return None

    @property
    def est_actif(self):
        """Vérifie si l'école est active et a un abonnement valide."""
        return (
            self.statut == StatutEcoleEnum.ACTIF and self.abonnement_actif is not None
        )


# =============================================================================
# MODÈLE - Abonnement
# =============================================================================


class Abonnement(Base):
    """
    Modèle représentant un abonnement pour une école.

    Gère le cycle de vie de la facturation :
    - Création lors du provisioning de l'école
    - Renouvellement après paiement
    - Expiration automatique si non renouvelé
    """

    __tablename__ = "abonnements"

    id = Column(Integer, primary_key=True, index=True)

    # Référence à l'école
    ecole_id = Column(
        Integer, ForeignKey("ecoles.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Pack et pricing
    pack = Column(
        Enum(PackAbonnementEnum), default=PackAbonnementEnum.STARTER, nullable=False
    )
    montant_mensuel_usd = Column(Float, nullable=False, default=0.0)

    # Dates
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)

    # Statut
    statut = Column(
        Enum(StatutAbonnementEnum),
        default=StatutAbonnementEnum.ESSAI,
        nullable=False,
        index=True,
    )

    # Métadonnées
    cree_le = Column(DateTime(timezone=True), server_default=func.now())
    modifie_le = Column(DateTime(timezone=True), onupdate=func.now())
    note_interne = Column(Text, nullable=True)

    # Relations
    ecole = relationship("Ecole", back_populates="abonnements")

    def __repr__(self):
        return f"<Abonnement(id={self.id}, ecole_id={self.ecole_id}, pack={self.pack.value})>"

    @property
    def jours_restants(self):
        """Calcule le nombre de jours restants avant expiration."""
        from datetime import date

        today = date.today()
        if self.date_fin < today:
            return 0
        return (self.date_fin - today).days

    @property
    def est_expire(self):
        """Vérifie si l'abonnement est expiré."""
        from datetime import date

        return self.date_fin < date.today()


# =============================================================================
# MODÈLE - Paiement
# =============================================================================


class Paiement(Base):
    """
    Modèle représentant un paiement reçu d'une école.

    Supporte les méthodes de paiement courantes en RDC :
    - Mobile Money (Orange, Airtel, M-Pesa, etc.)
    - Virement bancaire
    - Espèces
    """

    __tablename__ = "paiements_saas"

    id = Column(Integer, primary_key=True, index=True)

    # Référence à l'école
    ecole_id = Column(
        Integer, ForeignKey("ecoles.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Montant
    montant = Column(Float, nullable=False)
    devise = Column(String(10), default="USD")

    # Méthode de paiement
    methode = Column(
        String(50), nullable=False, comment="mobile_money, virement, especes, etc."
    )
    reference_externe = Column(
        String(100),
        nullable=True,
        comment="Référence de la transaction (ex: numéro Orange Money)",
    )

    # Dates
    date_paiement = Column(Date, nullable=False)
    date_enregistrement = Column(DateTime(timezone=True), server_default=func.now())

    # Métadonnées
    enregistre_par_id = Column(
        Integer,
        ForeignKey("utilisateurs.id"),
        nullable=True,
        comment="SuperAdmin qui a enregistré le paiement",
    )
    note = Column(Text, nullable=True)

    # Relations
    ecole = relationship("Ecole", back_populates="paiements")

    def __repr__(self):
        return f"<Paiement(id={self.id}, ecole_id={self.ecole_id}, montant={self.montant} {self.devise})>"


# =============================================================================
# MODÈLE - SuperAdmin (extension de Utilisateur)
# =============================================================================


class SuperAdmin(Base):
    """
    Extension du modèle Utilisateur pour les membres de l'équipe Taasisi.

    Stocke les informations spécifiques au niveau d'accès SuperAdmin.
    Un SuperAdmin est lié à un Utilisateur existant avec le rôle SUPER_ADMINISTRATEUR.
    """

    __tablename__ = "superadmins"

    id = Column(Integer, primary_key=True, index=True)

    # Lien vers l'utilisateur
    utilisateur_id = Column(
        Integer,
        ForeignKey("utilisateurs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )

    # Niveau d'accès interne
    niveau = Column(
        Enum(SuperAdminLevelEnum), default=SuperAdminLevelEnum.FRONTEND, nullable=False
    )

    # Métadonnées
    cree_le = Column(DateTime(timezone=True), server_default=func.now())
    derniere_action = Column(DateTime(timezone=True), nullable=True)

    # Relations
    utilisateur = relationship("Utilisateur", backref="superadmin_profile")

    def __repr__(self):
        return f"<SuperAdmin(id={self.id}, niveau={self.niveau.value})>"

    def peut_creer_ecole(self) -> bool:
        """Vérifie si ce SuperAdmin peut créer des écoles."""
        return self.niveau in [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
        ]

    def peut_supprimer_ecole(self) -> bool:
        """Vérifie si ce SuperAdmin peut supprimer des écoles."""
        return self.niveau in [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]

    def peut_impersonner(self) -> bool:
        """Vérifie si ce SuperAdmin peut utiliser Log-in As."""
        return self.niveau in [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
        ]


# =============================================================================
# MODÈLE - AuditLog
# =============================================================================


class AuditLog(Base):
    """
    Modèle pour les logs d'audit des actions SuperAdmin.

    Chaque action critique est enregistrée avec :
    - Qui (acteur SuperAdmin)
    - Quoi (action effectuée)
    - Sur quoi (cible : école, utilisateur, etc.)
    - Quand (timestamp)
    - D'où (IP, User-Agent)

    Ces logs sont essentiels pour :
    - La traçabilité en cas de litige
    - La détection de comportements anormaux
    - La conformité réglementaire
    """

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)

    # Horodatage
    timestamp = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Acteur (SuperAdmin qui a effectué l'action)
    acteur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    acteur_email = Column(String(255), nullable=False)
    acteur_niveau = Column(Enum(SuperAdminLevelEnum), nullable=False)

    # Action effectuée
    action = Column(Enum(ActionAuditEnum), nullable=False, index=True)

    # Cible de l'action
    cible_type = Column(
        String(50),
        nullable=True,
        comment="Type de cible : ecole, utilisateur, abonnement, etc.",
    )
    cible_id = Column(Integer, nullable=True)
    cible_nom = Column(String(200), nullable=True)

    # Détails supplémentaires (JSON pour flexibilité)
    details = Column(JSON, default={}, comment="Détails additionnels de l'action")

    # Contexte technique
    ip_address = Column(String(45), nullable=True)  # IPv6 max 45 chars
    user_agent = Column(String(500), nullable=True)

    # Niveau de criticité
    criticite = Column(
        Enum(CriticiteAuditEnum),
        default=CriticiteAuditEnum.INFO,
        nullable=False,
        index=True,
    )

    # Relations
    acteur = relationship("Utilisateur", backref="actions_audit")

    def __repr__(self):
        return f"<AuditLog(id={self.id}, action={self.action.value}, acteur={self.acteur_email})>"


# =============================================================================
# MODÈLE - Broadcast (Annonces système)
# =============================================================================


class Broadcast(Base):
    """
    Modèle pour les annonces/notifications envoyées à toutes les écoles.

    Types de broadcast :
    - maintenance : Annonce de maintenance prévue
    - info : Information générale
    - urgent : Alerte urgente
    """

    __tablename__ = "broadcasts"

    id = Column(Integer, primary_key=True, index=True)
    uuid = Column(
        String(36),
        unique=True,
        default=lambda: f"bcast-{str(uuid_lib.uuid4())[:8]}",
        nullable=False,
    )

    # Contenu
    titre = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    type = Column(String(20), default="info", comment="maintenance, info, urgent")

    # Ciblage
    toutes_ecoles = Column(Boolean, default=True)
    provinces_cibles = Column(JSON, nullable=True)  # Liste des provinces
    ecoles_ids_cibles = Column(JSON, nullable=True)  # Liste des IDs

    # Canaux
    canaux = Column(JSON, default=["in_app"], comment="in_app, email, sms")

    # Affichage
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
    afficher_jusqua = Column(DateTime(timezone=True), nullable=True)
    est_actif = Column(Boolean, default=True)

    # Statistiques d'envoi
    nombre_ecoles_ciblees = Column(Integer, default=0)
    nombre_utilisateurs_cibles = Column(Integer, default=0)

    # Créateur
    cree_par_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)

    # Relations
    cree_par = relationship("Utilisateur", backref="broadcasts_crees")

    def __repr__(self):
        return f"<Broadcast(id={self.id}, titre='{self.titre[:30]}...')>"


# =============================================================================
# MODÈLE - Paramètres Système (Mode Maintenance)
# =============================================================================


class SystemSettings(Base):
    """
    Modèle pour les paramètres système globaux.

    Utilisé notamment pour :
    - Mode maintenance global
    - Configuration des rappels automatiques
    - Limites et seuils du système
    """

    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    cle = Column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="Clé unique du paramètre (ex: maintenance_active)",
    )
    valeur = Column(
        String(500),
        nullable=False,
        comment="Valeur du paramètre (JSON stringifié si complexe)",
    )
    description = Column(
        Text,
        nullable=True,
        comment="Description du paramètre pour documentation",
    )

    # Traçabilité
    modifie_par_id = Column(
        Integer,
        ForeignKey("utilisateurs.id"),
        nullable=True,
    )
    modifie_le = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relations
    modifie_par = relationship("Utilisateur", backref="parametres_modifies")

    def __repr__(self):
        return f"<SystemSettings(cle='{self.cle}', valeur='{self.valeur[:50]}')>"
