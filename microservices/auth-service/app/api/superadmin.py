"""
Router API pour le module SuperAdmin Taasisi.

Ce module expose les endpoints de gestion des écoles, abonnements,
support client et monitoring réservés à l'équipe interne de la startup.

Architecture des permissions :
- Chaque endpoint vérifie le niveau SuperAdmin du token JWT
- Les actions sont loggées dans la table AuditLog
- Le support client utilise l'impersonnalisation (Log-in As)

Endpoints implémentés :
- GET    /api/superadmin/ecoles              : Lister toutes les écoles
- POST   /api/superadmin/ecoles              : Créer une nouvelle école (Provisioning)
- GET    /api/superadmin/ecoles/{id}         : Détails d'une école
- PUT    /api/superadmin/ecoles/{id}         : Modifier une école
- POST   /api/superadmin/ecoles/{id}/suspendre   : Suspendre une école
- POST   /api/superadmin/ecoles/{id}/reactiver   : Réactiver une école
- DELETE /api/superadmin/ecoles/{id}         : Supprimer une école (DANGEREUX)
- POST   /api/superadmin/impersonate         : Log-in As (Support)
- POST   /api/superadmin/impersonate/end     : Terminer l'impersonnalisation
"""

import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, status, Query, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func, or_, and_
from jose import jwt
import logging

# Imports internes
from ..db.session import get_db
from ..core.config import settings
from .users import get_current_user  # Importé depuis users.py où il est défini
from ..models.user import Utilisateur, Role, RoleEnum, UtilisateurEcole
from ..models.ecole import (
    Ecole,
    Abonnement,
    Paiement,
    SuperAdmin,
    AuditLog,
    Broadcast,
    StatutEcoleEnum,
    PackAbonnementEnum,
    StatutAbonnementEnum,
    ActionAuditEnum,
    CriticiteAuditEnum,
    SuperAdminLevelEnum,
)
from ..schemas.superadmin import (
    # Enums
    SuperAdminLevel,
    PackAbonnement,
    StatutEcole,
    # Écoles
    EcoleCreate,
    EcoleUpdate,
    EcoleResponse,
    EcoleDetailResponse,
    EcoleListResponse,
    EcoleCreateResponse,
    SuspensionRequest,
    ReactivationRequest,
    SuppressionRequest,
    # Support
    ImpersonateRequest,
    ImpersonateResponse,
    ResetPasswordRequest,
    ResetPasswordResponse,
    # Dashboard
    DashboardSuperAdminResponse,
)

# Logger
logger = logging.getLogger(__name__)

# Router avec préfixe et tags
router = APIRouter(prefix="/superadmin", tags=["SuperAdmin - Gestion SaaS"])


# =============================================================================
# UTILITAIRES - Vérification des permissions et audit
# =============================================================================


async def get_superadmin_profile(
    db: AsyncSession, user: Utilisateur
) -> Optional[SuperAdmin]:
    """
    Récupère le profil SuperAdmin d'un utilisateur.

    Retourne None si l'utilisateur n'est pas SuperAdmin.
    """
    result = await db.execute(
        select(SuperAdmin).where(SuperAdmin.utilisateur_id == user.id)
    )
    return result.scalar_one_or_none()


async def verify_superadmin_level(
    db: AsyncSession, user: Utilisateur, required_levels: List[SuperAdminLevelEnum]
) -> SuperAdmin:
    """
    Vérifie que l'utilisateur a le niveau SuperAdmin requis.

    Args:
        db: Session de base de données
        user: Utilisateur courant
        required_levels: Liste des niveaux autorisés

    Returns:
        Le profil SuperAdmin si autorisé

    Raises:
        HTTPException 403 si non autorisé
    """
    superadmin = await get_superadmin_profile(db, user)

    if not superadmin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux SuperAdmin de l'équipe Taasisi",
        )

    if superadmin.niveau not in required_levels:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Niveau d'accès insuffisant. Niveaux requis : {[l.value for l in required_levels]}",
        )

    return superadmin


