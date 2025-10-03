"""
Script d'initialisation de la base de données pour le service de gestion des écoles
Crée des données initiales comme des types d'écoles, des années scolaires, etc.
"""

import logging
from sqlalchemy.orm import Session
from datetime import datetime, date

from ..db.database import SessionLocal
from ..models.ecole import (
    Ecole,
    AnneeScolaire,
    Periode,
    Classe,
    TypeEcole,
    NiveauScolaire,
    Section,
)
from ..utils.auth import verify_token_with_auth_service

# Configuration du logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_default_ecole(db: Session) -> Ecole:
    """Crée une école par défaut si aucune n'existe"""
    # Vérifier si une école existe déjà
    ecole = db.query(Ecole).first()
    if ecole:
        logger.info(f"École existante trouvée: {ecole.nom}")
        return ecole

    # Créer une école par défaut
    new_ecole = Ecole(
        nom="Institut Technique Congolais",
        code="ITC001",
        type=TypeEcole.TECHNIQUE,
        adresse="123 Avenue de l'Indépendance",
        ville="Kinshasa",
        province="Kinshasa",
        telephone="+243123456789",
        email="contact@itc.edu.cd",
        est_active=True,
    )

    db.add(new_ecole)
    db.commit()
    db.refresh(new_ecole)
    logger.info(f"École par défaut créée: {new_ecole.nom}")

    return new_ecole


def create_annee_scolaire(db: Session, ecole: Ecole) -> AnneeScolaire:
    """Crée une année scolaire courante si aucune n'existe pour l'école donnée"""
    # Vérifier si une année scolaire active existe déjà
    annee = (
        db.query(AnneeScolaire)
        .filter(AnneeScolaire.ecole_id == ecole.id, AnneeScolaire.est_active)
        .first()
    )

    if annee:
        logger.info(f"Année scolaire active trouvée: {annee.annee}")
        return annee

    # Créer une année scolaire courante
    now = datetime.now()
    annee_debut = now.year if now.month >= 9 else now.year - 1
    annee_fin = annee_debut + 1

    new_annee = AnneeScolaire(
        ecole_id=ecole.id,
        annee=f"{annee_debut}-{annee_fin}",
        date_debut=date(annee_debut, 9, 1),
        date_fin=date(annee_fin, 7, 31),
        est_active=True,
    )

    db.add(new_annee)
    db.commit()
    db.refresh(new_annee)
    logger.info(f"Année scolaire créée: {new_annee.annee}")

    # Créer les périodes pour cette année scolaire
    create_periodes(db, new_annee)

    return new_annee


def create_periodes(db: Session, annee: AnneeScolaire):
    """Crée les périodes d'évaluation pour l'année scolaire donnée"""
    # Définir les dates des périodes
    date_debut = annee.date_debut
    date_fin_p1 = date(date_debut.year, 11, 30)
    date_debut_p2 = date(date_debut.year, 12, 1)
    date_fin_p2 = date(date_debut.year + 1, 2, 28)
    date_debut_p3 = date(date_debut.year + 1, 3, 1)
    date_fin_p3 = date(date_debut.year + 1, 5, 31)
    date_debut_p4 = date(date_debut.year + 1, 6, 1)
    date_fin_p4 = annee.date_fin

    # Créer les périodes
    periodes = [
        Periode(
            annee_scolaire_id=annee.id,
            nom="1ère Période",
            numero=1,
            est_semestre=False,
            date_debut=date_debut,
            date_fin=date_fin_p1,
            est_cloturee=False,
        ),
        Periode(
            annee_scolaire_id=annee.id,
            nom="2ème Période",
            numero=2,
            est_semestre=False,
            date_debut=date_debut_p2,
            date_fin=date_fin_p2,
            est_cloturee=False,
        ),
        Periode(
            annee_scolaire_id=annee.id,
            nom="1er Semestre",
            numero=0,
            est_semestre=True,
            date_debut=date_debut,
            date_fin=date_fin_p2,
            est_cloturee=False,
        ),
        Periode(
            annee_scolaire_id=annee.id,
            nom="3ème Période",
            numero=3,
            est_semestre=False,
            date_debut=date_debut_p3,
            date_fin=date_fin_p3,
            est_cloturee=False,
        ),
        Periode(
            annee_scolaire_id=annee.id,
            nom="4ème Période",
            numero=4,
            est_semestre=False,
            date_debut=date_debut_p4,
            date_fin=date_fin_p4,
            est_cloturee=False,
        ),
        Periode(
            annee_scolaire_id=annee.id,
            nom="2ème Semestre",
            numero=0,
            est_semestre=True,
            date_debut=date_debut_p3,
            date_fin=date_fin_p4,
            est_cloturee=False,
        ),
    ]

    for periode in periodes:
        db.add(periode)

    db.commit()
    logger.info(f"Périodes créées pour l'année scolaire {annee.annee}")


