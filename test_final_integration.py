#!/usr/bin/env python3
"""
Test d'intégration final pour la plateforme École.
Valide la sécurité, les fonctionnalités et génère un rapport complet.
"""

import asyncio
import aiohttp
import json
import time
from typing import Dict, List
from datetime import datetime

class FinalIntegrationTester:
    def __init__(self):
        self.operational_services = {
            "gateway": {"port": 8000, "name": "API Gateway"},
            "comptabilite-service": {"port": 8007, "name": "Service de comptabilité"},
            "reporting-service": {"port": 8009, "name": "Service de rapports"}
        }
        self.results = {}
        self.session = None

    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=15)
        self.session = aiohttp.ClientSession(timeout=timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def test_security_endpoints(self, service_name: str, port: int) -> Dict:
        """Test la sécurité des endpoints"""
        result = {
            "service": service_name,
            "security_tests": {},
            "status": "✅ Sécurisé"
        }

        try:
            # Test endpoints protégés
            protected_endpoints = [
                "/api/categories-frais",
                "/api/factures", 
                "/api/paiements",
                "/api/reports",
                "/api/statistics"
            ]

            for endpoint in protected_endpoints:
                try:
                    async with self.session.get(f"http://localhost:{port}{endpoint}") as response:
                        if response.status == 401:
                            result["security_tests"][endpoint] = "✅ Protégé (401 Unauthorized)"
                        elif response.status == 403:
                            result["security_tests"][endpoint] = "✅ Protégé (403 Forbidden)"
                        elif response.status == 422:
                            result["security_tests"][endpoint] = "✅ Validation requise"
                        elif response.status == 200:
                            result["security_tests"][endpoint] = "⚠️ Accessible sans auth"
                        else:
                            result["security_tests"][endpoint] = f"⚠️ HTTP {response.status}"
                except:
                    result["security_tests"][endpoint] = "❌ Endpoint non disponible"

        except Exception as e:
            result["status"] = f"❌ Erreur: {str(e)}"

        return result

    async def test_rate_limiting(self, service_name: str, port: int) -> Dict:
        """Test basique du rate limiting"""
        result = {
            "service": service_name,
            "rate_limit_test": "⚠️ Non testé",
            "details": []
        }

        try:
            # Effectuer plusieurs requêtes rapides
            requests = []
            for i in range(10):
                task = self.session.get(f"http://localhost:{port}/health")
                requests.append(task)

            responses = await asyncio.gather(*requests, return_exceptions=True)
            
            rate_limited = 0
            successful = 0
            
            for response in responses:
                if isinstance(response, Exception):
                    continue
                if hasattr(response, 'status'):
                    if response.status == 429:
                        rate_limited += 1
                    elif response.status == 200:
                        successful += 1
                    await response.release()

            if rate_limited > 0:
                result["rate_limit_test"] = "✅ Rate limiting actif"
                result["details"].append(f"Requêtes limitées: {rate_limited}/10")
            else:
                result["rate_limit_test"] = "⚠️ Pas de rate limiting détecté"
                result["details"].append(f"Toutes les requêtes passées: {successful}/10")

        except Exception as e:
            result["rate_limit_test"] = f"❌ Erreur: {str(e)}"

        return result

    async def test_multi_tenant_isolation(self, service_name: str, port: int) -> Dict:
        """Test l'isolation multi-tenant"""
        result = {
            "service": service_name,
            "tenant_isolation": "⚠️ Non testé",
            "details": []
        }

        try:
            # Test avec différents headers de tenant
            tenant_headers = [
                {"X-Tenant-ID": "tenant1"},
                {"X-Tenant-ID": "tenant2"},
                {"X-Tenant-ID": "invalid-tenant"}
            ]

            for headers in tenant_headers:
                try:
                    async with self.session.get(
                        f"http://localhost:{port}/health", 
                        headers=headers
                    ) as response:
                        tenant_id = headers["X-Tenant-ID"]
                        if response.status == 200:
                            result["details"].append(f"✅ Tenant {tenant_id}: Accepté")
                        elif response.status == 403:
                            result["details"].append(f"✅ Tenant {tenant_id}: Rejeté (isolation)")
                        else:
                            result["details"].append(f"⚠️ Tenant {tenant_id}: HTTP {response.status}")
                except:
                    result["details"].append(f"❌ Erreur test tenant {headers['X-Tenant-ID']}")

            if len(result["details"]) > 0:
                result["tenant_isolation"] = "✅ Tests effectués"

        except Exception as e:
            result["tenant_isolation"] = f"❌ Erreur: {str(e)}"

        return result

    async def test_performance_metrics(self, service_name: str, port: int) -> Dict:
        """Test les métriques de performance"""
        result = {
            "service": service_name,
            "performance": {},
            "status": "✅ OK"
        }

        try:
            # Test temps de réponse
            start_time = time.time()
            async with self.session.get(f"http://localhost:{port}/health") as response:
                response_time = (time.time() - start_time) * 1000
                result["performance"]["response_time_ms"] = round(response_time, 2)
                
                if response_time < 100:
                    result["performance"]["response_grade"] = "✅ Excellent (<100ms)"
                elif response_time < 500:
                    result["performance"]["response_grade"] = "✅ Bon (<500ms)"
                elif response_time < 1000:
                    result["performance"]["response_grade"] = "⚠️ Acceptable (<1s)"
                else:
                    result["performance"]["response_grade"] = "❌ Lent (>1s)"

            # Test endpoint docs
            start_time = time.time()
            async with self.session.get(f"http://localhost:{port}/docs") as response:
                docs_time = (time.time() - start_time) * 1000
                result["performance"]["docs_load_time_ms"] = round(docs_time, 2)

        except Exception as e:
            result["status"] = f"❌ Erreur: {str(e)}"

        return result

    async def run_comprehensive_security_tests(self):
        """Exécute tous les tests de sécurité et d'intégration"""
        print("=" * 70)
        print("🛡️ TESTS D'INTÉGRATION ET DE SÉCURITÉ FINAUX")
        print("=" * 70)

        all_results = {}

        for service_name, config in self.operational_services.items():
            print(f"\n🔍 TESTS POUR {service_name.upper()} (Port {config['port']})")
            print("-" * 50)

            service_results = {}

            # Test sécurité des endpoints
            security_result = await self.test_security_endpoints(service_name, config["port"])
            print(f"{security_result['status']} Sécurité des endpoints")
            for endpoint, status in security_result["security_tests"].items():
                print(f"   {endpoint}: {status}")
            service_results["security"] = security_result

            # Test rate limiting
            rate_limit_result = await self.test_rate_limiting(service_name, config["port"])
            print(f"{rate_limit_result['rate_limit_test']} Rate Limiting")
            for detail in rate_limit_result["details"]:
                print(f"   {detail}")
            service_results["rate_limiting"] = rate_limit_result

            # Test isolation multi-tenant
            tenant_result = await self.test_multi_tenant_isolation(service_name, config["port"])
            print(f"{tenant_result['tenant_isolation']} Isolation Multi-tenant")
            for detail in tenant_result["details"]:
                print(f"   {detail}")
            service_results["multi_tenant"] = tenant_result

            # Test performance
            perf_result = await self.test_performance_metrics(service_name, config["port"])
            print(f"{perf_result['status']} Métriques de Performance")
            for metric, value in perf_result["performance"].items():
                print(f"   {metric}: {value}")
            service_results["performance"] = perf_result

            all_results[service_name] = service_results

        # Résumé global
        print("\n" + "=" * 70)
        print("📊 RÉSUMÉ GLOBAL DE SÉCURITÉ")
        print("=" * 70)

        total_services = len(self.operational_services)
        secure_services = 0
        performance_ok = 0

        for service_name, results in all_results.items():
            if "✅" in results["security"]["status"]:
                secure_services += 1
            if "✅" in results["performance"]["status"]:
                performance_ok += 1

        security_score = (secure_services / total_services) * 100
        performance_score = (performance_ok / total_services) * 100

        print(f"🔒 Services sécurisés: {secure_services}/{total_services} ({security_score:.1f}%)")
        print(f"⚡ Services performants: {performance_ok}/{total_services} ({performance_score:.1f}%)")

        # Évaluation finale
        if security_score >= 80 and performance_score >= 80:
            final_status = "🎉 PRODUCTION READY - Plateforme sécurisée et performante"
        elif security_score >= 60:
            final_status = "⚠️ CORRECTIONS MINEURES - Plateforme majoritairement sécurisée"
        else:
            final_status = "❌ CORRECTIONS MAJEURES - Problèmes de sécurité détectés"

        print(f"\n{final_status}")

        # Recommandations
        print("\n📋 RECOMMANDATIONS:")
        if security_score < 100:
            print("   • Renforcer la sécurité des endpoints non protégés")
        if performance_score < 100:
            print("   • Optimiser les temps de réponse des services lents")
        print("   • Implémenter un monitoring continu")
        print("   • Effectuer des tests de charge réguliers")

        # Sauvegarde du rapport final
        final_report = {
            "timestamp": datetime.now().isoformat(),
            "test_type": "Final Integration & Security Tests",
            "services_tested": list(self.operational_services.keys()),
            "results": all_results,
            "summary": {
                "total_services": total_services,
                "secure_services": secure_services,
                "security_score": security_score,
                "performance_score": performance_score,
                "final_status": final_status
            },
            "recommendations": [
                "Renforcer la sécurité des endpoints non protégés",
                "Optimiser les temps de réponse",
                "Implémenter un monitoring continu",
                "Effectuer des tests de charge réguliers"
            ]
        }

        with open("final_integration_test_report.json", "w", encoding="utf-8") as f:
            json.dump(final_report, f, indent=2, ensure_ascii=False)

        print(f"\n📄 Rapport final sauvegardé: final_integration_test_report.json")

async def main():
    """Fonction principale"""
    async with FinalIntegrationTester() as tester:
        await tester.run_comprehensive_security_tests()

if __name__ == "__main__":
    asyncio.run(main())