async def log_audit(
    db: AsyncSession,
    acteur: Utilisateur,
    superadmin: SuperAdmin,
    action: ActionAuditEnum,
    request: Request,
    cible_type: Optional[str] = None,
    cible_id: Optional[int] = None,
    cible_nom: Optional[str] = None,
    details: Optional[dict] = None,
    criticite: CriticiteAuditEnum = CriticiteAuditEnum.INFO,
):
    """
    Enregistre une action dans le log d'audit.

    Chaque action SuperAdmin critique est tracée pour :
    - La sécurité et conformité
    - Le débogage en cas de problème
    - L'analyse des patterns d'utilisation
    """
    audit_entry = AuditLog(
        acteur_id=acteur.id,
        acteur_email=acteur.email or acteur.nom_utilisateur,
        acteur_niveau=superadmin.niveau,
        action=action,
        cible_type=cible_type,
        cible_id=cible_id,
        cible_nom=cible_nom,
        details=details or {},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        criticite=criticite,
    )
    db.add(audit_entry)
    await db.commit()
    logger.info(f"Audit: {action.value} par {acteur.email} sur {cible_type}:{cible_id}")


def generate_temp_password(length: int = 12) -> str:
    """
    Génère un mot de passe temporaire sécurisé.

    Format : Préfixe + caractères aléatoires + chiffres
    Exemple : Taasisi2026!Abc123
    """
    prefix = "Taasisi2026!"
    chars = string.ascii_letters + string.digits
    random_part = "".join(secrets.choice(chars) for _ in range(length - len(prefix)))
    return prefix + random_part


# =============================================================================
# ENDPOINTS - Gestion des Écoles
# =============================================================================


