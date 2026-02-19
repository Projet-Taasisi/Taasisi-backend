"""
Endpoints de l'API pour l'authentification des utilisateurs.

Ce module gère l'authentification, la création et la validation des jetons,
l'enregistrement des utilisateurs et la déconnexion. Il utilise des sessions de
base de données asynchrones et publie des événements sur RabbitMQ.
"""

# 1. IMPORTS STANDARDS
# ==============================================================================
import logging
import secrets
from datetime import datetime, timedelta
from typing import Union, Optional

# 2. IMPORTS TIERS
# ==============================================================================
from fastapi import APIRouter, Depends, HTTPException, status, Header, Request
from jose import JWTError, jwt

from pydantic import ValidationError
from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

# 3. IMPORTS LOCAUX
# ==============================================================================
from ..core.config import settings
from ..core.security import (
    verifier_mot_de_passe,
    verifier_et_mettre_a_jour_mot_de_passe,
    get_password_hash,
    creer_jeton,
    decode_token,
    oauth2_scheme,
    EXCEPTION_IDENTIFIANTS_INVALIDES,
)
from ..core.enhanced_security import LoginAttemptTracker
from ..db.session import get_db
from ..core.messaging import publish_event

from ..models.user import JetonActualisation, Utilisateur
from ..schemas.auth import (
    Jeton,
    RequeteConnexionMotDePasse,
    RequeteJetonActualisation,
    ChargeUtileJeton,
)
from ..schemas.user import (
    SchemaUtilisateur,
    UtilisateurCreationMotDePasse,
    UtilisateurCreationTelephone,
    UtilisateurPublic,
)
from ..models.user import Role, RoleEnum

from ..core.metrics import measure_execution_time

# 1. CONFIGURATION
# ==============================================================================
logging.basicConfig(level=settings.LOG_LEVEL.upper())
logger = logging.getLogger(__name__)

router = APIRouter()


@measure_execution_time(
    operation_name="authentifier_utilisateur_par_mot_de_passe", log_level="INFO"
)
async def authentifier_utilisateur_par_mot_de_passe(
    db: AsyncSession, email_or_phone: str, mot_de_passe: str
) -> Optional[Utilisateur]:
    """
    Authentifie un utilisateur par nom d'utilisateur et mot de passe.

    Args:
        db: La session de base de données asynchrone.
        email_or_phone: Le nom d'utilisateur ou le numéro de téléphone.
        mot_de_passe: Le mot de passe en clair.

    Returns:
        L'objet Utilisateur si l'authentification réussit, sinon None.
    """
    try:
        from sqlalchemy import or_

        stmt = (
            select(Utilisateur)
            .where(
                or_(
                    Utilisateur.nom_utilisateur == email_or_phone,
                    Utilisateur.email == email_or_phone,
                    Utilisateur.numero_telephone == email_or_phone,
                )
            )
            .options(selectinload(Utilisateur.roles))
        )
        result = await db.execute(stmt)
        utilisateur = result.scalars().first()

        if not utilisateur:
            logger.warning(
                "Échec auth: utilisateur '%s' non trouvé dans la base (Tenant: %s).",
                email_or_phone,
                getattr(db, "tenant_id", "inconnu"),
            )
            return None

        if not utilisateur.est_actif:
            logger.warning(
                "Échec auth: l'utilisateur '%s' est désactivé.", email_or_phone
            )
            return None

        valide, nouveau_hash = verifier_et_mettre_a_jour_mot_de_passe(
            mot_de_passe, utilisateur.mot_de_passe_hash
        )
        if not valide:
            logger.warning(
                "Échec auth: mot de passe incorrect pour l'utilisateur '%s'. (Hash type: %s)",
                email_or_phone,
                (
                    "pbkdf2"
                    if utilisateur.mot_de_passe_hash.startswith("$pbkdf2")
                    else "autre"
                ),
            )
            return None

        # Migration automatique du hash si nécessaire (ex: Bcrypt -> PBKDF2)
        if nouveau_hash:
            logger.info("Migration du hash de mot de passe pour '%s'.", email_or_phone)
            utilisateur.mot_de_passe_hash = nouveau_hash
            db.add(utilisateur)
            # Le commit sera fait par l'appelant ou via le flush
            await db.flush()

        logger.info("Utilisateur '%s' authentifié avec succès.", email_or_phone)
        return utilisateur

    except Exception as e:
        logger.error(
            "Erreur DB lors de l'auth pour l'utilisateur '%s': %s",
            email_or_phone,
            str(e),
        )
        return None


