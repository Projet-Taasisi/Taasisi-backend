"""
Modèles SQLAlchemy pour le service de comptabilité
"""
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Date, Enum, Table
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

Base = declarative_base()

class StatutPaiement(str, enum.Enum):
    """Énumération des statuts possibles pour un paiement"""
    EN_ATTENTE = "en_attente"
    PARTIEL = "partiel"
    COMPLETE = "complete"
    ANNULE = "annule"
    REMBOURSE = "rembourse"


class MethodePaiement(str, enum.Enum):
    """Énumération des méthodes de paiement disponibles"""
    ESPECES = "especes"
    VIREMENT_BANCAIRE = "virement_bancaire"
    MOBILE_MONEY = "mobile_money"
    CHEQUE = "cheque"
    AUTRE = "autre"


class TypeFrais(str, enum.Enum):
    """Énumération des types de frais scolaires"""
    FRAIS_SCOLARITE = "frais_scolarite"
    FRAIS_INSCRIPTION = "frais_inscription"
    FRAIS_EXAMEN = "frais_examen"
    FRAIS_TRANSPORT = "frais_transport"
    FRAIS_UNIFORME = "frais_uniforme"
    FRAIS_MATERIELS = "frais_materiels"
    FRAIS_ACTIVITES = "frais_activites"
    AUTRE = "autre"


class PeriodePaiement(str, enum.Enum):
    """Énumération des périodes de paiement"""
    ANNUEL = "annuel"
    SEMESTRE = "semestre"
    TRIMESTRE = "trimestre"
    MENSUEL = "mensuel"
    UNIQUE = "unique"


class CategorieFrais(Base):
    """Modèle pour les catégories de frais scolaires"""
    __tablename__ = "categories_frais"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    type_frais = Column(Enum(TypeFrais), nullable=False)
    est_obligatoire = Column(Boolean, default=True)
    est_actif = Column(Boolean, default=True)
    
    # Relation avec la configuration des frais
    configurations = relationship("ConfigurationFrais", back_populates="categorie")
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class ConfigurationFrais(Base):
    """Modèle pour la configuration des frais par année scolaire et classe"""
    __tablename__ = "configurations_frais"
    
    id = Column(Integer, primary_key=True, index=True)
    categorie_id = Column(Integer, ForeignKey("categories_frais.id"), nullable=False)
    annee_scolaire = Column(String(9), nullable=False)  # Format: "2023-2024"
    classe_id = Column(Integer, nullable=False)
    option_id = Column(Integer, nullable=True)  # Null pour les classes sans options
    
    montant = Column(Float, nullable=False)
    devise = Column(String(3), default="CDF")  # Franc Congolais par défaut
    
    periode_paiement = Column(Enum(PeriodePaiement), nullable=False)
    date_limite = Column(Date, nullable=True)
    penalite_retard_pourcentage = Column(Float, default=0)
    
    est_actif = Column(Boolean, default=True)
    
    # Relations
    categorie = relationship("CategorieFrais", back_populates="configurations")
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class FactureEleve(Base):
    """Modèle pour les factures émises aux élèves"""
    __tablename__ = "factures_eleves"
    
    id = Column(Integer, primary_key=True, index=True)
    numero_facture = Column(String(20), nullable=False, unique=True)
    eleve_id = Column(Integer, nullable=False)
    annee_scolaire = Column(String(9), nullable=False)
    classe_id = Column(Integer, nullable=False)
    
    date_emission = Column(Date, nullable=False, default=datetime.utcnow)
    date_echeance = Column(Date, nullable=False)
    
    montant_total = Column(Float, nullable=False)
    montant_paye = Column(Float, default=0.0)
    montant_restant = Column(Float, nullable=False)
    
    statut = Column(Enum(StatutPaiement), default=StatutPaiement.EN_ATTENTE)
    
    # Données du payeur (généralement le parent/tuteur)
    payeur_nom = Column(String(100), nullable=False)
    payeur_email = Column(String(100), nullable=True)
    payeur_telephone = Column(String(20), nullable=True)
    
    # Commentaires et instructions
    instructions = Column(Text, nullable=True)
    commentaires_internes = Column(Text, nullable=True)
    
    # Relations
    lignes_facture = relationship("LigneFacture", back_populates="facture")
    paiements = relationship("Paiement", back_populates="facture")
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class LigneFacture(Base):
    """Modèle pour les lignes de facture détaillant les frais"""
    __tablename__ = "lignes_facture"
    
    id = Column(Integer, primary_key=True, index=True)
    facture_id = Column(Integer, ForeignKey("factures_eleves.id"), nullable=False)
    configuration_frais_id = Column(Integer, ForeignKey("configurations_frais.id"), nullable=False)
    
    description = Column(String(200), nullable=False)
    montant = Column(Float, nullable=False)
    quantite = Column(Integer, default=1)
    montant_total = Column(Float, nullable=False)
    
    # Remises et ajustements
    remise_pourcentage = Column(Float, default=0.0)
    montant_remise = Column(Float, default=0.0)
    
    # Relations
    facture = relationship("FactureEleve", back_populates="lignes_facture")
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class Paiement(Base):
    """Modèle pour les paiements effectués par les élèves/parents"""
    __tablename__ = "paiements"
    
    id = Column(Integer, primary_key=True, index=True)
    facture_id = Column(Integer, ForeignKey("factures_eleves.id"), nullable=False)
    
    montant = Column(Float, nullable=False)
    methode_paiement = Column(Enum(MethodePaiement), nullable=False)
    
    date_paiement = Column(Date, nullable=False)
    reference_transaction = Column(String(100), nullable=True)
    
    # Informations supplémentaires
    details_paiement = Column(Text, nullable=True)
    recu_par = Column(Integer, nullable=False)  # ID de l'utilisateur ayant reçu le paiement
    
    # Relations
    facture = relationship("FactureEleve", back_populates="paiements")
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class RappelPaiement(Base):
    """Modèle pour les rappels de paiement envoyés aux parents"""
    __tablename__ = "rappels_paiement"
    
    id = Column(Integer, primary_key=True, index=True)
    facture_id = Column(Integer, ForeignKey("factures_eleves.id"), nullable=False)
    
    date_envoi = Column(DateTime, nullable=False, default=datetime.utcnow)
    type_rappel = Column(String(50), nullable=False)  # premier_rappel, deuxieme_rappel, dernier_avis
    
    message = Column(Text, nullable=False)
    
    # Informations sur la réception
    est_envoye = Column(Boolean, default=False)
    date_lecture = Column(DateTime, nullable=True)
    
    # Traçabilité
    envoyeur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class ParametrageComptabilite(Base):
    """Modèle pour les paramètres de comptabilité"""
    __tablename__ = "parametrage_comptabilite"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Paramètres de facturation
    prefixe_facture = Column(String(10), default="FAC-")
    prochain_numero_facture = Column(Integer, default=1)
    
    # Paramètres par défaut
    devise_par_defaut = Column(String(3), default="CDF")
    delai_paiement_jours = Column(Integer, default=30)
    
    # Rappels automatiques
    activer_rappels_automatiques = Column(Boolean, default=True)
    delai_premier_rappel_jours = Column(Integer, default=7)
    delai_second_rappel_jours = Column(Integer, default=14)
    delai_dernier_avis_jours = Column(Integer, default=21)
    
    # Pénalités
    penalite_retard_defaut = Column(Float, default=5.0)  # pourcentage
    
    # Règles d'accès aux notes
    bloquer_notes_si_non_paye = Column(Boolean, default=True)
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True, unique=True)


