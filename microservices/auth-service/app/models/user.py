"""
Modèles SQLAlchemy pour l'authentification et la gestion des utilisateurs.

Ce fichier définit les modèles de données pour les utilisateurs, les rôles,
les permissions et les jetons d'actualisation.
"""

import enum
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

Base = declarative_base()


# Énumération pour les rôles utilisateurs
class RoleEnum(enum.Enum):
    """Énumération des rôles utilisateurs."""

    SUPER_ADMINISTRATEUR = "super_administrateur"
    ADMINISTRATEUR = "admin"  # Maintenu pour la compatibilité
    PREFET = "prefet"
    DIRECTEUR_ETUDES = "directeur_etudes"
    DIRECTEUR_DISCIPLINE = "directeur_discipline"
    SECRETAIRE = "secretaire"
    COMPTABLE = "comptable"
    TITULAIRE = "titulaire"
    ENSEIGNANT = "enseignant"
    PARENT = "parent"
    ELEVE = "eleve"


# Énumération pour le statut de l'utilisateur
class StatutUtilisateurEnum(enum.Enum):
    """Énumération des statuts possibles pour un utilisateur."""

    EN_ATTENTE = "en_attente"
    ACTIF = "actif"
    INACTIF = "inactif"
    SUSPENDU = "suspendu"
    SUPPRIME = "supprime"


# Table d'association pour les rôles des utilisateurs
association_utilisateur_role = Table(
    "association_utilisateur_role",
    Base.metadata,
    Column("utilisateur_id", Integer, ForeignKey("utilisateurs.id")),
    Column("role_id", Integer, ForeignKey("roles.id")),
)


# Table d'association pour les permissions des rôles
association_role_permission = Table(
    "association_role_permission",
    Base.metadata,
    Column("role_id", Integer, ForeignKey("roles.id")),
    Column("permission_id", Integer, ForeignKey("permissions.id")),
)


# Modèle Utilisateur
class Utilisateur(Base):
    """Modèle de données pour un utilisateur, supportant l'authentification hybride."""

    __tablename__ = "utilisateurs"

    id = Column(Integer, primary_key=True, index=True)
    uuid = Column(
        String(36),
        unique=True,
        default=lambda: str(uuid.uuid4()),
        nullable=False,
    )

    # Champs pour l'authentification par mot de passe (Admins)
    nom_utilisateur = Column(String(100), unique=True, index=True, nullable=True)
    mot_de_passe_hash = Column(String(255), nullable=True)
    email = Column(String(255), unique=True, index=True, nullable=True)

    # Champ pour l'authentification sans mot de passe (Parents, Enseignants)
    numero_telephone = Column(String(20), unique=True, nullable=True, index=True)

    # Informations personnelles
    prenom = Column(String(100))
    nom = Column(String(100))
    nom_complet = Column(String(201), index=True)

    # Statut et métadonnées
    statut = Column(
        Enum(StatutUtilisateurEnum),
        default=StatutUtilisateurEnum.EN_ATTENTE,
        nullable=False,
    )
    est_actif = Column(Boolean, default=True)
    est_superutilisateur = Column(Boolean, default=False)
    est_supprime = Column(Boolean, default=False, index=True)

    cree_le = Column(DateTime(timezone=True), server_default=func.now())
    mis_a_jour_le = Column(DateTime(timezone=True), onupdate=func.now())
    derniere_connexion_le = Column(DateTime(timezone=True), nullable=True)

    tenant_id = Column(String(255), index=True)

    # Relations
    roles = relationship(
        "Role",
        secondary=association_utilisateur_role,
        back_populates="utilisateurs",
    )
    jetons_actualisation = relationship(
        "JetonActualisation", back_populates="utilisateur"
    )
    ecoles = relationship(
        "UtilisateurEcole",
        back_populates="utilisateur",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "(numero_telephone IS NOT NULL) OR "
            "(nom_utilisateur IS NOT NULL AND "
            "mot_de_passe_hash IS NOT NULL)",
            name="chk_utilisateur_methode_auth",
        ),
    )


# Modèle Rôle
class Role(Base):
    """Modèle de données pour un rôle."""

    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(Enum(RoleEnum), unique=True, nullable=False)
    description = Column(String(255))

    utilisateurs = relationship(
        "Utilisateur", secondary=association_utilisateur_role, back_populates="roles"
    )
    permissions = relationship(
        "Permission",
        secondary=association_role_permission,
        back_populates="roles",
    )


# Modèle Permission
class Permission(Base):
    """Modèle de données pour une permission."""

    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String(100), unique=True, nullable=False)
    description = Column(String(255))

    roles = relationship(
        "Role",
        secondary=association_role_permission,
        back_populates="permissions",
    )


# Modèle d'association pour les utilisateurs et les écoles
class UtilisateurEcole(Base):
    """Modèle d'association entre un utilisateur et une école."""

    __tablename__ = "association_utilisateur_ecole"

    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), primary_key=True)
    ecole_id = Column(Integer, primary_key=True)  # Ce champ sera lié à school-service
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)

    cree_le = Column(DateTime(timezone=True), server_default=func.now())

    utilisateur = relationship("Utilisateur", back_populates="ecoles")
    role = relationship("Role")


# Modèle Jeton d'Actualisation
class JetonActualisation(Base):
    """Modèle de données pour un jeton d'actualisation."""

    __tablename__ = "jetons_actualisation"

    id = Column(Integer, primary_key=True, index=True)
    jeton = Column(String(512), unique=True, index=True, nullable=False)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    cree_le = Column(DateTime(timezone=True), server_default=func.now())
    expire_le = Column(DateTime(timezone=True), nullable=False)
    est_revoque = Column(Boolean, default=False, nullable=False)
    revoque_le = Column(DateTime(timezone=True), nullable=True)

    utilisateur = relationship("Utilisateur", back_populates="jetons_actualisation")
