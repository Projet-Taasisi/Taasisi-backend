import asyncio
import logging
import time
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.reports import Report, ReportStatus, ReportType
from app.routers.reports import (
    generate_performance_classe_report,
    generate_progression_eleve_report,
    generate_assiduite_report,
    generate_discipline_report,
    generate_charge_travail_enseignant_report,
    generate_comparaison_periodes_report,
    generate_tendances_annuelles_report,
    generate_financier_report
)

# Configurer le logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_reports")


async def test_rapport(rapport_type, params, description):
    """Teste un type de rapport spécifique avec des paramètres donnés"""
    logger.info(f"Test du rapport {rapport_type}: {description}")
    start_time = time.time()
    
    async for session in get_db():
        # Créer un rapport de test
        report = Report(
            title=f"Test {rapport_type} - {datetime.now().isoformat()}",
            description=description,
            report_type=rapport_type,
            status=ReportStatus.PENDING,
            ecole_id=params.get("ecole_id", 1),
            annee_scolaire_id=params.get("annee_scolaire_id"),
            periode_id=params.get("periode_id"),
            periode_type=params.get("periode_type"),
            classe_id=params.get("classe_id"),
            eleve_id=params.get("eleve_id"),
            enseignant_id=params.get("enseignant_id"),
            cours_id=params.get("cours_id"),
            parameters=params,
            created_by=1  # ID utilisateur de test
        )
        
        session.add(report)
        await session.commit()
        await session.refresh(report)
        
        try:
            # Générer le rapport selon son type
            if rapport_type == ReportType.PERFORMANCE_CLASSE:
                await generate_performance_classe_report(report, session)
            elif rapport_type == ReportType.PROGRESSION_ELEVE:
                await generate_progression_eleve_report(report, session)
            elif rapport_type == ReportType.ASSIDUITE:
                await generate_assiduite_report(report, session)
            elif rapport_type == ReportType.DISCIPLINE:
                await generate_discipline_report(report, session)
            elif rapport_type == ReportType.CHARGE_TRAVAIL_ENSEIGNANT:
                await generate_charge_travail_enseignant_report(report, session)
            elif rapport_type == ReportType.COMPARAISON_PERIODES:
                await generate_comparaison_periodes_report(report, session)
            elif rapport_type == ReportType.TENDANCES_ANNUELLES:
                await generate_tendances_annuelles_report(report, session)
            elif rapport_type == ReportType.FINANCIER:
                await generate_financier_report(report, session)
            
            # Vérifier le résultat
            if report.status == ReportStatus.COMPLETED:
                elapsed = time.time() - start_time
                logger.info(f"✅ Test réussi en {elapsed:.2f} secondes")
                
                # Vérifier les fichiers générés
                stmt = select(ReportFile).where(ReportFile.report_id == report.id)
                result = await session.execute(stmt)
                files = result.scalars().all()
                file_count = len(files)
                logger.info(f"   {file_count} fichiers générés")
                
                # Vérifier le résumé des résultats
                if report.result_summary:
                    logger.info(f"   Résumé: {report.result_summary}")
                
                return True, report.id, elapsed
            else:
                logger.error(f"❌ Test échoué: statut final {report.status}")
                return False, report.id, time.time() - start_time
                
        except Exception as e:
            logger.error(f"❌ Exception lors du test: {str(e)}")
            return False, None, time.time() - start_time


async def run_all_tests():
    """Exécute tous les tests de rapports"""
    results = []
    
    # Test rapport de tendances annuelles
    result1 = await test_rapport(
        ReportType.TENDANCES_ANNUELLES,
        {
            "ecole_id": 1,
            "annee_scolaire_id": 2023,
            "include_attendance": True,
            "include_discipline": True,
            "max_matieres_displayed": 8
        },
        "Tendances annuelles avec données d'assiduité et discipline"
    )
    results.append(result1)
    
    # Test rapport de performance classe
    result2 = await test_rapport(
        ReportType.PERFORMANCE_CLASSE,
        {
            "classe_id": 101,
            "periode_id": 1,
            "include_trend": True
        },
        "Performance classe avec tendances"
    )
    results.append(result2)
    
    # Test rapport d'assiduité
    result3 = await test_rapport(
        ReportType.ASSIDUITE,
        {
            "classe_id": 102,
            "start_date": datetime.now().isoformat(),
            "end_date": (datetime.now() + timedelta(days=30)).isoformat(),
            "include_details": True
        },
        "Assiduité d'une classe sur 30 jours"
    )
    results.append(result3)
    
    # Test rapport de discipline
    result4 = await test_rapport(
        ReportType.DISCIPLINE,
        {
            "ecole_id": 1,
            "date_debut": datetime.now().isoformat(),
            "date_fin": (datetime.now() + timedelta(days=90)).isoformat()
        },
        "Discipline sur un trimestre"
    )
    results.append(result4)
    
    # Test rapport de charge de travail enseignant
    result5 = await test_rapport(
        ReportType.CHARGE_TRAVAIL_ENSEIGNANT,
        {
            "enseignant_id": 201,
            "annee_scolaire_id": 2023,
            "include_details": True
        },
        "Charge de travail enseignant détaillée"
    )
    results.append(result5)
    
    # Afficher un résumé des résultats
    logger.info("\n===== RÉSUMÉ DES TESTS =====")
    
    success_count = sum(1 for r in results if r[0])
    total_count = len(results)
    success_rate = (success_count / total_count) * 100 if total_count > 0 else 0
    
    logger.info(f"Tests réussis: {success_count}/{total_count} ({success_rate:.1f}%)")
    
    # Afficher le temps moyen d'exécution pour les tests réussis
    successful_times = [r[2] for r in results if r[0]]
    if successful_times:
        avg_time = sum(successful_times) / len(successful_times)
        logger.info(f"Temps moyen d'exécution des tests réussis: {avg_time:.2f} secondes")
    
    # Afficher les rapports échoués
    failed_tests = [r for r in results if not r[0]]
    if failed_tests:
        logger.info("Tests échoués:")
        for i, test in enumerate(failed_tests):
            logger.info(f"  {i+1}. ID: {test[1] or 'N/A'}, Temps: {test[2]:.2f}s")


if __name__ == "__main__":
    asyncio.run(run_all_tests())
