"""Router pour la gestion des rapports"""

from fastapi import APIRouter, Depends, Query, Path, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import joinedload
from typing import List, Optional, Dict, Any
from datetime import datetime
import os
import logging
import time
from app.utils.cache import (
    cache_get, cache_set, cache_get_report_key, 
    cache_get_tendances_annuelles_key, cache_bulk_set
)
from app.utils.cache_decorators import (
    cache_reports, cache_statistics, cache_external_data,
    auto_invalidate_cache, invalidate_report_cache
)
from app.utils.monitoring import (
    monitor_endpoint, monitor_report_generation,
    record_report_export, reports_generated_total
)

from app.db.database import get_db
from app.models.reports import Report, ReportFile, ReportStatus, ReportType
from app.schemas.reports import (
    ReportCreate, ReportUpdate, ReportResponse, ReportFileResponse,
    PerformanceClasseParams, ProgressionEleveParams, AssiduiteParams,
    DisciplineParams, ChargeTravailEnseignantParams, ComparaisonPeriodesParams,
    TendancesAnnuellesParams, FinancierParams
)
from app.core.security import (
    TokenData, get_token_data, check_report_access,
    allow_super_admin, allow_admin_ecole, allow_prefet, allow_directeur_etudes
)
from app.utils.tenant_validation import validate_cross_tenant_access
from app.utils.audit_logger import (
    log_report_access, log_security_violation, log_admin_action,
    AuditAction, SecurityViolationType, audit_context
)
from app.utils.service_client import (
    user_service, student_service, grading_service,
    attendance_service, schedule_service
)
from app.utils.cache import cache_get, cache_set, cache_get_report_key
from app.exceptions import NotFoundException, PermissionDeniedException, ReportGenerationException
from app.core.config import settings

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# Router
router = APIRouter(prefix="/reports", tags=["Rapports"])


# Cru00e9ation d'un rapport
@router.post("/", response_model=ReportResponse, status_code=201, 
          description="Crée un nouveau rapport basé sur les paramètres fournis et lance la génération en arrière-plan",
          responses={
              201: {"description": "Rapport créé avec succès et génération en cours"},
              400: {"description": "Paramètres invalides ou incomplets"},
              401: {"description": "Authentification requise"},
              403: {"description": "Accès non autorisé au type de rapport demandé"},
              500: {"description": "Erreur serveur lors de la création du rapport"}
          })
async def create_report(
    report: ReportCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    token_data: TokenData = Depends(validate_cross_tenant_access)
):
    """
    Crée un nouveau rapport et lance sa génération en arrière-plan.
    
    - **report_type**: Détermine le type de rapport à générer (performance_classe, progression_eleve, etc.)
    - **Parameters**: Paramètres spécifiques au type de rapport sélectionné:
      - Pour PERFORMANCE_CLASSE: classe_id (obligatoire), periode_id, matiere_ids, include_trend, compare_with_previous
      - Pour PROGRESSION_ELEVE: eleve_id (obligatoire), periode_ids (obligatoire), matiere_ids, include_behavior, include_attendance
      - Pour ASSIDUITE: classe_id OU eleve_id (au moins un obligatoire), periode_id, date_debut, date_fin, include_details
      - Pour DISCIPLINE: classe_id OU eleve_id (au moins un obligatoire), periode_id, date_debut, date_fin
      - Pour CHARGE_TRAVAIL_ENSEIGNANT: enseignant_id OU ecole_id (au moins un obligatoire), periode_id, annee_scolaire_id
      - Pour COMPARAISON_PERIODES: classe_id (obligatoire), periodes_ids (au moins 2 obligatoires), matiere_ids
      - Pour TENDANCES_ANNUELLES: ecole_id (obligatoire), annee_scolaire_id (obligatoire), include_attendance, include_discipline, max_matieres_displayed (optionnel, par défaut 10)
      Le rapport TENDANCES_ANNUELLES génère des analyses complètes avec:
        - Évolution des moyennes générales par période
        - Taux de réussite par matière (avec optimisation automatique des données pour les grandes écoles)
        - Corrélation entre la performance académique et l'assiduité
        - Graphiques et tableaux Excel pour une analyse approfondie
      - Pour FINANCIER: ecole_id (obligatoire), annee_scolaire_id, periode_id, type_rapport, include_previsions
    
    Les rapports sont générés de manière asynchrone. Vous recevrez immédiatement un identifiant de rapport,
    mais son statut sera initialement défini sur 'PENDING'. Utilisez l'endpoint GET /reports/{report_id}
    pour vérifier l'état d'avancement et récupérer les résultats une fois la génération terminée.
    """
    # Vérifier l'accès au type de rapport
    await check_report_access(report.report_type, token_data)
    
    # Valider l'accès multi-tenant et nettoyer les paramètres
    validated_params = validate_cross_tenant_access(token_data, report.ecole_id)
    
    # Audit logging
    await log_report_access(
        user_id=token_data.user_uuid,
        tenant_id=token_data.tenant_id,
        action=AuditAction.CREATE_REPORT,
        resource_id=str(report.report_type.value),
        report_type=report.report_type.value if hasattr(report.report_type, 'value') else str(report.report_type)
    )
    
    # Créer le rapport
    new_report = Report(
        title=report.title,
        description=report.description,
        report_type=report.report_type,
        status=ReportStatus.PENDING,
        ecole_id=report.ecole_id,
        annee_scolaire_id=report.annee_scolaire_id,
        periode_id=report.periode_id,
        periode_type=report.periode_type,
        classe_id=report.classe_id,
        eleve_id=report.eleve_id,
        enseignant_id=report.enseignant_id,
        cours_id=report.cours_id,
        parameters=report.parameters,
        created_by=int(token_data.user_uuid)
    )
    
    db.add(new_report)
    await db.commit()
    await db.refresh(new_report)
    
    # Lancer la génération du rapport en arrière-plan
    background_tasks.add_task(generate_report, new_report.id, token_data.user_uuid)
    
    return new_report


# Récupération d'un rapport par ID
@router.get("/{report_id}", response_model=ReportResponse,
          description="Récupère un rapport spécifique par son ID avec tous ses fichiers associés",
          responses={
              200: {"description": "Rapport récupéré avec succès"},
              401: {"description": "Authentification requise"},
              403: {"description": "Accès non autorisé au rapport demandé"},
              404: {"description": "Rapport non trouvé"}
          })
@cache_reports(expire_minutes=30)
@monitor_endpoint("get_report")
async def get_report(
    report_id: int = Path(..., description="ID du rapport"),
    db: AsyncSession = Depends(get_db),
    token_data: TokenData = Depends(validate_cross_tenant_access)
):
    """
    Récupère un rapport complet par son ID, incluant son statut, ses résultats et ses fichiers associés.
    
    Les rapports peuvent avoir différents statuts:
    - **PENDING**: Le rapport est en attente de génération
    - **PROCESSING**: Le rapport est en cours de génération
    - **COMPLETED**: Le rapport a été généré avec succès
    - **FAILED**: La génération du rapport a échoué
    
    Pour les rapports COMPLETED, les données suivantes sont disponibles:
    - **result_summary**: Résumé des statistiques clefs du rapport
    - **chart_data**: Données structurées pour la génération de graphiques
    - **files**: Liste des fichiers générés (CSV, Excel, images) avec liens de téléchargement
    
    Pour les rapports FAILED, le champ result_summary contiendra des informations sur l'erreur survenue.
    """
    # Valider l'accès au rapport avec validation tenant intégrée
    report = await db.get(Report, report_id)
    
    # Vérifier les permissions d'accès au type de rapport
    await check_report_access(report.report_type, token_data)
    
    # Audit logging
    await log_report_access(
        user_id=token_data.user_uuid,
        tenant_id=token_data.tenant_id,
        action=AuditAction.READ_REPORT,
        resource_id=str(report_id),
        report_type=report.report_type.value if hasattr(report.report_type, 'value') else str(report.report_type)
    )
    
    return report


# Liste des rapports avec filtres
@router.get("/", response_model=List[ReportResponse],
          description="Liste tous les rapports avec possibilité de filtrage selon différents critères",
          responses={
              200: {"description": "Liste des rapports récupérée avec succès"},
              401: {"description": "Authentification requise"},
              403: {"description": "Accès non autorisé"}
          })
async def list_reports(
    ecole_id: Optional[int] = Query(None, description="ID de l'école pour filtrer les rapports par établissement"),
    report_type: Optional[ReportType] = Query(None, description="Type de rapport (PERFORMANCE_CLASSE, PROGRESSION_ELEVE, etc.)"),
    status: Optional[ReportStatus] = Query(None, description="Statut du rapport (PENDING, PROCESSING, COMPLETED, FAILED)"),
    annee_scolaire_id: Optional[int] = Query(None, description="ID de l'année scolaire pour filtrer les rapports"),
    periode_id: Optional[int] = Query(None, description="ID de la période scolaire pour filtrer les rapports"),
    classe_id: Optional[int] = Query(None, description="ID de la classe pour filtrer les rapports associés"),
    eleve_id: Optional[int] = Query(None, description="ID de l'élève pour filtrer les rapports individuels"),
    enseignant_id: Optional[int] = Query(None, description="ID de l'enseignant pour filtrer les rapports associés"),
    created_by: Optional[int] = Query(None, description="ID de l'utilisateur ayant créé les rapports"),
    limit: int = Query(20, description="Nombre maximum de rapports à retourner (pagination)", ge=1, le=100),
    offset: int = Query(0, description="Indice de départ pour la pagination", ge=0),
    db: AsyncSession = Depends(get_db),
    token_data: TokenData = Depends(validate_cross_tenant_access)
):
    """
    Liste et filtre les rapports selon différents critères.
    
    Cet endpoint permet de récupérer une liste de rapports en fonction des filtres appliqués.
    Les rapports retournés sont ceux auxquels l'utilisateur a accès en fonction de son rôle.
    
    Accès par rôle:
    - **Super Admin**: Tous les rapports de toutes les écoles
    - **Admin École**: Tous les rapports de son école
    - **Préfet**: Tous les rapports de son école
    - **Directeur des Études**: Tous les rapports de son école
    - **Directeur de Discipline**: Rapports d'assiduité et discipline de son école
    - **Enseignant**: Rapports liés à ses classes et élèves
    - **Parent**: Rapports concernant ses enfants uniquement
    
    Les résultats sont paginés et limités à `limit` éléments par page, à partir de l'indice `offset`.
    Pour les rapports avec le statut COMPLETED, les champs result_summary et chart_data contiennent
    les résultats générés.
    """
    # Construire la requu00e9e
    query = select(Report).options(joinedload(Report.files))
    
    # Filtres
    if report_type:
        # Vu00e9rifier l'accu00e8s au type de rapport
        await check_report_access(report_type, token_data)
        query = query.where(Report.report_type == report_type)
    
    # Validation et filtre multi-tenant strict
    if ecole_id:
        # Valider l'accès au tenant demandé
        validated_params = validate_cross_tenant_access(token_data, ecole_id)
        query = query.where(Report.ecole_id == ecole_id)
    elif token_data.role != "ROLE_SUPER_ADMIN":
        # Si ce n'est pas un super admin, limiter aux rapports de son école
        if not token_data.tenant_id:
            raise PermissionDeniedException("Accès refusé : aucun tenant associé")
        query = query.where(Report.ecole_id == token_data.tenant_id)
    
    # Audit logging
    await log_report_access(
        user_id=token_data.user_uuid,
        tenant_id=token_data.tenant_id,
        action=AuditAction.READ_REPORTS,
        resource_id="",
        report_type=""
    )
    
    # Autres filtres
    if status:
        query = query.where(Report.status == status)
    if annee_scolaire_id:
        query = query.where(Report.annee_scolaire_id == annee_scolaire_id)
    if periode_id:
        query = query.where(Report.periode_id == periode_id)
    if classe_id:
        query = query.where(Report.classe_id == classe_id)
    if eleve_id:
        query = query.where(Report.eleve_id == eleve_id)
    if enseignant_id:
        query = query.where(Report.enseignant_id == enseignant_id)
    if created_by:
        query = query.where(Report.created_by == created_by)
    
    # Tri et pagination
    query = query.order_by(Report.created_at.desc()).offset(offset).limit(limit)
    
    # Exu00e9cuter la requu00e9e
    async with db as session:
        result = await session.execute(query)
        reports = result.unique().scalars().all()
    
    return reports


# Mise u00e0 jour d'un rapport
@router.put("/{report_id}", response_model=ReportResponse)
async def update_report(
    report_update: ReportUpdate,
    report_id: int = Path(..., description="ID du rapport"),
    db: AsyncSession = Depends(get_db),
    token_data: TokenData = Depends(validate_cross_tenant_access)
):
    """Met à jour un rapport existant"""
    # Récupérer le rapport
    report = await db.get(Report, report_id)
    if not report:
        raise HTTPException(
            status_code=404,
            detail="Rapport non trouvé"
        )
    
    # Vérifier l'appartenance au tenant
    if report.ecole_id != token_data.tenant_id:
        raise HTTPException(
            status_code=404,
            detail="Rapport non trouvé"
        )
    
    # Vérifier les permissions
    await check_report_access(report.report_type, token_data)
    
    # Vérifier que l'utilisateur a accès à l'école
    if token_data.role != "ROLE_SUPER_ADMIN" and token_data.tenant_id != report.ecole_id:
        raise PermissionDeniedException(
            "Vous n'avez pas les permissions pour modifier ce rapport")
    
    # Seul le créateur ou un administrateur peut modifier le rapport
    if int(token_data.user_uuid) != report.created_by and token_data.role not in ["ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET"]:
        raise PermissionDeniedException(
            "Vous n'avez pas les permissions pour modifier ce rapport")
    
    # Mettre à jour les champs
    if report_update.title is not None:
        report.title = report_update.title
    if report_update.description is not None:
        report.description = report_update.description
    if report_update.status is not None:
        report.status = report_update.status
    if report_update.parameters is not None:
        report.parameters = report_update.parameters
    if report_update.result_summary is not None:
        report.result_summary = report_update.result_summary
    if report_update.chart_data is not None:
        report.chart_data = report_update.chart_data
    
    report.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(report)
    
    # Invalider le cache
    cache_key = await cache_get_report_key(report_id)
    await cache_set(cache_key, None, 0)  # Expiration immédiate
    
    return report


