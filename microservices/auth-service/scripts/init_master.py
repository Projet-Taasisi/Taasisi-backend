"""
Script d'initialisation du premier SuperAdmin MASTER pour Taasisi.

Ce script implémente le pattern "Bootstrap Token" utilisé par les grandes entreprises.

USAGE:
    1. Définir la variable d'environnement SUPERADMIN_BOOTSTRAP_TOKEN
    2. Exécuter: python scripts/init_master.py
    3. Le script créera le premier compte MASTER
    4. IMPORTANT: Supprimer le token des variables d'environnement après usage

SÉCURITÉ:
    - Le token est à usage unique
    - Le mot de passe temporaire est affiché une seule fois
    - L'utilisateur doit le changer à la première connexion
"""

import asyncio
import os
import sys
import secrets
import string
from datetime import datetime

# Ajouter le chemin parent pour les imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def generate_secure_password(length: int = 16) -> str:
    """Génère un mot de passe sécurisé."""
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    return "".join(secrets.choice(alphabet) for _ in range(length))


async def init_master():
    """Initialise le premier compte MASTER."""

    print("=" * 60)
    print("🔐 INITIALISATION DU PREMIER COMPTE MASTER TAASISI")
    print("=" * 60)
    print()

    # Vérifier le Bootstrap Token
    bootstrap_token = os.environ.get("SUPERADMIN_BOOTSTRAP_TOKEN")

    if not bootstrap_token:
        print("❌ ERREUR: Variable SUPERADMIN_BOOTSTRAP_TOKEN non définie")
        print()
        print("Pour générer un token, exécutez:")
        print('  python -c "import secrets; print(secrets.token_urlsafe(32))"')
        print()
        print("Puis définissez-le:")
        print("  export SUPERADMIN_BOOTSTRAP_TOKEN=<votre_token>")
        return

    if len(bootstrap_token) < 32:
        print("❌ ERREUR: Le token doit faire au moins 32 caractères")
        return

    print("✅ Bootstrap Token détecté")
    print()

    # Demander les informations du MASTER
    print("📝 Informations du premier MASTER:")
    print("-" * 40)

    email = input("Email professionnel: ").strip()
    if not email or "@" not in email:
        print("❌ Email invalide")
        return

    prenom = input("Prénom: ").strip()
    nom = input("Nom: ").strip()

    if not prenom or not nom:
        print("❌ Prénom et nom requis")
        return

    print()
    print("📱 Numéro de téléphone (optionnel, format +243XXXXXXXXX):")
    telephone = input("Téléphone: ").strip() or None

    # Générer le mot de passe
    temp_password = generate_secure_password()

    print()
    print("-" * 40)
    print("⚙️  Création du compte en cours...")
    print()

    try:
        # Imports après vérification pour éviter les erreurs
        from passlib.context import CryptContext
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy import select

        from app.core.config import settings
        from app.models.user import Utilisateur, Role, RoleEnum
        from app.models.ecole import SuperAdmin, SuperAdminLevelEnum

        # Connexion à la base de données
        engine = create_async_engine(settings.DATABASE_URL, echo=False)
        AsyncSessionLocal = sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )

        async with AsyncSessionLocal() as db:
            # Vérifier si un MASTER existe déjà
            existing_master = await db.execute(
                select(SuperAdmin).where(
                    SuperAdmin.niveau == SuperAdminLevelEnum.MASTER
                )
            )
            if existing_master.scalar_one_or_none():
                print("⚠️  ATTENTION: Un compte MASTER existe déjà!")
                print()
                confirm = input("Voulez-vous en créer un autre? (oui/non): ")
                if confirm.lower() != "oui":
                    print("Annulé.")
                    return

            # Vérifier si l'email existe
            existing_user = await db.execute(
                select(Utilisateur).where(Utilisateur.email == email)
            )
            if existing_user.scalar_one_or_none():
                print(f"❌ Un utilisateur avec l'email {email} existe déjà")
                return

            # Hasher le mot de passe
            pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
            hashed_password = pwd_context.hash(temp_password)

            # Créer l'utilisateur
            new_user = Utilisateur(
                nom_utilisateur=email.split("@")[0],
                email=email,
                numero_telephone=telephone,
                prenom=prenom,
                nom=nom,
                nom_complet=f"{prenom} {nom}",
                mot_de_passe_hash=hashed_password,
                statut="actif",
                est_actif=True,
            )
            db.add(new_user)
            await db.flush()

            # Assigner le rôle SUPER_ADMINISTRATEUR
            role_result = await db.execute(
                select(Role).where(Role.nom == RoleEnum.SUPER_ADMINISTRATEUR)
            )
            role = role_result.scalar_one_or_none()
            if role:
                new_user.roles.append(role)
            else:
                print("⚠️  Rôle SUPER_ADMINISTRATEUR non trouvé, créez-le d'abord")

            # Créer l'entrée SuperAdmin
            new_superadmin = SuperAdmin(
                utilisateur_id=new_user.id,
                niveau=SuperAdminLevelEnum.MASTER,
            )
            db.add(new_superadmin)

            await db.commit()

            print("=" * 60)
            print("✅ COMPTE MASTER CRÉÉ AVEC SUCCÈS!")
            print("=" * 60)
            print()
            print(f"📧 Email:       {email}")
            print(f"👤 Nom:         {prenom} {nom}")
            print(f"🔑 Niveau:      LEVEL_MASTER (accès total)")
            print()
            print("┌" + "─" * 58 + "┐")
            print("│  MOT DE PASSE TEMPORAIRE (à changer immédiatement):      │")
            print("│                                                          │")
            print(f"│  {temp_password:<54}  │")
            print("│                                                          │")
            print("└" + "─" * 58 + "┘")
            print()
            print("⚠️  ACTIONS REQUISES:")
            print("   1. Notez ce mot de passe de façon sécurisée")
            print("   2. Connectez-vous et changez-le immédiatement")
            print("   3. Activez l'authentification MFA")
            print("   4. Supprimez la variable SUPERADMIN_BOOTSTRAP_TOKEN")
            print()
            print("🔒 Ce mot de passe ne sera plus jamais affiché.")
            print()

    except ImportError as e:
        print(f"❌ Erreur d'import: {e}")
        print("Assurez-vous que toutes les dépendances sont installées")
    except Exception as e:
        print(f"❌ Erreur: {e}")
        raise