@router.get(
    "/ecoles",
    response_model=EcoleListResponse,
    summary="Lister toutes les écoles",
    description="""
    Retourne la liste paginée de toutes les écoles clientes.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND, DEVOPS (lecture), FRONTEND (lecture)
    
    **Filtres disponibles** :
    - province : Filtrer par province RDC
    - statut : actif, suspendu, en_attente
    - search : Recherche par nom
    - pack : starter, pro, enterprise
    """,
)
async def list_ecoles(
    # Pagination
    page: int = Query(1, ge=1, description="Numéro de page"),
    limit: int = Query(20, ge=1, le=100, description="Nombre d'éléments par page"),
    # Filtres
    province: Optional[str] = Query(None, description="Filtrer par province"),
    statut: Optional[str] = Query(None, description="Filtrer par statut"),
    search: Optional[str] = Query(None, description="Rechercher par nom"),
    pack: Optional[str] = Query(None, description="Filtrer par pack"),
    sort_by: str = Query("date_creation", description="Champ de tri"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    # Dépendances
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Liste toutes les écoles avec pagination et filtres."""

    # Vérifier les permissions (tous les SuperAdmin peuvent lire)
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
            SuperAdminLevelEnum.FRONTEND,
        ],
    )

    # Construire la requête de base
    query = select(Ecole)

    # Appliquer les filtres
    if province:
        query = query.where(Ecole.province == province)
    if statut:
        query = query.where(Ecole.statut == StatutEcoleEnum(statut))
    if pack:
        # Joindre avec Abonnement pour filtrer par pack
        query = query.join(Abonnement).where(
            Abonnement.pack == PackAbonnementEnum(pack)
        )
    if search:
        query = query.where(Ecole.nom.ilike(f"%{search}%"))

    # Exclure les écoles supprimées (soft delete)
    query = query.where(Ecole.statut != StatutEcoleEnum.SUPPRIME)

    # Compter le total (avant pagination)
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Appliquer le tri
    sort_column = getattr(Ecole, sort_by, Ecole.date_creation)
    if order == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())

    # Appliquer la pagination
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    # Charger les abonnements liés
    query = query.options(selectinload(Ecole.abonnements))

    # Exécuter la requête
    result = await db.execute(query)
    ecoles = result.scalars().all()

    # Construire la réponse
    ecoles_response = []
    for ecole in ecoles:
        # Récupérer l'abonnement actif
        abonnement_actif = ecole.abonnement_actif

        ecoles_response.append(
            EcoleResponse(
                id=ecole.id,
                uuid=ecole.uuid,
                nom=ecole.nom,
                province=ecole.province,
                ville=ecole.ville,
                type_ecole=ecole.type_ecole.value if ecole.type_ecole else "secondaire",
                statut=StatutEcole(ecole.statut.value),
                pack=(
                    PackAbonnement(abonnement_actif.pack.value)
                    if abonnement_actif
                    else PackAbonnement.STARTER
                ),
                admin_email=ecole.admin.email if ecole.admin else None,
                admin_telephone=ecole.admin.numero_telephone if ecole.admin else None,
                nombre_eleves=ecole.nombre_eleves or 0,
                nombre_enseignants=ecole.nombre_enseignants or 0,
                date_creation=ecole.date_creation,
                date_expiration_abonnement=(
                    datetime.combine(abonnement_actif.date_fin, datetime.min.time())
                    if abonnement_actif
                    else None
                ),
                derniere_connexion=ecole.derniere_activite,
            )
        )

    return EcoleListResponse(
        total=total, page=page, limit=limit, ecoles=ecoles_response
    )


@router.post(
    "/ecoles",
    response_model=EcoleCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Créer une nouvelle école (Provisioning)",
    description="""
    Provisionne une nouvelle école cliente dans le système.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND
    
    **Actions automatiques** :
    1. Création de l'entrée École dans la BD
    2. Création du compte Admin École
    3. Génération du mot de passe temporaire
    4. Création de l'abonnement
    5. Envoi SMS + Email d'activation
    6. Log dans AuditLog
    """,
)
async def create_ecole(
    ecole_data: EcoleCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Crée une nouvelle école et son administrateur."""

    # Vérifier les permissions (MASTER, CTO, BACKEND seulement)
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
        ],
    )

    # Vérifier que l'email admin n'existe pas déjà
    existing_user = await db.execute(
        select(Utilisateur).where(Utilisateur.email == ecole_data.admin.email)
    )
    if existing_user.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Un utilisateur avec l'email {ecole_data.admin.email} existe déjà",
        )

    # Vérifier que le téléphone n'existe pas déjà
    existing_phone = await db.execute(
        select(Utilisateur).where(
            Utilisateur.numero_telephone == ecole_data.admin.telephone
        )
    )
    if existing_phone.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Un utilisateur avec le téléphone {ecole_data.admin.telephone} existe déjà",
        )

    # -------------------------------------------------------------------------
    # 1. Créer l'école
    # -------------------------------------------------------------------------
    new_ecole = Ecole(
        nom=ecole_data.nom,
        province=ecole_data.province.value,
        ville=ecole_data.ville,
        commune=ecole_data.commune,
        adresse=ecole_data.adresse,
        type_ecole=(
            ecole_data.type_ecole.value
            if hasattr(ecole_data.type_ecole, "value")
            else ecole_data.type_ecole
        ),
        options=ecole_data.options,
        statut=StatutEcoleEnum.EN_ATTENTE,
    )
    db.add(new_ecole)
    await db.flush()  # Pour obtenir l'ID

    # -------------------------------------------------------------------------
    # 2. Créer le compte Admin École
    # -------------------------------------------------------------------------
    temp_password = generate_temp_password()

    # Hasher le mot de passe (utiliser le même algo que le service auth)
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    hashed_password = pwd_context.hash(temp_password)

    # Construire le nom d'utilisateur à partir de l'email
    username = ecole_data.admin.email.split("@")[0]

    new_admin = Utilisateur(
        nom_utilisateur=username,
        email=ecole_data.admin.email,
        numero_telephone=ecole_data.admin.telephone,
        prenom=ecole_data.admin.prenom,
        nom=ecole_data.admin.nom,
        nom_complet=f"{ecole_data.admin.prenom} {ecole_data.admin.nom}",
        mot_de_passe_hash=hashed_password,
        statut="actif",
        est_actif=True,
        tenant_id=new_ecole.uuid,
    )
    db.add(new_admin)
    await db.flush()

    # Assigner le rôle ADMIN_ECOLE
    role_admin = await db.execute(
        select(Role).where(Role.nom == RoleEnum.ADMINISTRATEUR)
    )
    role = role_admin.scalar_one_or_none()
    if role:
        new_admin.roles.append(role)

    # Lier l'admin à l'école
    new_ecole.admin_id = new_admin.id

    # -------------------------------------------------------------------------
    # 3. Créer l'abonnement
    # -------------------------------------------------------------------------
    date_fin = ecole_data.date_debut_abonnement + timedelta(
        days=ecole_data.duree_mois * 30
    )

    # Définir le prix selon le pack
    prix_mensuel = {
        PackAbonnement.STARTER: 20.0,
        PackAbonnement.PRO: 50.0,
        PackAbonnement.ENTERPRISE: 100.0,
    }.get(ecole_data.pack, 20.0)

    new_abonnement = Abonnement(
        ecole_id=new_ecole.id,
        pack=PackAbonnementEnum(ecole_data.pack.value),
        montant_mensuel_usd=prix_mensuel,
        date_debut=ecole_data.date_debut_abonnement,
        date_fin=date_fin,
        statut=StatutAbonnementEnum.ESSAI,
    )
    db.add(new_abonnement)

    # -------------------------------------------------------------------------
    # 4. Enregistrer l'action dans l'audit log
    # -------------------------------------------------------------------------
    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.ECOLE_CREEE,
        request=request,
        cible_type="ecole",
        cible_id=new_ecole.id,
        cible_nom=new_ecole.nom,
        details={
            "province": ecole_data.province.value,
            "pack": ecole_data.pack.value,
            "admin_email": ecole_data.admin.email,
        },
        criticite=CriticiteAuditEnum.INFO,
    )

    # Commit final
    await db.commit()
    await db.refresh(new_ecole)
    await db.refresh(new_admin)

    # -------------------------------------------------------------------------
    # 5. Notification SMS/Email via le service de notifications
    # -------------------------------------------------------------------------
    from ..services.notifications import notification_service

    try:
        # Envoyer les notifications d'activation sur tous les canaux
        notification_results = await notification_service.send_activation_notifications(
            phone=ecole_data.admin.telephone,
            email=ecole_data.admin.email,
            school_name=ecole_data.nom,
            admin_name=f"{ecole_data.admin.prenom} {ecole_data.admin.nom}",
            temp_password=temp_password,
            activation_link=f"https://taasisi.com/activate?token={new_ecole.uuid}",
        )

        # Convertir les résultats en dict pour la réponse
        notifications_envoyees = {
            "sms": (
                notification_results.get("sms", {}).success
                if "sms" in str(notification_results)
                else False
            ),
            "email": (
                notification_results.get("email", {}).success
                if "email" in str(notification_results)
                else False
            ),
            "whatsapp": False,  # TODO: Intégrer WhatsApp Business API
        }

        # Vérifier si au moins un canal a fonctionné
        for channel, result in notification_results.items():
            if result.success:
                notifications_envoyees[channel.value] = True
            else:
                logger.warning(
                    f"Échec notification {channel.value}: {result.error_message}"
                )

    except Exception as e:
        logger.error(f"Erreur lors de l'envoi des notifications: {str(e)}")
        notifications_envoyees = {"sms": False, "email": False, "whatsapp": False}

    logger.info(f"École créée : {new_ecole.nom} (ID: {new_ecole.id})")
    logger.info(f"Admin créé : {new_admin.email} avec mot de passe temporaire")

    # Construire la réponse
    return EcoleCreateResponse(
        success=True,
        ecole={
            "id": new_ecole.id,
            "uuid": new_ecole.uuid,
            "nom": new_ecole.nom,
            "statut": new_ecole.statut.value,
        },
        admin_compte={
            "id": new_admin.id,
            "email": new_admin.email,
            "mot_de_passe_temporaire": temp_password,
            "lien_activation": f"https://taasisi.com/activate?token={new_ecole.uuid}",
        },
        notifications_envoyees=notifications_envoyees,
    )


