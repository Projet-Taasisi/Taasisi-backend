"""Services pour collecter des donnu00e9es depuis les autres microservices"""

import logging
from typing import Dict, List, Any, Optional, Union
from datetime import datetime, timedelta
import json

from app.core.config import settings
from app.utils.service_client import (
    user_service, student_service, grading_service,
    attendance_service, schedule_service, financial_service
)
from app.exceptions import ServiceUnavailableException, CacheException
from app.utils.cache import (
    cache_get, cache_set, 
    cache_get_performance_data_key,
    cache_get_attendance_data_key,
    cache_get_discipline_data_key,
    cache_get_teacher_workload_key,
    cache_get_financial_data_key,
    cache_get_student_data_key,
    cache_get_class_data_key,
    cache_get_user_data_key
)

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)


async def get_school_info(ecole_id: int, token: Optional[str] = None) -> Dict[str, Any]:
    """Ru00e9cupu00e8re les informations d'une u00e9cole depuis le service d'u00e9coles"""
    try:
        return await user_service.get(f"ecoles/{ecole_id}", token)
    except Exception as e:
        logger.error(f"Error fetching school info for ID {ecole_id}: {str(e)}")
        return {
            "id": ecole_id,
            "nom": "Information non disponible",
            "province": "Information non disponible",
            "adresse": "Information non disponible",
            "error": str(e)
        }