class AnneeComptable(Base):
    """Modèle pour la gestion des années comptables"""
    __tablename__ = "annees_comptables"
    
    id = Column(Integer, primary_key=True, index=True)
    annee_scolaire = Column(String(9), nullable=False)  # Format: "2023-2024"
    
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)
    
    est_active = Column(Boolean, default=True)
    est_cloturee = Column(Boolean, default=False)
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class ReductionFrais(Base):
    """Modèle pour les réductions de frais (bourses, réductions spéciales)"""
    __tablename__ = "reductions_frais"
    
    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    
    type_reduction = Column(String(50), nullable=False)  # bourse, reduction_famille, reduction_merite
    
    pourcentage_reduction = Column(Float, nullable=False)
    montant_fixe = Column(Float, nullable=True)
    
    est_active = Column(Boolean, default=True)
    
    # Validité
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=True)
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class ReductionEleve(Base):
    """Modèle pour l'association des réductions aux élèves"""
    __tablename__ = "reductions_eleves"
    
    id = Column(Integer, primary_key=True, index=True)
    reduction_id = Column(Integer, ForeignKey("reductions_frais.id"), nullable=False)
    eleve_id = Column(Integer, nullable=False)
    
    raison = Column(Text, nullable=True)
    
    # Validité spécifique à l'élève (peut être différente de la réduction générale)
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=True)
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class JournalFinancier(Base):
    """Modèle pour le journal financier (audit trail)"""
    __tablename__ = "journal_financier"
    
    id = Column(Integer, primary_key=True, index=True)
    
    date_operation = Column(DateTime, nullable=False, default=datetime.utcnow)
    type_operation = Column(String(50), nullable=False)  # paiement, annulation, remboursement, etc.
    
    montant = Column(Float, nullable=False)
    description = Column(Text, nullable=False)
    
    entite_type = Column(String(50), nullable=False)  # facture, paiement, reduction
    entite_id = Column(Integer, nullable=False)
    
    # Utilisateur ayant effectué l'opération
    utilisateur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)


class BudgetEcole(Base):
    """Modèle pour la gestion du budget de l'école"""
    __tablename__ = "budgets_ecole"
    
    id = Column(Integer, primary_key=True, index=True)
    annee_scolaire = Column(String(9), nullable=False)
    
    categorie = Column(String(100), nullable=False)
    sous_categorie = Column(String(100), nullable=True)
    
    montant_alloue = Column(Float, nullable=False)
    montant_utilise = Column(Float, default=0.0)
    
    description = Column(Text, nullable=True)
    
    # Traçabilité
    date_creation = Column(DateTime, default=datetime.utcnow)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(Integer, nullable=False)
    
    # Multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)