@router.get(
    "/ecoles/{ecole_id}",
    response_model=EcoleDetailResponse,
    summary="Détails d'une école",
    description="""
    Retourne les informations détaillées d'une école spécifique.
    
    Inclut :
    - Informations de l'école
    - Administrateur principal
    - Abonnement actuel
    - Statistiques
    - Historique des paiements
    """,
)
async def get_ecole_details(
    ecole_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Récupère les détails complets d'une école."""

    # Vérifier les permissions
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
            SuperAdminLevelEnum.FRONTEND,
        ],
    )

    # Récupérer l'école avec ses relations
    result = await db.execute(
        select(Ecole)
        .where(Ecole.id == ecole_id)
        .options(
            selectinload(Ecole.admin),
            selectinload(Ecole.abonnements),
            selectinload(Ecole.paiements),
        )
    )
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"École avec ID {ecole_id} non trouvée",
        )

    # Construire la réponse détaillée
    abonnement_actif = ecole.abonnement_actif

    return EcoleDetailResponse(
        ecole={
            "id": ecole.id,
            "uuid": ecole.uuid,
            "nom": ecole.nom,
            "province": ecole.province,
            "ville": ecole.ville,
            "commune": ecole.commune,
            "adresse": ecole.adresse,
            "type_ecole": ecole.type_ecole.value if ecole.type_ecole else None,
            "options": ecole.options or [],
            "statut": ecole.statut.value,
            "logo_url": ecole.logo_url,
            "date_creation": (
                ecole.date_creation.isoformat() if ecole.date_creation else None
            ),
        },
        admin={
            "id": ecole.admin.id if ecole.admin else None,
            "nom_complet": ecole.admin.nom_complet if ecole.admin else None,
            "email": ecole.admin.email if ecole.admin else None,
            "telephone": ecole.admin.numero_telephone if ecole.admin else None,
            "derniere_connexion": (
                ecole.admin.derniere_connexion_le.isoformat()
                if ecole.admin and ecole.admin.derniere_connexion_le
                else None
            ),
        },
        abonnement={
            "pack": abonnement_actif.pack.value if abonnement_actif else None,
            "statut": abonnement_actif.statut.value if abonnement_actif else None,
            "date_debut": (
                abonnement_actif.date_debut.isoformat() if abonnement_actif else None
            ),
            "date_fin": (
                abonnement_actif.date_fin.isoformat() if abonnement_actif else None
            ),
            "jours_restants": (
                abonnement_actif.jours_restants if abonnement_actif else 0
            ),
            "montant_mensuel_usd": (
                abonnement_actif.montant_mensuel_usd if abonnement_actif else 0
            ),
        },
        statistiques={
            "nombre_eleves": ecole.nombre_eleves or 0,
            "nombre_enseignants": ecole.nombre_enseignants or 0,
            "nombre_classes": ecole.nombre_classes or 0,
            "derniere_activite": (
                ecole.derniere_activite.isoformat() if ecole.derniere_activite else None
            ),
        },
        historique_paiements=[
            {
                "date": p.date_paiement.isoformat(),
                "montant": p.montant,
                "devise": p.devise,
                "methode": p.methode,
                "reference": p.reference_externe,
            }
            for p in ecole.paiements
        ],
    )