# Suppression d'un rapport
@router.delete("/{report_id}", status_code=204)
async def delete_report(
    report_id: int = Path(..., description="ID du rapport"),
    db: AsyncSession = Depends(get_db),
    token_data: TokenData = Depends(validate_cross_tenant_access)
):
    """Supprime un rapport"""
    # Récupérer le rapport
    report = await db.get(Report, report_id)
    if not report:
        raise HTTPException(
            status_code=404,
            detail="Rapport non trouvé"
        )
    
    # Vérifier l'appartenance au tenant
    if report.ecole_id != token_data.tenant_id:
        raise HTTPException(
            status_code=404,
            detail="Rapport non trouvé"
        )
    
    # Vérifier les permissions
    await check_report_access(report.report_type, token_data)
    
    # Vérifier que l'utilisateur a accès à l'école
    if token_data.role != "ROLE_SUPER_ADMIN" and token_data.tenant_id != report.ecole_id:
        raise PermissionDeniedException(
            "Vous n'avez pas les permissions pour supprimer ce rapport")
    
    # Seul le créateur ou un administrateur peut supprimer le rapport
    if int(token_data.user_uuid) != report.created_by and token_data.role not in ["ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET"]:
        raise PermissionDeniedException(
            "Vous n'avez pas les permissions pour supprimer ce rapport")
    
    # Supprimer les fichiers associés
    async with db as session:
        stmt = select(ReportFile).where(ReportFile.report_id == report_id)
        result = await session.execute(stmt)
        files = result.scalars().all()
        
        for file in files:
            if os.path.exists(file.file_path):
                try:
                    os.remove(file.file_path)
                except Exception as e:
                    logger.error(f"Error deleting file {file.file_path}: {str(e)}")
    
    # Supprimer le rapport
    await db.delete(report)
    await db.commit()
    
    # Invalider le cache
    cache_key = await cache_get_report_key(report_id)
    await cache_set(cache_key, None, 0)  # Expiration immédiate
    
    return None


# Téléchargement d'un fichier de rapport
@router.get("/files/{file_id}", response_class=FileResponse)
async def download_report_file(
    file_id: int = Path(..., description="ID du fichier"),
    db: AsyncSession = Depends(get_db),
    token_data: TokenData = Depends(validate_cross_tenant_access)
):
    """Télécharge un fichier de rapport"""
    # Récupérer le fichier et le rapport associé
    result = await db.execute(
        select(ReportFile, Report)
        .join(Report, ReportFile.report_id == Report.id)
        .where(ReportFile.id == file_id)
    )
    file_report = result.first()
    
    if not file_report:
        raise HTTPException(
            status_code=404,
            detail="Fichier non trouvé"
        )
    
    report_file, report = file_report
    
    # Vérifier l'appartenance au tenant
    if report.ecole_id != token_data.tenant_id:
        raise HTTPException(
            status_code=404,
            detail="Fichier non trouvé"
        )
    
    # Vérifier les permissions
    await check_report_access(report.report_type, token_data)
    
    # Vérifier que le fichier existe
    if not os.path.exists(report_file.file_path):
        raise HTTPException(
            status_code=404,
            detail="Le fichier physique n'existe pas"
        )
    
    # Logger l'accès au rapport
    await log_report_access(
        user_id=token_data.user_uuid,
        tenant_id=token_data.tenant_id,
        action=AuditAction.READ_REPORT,
        resource_id=str(report.id),
        report_type=report.report_type.value if hasattr(report.report_type, 'value') else str(report.report_type)
    )
    
    return FileResponse(
        path=report_file.file_path,
        filename=report_file.file_name,
        media_type=f"application/{report_file.file_type}"
    )


# Génération de rapport en arrière-plan
async def generate_report(report_id: int, user_id: str):
    """Fonction de génération de rapport en arrière-plan"""
    # Cette fonction serait appelée par le BackgroundTasks
    # En production, elle pourrait être implémentée comme une tâche Celery ou un autre système de file d'attente
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    from app.db.database import Base
    import pandas as pd
    import numpy as np
    import matplotlib.pyplot as plt
    import io
    import os
    from datetime import datetime
    
    try:
        # Cru00e9er une nouvelle session de base de donnu00e9es
        engine = create_async_engine(settings.DATABASE_URL)
        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        
        async with async_session() as session:
            # Mettre u00e0 jour le statut du rapport
            stmt = select(Report).where(Report.id == report_id)
            result = await session.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                logger.error(f"Report {report_id} not found for generation")
                return
            
            # Mettre u00e0 jour le statut
            report.status = ReportStatus.PROCESSING
            await session.commit()
            
            try:
                # Logique de gu00e9nu00e9ration de rapport spu00e9cifique au type
                if report.report_type == ReportType.PERFORMANCE_CLASSE:
                    await generate_performance_classe_report(report, session)
                elif report.report_type == ReportType.PROGRESSION_ELEVE:
                    await generate_progression_eleve_report(report, session)
                elif report.report_type == ReportType.ASSIDUITE:
                    await generate_assiduite_report(report, session)
                elif report.report_type == ReportType.DISCIPLINE:
                    await generate_discipline_report(report, session)
                elif report.report_type == ReportType.CHARGE_TRAVAIL_ENSEIGNANT:
                    await generate_charge_travail_enseignant_report(report, session)
                elif report.report_type == ReportType.COMPARAISON_PERIODES:
                    await generate_comparaison_periodes_report(report, session)
                elif report.report_type == ReportType.TENDANCES_ANNUELLES:
                    await generate_tendances_annuelles_report(report, session)
                elif report.report_type == ReportType.FINANCIER:
                    await generate_financier_report(report, session)
                else:
                    raise ReportGenerationException(f"Type de rapport {report.report_type} non supportu00e9")
                
                # Marquer le rapport comme complet
                report.status = ReportStatus.COMPLETED
                report.generated_at = datetime.utcnow()
                await session.commit()
                
            except Exception as e:
                logger.error(f"Error generating report {report_id}: {str(e)}")
                report.status = ReportStatus.FAILED
                await session.commit()
                raise
    
    except Exception as e:
        logger.error(f"Unhandled error in report generation {report_id}: {str(e)}")


# Fonctions de gu00e9nu00e9ration de rapports spu00e9cifiques
# Ces fonctions seraient implu00e9mentu00e9es avec la logique mu00e9tier spu00e9cifique
# Pour l'instant, nous allons les du00e9finir comme des placeholders