async def obtenir_utilisateur_par_telephone(
    db: AsyncSession, numero_telephone: str, tenant_id: str
) -> Optional[Utilisateur]:
    """Récupère un utilisateur par son numéro de téléphone."""
    stmt = select(Utilisateur).where(Utilisateur.numero_telephone == numero_telephone)
    result = await db.execute(stmt)
    utilisateur = result.scalars().first()

    if not utilisateur:
        logger.warning(
            "Connexion échouée: numéro inconnu %s",
            numero_telephone,
            extra={"tenant_id": tenant_id},
        )
        return None

    if not utilisateur.est_actif:
        logger.warning(
            "Connexion échouée: utilisateur inactif %s",
            numero_telephone,
            extra={"tenant_id": tenant_id, "user_id": str(utilisateur.uuid)},
        )
        return None

    logger.info(
        "Utilisateur trouvé avec le numéro '%s'.",
        numero_telephone,
        extra={"tenant_id": tenant_id, "user_id": str(utilisateur.uuid)},
    )
    return utilisateur


async def get_or_create_user_by_phone(
    db: AsyncSession, phone_number: str, tenant_id: str
) -> Utilisateur:
    """
    Récupère ou crée un utilisateur par son numéro de téléphone.

    Si l'utilisateur n'existe pas, il est créé avec le rôle 'PARENT'.
    """
    stmt = (
        select(Utilisateur)
        .where(
            Utilisateur.numero_telephone == phone_number,
            Utilisateur.tenant_id == tenant_id,
        )
        .options(selectinload(Utilisateur.roles))
    )
    result = await db.execute(stmt)
    utilisateur = result.scalars().first()

    if utilisateur:
        return utilisateur

    logger.info(
        "Création d'un nouvel utilisateur pour le numéro %s.",
        phone_number,
        extra={"tenant_id": tenant_id},
    )

    role_stmt = select(Role).where(
        Role.nom == RoleEnum.PARENT.value, Role.tenant_id == tenant_id
    )
    role_result = await db.execute(role_stmt)
    role_parent = role_result.scalars().first()

    if not role_parent:
        logger.error(
            "Rôle 'PARENT' introuvable pour tenant %s. Création échouée.",
            tenant_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configuration de rôle système manquante.",
        )

    nouvel_utilisateur = Utilisateur(
        numero_telephone=phone_number,
        est_actif=True,
        tenant_id=tenant_id,
        roles=[role_parent],
    )
    db.add(nouvel_utilisateur)
    await db.flush()

    await publish_event(
        event_type="user.registered.firebase",
        payload={
            "user_id": str(nouvel_utilisateur.uuid),
            "phone_number": nouvel_utilisateur.numero_telephone,
            "timestamp": datetime.utcnow().isoformat(),
        },
        tenant_id=tenant_id,
        user_id=str(nouvel_utilisateur.uuid),
    )

    logger.info(
        "Nouvel utilisateur créé pour le numéro '%s'.",
        phone_number,
        extra={
            "tenant_id": tenant_id,
            "user_id": str(nouvel_utilisateur.uuid),
        },
    )

    return nouvel_utilisateur


# 4. GESTION DES JETONS
# =============================================================================
# La fonction creer_jeton est importée depuis ..core.security


@measure_execution_time(operation_name="creer_jeton_actualisation")
async def creer_jeton_actualisation(
    db: AsyncSession, utilisateur: Utilisateur, tenant_id: str
) -> tuple[JetonActualisation, str]:
    """
    Crée, sauvegarde un jeton d'actualisation et retourne l'objet et sa valeur.

    La fonction appelante est responsable de la transaction DB.
    """
    date_expiration = datetime.utcnow() + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    jti = secrets.token_urlsafe(32)

    charge_utile = ChargeUtileJeton(
        sub=str(utilisateur.uuid),
        user_id=str(utilisateur.uuid),
        username=utilisateur.nom_utilisateur or str(utilisateur.uuid),
        roles=[r.nom.value for r in utilisateur.roles],
        tenant_id=tenant_id,
        exp=int(date_expiration.timestamp()),
        jti=jti,
        type="refresh",
    )
    jeton_valeur = creer_jeton(payload=charge_utile.model_dump())

    print(f"DEBUG: Creating JetonActualisation for user {utilisateur.id}")
    db_jeton_actualisation = JetonActualisation(
        utilisateur_id=utilisateur.id,
        jeton=jeton_valeur,
        expire_le=date_expiration,
    )
    db.add(db_jeton_actualisation)

    return db_jeton_actualisation, jeton_valeur


