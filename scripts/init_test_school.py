"""
Script pour initialiser une école de test avec des données de base
"""
import bcrypt
import random
from datetime import datetime, date, timedelta
import contextlib

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship

from app.db.database import get_db
from app.db.models.users import User, RoleEnum
from app.db.models.ecoles import Ecole, AnneeScolaire, Periode
from app.db.models.classes import Classe
from app.db.models.eleves import Eleve, GenreEnum
from app.db.models.cours import Cours, CoursClasse, CoursEnseignant

# Définir une version simplifiée du modèle EleveParent qui correspond à la structure actuelle de la BD
Base = declarative_base()

class EleveParentSimple(Base):
    """Version simplifiée pour correspondre à la structure actuelle de la BD"""
    __tablename__ = "eleves_parents"
    
    id = Column(Integer, primary_key=True, index=True)
    relation = Column(String)  # Père, Mère, Tuteur, etc.
    
    # Relations
    parent_id = Column(Integer, ForeignKey("users.id"))
    eleve_id = Column(Integer, ForeignKey("eleves.id"))


def create_test_school(db):
    """Créer une école de test avec des données initiales"""
    
    # 1. Créer l'école
    print("Création de l'école test...")
    ecole = Ecole(
        nom="Collège Saint-François de Sales",
        adresse="123 Avenue des Écoles, Kinshasa",
        telephone="+243 123456789",
        email="contact@csfs.edu.cd",
        site_web="https://www.csfs.edu.cd",
        logo_url=None,
        est_active=True
    )
    db.add(ecole)
    db.flush()
    print(f"École créée: {ecole.nom} (ID: {ecole.id})")
    
    # 2. Créer l'année scolaire et les périodes
    annee_scolaire = AnneeScolaire(
        nom="2024-2025",
        date_debut=date(2024, 9, 1),
        date_fin=date(2025, 7, 15),
        est_active=True,
        ecole_id=ecole.id
    )
    db.add(annee_scolaire)
    db.flush()
    
    # Créer les 4 périodes de l'année scolaire
    periodes = []
    noms_periodes = ["Première période", "Deuxième période", "Troisième période", "Quatrième période"]
    dates_debut = [date(2024, 9, 1), date(2024, 11, 15), date(2025, 2, 1), date(2025, 4, 15)]
    dates_fin = [date(2024, 11, 14), date(2025, 1, 31), date(2025, 4, 14), date(2025, 7, 15)]
    
    for i in range(4):
        periode = Periode(
            nom=noms_periodes[i],
            date_debut=dates_debut[i],
            date_fin=dates_fin[i],
            est_cloturee=False,
            annee_scolaire_id=annee_scolaire.id
        )
        db.add(periode)
        periodes.append(periode)
    
    db.flush()
    print(f"Année scolaire {annee_scolaire.nom} et 4 périodes créées")
    
    # 3. Créer les utilisateurs administratifs
    # Mot de passe commun pour faciliter les tests
    password = "Testpass1!"
    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    # Créer le Préfet
    prefet = User(
        nom="Dupont",
        prenom="Jean",
        email="prefet@csfs.edu.cd",
        telephone="+243 987654321",
        role=RoleEnum.PREFET,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    db.add(prefet)
    
    # Créer le Directeur des Études
    dir_etudes = User(
        nom="Kabongo",
        prenom="Marie",
        email="dir.etudes@csfs.edu.cd",
        telephone="+243 987654322",
        role=RoleEnum.DIRECTEUR_ETUDES,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    db.add(dir_etudes)
    
    # Créer le Directeur de Discipline
    dir_discipline = User(
        nom="Mumbwa",
        prenom="Pierre",
        email="dir.discipline@csfs.edu.cd",
        telephone="+243 987654323",
        role=RoleEnum.DIRECTEUR_DISCIPLINE,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    db.add(dir_discipline)
    
    # Créer le Secrétaire
    secretaire = User(
        nom="Tshibola",
        prenom="Sophie",
        email="secretaire@csfs.edu.cd",
        telephone="+243 987654324",
        role=RoleEnum.SECRETAIRE,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    db.add(secretaire)
    
    # Créer le Comptable
    comptable = User(
        nom="Mukeba",
        prenom="André",
        email="comptable@csfs.edu.cd",
        telephone="+243 987654325",
        role=RoleEnum.COMPTABLE,
        is_active=True,
        ecole_id=ecole.id,
        hashed_password=hashed_password
    )
    db.add(comptable)
    
    db.flush()
    print("5 administrateurs créés")
    
    # 4. Créer les classes
    classes = []
    
    # 1er Cycle
    classes_1er_cycle = [
        {"nom": "7ème A", "niveau": "7ème", "section": "Générale", "cycle": "1er Cycle"},
        {"nom": "7ème B", "niveau": "7ème", "section": "Générale", "cycle": "1er Cycle"},
        {"nom": "8ème A", "niveau": "8ème", "section": "Générale", "cycle": "1er Cycle"},
        {"nom": "8ème B", "niveau": "8ème", "section": "Générale", "cycle": "1er Cycle"},
    ]
    
    # 2ème Cycle - Scientifique
    classes_scientifique = [
        {"nom": "1ère Scientifique", "niveau": "1ère", "section": "Scientifique", "cycle": "2ème Cycle"},
        {"nom": "2ème Scientifique", "niveau": "2ème", "section": "Scientifique", "cycle": "2ème Cycle"},
        {"nom": "3ème Scientifique", "niveau": "3ème", "section": "Scientifique", "cycle": "2ème Cycle"},
    ]
    
    # 2ème Cycle - Littéraire
    classes_litteraire = [
        {"nom": "1ère Littéraire", "niveau": "1ère", "section": "Littéraire", "cycle": "2ème Cycle"},
        {"nom": "2ème Littéraire", "niveau": "2ème", "section": "Littéraire", "cycle": "2ème Cycle"},
        {"nom": "3ème Littéraire", "niveau": "3ème", "section": "Littéraire", "cycle": "2ème Cycle"},
    ]
    
    # 2ème Cycle - Commerciale
    classes_commerciale = [
        {"nom": "1ère Commerciale", "niveau": "1ère", "section": "Commerciale", "cycle": "2ème Cycle"},
        {"nom": "2ème Commerciale", "niveau": "2ème", "section": "Commerciale", "cycle": "2ème Cycle"},
        {"nom": "3ème Commerciale", "niveau": "3ème", "section": "Commerciale", "cycle": "2ème Cycle"},
    ]
    
    # 2ème Cycle - Pédagogique
    classes_pedagogique = [
        {"nom": "1ère Pédagogique", "niveau": "1ère", "section": "Pédagogique", "cycle": "2ème Cycle"},
        {"nom": "2ème Pédagogique", "niveau": "2ème", "section": "Pédagogique", "cycle": "2ème Cycle"},
        {"nom": "3ème Pédagogique", "niveau": "3ème", "section": "Pédagogique", "cycle": "2ème Cycle"},
    ]
    
    toutes_classes = classes_1er_cycle + classes_scientifique + classes_litteraire + classes_commerciale + classes_pedagogique
    
    # Sélectionner un sous-ensemble de classes pour simplifier
    classes_a_creer = classes_1er_cycle + classes_scientifique + classes_litteraire
    
    for classe_data in classes_a_creer:
        classe = Classe(
            nom=classe_data["nom"],
            niveau=classe_data["niveau"],
            section=classe_data["section"],
            cycle=classe_data["cycle"],
            capacite=40,
            est_active=True,
            ecole_id=ecole.id,
            annee_scolaire_id=annee_scolaire.id
        )
        db.add(classe)
        classes.append(classe)
    
    db.flush()
    print(f"{len(classes)} classes créées")
    
    # 5. Créer des enseignants
    enseignants = []
    prenoms = ["Jean", "Marie", "Pierre", "Sophie", "André", "Claire", "Paul", "Jeanne", 
              "Michel", "Anne", "Thomas", "Isabelle", "François", "Monique", "David", "Julie"]
    noms = ["Diop", "Ndiaye", "Sow", "Mbengue", "Faye", "Sarr", "Diouf", "Gueye", "Cissé", 
           "Thiam", "Ba", "Fall", "Diallo", "Touré", "Wane", "Sambou"]
    
    # Créer 20 enseignants
    for i in range(20):
        enseignant = User(
            nom=random.choice(noms),
            prenom=random.choice(prenoms),
            email=f"enseignant{i+1}@csfs.edu.cd",
            telephone=f"+243 9{random.randint(10000000, 99999999)}",
            role=RoleEnum.ENSEIGNANT,
            is_active=True,
            ecole_id=ecole.id,
            hashed_password=hashed_password
        )
        db.add(enseignant)
        enseignants.append(enseignant)
    
    db.flush()
    print(f"{len(enseignants)} enseignants créés")
    
    # 6. Assigner des titulaires aux classes
    for classe in classes:
        titulaire = random.choice(enseignants)
        classe.titulaire_id = titulaire.id
        
        # S'assurer de ne pas assigner un enseignant comme titulaire de plusieurs classes
        enseignants.remove(titulaire)
        if not enseignants:  # Si tous les enseignants sont déjà titulaires
            break
    
    db.flush()
    print("Titulaires assignés aux classes")
    
    # 7. Créer des cours et les assigner aux classes avec des enseignants
    cours_liste = [
        {"nom": "Mathématiques", "code": "MATH", "description": "Cours de mathématiques générales"},
        {"nom": "Français", "code": "FR", "description": "Langue et littérature française"},
        {"nom": "Anglais", "code": "ENG", "description": "Langue anglaise"},
        {"nom": "Histoire", "code": "HIST", "description": "Histoire nationale et mondiale"},
        {"nom": "Géographie", "code": "GEO", "description": "Géographie physique et humaine"},
        {"nom": "Biologie", "code": "BIO", "description": "Sciences de la vie"},
        {"nom": "Chimie", "code": "CHIM", "description": "Chimie générale et organique"},
        {"nom": "Physique", "code": "PHYS", "description": "Physique générale"},
        {"nom": "Éducation civique", "code": "EDCIV", "description": "Citoyenneté et droits civiques"},
        {"nom": "Informatique", "code": "INFO", "description": "Initiation à l'informatique"},
        {"nom": "Éducation physique", "code": "EP", "description": "Sport et activités physiques"},
        {"nom": "Dessin", "code": "DESS", "description": "Arts plastiques"},
        {"nom": "Musique", "code": "MUS", "description": "Éducation musicale"},
        {"nom": "Philosophie", "code": "PHILO", "description": "Introduction à la philosophie"},
        {"nom": "Économie", "code": "ECO", "description": "Notions d'économie"}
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
    
    # Attribuer des cours aux classes selon leur niveau et section
    for classe in classes:
        # Sélectionner un sous-ensemble de cours selon le niveau et la section
        if classe.cycle == "1er Cycle":
            cours_pour_classe = cours_objets[:10]  # Les 10 premiers cours pour le 1er cycle
        elif classe.section == "Scientifique":
            cours_pour_classe = [c for c in cours_objets if c.nom in ["Mathématiques", "Physique", "Chimie", "Biologie", "Informatique", "Français", "Anglais"]]
        elif classe.section == "Littéraire":
            cours_pour_classe = [c for c in cours_objets if c.nom in ["Français", "Anglais", "Histoire", "Géographie", "Philosophie", "Éducation civique"]]
        else:
            cours_pour_classe = random.sample(cours_objets, 7)  # 7 cours aléatoires pour les autres sections
        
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
    noms_eleves = ["Mutombo", "Kabila", "Tshisekedi", "Mukwege", "Mabika", "Lukaku", "Katembo", "Mbemba", 
                  "Kasongo", "Ilunga", "Mwamba", "Tshibangu", "Kalala", "Kabeya", "Mbuyi", "Nzuzi"]
    
    # Pour chaque classe, créer entre 15 et 25 élèves
    for classe in classes:
        nombre_eleves = random.randint(15, 25)
        
        for i in range(nombre_eleves):
            genre = random.choice([GenreEnum.MASCULIN, GenreEnum.FEMININ])
            prenom = random.choice(prenoms_eleves)
            nom = random.choice(noms_eleves)
            
            eleve = Eleve(
                matricule=f"{classe.niveau[0]}{classe.section[0]}{datetime.now().year}{i+1:03d}",
                nom=nom,
                postnom=random.choice(noms_eleves),
                prenom=prenom,
                genre=genre,
                date_naissance=date(random.randint(2005, 2010), random.randint(1, 12), random.randint(1, 28)),
                lieu_naissance="Kinshasa",
                adresse=f"{random.randint(1, 999)} Avenue {random.choice(['Lumumba', 'Kasa-Vubu', 'Mobutu', 'Kasavubu', 'Sendwe'])}",
                telephone=f"+243 9{random.randint(10000000, 99999999)}",
                email=f"{prenom.lower()}.{nom.lower()}@example.com",
                date_inscription=datetime.now(),
                est_actif=True,
                ecole_id=ecole.id,
                classe_id=classe.id
            )
            
            db.add(eleve)
            db.flush()  # Pour obtenir l'ID de l'élève
            
            # Créer 1 ou 2 parents pour chaque élève
            nombre_parents = random.randint(1, 2)
            
            for j in range(nombre_parents):
                est_pere = (j == 0)  # Premier parent = père, deuxième = mère
                
                parent = User(
                    nom=nom if est_pere else random.choice(noms_eleves),
                    prenom=random.choice(prenoms_eleves),
                    email=f"parent.{nom.lower()}.{j+1}@example.com",
                    telephone=f"+243 9{random.randint(10000000, 99999999)}",
                    role=RoleEnum.PARENT,
                    is_active=True,
                    ecole_id=ecole.id,
                    hashed_password=hashed_password
                )
                
                db.add(parent)
                db.flush()  # Pour obtenir l'ID du parent
                
                # Créer la relation parent-élève avec notre modèle simplifié
                relation_parent_eleve = EleveParentSimple(
                    relation="Père" if est_pere else "Mère",
                    parent_id=parent.id,
                    eleve_id=eleve.id
                )
                
                db.add(relation_parent_eleve)
    
    db.flush()
    print("Élèves et parents créés")
    
    # Commit toutes les modifications
    db.commit()
    print("École de test créée avec succès avec toutes les données initiales !")


def main():
    # Obtenir une session de base de données
    with contextlib.closing(next(get_db())) as db:
        create_test_school(db)


if __name__ == "__main__":
    main()
