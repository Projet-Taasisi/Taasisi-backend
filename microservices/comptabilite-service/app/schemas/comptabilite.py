"""
Schémas Pydantic pour le service de comptabilité
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, date
from enum import Enum


class StatutPaiement(str, Enum):
    """Énumération des statuts possibles pour un paiement"""
    EN_ATTENTE = "en_attente"
    PARTIEL = "partiel"
    COMPLETE = "complete"
    ANNULE = "annule"
    REMBOURSE = "rembourse"


class MethodePaiement(str, Enum):
    """Énumération des méthodes de paiement disponibles"""
    ESPECES = "especes"
    VIREMENT_BANCAIRE = "virement_bancaire"
    MOBILE_MONEY = "mobile_money"
    CHEQUE = "cheque"
    AUTRE = "autre"


class TypeFrais(str, Enum):
    """Énumération des types de frais scolaires"""
    FRAIS_SCOLARITE = "frais_scolarite"
    FRAIS_INSCRIPTION = "frais_inscription"
    FRAIS_EXAMEN = "frais_examen"
    FRAIS_TRANSPORT = "frais_transport"
    FRAIS_UNIFORME = "frais_uniforme"
    FRAIS_MATERIELS = "frais_materiels"
    FRAIS_ACTIVITES = "frais_activites"
    AUTRE = "autre"


class PeriodePaiement(str, Enum):
    """Énumération des périodes de paiement"""
    ANNUEL = "annuel"
    SEMESTRE = "semestre"
    TRIMESTRE = "trimestre"
    MENSUEL = "mensuel"
    UNIQUE = "unique"


# Schémas de base
class CategorieFraisBase(BaseModel):
    """Schéma de base pour les catégories de frais"""
    nom: str
    description: Optional[str] = None
    type_frais: TypeFrais
    est_obligatoire: bool = True
    est_actif: bool = True


class CategorieFraisCreate(CategorieFraisBase):
    """Schéma pour la création d'une catégorie de frais"""
    pass


class CategorieFraisUpdate(BaseModel):
    """Schéma pour la mise à jour d'une catégorie de frais"""
    nom: Optional[str] = None
    description: Optional[str] = None
    type_frais: Optional[TypeFrais] = None
    est_obligatoire: Optional[bool] = None
    est_actif: Optional[bool] = None


class CategorieFrais(CategorieFraisBase):
    """Schéma pour la représentation d'une catégorie de frais"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class ConfigurationFraisBase(BaseModel):
    """Schéma de base pour la configuration des frais"""
    categorie_id: int
    annee_scolaire: str
    classe_id: int
    option_id: Optional[int] = None
    montant: float
    devise: str = "CDF"
    periode_paiement: PeriodePaiement
    date_limite: Optional[date] = None
    penalite_retard_pourcentage: float = 0
    est_actif: bool = True


class ConfigurationFraisCreate(ConfigurationFraisBase):
    """Schéma pour la création d'une configuration de frais"""
    pass


class ConfigurationFraisUpdate(BaseModel):
    """Schéma pour la mise à jour d'une configuration de frais"""
    categorie_id: Optional[int] = None
    annee_scolaire: Optional[str] = None
    classe_id: Optional[int] = None
    option_id: Optional[int] = None
    montant: Optional[float] = None
    devise: Optional[str] = None
    periode_paiement: Optional[PeriodePaiement] = None
    date_limite: Optional[date] = None
    penalite_retard_pourcentage: Optional[float] = None
    est_actif: Optional[bool] = None


class ConfigurationFrais(ConfigurationFraisBase):
    """Schéma pour la représentation d'une configuration de frais"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class LigneFactureBase(BaseModel):
    """Schéma de base pour une ligne de facture"""
    configuration_frais_id: int
    description: str
    montant: float
    quantite: int = 1
    montant_total: float
    remise_pourcentage: float = 0.0
    montant_remise: float = 0.0


class LigneFactureCreate(LigneFactureBase):
    """Schéma pour la création d'une ligne de facture"""
    pass


class LigneFacture(LigneFactureBase):
    """Schéma pour la représentation d'une ligne de facture"""
    id: int
    facture_id: int
    date_creation: datetime
    date_modification: datetime

    class Config:
        orm_mode = True