@measure_execution_time(operation_name="get_current_user")
async def obtenir_utilisateur_actuel(
    token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)
) -> Utilisateur:
    """
    Décode le jeton JWT, valide la session et retourne l'utilisateur actuel.

    Args:
        token: Le jeton d'accès JWT fourni via l'en-tête "Authorization".
        db: La session de base de données asynchrone.

    Raises:
        HTTPException (401): Si le jeton est invalide, expiré, ou si
                             l'utilisateur n'est pas trouvé/inactif.

    Returns:
        L'objet `Utilisateur` SQLAlchemy correspondant au jeton.
    """
    donnees_jeton = decode_token(token)
    if not donnees_jeton:
        raise EXCEPTION_IDENTIFIANTS_INVALIDES

    stmt = (
        select(Utilisateur)
        .where(Utilisateur.uuid == donnees_jeton.sub)
        .options(selectinload(Utilisateur.roles))
    )
    result = await db.execute(stmt)
    utilisateur = result.scalars().first()

    if utilisateur is None or not utilisateur.est_actif:
        logger.warning(
            "Utilisateur non trouvé ou inactif pour le jeton.",
            extra={"sub": donnees_jeton.sub},
        )
        raise EXCEPTION_IDENTIFIANTS_INVALIDES

    return utilisateur


@measure_execution_time(operation_name="obtenir_utilisateur_actif_actuel")
async def obtenir_utilisateur_actif_actuel(
    utilisateur_actuel: Utilisateur = Depends(obtenir_utilisateur_actuel),
) -> Utilisateur:
    """Vérifie si l'utilisateur actuel est actif."""
    if not utilisateur_actuel.est_actif:
        logger.warning(
            "Utilisateur inactif a tenté d'accéder à une route protégée.",
            extra={"id_utilisateur": str(utilisateur_actuel.uuid)},
        )
        raise HTTPException(status_code=400, detail="Utilisateur inactif")
    return utilisateur_actuel