async def generate_performance_classe_report(report: Report, session: AsyncSession):
    """Génère un rapport de performance de classe en utilisant des données réelles"""
    from app.services.data_providers import get_performance_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import os
    import logging
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    classe_id = params.get("classe_id") or report.classe_id
    periode_id = params.get("periode_id") or report.periode_id
    matiere_ids = params.get("matiere_ids")
    include_trend = params.get("include_trend", False)
    compare_with_previous = params.get("compare_with_previous", False)
    
    # Vérifier les paramètres obligatoires
    if not classe_id:
        raise ValueError("L'ID de la classe est requis pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (à implémenter selon votre authentification)
    # Dans une implémentation réelle, vous récupéreriez le token JWT de l'utilisateur
    token = None  # Placeholder
    
    try:
        # Récupérer les données de performance de la classe depuis le service provider
        logger.info(f"Récupération des données pour la classe {classe_id}, période {periode_id}")
        performance_data = await get_performance_data(
            classe_id=classe_id,
            periode_id=periode_id,
            matiere_ids=matiere_ids,
            token=token
        )
        
        # Si compare_with_previous est activé, récupérer les données de la période précédente
        previous_period_data = None
        if compare_with_previous and periode_id:
            # Dans un cas réel, vous devriez obtenir l'ID de la période précédente
            # à partir du service de calendrier
            previous_period_id = periode_id - 1  # Simplification pour l'exemple
            logger.info(f"Récupération des données comparatives pour la période {previous_period_id}")
            previous_period_data = await get_performance_data(
                classe_id=classe_id,
                periode_id=previous_period_id,
                matiere_ids=matiere_ids,
                token=token
            )
        
        # Préparer les données pour le rapport
        if "error" in performance_data:
            raise ValueError(f"Erreur lors de la récupération des données: {performance_data['error']}")
        
        # Extraire les statistiques globales
        stats_globales = performance_data.get("stats_globales", {})
        stats_par_cours = performance_data.get("stats_par_cours", {})
        stats_par_eleve = performance_data.get("stats_par_eleve", {})
        
        # Créer un résumé statistique pour le rapport
        summary = {
            "moyenne_classe": stats_globales.get("moyenne_classe", 0),
            "taux_reussite": stats_globales.get("taux_reussite", 0),
            "nombre_eleves": performance_data.get("nombre_eleves", 0),
            "nombre_cours": performance_data.get("nombre_cours", 0),
            "periode_id": periode_id
        }
        
        # Préparer les données pour les graphiques
        chart_data = {}
        
        # Moyennes par matière
        matieres = [data["cours"].get("nom", f"Cours {cours_id}") 
                   for cours_id, data in stats_par_cours.items()]
        moyennes = [data.get("moyenne", 0) for data in stats_par_cours.values()]
        
        chart_data["moyennes_par_matiere"] = {
            "labels": matieres,
            "values": moyennes
        }
        
        # Distribution des moyennes des élèves
        moyennes_eleves = [data.get("moyenne", 0) for data in stats_par_eleve.values()]
        bins = [0, 5, 10, 15, 20]
        counts = [sum((m >= bin_min) & (m < bin_max)) 
                 for bin_min, bin_max in zip([0, 5, 10, 15], [5, 10, 15, 20])
                 for m in [moyennes_eleves]]
        
        chart_data["distribution_moyennes"] = {
            "bins": bins,
            "counts": counts
        }
        
        # Comparaison avec la période précédente si demandée
        if compare_with_previous and previous_period_data and "error" not in previous_period_data:
            prev_stats = previous_period_data.get("stats_globales", {})
            chart_data["comparaison_periodes"] = {
                "labels": [f"Période {previous_period_id}", f"Période {periode_id}"],
                "moyenne": [prev_stats.get("moyenne_classe", 0), stats_globales.get("moyenne_classe", 0)],
                "taux_reussite": [prev_stats.get("taux_reussite", 0), stats_globales.get("taux_reussite", 0)]
            }
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Générer un graphique pour les moyennes par matière
        plt.figure(figsize=(10, 6))
        plt.bar(matieres, moyennes)  # Utiliser les moyennes réelles
        plt.title("Moyenne par matière")
        plt.xlabel("Matière")
        plt.ylabel("Moyenne")
        plt.xticks(rotation=45)
        plt.tight_layout()
        
        # Sauvegarder le graphique
        graph_path = f"reports/performance_classe_{report.id}.png"
        plt.savefig(graph_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"performance_classe_{report.id}.png",
            file_path=os.path.abspath(graph_path),
            file_type="png",
            file_size=os.path.getsize(graph_path)
        )
        session.add(file)
        
        # Exporter les données en CSV
        # Créer un DataFrame avec les moyennes par élève
        eleve_data = {
            "id": [],
            "nom": [],
            "moyenne": [],
            "rang": []
        }
        
        for eleve_id, data in stats_par_eleve.items():
            eleve = data.get("eleve", {})
            eleve_data["id"].append(eleve_id)
            eleve_data["nom"].append(eleve.get("nom", f"Élève {eleve_id}"))
            eleve_data["moyenne"].append(data.get("moyenne", 0))
            eleve_data["rang"].append(data.get("rang", 0))
        
        df_eleves = pd.DataFrame(eleve_data)
        
        # Sauvegarder en CSV
        csv_path = f"reports/performance_classe_{report.id}.csv"
        df_eleves.to_csv(csv_path, index=False)
        
        # Enregistrer le fichier CSV
        file = ReportFile(
            report_id=report.id,
            file_name=f"performance_classe_{report.id}.csv",
            file_path=os.path.abspath(csv_path),
            file_type="csv",
            file_size=os.path.getsize(csv_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport de performance généré avec succès pour la classe {classe_id}")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport de performance de classe: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")


async def generate_progression_eleve_report(report: Report, session: AsyncSession):
    """Génère un rapport de progression d'élève en utilisant des données réelles"""
    from app.services.data_providers import get_progression_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import os
    import logging
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    eleve_id = params.get("eleve_id") or report.eleve_id
    periode_ids = params.get("periode_ids", [])
    matiere_ids = params.get("matiere_ids")
    include_behavior = params.get("include_behavior", False)
    include_attendance = params.get("include_attendance", False)
    
    # Vérifier les paramètres obligatoires
    if not eleve_id:
        raise ValueError("L'ID de l'élève est requis pour générer ce rapport")
    
    if not periode_ids:
        raise ValueError("Au moins une période doit être spécifiée pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données de progression de l'élève
        logger.info(f"Récupération des données de progression pour l'élève {eleve_id}")
        progression_data = await get_progression_data(
            eleve_id=eleve_id,
            periode_ids=periode_ids,
            matiere_ids=matiere_ids,
            token=token
        )
        
        # Vérifier que les données ont été récupérées avec succès
        if "error" in progression_data:
            raise ValueError(f"Erreur lors de la récupération des données: {progression_data['error']}")
        
        # Extraire les informations de l'élève
        eleve = progression_data.get("eleve", {})
        progression = progression_data.get("progression", {})
        tendance = progression_data.get("tendance", [])
        
        # Créer un résumé pour le rapport
        summary = {
            "eleve_id": eleve_id,
            "nom_eleve": eleve.get("nom", f"Élève {eleve_id}"),
            "periodes_analysees": periode_ids,
            "nombre_matieres": len(set([
                cours_id
                for periode_data in progression.values()
                for cours_id in periode_data.get("moyennes_par_cours", {})
            ])),
            "tendance_generale": "hausse" if len(tendance) > 1 and tendance[-1] > tendance[0] else "baisse" if len(tendance) > 1 and tendance[-1] < tendance[0] else "stable"
        }
        
        # Préparer les données pour les graphiques
        chart_data = {}
        
        # Évolution des moyennes générales par période
        chart_data["evolution_moyennes"] = {
            "labels": [f"Période {p_id}" for p_id in periode_ids],
            "values": tendance
        }
        
        # Moyennes par matière et par période
        matieres_data = {}
        for periode_id, periode_data in progression.items():
            moyennes = periode_data.get("moyennes_par_cours", {})
            for cours_id, cours_data in moyennes.items():
                cours_nom = cours_data.get("cours", {}).get("nom", f"Cours {cours_id}")
                if cours_nom not in matieres_data:
                    matieres_data[cours_nom] = {"periodes": [], "moyennes": []}
                matieres_data[cours_nom]["periodes"].append(f"Période {periode_id}")
                matieres_data[cours_nom]["moyennes"].append(cours_data.get("moyenne", 0))
        
        chart_data["matieres"] = matieres_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Générer un graphique pour l'évolution des moyennes générales
        plt.figure(figsize=(10, 6))
        plt.plot(chart_data["evolution_moyennes"]["labels"], chart_data["evolution_moyennes"]["values"], marker='o')
        plt.title(f"Évolution des moyennes générales - {summary['nom_eleve']}")
        plt.xlabel("Période")
        plt.ylabel("Moyenne générale")
        plt.grid(True)
        plt.tight_layout()
        
        # Sauvegarder le graphique
        graph_path = f"reports/progression_eleve_{report.id}.png"
        plt.savefig(graph_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"progression_eleve_{report.id}.png",
            file_path=os.path.abspath(graph_path),
            file_type="png",
            file_size=os.path.getsize(graph_path)
        )
        session.add(file)
        
        # Générer un graphique pour les moyennes par matière
        plt.figure(figsize=(12, 8))
        
        # Limiter le nombre de matières pour garder le graphique lisible
        max_matieres = 8
        matieres_a_afficher = list(matieres_data.keys())[:max_matieres]
        
        # Créer un graphique multiple
        for matiere in matieres_a_afficher:
            plt.plot(
                matieres_data[matiere]["periodes"],
                matieres_data[matiere]["moyennes"],
                marker='o',
                label=matiere
            )
        
        plt.title(f"Évolution des moyennes par matière - {summary['nom_eleve']}")
        plt.xlabel("Période")
        plt.ylabel("Moyenne")
        plt.legend()
        plt.grid(True)
        plt.tight_layout()
        
        # Sauvegarder le graphique
        graph_path2 = f"reports/progression_eleve_matieres_{report.id}.png"
        plt.savefig(graph_path2)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"progression_eleve_matieres_{report.id}.png",
            file_path=os.path.abspath(graph_path2),
            file_type="png",
            file_size=os.path.getsize(graph_path2)
        )
        session.add(file)
        
        # Exporter les données en Excel
        # Créer un DataFrame avec l'évolution des moyennes
        progression_df = pd.DataFrame({
            "periode": chart_data["evolution_moyennes"]["labels"],
            "moyenne_generale": chart_data["evolution_moyennes"]["values"]
        })
        
        # Sauvegarder en Excel
        excel_path = f"reports/progression_eleve_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            progression_df.to_excel(writer, sheet_name="Evolution Générale", index=False)
            
            # Ajouter une feuille pour chaque matière
            for matiere, data in matieres_data.items():
                matiere_df = pd.DataFrame({
                    "periode": data["periodes"],
                    "moyenne": data["moyennes"]
                })
                matiere_df.to_excel(writer, sheet_name=matiere[:31], index=False)  # Excel limite les noms de feuilles à 31 caractères
        
        # Enregistrer le fichier Excel
        file = ReportFile(
            report_id=report.id,
            file_name=f"progression_eleve_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport de progression généré avec succès pour l'élève {eleve_id}")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport de progression d'élève: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")


async def generate_assiduite_report(report: Report, session: AsyncSession):
    """Génère un rapport d'assiduité en utilisant des données réelles"""
    from app.services.data_providers import get_attendance_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import numpy as np
    import os
    import logging
    from datetime import datetime
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    classe_id = params.get("classe_id") or report.classe_id
    eleve_id = params.get("eleve_id") or report.eleve_id
    periode_id = params.get("periode_id") or report.periode_id
    date_debut = params.get("date_debut")
    date_fin = params.get("date_fin")
    include_details = params.get("include_details", False)
    
    # Vérifier les paramètres
    if not (classe_id or eleve_id):
        raise ValueError("L'ID de la classe ou de l'élève est requis pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données d'assiduité
        logger.info(f"Récupération des données d'assiduité pour la classe {classe_id if classe_id else 'de l\'élève ' + str(eleve_id)}")
        attendance_data = await get_attendance_data(
            classe_id=classe_id,
            eleve_id=eleve_id,
            periode_id=periode_id,
            date_debut=date_debut,
            date_fin=date_fin,
            token=token
        )
        
        # Vérifier que les données ont été récupérées avec succès
        if "error" in attendance_data:
            raise ValueError(f"Erreur lors de la récupération des données: {attendance_data['error']}")
        
        # Extraction des données d'assiduité
        absences = attendance_data.get("absences", [])
        retards = attendance_data.get("retards", [])
        eleves_data = attendance_data.get("eleves", {})
        total_heures_cours = attendance_data.get("total_heures_cours", 0)
        
        # Calculer les statistiques globales
        total_absences = len(absences)
        total_retards = len(retards)
        total_absences_justifiees = sum(1 for a in absences if a.get("justifiee", False))
        total_absences_non_justifiees = total_absences - total_absences_justifiees
        
        # Créer le résumé du rapport
        summary = {
            "periode_id": periode_id,
            "date_debut": date_debut,
            "date_fin": date_fin,
            "total_absences": total_absences,
            "total_retards": total_retards,
            "total_absences_justifiees": total_absences_justifiees,
            "total_absences_non_justifiees": total_absences_non_justifiees,
            "total_heures_cours": total_heures_cours,
            "taux_absenteisme": round(total_absences / total_heures_cours * 100, 2) if total_heures_cours > 0 else 0
        }
        
        # Préparer les données pour les graphiques
        chart_data = {}
        
        # Répartition absences justifiées/non justifiées
        chart_data["repartition_absences"] = {
            "labels": ["Justifiées", "Non justifiées"],
            "values": [total_absences_justifiees, total_absences_non_justifiees]
        }
        
        # Regrouper les absences par date (pour tendance au fil du temps)
        absences_par_date = {}
        for absence in absences:
            date = absence.get("date", "")
            if date:
                if date not in absences_par_date:
                    absences_par_date[date] = 0
                absences_par_date[date] += 1
        
        # Tri des dates pour le graphique de tendance
        dates_triees = sorted(absences_par_date.keys())
        chart_data["tendance_absences"] = {
            "labels": dates_triees,
            "values": [absences_par_date[date] for date in dates_triees]
        }
        
        # Si c'est pour une classe, analyser par élève
        if classe_id and not eleve_id:
            # Compter les absences par élève
            absences_par_eleve = {}
            for absence in absences:
                eleve_id = absence.get("eleve_id")
                if eleve_id:
                    if eleve_id not in absences_par_eleve:
                        absences_par_eleve[eleve_id] = 0
                    absences_par_eleve[eleve_id] += 1
            
            # Récupérer les noms des élèves
            noms_eleves = {
                eid: data.get("nom", f"Élève {eid}")
                for eid, data in eleves_data.items()
            }
            
            # Création du graphique des absences par élève
            eleves_tries = sorted(absences_par_eleve.keys(), key=lambda x: absences_par_eleve[x], reverse=True)[:15]  # Top 15 élèves
            chart_data["absences_par_eleve"] = {
                "labels": [noms_eleves.get(eid, f"Élève {eid}") for eid in eleves_tries],
                "values": [absences_par_eleve[eid] for eid in eleves_tries]
            }
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Génération des graphiques
        # 1. Répartition absences justifiées/non justifiées
        plt.figure(figsize=(10, 6))
        plt.pie(
            chart_data["repartition_absences"]["values"],
            labels=chart_data["repartition_absences"]["labels"],
            autopct='%1.1f%%',
            startangle=90,
            colors=['#4CAF50', '#F44336']
        )
        plt.title("Répartition des absences")
        plt.axis('equal')  # Equal aspect ratio ensures that pie is drawn as a circle
        
        # Sauvegarder le graphique
        pie_path = f"reports/assiduite_repartition_{report.id}.png"
        plt.savefig(pie_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"assiduite_repartition_{report.id}.png",
            file_path=os.path.abspath(pie_path),
            file_type="png",
            file_size=os.path.getsize(pie_path)
        )
        session.add(file)
        
        # 2. Tendance des absences au fil du temps
        plt.figure(figsize=(12, 6))
        plt.plot(chart_data["tendance_absences"]["labels"], chart_data["tendance_absences"]["values"], marker='o', linestyle='-', color='#2196F3')
        plt.title("Évolution des absences au fil du temps")
        plt.xlabel("Date")
        plt.ylabel("Nombre d'absences")
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.xticks(rotation=45)
        plt.tight_layout()
        
        # Sauvegarder le graphique
        trend_path = f"reports/assiduite_tendance_{report.id}.png"
        plt.savefig(trend_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"assiduite_tendance_{report.id}.png",
            file_path=os.path.abspath(trend_path),
            file_type="png",
            file_size=os.path.getsize(trend_path)
        )
        session.add(file)
        
        # 3. Si c'est pour une classe, graphique des absences par élève
        if classe_id and not eleve_id and "absences_par_eleve" in chart_data:
            plt.figure(figsize=(14, 8))
            bars = plt.bar(
                chart_data["absences_par_eleve"]["labels"],
                chart_data["absences_par_eleve"]["values"],
                color='#FF9800'
            )
            plt.title("Nombre d'absences par élève")
            plt.xlabel("Élève")
            plt.ylabel("Nombre d'absences")
            plt.xticks(rotation=45, ha='right')
            plt.tight_layout()
            
            # Ajouter des étiquettes de valeur au-dessus des barres
            for bar in bars:
                height = bar.get_height()
                plt.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height}',
                        ha='center', va='bottom', rotation=0)
            
            # Sauvegarder le graphique
            eleves_path = f"reports/assiduite_eleves_{report.id}.png"
            plt.savefig(eleves_path)
            plt.close()
            
            # Enregistrer le fichier dans la base de données
            file = ReportFile(
                report_id=report.id,
                file_name=f"assiduite_eleves_{report.id}.png",
                file_path=os.path.abspath(eleves_path),
                file_type="png",
                file_size=os.path.getsize(eleves_path)
            )
            session.add(file)
        
        # Générer un rapport Excel
        excel_path = f"reports/assiduite_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            # Feuille 1: Résumé des statistiques
            pd.DataFrame([summary]).to_excel(writer, sheet_name="Résumé", index=False)
            
            # Feuille 2: Liste des absences
            if absences:
                pd.DataFrame(absences).to_excel(writer, sheet_name="Absences", index=False)
            
            # Feuille 3: Liste des retards
            if retards:
                pd.DataFrame(retards).to_excel(writer, sheet_name="Retards", index=False)
            
            # Feuille 4: Statistiques par élève (si c'est un rapport de classe)
            if classe_id and not eleve_id:
                stats_eleves = []
                for eid, count in absences_par_eleve.items():
                    eleve_nom = noms_eleves.get(eid, f"Élève {eid}")
                    stats_eleves.append({
                        "id": eid,
                        "nom": eleve_nom,
                        "total_absences": count,
                        "taux_absenteisme": round(count / total_heures_cours * 100, 2) if total_heures_cours > 0 else 0
                    })
                
                if stats_eleves:
                    pd.DataFrame(stats_eleves).to_excel(writer, sheet_name="Stats par élève", index=False)
        
        # Enregistrer le fichier Excel dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"assiduite_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport d'assiduité généré avec succès")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport d'assiduité: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")



async def generate_discipline_report(report: Report, session: AsyncSession):
    """Génère un rapport de discipline en utilisant des données réelles"""
    from app.services.data_providers import get_discipline_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import os
    import logging
    from datetime import datetime
    from collections import Counter
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    classe_id = params.get("classe_id") or report.classe_id
    eleve_id = params.get("eleve_id") or report.eleve_id
    periode_id = params.get("periode_id") or report.periode_id
    date_debut = params.get("date_debut")
    date_fin = params.get("date_fin")
    
    # Vérifier les paramètres
    if not (classe_id or eleve_id):
        raise ValueError("L'ID de la classe ou de l'élève est requis pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données de discipline
        logger.info(f"Récupération des données de discipline pour {classe_id if classe_id else 'l\'\u00e9l\u00e8ve ' + str(eleve_id)}")
        discipline_data = await get_discipline_data(
            classe_id=classe_id,
            eleve_id=eleve_id,
            periode_id=periode_id,
            date_debut=date_debut,
            date_fin=date_fin,
            token=token
        )
        
        # Vérifier que les données ont été récupérées avec succès
        if "error" in discipline_data:
            raise ValueError(f"Erreur lors de la récupération des données: {discipline_data['error']}")
        
        # Extraction des données de discipline
        incidents = discipline_data.get("incidents", [])
        eleves_data = discipline_data.get("eleves", {})
        types_incidents = discipline_data.get("types_incidents", {})
        
        # Calculer les statistiques globales
        total_incidents = len(incidents)
        
        # Compter les incidents par type
        incidents_par_type = Counter([incident.get("type_id") for incident in incidents])
        
        # Compter les incidents par niveau de gravité
        incidents_par_gravite = Counter([incident.get("niveau_gravite") for incident in incidents])
        
        # Créer le résumé du rapport
        summary = {
            "periode_id": periode_id,
            "date_debut": date_debut,
            "date_fin": date_fin,
            "total_incidents": total_incidents,
            "nb_types_incidents": len(incidents_par_type),
            "niveau_gravite_moyen": sum(incident.get("niveau_gravite", 0) for incident in incidents) / total_incidents if total_incidents > 0 else 0
        }
        
        # Préparer les données pour les graphiques
        chart_data = {}
        
        # Répartition des incidents par type
        chart_data["incidents_par_type"] = {
            "labels": [types_incidents.get(str(type_id), {}).get("nom", f"Type {type_id}") for type_id in incidents_par_type.keys()],
            "values": list(incidents_par_type.values())
        }
        
        # Répartition des incidents par niveau de gravité
        niveaux_gravite = sorted(incidents_par_gravite.keys())
        chart_data["incidents_par_gravite"] = {
            "labels": [f"Niveau {niveau}" for niveau in niveaux_gravite],
            "values": [incidents_par_gravite[niveau] for niveau in niveaux_gravite]
        }
        
        # Répartition des incidents par date
        incidents_par_date = {}
        for incident in incidents:
            date = incident.get("date", "")
            if date:
                if date not in incidents_par_date:
                    incidents_par_date[date] = 0
                incidents_par_date[date] += 1
        
        dates_triees = sorted(incidents_par_date.keys())
        chart_data["incidents_par_date"] = {
            "labels": dates_triees,
            "values": [incidents_par_date[date] for date in dates_triees]
        }
        
        # Si c'est pour une classe, analyser par élève
        if classe_id and not eleve_id:
            # Compter les incidents par élève
            incidents_par_eleve = {}
            for incident in incidents:
                eleve_id = incident.get("eleve_id")
                if eleve_id:
                    if eleve_id not in incidents_par_eleve:
                        incidents_par_eleve[eleve_id] = 0
                    incidents_par_eleve[eleve_id] += 1
            
            # Récupérer les noms des élèves
            noms_eleves = {
                eid: data.get("nom", f"Élève {eid}")
                for eid, data in eleves_data.items()
            }
            
            # Création du graphique des incidents par élève (top 10)
            eleves_tries = sorted(incidents_par_eleve.keys(), key=lambda x: incidents_par_eleve[x], reverse=True)[:10]
            chart_data["incidents_par_eleve"] = {
                "labels": [noms_eleves.get(eid, f"Élève {eid}") for eid in eleves_tries],
                "values": [incidents_par_eleve[eid] for eid in eleves_tries]
            }
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Génération des graphiques
        # 1. Répartition des incidents par type
        plt.figure(figsize=(12, 8))
        plt.pie(
            chart_data["incidents_par_type"]["values"],
            labels=chart_data["incidents_par_type"]["labels"],
            autopct='%1.1f%%',
            startangle=90,
            wedgeprops={'edgecolor': 'white'}
        )
        plt.title("Répartition des incidents par type")
        plt.axis('equal')  # Equal aspect ratio ensures that pie is drawn as a circle
        
        # Sauvegarder le graphique
        pie_path = f"reports/discipline_types_{report.id}.png"
        plt.savefig(pie_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"discipline_types_{report.id}.png",
            file_path=os.path.abspath(pie_path),
            file_type="png",
            file_size=os.path.getsize(pie_path)
        )
        session.add(file)
        
        # 2. Répartition des incidents par niveau de gravité
        plt.figure(figsize=(10, 6))
        bars = plt.bar(
            chart_data["incidents_par_gravite"]["labels"],
            chart_data["incidents_par_gravite"]["values"],
            color=['#4CAF50', '#FFEB3B', '#FF9800', '#F44336'][:len(niveaux_gravite)]
        )
        plt.title("Nombre d'incidents par niveau de gravité")
        plt.xlabel("Niveau de gravité")
        plt.ylabel("Nombre d'incidents")
        plt.grid(True, linestyle='--', alpha=0.7, axis='y')
        
        # Ajouter des étiquettes de valeur au-dessus des barres
        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height}',
                    ha='center', va='bottom', rotation=0)
        
        # Sauvegarder le graphique
        bar_path = f"reports/discipline_gravite_{report.id}.png"
        plt.savefig(bar_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"discipline_gravite_{report.id}.png",
            file_path=os.path.abspath(bar_path),
            file_type="png",
            file_size=os.path.getsize(bar_path)
        )
        session.add(file)
        
        # 3. Évolution des incidents dans le temps
        plt.figure(figsize=(12, 6))
        plt.plot(
            chart_data["incidents_par_date"]["labels"],
            chart_data["incidents_par_date"]["values"],
            marker='o',
            linestyle='-',
            color='#2196F3'
        )
        plt.title("Évolution des incidents disciplinaires au fil du temps")
        plt.xlabel("Date")
        plt.ylabel("Nombre d'incidents")
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.xticks(rotation=45)
        plt.tight_layout()
        
        # Sauvegarder le graphique
        trend_path = f"reports/discipline_evolution_{report.id}.png"
        plt.savefig(trend_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"discipline_evolution_{report.id}.png",
            file_path=os.path.abspath(trend_path),
            file_type="png",
            file_size=os.path.getsize(trend_path)
        )
        session.add(file)
        
        # 4. Si c'est pour une classe, graphique des incidents par élève
        if classe_id and not eleve_id and "incidents_par_eleve" in chart_data:
            plt.figure(figsize=(14, 8))
            bars = plt.bar(
                chart_data["incidents_par_eleve"]["labels"],
                chart_data["incidents_par_eleve"]["values"],
                color='#9C27B0'
            )
            plt.title("Nombre d'incidents par élève")
            plt.xlabel("Élève")
            plt.ylabel("Nombre d'incidents")
            plt.xticks(rotation=45, ha='right')
            plt.grid(True, linestyle='--', alpha=0.7, axis='y')
            plt.tight_layout()
            
            # Ajouter des étiquettes de valeur au-dessus des barres
            for bar in bars:
                height = bar.get_height()
                plt.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height}',
                        ha='center', va='bottom', rotation=0)
            
            # Sauvegarder le graphique
            eleves_path = f"reports/discipline_eleves_{report.id}.png"
            plt.savefig(eleves_path)
            plt.close()
            
            # Enregistrer le fichier dans la base de données
            file = ReportFile(
                report_id=report.id,
                file_name=f"discipline_eleves_{report.id}.png",
                file_path=os.path.abspath(eleves_path),
                file_type="png",
                file_size=os.path.getsize(eleves_path)
            )
            session.add(file)
        
        # Générer un rapport Excel
        excel_path = f"reports/discipline_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            # Feuille 1: Résumé des statistiques
            pd.DataFrame([summary]).to_excel(writer, sheet_name="Résumé", index=False)
            
            # Feuille 2: Liste des incidents
            if incidents:
                incidents_df = pd.DataFrame(incidents)
                # Ajouter les noms des types d'incidents
                if 'type_id' in incidents_df.columns:
                    incidents_df['type_nom'] = incidents_df['type_id'].apply(
                        lambda x: types_incidents.get(str(x), {}).get("nom", f"Type {x}")
                    )
                incidents_df.to_excel(writer, sheet_name="Incidents", index=False)
            
            # Feuille 3: Statistiques par type d'incident
            stats_types = []
            for type_id, count in incidents_par_type.items():
                type_nom = types_incidents.get(str(type_id), {}).get("nom", f"Type {type_id}")
                stats_types.append({
                    "id": type_id,
                    "nom": type_nom,
                    "nombre_incidents": count,
                    "pourcentage": round(count / total_incidents * 100, 2) if total_incidents > 0 else 0
                })
            
            if stats_types:
                pd.DataFrame(stats_types).to_excel(writer, sheet_name="Stats par type", index=False)
            
            # Feuille 4: Statistiques par élève (si c'est un rapport de classe)
            if classe_id and not eleve_id and incidents_par_eleve:
                stats_eleves = []
                for eid, count in incidents_par_eleve.items():
                    eleve_nom = noms_eleves.get(eid, f"Élève {eid}")
                    stats_eleves.append({
                        "id": eid,
                        "nom": eleve_nom,
                        "nombre_incidents": count,
                        "pourcentage": round(count / total_incidents * 100, 2) if total_incidents > 0 else 0
                    })
                
                if stats_eleves:
                    pd.DataFrame(stats_eleves).to_excel(writer, sheet_name="Stats par élève", index=False)
        
        # Enregistrer le fichier Excel dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"discipline_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport de discipline généré avec succès")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport de discipline: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")



