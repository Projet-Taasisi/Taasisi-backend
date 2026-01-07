#!/usr/bin/env python3
"""
Test complet des services Docker avec validation approfondie
"""
import asyncio
import aiohttp
import json
import time
import docker
from datetime import datetime
from typing import Dict, List, Optional

class DockerCompleteValidator:
    def __init__(self):
        self.docker_client = docker.from_env()
        
        # Initialize results first
        self.__init_results__()
        
        self.services = {
            "auth-service": {"port": 8001, "container": self._find_container("auth-service")},
            "school-service": {"port": 8002, "container": self._find_container("school-service")},
            "evaluation-service": {"port": 8004, "container": self._find_container("evaluation-service")},
            "communication-service": {"port": 8006, "container": self._find_container("communication-service")},
            "comptabilite-service": {"port": 8007, "container": self._find_container("comptabilite-service")},
            "reporting-service": {"port": 8009, "container": self._find_container("reporting-service")},
            "gateway": {"port": 8000, "container": self._find_container("gateway")}
        }
        self.infrastructure = {
            "auth-db": {"port": 5433, "container": self._find_container("auth-db")},
            "school-db": {"port": 5434, "container": self._find_container("school-db")},
            "evaluation-db": {"port": 5436, "container": self._find_container("evaluation-db")},
            "communication-db": {"port": 5437, "container": self._find_container("communication-db")},
            "accounting-db": {"port": 5438, "container": self._find_container("accounting-db")},
            "reporting-db": {"port": 5435, "container": self._find_container("reporting-db")},
            "redis": {"port": 6379, "container": self._find_container("redis")},
            "rabbitmq": {"port": 5672, "container": self._find_container("rabbitmq")}
        }

    def _find_container(self, service_name: str) -> str:
        """Find actual container name for a service"""
        try:
            containers = self.docker_client.containers.list()
            # First try exact match with docker-{service_name}-1 pattern
            for container in containers:
                if f"docker-{service_name}-1" == container.name:
                    return container.name
            # Then try partial match with service name
            for container in containers:
                if service_name in container.name:
                    return container.name
            return f"docker-{service_name}-1"  # fallback to expected name
        except Exception:
            return f"docker-{service_name}-1"  # fallback to expected name

    def __init_results__(self):
        """Initialize results dictionary"""
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "containers": {},
            "services": {},
            "infrastructure": {},
            "integration": {},
            "summary": {}
        }

    def check_container_status(self):
        """Vérifie l'état de tous les conteneurs"""
        print("🐳 Vérification de l'état des conteneurs Docker...")
        
        all_containers = {**self.services, **self.infrastructure}
        container_results = {}
        
        for name, config in all_containers.items():
            try:
                container = self.docker_client.containers.get(config["container"])
                
                container_results[name] = {
                    "status": container.status,
                    "health": getattr(container.attrs.get('State', {}), 'Health', {}).get('Status', 'N/A'),
                    "created": container.attrs['Created'],
                    "ports": config.get("port"),
                    "image": container.image.tags[0] if container.image.tags else "N/A"
                }
                
                status_icon = "✅" if container.status == "running" else "❌"
                print(f"  {status_icon} {name}: {container.status}")
                
            except docker.errors.NotFound:
                container_results[name] = {
                    "status": "not_found",
                    "error": "Container not found"
                }
                print(f"  ❌ {name}: Container not found")
            except Exception as e:
                container_results[name] = {
                    "status": "error",
                    "error": str(e)
                }
                print(f"  ❌ {name}: Error - {e}")
        
        self.results["containers"] = container_results
        return container_results

    async def test_service_endpoints(self):
        """Teste les endpoints de tous les services"""
        print("🔍 Test des endpoints des services...")
        
        async with aiohttp.ClientSession() as session:
            service_results = {}
            
            for service_name, config in self.services.items():
                base_url = f"http://localhost:{config['port']}"
                endpoints = {
                    "root": "/",
                    "health": "/health",
                    "docs": "/docs",
                    "openapi": "/openapi.json"
                }
                
                service_results[service_name] = {
                    "port": config["port"],
                    "endpoints": {}
                }
                
                print(f"  🔍 Testing {service_name} (port {config['port']})...")
                
                for endpoint_name, endpoint_path in endpoints.items():
                    try:
                        url = f"{base_url}{endpoint_path}"
                        start_time = time.time()
                        
                        async with session.get(url, timeout=10) as response:
                            response_time = (time.time() - start_time) * 1000
                            
                            service_results[service_name]["endpoints"][endpoint_name] = {
                                "status_code": response.status,
                                "response_time_ms": round(response_time, 2),
                                "content_type": response.headers.get('content-type', 'N/A')
                            }
                            
                            if response.status == 200:
                                if endpoint_name == "health":
                                    try:
                                        health_data = await response.json()
                                        service_results[service_name]["endpoints"][endpoint_name]["health_data"] = health_data
                                    except:
                                        pass
                            
                            status_icon = "✅" if response.status == 200 else "⚠️" if response.status < 500 else "❌"
                            print(f"    {status_icon} {endpoint_path}: {response.status} ({response_time:.1f}ms)")
                    
                    except asyncio.TimeoutError:
                        service_results[service_name]["endpoints"][endpoint_name] = {
                            "status": "timeout",
                            "error": "Request timeout"
                        }
                        print(f"    ⏱️ {endpoint_path}: Timeout")
                    
                    except Exception as e:
                        service_results[service_name]["endpoints"][endpoint_name] = {
                            "status": "error",
                            "error": str(e)
                        }
                        print(f"    ❌ {endpoint_path}: Error - {e}")
        
        self.results["services"] = service_results
        return service_results

    async def test_gateway_routing(self):
        """Teste le routage du gateway vers les services"""
        print("🌐 Test du routage Gateway...")
        
        gateway_tests = {
            "/auth/health": "auth-service",
            "/school/health": "school-service", 
            "/evaluation/health": "evaluation-service",
            "/communication/health": "communication-service",
            "/comptabilite/health": "comptabilite-service",
            "/reporting/health": "reporting-service"
        }
        
        routing_results = {}
        
        async with aiohttp.ClientSession() as session:
            for route, target_service in gateway_tests.items():
                try:
                    url = f"http://localhost:8000{route}"
                    start_time = time.time()
                    
                    async with session.get(url, timeout=10) as response:
                        response_time = (time.time() - start_time) * 1000
                        
                        routing_results[route] = {
                            "target_service": target_service,
                            "status_code": response.status,
                            "response_time_ms": round(response_time, 2),
                            "success": response.status == 200
                        }
                        
                        status_icon = "✅" if response.status == 200 else "❌"
                        print(f"  {status_icon} {route} → {target_service}: {response.status} ({response_time:.1f}ms)")
                
                except Exception as e:
                    routing_results[route] = {
                        "target_service": target_service,
                        "status": "error",
                        "error": str(e),
                        "success": False
                    }
                    print(f"  ❌ {route} → {target_service}: Error - {e}")
        
        self.results["integration"]["gateway_routing"] = routing_results
        return routing_results

    def check_container_logs(self):
        """Vérifie les logs des conteneurs pour détecter les erreurs"""
        print("📋 Vérification des logs des conteneurs...")
        
        log_results = {}
        
        for service_name, config in self.services.items():
            try:
                container = self.docker_client.containers.get(config["container"])
                logs = container.logs(tail=50).decode('utf-8')
                
                # Recherche d'erreurs dans les logs
                error_keywords = ['ERROR', 'CRITICAL', 'FATAL', 'Exception', 'Traceback']
                errors_found = []
                
                for line in logs.split('\n'):
                    if any(keyword in line for keyword in error_keywords):
                        errors_found.append(line.strip())
                
                log_results[service_name] = {
                    "errors_count": len(errors_found),
                    "recent_errors": errors_found[-5:] if errors_found else [],
                    "log_lines": len(logs.split('\n'))
                }
                
                if errors_found:
                    print(f"  ⚠️ {service_name}: {len(errors_found)} erreurs trouvées")
                else:
                    print(f"  ✅ {service_name}: Aucune erreur détectée")
                    
            except Exception as e:
                log_results[service_name] = {
                    "status": "error",
                    "error": str(e)
                }
                print(f"  ❌ {service_name}: Impossible de lire les logs - {e}")
        
        self.results["integration"]["container_logs"] = log_results
        return log_results

    def generate_summary(self):
        """Génère un résumé complet des tests"""
        print("\n" + "="*60)
        print("📊 RÉSUMÉ COMPLET DES TESTS DOCKER")
        print("="*60)
        
        # Conteneurs
        running_containers = sum(1 for r in self.results["containers"].values() if r.get("status") == "running")
        total_containers = len(self.results["containers"])
        print(f"🐳 Conteneurs: {running_containers}/{total_containers} en cours d'exécution")
        
        # Services
        healthy_services = 0
        total_services = len(self.results["services"])
        
        for service_results in self.results["services"].values():
            health_endpoint = service_results.get("endpoints", {}).get("health", {})
            if health_endpoint.get("status_code") == 200:
                healthy_services += 1
        
        print(f"🚀 Services: {healthy_services}/{total_services} en bonne santé")
        
        # Gateway routing
        if "gateway_routing" in self.results["integration"]:
            successful_routes = sum(1 for r in self.results["integration"]["gateway_routing"].values() if r.get("success"))
            total_routes = len(self.results["integration"]["gateway_routing"])
            print(f"🌐 Routage Gateway: {successful_routes}/{total_routes} routes fonctionnelles")
        
        # Erreurs dans les logs
        if "container_logs" in self.results["integration"]:
            services_with_errors = sum(1 for r in self.results["integration"]["container_logs"].values() if r.get("errors_count", 0) > 0)
            print(f"📋 Logs: {total_services - services_with_errors}/{total_services} services sans erreurs")
        
        # Score global
        total_checks = running_containers + healthy_services
        if "gateway_routing" in self.results["integration"]:
            total_checks += successful_routes
        
        max_checks = total_containers + total_services
        if "gateway_routing" in self.results["integration"]:
            max_checks += len(self.results["integration"]["gateway_routing"])
        
        score = (total_checks / max_checks) * 100 if max_checks > 0 else 0
        
        print(f"📈 Score global Docker: {score:.1f}%")
        
        if score >= 95:
            print("🎉 EXCELLENT! Tous les services Docker fonctionnent parfaitement!")
        elif score >= 80:
            print("✅ BIEN! La plupart des services Docker fonctionnent correctement.")
        else:
            print("⚠️ ATTENTION! Plusieurs services Docker ont des problèmes.")
        
        self.results["summary"] = {
            "containers_score": (running_containers / total_containers) * 100,
            "services_score": (healthy_services / total_services) * 100,
            "global_score": score,
            "total_healthy": total_checks,
            "total_checks": max_checks
        }
        
        return score

    def save_results(self):
        """Sauvegarde les résultats dans un fichier JSON"""
        filename = f"docker_complete_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.results, f, indent=2, ensure_ascii=False)
        
        print(f"📄 Rapport complet sauvegardé: {filename}")
        return filename

    async def run_complete_validation(self):
        """Lance la validation complète des services Docker"""
        print("="*60)
        print("🐳 VALIDATION COMPLÈTE DES SERVICES DOCKER")
        print("="*60)
        
        try:
            # Vérification des conteneurs
            self.check_container_status()
            print()
            
            # Test des endpoints
            await self.test_service_endpoints()
            print()
            
            # Test du routage Gateway
            await self.test_gateway_routing()
            print()
            
            # Vérification des logs
            self.check_container_logs()
            print()
            
            # Résumé et sauvegarde
            score = self.generate_summary()
            self.save_results()
            
            return score >= 80
            
        except Exception as e:
            print(f"❌ Erreur lors de la validation: {e}")
            return False

async def main():
    validator = DockerCompleteValidator()
    success = await validator.run_complete_validation()
    return 0 if success else 1

if __name__ == "__main__":
    import sys
    sys.exit(asyncio.run(main()))