@measure_execution_time(operation_name="obtenir_admin_actif_actuel")
async def obtenir_admin_actif_actuel(
    utilisateur_actuel: Utilisateur = Depends(obtenir_utilisateur_actif_actuel),
) -> Utilisateur:
    """Vérifie si l'utilisateur actuel est admin ou superadmin."""
    roles = {role.nom for role in utilisateur_actuel.roles}
    if not {RoleEnum.ADMINISTRATEUR, RoleEnum.SUPER_ADMINISTRATEUR}.intersection(roles):
        logger.warning(
            "Accès non-admin refusé à la route.",
            extra={
                "id_utilisateur": str(utilisateur_actuel.uuid),
                "roles": [r.value for r in roles],
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privilèges administrateur requis.",
        )
    return utilisateur_actuel


@measure_execution_time(operation_name="obtenir_super_admin_actif_actuel")
def obtenir_super_admin_actif_actuel(
    utilisateur_actuel: Utilisateur = Depends(obtenir_utilisateur_actif_actuel),
) -> Utilisateur:
    """
    Vérifie si l'utilisateur actuel a le rôle SUPER_ADMINISTRATEUR.
    """
    logger.debug(
        "Vérification des privilèges super admin pour l'utilisateur '%s'.",
        utilisateur_actuel.nom_utilisateur,
        extra={
            "id_utilisateur": str(utilisateur_actuel.uuid),
            "roles_utilisateur": [role.nom.value for role in utilisateur_actuel.roles],
            "id_tenant": utilisateur_actuel.tenant_id,
        },
    )

    if not any(
        role.nom == RoleEnum.SUPER_ADMINISTRATEUR for role in utilisateur_actuel.roles
    ):
        logger.warning(
            "Accès super admin refusé pour l'utilisateur '%s'.",
            utilisateur_actuel.nom_utilisateur,
            extra={
                "id_utilisateur": str(utilisateur_actuel.uuid),
                "roles_utilisateur": [
                    role.nom.value for role in utilisateur_actuel.roles
                ],
                "id_tenant": utilisateur_actuel.tenant_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès refusé. Privilèges de super administrateur requis.",
        )

    logger.debug(
        "Accès super admin accordé pour l'utilisateur '%s'.",
        utilisateur_actuel.nom_utilisateur,
        extra={"id_utilisateur": str(utilisateur_actuel.uuid)},
    )
    return utilisateur_actuel


# 5. ENDPOINTS D'AUTHENTIFICATION
# =============================================================================


@router.post(
    "/connexion/mot-de-passe",
    response_model=Jeton,
    summary="Connexion avec mot de passe",
)
@measure_execution_time(operation_name="connexion_par_mot_de_passe", log_level="INFO")
async def connexion_par_mot_de_passe(
    donnees_requete: RequeteConnexionMotDePasse,
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
) -> Jeton:
    """
    Authentifie un utilisateur avec son nom d'utilisateur et mot de passe et retourne un jeton JWT.
    """
    tenant_id = x_tenant_id or settings.DEFAULT_TENANT_ID
    client_ip = request.client.host if request.client else "unknown"
    rate_limit_identifier = f"{donnees_requete.nom_utilisateur}:{client_ip}"

    # Rate limiting : vérifier si le compte est verrouillé
    if await LoginAttemptTracker.is_locked_out(rate_limit_identifier):
        logger.warning(
            "Tentative de connexion bloquée (rate limit) pour '%s' depuis %s",
            donnees_requete.nom_utilisateur,
            client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop de tentatives de connexion. Réessayez dans quelques minutes.",
        )

    logger.info(
        "Tentative de connexion pour '%s' sur le tenant '%s'",
        donnees_requete.nom_utilisateur,
        tenant_id,
    )

    utilisateur = await authentifier_utilisateur_par_mot_de_passe(
        db,
        email_or_phone=donnees_requete.nom_utilisateur,
        mot_de_passe=donnees_requete.mot_de_passe,
    )

    if not utilisateur:
        # Rate limiting : enregistrer l'échec
        await LoginAttemptTracker.record_failed_attempt(rate_limit_identifier)
        logger.warning(
            "Échec de connexion : Identifiants invalides pour '%s'",
            donnees_requete.nom_utilisateur,
        )
        raise EXCEPTION_IDENTIFIANTS_INVALIDES

    # Rate limiting : effacer les tentatives après succès
    await LoginAttemptTracker.clear_attempts(rate_limit_identifier)

    # Créer le jeton d'accès
    jti_acces = secrets.token_urlsafe(16)
    expiration_acces = datetime.utcnow() + timedelta(
        minutes=settings.JWT_EXPIRATION_MINUTES
    )
    charge_utile_acces = ChargeUtileJeton(
        sub=str(utilisateur.uuid),
        user_id=str(utilisateur.uuid),
        username=utilisateur.nom_utilisateur or str(utilisateur.uuid),
        roles=[r.nom.value for r in utilisateur.roles],
        tenant_id=tenant_id,
        exp=int(expiration_acces.timestamp()),
        jti=jti_acces,
        type="access",
    )
    jeton_acces = creer_jeton(payload=charge_utile_acces.model_dump())

    print(f"DEBUG: Calling creer_jeton_actualisation for user {utilisateur.id}")
    (
        jeton_actualisation_obj,
        jeton_actualisation_valeur,
    ) = await creer_jeton_actualisation(
        db=db, utilisateur=utilisateur, tenant_id=tenant_id
    )

    await publish_event(
        event_type="user.login.password",
        payload={
            "user_id": str(utilisateur.uuid),
            "method": "password",
            "timestamp": datetime.utcnow().isoformat(),
        },
        tenant_id=tenant_id,
        user_id=str(utilisateur.uuid),
    )

    return Jeton(
        jeton_acces=jeton_acces,
        jeton_actualisation=jeton_actualisation_valeur,
        expiration_jeton_acces=expiration_acces,
        utilisateur=UtilisateurPublic.model_validate(utilisateur),
    )


@router.post(
    "/jeton/actualiser", response_model=Jeton, summary="Actualiser le jeton d'accès"
)
@measure_execution_time(operation_name="actualiser_jeton", log_level="INFO")
async def actualiser_jeton(
    requete: RequeteJetonActualisation, db: AsyncSession = Depends(get_db)
) -> Jeton:
    """
    Actualise un jeton d'accès en utilisant un jeton d'actualisation valide.
    """
    jeton_actualisation_str = requete.jeton_actualisation
    try:
        charge_utile = jwt.decode(
            jeton_actualisation_str,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        donnees_jeton = ChargeUtileJeton(**charge_utile)
    except (JWTError, ValidationError) as e:
        logger.warning(
            "Tentative d'actualisation de jeton avec un jeton invalide.",
            extra={"error": str(e), "token_prefix": jeton_actualisation_str[:8]},
        )
        raise EXCEPTION_IDENTIFIANTS_INVALIDES

    if donnees_jeton.type != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Type de jeton invalide pour cette opération.",
        )

    tenant_id = donnees_jeton.tenant_id or settings.DEFAULT_TENANT_ID
    stmt = (
        select(JetonActualisation)
        .where(JetonActualisation.jeton == requete.jeton_actualisation)
        .options(
            selectinload(JetonActualisation.utilisateur).selectinload(Utilisateur.roles)
        )
    )
    resultat = await db.execute(stmt)
    jeton_actualisation_db = resultat.scalar_one_or_none()

    if not jeton_actualisation_db or jeton_actualisation_db.est_revoque:
        logger.warning(
            "Tentative d'actualisation avec un jeton inexistant ou révoqué.",
            extra={
                "id_tenant": tenant_id,
                "jti": donnees_jeton.jti,
            },
        )
        raise EXCEPTION_IDENTIFIANTS_INVALIDES

    utilisateur = jeton_actualisation_db.utilisateur
    if not utilisateur.est_actif:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Utilisateur inactif"
        )

    # Créer le nouveau jeton d'accès
    jti_acces = secrets.token_urlsafe(16)
    expiration_acces = datetime.utcnow() + timedelta(
        minutes=settings.JWT_EXPIRATION_MINUTES
    )
    charge_utile_acces = ChargeUtileJeton(
        sub=str(utilisateur.uuid),
        user_id=str(utilisateur.uuid),
        username=utilisateur.nom_utilisateur or str(utilisateur.uuid),
        roles=[r.nom.value for r in utilisateur.roles],
        tenant_id=tenant_id,
        exp=int(expiration_acces.timestamp()),
        jti=jti_acces,
        type="access",
    )
    nouveau_jeton_acces = creer_jeton(payload=charge_utile_acces.model_dump())

    return Jeton(
        jeton_acces=nouveau_jeton_acces,
        jeton_actualisation=jeton_actualisation_str,  # Le jeton d'actualisation reste le même
        expiration_jeton_acces=expiration_acces,
        utilisateur=UtilisateurPublic.model_validate(utilisateur),
    )


@router.post(
    "/inscrire",
    response_model=SchemaUtilisateur,
    status_code=status.HTTP_201_CREATED,
    summary="Inscrire un nouvel utilisateur",
    description="Inscrit un nouvel utilisateur avec un mot de passe ou un numéro de téléphone.",
)
@measure_execution_time(operation_name="inscrire_utilisateur", log_level="INFO")
async def inscrire_utilisateur(
    donnees_utilisateur: Union[
        UtilisateurCreationMotDePasse, UtilisateurCreationTelephone
    ],
    db: AsyncSession = Depends(get_db),
    tenant_id: str = settings.DEFAULT_TENANT_ID,
) -> Utilisateur:
    """
    Inscrit un nouvel utilisateur avec prise en charge hybride.

    - Si `UtilisateurCreationMotDePasse` est fourni, l'utilisateur est créé
      avec un nom d'utilisateur, un e-mail et un mot de passe.
    - Si `UtilisateurCreationTelephone` est fourni, l'utilisateur est créé
      avec un numéro de téléphone, prêt pour une connexion par OTP.
    """
    if isinstance(donnees_utilisateur, UtilisateurCreationMotDePasse):
        # Inscription par mot de passe (web/admin)
        stmt = select(Utilisateur).where(
            Utilisateur.nom_utilisateur == donnees_utilisateur.nom_utilisateur
        )
        result = await db.execute(stmt)
        if result.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Un utilisateur avec ce nom d'utilisateur existe déjà.",
            )

        mot_de_passe_hashe = get_password_hash(donnees_utilisateur.mot_de_passe)
        nouvel_utilisateur = Utilisateur(
            nom_utilisateur=donnees_utilisateur.nom_utilisateur,
            email=donnees_utilisateur.email,
            mot_de_passe_hash=mot_de_passe_hashe,
            nom_complet=donnees_utilisateur.nom_complet,
            role=donnees_utilisateur.role,
            tenant_id=tenant_id,
            est_actif=True,  # Les utilisateurs web sont actifs par défaut
        )
    elif isinstance(donnees_utilisateur, UtilisateurCreationTelephone):
        # Inscription par téléphone (mobile)
        stmt = select(Utilisateur).where(
            Utilisateur.numero_telephone == donnees_utilisateur.numero_telephone
        )
        result = await db.execute(stmt)
        if result.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Un utilisateur avec ce numéro de téléphone existe déjà.",
            )

        nouvel_utilisateur = Utilisateur(
            numero_telephone=donnees_utilisateur.numero_telephone,
            nom_complet=donnees_utilisateur.nom_complet,
            role=donnees_utilisateur.role,
            tenant_id=tenant_id,
            est_actif=True,  # Actif pour pouvoir demander un OTP
        )
    else:
        # Ce cas ne devrait pas se produire grâce à la validation de Pydantic
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Type de données d'utilisateur non valide.",
        )

    try:
        db.add(nouvel_utilisateur)
        await db.commit()
        await db.refresh(nouvel_utilisateur)

        await publish_event(
            event_type="user.registered",
            payload={
                "user_id": str(nouvel_utilisateur.uuid),
                "username": nouvel_utilisateur.nom_utilisateur,
                "phone_number": nouvel_utilisateur.numero_telephone,
                "role": nouvel_utilisateur.role.value,
                "timestamp": datetime.utcnow().isoformat(),
            },
            tenant_id=tenant_id,
            user_id=str(nouvel_utilisateur.uuid),
        )

        identifiant_utilisateur = (
            nouvel_utilisateur.nom_utilisateur or nouvel_utilisateur.numero_telephone
        )
        logger.info(
            "Nouvel utilisateur '%s' inscrit avec succès.",
            identifiant_utilisateur,
            extra={
                "tenant_id": tenant_id,
                "user_id": str(nouvel_utilisateur.uuid),
            },
        )
        return nouvel_utilisateur
    except Exception as e:
        await db.rollback()
        logger.exception(
            "Erreur de base de données lors de l'inscription de l'utilisateur.",
            extra={"tenant_id": tenant_id, "erreur": str(e)},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Une erreur interne s'est produite lors de l'inscription.",
        )


