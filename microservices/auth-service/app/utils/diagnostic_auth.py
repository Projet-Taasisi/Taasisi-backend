"""
Utilitaire de diagnostic pour le service d'authentification.
Vérifie l'existence de l'utilisateur admin, son statut et son hash.
"""

import asyncio
import sys
import os

# Ajouter le chemin racine pour permettre les imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text, select
from app.db.session import get_db_session
from app.core.config import settings
from app.models.user import Utilisateur, Role, RoleEnum, StatutUtilisateurEnum


async def run_diagnostic():
    tenant = settings.DEFAULT_TENANT_ID
    print(f"🔍 Diagnostic Authentification (Tenant: {tenant})")
    print("-" * 50)

    try:
        async with get_db_session(tenant) as db:
            # 1. Tester la connexion
            await db.execute(text("SELECT 1"))
            print("✅ Connexion à la base de données : OK")

            # 2. Vérifier les schémas
            result = await db.execute(text("SELECT current_schema()"))
            schema = result.scalar()
            print(f"📂 Schéma actuel : {schema}")

            # 3. Vérifier le compte admin
            from sqlalchemy.orm import selectinload

            stmt = (
                select(Utilisateur)
                .where(
                    (Utilisateur.nom_utilisateur == "admin")
                    | (Utilisateur.email == "admin@ecole.cd")
                )
                .options(selectinload(Utilisateur.roles))
            )

            result = await db.execute(stmt)
            admin = result.scalars().first()

            if admin:
                print(f"👤 Utilisateur 'admin' : TROUVÉ")
                print(f"   - UUID : {admin.uuid}")
                print(f"   - Statut : {admin.statut.value}")
                print(f"   - Actif : {admin.est_actif}")
                print(f"   - Roles : {[r.nom.value for r in admin.roles]}")
                print(
                    f"   - Hash présent : {'OUI' if admin.mot_de_passe_hash else 'NON'}"
                )

                if admin.mot_de_passe_hash and admin.mot_de_passe_hash.startswith(
                    "$pbkdf2"
                ):
                    print("   - Format Hash : PBKDF2 (Moderne)")
                elif admin.mot_de_passe_hash and admin.mot_de_passe_hash.startswith(
                    "$2b$"
                ):
                    print("   - Format Hash : BCrypt (Ancien - Supporté)")
                else:
                    print(
                        f"   - Format Hash : Inconnu ({admin.mot_de_passe_hash[:10]}...)"
                    )

                if not admin.est_actif or admin.statut != StatutUtilisateurEnum.ACTIF:
                    print("❌ ALERTE : Le compte admin est désactivé !")
            else:
                print(
                    "❌ ERREUR : Utilisateur 'admin' non trouvé dans le schéma actuel."
                )

            # 4. Vérifier les rôles
            result = await db.execute(select(Role))
            roles = result.scalars().all()
            print(f"🛡️  Rôles définis : {len(roles)}")

    except Exception as e:
        print(f"🔥 ERREUR CRITIQUE : {str(e)}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(run_diagnostic())
