"""Schu00e9mas pour les rapports et statistiques"""

from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from enum import Enum

from app.models.reports import ReportStatus, ReportType, PeriodeType


class ReportBase(BaseModel):
    """Schu00e9ma de base pour les rapports"""
    title: str
    description: Optional[str] = None
    report_type: ReportType
    ecole_id: int
    annee_scolaire_id: Optional[int] = None
    periode_id: Optional[int] = None
    periode_type: Optional[PeriodeType] = None
    classe_id: Optional[int] = None
    eleve_id: Optional[int] = None
    enseignant_id: Optional[int] = None
    cours_id: Optional[int] = None
    parameters: Optional[Dict[str, Any]] = None


class ReportCreate(ReportBase):
    """Schu00e9ma pour la cru00e9ation d'un rapport"""
    pass


class ReportUpdate(BaseModel):
    """Schu00e9ma pour la mise u00e0 jour d'un rapport"""
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ReportStatus] = None
    parameters: Optional[Dict[str, Any]] = None
    result_summary: Optional[Dict[str, Any]] = None
    chart_data: Optional[Dict[str, Any]] = None


class ReportFileBase(BaseModel):
    """Schu00e9ma de base pour les fichiers de rapport"""
    file_name: str
    file_type: str
    file_size: Optional[int] = None


class ReportFileCreate(ReportFileBase):
    """Schu00e9ma pour la cru00e9ation d'un fichier de rapport"""
    report_id: int
    file_path: str


class ReportFileResponse(ReportFileBase):
    """Schu00e9ma pour la ru00e9ponse d'un fichier de rapport"""
    id: int
    report_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ReportResponse(ReportBase):
    """Schu00e9ma pour la ru00e9ponse d'un rapport"""
    id: int
    status: ReportStatus
    created_by: int
    created_at: datetime
    updated_at: datetime
    generated_at: Optional[datetime] = None
    scheduled: bool
    result_summary: Optional[Dict[str, Any]] = None
    chart_data: Optional[Dict[str, Any]] = None
    files: List[ReportFileResponse] = []

    class Config:
        from_attributes = True


class ScheduledReportBase(BaseModel):
    """Schu00e9ma de base pour les rapports planifiu00e9s"""
    frequency: str = Field(..., description="Fru00e9quence du rapport (daily, weekly, monthly)")
    day_of_week: Optional[int] = Field(None, description="Jour de la semaine (0-6, lundi-dimanche)")
    day_of_month: Optional[int] = Field(None, description="Jour du mois (1-31)")
    hour: int = Field(..., description="Heure de gu00e9nu00e9ration (0-23)")
    minute: int = Field(..., description="Minute de gu00e9nu00e9ration (0-59)")
    active: bool = True

    @validator('day_of_week')
    def validate_day_of_week(cls, v, values):
        if values.get('frequency') == 'weekly' and (v is None or not 0 <= v <= 6):
            raise ValueError('day_of_week must be between 0 and 6 for weekly frequency')
        return v

    @validator('day_of_month')
    def validate_day_of_month(cls, v, values):
        if values.get('frequency') == 'monthly' and (v is None or not 1 <= v <= 31):
            raise ValueError('day_of_month must be between 1 and 31 for monthly frequency')
        return v

    @validator('hour')
    def validate_hour(cls, v):
        if not 0 <= v <= 23:
            raise ValueError('hour must be between 0 and 23')
        return v

    @validator('minute')
    def validate_minute(cls, v):
        if not 0 <= v <= 59:
            raise ValueError('minute must be between 0 and 59')
        return v


class ScheduledReportCreate(ScheduledReportBase):
    """Schu00e9ma pour la cru00e9ation d'un rapport planifiu00e9"""
    report_id: int


class ScheduledReportUpdate(BaseModel):
    """Schu00e9ma pour la mise u00e0 jour d'un rapport planifiu00e9"""
    frequency: Optional[str] = None
    day_of_week: Optional[int] = None
    day_of_month: Optional[int] = None
    hour: Optional[int] = None
    minute: Optional[int] = None
    active: Optional[bool] = None