@router.post(
    "/deconnexion",
    status_code=status.HTTP_200_OK,
    summary="Déconnexion de l'utilisateur",
)
@measure_execution_time(operation_name="deconnexion", log_level="INFO")
async def deconnexion(
    requete: RequeteJetonActualisation, db: AsyncSession = Depends(get_db)
) -> dict:
    """
    Déconnecte un utilisateur en révoquant son jeton d'actualisation.
    """
    valeur_jeton = requete.jeton_actualisation
    try:
        charge_utile = jwt.decode(
            valeur_jeton,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        donnees_jeton = ChargeUtileJeton(**charge_utile)
    except (JWTError, ValidationError):
        logger.warning(
            "Tentative de déconnexion avec un jeton d'actualisation invalide.",
            extra={"prefixe_jeton": valeur_jeton[:8]},
        )
        return {"message": "Déconnexion réussie"}

    id_tenant = donnees_jeton.tenant_id
    stmt = select(JetonActualisation).where(JetonActualisation.jeton == valeur_jeton)
    resultat = await db.execute(stmt)
    jeton_actualisation_db = resultat.scalar_one_or_none()

    if (
        not jeton_actualisation_db
        or jeton_actualisation_db.est_revoque
        or jeton_actualisation_db.expire_le < datetime.utcnow()
    ):
        logger.warning(
            "Tentative de déconnexion avec un jeton d'actualisation "
            "inexistant ou déjà révoqué.",
            extra={"id_tenant": id_tenant, "jti": donnees_jeton.jti},
        )
        return {"message": "Déconnexion réussie"}

    try:
        id_utilisateur_log = str(jeton_actualisation_db.utilisateur.uuid)
        jeton_actualisation_db.est_revoque = True
        jeton_actualisation_db.date_revocation = datetime.utcnow()
        db.add(jeton_actualisation_db)
        await db.commit()

        await publish_event(
            event_type="user.logout",
            payload={
                "user_id": id_utilisateur_log,
                "timestamp": datetime.utcnow().isoformat(),
            },
            tenant_id=id_tenant,
            user_id=id_utilisateur_log,
        )

        logger.info(
            "Utilisateur déconnecté avec succès en révoquant le jeton d'actualisation.",
            extra={
                "id_tenant": id_tenant,
                "id_utilisateur": id_utilisateur_log,
            },
        )
        return {"message": "Déconnexion réussie"}

    except Exception as e:
        await db.rollback()
        logger.exception(
            "Erreur DB lors de la déconnexion pour l'utilisateur %s.",
            id_utilisateur_log,
            extra={"id_tenant": id_tenant, "erreur": str(e)},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Une erreur s'est produite lors de la déconnexion.",
        )


@router.get("/debug-auth")
async def debug_auth(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Endpoint de diagnostic pour vérifier l'état de la base de données Auth et le middleware.
    """
    status_data = {
        "status": "initializing",
        "request_info": {
            "path": request.url.path,
            "base_url": str(request.base_url),
            "headers": dict(request.headers),
        },
        "database": "unknown",
        "admin_found": False,
        "admin_details": None,
        "total_users": 0,
    }

    try:
        # 1. Vérifier la connexion DB
        await db.execute(text("SELECT 1"))
        status_data["database"] = "connected"

        # 2. Chercher l'admin
        stmt = (
            select(Utilisateur)
            .where(Utilisateur.nom_utilisateur == "admin")
            .options(selectinload(Utilisateur.roles))
        )
        result = await db.execute(stmt)
        admin = result.scalars().first()

        if admin:
            status_data["admin_found"] = True
            try:
                # Tentative d'accès sécurisée aux rôles
                # Note: Si ça échoue encore avec greenlet, on l'attrape
                status_data["admin_details"] = {
                    "id": str(admin.uuid),
                    "nom_utilisateur": admin.nom_utilisateur,
                    "email": admin.email,
                    "est_actif": admin.est_actif,
                    "roles_raw": str(
                        admin.roles
                    ),  # Simple string conversion might work or crash
                }
            except Exception as e_roles:
                status_data["admin_details"] = {
                    "id": str(admin.uuid),
                    "error_roles": str(e_roles),
                }

        # 3. Compter les utilisateurs
        count_stmt = select(func.count()).select_from(Utilisateur)
        result_count = await db.execute(count_stmt)
        status_data["total_users"] = result_count.scalar()

        status_data["status"] = "ok"
        return status_data

    except Exception as e:
        status_data["status"] = "error"
        status_data["error"] = str(e)
        return status_data


@router.get("/fix-admin-roles-v2")
async def fix_admin_roles_v2(db: AsyncSession = Depends(get_db)):
    """
    Temporary endpoint to force-fix admin roles v2.
    """
    try:
        # 1. Fetch admin
        stmt = (
            select(Utilisateur)
            .where(Utilisateur.nom_utilisateur == "admin")
            .options(selectinload(Utilisateur.roles))
        )
        result = await db.execute(stmt)
        admin = result.scalars().first()

        if not admin:
            return {"status": "error", "message": "Admin user not found"}

        # 2. Fetch super_admin role
        stmt_role = select(Role).where(Role.nom == RoleEnum.SUPER_ADMINISTRATEUR)
        result_role = await db.execute(stmt_role)
        super_admin_role = result_role.scalars().first()

        if not super_admin_role:
            return {"status": "error", "message": "Super Admin role not found"}

        # 3. Check and Assign
        current_role_names = [r.nom for r in admin.roles]

        # Check by name string to be sure even if object instance differs
        has_role = any(r.nom == RoleEnum.SUPER_ADMINISTRATEUR for r in admin.roles)

        if not has_role:
            admin.roles.append(super_admin_role)
            db.add(admin)
            await db.commit()
            await db.refresh(admin)
            return {
                "status": "fixed",
                "message": "Role assigned",
                "roles_before": str(current_role_names),
                "roles_now": str([r.nom for r in admin.roles]),
            }

        return {
            "status": "ok",
            "message": "Already has role",
            "roles": str(current_role_names),
        }

    except Exception as e:
        await db.rollback()
        return {"status": "error", "message": str(e)}