def create_classes(db: Session, ecole: Ecole, annee: AnneeScolaire):
    """Crée des classes de démonstration pour l'école et l'année scolaire données"""
    # Vérifier si des classes existent déjà
    existing_classes = (
        db.query(Classe)
        .filter(Classe.ecole_id == ecole.id, Classe.annee_scolaire_id == annee.id)
        .count()
    )

    if existing_classes > 0:
        logger.info(f"{existing_classes} classes existantes trouvées")
        return

    # Créer des classes pour chaque niveau scolaire
    classes = [
        # Cycle d'orientation
        Classe(
            ecole_id=ecole.id,
            annee_scolaire_id=annee.id,
            nom="7ème A",
            niveau=NiveauScolaire.SEPTIEME,
            lettre="A",
            capacite=40,
        ),
        Classe(
            ecole_id=ecole.id,
            annee_scolaire_id=annee.id,
            nom="8ème A",
            niveau=NiveauScolaire.HUITIEME,
            lettre="A",
            capacite=40,
        ),
        # Humanités
        Classe(
            ecole_id=ecole.id,
            annee_scolaire_id=annee.id,
            nom="1ère Commerciale",
            niveau=NiveauScolaire.PREMIERE,
            section=Section.COMMERCIALE,
            capacite=35,
        ),
        Classe(
            ecole_id=ecole.id,
            annee_scolaire_id=annee.id,
            nom="2ème Scientifique",
            niveau=NiveauScolaire.DEUXIEME,
            section=Section.SCIENTIFIQUE,
            capacite=30,
        ),
        Classe(
            ecole_id=ecole.id,
            annee_scolaire_id=annee.id,
            nom="3ème Technique",
            niveau=NiveauScolaire.TROISIEME,
            section=Section.TECHNIQUE,
            capacite=25,
        ),
    ]

    for classe in classes:
        db.add(classe)

    db.commit()
    logger.info(f"Classes créées pour l'école {ecole.nom}")


def create_test_data(token: str = None):
    """Crée des données de test pour le service de gestion des écoles"""
    db = SessionLocal()

    try:
        # Si un token est fourni, vérifier qu'il est valide
        if token:
            try:
                payload = verify_token_with_auth_service(token)
                logger.info(f"Token valide pour l'utilisateur {payload.get('user_id')}")
            except Exception as e:
                logger.error(f"Token invalide: {str(e)}")
                return {"message": "Token invalide"}

        # Créer une école par défaut
        ecole = create_default_ecole(db)

        # Créer une année scolaire courante
        annee = create_annee_scolaire(db, ecole)

        # Créer des classes
        create_classes(db, ecole, annee)

        logger.info("Données de test créées avec succès")
        return {"message": "Données de test créées avec succès"}

    except Exception as e:
        logger.error(f"Erreur lors de la création des données de test: {str(e)}")
        return {"message": f"Erreur: {str(e)}"}

    finally:
        db.close()


if __name__ == "__main__":
    # Exécuter directement ce script pour initialiser la base de données
    result = create_test_data()
    print(result["message"])