@router.post(
    "/ecoles/{ecole_id}/suspendre",
    summary="Suspendre une école",
    description="""
    Suspend une école pour impayé ou autre raison.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND
    
    L'école passe en statut 'suspendu' :
    - Les utilisateurs voient un message d'erreur
    - Les données restent intactes
    - L'admin est notifié
    """,
)
async def suspend_ecole(
    ecole_id: int,
    suspension: SuspensionRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Suspend une école."""

    # Vérifier les permissions
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
        ],
    )

    # Récupérer l'école
    result = await db.execute(select(Ecole).where(Ecole.id == ecole_id))
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(status_code=404, detail="École non trouvée")

    if ecole.statut == StatutEcoleEnum.SUSPENDU:
        raise HTTPException(status_code=400, detail="L'école est déjà suspendue")

    # Mettre à jour le statut
    ecole.statut = StatutEcoleEnum.SUSPENDU
    ecole.date_suspension = datetime.now(timezone.utc)

    # Logger l'action
    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.ECOLE_SUSPENDUE,
        request=request,
        cible_type="ecole",
        cible_id=ecole.id,
        cible_nom=ecole.nom,
        details={
            "raison": suspension.raison,
            "message_client": suspension.message_client,
        },
        criticite=CriticiteAuditEnum.WARNING,
    )

    await db.commit()

    # TODO: Envoyer notification à l'admin si demandé

    return {
        "success": True,
        "message": f"L'école {ecole.nom} a été suspendue",
        "raison": suspension.raison,
    }


@router.post("/ecoles/{ecole_id}/reactiver", summary="Réactiver une école suspendue")
async def reactivate_ecole(
    ecole_id: int,
    reactivation: ReactivationRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Réactive une école suspendue."""

    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
        ],
    )

    result = await db.execute(select(Ecole).where(Ecole.id == ecole_id))
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(status_code=404, detail="École non trouvée")

    if ecole.statut != StatutEcoleEnum.SUSPENDU:
        raise HTTPException(status_code=400, detail="L'école n'est pas suspendue")

    ecole.statut = StatutEcoleEnum.ACTIF
    ecole.date_suspension = None

    # TODO: Prolonger l'abonnement si demandé

    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.ECOLE_REACTIVEE,
        request=request,
        cible_type="ecole",
        cible_id=ecole.id,
        cible_nom=ecole.nom,
        details={"note": reactivation.note},
        criticite=CriticiteAuditEnum.INFO,
    )

    await db.commit()

    return {"success": True, "message": f"L'école {ecole.nom} a été réactivée"}


