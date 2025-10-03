import enum


class TypeEvaluation(str, enum.Enum):
    """Énumération des types d'évaluation."""

    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"


class RoleEnum(str, enum.Enum):
    """Énumération des rôles utilisateurs."""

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