class ScheduledReportResponse(ScheduledReportBase):
    """Schu00e9ma pour la ru00e9ponse d'un rapport planifiu00e9"""
    id: int
    report_id: int
    last_run: Optional[datetime] = None
    created_by: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Schu00e9mas spu00e9cifiques pour les diffu00e9rents types de rapports
class PerformanceClasseParams(BaseModel):
    """Paramu00e8tres pour un rapport de performance de classe"""
    classe_id: int
    periode_id: Optional[int] = None
    matiere_ids: Optional[List[int]] = None
    include_trend: bool = False
    compare_with_previous: bool = False


class ProgressionEleveParams(BaseModel):
    """Paramu00e8tres pour un rapport de progression d'u00e9lu00e8ve"""
    eleve_id: int
    periode_ids: List[int] = []
    matiere_ids: Optional[List[int]] = None
    include_behavior: bool = False
    include_attendance: bool = False


class AssiduiteParams(BaseModel):
    """Paramu00e8tres pour un rapport d'assiduite"""
    classe_id: Optional[int] = None
    eleve_id: Optional[int] = None
    start_date: datetime
    end_date: datetime
    group_by: str = "day"  # day, week, month


class DisciplineParams(BaseModel):
    """Parametres pour un rapport de discipline"""
    classe_id: Optional[int] = None
    eleve_id: Optional[int] = None
    start_date: datetime
    end_date: datetime
    incident_types: Optional[List[str]] = None


class ChargeTravailEnseignantParams(BaseModel):
    """Parametres pour un rapport de charge de travail enseignant"""
    enseignant_id: Optional[int] = None
    periode_id: Optional[int] = None
    include_absences: bool = False
    include_evaluations: bool = False


class ComparaisonPeriodesParams(BaseModel):
    """Parametres pour un rapport de comparaison entre periodes"""
    classe_id: Optional[int] = None
    periode_ids: List[int]
    matiere_ids: Optional[List[int]] = None
    metric: str = "moyenne"  # moyenne, taux_reussite, etc.


class TendancesAnnuellesParams(BaseModel):
    """Paramuetres pour un rapport de tendances annuelles"""
    annee_scolaire_ids: List[int]
    classe_ids: Optional[List[int]] = None
    matiere_ids: Optional[List[int]] = None
    metric: str = "moyenne"  # moyenne, taux_reussite, etc.


class FinancierParams(BaseModel):
    """Paramu00e8tres pour un rapport financier"""
    start_date: datetime
    end_date: datetime
    classe_ids: Optional[List[int]] = None
    payment_types: Optional[List[str]] = None
    group_by: str = "month"  # day, week, month


# Type de paramu00e8tres pour tous les rapports
ReportParameters = Union[
    PerformanceClasseParams, 
    ProgressionEleveParams,
    AssiduiteParams,
    DisciplineParams,
    ChargeTravailEnseignantParams,
    ComparaisonPeriodesParams,
    TendancesAnnuellesParams,
    FinancierParams,
    Dict[str, Any]
]


# Schu00e9mas pour les ru00e9ponses des tableaux de bord
class DashboardItem(BaseModel):
    """u00c9lu00e9ment d'un tableau de bord"""
    id: str
    title: str
    description: Optional[str] = None
    type: str  # chart, metric, table, etc.
    data: Dict[str, Any]
    chart_type: Optional[str] = None  # line, bar, pie, etc.
    size: str = "medium"  # small, medium, large
    position: Optional[Dict[str, int]] = None  # {row: 1, col: 1}


class DashboardConfig(BaseModel):
    """Configuration d'un tableau de bord"""
    id: str
    title: str
    description: Optional[str] = None
    user_id: int
    role: str
    ecole_id: int
    is_default: bool = False
    items: List[DashboardItem]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
