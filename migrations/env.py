import os
import sys
from pathlib import Path
from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# Ajouter le répertoire parent au sys.path pour pouvoir importer les modules de l'application
sys.path.append(str(Path(__file__).parent.parent))

# Essayer de charger les variables d'environnement si python-dotenv est installé
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # Si python-dotenv n'est pas installé, on continue sans lui
    pass
# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import des modèles pour la génération automatique du schéma
from app.db.database import Base

# Import des modèles SQLAlchemy sans dépendances externes
from app.db.models.ecoles import Ecole, Periode, AnneeScolaire, Reglement, Evenement, Communique
from app.db.models.users import User
from app.db.models.classes import Classe
from app.db.models.eleves import Eleve, Paiement, StatutFraisScolaire, ParentEleve
from app.db.models.cours import Cours, CoursClasse, CoursEnseignant, Evaluation, Note, Horaire
from app.db.models.presences import Presence, RetardEleve
from app.db.models.discipline import Incident, DossierDisciplinaire, DossierIncident
from app.db.models.notifications import Notification, SignatureDocument

# Nous n'importons pas les services ou utilitaires qui dépendent de FastAPI
# pour éviter les problèmes de compatibilité
# from app.core.audit import AuditLog
# from app.core.tenant_config import TenantConfig
# Importez ici tous vos autres modèles

# Configurez la métadonnée pour la génération automatique
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    # Utiliser l'URL de la base de données depuis la configuration ou une variable d'environnement
    url = os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    # Récupérer la configuration
    configuration = config.get_section(config.config_ini_section, {})
    
    # Utiliser l'URL de la base de données depuis une variable d'environnement si disponible
    if os.environ.get("DATABASE_URL"):
        configuration["sqlalchemy.url"] = os.environ.get("DATABASE_URL")
    
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
