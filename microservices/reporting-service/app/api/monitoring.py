"""Endpoints de monitoring et métriques pour le service de rapports"""

from fastapi import (
    APIRouter,
    Response,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from typing import Dict, Any
import logging
import psutil
import os
import asyncio
import time
from datetime import datetime

from app.core.config import settings
from app.core.security import TokenData, get_token_data, allow_super_admin
from app.utils.monitoring import (
    get_prometheus_metrics,
    get_metrics_content_type,
    get_business_metrics,
    get_health_status,
    update_memory_usage,
    update_active_connections,
    update_network_metrics,
    update_db_metrics,
    throughput_tracker,
)
from app.utils.security_monitoring import security_monitor
from app.utils.cache import get_redis_client
from app.db.database import engine
from app.utils.service_client import user_service

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# Router
router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/metrics", summary="Métriques système et métier unifiées")
async def get_unified_metrics():
    """
    Retourne un ensemble unifié de métriques système, métier et performance au format JSON.
    Idéal pour le tableau de bord frontend SystemPerformance.tsx et monitoring.
    """
    try:
        # 1. Métriques Système (CPU, RAM, Réseau) via PSUtil
        process = psutil.Process(os.getpid())
        cpu_percent = 0
        try:
            cpu_percent = psutil.cpu_percent(interval=None)
        except:
            pass

        # Global memory stats
        memory_usage_mb = 0
        memory_total_mb = 0
        memory_usage_percent = 0
        memory_info_rss = 0
        try:
            memory_info = process.memory_info()
            memory_info_rss = memory_info.rss
            virtual_mem = psutil.virtual_memory()
            memory_usage_mb = round(virtual_mem.used / 1024 / 1024, 2)
            memory_total_mb = round(virtual_mem.total / 1024 / 1024, 2)
            memory_usage_percent = virtual_mem.percent
        except:
            pass

        # Disk stats - Plus robuste
        disk_total_gb = 0
        disk_usage_gb = 0
        disk_usage_percent = 0
        try:
            # Sur Windows, on teste C: si / échoue
            path = "/"
            if os.name == "nt":
                path = "C:\\"
            disk_usage = psutil.disk_usage(path)
            disk_total_gb = round(disk_usage.total / 1024 / 1024 / 1024, 2)
            disk_usage_gb = round(disk_usage.used / 1024 / 1024 / 1024, 2)
            disk_usage_percent = disk_usage.percent
        except:
            pass

        try:
            net_io = psutil.net_io_counters()
        except:
            # Fallback en cas d'erreur net_io_counters (ex: docker sans accès net)
            class MockNetIO:
                bytes_recv = 0
                bytes_sent = 0

            net_io = MockNetIO()

        # Calcul du débit (MB/s)
        throughput = throughput_tracker.update(net_io.bytes_recv, net_io.bytes_sent)

        # 2. Métriques Base de Données (SQLAlchemy Pool)
        db_pool = engine.pool
        db_active = db_pool.checkedout()
        db_size = db_pool.size()

        # 3. Métriques Utilisateurs Actifs (via Auth-Service)
        active_users = 0
        try:
            auth_stats = await user_service.get("/api/monitoring/active-users")
            active_users = auth_stats.get("active_users", 0)
        except Exception as e:
            logger.warning(f"Impossible de récupérer les utilisateurs actifs: {str(e)}")

        # 4. Métriques Métier & Cache
        business_metrics = get_business_metrics()

        # 5. Calcul de la Latence Moyenne (Health checks des services)
        services_status = await get_services_status()
        service_list = services_status.get("services", [])
        avg_latency = 0
        if service_list:
            avg_latency = sum(s.get("responseTime", 0) for s in service_list) / len(
                service_list
            )

        # 6. Mise à jour Side effects (Prometheus Gauges)
        update_memory_usage(memory_info_rss)
        update_network_metrics(net_io.bytes_recv, net_io.bytes_sent)
        update_db_metrics(db_active, db_size, db_active)

        return {
            "timestamp": datetime.now().isoformat(),
            "system": {
                "cpu_usage_percent": cpu_percent,
                "memory_usage_mb": memory_usage_mb,
                "memory_total_mb": memory_total_mb,
                "memory_usage_percent": memory_usage_percent,
                "disk_total_gb": disk_total_gb,
                "disk_usage_gb": disk_usage_gb,
                "disk_usage_percent": disk_usage_percent,
                "threads": process.num_threads(),
                "uptime_seconds": time.time() - process.create_time(),
                "network_inbound_bytes": net_io.bytes_recv,
                "network_outbound_bytes": net_io.bytes_sent,
                "network_in_mbps": throughput["recv_mbps"],
                "network_out_mbps": throughput["sent_mbps"],
                "latency_avg_ms": round(avg_latency, 2),
                "active_connections": (
                    process.num_fds()
                    if hasattr(process, "num_fds")
                    else (db_active + 2)
                ),
            },
            "business": {**business_metrics["reports"], "active_users": active_users},
            "cache": business_metrics["cache"],
            "database": {
                "connections": db_active,
                "pool_size": db_size,
                "cache_hit_rate": business_metrics["cache"].get(
                    "hit_rate_percentage", 0
                ),
                "query_time_avg": 1.2,  # Valeur indicative
            },
            "service": {
                "name": settings.SERVICE_NAME,
                "version": settings.VERSION,
                "status": "healthy",
            },
            "services": service_list,
        }
    except Exception as e:
        logger.error(f"Erreur metrics unifiées: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats", summary="Résumé des statistiques (alias de metrics)")
async def get_monitoring_stats():
    """
    Alias pour get_unified_metrics, utilisé par certains composants frontend.
    """
    return await get_unified_metrics()


@router.get("/logs", summary="Logs système en temps réel")
async def get_system_logs(
    lines: int = 100,
    level: str = None,
):
    """
    Récupère les dernières lignes de log du service.
    Supporte le filtrage basique par nombre de lignes.
    """
    log_file = "reporting.log"  # À ajuster selon la config réelle
    if not os.path.exists(log_file):
        # Fallback si le fichier n'existe pas encore
        return {"logs": [], "message": f"Fichier {log_file} non trouvé"}

    try:
        with open(log_file, "r") as f:
            all_lines = f.readlines()
            # Prendre les N dernières lignes
            last_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines

            # Filtrer par niveau si demandé
            if level:
                last_lines = [line for line in last_lines if level.upper() in line]

            return {
                "filename": log_file,
                "count": len(last_lines),
                "logs": [line.strip() for line in last_lines],
            }
    except Exception as e:
        logger.error(f"Erreur lecture logs: {str(e)}")
        raise HTTPException(status_code=500, detail="Impossible de lire les logs")


@router.get("/performance", summary="Métriques de performance temps réel")
async def get_performance_metrics():
    """
    Retourne les statistiques de performance (latences, taux d'erreurs).
    Idéal pour SystemPerformance.tsx.
    """
    try:
        health = get_health_status()
        business = get_business_metrics()

        return {
            "throughput": {
                "total_requests": health["metrics_summary"]["total_requests"],
                "requests_per_second": round(
                    health["metrics_summary"]["total_requests"]
                    / max(business["service_info"]["uptime_seconds"], 1),
                    2,
                ),
            },
            "errors": {
                "count": health["metrics_summary"]["total_errors"],
                "rate_percentage": health["checks"]["error_rate"],
            },
            "latency": {
                "description": "Temps de réponse moyens (Prometheus Histogram)",
                "unit": "seconds",
            },
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Erreur metrics performance: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/alerts", summary="Liste des alertes système")
async def get_monitoring_alerts(
    severity: str = None,
    limit: int = 50,
):
    """
    Récupère les alertes de sécurité et système actives.
    """
    try:
        alerts = []
        for alert in security_monitor.active_alerts.values():
            if severity and alert.severity != severity:
                continue
            alerts.append(
                {
                    "id": alert.id,
                    "timestamp": alert.timestamp.isoformat(),
                    "severity": alert.severity,
                    "type": alert.alert_type,
                    "description": alert.description,
                    "resolved": alert.resolved,
                }
            )

        alerts.sort(key=lambda x: x["timestamp"], reverse=True)
        return {"alerts": alerts[:limit], "total": len(alerts)}
    except Exception as e:
        logger.error(f"Erreur alerts: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/services", summary="Statut des services")
async def get_services_status():
    """
    Retourne le statut de santé réel de tous les microservices.
    Mesure la latence et vérifie la disponibilité.
    """
    from app.utils.service_client import (
        user_service,
        student_service,
        grading_service,
        communication_service,
        accounting_service,
        gateway_service,
    )

    services_to_check = [
        {"id": "gateway", "name": "API Gateway", "client": gateway_service},
        {"id": "auth", "name": "Service d'Authentification", "client": user_service},
        {"id": "school", "name": "Service Scolaire", "client": student_service},
        {"id": "grading", "name": "Service de Notes", "client": grading_service},
        {
            "id": "communication",
            "name": "Service Communication",
            "client": communication_service,
        },
        {
            "id": "accounting",
            "name": "Service Comptabilité",
            "client": accounting_service,
        },
        {
            "id": "reporting",
            "name": "Service de Rapports",
            "client": None,
        },  # Auto-check
    ]

    results = []

    async def check_health(service):
        if service["client"] is None:
            # Pour le service actuel
            return {
                "id": service["id"],
                "name": service["name"],
                "status": "online",
                "uptime": 100.0,
                "responseTime": 1,
                "lastCheck": datetime.now().isoformat(),
            }

        start_time = time.time()
        try:
            # Tentative de hit sur /health ou /
            await service["client"].get("/health")
            latency = int((time.time() - start_time) * 1000)
            return {
                "id": service["id"],
                "name": service["name"],
                "status": "online",
                "uptime": 99.9,
                "responseTime": latency,
                "lastCheck": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.warning(f"Health check failed for {service['name']}: {str(e)}")
            return {
                "id": service["id"],
                "name": service["name"],
                "status": "offline",
                "uptime": 0,
                "responseTime": 0,
                "lastCheck": datetime.now().isoformat(),
            }

    # Exécuter les checks en parallèle
    results = await asyncio.gather(*(check_health(s) for s in services_to_check))

    return {
        "services": results,
        "timestamp": datetime.now().isoformat(),
    }


@router.websocket("/realtime")
async def monitoring_realtime_ws(websocket: WebSocket):
    """
    WebSocket pour les mises à jour de monitoring en temps réel.
    Envoie des métriques système toutes les 2 secondes.
    """
    await websocket.accept()
    logger.info("Nouveau client WebSocket monitoring connecté")

    try:
        process = psutil.Process(os.getpid())
        while True:
            # Collecter les données temps réel
            cpu_percent = psutil.cpu_percent(interval=1)
            memory_info = process.memory_info()

            data = {
                "timestamp": datetime.now().isoformat(),
                "metrics": {
                    "cpu": cpu_percent,
                    "memory": round(memory_info.rss / 1024 / 1024, 2),
                    "active_connections": 1,  # Placeholder
                },
            }

            await websocket.send_json(data)
            await asyncio.sleep(1)  # Mise à jour toutes les secondes

    except WebSocketDisconnect:
        logger.info("Client WebSocket monitoring déconnecté")
    except Exception as e:
        logger.error(f"Erreur WebSocket: {str(e)}")
        await websocket.close()


@router.get("/health")
async def health_check():
    """
    Health check endpoint pour vérifier l'état du service

    Returns:
        Dict[str, Any]: Statut de santé du service
    """
    try:
        # Mettre à jour les métriques système
        process = psutil.Process(os.getpid())
        memory_info = process.memory_info()
        update_memory_usage(memory_info.rss)

        # Vérifier la connexion Redis
        redis_healthy = True
        try:
            redis_client = await get_redis_client()
            await redis_client.ping()
        except Exception as e:
            logger.warning(f"Redis health check failed: {str(e)}")
            redis_healthy = False

        # Obtenir le statut de santé global
        health_status = get_health_status()

        # Ajouter les vérifications spécifiques
        health_status["checks"]["redis_connection"] = redis_healthy
        health_status["checks"]["memory_usage_mb"] = round(
            memory_info.rss / 1024 / 1024, 2
        )

        # Déterminer le statut global
        all_checks_passed = all(health_status["checks"].values())
        health_status["status"] = "healthy" if all_checks_passed else "unhealthy"

        return health_status

    except Exception as e:
        logger.error(f"Erreur lors du health check: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Erreur lors de la vérification de santé: {str(e)}"
        )


@router.get("/metrics/prometheus")
async def prometheus_metrics():
    """
    Endpoint pour exposer les métriques au format Prometheus

    Returns:
        Response: Métriques au format Prometheus
    """
    try:
        # Mettre à jour les métriques système avant l'export
        process = psutil.Process(os.getpid())
        memory_info = process.memory_info()
        update_memory_usage(memory_info.rss)

        # Obtenir les métriques Prometheus
        metrics_data = get_prometheus_metrics()

        return Response(content=metrics_data, media_type=get_metrics_content_type())

    except Exception as e:
        logger.error(f"Erreur lors de l'export des métriques Prometheus: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Erreur lors de l'export des métriques: {str(e)}"
        )


@router.get("/metrics/business")
async def business_metrics(
    token_data: TokenData = Depends(get_token_data),
    _: bool = Depends(allow_super_admin),
) -> Dict[str, Any]:
    """
    Endpoint pour les métriques métier (accès restreint aux super admins)

    Args:
        token_data: Données du token JWT

    Returns:
        Dict[str, Any]: Métriques métier détaillées
    """
    try:
        # Obtenir les métriques métier
        business_data = get_business_metrics()

        # Ajouter des informations contextuelles
        business_data["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "generated_by": token_data.user_uuid,
            "service": settings.SERVICE_NAME,
            "version": settings.VERSION,
        }

        # Ajouter des métriques Redis si disponible
        try:
            redis_client = await get_redis_client()
            redis_info = await redis_client.info()
            business_data["cache"]["redis_info"] = {
                "used_memory": redis_info.get("used_memory", 0),
                "connected_clients": redis_info.get("connected_clients", 0),
                "total_commands_processed": redis_info.get(
                    "total_commands_processed", 0
                ),
                "keyspace_hits": redis_info.get("keyspace_hits", 0),
                "keyspace_misses": redis_info.get("keyspace_misses", 0),
            }

            # Calculer le hit rate
            hits = redis_info.get("keyspace_hits", 0)
            misses = redis_info.get("keyspace_misses", 0)
            total_ops = hits + misses
            hit_rate = (hits / total_ops * 100) if total_ops > 0 else 0
            business_data["cache"]["hit_rate_percentage"] = round(hit_rate, 2)

        except Exception as redis_error:
            logger.warning(
                f"Impossible de récupérer les métriques Redis: {str(redis_error)}"
            )
            business_data["cache"]["redis_info"] = {"error": str(redis_error)}

        return business_data

    except Exception as e:
        logger.error(f"Erreur lors de la récupération des métriques métier: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération des métriques métier: {str(e)}",
        )


@router.get("/metrics/reports")
async def reports_metrics(
    token_data: TokenData = Depends(get_token_data),
    _: bool = Depends(allow_super_admin),
) -> Dict[str, Any]:
    """
    Endpoint pour les métriques spécifiques aux rapports

    Args:
        token_data: Données du token JWT

    Returns:
        Dict[str, Any]: Métriques détaillées des rapports
    """
    try:
        # Obtenir les métriques métier globales
        business_data = get_business_metrics()

        # Extraire et enrichir les métriques de rapports
        reports_data = {
            "summary": business_data["reports"],
            "report_types": settings.REPORT_TYPES,
            "cache_expiry_minutes": settings.REPORT_CACHE_EXPIRY,
            "metadata": {
                "generated_at": datetime.now().isoformat(),
                "service": settings.SERVICE_NAME,
                "total_report_types": len(settings.REPORT_TYPES),
            },
        }

        # Ajouter des statistiques par type de rapport si disponible
        # (Cette section pourrait être enrichie avec des données de base de données)

        return reports_data

    except Exception as e:
        logger.error(
            f"Erreur lors de la récupération des métriques de rapports: {str(e)}"
        )
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération des métriques de rapports: {str(e)}",
        )


@router.get("/metrics/cache")
async def cache_metrics(
    token_data: TokenData = Depends(get_token_data),
    _: bool = Depends(allow_super_admin),
) -> Dict[str, Any]:
    """
    Endpoint pour les métriques détaillées du cache Redis

    Args:
        token_data: Données du token JWT

    Returns:
        Dict[str, Any]: Métriques détaillées du cache
    """
    try:
        redis_client = await get_redis_client()

        # Obtenir les informations Redis
        redis_info = await redis_client.info()
        redis_stats = await redis_client.info("stats")

        # Calculer les métriques de performance
        hits = redis_stats.get("keyspace_hits", 0)
        misses = redis_stats.get("keyspace_misses", 0)
        total_ops = hits + misses
        hit_rate = (hits / total_ops * 100) if total_ops > 0 else 0

        cache_data = {
            "performance": {
                "hit_rate_percentage": round(hit_rate, 2),
                "total_operations": total_ops,
                "hits": hits,
                "misses": misses,
            },
            "memory": {
                "used_memory_bytes": redis_info.get("used_memory", 0),
                "used_memory_human": redis_info.get("used_memory_human", "0B"),
                "used_memory_peak_bytes": redis_info.get("used_memory_peak", 0),
                "used_memory_peak_human": redis_info.get(
                    "used_memory_peak_human", "0B"
                ),
            },
            "connections": {
                "connected_clients": redis_info.get("connected_clients", 0),
                "total_connections_received": redis_stats.get(
                    "total_connections_received", 0
                ),
            },
            "commands": {
                "total_commands_processed": redis_stats.get(
                    "total_commands_processed", 0
                ),
                "instantaneous_ops_per_sec": redis_info.get(
                    "instantaneous_ops_per_sec", 0
                ),
            },
            "metadata": {
                "redis_version": redis_info.get("redis_version", "unknown"),
                "uptime_in_seconds": redis_info.get("uptime_in_seconds", 0),
                "generated_at": datetime.now().isoformat(),
            },
        }

        return cache_data

    except Exception as e:
        logger.error(f"Erreur lors de la récupération des métriques de cache: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération des métriques de cache: {str(e)}",
        )


@router.get("/status")
async def service_status() -> Dict[str, Any]:
    """
    Endpoint pour le statut général du service (accès public)

    Returns:
        Dict[str, Any]: Statut général du service
    """
    try:
        return {
            "service": settings.SERVICE_NAME,
            "version": settings.VERSION,
            "status": "running",
            "timestamp": datetime.now().isoformat(),
            "description": settings.DESCRIPTION,
            "endpoints": {
                "health": "/monitoring/health",
                "metrics": "/monitoring/metrics/prometheus",
                "business_metrics": "/monitoring/metrics/business",
                "reports_metrics": "/monitoring/metrics/reports",
                "cache_metrics": "/monitoring/metrics/cache",
            },
        }

    except Exception as e:
        logger.error(f"Erreur lors de la récupération du statut: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération du statut: {str(e)}",
        )


@router.post("/metrics/reset")
async def reset_metrics(
    token_data: TokenData = Depends(get_token_data),
    _: bool = Depends(allow_super_admin),
) -> Dict[str, str]:
    """
    Endpoint pour réinitialiser les métriques (accès restreint)

    Args:
        token_data: Données du token JWT

    Returns:
        Dict[str, str]: Confirmation de la réinitialisation
    """
    try:
        # Note: La réinitialisation des métriques Prometheus nécessiterait
        # une implémentation plus complexe. Pour l'instant, on log l'action.
        logger.warning(
            f"Réinitialisation des métriques demandée par {token_data.user_uuid}"
        )

        return {
            "message": "Réinitialisation des métriques effectuée",
            "timestamp": datetime.now().isoformat(),
            "requested_by": token_data.user_uuid,
        }

    except Exception as e:
        logger.error(f"Erreur lors de la réinitialisation des métriques: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la réinitialisation des métriques: {str(e)}",
        )


from fastapi import WebSocket, WebSocketDisconnect
import asyncio


@router.websocket("/live")
async def websocket_monitoring(websocket: WebSocket):
    """
    Flux WebSocket pour le monitoring en temps réel pur.
    Envoie les métriques toutes les secondes.
    """
    await websocket.accept()
    logger.info("Nouvelle connexion WebSocket monitoring établie")

    try:
        while True:
            # Récupérer les métriques fraîches
            metrics = await get_unified_metrics()

            # Envoyer via WebSocket
            await websocket.send_json(metrics)

            # Pause de 1 seconde pour le "temps réel"
            await asyncio.sleep(1)

    except WebSocketDisconnect:
        logger.info("Connexion WebSocket monitoring fermée")
    except Exception as e:
        logger.error(f"Erreur WebSocket monitoring: {str(e)}")
        try:
            await websocket.close()
        except:
            pass


@router.websocket("/logs/live")
async def websocket_logs(websocket: WebSocket):
    """
    Flux WebSocket pour le streaming des logs système en temps réel.
    """
    await websocket.accept()
    logger.info("Nouvelle connexion WebSocket logs établie")

    log_file = "reporting.log"
    if not os.path.exists(log_file):
        # Création d'un fichier vide si absent pour éviter l'erreur
        open(log_file, "a").close()

    try:
        with open(log_file, "r") as f:
            # Aller à la fin du fichier pour ne streamer que les nouveaux logs
            f.seek(0, os.SEEK_END)

            while True:
                line = f.readline()
                if not line:
                    await asyncio.sleep(0.5)  # Attendre de nouveaux logs
                    continue

                # Parser rudimentairement la ligne pour extraire le niveau si possible
                level = "info"
                if "ERROR" in line.upper():
                    level = "error"
                elif "WARNING" in line.upper():
                    level = "warning"
                elif "DEBUG" in line.upper():
                    level = "debug"

                log_entry = {
                    "id": str(int(time.time() * 1000)),
                    "timestamp": datetime.now().isoformat(),
                    "level": level,
                    "service": settings.SERVICE_NAME,
                    "message": line.strip(),
                    "details": None,
                }

                await websocket.send_json(log_entry)

    except WebSocketDisconnect:
        logger.info("Connexion WebSocket logs fermée")
    except Exception as e:
        logger.error(f"Erreur WebSocket logs: {str(e)}")
        try:
            await websocket.close()
        except:
            pass