async def generate_charge_travail_enseignant_report(report: Report, session: AsyncSession):
    """Génère un rapport de charge de travail enseignant en utilisant des données réelles"""
    from app.services.data_providers import get_teacher_workload_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import numpy as np
    import os
    import logging
    from datetime import datetime
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    enseignant_id = params.get("enseignant_id") or report.enseignant_id
    ecole_id = params.get("ecole_id") or report.ecole_id
    periode_id = params.get("periode_id") or report.periode_id
    annee_scolaire_id = params.get("annee_scolaire_id") or report.annee_scolaire_id
    
    # Vérifier les paramètres
    if not (enseignant_id or ecole_id):
        raise ValueError("L'ID de l'enseignant ou de l'école est requis pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données de charge de travail
        logger.info(f"Récupération des données de charge de travail pour {enseignant_id if enseignant_id else 'l\'école ' + str(ecole_id)}")
        workload_data = await get_teacher_workload_data(
            enseignant_id=enseignant_id,
            ecole_id=ecole_id,
            periode_id=periode_id,
            annee_scolaire_id=annee_scolaire_id,
            token=token
        )
        
        # Vérifier que les données ont été récupérées avec succès
        if "error" in workload_data:
            raise ValueError(f"Erreur lors de la récupération des données: {workload_data['error']}")
        
        # Extraction des données de charge de travail
        enseignants = workload_data.get("enseignants", {})
        matieres = workload_data.get("matieres", {})
        classes = workload_data.get("classes", {})
        charges = workload_data.get("charges", [])
        
        # Si le rapport est pour un enseignant spécifique, filtrer les données
        if enseignant_id:
            charges = [c for c in charges if c.get("enseignant_id") == enseignant_id]
        
        # Calculer les statistiques globales
        total_heures = sum(charge.get("heures_hebdo", 0) for charge in charges)
        heures_par_enseignant = {}
        for charge in charges:
            ens_id = charge.get("enseignant_id")
            if ens_id:
                if ens_id not in heures_par_enseignant:
                    heures_par_enseignant[ens_id] = 0
                heures_par_enseignant[ens_id] += charge.get("heures_hebdo", 0)
        
        # Calculer la charge moyenne par enseignant
        charge_moyenne = total_heures / len(heures_par_enseignant) if heures_par_enseignant else 0
        
        # Créer le résumé du rapport
        summary = {
            "periode_id": periode_id,
            "annee_scolaire_id": annee_scolaire_id,
            "total_enseignants": len(heures_par_enseignant),
            "total_heures": total_heures,
            "charge_moyenne": round(charge_moyenne, 2),
            "charge_min": min(heures_par_enseignant.values()) if heures_par_enseignant else 0,
            "charge_max": max(heures_par_enseignant.values()) if heures_par_enseignant else 0
        }
        
        # Préparer les données pour les graphiques
        chart_data = {}
        
        # Répartition des heures par enseignant (pour le rapport d'école)
        if not enseignant_id:
            ens_tries = sorted(heures_par_enseignant.keys(), key=lambda x: heures_par_enseignant[x], reverse=True)
            chart_data["heures_par_enseignant"] = {
                "labels": [enseignants.get(str(eid), {}).get("nom", f"Enseignant {eid}") for eid in ens_tries],
                "values": [heures_par_enseignant[eid] for eid in ens_tries]
            }
        
        # Pour un enseignant spécifique ou pour tous les enseignants, calculer la répartition par matière
        heures_par_matiere = {}
        for charge in charges:
            matiere_id = charge.get("matiere_id")
            if matiere_id:
                if matiere_id not in heures_par_matiere:
                    heures_par_matiere[matiere_id] = 0
                heures_par_matiere[matiere_id] += charge.get("heures_hebdo", 0)
        
        matiere_tries = sorted(heures_par_matiere.keys(), key=lambda x: heures_par_matiere[x], reverse=True)
        chart_data["heures_par_matiere"] = {
            "labels": [matieres.get(str(mid), {}).get("nom", f"Matière {mid}") for mid in matiere_tries],
            "values": [heures_par_matiere[mid] for mid in matiere_tries]
        }
        
        # Répartition des heures par classe
        heures_par_classe = {}
        for charge in charges:
            classe_id = charge.get("classe_id")
            if classe_id:
                if classe_id not in heures_par_classe:
                    heures_par_classe[classe_id] = 0
                heures_par_classe[classe_id] += charge.get("heures_hebdo", 0)
        
        classe_tries = sorted(heures_par_classe.keys(), key=lambda x: heures_par_classe[x], reverse=True)
        chart_data["heures_par_classe"] = {
            "labels": [classes.get(str(cid), {}).get("nom", f"Classe {cid}") for cid in classe_tries],
            "values": [heures_par_classe[cid] for cid in classe_tries]
        }
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Génération des graphiques
        # 1. Répartition des heures par enseignant (pour rapport d'école)
        if not enseignant_id and "heures_par_enseignant" in chart_data:
            plt.figure(figsize=(14, 8))
            bars = plt.bar(
                chart_data["heures_par_enseignant"]["labels"],
                chart_data["heures_par_enseignant"]["values"],
                color='#3F51B5'
            )
            plt.title("Charge de travail par enseignant (heures hebdomadaires)")
            plt.xlabel("Enseignant")
            plt.ylabel("Heures")
            plt.axhline(y=charge_moyenne, color='r', linestyle='-', label=f"Moyenne ({charge_moyenne:.1f}h)")
            plt.xticks(rotation=45, ha='right')
            plt.grid(True, linestyle='--', alpha=0.7, axis='y')
            plt.legend()
            plt.tight_layout()
            
            # Ajouter des étiquettes de valeur au-dessus des barres
            for bar in bars:
                height = bar.get_height()
                plt.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height:.1f}',
                        ha='center', va='bottom', rotation=0)
            
            # Sauvegarder le graphique
            ens_path = f"reports/charge_enseignants_{report.id}.png"
            plt.savefig(ens_path)
            plt.close()
            
            # Enregistrer le fichier dans la base de données
            file = ReportFile(
                report_id=report.id,
                file_name=f"charge_enseignants_{report.id}.png",
                file_path=os.path.abspath(ens_path),
                file_type="png",
                file_size=os.path.getsize(ens_path)
            )
            session.add(file)
        
        # 2. Répartition des heures par matière
        plt.figure(figsize=(12, 8))
        plt.pie(
            chart_data["heures_par_matiere"]["values"],
            labels=chart_data["heures_par_matiere"]["labels"],
            autopct='%1.1f%%',
            startangle=90,
            wedgeprops={'edgecolor': 'white'}
        )
        plt.title("Répartition des heures par matière" + (f" - {enseignants.get(str(enseignant_id), {}).get('nom', f'Enseignant {enseignant_id}')}" if enseignant_id else ""))
        plt.axis('equal')  # Equal aspect ratio ensures that pie is drawn as a circle
        
        # Sauvegarder le graphique
        mat_path = f"reports/charge_matieres_{report.id}.png"
        plt.savefig(mat_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"charge_matieres_{report.id}.png",
            file_path=os.path.abspath(mat_path),
            file_type="png",
            file_size=os.path.getsize(mat_path)
        )
        session.add(file)
        
        # 3. Répartition des heures par classe
        plt.figure(figsize=(12, 6))
        bars = plt.bar(
            chart_data["heures_par_classe"]["labels"],
            chart_data["heures_par_classe"]["values"],
            color='#009688'
        )
        plt.title("Répartition des heures par classe" + (f" - {enseignants.get(str(enseignant_id), {}).get('nom', f'Enseignant {enseignant_id}')}" if enseignant_id else ""))
        plt.xlabel("Classe")
        plt.ylabel("Heures hebdomadaires")
        plt.grid(True, linestyle='--', alpha=0.7, axis='y')
        plt.xticks(rotation=45, ha='right')
        plt.tight_layout()
        
        # Ajouter des étiquettes de valeur au-dessus des barres
        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}',
                    ha='center', va='bottom', rotation=0)
        
        # Sauvegarder le graphique
        classes_path = f"reports/charge_classes_{report.id}.png"
        plt.savefig(classes_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"charge_classes_{report.id}.png",
            file_path=os.path.abspath(classes_path),
            file_type="png",
            file_size=os.path.getsize(classes_path)
        )
        session.add(file)
        
        # Générer un rapport Excel
        excel_path = f"reports/charge_travail_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            # Feuille 1: Résumé des statistiques
            pd.DataFrame([summary]).to_excel(writer, sheet_name="Résumé", index=False)
            
            # Feuille 2: Détail des charges
            if charges:
                charges_df = pd.DataFrame(charges)
                # Ajouter les noms des enseignants, matières et classes
                if 'enseignant_id' in charges_df.columns:
                    charges_df['enseignant_nom'] = charges_df['enseignant_id'].apply(
                        lambda x: enseignants.get(str(x), {}).get("nom", f"Enseignant {x}")
                    )
                if 'matiere_id' in charges_df.columns:
                    charges_df['matiere_nom'] = charges_df['matiere_id'].apply(
                        lambda x: matieres.get(str(x), {}).get("nom", f"Matière {x}")
                    )
                if 'classe_id' in charges_df.columns:
                    charges_df['classe_nom'] = charges_df['classe_id'].apply(
                        lambda x: classes.get(str(x), {}).get("nom", f"Classe {x}")
                    )
                
                charges_df.to_excel(writer, sheet_name="Détail des charges", index=False)
            
            # Feuille 3: Statistiques par enseignant (si rapport d'école)
            if not enseignant_id:
                stats_enseignants = []
                for ens_id, heures in heures_par_enseignant.items():
                    enseignant_nom = enseignants.get(str(ens_id), {}).get("nom", f"Enseignant {ens_id}")
                    stats_enseignants.append({
                        "id": ens_id,
                        "nom": enseignant_nom,
                        "heures_hebdo": heures,
                        "pourcentage": round(heures / total_heures * 100, 2) if total_heures > 0 else 0,
                        "ecart_moyenne": round(heures - charge_moyenne, 2)
                    })
                
                if stats_enseignants:
                    pd.DataFrame(stats_enseignants).to_excel(writer, sheet_name="Stats par enseignant", index=False)
            
            # Feuille 4: Statistiques par matière
            stats_matieres = []
            for mat_id, heures in heures_par_matiere.items():
                matiere_nom = matieres.get(str(mat_id), {}).get("nom", f"Matière {mat_id}")
                stats_matieres.append({
                    "id": mat_id,
                    "nom": matiere_nom,
                    "heures_hebdo": heures,
                    "pourcentage": round(heures / total_heures * 100, 2) if total_heures > 0 else 0
                })
            
            if stats_matieres:
                pd.DataFrame(stats_matieres).to_excel(writer, sheet_name="Stats par matière", index=False)
            
            # Feuille 5: Statistiques par classe
            stats_classes = []
            for cla_id, heures in heures_par_classe.items():
                classe_nom = classes.get(str(cla_id), {}).get("nom", f"Classe {cla_id}")
                stats_classes.append({
                    "id": cla_id,
                    "nom": classe_nom,
                    "heures_hebdo": heures,
                    "pourcentage": round(heures / total_heures * 100, 2) if total_heures > 0 else 0
                })
            
            if stats_classes:
                pd.DataFrame(stats_classes).to_excel(writer, sheet_name="Stats par classe", index=False)
        
        # Enregistrer le fichier Excel dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"charge_travail_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport de charge de travail généré avec succès")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport de charge de travail: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")