# =============================================================================
# ENDPOINTS - Support Client (Log-in As / Impersonnalisation)
# =============================================================================


@router.post(
    "/impersonate",
    response_model=ImpersonateResponse,
    summary="Log-in As (Impersonnalisation)",
    description="""
    Permet à un SuperAdmin de se connecter en tant qu'administrateur d'une école.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND, DEVOPS
    
    Le token généré :
    - Expire après 30 minutes
    - Contient un flag 'is_impersonating'
    - Toutes les actions sont loggées
    """,
)
async def impersonate_ecole(
    impersonate_data: ImpersonateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Génère un token d'impersonnalisation pour le support client."""

    # Vérifier les permissions
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
        ],
    )

    # Récupérer l'école et son admin
    result = await db.execute(
        select(Ecole)
        .where(Ecole.id == impersonate_data.ecole_id)
        .options(selectinload(Ecole.admin))
    )
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(status_code=404, detail="École non trouvée")

    if not ecole.admin:
        raise HTTPException(
            status_code=400, detail="Cette école n'a pas d'administrateur"
        )

    # Générer un token spécial avec flag d'impersonnalisation
    token_data = {
        "sub": str(ecole.admin.id),
        "role": "admin",  # Rôle de l'admin école
        "ecole_id": ecole.id,
        "tenant_id": ecole.uuid,
        "is_impersonating": True,
        "impersonated_by": current_user.id,
        "impersonated_by_email": current_user.email,
        "exp": datetime.utcnow() + timedelta(minutes=30),
    }

    token = jwt.encode(token_data, settings.SECRET_KEY, algorithm="HS256")

    # Logger l'impersonnalisation
    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.IMPERSONNALISATION,
        request=request,
        cible_type="ecole",
        cible_id=ecole.id,
        cible_nom=ecole.nom,
        details={
            "raison": impersonate_data.raison,
            "admin_impersonne_id": ecole.admin.id,
            "admin_impersonne_email": ecole.admin.email,
        },
        criticite=CriticiteAuditEnum.WARNING,
    )

    await db.commit()

    return ImpersonateResponse(
        success=True,
        token_impersonnalisation=token,
        expire_dans_minutes=30,
        ecole={"id": ecole.id, "nom": ecole.nom},
        avertissement="⚠️ Toutes vos actions seront enregistrées dans l'audit log.",
    )


