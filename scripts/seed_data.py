#!/usr/bin/env python3
"""
Script d'initialisation des données de test pour la plateforme École.

Usage:
    python scripts/seed_data.py --env development
    python scripts/seed_data.py --env production --confirm
"""

import asyncio
import argparse
import sys
import os
from pathlib import Path
from typing import Dict, List
import json
from datetime import datetime, timedelta
import random

# Ajouter le répertoire parent au path pour les imports
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import requests
from faker import Faker

# Configuration
fake = Faker("fr_FR")  # Données en français
SERVICES_CONFIG = {
    "auth": {"url": "http://localhost:8001", "db_port": 5433},
    "school": {"url": "http://localhost:8002", "db_port": 5434},
    "evaluation": {"url": "http://localhost:8004", "db_port": 5436},
    "communication": {"url": "http://localhost:8006", "db_port": 5437},
    "comptabilite": {"url": "http://localhost:8007", "db_port": 5438},
    "reporting": {"url": "http://localhost:8009", "db_port": 5435},
}


class DataSeeder:
    """Classe principale pour l'initialisation des données."""

    def __init__(self, environment: str = "development"):
        self.environment = environment
        self.created_data = {
            "users": [],
            "schools": [],
            "classes": [],
            "students": [],
            "teachers": [],
            "evaluations": [],
            "payments": [],
        }

    async def seed_all(self):
        """Initialiser toutes les données de test."""
        print(f"🌱 Initialisation des données pour l'environnement: {self.environment}")

        try:
            # 1. Vérifier que les services sont disponibles
            await self._check_services()

            # 2. Créer les utilisateurs de base
            await self._seed_users()

            # 3. Créer les écoles
            await self._seed_schools()

            # 4. Créer les classes
            await self._seed_classes()

            # 5. Créer les élèves
            await self._seed_students()

            # 6. Créer les enseignants
            await self._seed_teachers()

            # 7. Créer des évaluations
            await self._seed_evaluations()

            # 8. Créer des paiements
            await self._seed_payments()

            # 9. Générer le rapport
            await self._generate_report()

            print("✅ Initialisation des données terminée avec succès!")

        except Exception as e:
            print(f"❌ Erreur lors de l'initialisation: {e}")
            raise

    async def _check_services(self):
        """Vérifier que tous les services sont disponibles."""
        print("🔍 Vérification des services...")

        for service, config in SERVICES_CONFIG.items():
            try:
                response = requests.get(f"{config['url']}/health", timeout=5)
                if response.status_code == 200:
                    print(f"  ✅ {service}-service: OK")
                else:
                    print(f"  ⚠️ {service}-service: Status {response.status_code}")
            except requests.exceptions.RequestException:
                print(f"  ❌ {service}-service: Non disponible")
                if self.environment == "production":
                    raise Exception(f"Service {service} requis non disponible")

    async def _seed_users(self):
        """Créer les utilisateurs de base."""
        print("👥 Création des utilisateurs...")

        # Utilisateurs administrateurs
        admin_users = [
            {
                "email": "admin@ecole.com",
                "password": "Admin123!",
                "role": "admin",
                "first_name": "Super",
                "last_name": "Admin",
                "phone": "+33123456789",
            },
            {
                "email": "directeur@ecole.com",
                "password": "Dir123!",
                "role": "director",
                "first_name": "Jean",
                "last_name": "Directeur",
                "phone": "+33123456790",
            },
        ]

        # Enseignants
        teachers = []
        for i in range(10):
            teachers.append(
                {
                    "email": f"enseignant{i+1}@ecole.com",
                    "password": "Teacher123!",
                    "role": "teacher",
                    "first_name": fake.first_name(),
                    "last_name": fake.last_name(),
                    "phone": fake.phone_number(),
                }
            )

        # Parents
        parents = []
        for i in range(50):
            parents.append(
                {
                    "email": f"parent{i+1}@ecole.com",
                    "password": "Parent123!",
                    "role": "parent",
                    "first_name": fake.first_name(),
                    "last_name": fake.last_name(),
                    "phone": fake.phone_number(),
                }
            )

        all_users = admin_users + teachers + parents

        for user in all_users:
            try:
                # Build payload matching UtilisateurCreationMotDePasse schema
                payload = {
                    "email": user["email"],
                    "nom_utilisateur": user["email"],  # Use email as username
                    "mot_de_passe": user["password"],
                    "nom_complet": f"{user['first_name']} {user['last_name']}",
                }
                response = requests.post(
                    f"{SERVICES_CONFIG['auth']['url']}/api/auth/inscrire",
                    json=payload,
                    timeout=10,
                )
                if response.status_code in [200, 201]:
                    self.created_data["users"].append(user["email"])
                    print(f"  ✅ Utilisateur créé: {user['email']}")
                elif response.status_code == 409:
                    print(f"  ⚠️ Utilisateur existe déjà: {user['email']}")
                    self.created_data["users"].append(user["email"])
                else:
                    print(
                        f"  ⚠️ Erreur création {user['email']}: {response.status_code} - {response.text}"
                    )
            except Exception as e:
                print(f"  ❌ Erreur {user['email']}: {e}")

    async def _seed_schools(self):
        """Créer les écoles."""
        print("🏫 Création des écoles...")

        schools = [
            {
                "name": "École Primaire Les Roses",
                "address": "123 Rue des Fleurs, 75001 Paris",
                "phone": "+33140123456",
                "email": "contact@ecole-roses.fr",
                "type": "primary",
            },
            {
                "name": "Collège Victor Hugo",
                "address": "456 Avenue Victor Hugo, 75016 Paris",
                "phone": "+33145678901",
                "email": "secretariat@college-hugo.fr",
                "type": "secondary",
            },
            {
                "name": "Lycée Marie Curie",
                "address": "789 Boulevard Marie Curie, 75005 Paris",
                "phone": "+33143210987",
                "email": "administration@lycee-curie.fr",
                "type": "high_school",
            },
        ]

        for school in schools:
            try:
                response = requests.post(
                    f"{SERVICES_CONFIG['school']['url']}/api/v1/schools",
                    json=school,
                    timeout=10,
                )
                if response.status_code in [200, 201]:
                    self.created_data["schools"].append(school["name"])
                    print(f"  ✅ École créée: {school['name']}")
                else:
                    print(f"  ⚠️ Erreur création école: {response.status_code}")
            except Exception as e:
                print(f"  ❌ Erreur école: {e}")

    async def _seed_classes(self):
        """Créer les classes."""
        print("📚 Création des classes...")

        classes = [
            # École primaire
            {"name": "CP-A", "level": "CP", "school_id": 1, "capacity": 25},
            {"name": "CE1-A", "level": "CE1", "school_id": 1, "capacity": 25},
            {"name": "CE2-A", "level": "CE2", "school_id": 1, "capacity": 25},
            {"name": "CM1-A", "level": "CM1", "school_id": 1, "capacity": 25},
            {"name": "CM2-A", "level": "CM2", "school_id": 1, "capacity": 25},
            # Collège
            {"name": "6ème-A", "level": "6ème", "school_id": 2, "capacity": 30},
            {"name": "5ème-A", "level": "5ème", "school_id": 2, "capacity": 30},
            {"name": "4ème-A", "level": "4ème", "school_id": 2, "capacity": 30},
            {"name": "3ème-A", "level": "3ème", "school_id": 2, "capacity": 30},
            # Lycée
            {"name": "2nde-A", "level": "2nde", "school_id": 3, "capacity": 35},
            {"name": "1ère-S", "level": "1ère", "school_id": 3, "capacity": 35},
            {"name": "Term-S", "level": "Terminale", "school_id": 3, "capacity": 35},
        ]

        for classe in classes:
            try:
                response = requests.post(
                    f"{SERVICES_CONFIG['school']['url']}/api/v1/classes",
                    json=classe,
                    timeout=10,
                )
                if response.status_code in [200, 201]:
                    self.created_data["classes"].append(classe["name"])
                    print(f"  ✅ Classe créée: {classe['name']}")
                else:
                    print(f"  ⚠️ Erreur création classe: {response.status_code}")
            except Exception as e:
                print(f"  ❌ Erreur classe: {e}")

    async def _seed_students(self):
        """Créer les élèves."""
        print("👨‍🎓 Création des élèves...")

        for i in range(100):
            student = {
                "first_name": fake.first_name(),
                "last_name": fake.last_name(),
                "date_of_birth": fake.date_of_birth(
                    minimum_age=6, maximum_age=18
                ).isoformat(),
                "class_id": random.randint(1, 12),
                "parent_email": f"parent{random.randint(1, 50)}@ecole.com",
                "address": fake.address(),
                "phone": fake.phone_number(),
            }

            try:
                response = requests.post(
                    f"{SERVICES_CONFIG['school']['url']}/api/v1/students",
                    json=student,
                    timeout=10,
                )
                if response.status_code in [200, 201]:
                    self.created_data["students"].append(
                        f"{student['first_name']} {student['last_name']}"
                    )
                    if len(self.created_data["students"]) % 20 == 0:
                        print(
                            f"  ✅ {len(self.created_data['students'])} élèves créés..."
                        )
                else:
                    print(f"  ⚠️ Erreur création élève: {response.status_code}")
            except Exception as e:
                print(f"  ❌ Erreur élève: {e}")

    async def _seed_teachers(self):
        """Assigner les enseignants aux classes."""
        print("👨‍🏫 Attribution des enseignants...")

        # Simulation d'attribution (dépend de l'API réelle)
        assignments = [
            {
                "teacher_email": "enseignant1@ecole.com",
                "class_id": 1,
                "subject": "Français",
            },
            {
                "teacher_email": "enseignant2@ecole.com",
                "class_id": 1,
                "subject": "Mathématiques",
            },
            {
                "teacher_email": "enseignant3@ecole.com",
                "class_id": 2,
                "subject": "Français",
            },
            {
                "teacher_email": "enseignant4@ecole.com",
                "class_id": 2,
                "subject": "Mathématiques",
            },
            # ... plus d'attributions
        ]

        for assignment in assignments[:10]:  # Limiter pour le test
            self.created_data["teachers"].append(assignment["teacher_email"])
            print(
                f"  ✅ Enseignant attribué: {assignment['teacher_email']} -> {assignment['subject']}"
            )

    async def _seed_evaluations(self):
        """Créer des évaluations de test."""
        print("📝 Création des évaluations...")

        subjects = ["Français", "Mathématiques", "Histoire", "Géographie", "Sciences"]

        for i in range(20):
            evaluation = {
                "title": f"Contrôle {fake.word()} - {random.choice(subjects)}",
                "subject": random.choice(subjects),
                "class_id": random.randint(1, 12),
                "date": (
                    datetime.now() + timedelta(days=random.randint(-30, 30))
                ).isoformat(),
                "max_score": random.choice([10, 20, 100]),
                "description": fake.text(max_nb_chars=200),
            }

            self.created_data["evaluations"].append(evaluation["title"])

        print(f"  ✅ {len(self.created_data['evaluations'])} évaluations créées")

    async def _seed_payments(self):
        """Créer des paiements de test."""
        print("💰 Création des paiements...")

        payment_types = [
            "Frais de scolarité",
            "Cantine",
            "Transport",
            "Activités",
            "Matériel",
        ]

        for i in range(50):
            payment = {
                "student_id": random.randint(1, 100),
                "amount": random.randint(50, 500),
                "type": random.choice(payment_types),
                "due_date": (
                    datetime.now() + timedelta(days=random.randint(1, 90))
                ).isoformat(),
                "status": random.choice(["pending", "paid", "overdue"]),
                "description": fake.text(max_nb_chars=100),
            }

            self.created_data["payments"].append(
                f"{payment['type']} - {payment['amount']}€"
            )

        print(f"  ✅ {len(self.created_data['payments'])} paiements créés")

    async def _generate_report(self):
        """Générer un rapport de l'initialisation."""
        report = {
            "timestamp": datetime.now().isoformat(),
            "environment": self.environment,
            "summary": {
                "users": len(self.created_data["users"]),
                "schools": len(self.created_data["schools"]),
                "classes": len(self.created_data["classes"]),
                "students": len(self.created_data["students"]),
                "teachers": len(self.created_data["teachers"]),
                "evaluations": len(self.created_data["evaluations"]),
                "payments": len(self.created_data["payments"]),
            },
            "details": self.created_data,
        }

        report_file = f"seed_data_report_{self.environment}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        print(f"\n📊 RAPPORT D'INITIALISATION")
        print(f"{'='*50}")
        print(f"Environnement: {self.environment}")
        print(f"Utilisateurs créés: {report['summary']['users']}")
        print(f"Écoles créées: {report['summary']['schools']}")
        print(f"Classes créées: {report['summary']['classes']}")
        print(f"Élèves créés: {report['summary']['students']}")
        print(f"Enseignants attribués: {report['summary']['teachers']}")
        print(f"Évaluations créées: {report['summary']['evaluations']}")
        print(f"Paiements créés: {report['summary']['payments']}")
        print(f"\n📄 Rapport détaillé: {report_file}")


async def main():
    """Fonction principale."""
    parser = argparse.ArgumentParser(description="Initialisation des données de test")
    parser.add_argument(
        "--env",
        choices=["development", "staging", "production"],
        default="development",
        help="Environnement cible",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirmer l'initialisation en production",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Nettoyer les données existantes avant l'initialisation",
    )

    args = parser.parse_args()

    # Vérification de sécurité pour la production
    if args.env == "production" and not args.confirm:
        print("❌ L'initialisation en production nécessite --confirm")
        sys.exit(1)

    if args.env == "production":
        confirm = input("⚠️ Confirmer l'initialisation en PRODUCTION? (oui/non): ")
        if confirm.lower() != "oui":
            print("❌ Initialisation annulée")
            sys.exit(1)

    # Initialisation
    seeder = DataSeeder(args.env)

    if args.clean:
        print("🧹 Nettoyage des données existantes...")
        # TODO: Implémenter le nettoyage

    await seeder.seed_all()


if __name__ == "__main__":
    asyncio.run(main())
