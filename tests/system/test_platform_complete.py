#!/usr/bin/env python3
"""
Script de test complet de la plateforme École
Teste tous les microservices et leurs fonctionnalités sécurisées
"""
import asyncio
import httpx
import json
import time
import os
from typing import Dict, List, Optional, Any
from datetime import datetime
import subprocess
import signal
import sys

class PlatformTester:
    """Testeur complet de la plateforme École"""
    
    def __init__(self):
        self.services = {
            "auth-service": {"port": 8001, "process": None, "status": "stopped"},
            "school-service": {"port": 8002, "process": None, "status": "stopped"},
            "communication-service": {"port": 8003, "process": None, "status": "stopped"},
            "comptabilite-service": {"port": 8005, "process": None, "status": "stopped"}
        }
        
        self.base_urls = {
            service: f"http://localhost:{config['port']}"
            for service, config in self.services.items()
        }
        
        self.test_results = {
            "services_started": {},
            "auth_tests": {},
            "multi_tenant_tests": {},
            "security_tests": {},
            "rate_limiting_tests": {},
            "performance_tests": {},
            "integration_tests": {}
        }
        
        # Données de test
        self.test_users = {
            "admin": {
                "username": "admin_test",
                "password": "Admin123!",
                "roles": ["admin"],
                "tenant_id": "ecole_001"
            },
            "comptable": {
                "username": "comptable_test", 
                "password": "Comptable123!",
                "roles": ["comptable"],
                "tenant_id": "ecole_001"
            },
            "enseignant": {
                "username": "enseignant_test",
                "password": "Enseignant123!",
                "roles": ["enseignant"],
                "tenant_id": "ecole_001"
            }
        }
        
        self.tokens = {}
    
    def print_header(self, title: str):
        """Affiche un en-tête formaté"""
        print(f"\n{'='*60}")
        print(f"🧪 {title}")
        print(f"{'='*60}")
    
    def print_step(self, step: str, status: str = "INFO"):
        """Affiche une étape de test"""
        icons = {"INFO": "ℹ️", "SUCCESS": "✅", "ERROR": "❌", "WARNING": "⚠️"}
        print(f"{icons.get(status, 'ℹ️')} {step}")
    
    async def start_service(self, service_name: str) -> bool:
        """Démarre un microservice"""
        try:
            service_path = f"/home/guelor/Projets/Ecole/backend/{service_name}"
            
            if not os.path.exists(f"{service_path}/app/main.py"):
                self.print_step(f"Service {service_name} - main.py non trouvé", "ERROR")
                return False
            
            # Variables d'environnement pour les tests
            env = os.environ.copy()
            env.update({
                "ENVIRONMENT": "test",
                "JWT_SECRET_KEY": "test-secret-key-for-development-only",
                "REDIS_URL": "redis://localhost:6379/0",
                "DATABASE_URL": "postgresql://test:test@localhost/test_ecole",
                "TENANT_WHITELIST": "ecole_001,ecole_002,test_tenant",
                "CORS_ORIGINS": "http://localhost:3000,http://localhost:8080",
                "LOG_LEVEL": "INFO"
            })
            
            port = self.services[service_name]["port"]
            
            # Démarrer le service
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", 
                 "--host", "0.0.0.0", "--port", str(port), "--reload"],
                cwd=service_path,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            self.services[service_name]["process"] = process
            
            # Attendre que le service démarre
            await asyncio.sleep(3)
            
            # Vérifier si le service répond
            async with httpx.AsyncClient() as client:
                try:
                    response = await client.get(f"{self.base_urls[service_name]}/health", timeout=5.0)
                    if response.status_code == 200:
                        self.services[service_name]["status"] = "running"
                        self.print_step(f"Service {service_name} démarré sur port {port}", "SUCCESS")
                        return True
                except:
                    pass
            
            # Si pas de réponse, essayer l'endpoint racine
            async with httpx.AsyncClient() as client:
                try:
                    response = await client.get(f"{self.base_urls[service_name]}/", timeout=5.0)
                    if response.status_code == 200:
                        self.services[service_name]["status"] = "running"
                        self.print_step(f"Service {service_name} démarré sur port {port}", "SUCCESS")
                        return True
                except Exception as e:
                    self.print_step(f"Service {service_name} - Erreur: {str(e)}", "ERROR")
                    return False
            
            return False
            
        except Exception as e:
            self.print_step(f"Erreur démarrage {service_name}: {str(e)}", "ERROR")
            return False
    
    async def stop_services(self):
        """Arrête tous les services"""
        self.print_header("ARRÊT DES SERVICES")
        
        for service_name, config in self.services.items():
            if config["process"]:
                try:
                    config["process"].terminate()
                    config["process"].wait(timeout=5)
                    self.print_step(f"Service {service_name} arrêté", "SUCCESS")
                except:
                    try:
                        config["process"].kill()
                        self.print_step(f"Service {service_name} forcé à s'arrêter", "WARNING")
                    except:
                        pass
                config["status"] = "stopped"
    
    async def start_all_services(self) -> bool:
        """Démarre tous les microservices"""
        self.print_header("DÉMARRAGE DES MICROSERVICES")
        
        all_started = True
        
        for service_name in self.services.keys():
            started = await self.start_service(service_name)
            self.test_results["services_started"][service_name] = started
            if not started:
                all_started = False
        
        return all_started
    
    async def test_auth_service(self) -> Dict[str, Any]:
        """Teste le service d'authentification"""
        self.print_header("TEST SERVICE AUTHENTIFICATION")
        
        results = {}
        
        if self.services["auth-service"]["status"] != "running":
            results["error"] = "Service auth non démarré"
            return results
        
        async with httpx.AsyncClient() as client:
            auth_url = self.base_urls["auth-service"]
            
            # Test 1: Inscription utilisateur
            try:
                register_data = {
                    "username": self.test_users["admin"]["username"],
                    "password": self.test_users["admin"]["password"],
                    "email": "admin@test.com",
                    "roles": self.test_users["admin"]["roles"],
                    "tenant_id": self.test_users["admin"]["tenant_id"]
                }
                
                response = await client.post(f"{auth_url}/api/auth/register", json=register_data)
                results["register"] = {
                    "status_code": response.status_code,
                    "success": response.status_code in [200, 201],
                    "response": response.json() if response.status_code < 500 else None
                }
                self.print_step(f"Inscription: {response.status_code}", 
                              "SUCCESS" if response.status_code in [200, 201] else "ERROR")
                
            except Exception as e:
                results["register"] = {"error": str(e)}
                self.print_step(f"Erreur inscription: {str(e)}", "ERROR")
            
            # Test 2: Connexion utilisateur
            try:
                login_data = {
                    "username": self.test_users["admin"]["username"],
                    "password": self.test_users["admin"]["password"]
                }
                
                response = await client.post(f"{auth_url}/api/auth/login", json=login_data)
                results["login"] = {
                    "status_code": response.status_code,
                    "success": response.status_code == 200
                }
                
                if response.status_code == 200:
                    data = response.json()
                    if "access_token" in data:
                        self.tokens["admin"] = data["access_token"]
                        results["login"]["token_received"] = True
                        self.print_step("Connexion réussie - Token reçu", "SUCCESS")
                    else:
                        results["login"]["token_received"] = False
                        self.print_step("Connexion réussie mais pas de token", "WARNING")
                else:
                    self.print_step(f"Échec connexion: {response.status_code}", "ERROR")
                
            except Exception as e:
                results["login"] = {"error": str(e)}
                self.print_step(f"Erreur connexion: {str(e)}", "ERROR")
            
            # Test 3: Validation token
            if "admin" in self.tokens:
                try:
                    headers = {"Authorization": f"Bearer {self.tokens['admin']}"}
                    response = await client.get(f"{auth_url}/api/auth/me", headers=headers)
                    results["token_validation"] = {
                        "status_code": response.status_code,
                        "success": response.status_code == 200
                    }
                    self.print_step(f"Validation token: {response.status_code}", 
                                  "SUCCESS" if response.status_code == 200 else "ERROR")
                    
                except Exception as e:
                    results["token_validation"] = {"error": str(e)}
                    self.print_step(f"Erreur validation token: {str(e)}", "ERROR")
        
        return results
    
    async def test_multi_tenant_isolation(self) -> Dict[str, Any]:
        """Teste l'isolation multi-tenant"""
        self.print_header("TEST ISOLATION MULTI-TENANT")
        
        results = {}
        
        if "admin" not in self.tokens:
            results["error"] = "Pas de token admin disponible"
            return results
        
        async with httpx.AsyncClient() as client:
            # Test avec le bon tenant
            try:
                headers = {
                    "Authorization": f"Bearer {self.tokens['admin']}",
                    "X-Tenant-ID": "ecole_001"
                }
                
                response = await client.get(f"{self.base_urls['school-service']}/api/students", headers=headers)
                results["correct_tenant"] = {
                    "status_code": response.status_code,
                    "success": response.status_code in [200, 404]  # 404 OK si pas de données
                }
                self.print_step(f"Accès tenant correct: {response.status_code}", 
                              "SUCCESS" if response.status_code in [200, 404] else "ERROR")
                
            except Exception as e:
                results["correct_tenant"] = {"error": str(e)}
                self.print_step(f"Erreur tenant correct: {str(e)}", "ERROR")
            
            # Test avec mauvais tenant
            try:
                headers = {
                    "Authorization": f"Bearer {self.tokens['admin']}",
                    "X-Tenant-ID": "ecole_999"  # Tenant non autorisé
                }
                
                response = await client.get(f"{self.base_urls['school-service']}/api/students", headers=headers)
                results["wrong_tenant"] = {
                    "status_code": response.status_code,
                    "success": response.status_code in [403, 401]  # Doit être refusé
                }
                self.print_step(f"Accès tenant incorrect: {response.status_code}", 
                              "SUCCESS" if response.status_code in [403, 401] else "ERROR")
                
            except Exception as e:
                results["wrong_tenant"] = {"error": str(e)}
                self.print_step(f"Erreur tenant incorrect: {str(e)}", "ERROR")
        
        return results
    
    async def test_rate_limiting(self) -> Dict[str, Any]:
        """Teste le rate limiting"""
        self.print_header("TEST RATE LIMITING")
        
        results = {}
        
        if "admin" not in self.tokens:
            results["error"] = "Pas de token admin disponible"
            return results
        
        async with httpx.AsyncClient() as client:
            headers = {
                "Authorization": f"Bearer {self.tokens['admin']}",
                "X-Tenant-ID": "ecole_001"
            }
            
            # Test rate limiting sur endpoint sensible
            try:
                success_count = 0
                rate_limited_count = 0
                
                # Faire 15 requêtes rapides sur un endpoint limité
                for i in range(15):
                    response = await client.get(f"{self.base_urls['comptabilite-service']}/api/factures", 
                                              headers=headers)
                    
                    if response.status_code == 200:
                        success_count += 1
                    elif response.status_code == 429:
                        rate_limited_count += 1
                    
                    await asyncio.sleep(0.1)  # Petite pause
                
                results["rate_limiting"] = {
                    "success_count": success_count,
                    "rate_limited_count": rate_limited_count,
                    "working": rate_limited_count > 0  # Rate limiting fonctionne si on a des 429
                }
                
                self.print_step(f"Rate limiting: {success_count} succès, {rate_limited_count} limités", 
                              "SUCCESS" if rate_limited_count > 0 else "WARNING")
                
            except Exception as e:
                results["rate_limiting"] = {"error": str(e)}
                self.print_step(f"Erreur rate limiting: {str(e)}", "ERROR")
        
        return results
    
    async def test_security_headers(self) -> Dict[str, Any]:
        """Teste les headers de sécurité"""
        self.print_header("TEST HEADERS DE SÉCURITÉ")
        
        results = {}
        
        async with httpx.AsyncClient() as client:
            for service_name, url in self.base_urls.items():
                if self.services[service_name]["status"] != "running":
                    continue
                
                try:
                    response = await client.get(f"{url}/")
                    
                    security_headers = {
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                        "X-XSS-Protection": "1; mode=block",
                        "Strict-Transport-Security": "max-age=31536000",
                        "Content-Security-Policy": "default-src 'self'"
                    }
                    
                    service_results = {}
                    for header, expected in security_headers.items():
                        present = header.lower() in [h.lower() for h in response.headers.keys()]
                        service_results[header] = {
                            "present": present,
                            "value": response.headers.get(header, "")
                        }
                    
                    results[service_name] = service_results
                    
                    headers_count = sum(1 for h in service_results.values() if h["present"])
                    self.print_step(f"{service_name}: {headers_count}/{len(security_headers)} headers", 
                                  "SUCCESS" if headers_count >= 3 else "WARNING")
                    
                except Exception as e:
                    results[service_name] = {"error": str(e)}
                    self.print_step(f"Erreur headers {service_name}: {str(e)}", "ERROR")
        
        return results
    
    async def test_service_endpoints(self) -> Dict[str, Any]:
        """Teste les endpoints principaux de chaque service"""
        self.print_header("TEST ENDPOINTS PRINCIPAUX")
        
        results = {}
        
        if "admin" not in self.tokens:
            results["error"] = "Pas de token admin disponible"
            return results
        
        headers = {
            "Authorization": f"Bearer {self.tokens['admin']}",
            "X-Tenant-ID": "ecole_001"
        }
        
        # Endpoints à tester par service
        endpoints_to_test = {
            "school-service": [
                {"method": "GET", "path": "/api/students", "expected": [200, 404]},
                {"method": "GET", "path": "/api/classes", "expected": [200, 404]},
                {"method": "GET", "path": "/api/teachers", "expected": [200, 404]}
            ],
            "communication-service": [
                {"method": "GET", "path": "/api/messages", "expected": [200, 404]},
                {"method": "GET", "path": "/api/notifications", "expected": [200, 404]}
            ],
            "comptabilite-service": [
                {"method": "GET", "path": "/api/factures", "expected": [200, 404]},
                {"method": "GET", "path": "/api/paiements", "expected": [200, 404]}
            ]
        }
        
        async with httpx.AsyncClient() as client:
            for service_name, endpoints in endpoints_to_test.items():
                if self.services[service_name]["status"] != "running":
                    continue
                
                service_results = {}
                
                for endpoint in endpoints:
                    try:
                        if endpoint["method"] == "GET":
                            response = await client.get(
                                f"{self.base_urls[service_name]}{endpoint['path']}", 
                                headers=headers
                            )
                        
                        success = response.status_code in endpoint["expected"]
                        service_results[endpoint["path"]] = {
                            "status_code": response.status_code,
                            "success": success
                        }
                        
                        status = "SUCCESS" if success else "ERROR"
                        self.print_step(f"{service_name}{endpoint['path']}: {response.status_code}", status)
                        
                    except Exception as e:
                        service_results[endpoint["path"]] = {"error": str(e)}
                        self.print_step(f"Erreur {service_name}{endpoint['path']}: {str(e)}", "ERROR")
                
                results[service_name] = service_results
        
        return results
    
    async def generate_test_report(self):
        """Génère un rapport de test complet"""
        self.print_header("GÉNÉRATION RAPPORT DE TEST")
        
        # Calculer les statistiques
        total_services = len(self.services)
        running_services = sum(1 for s in self.services.values() if s["status"] == "running")
        
        report = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_services": total_services,
                "running_services": running_services,
                "success_rate": f"{(running_services/total_services)*100:.1f}%"
            },
            "detailed_results": self.test_results
        }
        
        # Sauvegarder le rapport
        with open("/home/guelor/Projets/Ecole/platform_test_report.json", "w") as f:
            json.dump(report, f, indent=2)
        
        self.print_step("Rapport sauvegardé: platform_test_report.json", "SUCCESS")
        
        return report
    
    async def run_complete_test(self):
        """Exécute la suite complète de tests"""
        try:
            self.print_header("DÉMARRAGE TESTS COMPLETS PLATEFORME ÉCOLE")
            
            # 1. Démarrer tous les services
            if not await self.start_all_services():
                self.print_step("Certains services n'ont pas démarré", "WARNING")
            
            await asyncio.sleep(5)  # Laisser le temps aux services de s'initialiser
            
            # 2. Tester l'authentification
            self.test_results["auth_tests"] = await self.test_auth_service()
            
            # 3. Tester l'isolation multi-tenant
            self.test_results["multi_tenant_tests"] = await self.test_multi_tenant_isolation()
            
            # 4. Tester les headers de sécurité
            self.test_results["security_tests"] = await self.test_security_headers()
            
            # 5. Tester le rate limiting
            self.test_results["rate_limiting_tests"] = await self.test_rate_limiting()
            
            # 6. Tester les endpoints principaux
            self.test_results["integration_tests"] = await self.test_service_endpoints()
            
            # 7. Générer le rapport
            report = await self.generate_test_report()
            
            # 8. Afficher le résumé
            self.print_header("RÉSUMÉ DES TESTS")
            print(f"✅ Services démarrés: {report['summary']['running_services']}/{report['summary']['total_services']}")
            print(f"📊 Taux de succès: {report['summary']['success_rate']}")
            
            if "admin" in self.tokens:
                print("✅ Authentification: Fonctionnelle")
            else:
                print("❌ Authentification: Échec")
            
            return report
            
        except KeyboardInterrupt:
            self.print_step("Test interrompu par l'utilisateur", "WARNING")
        except Exception as e:
            self.print_step(f"Erreur lors des tests: {str(e)}", "ERROR")
        finally:
            await self.stop_services()

async def main():
    """Point d'entrée principal"""
    tester = PlatformTester()
    
    # Gérer l'interruption proprement
    def signal_handler(signum, frame):
        print("\n🛑 Arrêt des tests...")
        asyncio.create_task(tester.stop_services())
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    # Lancer les tests
    await tester.run_complete_test()

if __name__ == "__main__":
    asyncio.run(main())