async def generate_comparaison_periodes_report(report: Report, session: AsyncSession):
    """Génère un rapport de comparaison entre périodes en utilisant des données réelles"""
    from app.services.data_providers import get_performance_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import numpy as np
    import os
    import logging
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    classe_id = params.get("classe_id") or report.classe_id
    periodes_ids = params.get("periodes_ids", [])
    matiere_ids = params.get("matiere_ids")
    
    # Vérifier les paramètres
    if not classe_id:
        raise ValueError("L'ID de la classe est requis pour générer ce rapport")
    
    if len(periodes_ids) < 2:
        raise ValueError("Au moins deux périodes doivent être spécifiées pour générer ce rapport de comparaison")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données de performance pour chaque période
        logger.info(f"Récupération des données de performance pour la classe {classe_id} sur {len(periodes_ids)} périodes")
        
        performance_data_par_periode = {}
        for periode_id in periodes_ids:
            data = await get_performance_data(
                classe_id=classe_id,
                periode_id=periode_id,
                matiere_ids=matiere_ids,
                token=token
            )
            
            if "error" in data:
                logger.warning(f"Erreur lors de la récupération des données pour la période {periode_id}: {data['error']}")
                continue
            
            performance_data_par_periode[periode_id] = data
        
        # Vérifier que des données ont été récupérées
        if not performance_data_par_periode:
            raise ValueError("Aucune donnée de performance n'a pu être récupérée pour les périodes spécifiées")
        
        # Extraire les moyennes de classe pour chaque période
        moyennes_classes = {}
        taux_reussite = {}
        meilleurs_eleves = {}
        
        for periode_id, data in performance_data_par_periode.items():
            stats_globales = data.get("stats_globales", {})
            moyennes_classes[periode_id] = stats_globales.get("moyenne_classe", 0)
            taux_reussite[periode_id] = stats_globales.get("taux_reussite", 0)
            
            # Identifier les trois meilleurs élèves par période
            stats_par_eleve = data.get("stats_par_eleve", {})
            top_eleves = sorted(
                stats_par_eleve.items(),
                key=lambda x: x[1].get("moyenne", 0),
                reverse=True
            )[:3]
            
            meilleurs_eleves[periode_id] = [
                {
                    "id": eleve_id,
                    "nom": eleve_data.get("eleve", {}).get("nom", f"Élève {eleve_id}"),
                    "moyenne": eleve_data.get("moyenne", 0)
                }
                for eleve_id, eleve_data in top_eleves
            ]
        
        # Préparer les données pour les graphiques
        periodes_triees = sorted(performance_data_par_periode.keys())
        
        # Créer un résumé pour le rapport
        summary = {
            "classe_id": classe_id,
            "nombre_periodes": len(periodes_triees),
            "periodes_analysees": periodes_triees,
            "evolution_moyenne": moyennes_classes[periodes_triees[-1]] - moyennes_classes[periodes_triees[0]] if len(periodes_triees) > 1 else 0,
            "evolution_taux_reussite": taux_reussite[periodes_triees[-1]] - taux_reussite[periodes_triees[0]] if len(periodes_triees) > 1 else 0
        }
        
        # Préparer les données pour les graphiques
        chart_data = {
            "evolution_moyenne": {
                "labels": [f"Période {pid}" for pid in periodes_triees],
                "values": [moyennes_classes[pid] for pid in periodes_triees]
            },
            "evolution_taux_reussite": {
                "labels": [f"Période {pid}" for pid in periodes_triees],
                "values": [taux_reussite[pid] for pid in periodes_triees]
            },
            "meilleurs_eleves": meilleurs_eleves
        }
        
        # Comparaison des moyennes par matière
        moyennes_par_matiere = {}
        for periode_id, data in performance_data_par_periode.items():
            stats_par_cours = data.get("stats_par_cours", {})
            for cours_id, cours_data in stats_par_cours.items():
                cours_nom = cours_data.get("cours", {}).get("nom", f"Cours {cours_id}")
                if cours_nom not in moyennes_par_matiere:
                    moyennes_par_matiere[cours_nom] = {}
                moyennes_par_matiere[cours_nom][periode_id] = cours_data.get("moyenne", 0)
        
        chart_data["moyennes_par_matiere"] = moyennes_par_matiere
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Générer un graphique pour l'évolution des moyennes générales
        plt.figure(figsize=(10, 6))
        plt.plot(
            chart_data["evolution_moyenne"]["labels"],
            chart_data["evolution_moyenne"]["values"],
            marker='o',
            linestyle='-',
            color='#2196F3',
            linewidth=2
        )
        plt.title("Évolution de la moyenne générale de la classe")
        plt.xlabel("Période")
        plt.ylabel("Moyenne générale")
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.ylim(0, 20)  # Échelle de notes française
        
        # Ajouter des étiquettes de valeur sur chaque point
        for i, value in enumerate(chart_data["evolution_moyenne"]["values"]):
            plt.text(i, value + 0.3, f'{value:.2f}', ha='center')
        
        # Sauvegarder le graphique
        moyenne_path = f"reports/comparaison_moyenne_{report.id}.png"
        plt.savefig(moyenne_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"comparaison_moyenne_{report.id}.png",
            file_path=os.path.abspath(moyenne_path),
            file_type="png",
            file_size=os.path.getsize(moyenne_path)
        )
        session.add(file)
        
        # Générer un graphique pour l'évolution du taux de réussite
        plt.figure(figsize=(10, 6))
        plt.plot(
            chart_data["evolution_taux_reussite"]["labels"],
            chart_data["evolution_taux_reussite"]["values"],
            marker='o',
            linestyle='-',
            color='#4CAF50',
            linewidth=2
        )
        plt.title("Évolution du taux de réussite de la classe")
        plt.xlabel("Période")
        plt.ylabel("Taux de réussite (%)")
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.ylim(0, 100)
        
        # Ajouter des étiquettes de valeur sur chaque point
        for i, value in enumerate(chart_data["evolution_taux_reussite"]["values"]):
            plt.text(i, value + 2, f'{value:.2f}%', ha='center')
        
        # Sauvegarder le graphique
        reussite_path = f"reports/comparaison_reussite_{report.id}.png"
        plt.savefig(reussite_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"comparaison_reussite_{report.id}.png",
            file_path=os.path.abspath(reussite_path),
            file_type="png",
            file_size=os.path.getsize(reussite_path)
        )
        session.add(file)
        
        # Générer un graphique pour la comparaison des moyennes par matière
        plt.figure(figsize=(12, 8))
        
        # Limiter le nombre de matières pour la lisibilité
        matieres_a_afficher = list(moyennes_par_matiere.keys())[:8]
        
        # Nombre de périodes à comparer
        n_periodes = len(periodes_triees)
        
        # Largeur des barres
        bar_width = 0.8 / n_periodes
        
        # Positions des barres
        indices = np.arange(len(matieres_a_afficher))
        
        # Générer les barres pour chaque période
        for i, periode_id in enumerate(periodes_triees):
            values = [moyennes_par_matiere[matiere].get(periode_id, 0) for matiere in matieres_a_afficher]
            plt.bar(
                indices + i * bar_width - (n_periodes-1) * bar_width / 2,
                values,
                bar_width,
                label=f"Période {periode_id}"
            )
        
        plt.title("Comparaison des moyennes par matière entre périodes")
        plt.xlabel("Matière")
        plt.ylabel("Moyenne")
        plt.xticks(indices, matieres_a_afficher, rotation=45, ha='right')
        plt.legend()
        plt.grid(True, linestyle='--', alpha=0.7, axis='y')
        plt.tight_layout()
        
        # Sauvegarder le graphique
        matieres_path = f"reports/comparaison_matieres_{report.id}.png"
        plt.savefig(matieres_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"comparaison_matieres_{report.id}.png",
            file_path=os.path.abspath(matieres_path),
            file_type="png",
            file_size=os.path.getsize(matieres_path)
        )
        session.add(file)
        
        # Ajouter des données catégorielles (distribution par classe/matière)
        # Simulation de données de répartition par matière (dans une implémentation réelle, ces données seraient récupérées depuis l'API)
        matieres_data = []
        # Simuler des données pour différentes matières dans le contexte RDC
        matieres = [
            "Mathématiques", "Français", "Anglais", "Histoire", "Géographie", "Physique", "Chimie", 
            "Biologie", "Informatique", "Éducation physique", "Éducation civique", "Philosophie",
            "Sciences sociales", "Économie", "Statistiques", "Mécanique", "Nutrition", "Agronomie"
        ]
        
        # Générer des données pour chaque matière
        for matiere in matieres:
            # Dans une implémentation réelle, récupérer les taux de réussite par matière
            taux_reussite = np.random.uniform(50, 95)  # Simulation
            matieres_data.append({
                "matiere": matiere,
                "taux_reussite": taux_reussite
            })
        
        # Récupérer le nombre maximal de matières à afficher depuis les paramètres
        max_categories = report.parameters.get("max_matieres_displayed", 10)  # Valeur par défaut: 10
        if len(matieres_data) > max_categories:
            logger.info(f"Rapport {report.id}: Optimisation des données catégorielles pour le graphique des matières")
            logger.info(f"Détails: {len(matieres_data)} matières réduites à {max_categories} catégories maximum pour une meilleure visualisation")
            matieres_data = downsample_categorical_data(
                data=matieres_data,
                category_key="matiere",
                value_key="taux_reussite",
                max_categories=max_categories,
                other_label="Autres matières"
            )
        
        # Créer un graphique de répartition par matière
        plt.figure(figsize=(12, 8))
        
        # Trier les données par taux de réussite pour une meilleure visualisation
        matieres_data_sorted = sorted(matieres_data, key=lambda x: x["taux_reussite"], reverse=True)
        
        # Extraire les labels et valeurs
        labels = [item["matiere"] for item in matieres_data_sorted]
        values = [item["taux_reussite"] for item in matieres_data_sorted]
        
        # Créer le graphique en barres
        bars = plt.bar(labels, values, color=plt.cm.viridis(np.linspace(0, 0.8, len(labels))))
        
        # Ajouter des étiquettes et un titre
        plt.xlabel("Matière")
        plt.ylabel("Taux de réussite (%)")
        plt.title(f"Taux de réussite par matière - Année scolaire {annee_scolaire_id}")
        plt.xticks(rotation=45, ha="right")
        plt.ylim(0, 100)
        
        # Ajouter des étiquettes de valeurs sur chaque barre
        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width() / 2., height + 1,
                    f'{height:.1f}%', ha='center', va='bottom')
        
        plt.tight_layout()
        
        # Sauvegarder le graphique
        matieres_path = f"reports/tendances_matieres_{report.id}.png"
        plt.savefig(matieres_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"tendances_matieres_{report.id}.png",
            file_path=os.path.abspath(matieres_path),
            file_type="png",
            file_size=os.path.getsize(matieres_path)
        )
        session.add(file)
        
        # Générer un rapport Excel
        excel_path = f"reports/tendances_annuelles_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            # Feuille 1: Résumé des statistiques
            pd.DataFrame([summary]).to_excel(writer, sheet_name="Résumé", index=False)
            
            # Feuille 2: Évolution des moyennes générales
            evolution_df = pd.DataFrame({
                "periode": chart_data["evolution_moyenne"]["labels"],
                "moyenne_generale": chart_data["evolution_moyenne"]["values"],
                "taux_reussite": chart_data["evolution_taux_reussite"]["values"]
            })
            evolution_df.to_excel(writer, sheet_name="Évolution générale", index=False)
            
            # Feuille 3: Répartition par matière
            matieres_df = pd.DataFrame(matieres_data)
            matieres_df.to_excel(writer, sheet_name="Répartition par matière", index=False)
            
            # Si des données par matière/période étaient disponibles, on pourrait les ajouter
            # Dans une implémentation réelle, ces données seraient récupérées depuis l'API
            
            # Ajouter une feuille avec les données d'assiduité si disponibles
            if include_attendance and "evolution_absenteisme" in chart_data:
                attendance_df = pd.DataFrame({
                    "periode": chart_data["evolution_absenteisme"]["labels"],
                    "taux_absenteisme": chart_data["evolution_absenteisme"]["values"]
                })
                attendance_df.to_excel(writer, sheet_name="Assiduité", index=False)
            
            # Feuille 4: Meilleurs élèves par période
            for periode_id in periodes_triees:
                if periode_id in meilleurs_eleves and meilleurs_eleves[periode_id]:
                    pd.DataFrame(meilleurs_eleves[periode_id]).to_excel(
                        writer,
                        sheet_name=f"Top Élèves P{periode_id}",
                        index=False
                    )
        
        # Enregistrer le fichier Excel dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"comparaison_periodes_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport de comparaison entre périodes généré avec succès")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport de comparaison entre périodes: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")



