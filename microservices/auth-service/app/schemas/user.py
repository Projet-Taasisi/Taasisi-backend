"""
Schémas Pydantic pour la gestion des utilisateurs.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class StatutUtilisateur(str, Enum):
    """Statuts possibles pour les comptes utilisateurs."""

    ACTIF = "actif"
    INACTIF = "inactif"
    SUSPENDU = "suspendu"
    EN_ATTENTE = "en_attente"
    SUPPRIME = "supprime"


class Role(str, Enum):
    """Énumération des rôles basée sur le système scolaire congolais."""

    SUPER_ADMINISTRATEUR = "super_administrateur"
    ADMINISTRATEUR = "admin"
    PREFET = "prefet"
    DIRECTEUR_ETUDES = "directeur_etudes"
    DIRECTEUR_DISCIPLINE = "directeur_discipline"
    SECRETAIRE = "secretaire"
    COMPTABLE = "comptable"
    ENSEIGNANT = "enseignant"
    PARENT = "parent"
    ELEVE = "eleve"


# Schémas pour les Rôles
class RoleBase(BaseModel):
    nom: Role
    description: Optional[str] = None


class RoleSchema(RoleBase):
    id: int

    class Config:
        from_attributes = True


# Schémas pour l'association Utilisateur-Ecole
class UtilisateurEcoleSchema(BaseModel):
    ecole_id: int
    role: RoleSchema

    class Config:
        from_attributes = True


class UtilisateurBase(BaseModel):
    """Schéma de base flexible pour tous les types d'utilisateurs."""

    email: Optional[EmailStr] = None
    nom_utilisateur: Optional[str] = None
    prenom: Optional[str] = None
    nom: Optional[str] = None
    nom_complet: Optional[str] = None
    numero_telephone: Optional[str] = None


class UtilisateurCreationMotDePasse(UtilisateurBase):
    """Schéma pour créer un utilisateur avec un mot de passe (ex: Admin, Staff)."""

    email: EmailStr
    nom_utilisateur: str
    mot_de_passe: str = Field(..., min_length=8)


class UtilisateurCreationTelephone(UtilisateurBase):
    """Schéma pour créer un utilisateur avec un numéro de téléphone (ex: Parent, Enseignant)."""

    numero_telephone: str
    prenom: str
    nom: str


class UtilisateurMiseAJour(BaseModel):
    """Schéma pour la mise à jour d'un utilisateur."""

    email: Optional[EmailStr] = None
    nom_utilisateur: Optional[str] = None
    prenom: Optional[str] = None
    nom: Optional[str] = None
    numero_telephone: Optional[str] = None
    statut: Optional[StatutUtilisateur] = None
    est_actif: Optional[bool] = None
    roles: Optional[List[Role]] = None


class UtilisateurEnDBBase(UtilisateurBase):
    """Schéma de base pour les données utilisateur telles que stockées en base de données."""

    id: int
    uuid: str
    statut: StatutUtilisateur
    est_actif: bool
    est_supprime: bool
    cree_le: datetime
    mis_a_jour_le: Optional[datetime] = None
    derniere_connexion_le: Optional[datetime] = None
    roles: List[RoleSchema] = []
    ecoles: List[UtilisateurEcoleSchema] = []
    tenant_id: Optional[str] = None

    class Config:
        from_attributes = True


class SchemaUtilisateur(UtilisateurEnDBBase):
    """Schéma complet pour la réponse API utilisateur, héritant de tous les champs de la BDD."""

    pass


class UtilisateurPublic(BaseModel):
    """Données utilisateur publiques, sûres pour les réponses API."""

    uuid: str
    nom_utilisateur: Optional[str] = None
    prenom: Optional[str] = None
    nom: Optional[str] = None
    nom_complet: Optional[str] = None
    roles: List[Role]

    class Config:
        from_attributes = True


class AssignationRoleEcole(BaseModel):
    """Schéma pour le rôle lors de l'assignation d'un utilisateur à une école."""

    role: Role


class AssignationUtilisateurEcole(BaseModel):
    """Schéma pour assigner un utilisateur à une école."""

    utilisateur_id: int
    ecole_id: int
    role: Role


class MiseAJourRoleUtilisateur(BaseModel):
    """Schéma pour la mise à jour des rôles d'un utilisateur."""

    roles: List[Role]
