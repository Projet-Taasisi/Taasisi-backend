#!/usr/bin/env python3
"""
Script de test complet pour les services Docker de la plateforme École.
Teste les services en cours d'exécution dans Docker.
"""

import asyncio
import aiohttp
import json
import time
from typing import Dict, List, Optional
from datetime import datetime

class DockerServiceTester:
    def __init__(self):
        self.services = {
            "auth-service": {"port": 8001, "name": "Service d'authentification"},
            "school-service": {"port": 8002, "name": "Service de gestion des écoles"},
            "communication-service": {"port": 8006, "name": "Service de communication"},
            "comptabilite-service": {"port": 8007, "name": "Service de comptabilité"},
            "evaluation-service": {"port": 8004, "name": "Service d'évaluation"},
            "reporting-service": {"port": 8009, "name": "Service de rapports"},
            "gateway": {"port": 8000, "name": "API Gateway"}
        }
        self.results = {}
        self.session = None

    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=10)
        self.session = aiohttp.ClientSession(timeout=timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def test_service_health(self, service_name: str, port: int) -> Dict:
        """Test la santé d'un service"""
        result = {
            "service": service_name,
            "port": port,
            "status": "❌ Échec",
            "response_time": 0,
            "endpoints": {}
        }

        try:
            start_time = time.time()
            
            # Test endpoint racine
            async with self.session.get(f"http://localhost:{port}/") as response:
                result["response_time"] = round((time.time() - start_time) * 1000, 2)
                if response.status == 200:
                    result["status"] = "✅ Opérationnel"
                    content = await response.text()
                    if "FastAPI" in content or "docs" in content:
                        result["endpoints"]["/"] = "✅ OK"
                    else:
                        result["endpoints"]["/"] = f"⚠️ Réponse inattendue"
                else:
                    result["endpoints"]["/"] = f"❌ HTTP {response.status}"

            # Test endpoint docs
            try:
                async with self.session.get(f"http://localhost:{port}/docs") as response:
                    if response.status == 200:
                        result["endpoints"]["/docs"] = "✅ Documentation disponible"
                    else:
                        result["endpoints"]["/docs"] = f"❌ HTTP {response.status}"
            except:
                result["endpoints"]["/docs"] = "❌ Non accessible"

            # Test endpoint health si disponible
            try:
                async with self.session.get(f"http://localhost:{port}/health") as response:
                    if response.status == 200:
                        result["endpoints"]["/health"] = "✅ Health check OK"
                    else:
                        result["endpoints"]["/health"] = f"❌ HTTP {response.status}"
            except:
                result["endpoints"]["/health"] = "⚠️ Endpoint non disponible"

        except aiohttp.ClientConnectorError:
            result["status"] = "❌ Connexion refusée"
        except asyncio.TimeoutError:
            result["status"] = "❌ Timeout"
        except Exception as e:
            result["status"] = f"❌ Erreur: {str(e)}"

        return result

    async def test_authentication_flow(self) -> Dict:
        """Test le flux d'authentification"""
        result = {
            "test": "Flux d'authentification",
            "status": "❌ Échec",
            "details": []
        }

        try:
            # Test de création d'utilisateur (si endpoint disponible)
            auth_port = self.services["auth-service"]["port"]
            
            # Test endpoint de login
            login_data = {
                "username": "test@example.com",
                "password": "testpassword"
            }
            
            async with self.session.post(
                f"http://localhost:{auth_port}/api/auth/login",
                json=login_data
            ) as response:
                if response.status in [200, 401, 422]:  # 401/422 attendus sans utilisateur valide
                    result["details"].append("✅ Endpoint login accessible")
                    if response.status == 401:
                        result["details"].append("✅ Authentification requise (comportement attendu)")
                        result["status"] = "✅ Partiellement fonctionnel"
                else:
                    result["details"].append(f"❌ Login endpoint: HTTP {response.status}")

        except Exception as e:
            result["details"].append(f"❌ Erreur test auth: {str(e)}")

        return result

    async def test_security_headers(self) -> Dict:
        """Test les headers de sécurité"""
        result = {
            "test": "Headers de sécurité",
            "status": "✅ OK",
            "details": []
        }

        security_headers = [
            "X-Content-Type-Options",
            "X-Frame-Options", 
            "X-XSS-Protection",
            "Strict-Transport-Security"
        ]

        try:
            # Test sur le gateway
            async with self.session.get("http://localhost:8000/") as response:
                headers = response.headers
                missing_headers = []
                
                for header in security_headers:
                    if header in headers:
                        result["details"].append(f"✅ {header}: {headers[header]}")
                    else:
                        missing_headers.append(header)
                        result["details"].append(f"⚠️ {header}: Manquant")

                if missing_headers:
                    result["status"] = "⚠️ Headers manquants"
                    
        except Exception as e:
            result["status"] = "❌ Erreur"
            result["details"].append(f"❌ Erreur test headers: {str(e)}")

        return result

    async def test_rate_limiting(self) -> Dict:
        """Test le rate limiting"""
        result = {
            "test": "Rate Limiting",
            "status": "⚠️ Non testé",
            "details": ["Rate limiting nécessite des tests de charge spécifiques"]
        }
        return result

    async def run_comprehensive_tests(self):
        """Exécute tous les tests"""
        print("=" * 60)
        print("🧪 TESTS COMPLETS DES SERVICES DOCKER")
        print("=" * 60)

        # Test de santé de tous les services
        print("\n📊 TEST DE SANTÉ DES SERVICES")
        print("-" * 40)
        
        service_tasks = []
        for service_name, config in self.services.items():
            task = self.test_service_health(service_name, config["port"])
            service_tasks.append(task)

        service_results = await asyncio.gather(*service_tasks, return_exceptions=True)
        
        operational_services = 0
        total_services = len(self.services)

        for i, result in enumerate(service_results):
            if isinstance(result, Exception):
                print(f"❌ {list(self.services.keys())[i]}: Erreur de test")
                continue
                
            service_name = result["service"]
            status = result["status"]
            response_time = result["response_time"]
            
            print(f"{status} {service_name} (Port {result['port']}) - {response_time}ms")
            
            if "✅" in status:
                operational_services += 1
                
            # Détails des endpoints
            for endpoint, endpoint_status in result["endpoints"].items():
                print(f"   {endpoint}: {endpoint_status}")

            self.results[service_name] = result

        print(f"\n📈 Services opérationnels: {operational_services}/{total_services}")

        # Tests fonctionnels
        print("\n🔐 TESTS FONCTIONNELS")
        print("-" * 40)

        # Test authentification
        auth_result = await self.test_authentication_flow()
        print(f"{auth_result['status']} {auth_result['test']}")
        for detail in auth_result['details']:
            print(f"   {detail}")

        # Test headers de sécurité
        security_result = await self.test_security_headers()
        print(f"{security_result['status']} {security_result['test']}")
        for detail in security_result['details']:
            print(f"   {detail}")

        # Test rate limiting
        rate_result = await self.test_rate_limiting()
        print(f"{rate_result['status']} {rate_result['test']}")
        for detail in rate_result['details']:
            print(f"   {detail}")

        # Résumé final
        print("\n" + "=" * 60)
        print("📋 RÉSUMÉ DES TESTS")
        print("=" * 60)
        
        success_rate = (operational_services / total_services) * 100
        print(f"✅ Services opérationnels: {operational_services}/{total_services} ({success_rate:.1f}%)")
        
        if operational_services >= total_services * 0.7:  # 70% des services
            print("🎉 Plateforme majoritairement opérationnelle!")
        elif operational_services >= total_services * 0.5:  # 50% des services
            print("⚠️ Plateforme partiellement opérationnelle")
        else:
            print("❌ Plateforme nécessite des corrections")

        # Sauvegarde du rapport
        report = {
            "timestamp": datetime.now().isoformat(),
            "services": self.results,
            "summary": {
                "operational_services": operational_services,
                "total_services": total_services,
                "success_rate": success_rate
            },
            "functional_tests": {
                "authentication": auth_result,
                "security_headers": security_result,
                "rate_limiting": rate_result
            }
        }

        with open("docker_services_test_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        print(f"\n📄 Rapport détaillé sauvegardé: docker_services_test_report.json")

async def main():
    """Fonction principale"""
    async with DockerServiceTester() as tester:
        await tester.run_comprehensive_tests()

if __name__ == "__main__":
    asyncio.run(main())
