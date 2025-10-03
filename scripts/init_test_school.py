#!/usr/bin/env python3
"""
Script simplifié pour initialiser une école test avec des données simulées
pour le système multi-tenant des écoles secondaires en RDC.
"""
import sys
import os
from pathlib import Path

# Ajouter le répertoire parent au PYTHONPATH
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from app.db.database import SessionLocal
from app.db.models.ecoles import Ecole, AnneeScolaire, Periode
from app.db.models.users import User, RoleEnum
from app.db.models.classes import Classe, NiveauEnum, OptionEnum
from app.db.models.eleves import Eleve, GenreEnum
from sqlalchemy import text

from app.db.models.cours import Cours, CoursClasse, CoursEnseignant
from datetime import datetime
import random
import bcrypt

# Garder une trace des emails et matricules utilisés
email_utilises = set()
matricule_utilises = set()

def create_test_school(db: Session):
    """Crée une école test avec toutes les données associées"""
    print("Création de l'école test...")
    
    # 1. Créer l'école
    ecole = Ecole(
        nom="Collège Saint-François de Sales",
        adresse="Avenue de la Liberté 123, Kinshasa",
        ville="Kinshasa",
        telephone="+243 123 456 789",
        email="info@csfrancoissales.cd",
        logo=None,
        est_active=True
    )
    
    db.add(ecole)
    db.flush()
    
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
            annee_scolaire_id=annee.id
        ),
        Periode(
            nom="Deuxième période",
            date_debut=datetime(2024, 11, 6),
            date_fin=datetime(2025, 1, 20),
            ordre=2,
            est_cloturee=False,
            annee_scolaire_id=annee.id
        ),
        Periode(
            nom="Troisième période",
            date_debut=datetime(2025, 1, 21),
            date_fin=datetime(2025, 4, 5),
            ordre=3,
            est_cloturee=False,
            annee_scolaire_id=annee.id
        ),
        Periode(
            nom="Quatrième période",
            date_debut=datetime(2025, 4, 6),
            date_fin=datetime(2025, 7, 5),
            ordre=4,
            est_cloturee=False,
            annee_scolaire_id=annee.id
        )
    ]
    
    for periode in periodes:
        db.add(periode)
    
    db.flush()
    print(f"Année scolaire {annee.annee} et {len(periodes)} périodes créées")
    
    # Générer un mot de passe haché pour tous les utilisateurs
    # Le mot de passe en clair est "mot_de_passe"
    hashed_password = bcrypt.hashpw("mot_de_passe".encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    
    # 3. Créer les utilisateurs administratifs
    prefet = User(
        nom="Mutombo",
        prenom="Jean",
        email="prefet@csfrancoissales.cd",
        telephone="+243 123 456 001",
        role=RoleEnum.PREFET,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    
    directeur_etudes = User(
        nom="Kabongo",
        prenom="Pierre",
        email="dir.etudes@csfrancoissales.cd",
        telephone="+243 123 456 002",
        role=RoleEnum.DIRECTEUR_ETUDES,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    
    directeur_discipline = User(
        nom="Kasongo",
        prenom="Marie",
        email="dir.discipline@csfrancoissales.cd",
        telephone="+243 123 456 003",
        role=RoleEnum.DIRECTEUR_DISCIPLINE,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    
    secretaire = User(
        nom="Lukusa",
        prenom="Jeanne",
        email="secretaire@csfrancoissales.cd",
        telephone="+243 123 456 004",
        role=RoleEnum.SECRETAIRE,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    
    comptable = User(
        nom="Mwamba",
        prenom="Paul",
        email="comptable@csfrancoissales.cd",
        telephone="+243 123 456 005",
        role=RoleEnum.COMPTABLE,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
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
            role=RoleEnum.ENSEIGNANT,
            is_active=True,
            ecole_id=ecole.id,
            hashed_password=hashed_password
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
            description=cours_data["description"]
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
                ponderation=100  # Valeur par défaut pour la pondération
            )
            db.add(cours_classe)
            
            db.flush()  # Pour obtenir l'ID de cours_classe
            
            # Créer la relation entre l'enseignant et le cours-classe
            cours_enseignant = CoursEnseignant(
                cours_classe_id=cours_classe.id,
                enseignant_id=enseignant.id,
                date_debut=datetime.now()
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
            
            # Générer un matricule unique pour l'élève
            # Niveau est un enum, on doit accéder à sa valeur
            niveau_str = classe.niveau.value if classe.niveau else "X"
            # Section peut être None pour certains niveaux
            section_str = classe.section[0] if classe.section else "X"
            
            prefix = f"{niveau_str[0]}{section_str}{datetime.now().year}"
            matricule_counter = i + 1
            matricule = f"{prefix}{matricule_counter:03d}"
            
            # S'assurer que le matricule est unique
            while matricule in matricule_utilises:
                matricule_counter += 1
                matricule = f"{prefix}{matricule_counter:03d}"
            
            matricule_utilises.add(matricule)
            
            # Générer une adresse unique pour l'élève
            adresse = f"Avenue {random.choice(['Lumumba', 'Kasa-Vubu', 'Mobutu', 'Kasavubu', 'Sendwe'])}, {random.randint(1, 999)}"
            
            eleve = Eleve(
                matricule=matricule,
                nom=nom,
                postnom=random.choice(noms_eleves),
                prenom=prenom,
                genre=sexe,
                date_naissance=date_naissance,
                lieu_naissance="Kinshasa",
                adresse=adresse,
                telephone=f"+243 9{random.randint(10000000, 99999999)}",
                email=None,  # Email facultatif pour les élèves
                date_inscription=datetime.now(),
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
                
                # Générer un email unique pour le parent
                parent_nom = nom if est_pere else random.choice(noms_eleves)
                parent_prenom = random.choice(prenoms_eleves)
                
                # S'assurer que l'email est unique
                email_base = f"parent.{parent_nom.lower()}.{parent_prenom.lower()}"
                email_suffixe = 1
                email_parent = f"{email_base}@example.com"
                
                while email_parent in email_utilises:
                    email_suffixe += 1
                    email_parent = f"{email_base}.{email_suffixe}@example.com"
                
                email_utilises.add(email_parent)
                
                parent = User(
                    nom=parent_nom,
                    prenom=parent_prenom,
                    email=email_parent,
                    telephone=f"+243 9{random.randint(10000000, 99999999)}",
                    role=RoleEnum.PARENT,
                    is_active=True,
                    ecole_id=ecole.id,
                    hashed_password=hashed_password
                )
                
                db.add(parent)
                db.flush()  # Pour obtenir l'ID du parent
                
                # Créer la relation parent-élève en utilisant une requête SQL directe
                relation = "Père" if est_pere else "Mère"
                db.execute(
                    text("INSERT INTO eleves_parents (relation, parent_id, eleve_id) VALUES (:relation, :parent_id, :eleve_id)"),
                    {"relation": relation, "parent_id": parent.id, "eleve_id": eleve.id}
                )
    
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