class FactureEleveBase(BaseModel):
    """Schéma de base pour une facture élève"""
    eleve_id: int
    annee_scolaire: str
    classe_id: int
    date_emission: date
    date_echeance: date
    montant_total: float
    montant_paye: float = 0.0
    montant_restant: float
    statut: StatutPaiement = StatutPaiement.EN_ATTENTE
    payeur_nom: str
    payeur_email: Optional[str] = None
    payeur_telephone: Optional[str] = None
    instructions: Optional[str] = None
    commentaires_internes: Optional[str] = None


class FactureEleveCreate(FactureEleveBase):
    """Schéma pour la création d'une facture élève"""
    lignes_facture: List[LigneFactureCreate]


class FactureEleveUpdate(BaseModel):
    """Schéma pour la mise à jour d'une facture élève"""
    date_echeance: Optional[date] = None
    statut: Optional[StatutPaiement] = None
    payeur_nom: Optional[str] = None
    payeur_email: Optional[str] = None
    payeur_telephone: Optional[str] = None
    instructions: Optional[str] = None
    commentaires_internes: Optional[str] = None


class FactureEleve(FactureEleveBase):
    """Schéma pour la représentation d'une facture élève"""
    id: int
    numero_facture: str
    lignes_facture: List[LigneFacture]
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class FactureEleveList(BaseModel):
    """Schéma pour la liste des factures élèves"""
    id: int
    numero_facture: str
    eleve_id: int
    annee_scolaire: str
    date_emission: date
    date_echeance: date
    montant_total: float
    montant_paye: float
    montant_restant: float
    statut: StatutPaiement
    date_creation: datetime

    class Config:
        orm_mode = True


class PaiementBase(BaseModel):
    """Schéma de base pour un paiement"""
    facture_id: int
    montant: float
    methode_paiement: MethodePaiement
    date_paiement: date
    reference_transaction: Optional[str] = None
    details_paiement: Optional[str] = None
    recu_par: int


class PaiementCreate(PaiementBase):
    """Schéma pour la création d'un paiement"""
    pass


class PaiementUpdate(BaseModel):
    """Schéma pour la mise à jour d'un paiement"""
    montant: Optional[float] = None
    methode_paiement: Optional[MethodePaiement] = None
    date_paiement: Optional[date] = None
    reference_transaction: Optional[str] = None
    details_paiement: Optional[str] = None


class Paiement(PaiementBase):
    """Schéma pour la représentation d'un paiement"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class RappelPaiementBase(BaseModel):
    """Schéma de base pour un rappel de paiement"""
    facture_id: int
    type_rappel: str
    message: str
    est_envoye: bool = False
    date_lecture: Optional[datetime] = None


class RappelPaiementCreate(RappelPaiementBase):
    """Schéma pour la création d'un rappel de paiement"""
    pass


class RappelPaiement(RappelPaiementBase):
    """Schéma pour la représentation d'un rappel de paiement"""
    id: int
    date_envoi: datetime
    envoyeur_id: int

    class Config:
        orm_mode = True


class ParametrageComptabiliteBase(BaseModel):
    """Schéma de base pour les paramètres de comptabilité"""
    prefixe_facture: str = "FAC-"
    prochain_numero_facture: int = 1
    devise_par_defaut: str = "CDF"
    delai_paiement_jours: int = 30
    activer_rappels_automatiques: bool = True
    delai_premier_rappel_jours: int = 7
    delai_second_rappel_jours: int = 14
    delai_dernier_avis_jours: int = 21
    penalite_retard_defaut: float = 5.0
    bloquer_notes_si_non_paye: bool = True


class ParametrageComptabiliteCreate(ParametrageComptabiliteBase):
    """Schéma pour la création des paramètres de comptabilité"""
    pass


class ParametrageComptabiliteUpdate(BaseModel):
    """Schéma pour la mise à jour des paramètres de comptabilité"""
    prefixe_facture: Optional[str] = None
    prochain_numero_facture: Optional[int] = None
    devise_par_defaut: Optional[str] = None
    delai_paiement_jours: Optional[int] = None
    activer_rappels_automatiques: Optional[bool] = None
    delai_premier_rappel_jours: Optional[int] = None
    delai_second_rappel_jours: Optional[int] = None
    delai_dernier_avis_jours: Optional[int] = None
    penalite_retard_defaut: Optional[float] = None
    bloquer_notes_si_non_paye: Optional[bool] = None


class ParametrageComptabilite(ParametrageComptabiliteBase):
    """Schéma pour la représentation des paramètres de comptabilité"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class AnneeComptableBase(BaseModel):
    """Schéma de base pour une année comptable"""
    annee_scolaire: str
    date_debut: date
    date_fin: date
    est_active: bool = True
    est_cloturee: bool = False


class AnneeComptableCreate(AnneeComptableBase):
    """Schéma pour la création d'une année comptable"""
    pass