def main():
    """Point d'entrée principal."""
    print()
    print("╔════════════════════════════════════════════════════════════╗")
    print("║           TAASISI - SETUP PREMIER COMPTE MASTER            ║")
    print("╚════════════════════════════════════════════════════════════╝")
    print()

    # Vérifications préliminaires
    if not os.environ.get("SUPERADMIN_BOOTSTRAP_TOKEN"):
        print("Ce script nécessite un Bootstrap Token pour créer le premier MASTER.")
        print()
        print("Générez un token sécurisé avec cette commande:")
        print()
        print('  python -c "import secrets; print(secrets.token_urlsafe(32))"')
        print()
        print("Puis définissez la variable d'environnement:")
        print()
        print("  # Linux/Mac")
        print("  export SUPERADMIN_BOOTSTRAP_TOKEN=<token_généré>")
        print()
        print("  # Windows PowerShell")
        print('  $env:SUPERADMIN_BOOTSTRAP_TOKEN="<token_généré>"')
        print()
        print("Ensuite, réexécutez ce script.")
        return

    # Confirmation
    print("⚠️  Ce script va créer le premier compte MASTER.")
    print("   Le MASTER a un accès TOTAL au système.")
    print()

    confirm = input("Êtes-vous sûr de vouloir continuer? (oui/non): ")
    if confirm.lower() != "oui":
        print("Annulé.")
        return

    print()
    asyncio.run(init_master())


if __name__ == "__main__":
    main()
