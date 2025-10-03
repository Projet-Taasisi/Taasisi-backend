"""
Schémas Pydantic pour les demandes d'approbation
"""
from typing import Dict, Optional, Any, List
from datetime import datetime
from pydantic import BaseModel, Field

class DetailsOperationBase(BaseModel):
    """Classe de base pour les détails d'opération"""
    pass

class DetailsPaiement(DetailsOperationBase):
    """Détails pour les opérations de paiement"""
    montant: float
    methode_paiement: str
    facture_id: int
    reference_transaction: Optional[str] = None
    notes: Optional[str] = None

class DetailsReduction(DetailsOperationBase):
    """Détails pour les opérations de réduction"""
    montant: float
    pourcentage: Optional[float] = None
    raison: str
    eleve_id: int
    categorie_frais_id: int
    periode: Optional[str] = None

class DetailsModificationFrais(DetailsOperationBase):
    """Détails pour les modifications de frais"""
    categorie_id: int
    ancien_montant: float
    nouveau_montant: float
    raison: str
    applicable_a_partir_de: Optional[datetime] = None

class DemandeApprobationBase(BaseModel):
    """Classe de base pour les demandes d'approbation"""
    type_operation: str = Field(..., description="Type d'opération nécessitant approbation")
    entite_type: str = Field(..., description="Type d'entité concernée")
    entite_id: Optional[int] = Field(None, description="ID de l'entité concernée")
    details: Dict[str, Any] = Field(..., description="Détails de l'opération en JSON")

class DemandeApprobationCreate(DemandeApprobationBase):
    """Schéma pour la création d'une demande d'approbation"""
    pass

class DemandeApprobationUpdate(BaseModel):
    """Schéma pour la mise à jour d'une demande d'approbation"""
    statut: Optional[str] = Field(None, description="Statut de la demande (approuvee, rejetee)")
    raison_rejet: Optional[str] = Field(None, description="Raison du rejet si applicable")

class DemandeApprobation(DemandeApprobationBase):
    """Schéma pour une demande d'approbation complète"""
    id: int
    demandeur_id: int
    approbateur_role: str
    approbateur_id: Optional[int] = None
    
    date_demande: datetime
    date_traitement: Optional[datetime] = None
    
    statut: str
    raison_rejet: Optional[str] = None
    
    tenant_id: str
    date_creation: datetime
    date_modification: datetime
    
    class Config:
        orm_mode = True

class JournalApprobationCreate(BaseModel):
    """Schéma pour la création d'une entrée dans le journal des approbations"""
    demande_id: int
    action: str
    details: Optional[Dict[str, Any]] = None

class JournalApprobation(JournalApprobationCreate):
    """Schéma pour une entrée complète du journal des approbations"""
    id: int
    utilisateur_id: int
    date_action: datetime
    tenant_id: str
    
    class Config:
        orm_mode = True

class StatistiquesApprobations(BaseModel):
    """Statistiques sur les demandes d'approbation"""
    total: int
    en_attente: int
    approuvees: int
    rejetees: int
    
    par_type_operation: Dict[str, int]
    temps_moyen_traitement_heures: Optional[float] = None
    
class PageDemandesApprobation(BaseModel):
    """Page de résultats pour les demandes d'approbation"""
    items: List[DemandeApprobation]
    total: int
    page: int
    taille_page: int
    pages_totales: int