class AnneeComptableUpdate(BaseModel):
    """Schéma pour la mise à jour d'une année comptable"""
    est_active: Optional[bool] = None
    est_cloturee: Optional[bool] = None
    date_fin: Optional[date] = None


class AnneeComptable(AnneeComptableBase):
    """Schéma pour la représentation d'une année comptable"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class ReductionFraisBase(BaseModel):
    """Schéma de base pour une réduction de frais"""
    nom: str
    description: Optional[str] = None
    type_reduction: str
    pourcentage_reduction: float
    montant_fixe: Optional[float] = None
    est_active: bool = True
    date_debut: date
    date_fin: Optional[date] = None


class ReductionFraisCreate(ReductionFraisBase):
    """Schéma pour la création d'une réduction de frais"""
    pass


class ReductionFraisUpdate(BaseModel):
    """Schéma pour la mise à jour d'une réduction de frais"""
    nom: Optional[str] = None
    description: Optional[str] = None
    type_reduction: Optional[str] = None
    pourcentage_reduction: Optional[float] = None
    montant_fixe: Optional[float] = None
    est_active: Optional[bool] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None


class ReductionFrais(ReductionFraisBase):
    """Schéma pour la représentation d'une réduction de frais"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class ReductionEleveBase(BaseModel):
    """Schéma de base pour l'association d'une réduction à un élève"""
    reduction_id: int
    eleve_id: int
    raison: Optional[str] = None
    date_debut: date
    date_fin: Optional[date] = None


class ReductionEleveCreate(ReductionEleveBase):
    """Schéma pour la création d'une association réduction-élève"""
    pass


class ReductionEleveUpdate(BaseModel):
    """Schéma pour la mise à jour d'une association réduction-élève"""
    raison: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None


class ReductionEleve(ReductionEleveBase):
    """Schéma pour la représentation d'une association réduction-élève"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


class JournalFinancier(BaseModel):
    """Schéma pour la représentation d'une entrée du journal financier"""
    id: int
    date_operation: datetime
    type_operation: str
    montant: float
    description: str
    entite_type: str
    entite_id: int
    utilisateur_id: int

    class Config:
        orm_mode = True


class BudgetEcoleBase(BaseModel):
    """Schéma de base pour un budget d'école"""
    annee_scolaire: str
    categorie: str
    sous_categorie: Optional[str] = None
    montant_alloue: float
    montant_utilise: float = 0.0
    description: Optional[str] = None


class BudgetEcoleCreate(BudgetEcoleBase):
    """Schéma pour la création d'un budget d'école"""
    pass


class BudgetEcoleUpdate(BaseModel):
    """Schéma pour la mise à jour d'un budget d'école"""
    categorie: Optional[str] = None
    sous_categorie: Optional[str] = None
    montant_alloue: Optional[float] = None
    montant_utilise: Optional[float] = None
    description: Optional[str] = None


class BudgetEcole(BudgetEcoleBase):
    """Schéma pour la représentation d'un budget d'école"""
    id: int
    date_creation: datetime
    date_modification: datetime
    createur_id: int

    class Config:
        orm_mode = True


# Schémas pour les statistiques et les rapports
class StatistiquesFinancieres(BaseModel):
    """Schéma pour les statistiques financières"""
    montant_total_facture: float
    montant_total_paye: float
    montant_total_restant: float
    taux_recouvrement: float
    nombre_factures: int
    nombre_factures_payees: int
    nombre_factures_partielles: int
    nombre_factures_impayees: int


class RapportFinancier(BaseModel):
    """Schéma pour un rapport financier"""
    periode_debut: date
    periode_fin: date
    statistiques: StatistiquesFinancieres
    detail_par_classe: Dict[str, StatistiquesFinancieres]
    detail_par_categorie: Dict[str, float]


class PeriodeDateRange(BaseModel):
    """Schéma pour la sélection d'une période de dates"""
    date_debut: date
    date_fin: date


class StatistiquesFacturation(BaseModel):
    """Schéma pour les statistiques de facturation"""
    montant_total_facture: float
    montant_total_paye: float
    montant_total_restant: float
    taux_recouvrement: float
    nombre_factures: int
    nombre_factures_payees: int
    nombre_factures_partielles: int
    nombre_factures_impayees: int
    repartition_par_classe: Optional[Dict[str, float]] = None
    repartition_par_categorie: Optional[Dict[str, float]] = None
