"""Modu00e8les de donnu00e9es pour les rapports"""

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, JSON, Text, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from app.db.database import Base


class ReportStatus(str, enum.Enum):
    """Statut d'un rapport"""
    PENDING = "PENDING"        # En attente de gu00e9nu00e9ration
    PROCESSING = "PROCESSING"  # En cours de gu00e9nu00e9ration
    COMPLETED = "COMPLETED"    # Gu00e9nu00e9ru00e9 avec succu00e8s
    FAILED = "FAILED"          # u00c9chec lors de la gu00e9nu00e9ration
    ARCHIVED = "ARCHIVED"      # Archivu00e9


class ReportType(str, enum.Enum):
    """Types de rapports disponibles"""
    PERFORMANCE_CLASSE = "performance_classe"             # Performance par classe
    PROGRESSION_ELEVE = "progression_eleve"               # Progression des u00e9lu00e8ves
    ASSIDUITE = "assiduite"                               # Pru00e9sences et absences
    DISCIPLINE = "discipline"                             # Incidents disciplinaires
    CHARGE_TRAVAIL_ENSEIGNANT = "charge_travail_enseignant"  # Charge de travail des enseignants
    COMPARAISON_PERIODES = "comparaison_periodes"         # Comparaison entre pu00e9riodes
    TENDANCES_ANNUELLES = "tendances_annuelles"           # Tendances sur plusieurs annu00e9es
    FINANCIER = "financier"                               # u00c9tat financier


class PeriodeType(str, enum.Enum):
    """Types de pu00e9riodes pour les rapports"""
    TRIMESTRE = "TRIMESTRE"
    SEMESTRE = "SEMESTRE"
    ANNEE = "ANNEE"


class Report(Base):
    """Modu00e8le pour les rapports gu00e9nu00e9ru00e9s"""
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    report_type = Column(Enum(ReportType), nullable=False)
    status = Column(Enum(ReportStatus), default=ReportStatus.PENDING, nullable=False)
    
    # Contexte du rapport
    ecole_id = Column(Integer, nullable=False, index=True)
    annee_scolaire_id = Column(Integer, nullable=True, index=True)
    periode_id = Column(Integer, nullable=True, index=True)
    periode_type = Column(Enum(PeriodeType), nullable=True)
    classe_id = Column(Integer, nullable=True, index=True)
    eleve_id = Column(Integer, nullable=True, index=True)
    enseignant_id = Column(Integer, nullable=True, index=True)
    cours_id = Column(Integer, nullable=True, index=True)
    
    # Mu00e9tadonnu00e9es
    created_by = Column(Integer, nullable=False)  # ID de l'utilisateur cru00e9ateur
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    generated_at = Column(DateTime, nullable=True)  # Date de gu00e9nu00e9ration effective
    scheduled = Column(Boolean, default=False)  # Si le rapport est planifiu00e9 pu00e9riodiquement
    
    # Contenu du rapport
    parameters = Column(JSON, nullable=True)  # Paramu00e8tres utilisu00e9s pour gu00e9nu00e9rer le rapport
    result_summary = Column(JSON, nullable=True)  # Ru00e9sumu00e9 des ru00e9sultats en JSON
    chart_data = Column(JSON, nullable=True)  # Donnu00e9es pour les graphiques
    
    # Relation avec les fichiers de rapport
    files = relationship("ReportFile", back_populates="report", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Report {self.id}: {self.title} ({self.report_type})>"


class ReportFile(Base):
    """Modu00e8le pour les fichiers de rapport (PDF, Excel, etc.)"""
    __tablename__ = "report_files"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_type = Column(String(50), nullable=False)  # PDF, XLSX, CSV, etc.
    file_size = Column(Integer, nullable=True)  # Taille en octets
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relation avec le rapport parent
    report = relationship("Report", back_populates="files")
    
    def __repr__(self):
        return f"<ReportFile {self.id}: {self.file_name} ({self.file_type})>"


class ScheduledReport(Base):
    """Modu00e8le pour les rapports planifiu00e9s pu00e9riodiquement"""
    __tablename__ = "scheduled_reports"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    frequency = Column(String(50), nullable=False)  # daily, weekly, monthly, etc.
    day_of_week = Column(Integer, nullable=True)  # 0-6 (lundi-dimanche)
    day_of_month = Column(Integer, nullable=True)  # 1-31
    hour = Column(Integer, nullable=False)
    minute = Column(Integer, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    last_run = Column(DateTime, nullable=True)
    created_by = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f"<ScheduledReport {self.id}: {self.frequency} at {self.hour}:{self.minute}>"


class ReportAccess(Base):
    """Modu00e8le pour suivre l'accu00e8s aux rapports"""
    __tablename__ = "report_access"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, nullable=False)
    accessed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(255), nullable=True)
    
    def __repr__(self):
        return f"<ReportAccess {self.id}: User {self.user_id} at {self.accessed_at}>"