async def get_academic_years(ecole_id: int, token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les annu00e9es scolaires d'une u00e9cole depuis le service de calendrier"""
    try:
        response = await schedule_service.get(f"annees-scolaires?ecole_id={ecole_id}", token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching academic years for school ID {ecole_id}: {str(e)}")
        return []


async def get_periods(annee_scolaire_id: int, token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les pu00e9riodes d'une annu00e9e scolaire depuis le service de calendrier"""
    try:
        response = await schedule_service.get(f"periodes?annee_scolaire_id={annee_scolaire_id}", token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching periods for academic year ID {annee_scolaire_id}: {str(e)}")
        return []


async def get_classes(ecole_id: int, annee_scolaire_id: Optional[int] = None, token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les classes d'une u00e9cole depuis le service des u00e9tudiants"""
    try:
        endpoint = f"classes?ecole_id={ecole_id}"
        if annee_scolaire_id:
            endpoint += f"&annee_scolaire_id={annee_scolaire_id}"
        
        response = await student_service.get(endpoint, token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching classes for school ID {ecole_id}: {str(e)}")
        return []


async def get_students(classe_id: Optional[int] = None, ecole_id: Optional[int] = None, token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les u00e9lu00e8ves d'une classe ou d'une u00e9cole depuis le service des u00e9tudiants"""
    try:
        endpoint = "eleves?"
        if classe_id:
            endpoint += f"classe_id={classe_id}"
        elif ecole_id:
            endpoint += f"ecole_id={ecole_id}"
        else:
            return []
        
        response = await student_service.get(endpoint, token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching students: {str(e)}")
        return []


async def get_teachers(ecole_id: int, token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les enseignants d'une u00e9cole depuis le service des utilisateurs"""
    try:
        response = await user_service.get(f"users?role=ROLE_ENSEIGNANT&ecole_id={ecole_id}", token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching teachers for school ID {ecole_id}: {str(e)}")
        return []


async def get_courses(classe_id: Optional[int] = None, enseignant_id: Optional[int] = None, token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les cours d'une classe ou d'un enseignant depuis le service des u00e9valuations"""
    try:
        endpoint = "cours?"
        if classe_id:
            endpoint += f"classe_id={classe_id}"
        elif enseignant_id:
            endpoint += f"enseignant_id={enseignant_id}"
        else:
            return []
        
        response = await grading_service.get(endpoint, token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching courses: {str(e)}")
        return []


async def get_grades(classe_id: Optional[int] = None, 
                    eleve_id: Optional[int] = None, 
                    cours_id: Optional[int] = None, 
                    periode_id: Optional[int] = None,
                    token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les notes depuis le service des u00e9valuations"""
    try:
        endpoint = "notes?"
        params = []
        
        if classe_id:
            params.append(f"classe_id={classe_id}")
        if eleve_id:
            params.append(f"eleve_id={eleve_id}")
        if cours_id:
            params.append(f"cours_id={cours_id}")
        if periode_id:
            params.append(f"periode_id={periode_id}")
        
        if not params:
            return []
        
        endpoint += "&".join(params)
        response = await grading_service.get(endpoint, token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching grades: {str(e)}")
        return []


async def get_attendance(classe_id: Optional[int] = None, 
                        eleve_id: Optional[int] = None, 
                        start_date: Optional[datetime] = None, 
                        end_date: Optional[datetime] = None,
                        token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les pru00e9sences depuis le service de pru00e9sence"""
    try:
        endpoint = "presences?"
        params = []
        
        if classe_id:
            params.append(f"classe_id={classe_id}")
        if eleve_id:
            params.append(f"eleve_id={eleve_id}")
        if start_date:
            params.append(f"date_debut={start_date.strftime('%Y-%m-%d')}")
        if end_date:
            params.append(f"date_fin={end_date.strftime('%Y-%m-%d')}")
        
        if not params:
            return []
        
        endpoint += "&".join(params)
        response = await attendance_service.get(endpoint, token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching attendance data: {str(e)}")
        return []


async def get_discipline_incidents(classe_id: Optional[int] = None, 
                                  eleve_id: Optional[int] = None, 
                                  start_date: Optional[datetime] = None, 
                                  end_date: Optional[datetime] = None,
                                  token: Optional[str] = None) -> List[Dict[str, Any]]:
    """Ru00e9cupu00e8re les incidents disciplinaires depuis le service de discipline"""
    try:
        endpoint = "incidents?"
        params = []
        
        if classe_id:
            params.append(f"classe_id={classe_id}")
        if eleve_id:
            params.append(f"eleve_id={eleve_id}")
        if start_date:
            params.append(f"date_debut={start_date.strftime('%Y-%m-%d')}")
        if end_date:
            params.append(f"date_fin={end_date.strftime('%Y-%m-%d')}")
        
        if not params:
            return []
        
        endpoint += "&".join(params)
        response = await attendance_service.get(endpoint, token)
        return response.get("items", [])
    except Exception as e:
        logger.error(f"Error fetching discipline incidents: {str(e)}")
        return []


async def get_teacher_workload(enseignant_id: int, 
                              periode_id: Optional[int] = None,
                              token: Optional[str] = None) -> Dict[str, Any]:
    """Ru00e9cupu00e8re la charge de travail d'un enseignant"""
    try:
        # Ru00e9cupu00e9rer les cours de l'enseignant
        cours = await get_courses(enseignant_id=enseignant_id, token=token)
        
        # Ru00e9cupu00e9rer les horaires de l'enseignant
        horaires = []
        try:
            response = await schedule_service.get(f"horaires?enseignant_id={enseignant_id}", token)
            horaires = response.get("items", [])
        except Exception as e:
            logger.error(f"Error fetching schedules for teacher ID {enseignant_id}: {str(e)}")
        
        # Calculer les heures d'enseignement par semaine
        heures_par_semaine = len(horaires)
        
        # Ru00e9cupu00e9rer le nombre d'u00e9valuations cru00e9u00e9es par l'enseignant
        evaluations = []
        try:
            response = await grading_service.get(f"evaluations?enseignant_id={enseignant_id}" + 
                                               (f"&periode_id={periode_id}" if periode_id else ""), token)
            evaluations = response.get("items", [])
        except Exception as e:
            logger.error(f"Error fetching evaluations for teacher ID {enseignant_id}: {str(e)}")
        
        # Calculer la charge de travail
        return {
            "enseignant_id": enseignant_id,
            "nombre_cours": len(cours),
            "heures_par_semaine": heures_par_semaine,
            "nombre_evaluations": len(evaluations),
            "classes": list(set([c.get("classe_id") for c in cours if "classe_id" in c])),
            "eleves": sum([c.get("nombre_eleves", 0) for c in cours if "nombre_eleves" in c])
        }
    except Exception as e:
        logger.error(f"Error calculating teacher workload for ID {enseignant_id}: {str(e)}")
        return {
            "enseignant_id": enseignant_id,
            "error": str(e)
        }


async def get_financial_data(ecole_id: int, 
                            start_date: Optional[datetime] = None, 
                            end_date: Optional[datetime] = None,
                            classe_ids: Optional[List[int]] = None,
                            token: Optional[str] = None) -> Dict[str, Any]:
    """Ru00e9cupu00e8re les donnu00e9es financiu00e8res depuis le service de comptabilitu00e9"""
    try:
        endpoint = f"finances/summary?ecole_id={ecole_id}"
        
        if start_date:
            endpoint += f"&date_debut={start_date.strftime('%Y-%m-%d')}"
        if end_date:
            endpoint += f"&date_fin={end_date.strftime('%Y-%m-%d')}"
        if classe_ids:
            endpoint += f"&classe_ids={','.join(map(str, classe_ids))}"
        
        return await user_service.get(endpoint, token)
    except Exception as e:
        logger.error(f"Error fetching financial data for school ID {ecole_id}: {str(e)}")
        return {
            "ecole_id": ecole_id,
            "error": str(e)
        }


async def get_performance_data(
    classe_id: int, 
    periode_id: Optional[int] = None,
    matiere_ids: Optional[List[int]] = None,
    token: Optional[str] = None,
    use_cache: bool = True
) -> Dict[str, Any]:
    """
    Récupère et analyse les données de performance d'une classe.
    
    Args:
        classe_id: ID de la classe
        periode_id: ID de la période (optionnel)
        matiere_ids: Liste d'IDs de matières à inclure (optionnel)
        token: Token d'authentification (optionnel)
        use_cache: Utiliser le cache si disponible (défaut: True)
    
    Returns:
        Dictionnaire contenant les données de performance analysées
    """
    try:
        # Vérifier le cache si demandé
        if use_cache:
            cache_key = await cache_get_performance_data_key(classe_id, periode_id or 0)
            cached_data = await cache_get(cache_key, as_json=True)
            if cached_data:
                logger.info(f"Performance data retrieved from cache for class {classe_id}")
                # Si des filtres spécifiques sont demandés mais pas dans le cache, on les applique manuellement
                if matiere_ids and "courses" in cached_data:
                    for section in ["student_performances", "course_performances", "summary"]:
                        if section in cached_data:
                            filtered_data = {k: v for k, v in cached_data[section].items() 
                                            if int(k.split('_')[-1]) in matiere_ids}
                            cached_data[section] = filtered_data
                return cached_data
                
        # 1. Récupérer les élèves de la classe
        students = await get_students(classe_id=classe_id, token=token)
        if not students:
            return {"error": "Aucun élève trouvé pour cette classe"}
        
        # 2. Récupérer les cours de la classe
        courses = await get_courses(classe_id=classe_id, token=token)
        if not courses:
            return {"error": "Aucun cours trouvé pour cette classe"}
        
        # Filtrer les cours par matière si spécifié
        if matiere_ids:
            courses = [c for c in courses if c.get("matiere_id") in matiere_ids]
        
        # Récupérer les notes pour chaque cours
        resultats = {}
        for c in courses:
            notes = await get_grades(
                classe_id=classe_id, 
                cours_id=c.get("id"), 
                periode_id=periode_id,
                token=token
            )
            resultats[c.get("id")] = {
                "cours": c,
                "notes": notes
            }
        
        # Calculer les statistiques par cours
        stats_par_cours = {}
        for cours_id, data in resultats.items():
            notes_values = [n.get("valeur", 0) for n in data["notes"] if "valeur" in n]
            if notes_values:
                stats_par_cours[cours_id] = {
                    "cours": data["cours"],
                    "moyenne": sum(notes_values) / len(notes_values),
                    "max": max(notes_values) if notes_values else 0,
                    "min": min(notes_values) if notes_values else 0,
                    "nombre_notes": len(notes_values),
                    "taux_reussite": sum(1 for n in notes_values if n >= 10) / len(notes_values) * 100 if notes_values else 0
                }
            else:
                stats_par_cours[cours_id] = {
                    "cours": data["cours"],
                    "moyenne": 0,
                    "max": 0,
                    "min": 0,
                    "nombre_notes": 0,
                    "taux_reussite": 0
                }
        
        # Calculer les statistiques par élève
        stats_par_eleve = {}
        for eleve in students:
            eleve_id = eleve.get("id")
            notes_eleve = []
            for data in resultats.values():
                for note in data["notes"]:
                    if note.get("eleve_id") == eleve_id:
                        notes_eleve.append(note)
            
            if notes_eleve:
                valeurs = [n.get("valeur", 0) for n in notes_eleve if "valeur" in n]
                stats_par_eleve[eleve_id] = {
                    "eleve": eleve,
                    "moyenne": sum(valeurs) / len(valeurs) if valeurs else 0,
                    "notes": notes_eleve
                }
            else:
                stats_par_eleve[eleve_id] = {
                    "eleve": eleve,
                    "moyenne": 0,
                    "notes": []
                }
        
        # Calculer le classement des élèves
        classement = sorted(
            [(eleve_id, data["moyenne"]) for eleve_id, data in stats_par_eleve.items()],
            key=lambda x: x[1],
            reverse=True
        )
        
        # Ajouter le rang au dictionnaire stats_par_eleve
        for i, (eleve_id, _) in enumerate(classement):
            stats_par_eleve[eleve_id]["rang"] = i + 1
        
        # Résultats finaux
        result = {
            "classe_id": classe_id,
            "periode_id": periode_id,
            "nombre_eleves": len(students),
            "nombre_cours": len(courses),
            "stats_globales": {
                "moyenne_classe": sum(s["moyenne"] for s in stats_par_eleve.values()) / len(stats_par_eleve) if stats_par_eleve else 0,
                "taux_reussite": sum(1 for s in stats_par_eleve.values() if s["moyenne"] >= 10) / len(stats_par_eleve) * 100 if stats_par_eleve else 0
            },
            "stats_par_cours": stats_par_cours,
            "stats_par_eleve": stats_par_eleve
        }
        
        # Mettre en cache le résultat pour une utilisation future
        if use_cache:
            cache_key = await cache_get_performance_data_key(classe_id, periode_id or 0)
            # Définir une durée de cache plus longue pour les données historiques (périodes passées)
            # qui ne changeront probablement plus
            expiry = 60 * 24  # 24 heures pour les périodes historiques
            await cache_set(cache_key, result, expiry_minutes=expiry)
            logger.info(f"Performance data cached for class {classe_id}")
        
        return result
    except Exception as e:
        logger.error(f"Error analyzing performance data for class {classe_id}: {str(e)}")
        return {"error": str(e)}


async def get_progression_data(
    eleve_id: int, 
    periode_ids: List[int],
    matiere_ids: Optional[List[int]] = None,
    token: Optional[str] = None,
    use_cache: bool = True
) -> Dict[str, Any]:
    """
    Récupère et analyse la progression d'un élève sur plusieurs périodes.
    
    Args:
        eleve_id: ID de l'élève
        periode_ids: Liste des IDs de périodes à comparer
        matiere_ids: Liste d'IDs de matières à inclure (optionnel)
        token: Token d'authentification (optionnel)
        use_cache: Utiliser le cache si disponible (défaut: True)
    
    Returns:
        Dictionnaire contenant les données de progression analysées
    """
    try:
        if not periode_ids or len(periode_ids) < 2:
            return {"error": "Au moins deux périodes sont nécessaires pour analyser la progression"}
            
        # Générer une clé de cache unique basée sur l'élève et les périodes
        # L'ordre des périodes est important, donc on les trie
        periodes_key = "-".join([str(p) for p in sorted(periode_ids)])
        matiere_key = "-".join([str(m) for m in sorted(matiere_ids)]) if matiere_ids else "all"
        cache_key = f"progression:{eleve_id}:{periodes_key}:{matiere_key}"
        
        # Vérifier le cache si demandé
        if use_cache:
            cached_data = await cache_get(cache_key, as_json=True)
            if cached_data:
                logger.info(f"Progression data retrieved from cache for student {eleve_id}")
                return cached_data
        
        # 1. Récupérer les informations de l'élève
        student_info = await student_service.get(f"eleves/{eleve_id}", token)
        if not student_info or "error" in student_info:
            return {"error": "Information de l'élève non disponible"}
            
        classe_id = student_info.get("classe_id")
        if not classe_id:
            return {"error": "Classe de l'élève non disponible"}
            
        # 2. Récupérer les informations de la classe
        classe_info = await student_service.get(f"classes/{classe_id}", token)
        if not classe_info or "error" in classe_info:
            return {"error": "Information de la classe non disponible"}

        # 3. Récupérer les cours de la classe
        courses = await get_courses(classe_id=classe_id, token=token)
        if not courses:
            return {"error": "Aucun cours trouvé pour cette classe"}
            
        # Filtrer les cours par matière si spécifié
        if matiere_ids:
            courses = [c for c in courses if c.get("matiere_id") in matiere_ids]
        
        # Récupérer les notes par période
        progression = {}
        for periode_id in periode_ids:
            # Récupérer la période
            periode = {"id": periode_id, "nom": f"Période {periode_id}"}
            
            # Récupérer les notes de l'élève pour cette période
            notes = await get_grades(eleve_id=eleve_id, periode_id=periode_id, token=token)
            
            # Organiser les notes par cours
            notes_par_cours = {}
            for note in notes:
                cours_id = note.get("cours_id")
                if cours_id not in notes_par_cours:
                    notes_par_cours[cours_id] = []
                notes_par_cours[cours_id].append(note)
            
            # Calculer les moyennes par cours
            moyennes = {}
            for cours_id, notes_cours in notes_par_cours.items():
                valeurs = [n.get("valeur", 0) for n in notes_cours if "valeur" in n]
                if valeurs:
                    cours_info = next((c for c in courses if c.get("id") == cours_id), {"id": cours_id, "nom": f"Cours {cours_id}"})
                    moyennes[cours_id] = {
                        "cours": cours_info,
                        "moyenne": sum(valeurs) / len(valeurs),
                        "nombre_notes": len(valeurs)
                    }
            
            # Calcul de la moyenne générale pour la période
            moyenne_generale = 0
            if moyennes:
                moyenne_generale = sum(m["moyenne"] for m in moyennes.values()) / len(moyennes)
            
            # Stocker les données de cette période
            progression[periode_id] = {
                "periode": periode,
                "moyennes_par_cours": moyennes,
                "moyenne_generale": moyenne_generale,
                "rang": 0  # Sera calculé plus tard si besoin
            }
        
        # Résultats finaux
        return {
            "eleve_id": eleve_id,
            "eleve": student_info,
            "progression": progression,
            "tendance": [progression[p_id]["moyenne_generale"] for p_id in periode_ids if p_id in progression]
        }
    except Exception as e:
        logger.error(f"Error calculating progression data for student ID {eleve_id}: {str(e)}")
        return {
            "eleve_id": eleve_id,
            "error": str(e)
        }


async def get_attendance_analysis(
    classe_id: Optional[int] = None, 
    eleve_id: Optional[int] = None, 
    start_date: datetime = None, 
    end_date: datetime = None,
    group_by: str = "day",
    token: Optional[str] = None,
    use_cache: bool = True
) -> Dict[str, Any]:
    """
    Analyse les données de présence pour une classe ou un élève.
    
    Args:
        classe_id: ID de la classe (optionnel)
        eleve_id: ID de l'élève (optionnel)
        start_date: Date de début de la période d'analyse
        end_date: Date de fin de la période d'analyse
        group_by: Groupement des données (day, week, month)
        token: Token d'authentification (optionnel)
        use_cache: Utiliser le cache si disponible (défaut: True)
    
    Returns:
        Dictionnaire contenant les données d'assiduité analysées
    """
    # Vérification des paramètres obligatoires
    if not classe_id and not eleve_id:
        return {"error": "Classe ID ou Eleve ID doit être fourni"}
        
    # Utiliser les dates par défaut si non spécifiées
    if not start_date:
        start_date = datetime.now() - timedelta(days=30)  # 30 derniers jours
    if not end_date:
        end_date = datetime.now()
        
    try:
        # Variables pour stockage des informations
        ecole_id = 0  # Initialiser à une valeur par défaut
        classe_info = None
        student_info = None
        
        # Récupérer l'ID de l'école pour une clé de cache plus précise
        if classe_id:
            classe_info = await student_service.get(f"classes/{classe_id}", token)
            if classe_info and "ecole_id" in classe_info:
                ecole_id = classe_info["ecole_id"]
        elif eleve_id:
            student_info = await student_service.get(f"eleves/{eleve_id}", token)
            if student_info and "classe_id" in student_info:
                classe_info = await student_service.get(f"classes/{student_info['classe_id']}", token)
                if classe_info and "ecole_id" in classe_info:
                    ecole_id = classe_info["ecole_id"]
                    
        # Générer une clé de cache unique
        date_key = f"{start_date.strftime('%Y%m%d')}-{end_date.strftime('%Y%m%d')}"
        cache_key = await cache_get_attendance_data_key(
            ecole_id, 
            0,  # pas de période spécifique
            date_key, 
            f"{'class' if classe_id else 'student'}-{classe_id or eleve_id}-{group_by}"
        )
        
        # Vérifier le cache si demandé
        if use_cache:
            cached_data = await cache_get(cache_key, as_json=True)
            if cached_data:
                logger.info(
                    f"Attendance data retrieved from cache for "
                    f"{('class ' + str(classe_id)) if classe_id else ('student ' + str(eleve_id))}"
                )
                return cached_data
        # Récupérer les données de présence
        presences = await get_attendance(
            classe_id=classe_id, 
            eleve_id=eleve_id, 
            start_date=start_date, 
            end_date=end_date,
            token=token
        )
        
        # Si aucune donnée n'est disponible
        if not presences:
            return {
                "classe_id": classe_id,
                "eleve_id": eleve_id,
                "date_debut": start_date.isoformat(),
                "date_fin": end_date.isoformat(),
                "groupe_par": group_by,
                "donnees": [],
                "stats": {
                    "total_jours": (end_date - start_date).days,
                    "present": 0,
                    "absent": 0,
                    "retard": 0,
                    "taux_presence": 0
                }
            }
        
        # Grouper les données selon le paramètre group_by
        grouped_data = {}
        
        for presence in presences:
            date_str = presence.get("date", "")
            if not date_str:
                continue
            
            try:
                date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                
                if group_by == "day":
                    key = date.strftime("%Y-%m-%d")
                elif group_by == "week":
                    key = f"{date.year}-W{date.isocalendar()[1]}"
                elif group_by == "month":
                    key = date.strftime("%Y-%m")
                else:  # Valeur par défaut: jour
                    key = date.strftime("%Y-%m-%d")
                
                if key not in grouped_data:
                    grouped_data[key] = {
                        "periode": key,
                        "present": 0,
                        "absent": 0,
                        "retard": 0,
                        "total": 0
                    }
                
                status = presence.get("statut", "").lower()
                grouped_data[key]["total"] += 1
                
                if status == "present":
                    grouped_data[key]["present"] += 1
                elif status == "absent":
                    grouped_data[key]["absent"] += 1
                elif status == "retard":
                    grouped_data[key]["retard"] += 1
            
            except (ValueError, TypeError) as e:
                logger.error(f"Error parsing date {date_str}: {str(e)}")
        
        # Convertir le dictionnaire en liste et trier par période
        data_list = list(grouped_data.values())
        data_list.sort(key=lambda x: x["periode"])
        
        # Calculer les statistiques globales
        total_present = sum(d["present"] for d in data_list)
        total_absent = sum(d["absent"] for d in data_list)
        total_retard = sum(d["retard"] for d in data_list)
        total_all = total_present + total_absent + total_retard
        
        # Résultats finaux
        result = {
            "classe_id": classe_id,
            "eleve_id": eleve_id,
            "date_debut": start_date.isoformat(),
            "date_fin": end_date.isoformat(),
            "groupe_par": group_by,
            "donnees": data_list,
            "stats": {
                "total_jours": (end_date - start_date).days,
                "present": total_present,
                "absent": total_absent,
                "retard": total_retard,
                "taux_presence": (total_present / total_all * 100) if total_all > 0 else 0
            }
        }
        
        # Mettre en cache le résultat pour une utilisation future
        if use_cache:
            # Les données d'assiduité récentes peuvent changer, donc durée plus courte
            # Déterminer si les données sont récentes ou historiques
            now = datetime.now()
            is_recent = (now - end_date).days < 7  # Moins d'une semaine
            
            expiry = 60 * 2 if is_recent else 60 * 24  # 2 heures pour données récentes, 24h pour historiques
            await cache_set(cache_key, result, expiry_minutes=expiry)
            logger.info(
                f"Attendance data cached for "
                f"{('class ' + str(classe_id)) if classe_id else ('student ' + str(eleve_id))}"
            )
        
        return result
    except Exception as e:
        target_type = "class" if classe_id else "student"
        target_id = classe_id or eleve_id
        logger.error(f"Error analyzing attendance for {target_type} {target_id}: {str(e)}")
        return {
            "classe_id": classe_id,
            "eleve_id": eleve_id,
            "date_debut": start_date.isoformat() if start_date else None,
            "date_fin": end_date.isoformat() if end_date else None,
            "error": str(e)
        }
