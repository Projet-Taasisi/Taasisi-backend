#!/usr/bin/env python3
"""
Script pour initialiser une école test avec des données simulées
pour le système multi-tenant des écoles secondaires en RDC.
"""
import sys
import os
from pathlib import Path

# Ajouter le répertoire parent au PYTHONPATH
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from app.db.database import SessionLocal, engine
from app.utils.tenant_deployment import TenantDeploymentService
from app.db.models.users import User, RoleEnum
from app.db.models.ecoles import Ecole, AnneeScolaire, Periode
from app.db.models.classes import Classe, NiveauEnum, OptionEnum
from app.db.models.eleves import Eleve, ParentEleve
from app.db.models.cours import Cours, CoursClasse, CoursEnseignant
from datetime import datetime, timedelta
import random

def create_test_school(db: Session):
    """Crée une école test avec toutes les données associées"""
    print("Création de l'école test...")
    
    # 1. Créer l'école
    ecole = TenantDeploymentService.create_tenant(
        db=db,
        nom="Collège Saint-François de Sales",
        adresse="Avenue de la Liberté 123, Kinshasa",
        ville="Kinshasa",
        province="Kinshasa",
        pays="République Démocratique du Congo",
        telephone="+243 123 456 789",
        email="info@csfrancoissales.cd",
        site_web="www.csfrancoissales.cd",
        logo_url=None,
        description="Collège d'excellence fondé en 1960, offrant un enseignement de qualité de la 7ème aux humanités."
    )
    
    print(f"École créée: {ecole.nom} (ID: {ecole.id})")
    
    # 2. Créer l'année scolaire et les périodes
    annee = AnneeScolaire(
        annee="2024-2025",
        date_debut=datetime(2024, 9, 5),
        date_fin=datetime(2025, 7, 5),
        est_active=True,
        ecole_id=ecole.id
    )
    db.add(annee)
    db.flush()
    
    periodes = [
        Periode(
            nom="Première période",
            date_debut=datetime(2024, 9, 5),
            date_fin=datetime(2024, 11, 5),
            ordre=1,
            est_cloturee=False,
            annee_scolaire_id=annee.id,
            ecole_id=ecole.id
        ),
        Periode(
            nom="Deuxième période",
            date_debut=datetime(2024, 11, 6),
            date_fin=datetime(2025, 1, 20),
            ordre=2,
            est_cloturee=False,
            annee_scolaire_id=annee.id,
            ecole_id=ecole.id
        ),
        Periode(
            nom="Troisième période",
            date_debut=datetime(2025, 1, 21),
            date_fin=datetime(2025, 4, 5),
            ordre=3,
            est_cloturee=False,
            annee_scolaire_id=annee.id,
            ecole_id=ecole.id
        ),
        Periode(
            nom="Quatrième période",
            date_debut=datetime(2025, 4, 6),
            date_fin=datetime(2025, 7, 5),
            ordre=4,
            est_cloturee=False,
            annee_scolaire_id=annee.id,
            ecole_id=ecole.id
        )
    ]
    
    for periode in periodes:
        db.add(periode)
    
    db.flush()
    print(f"Année scolaire {annee.annee} et {len(periodes)} périodes créées")
    
    # 3. Créer les utilisateurs administratifs
    prefet = User(
        nom="Mutombo",
        prenom="Jean",
        email="prefet@csfrancoissales.cd",
        telephone="+243 123 456 001",
        adresse="Avenue des Éducateurs 45, Kinshasa",
        role=RoleEnum.PREFET,
        est_actif=True,
        ecole_id=ecole.id,
        hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
    )
    
    directeur_etudes = User(
        nom="Kabongo",
        prenom="Pierre",
        email="dir.etudes@csfrancoissales.cd",
        telephone="+243 123 456 002",
        adresse="Avenue des Savants 78, Kinshasa",
        role=RoleEnum.DIRECTEUR_ETUDES,
        est_actif=True,
        ecole_id=ecole.id,
        hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
    )
    
    directeur_discipline = User(
        nom="Kasongo",
        prenom="Marie",
        email="dir.discipline@csfrancoissales.cd",
        telephone="+243 123 456 003",
        adresse="Avenue de la Discipline 23, Kinshasa",
        role=RoleEnum.DIRECTEUR_DISCIPLINE,
        est_actif=True,
        ecole_id=ecole.id,
        hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
    )
    
    secretaire = User(
        nom="Mukendi",
        prenom="Claire",
        email="secretaire@csfrancoissales.cd",
        telephone="+243 123 456 004",
        adresse="Avenue du Secrétariat 12, Kinshasa",
        role=RoleEnum.SECRETAIRE,
        est_actif=True,
        ecole_id=ecole.id,
        hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
    )
    
    comptable = User(
        nom="Mwamba",
        prenom="Paul",
        email="comptable@csfrancoissales.cd",
        telephone="+243 123 456 005",
        adresse="Avenue de la Trésorerie 56, Kinshasa",
        role=RoleEnum.COMPTABLE,
        est_actif=True,
        ecole_id=ecole.id,
        hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
    )
    
    admins = [prefet, directeur_etudes, directeur_discipline, secretaire, comptable]
    for admin in admins:
        db.add(admin)
    
    db.flush()
    print(f"{len(admins)} administrateurs créés")
    
    # 4. Créer les classes
    classes = []
    
    # 7ème année
    for section in ["A", "B", "C", "D"]:
        classe = Classe(
            nom=f"7ème {section}",
            niveau=NiveauEnum.SEPTIEME,
            option=OptionEnum.GENERALE,
            section=section,
            annee_scolaire=annee.annee,
            ecole_id=ecole.id,
            titulaire_id=None  # À assigner plus tard
        )
        classes.append(classe)
    
    # 8ème année
    for section in ["A", "B", "C"]:
        classe = Classe(
            nom=f"8ème {section}",
            niveau=NiveauEnum.HUITIEME,
            option=OptionEnum.GENERALE,
            section=section,
            annee_scolaire=annee.annee,
            ecole_id=ecole.id,
            titulaire_id=None  # À assigner plus tard
        )
        classes.append(classe)
    
    # 1ère des humanités
    for option in [OptionEnum.SCIENTIFIQUE, OptionEnum.COMMERCIALE_GESTION, OptionEnum.PEDAGOGIE_GENERALE]:
        classe = Classe(
            nom=f"1ère {option.value.capitalize()}",
            niveau=NiveauEnum.PREMIERE,
            option=option,
            section=None,
            annee_scolaire=annee.annee,
            ecole_id=ecole.id,
            titulaire_id=None  # À assigner plus tard
        )
        classes.append(classe)
    
    # 2ème des humanités
    for option in [OptionEnum.SCIENTIFIQUE, OptionEnum.COMMERCIALE_GESTION]:
        classe = Classe(
            nom=f"2ème {option.value.capitalize()}",
            niveau=NiveauEnum.DEUXIEME,
            option=option,
            section=None,
            annee_scolaire=annee.annee,
            ecole_id=ecole.id,
            titulaire_id=None  # À assigner plus tard
        )
        classes.append(classe)
    
    # 3ème des humanités (finalistes)
    for option in [OptionEnum.SCIENTIFIQUE, OptionEnum.COMMERCIALE_GESTION]:
        classe = Classe(
            nom=f"3ème {option.value.capitalize()}",
            niveau=NiveauEnum.TROISIEME,
            option=option,
            section=None,
            annee_scolaire=annee.annee,
            ecole_id=ecole.id,
            titulaire_id=None  # À assigner plus tard
        )
        classes.append(classe)
    
    for classe in classes:
        db.add(classe)
    
    db.flush()
    print(f"{len(classes)} classes créées")
    
    # 5. Créer les enseignants et assigner les titulaires
    enseignants = []
    prenoms = ["Jacques", "Robert", "Anne", "Sophie", "Patrice", "Jeanne", "Marc", "Diane", "Michel", "Lucie",
              "François", "Thérèse", "Joseph", "Yvette", "Léon", "Bernadette", "Pascal", "Monique", "Bernard", "Sylvie"]
    noms = ["Ilunga", "Mbala", "Nzuzi", "Lumumba", "Tshisekedi", "Mwamba", "Kabila", "Mbeki", "Mukendi", "Tshibanda",
           "Kalala", "Kapinga", "Kayembe", "Mbuyi", "Tshilumba", "Ngalula", "Kanku", "Tshibangu", "Mukeba", "Ntumba"]
    
    for i in range(20):
        enseignant = User(
            nom=random.choice(noms),
            prenom=random.choice(prenoms),
            email=f"enseignant{i+1}@csfrancoissales.cd",
            telephone=f"+243 123 45{i+10:03d}",
            adresse=f"Avenue des Enseignants {i+1}, Kinshasa",
            role=RoleEnum.ENSEIGNANT,
            est_actif=True,
            ecole_id=ecole.id,
            hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
        )
        enseignants.append(enseignant)
        db.add(enseignant)
    
    db.flush()
    print(f"{len(enseignants)} enseignants créés")
    
    # Assigner les titulaires aux classes
    for i, classe in enumerate(classes):
        classe.titulaire_id = enseignants[i % len(enseignants)].id
        db.add(classe)
    
    db.flush()
    print("Titulaires assignés aux classes")
    
    # 6. Créer les cours
    cours_liste = [
        {"nom": "Mathématiques", "code": "MATH", "description": "Cours de mathématiques"},
        {"nom": "Français", "code": "FRA", "description": "Cours de français"},
        {"nom": "Anglais", "code": "ANG", "description": "Cours d'anglais"},
        {"nom": "Sciences", "code": "SCI", "description": "Cours de sciences"},
        {"nom": "Informatique", "code": "INFO", "description": "Cours d'informatique"},
        {"nom": "Physique", "code": "PHY", "description": "Cours de physique"},
        {"nom": "Chimie", "code": "CHIM", "description": "Cours de chimie"},
        {"nom": "Biologie", "code": "BIO", "description": "Cours de biologie"},
        {"nom": "Histoire", "code": "HIST", "description": "Cours d'histoire"},
        {"nom": "Géographie", "code": "GEO", "description": "Cours de géographie"},
        {"nom": "Éducation civique", "code": "EDCIV", "description": "Cours d'éducation civique"},
        {"nom": "Économie", "code": "ECO", "description": "Cours d'économie"},
        {"nom": "Comptabilité", "code": "COMPT", "description": "Cours de comptabilité"},
        {"nom": "Philosophie", "code": "PHILO", "description": "Cours de philosophie"},
        {"nom": "Éducation physique", "code": "EDPHY", "description": "Cours d'éducation physique"}
    ]
    
    cours_objets = []
    for cours_data in cours_liste:
        cours = Cours(
            nom=cours_data["nom"],
            code=cours_data["code"],
            description=cours_data["description"],
            ecole_id=ecole.id
        )
        cours_objets.append(cours)
        db.add(cours)
    
    db.flush()
    print(f"{len(cours_objets)} cours créés")
    
    # 7. Assigner des cours aux classes avec les enseignants
    for classe in classes:
        # Sélectionner 8-10 cours aléatoires pour chaque classe
        nombre_cours = random.randint(8, 10)
        cours_pour_classe = random.sample(cours_objets, nombre_cours)
        
        for cours in cours_pour_classe:
            # Assigner un enseignant aléatoire à ce cours pour cette classe
            enseignant = random.choice(enseignants)
            
            cours_classe = CoursClasse(
                cours_id=cours.id,
                classe_id=classe.id,
                ecole_id=ecole.id
            )
            db.add(cours_classe)
            
            cours_enseignant = CoursEnseignant(
                cours_id=cours.id,
                enseignant_id=enseignant.id,
                classe_id=classe.id,
                ecole_id=ecole.id
            )
            db.add(cours_enseignant)
    
    db.flush()
    print("Cours assignés aux classes avec des enseignants")
    
    # 8. Créer des élèves et leurs parents
    prenoms_eleves = ["Jean", "Marie", "Pierre", "Sophie", "André", "Claire", "Paul", "Jeanne", 
                     "Michel", "Anne", "Thomas", "Isabelle", "François", "Monique", "David", "Julie"]
    noms_eleves = ["Kabongo", "Mbuyi", "Mukendi", "Tshilumba", "Kalala", "Ngalula", "Tshibangu", 
                  "Mutombo", "Kabeya", "Ntumba", "Mulumba", "Ngoyi", "Tshisekedi", "Kalonji", "Mputu", "Ilunga"]
    
    # Liste pour stocker tous les élèves créés
    eleves_crees = []
    
    # Pour chaque classe, créer 15-20 élèves
    for classe in classes:
        nombre_eleves = random.randint(15, 20)
        
        for i in range(nombre_eleves):
            # Générer des données aléatoires pour l'élève
            prenom = random.choice(prenoms_eleves)
            nom = random.choice(noms_eleves)
            sexe = random.choice(["M", "F"])
            
            # Générer une date de naissance en fonction du niveau de la classe
            annee_base = 2025 - 12  # 12 ans pour les élèves de 7ème en 2025
            
            if classe.niveau == NiveauEnum.SEPTIEME:
                annee_naissance = annee_base - random.randint(0, 1)
            elif classe.niveau == NiveauEnum.HUITIEME:
                annee_naissance = annee_base - random.randint(1, 2) - 1
            elif classe.niveau == NiveauEnum.PREMIERE:
                annee_naissance = annee_base - random.randint(2, 3) - 2
            elif classe.niveau == NiveauEnum.DEUXIEME:
                annee_naissance = annee_base - random.randint(3, 4) - 3
            else:  # TROISIEME
                annee_naissance = annee_base - random.randint(4, 5) - 4
            
            mois_naissance = random.randint(1, 12)
            jour_naissance = random.randint(1, 28)
            date_naissance = datetime(annee_naissance, mois_naissance, jour_naissance)
            
            # Créer un matricule unique
            matricule = f"CS{datetime.now().year % 100}{classe.niveau.value[0]}{i+1:03d}"
            
            # Créer l'élève
            eleve = Eleve(
                matricule=matricule,
                nom=nom,
                postnom=random.choice(noms_eleves),
                prenom=prenom,
                genre=sexe,
                date_naissance=date_naissance,
                lieu_naissance="Kinshasa",
                adresse=f"Avenue {random.randint(1, 100)}, Quartier {random.choice(['Matonge', 'Limete', 'Gombe', 'Ngaliema'])}, Kinshasa",
                telephone=None,  # Les élèves n'ont généralement pas de téléphone
                email=None,
                photo_url=None,
                est_actif=True,
                ecole_id=ecole.id,
                classe_id=classe.id
            )
            
            db.add(eleve)
            db.flush()  # Pour obtenir l'ID de l'élève
            
            eleves_crees.append(eleve)
            
            # Créer 1 ou 2 parents pour l'élève
            nombre_parents = random.randint(1, 2)
            
            for j in range(nombre_parents):
                est_pere = (j == 0)  # Premier parent = père, deuxième = mère
                
                parent = User(
                    nom=nom if est_pere else random.choice(noms_eleves),
                    prenom=random.choice(prenoms_eleves),
                    email=f"parent.{nom.lower()}.{j+1}@example.com",
                    telephone=f"+243 9{random.randint(10000000, 99999999)}",
                    adresse=eleve.adresse,  # Même adresse que l'élève
                    role=RoleEnum.PARENT,
                    est_actif=True,
                    ecole_id=ecole.id,
                    hashed_password="$2b$12$Fh/UT.cVvOkm2nFshpD/U.vPbzJD3eUuZtjKCwbnnNE7BJ2wgw4cO"  # mot_de_passe
                )
                
                db.add(parent)
                db.flush()  # Pour obtenir l'ID du parent
                
                # Créer la relation parent-élève
                relation_parent_eleve = ParentEleve(
                    relation="Père" if est_pere else "Mère",
                    est_contact_principal=est_pere,  # Le père est le contact principal par défaut
                    peut_voir_notes=True,
                    peut_voir_presences=True,
                    peut_voir_discipline=True,
                    parent_id=parent.id,
                    eleve_id=eleve.id
                )
                
                db.add(relation_parent_eleve)
    
    db.flush()
    print(f"{len(eleves_crees)} élèves créés avec leurs parents")
    
    # Finaliser la transaction
    db.commit()
    print("\nInitialisation des données de test terminée avec succès !")
    return ecole

def main():
    # Créer le répertoire scripts s'il n'existe pas
    os.makedirs(Path(__file__).parent, exist_ok=True)
    
    try:
        db = SessionLocal()
        create_test_school(db)
    finally:
        db.close()

if __name__ == "__main__":
    main()