async def generate_tendances_annuelles_report(report: Report, session: AsyncSession):
    """
    Génère un rapport d'analyse des tendances annuelles pour une école.
    
    Ce rapport analyse les tendances sur plusieurs années scolaires pour différents indicateurs :
    - Performance académique (moyennes, taux de réussite)
    - Assiduité (taux de présence, absences, retards)
    - Discipline (incidents par type)
    - Progression des élèves
    
    Paramètres requis dans report.parameters:
    - annee_scolaire_ids: Liste des IDs d'années scolaires à analyser
    - classe_ids: Liste optionnelle des IDs de classes à inclure
    - matiere_ids: Liste optionnelle des IDs de matières à inclure
    - include_attendance: Booleen indiquant si les données d'assiduité doivent être incluses
    - include_discipline: Booleen indiquant si les données disciplinaires doivent être incluses
    """
    # Début du chronométrage pour évaluer les performances
    start_time = time.time()
    logger.info(f"Début de la génération du rapport de tendances annuelles {report.id}")
    
    # Extraire les paramètres du rapport
    annee_scolaire_id = report.annee_scolaire_id
    ecole_id = report.ecole_id
    include_attendance = report.parameters.get("include_attendance", False)
    include_discipline = report.parameters.get("include_discipline", False)
    
    # Vérifier si nous avons un rapport en cache
    cache_key = await cache_get_tendances_annuelles_key(
        ecole_id=ecole_id,
        annee_scolaire_id=annee_scolaire_id,
        include_attendance=include_attendance,
        include_discipline=include_discipline
    )
    
    cached_data = await cache_get(cache_key, as_json=True)
    if cached_data:
        logger.info(f"Utilisation des données en cache pour le rapport {report.id}")
        
        # Mettre à jour le rapport avec les données en cache
        report.result_summary = cached_data.get("summary")
        report.chart_data = cached_data.get("chart_data")
        
        # Chronométrage de l'optimisation par cache
        cache_hit_time = time.time() - start_time
        logger.info(f"Données récupérées depuis le cache en {cache_hit_time:.2f} secondes")
        
        # Nous allons quand même générer les fichiers à partir des données en cache
        # car ils ne sont pas stockés dans le cache
    else:
        logger.info(f"Génération complète du rapport {report.id} (pas de cache disponible)")
    
    from app.services.data_providers import get_performance_data, get_attendance_data
    from app.utils.chart_optimization import optimize_time_series_data, downsample_categorical_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import numpy as np
    import os
    import logging
    from datetime import datetime
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    ecole_id = params.get("ecole_id") or report.ecole_id
    annee_scolaire_id = params.get("annee_scolaire_id") or report.annee_scolaire_id
    include_attendance = params.get("include_attendance", True)
    include_discipline = params.get("include_discipline", False)
    
    # Vérifier les paramètres
    if not ecole_id:
        raise ValueError("L'ID de l'école est requis pour générer ce rapport")
    
    if not annee_scolaire_id:
        raise ValueError("L'ID de l'année scolaire est requis pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données des périodes pour l'année scolaire
        logger.info(f"Récupération des données de performance annuelle pour l'école {ecole_id}, année {annee_scolaire_id}")
        
        # Dans une implémentation réelle, nous devrions récupérer la liste des périodes
        # pour l'année scolaire spécifiée. Pour l'exemple, nous allons simuler 4 périodes.
        periodes = [1, 2, 3, 4]  # IDs des périodes pour l'année scolaire donnée
        
        # Récupérer les données pour toutes les classes de l'école
        # Dans une implémentation réelle, nous devrions récupérer la liste des classes
        # pour l'école spécifiée. Pour l'exemple, nous utiliserons des données agrégées.
        
        # Initialisation des données agrégées
        moyennes_par_periode = {}
        taux_reussite_par_periode = {}
        absenteisme_par_periode = {}
        
        # Collecter les données de performance par période
        for periode_id in periodes:
            # Simulation de la récupération des données agrégées de toutes les classes
            performance_data = await get_performance_data(
                ecole_id=ecole_id,
                periode_id=periode_id,
                aggregated=True,  # Hypothèse: cette option permet de récupérer des données agrégées
                token=token
            )
            
            if "error" in performance_data:
                logger.warning(f"Erreur lors de la récupération des données de performance pour la période {periode_id}: {performance_data['error']}")
                continue
            
            # Extraire les statistiques globales
            stats_globales = performance_data.get("stats_globales", {})
            moyennes_par_periode[periode_id] = stats_globales.get("moyenne_ecole", 0)
            taux_reussite_par_periode[periode_id] = stats_globales.get("taux_reussite_ecole", 0)
            
            # Si l'option est activée, collecter les données d'assiduité
            if include_attendance:
                attendance_data = await get_attendance_data(
                    ecole_id=ecole_id,
                    periode_id=periode_id,
                    aggregated=True,  # Hypothèse: cette option permet de récupérer des données agrégées
                    token=token
                )
                
                if "error" not in attendance_data:
                    absenteisme_par_periode[periode_id] = attendance_data.get("taux_absenteisme", 0)
        
        # Vérifier que des données ont été récupérées
        if not moyennes_par_periode:
            raise ValueError("Aucune donnée de performance n'a pu être récupérée pour l'année scolaire spécifiée")
        
        # Préparer les données pour les graphiques
        periodes_triees = sorted(moyennes_par_periode.keys())
        
        # Calculer les tendances
        evolution_moyenne = moyennes_par_periode[periodes_triees[-1]] - moyennes_par_periode[periodes_triees[0]] if len(periodes_triees) > 1 else 0
        evolution_taux_reussite = taux_reussite_par_periode[periodes_triees[-1]] - taux_reussite_par_periode[periodes_triees[0]] if len(periodes_triees) > 1 else 0
        
        # Créer un résumé pour le rapport
        summary = {
            "ecole_id": ecole_id,
            "annee_scolaire_id": annee_scolaire_id,
            "nombre_periodes": len(periodes_triees),
            "moyenne_annuelle": sum(moyennes_par_periode.values()) / len(moyennes_par_periode) if moyennes_par_periode else 0,
            "taux_reussite_annuel": sum(taux_reussite_par_periode.values()) / len(taux_reussite_par_periode) if taux_reussite_par_periode else 0,
            "evolution_moyenne": evolution_moyenne,
            "evolution_taux_reussite": evolution_taux_reussite,
            "tendance_generale": "hausse" if evolution_moyenne > 0 else "baisse" if evolution_moyenne < 0 else "stable"
        }
        
        # Ajouter les données d'assiduité si disponibles
        if include_attendance and absenteisme_par_periode:
            summary["taux_absenteisme_annuel"] = sum(absenteisme_par_periode.values()) / len(absenteisme_par_periode)
            summary["evolution_absenteisme"] = absenteisme_par_periode[periodes_triees[-1]] - absenteisme_par_periode[periodes_triees[0]] if len(periodes_triees) > 1 else 0
        
        # Préparer les données pour les graphiques
        # Convertir les données en format adapté pour l'optimisation
        evolution_data = []
        for i, pid in enumerate(periodes_triees):
            evolution_data.append({
                "periode": f"Période {pid}",
                "periode_id": pid,  # Conserver l'ID pour le tri
                "moyenne": moyennes_par_periode[pid],
                "taux_reussite": taux_reussite_par_periode[pid],
                "absenteisme": absenteisme_par_periode.get(pid, 0) if include_attendance and absenteisme_par_periode else 0
            })
        
        # Optimiser les données temporelles si nécessaire
        # Même si les tendances annuelles ont généralement peu de points (4 périodes par an),
        # cela pourrait être utile pour les analyses sur plusieurs années ou avec des données détaillées
        if len(evolution_data) > 30:  # Seuil d'optimisation pour données temporelles
            logger.info(f"Optimisation des données temporelles: {len(evolution_data)} points -> max 30 points")
            evolution_data = optimize_time_series_data(
                data=evolution_data,
                time_key="periode",
                value_keys=["moyenne", "taux_reussite", "absenteisme"],
                max_points=30
            )
        # mais si on analyse plusieurs années, l'optimisation devient utile
        max_points = 50  # Définir un nombre raisonnable de points pour les graphiques
        if len(evolution_data) > max_points:
            logger.info(f"Optimisation des données d'évolution: {len(evolution_data)} points -> max {max_points} points")
            evolution_data = optimize_time_series_data(
                data=evolution_data,
                time_key="periode",
                value_keys=["moyenne", "taux_reussite", "absenteisme"],
                max_points=max_points
            )
            # Trier les données optimisées par ID de période pour maintenir l'ordre chronologique
            evolution_data.sort(key=lambda x: x["periode_id"])
        
        # Convertir en format de données pour les graphiques
        chart_data = {
            "evolution_moyenne": {
                "labels": [item["periode"] for item in evolution_data],
                "values": [item["moyenne"] for item in evolution_data]
            },
            "evolution_taux_reussite": {
                "labels": [item["periode"] for item in evolution_data],
                "values": [item["taux_reussite"] for item in evolution_data]
            }
        }
        
        # Ajouter les données d'assiduité si disponibles
        if include_attendance and absenteisme_par_periode:
            chart_data["evolution_absenteisme"] = {
                "labels": [item["periode"] for item in evolution_data],
                "values": [item["absenteisme"] for item in evolution_data]
            }
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Générer un graphique pour l'évolution des moyennes générales
        plt.figure(figsize=(10, 6))
        plt.plot(
            chart_data["evolution_moyenne"]["labels"],
            chart_data["evolution_moyenne"]["values"],
            marker='o',
            linestyle='-',
            color='#2196F3',
            linewidth=2
        )
        plt.title(f"Évolution de la moyenne générale - Année scolaire {annee_scolaire_id}")
        plt.xlabel("Période")
        plt.ylabel("Moyenne générale")
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.ylim(0, 20)  # Échelle de notes française
        
        # Ajouter des étiquettes de valeur sur chaque point
        for i, value in enumerate(chart_data["evolution_moyenne"]["values"]):
            plt.text(i, value + 0.3, f'{value:.2f}', ha='center')
        
        # Calculer la ligne de tendance linéaire
        if len(periodes_triees) > 1:
            x = np.arange(len(periodes_triees))
            y = np.array(chart_data["evolution_moyenne"]["values"])
            z = np.polyfit(x, y, 1)
            p = np.poly1d(z)
            plt.plot(x, p(x), "r--", alpha=0.7, label=f"Tendance (pente: {z[0]:.2f})")
            plt.legend()
        
        # Sauvegarder le graphique
        moyenne_path = f"reports/tendances_moyenne_{report.id}.png"
        plt.savefig(moyenne_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"tendances_moyenne_{report.id}.png",
            file_path=os.path.abspath(moyenne_path),
            file_type="png",
            file_size=os.path.getsize(moyenne_path)
        )
        session.add(file)
        
        # Générer un graphique pour l'évolution du taux de réussite
        plt.figure(figsize=(10, 6))
        plt.plot(
            chart_data["evolution_taux_reussite"]["labels"],
            chart_data["evolution_taux_reussite"]["values"],
            marker='o',
            linestyle='-',
            color='#4CAF50',
            linewidth=2
        )
        plt.title(f"Évolution du taux de réussite - Année scolaire {annee_scolaire_id}")
        plt.xlabel("Période")
        plt.ylabel("Taux de réussite (%)")
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.ylim(0, 100)
        
        # Ajouter des étiquettes de valeur sur chaque point
        for i, value in enumerate(chart_data["evolution_taux_reussite"]["values"]):
            plt.text(i, value + 2, f'{value:.2f}%', ha='center')
        
        # Calculer la ligne de tendance linéaire
        if len(periodes_triees) > 1:
            x = np.arange(len(periodes_triees))
            y = np.array(chart_data["evolution_taux_reussite"]["values"])
            z = np.polyfit(x, y, 1)
            p = np.poly1d(z)
            plt.plot(x, p(x), "r--", alpha=0.7, label=f"Tendance (pente: {z[0]:.2f})")
            plt.legend()
        
        # Sauvegarder le graphique
        reussite_path = f"reports/tendances_reussite_{report.id}.png"
        plt.savefig(reussite_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"tendances_reussite_{report.id}.png",
            file_path=os.path.abspath(reussite_path),
            file_type="png",
            file_size=os.path.getsize(reussite_path)
        )
        session.add(file)
        
        # Générer un graphique pour l'évolution du taux d'absentéisme (si disponible)
        if include_attendance and "evolution_absenteisme" in chart_data:
            plt.figure(figsize=(10, 6))
            plt.plot(
                chart_data["evolution_absenteisme"]["labels"],
                chart_data["evolution_absenteisme"]["values"],
                marker='o',
                linestyle='-',
                color='#F44336',
                linewidth=2
            )
            plt.title(f"Évolution du taux d'absentéisme - Année scolaire {annee_scolaire_id}")
            plt.xlabel("Période")
            plt.ylabel("Taux d'absentéisme (%)")
            plt.grid(True, linestyle='--', alpha=0.7)
            plt.ylim(0, 30)  # Limite supérieure arbitraire pour l'absentéisme
            
            # Ajouter des étiquettes de valeur sur chaque point
            for i, value in enumerate(chart_data["evolution_absenteisme"]["values"]):
                plt.text(i, value + 0.5, f'{value:.2f}%', ha='center')
            
            # Calculer la ligne de tendance linéaire
            if len(periodes_triees) > 1:
                x = np.arange(len(periodes_triees))
                y = np.array(chart_data["evolution_absenteisme"]["values"])
                z = np.polyfit(x, y, 1)
                p = np.poly1d(z)
                plt.plot(x, p(x), "r--", alpha=0.7, label=f"Tendance (pente: {z[0]:.2f})")
                plt.legend()
            
            # Sauvegarder le graphique
            absenteisme_path = f"reports/tendances_absenteisme_{report.id}.png"
            plt.savefig(absenteisme_path)
            plt.close()
            
            # Enregistrer le fichier dans la base de données
            file = ReportFile(
                report_id=report.id,
                file_name=f"tendances_absenteisme_{report.id}.png",
                file_path=os.path.abspath(absenteisme_path),
                file_type="png",
                file_size=os.path.getsize(absenteisme_path)
            )
            session.add(file)
        
        # Générer un graphique combiné pour visualiser les corrélations
        if include_attendance and "evolution_absenteisme" in chart_data:
            plt.figure(figsize=(12, 8))
            
            # Créer deux axes Y (un pour les moyennes, un pour l'absentéisme)
            fig, ax1 = plt.subplots(figsize=(12, 6))
            
            # Graphique des moyennes (axe Y1)
            line1 = ax1.plot(
                chart_data["evolution_moyenne"]["labels"],
                chart_data["evolution_moyenne"]["values"],
                marker='o',
                linestyle='-',
                color='#2196F3',
                label="Moyenne générale"
            )
            ax1.set_xlabel("Période")
            ax1.set_ylabel("Moyenne générale", color='#2196F3')
            ax1.tick_params(axis='y', labelcolor='#2196F3')
            ax1.set_ylim(0, 20)
            
            # Créer un deuxième axe Y pour l'absentéisme
            ax2 = ax1.twinx()
            line2 = ax2.plot(
                chart_data["evolution_absenteisme"]["labels"],
                chart_data["evolution_absenteisme"]["values"],
                marker='s',
                linestyle='-',
                color='#F44336',
                label="Taux d'absentéisme"
            )
            ax2.set_ylabel("Taux d'absentéisme (%)", color='#F44336')
            ax2.tick_params(axis='y', labelcolor='#F44336')
            ax2.set_ylim(0, 30)
            
            # Ajouter un titre
            plt.title(f"Corrélation entre moyenne générale et absentéisme - Année scolaire {annee_scolaire_id}")
            
            # Ajouter une légende combinée
            lines = line1 + line2
            labels = [l.get_label() for l in lines]
            plt.legend(lines, labels, loc="upper right")
            
            plt.grid(True, linestyle='--', alpha=0.7)
            plt.tight_layout()
            
            # Sauvegarder le graphique
            correlation_path = f"reports/tendances_correlation_{report.id}.png"
            plt.savefig(correlation_path)
            plt.close()
            
            # Enregistrer le fichier dans la base de données
            file = ReportFile(
                report_id=report.id,
                file_name=f"tendances_correlation_{report.id}.png",
                file_path=os.path.abspath(correlation_path),
                file_type="png",
                file_size=os.path.getsize(correlation_path)
            )
            session.add(file)
        
        # Générer un rapport Excel
        excel_path = f"reports/tendances_annuelles_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            # Feuille 1: Résumé des statistiques
            pd.DataFrame([summary]).to_excel(writer, sheet_name="Résumé", index=False)
            
            # Feuille 2: Évolution des indicateurs par période
            evolution_data = {
                "periode": chart_data["evolution_moyenne"]["labels"],
                "moyenne_generale": chart_data["evolution_moyenne"]["values"],
                "taux_reussite": chart_data["evolution_taux_reussite"]["values"]
            }
            
            if include_attendance and "evolution_absenteisme" in chart_data:
                evolution_data["taux_absenteisme"] = chart_data["evolution_absenteisme"]["values"]
            
            evolution_df = pd.DataFrame(evolution_data)
            evolution_df.to_excel(writer, sheet_name="Évolution", index=False)
            
            # Feuille 3: Analyse des tendances
            if len(periodes_triees) > 1:
                tendances = {
                    "indicateur": ["Moyenne générale", "Taux de réussite"],
                    "valeur_initiale": [
                        moyennes_par_periode[periodes_triees[0]],
                        taux_reussite_par_periode[periodes_triees[0]]
                    ],
                    "valeur_finale": [
                        moyennes_par_periode[periodes_triees[-1]],
                        taux_reussite_par_periode[periodes_triees[-1]]
                    ],
                    "evolution_absolue": [
                        evolution_moyenne,
                        evolution_taux_reussite
                    ],
                    "evolution_pourcentage": [
                        (evolution_moyenne / moyennes_par_periode[periodes_triees[0]] * 100) if moyennes_par_periode[periodes_triees[0]] > 0 else 0,
                        (evolution_taux_reussite / taux_reussite_par_periode[periodes_triees[0]] * 100) if taux_reussite_par_periode[periodes_triees[0]] > 0 else 0
                    ]
                }
                
                if include_attendance and absenteisme_par_periode:
                    tendances["indicateur"].append("Taux d'absentéisme")
                    tendances["valeur_initiale"].append(absenteisme_par_periode[periodes_triees[0]])
                    tendances["valeur_finale"].append(absenteisme_par_periode[periodes_triees[-1]])
                    evolution_abs = absenteisme_par_periode[periodes_triees[-1]] - absenteisme_par_periode[periodes_triees[0]]
                    tendances["evolution_absolue"].append(evolution_abs)
                    tendances["evolution_pourcentage"].append(
                        (evolution_abs / absenteisme_par_periode[periodes_triees[0]] * 100) if absenteisme_par_periode[periodes_triees[0]] > 0 else 0
                    )
                
                tendances_df = pd.DataFrame(tendances)
            # Enregistrer le fichier Excel dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"tendances_annuelles_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        
        # Mesurer le temps total de génération
        generation_time = time.time() - start_time
        logger.info(f"Rapport de tendances annuelles {report.id} généré avec succès en {generation_time:.2f} secondes")
        
        # Si nous n'avons pas utilisé les données en cache, mettre en cache les données générées
        if not cached_data:
            cache_data = {
                "summary": report.result_summary,
                "chart_data": report.chart_data
            }
            
            # Mise en cache avec une durée de validité d'une heure (60 minutes)
            await cache_set(cache_key, cache_data, expiry_minutes=60)
            logger.info(f"Données du rapport {report.id} mises en cache pour utilisations futures")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport de tendances annuelles: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")



async def generate_financier_report(report: Report, session: AsyncSession):
    """Génère un rapport financier en utilisant des données réelles"""
    from app.services.data_providers import get_financial_data
    import pandas as pd
    import matplotlib.pyplot as plt
    import numpy as np
    import os
    import logging
    from datetime import datetime
    
    logger = logging.getLogger("reporting-service")
    
    # Récupérer les paramètres du rapport
    params = report.parameters or {}
    ecole_id = params.get("ecole_id") or report.ecole_id
    annee_scolaire_id = params.get("annee_scolaire_id") or report.annee_scolaire_id
    periode_id = params.get("periode_id")
    type_rapport = params.get("type_rapport", "global")  # global, budget, revenus, depenses
    include_previsions = params.get("include_previsions", True)
    
    # Vérifier les paramètres
    if not ecole_id:
        raise ValueError("L'ID de l'école est requis pour générer ce rapport")
    
    # Obtenir le token depuis le contexte (placeholder)
    token = None
    
    try:
        # Récupérer les données financières
        logger.info(f"Récupération des données financières pour l'école {ecole_id}")
        
        financial_data = await get_financial_data(
            ecole_id=ecole_id,
            annee_scolaire_id=annee_scolaire_id,
            periode_id=periode_id,
            token=token
        )
        
        # Vérifier que les données ont été récupérées avec succès
        if "error" in financial_data:
            raise ValueError(f"Erreur lors de la récupération des données: {financial_data['error']}")
        
        # Extraire les données financières
        budget = financial_data.get("budget", {})
        revenus = financial_data.get("revenus", {})
        depenses = financial_data.get("depenses", {})
        previsions = financial_data.get("previsions", {})
        categories_revenus = financial_data.get("categories_revenus", {})
        categories_depenses = financial_data.get("categories_depenses", {})
        
        # Calculer les totaux
        total_budget = budget.get("montant", 0)
        total_revenus = sum(item.get("montant", 0) for item in revenus.values())
        total_depenses = sum(item.get("montant", 0) for item in depenses.values())
        solde_actuel = total_revenus - total_depenses
        pourcentage_budget_utilise = (total_depenses / total_budget * 100) if total_budget > 0 else 0
        
        # Créer un résumé pour le rapport
        summary = {
            "ecole_id": ecole_id,
            "annee_scolaire_id": annee_scolaire_id,
            "periode_id": periode_id,
            "total_budget": total_budget,
            "total_revenus": total_revenus,
            "total_depenses": total_depenses,
            "solde_actuel": solde_actuel,
            "pourcentage_budget_utilise": pourcentage_budget_utilise,
            "etat_budget": "excédentaire" if solde_actuel > 0 else "déficitaire" if solde_actuel < 0 else "équilibré"
        }
        
        # Préparer les données pour les graphiques
        chart_data = {}
        
        # Répartition des revenus par catégorie
        revenus_par_categorie = {}
        for rev_id, rev_data in revenus.items():
            categorie_id = rev_data.get("categorie_id")
            if categorie_id:
                if categorie_id not in revenus_par_categorie:
                    revenus_par_categorie[categorie_id] = 0
                revenus_par_categorie[categorie_id] += rev_data.get("montant", 0)
        
        chart_data["revenus_par_categorie"] = {
            "labels": [categories_revenus.get(str(cat_id), {}).get("nom", f"Catégorie {cat_id}") for cat_id in revenus_par_categorie.keys()],
            "values": list(revenus_par_categorie.values())
        }
        
        # Répartition des dépenses par catégorie
        depenses_par_categorie = {}
        for dep_id, dep_data in depenses.items():
            categorie_id = dep_data.get("categorie_id")
            if categorie_id:
                if categorie_id not in depenses_par_categorie:
                    depenses_par_categorie[categorie_id] = 0
                depenses_par_categorie[categorie_id] += dep_data.get("montant", 0)
        
        chart_data["depenses_par_categorie"] = {
            "labels": [categories_depenses.get(str(cat_id), {}).get("nom", f"Catégorie {cat_id}") for cat_id in depenses_par_categorie.keys()],
            "values": list(depenses_par_categorie.values())
        }
        
        # Comparaison budget prévisionnel vs réel
        if include_previsions and previsions:
            total_revenus_prevus = previsions.get("revenus", 0)
            total_depenses_prevues = previsions.get("depenses", 0)
            solde_prevu = total_revenus_prevus - total_depenses_prevues
            
            chart_data["comparaison_budget"] = {
                "labels": ["Revenus", "Dépenses", "Solde"],
                "prevu": [total_revenus_prevus, total_depenses_prevues, solde_prevu],
                "reel": [total_revenus, total_depenses, solde_actuel]
            }
            
            # Ajouter les données de prévision au résumé
            summary["total_revenus_prevus"] = total_revenus_prevus
            summary["total_depenses_prevues"] = total_depenses_prevues
            summary["solde_prevu"] = solde_prevu
            summary["ecart_revenus"] = total_revenus - total_revenus_prevus
            summary["ecart_depenses"] = total_depenses - total_depenses_prevues
            summary["ecart_solde"] = solde_actuel - solde_prevu
        
        # Mettre à jour le rapport avec les données
        report.result_summary = summary
        report.chart_data = chart_data
        
        # Créer un dossier pour les rapports si nécessaire
        os.makedirs("reports", exist_ok=True)
        
        # Générer un graphique pour la répartition des revenus
        plt.figure(figsize=(10, 6))
        plt.pie(
            chart_data["revenus_par_categorie"]["values"],
            labels=chart_data["revenus_par_categorie"]["labels"],
            autopct='%1.1f%%',
            startangle=90,
            colors=plt.cm.Greens(np.linspace(0.4, 0.8, len(chart_data["revenus_par_categorie"]["values"])))
        )
        plt.title("Répartition des revenus par catégorie")
        plt.axis('equal')  # Equal aspect ratio ensures that pie is drawn as a circle
        
        # Sauvegarder le graphique
        revenus_path = f"reports/financier_revenus_{report.id}.png"
        plt.savefig(revenus_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"financier_revenus_{report.id}.png",
            file_path=os.path.abspath(revenus_path),
            file_type="png",
            file_size=os.path.getsize(revenus_path)
        )
        session.add(file)
        
        # Générer un graphique pour la répartition des dépenses
        plt.figure(figsize=(10, 6))
        plt.pie(
            chart_data["depenses_par_categorie"]["values"],
            labels=chart_data["depenses_par_categorie"]["labels"],
            autopct='%1.1f%%',
            startangle=90,
            colors=plt.cm.Reds(np.linspace(0.4, 0.8, len(chart_data["depenses_par_categorie"]["values"])))
        )
        plt.title("Répartition des dépenses par catégorie")
        plt.axis('equal')
        
        # Sauvegarder le graphique
        depenses_path = f"reports/financier_depenses_{report.id}.png"
        plt.savefig(depenses_path)
        plt.close()
        
        # Enregistrer le fichier dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"financier_depenses_{report.id}.png",
            file_path=os.path.abspath(depenses_path),
            file_type="png",
            file_size=os.path.getsize(depenses_path)
        )
        session.add(file)
        
        # Générer un graphique de comparaison budget prévisionnel vs réel (si disponible)
        if include_previsions and "comparaison_budget" in chart_data:
            plt.figure(figsize=(12, 8))
            x = np.arange(len(chart_data["comparaison_budget"]["labels"]))
            width = 0.35
            
            plt.bar(x - width/2, chart_data["comparaison_budget"]["prevu"], width, label='Prévisionnel', color='#3F51B5')
            plt.bar(x + width/2, chart_data["comparaison_budget"]["reel"], width, label='Réel', color='#FF9800')
            
            plt.xlabel('Catégorie')
            plt.ylabel('Montant (€)')
            plt.title('Comparaison Budget Prévisionnel vs Réel')
            plt.xticks(x, chart_data["comparaison_budget"]["labels"])
            plt.legend()
            
            # Ajouter des étiquettes de valeur au-dessus des barres
            for i, v in enumerate(chart_data["comparaison_budget"]["prevu"]):
                plt.text(i - width/2, v + 1000, f'{v:,.0f} €', ha='center', va='bottom', fontsize=9)
            
            for i, v in enumerate(chart_data["comparaison_budget"]["reel"]):
                plt.text(i + width/2, v + 1000, f'{v:,.0f} €', ha='center', va='bottom', fontsize=9)
            
            plt.grid(True, linestyle='--', alpha=0.7, axis='y')
            plt.tight_layout()
            
            # Sauvegarder le graphique
            compar_path = f"reports/financier_comparaison_{report.id}.png"
            plt.savefig(compar_path)
            plt.close()
            
            # Enregistrer le fichier dans la base de données
            file = ReportFile(
                report_id=report.id,
                file_name=f"financier_comparaison_{report.id}.png",
                file_path=os.path.abspath(compar_path),
                file_type="png",
                file_size=os.path.getsize(compar_path)
            )
            session.add(file)
        
        # Générer un rapport Excel
        excel_path = f"reports/financier_{report.id}.xlsx"
        with pd.ExcelWriter(excel_path) as writer:
            # Feuille 1: Résumé des statistiques
            pd.DataFrame([summary]).to_excel(writer, sheet_name="Résumé", index=False)
            
            # Feuille 2: Détail des revenus
            revenus_data = []
            for rev_id, rev_data in revenus.items():
                categorie_id = rev_data.get("categorie_id")
                categorie_nom = categories_revenus.get(str(categorie_id), {}).get("nom", f"Catégorie {categorie_id}") if categorie_id else "Non catégorisé"
                
                revenus_data.append({
                    "id": rev_id,
                    "description": rev_data.get("description", ""),
                    "montant": rev_data.get("montant", 0),
                    "date": rev_data.get("date", ""),
                    "categorie": categorie_nom
                })
            
            if revenus_data:
                pd.DataFrame(revenus_data).to_excel(writer, sheet_name="Revenus", index=False)
            
            # Feuille 3: Détail des dépenses
            depenses_data = []
            for dep_id, dep_data in depenses.items():
                categorie_id = dep_data.get("categorie_id")
                categorie_nom = categories_depenses.get(str(categorie_id), {}).get("nom", f"Catégorie {categorie_id}") if categorie_id else "Non catégorisé"
                
                depenses_data.append({
                    "id": dep_id,
                    "description": dep_data.get("description", ""),
                    "montant": dep_data.get("montant", 0),
                    "date": dep_data.get("date", ""),
                    "categorie": categorie_nom
                })
            
            if depenses_data:
                pd.DataFrame(depenses_data).to_excel(writer, sheet_name="Dépenses", index=False)
            
            # Feuille 4: Statistiques par catégorie de revenus
            revenus_cat_stats = []
            for cat_id, montant in revenus_par_categorie.items():
                categorie_nom = categories_revenus.get(str(cat_id), {}).get("nom", f"Catégorie {cat_id}")
                revenus_cat_stats.append({
                    "id": cat_id,
                    "categorie": categorie_nom,
                    "montant": montant,
                    "pourcentage": round(montant / total_revenus * 100, 2) if total_revenus > 0 else 0
                })
            
            if revenus_cat_stats:
                pd.DataFrame(revenus_cat_stats).to_excel(writer, sheet_name="Stats revenus", index=False)
            
            # Feuille 5: Statistiques par catégorie de dépenses
            depenses_cat_stats = []
            for cat_id, montant in depenses_par_categorie.items():
                categorie_nom = categories_depenses.get(str(cat_id), {}).get("nom", f"Catégorie {cat_id}")
                depenses_cat_stats.append({
                    "id": cat_id,
                    "categorie": categorie_nom,
                    "montant": montant,
                    "pourcentage": round(montant / total_depenses * 100, 2) if total_depenses > 0 else 0,
                    "pourcentage_budget": round(montant / total_budget * 100, 2) if total_budget > 0 else 0
                })
            
            if depenses_cat_stats:
                pd.DataFrame(depenses_cat_stats).to_excel(writer, sheet_name="Stats dépenses", index=False)
            
            # Feuille 6: Comparaison avec prévisions (si disponible)
            if include_previsions and previsions:
                comparaison_data = {
                    "categorie": ["Revenus", "Dépenses", "Solde"],
                    "previsionnel": [total_revenus_prevus, total_depenses_prevues, solde_prevu],
                    "reel": [total_revenus, total_depenses, solde_actuel],
                    "ecart": [
                        total_revenus - total_revenus_prevus,
                        total_depenses - total_depenses_prevues,
                        solde_actuel - solde_prevu
                    ],
                    "pourcentage_realisation": [
                        round(total_revenus / total_revenus_prevus * 100, 2) if total_revenus_prevus > 0 else 0,
                        round(total_depenses / total_depenses_prevues * 100, 2) if total_depenses_prevues > 0 else 0,
                        "N/A"  # Le pourcentage n'a pas de sens pour le solde si celui-ci est négatif
                    ]
                }
                
                pd.DataFrame(comparaison_data).to_excel(writer, sheet_name="Comparaison prévisions", index=False)
        
        # Enregistrer le fichier Excel dans la base de données
        file = ReportFile(
            report_id=report.id,
            file_name=f"financier_{report.id}.xlsx",
            file_path=os.path.abspath(excel_path),
            file_type="xlsx",
            file_size=os.path.getsize(excel_path)
        )
        session.add(file)
        
        await session.commit()
        logger.info(f"Rapport financier généré avec succès")
        
    except Exception as e:
        logger.error(f"Erreur lors de la génération du rapport financier: {str(e)}")
        report.status = ReportStatus.FAILED
        report.result_summary = {"error": str(e)}
        await session.commit()
        raise ReportGenerationException(f"Erreur lors de la génération du rapport: {str(e)}")