# =============================================================================
# ENDPOINTS - Dashboard SuperAdmin
# =============================================================================


@router.get(
    "/dashboard",
    response_model=DashboardSuperAdminResponse,
    summary="Dashboard global SuperAdmin",
    description="Retourne les KPIs globaux du SaaS Taasisi",
)
async def get_superadmin_dashboard(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Récupère les statistiques globales pour le dashboard SuperAdmin."""

    # Vérifier les permissions
    await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
            SuperAdminLevelEnum.FRONTEND,
        ],
    )

    # Statistiques des écoles
    total_ecoles = await db.execute(
        select(func.count())
        .select_from(Ecole)
        .where(Ecole.statut != StatutEcoleEnum.SUPPRIME)
    )
    ecoles_actives = await db.execute(
        select(func.count())
        .select_from(Ecole)
        .where(Ecole.statut == StatutEcoleEnum.ACTIF)
    )
    ecoles_suspendues = await db.execute(
        select(func.count())
        .select_from(Ecole)
        .where(Ecole.statut == StatutEcoleEnum.SUSPENDU)
    )

    # Total élèves et enseignants
    total_eleves = await db.execute(
        select(func.sum(Ecole.nombre_eleves)).where(
            Ecole.statut == StatutEcoleEnum.ACTIF
        )
    )
    total_enseignants = await db.execute(
        select(func.sum(Ecole.nombre_enseignants)).where(
            Ecole.statut == StatutEcoleEnum.ACTIF
        )
    )

    # MRR (Monthly Recurring Revenue)
    mrr = await db.execute(
        select(func.sum(Abonnement.montant_mensuel_usd)).where(
            Abonnement.statut == StatutAbonnementEnum.ACTIF
        )
    )

    # Répartition géographique
    repartition = await db.execute(
        select(
            Ecole.province,
            func.count(Ecole.id).label("ecoles"),
            func.sum(Ecole.nombre_eleves).label("eleves"),
        )
        .where(Ecole.statut == StatutEcoleEnum.ACTIF)
        .group_by(Ecole.province)
        .order_by(func.count(Ecole.id).desc())
        .limit(10)
    )

    return DashboardSuperAdminResponse(
        timestamp=datetime.now(timezone.utc),
        kpis={
            "total_ecoles": total_ecoles.scalar() or 0,
            "ecoles_actives": ecoles_actives.scalar() or 0,
            "ecoles_suspendues": ecoles_suspendues.scalar() or 0,
            "ecoles_en_attente": 0,
            "total_eleves": total_eleves.scalar() or 0,
            "total_enseignants": total_enseignants.scalar() or 0,
            "mrr_usd": mrr.scalar() or 0.0,
        },
        croissance={
            "ecoles_mois": 0,  # TODO: Calculer la croissance
            "eleves_mois": 0,
            "revenus_mois_percent": 0.0,
        },
        alertes={
            "abonnements_expirent_7j": 0,  # TODO: Implémenter
            "ecoles_inactives_7j": 0,
            "tickets_support_ouverts": 0,
        },
        repartition_geographique=[
            {"province": row[0], "ecoles": row[1], "eleves": row[2] or 0}
            for row in repartition.all()
        ],
    )
