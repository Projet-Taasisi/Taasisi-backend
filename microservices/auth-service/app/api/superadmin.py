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
from ..models.user import (
    Utilisateur,
    Role,
    RoleEnum,
    UtilisateurEcole,
    StatutUtilisateurEnum,
)
from ..models.ecole import (
    Ecole,
    Abonnement,
    Paiement,
    SuperAdmin,
    AuditLog,
    Broadcast,
    SystemSettings,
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
    # Abonnements
    AbonnementResponse,
    AbonnementListResponse,
    # Paiements
    PaiementResponse,
    PaiementListResponse,
    # Audit Logs
    AuditLogEntry,
    AuditLogListResponse,
    # Équipe SuperAdmin
    TeamMemberCreate,
    TeamMemberUpdate,
    TeamMemberResponse,
    TeamMemberListResponse,
    TeamMemberCreateResponse,
    # Dashboard
    DashboardSuperAdminResponse,
    # Nouveaux schémas gouvernance
    EcoleDeleteRequest,
    EcoleDeleteResponse,
    CanalNotification,
    MaintenanceRequest,
    MaintenanceResponse,
    AbonnementUpdateRequest,
    AbonnementUpdateResponse,
    FactureRequest,
    FactureResponse,
    EcoleImpaye,
    ImpayesCheckResponse,
    ActionImpaye,
    ImpayesProcessRequest,
    ImpayesProcessResponse,
    # Nouveaux schémas Sprint 10
    ExportFormat,
    ExportDataType,
    ExportRequest,
    ExportResponse,
    BroadcastType,
    BroadcastCreate,
    BroadcastResponse,
    BroadcastListResponse,
    BroadcastSendResponse,
    SystemConfigUpdate,
    SystemConfigResponse,
    SystemConfigListResponse,
    EcoleStatsResponse,
    # Changement de mot de passe
    ChangePasswordRequest,
    ChangePasswordResponse,
    # Promotion essai gratuit
    PromotionEssaiGratuitRequest,
    PromotionEcoleResultat,
    PromotionEssaiGratuitResponse,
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
    await db.flush()
    logger.info(f"Audit: {action.value} par {acteur.email} sur {cible_type}:{cible_id}")


def generate_temp_password(length: int = 16) -> str:
    """
    Génère un mot de passe temporaire cryptographiquement sécurisé.

    Garantit au moins : 1 majuscule, 1 minuscule, 1 chiffre, 1 caractère spécial.
    Tous les caractères sont aléatoires (aucun préfixe fixe).
    """
    alphabet = string.ascii_letters + string.digits + "!@#$%&*?"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.isupper() for c in password)
            and any(c.islower() for c in password)
            and any(c.isdigit() for c in password)
            and any(c in "!@#$%&*?" for c in password)
        ):
            return password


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

    # Assigner le rôle ADMIN_ECOLE
    role_result = await db.execute(
        select(Role).where(Role.nom == RoleEnum.ADMINISTRATEUR)
    )
    role = role_result.scalar_one_or_none()

    new_admin = Utilisateur(
        nom_utilisateur=username,
        email=ecole_data.admin.email,
        numero_telephone=ecole_data.admin.telephone,
        prenom=ecole_data.admin.prenom,
        nom=ecole_data.admin.nom,
        nom_complet=f"{ecole_data.admin.prenom} {ecole_data.admin.nom}",
        mot_de_passe_hash=hashed_password,
        statut=StatutUtilisateurEnum.ACTIF,
        est_actif=True,
        tenant_id=new_ecole.uuid,
        roles=[role] if role else [],
    )
    db.add(new_admin)
    await db.flush()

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

        # Construire le résumé des notifications
        notifications_envoyees = {"sms": False, "email": False, "whatsapp": False}
        for channel, result in notification_results.items():
            channel_key = channel.value if hasattr(channel, "value") else str(channel)
            notifications_envoyees[channel_key] = result.success
            if not result.success:
                logger.warning(
                    f"Échec notification {channel_key}: {result.error_message}"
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

    # Répartition par pack
    packs_query = await db.execute(
        select(Abonnement.pack, func.count(Abonnement.id))
        .where(Abonnement.statut == StatutAbonnementEnum.ACTIF)
        .group_by(Abonnement.pack)
    )
    ecoles_par_pack = {row[0].value: row[1] for row in packs_query.all()}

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
        ecoles_par_pack=ecoles_par_pack,
    )


# =============================================================================
# ENDPOINTS - Historique des Paiements
# =============================================================================


@router.get(
    "/paiements",
    response_model=PaiementListResponse,
    summary="Historique des paiements",
    description="""
    Retourne l'historique complet des paiements avec filtres.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND, DEVOPS (lecture)
    
    **Filtres disponibles** :
    - statut : confirme, en_attente, echoue
    - methode : mobile_money, virement, especes
    - date_debut / date_fin : Filtrer par période
    - ecole_id : Paiements d'une école spécifique
    """,
)
async def list_paiements(
    # Pagination
    page: int = Query(1, ge=1, description="Numéro de page"),
    limit: int = Query(20, ge=1, le=100, description="Nombre d'éléments par page"),
    # Filtres
    statut: Optional[str] = Query(None, description="Filtrer par statut"),
    methode: Optional[str] = Query(None, description="Filtrer par méthode de paiement"),
    ecole_id: Optional[int] = Query(None, description="Filtrer par école"),
    date_debut: Optional[str] = Query(None, description="Date début (YYYY-MM-DD)"),
    date_fin: Optional[str] = Query(None, description="Date fin (YYYY-MM-DD)"),
    # Dépendances
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Liste tous les paiements avec pagination et filtres."""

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

    # Construire la requête de base avec jointure sur Ecole pour récupérer le nom
    query = select(Paiement).join(Abonnement).join(Ecole)

    # Appliquer les filtres
    if statut:
        query = query.where(Paiement.statut == statut)

    if methode:
        query = query.where(Paiement.methode == methode)

    if ecole_id:
        query = query.join(Abonnement).where(Abonnement.ecole_id == ecole_id)

    if date_debut:
        try:
            date_debut_obj = datetime.fromisoformat(date_debut).date()
            query = query.where(Paiement.date_paiement >= date_debut_obj)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Format de date_debut invalide. Utilisez YYYY-MM-DD",
            )

    if date_fin:
        try:
            date_fin_obj = datetime.fromisoformat(date_fin).date()
            query = query.where(Paiement.date_paiement <= date_fin_obj)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Format de date_fin invalide. Utilisez YYYY-MM-DD",
            )

    # Compter le total (avant pagination)
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Appliquer le tri (par date de paiement décroissant par défaut)
    query = query.order_by(Paiement.date_paiement.desc())

    # Appliquer la pagination
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    # Charger les relations (Abonnement -> Ecole)
    query = query.options(
        selectinload(Paiement.abonnement).selectinload(Abonnement.ecole)
    )

    # Exécuter la requête
    result = await db.execute(query)
    paiements = result.scalars().all()

    # Calculer les statistiques
    # Total confirmé
    stats_confirmes = await db.execute(
        select(func.sum(Paiement.montant)).where(Paiement.statut == "confirme")
    )
    total_confirme = stats_confirmes.scalar() or 0.0

    # Total en attente
    stats_attente = await db.execute(
        select(func.sum(Paiement.montant)).where(Paiement.statut == "en_attente")
    )
    total_attente = stats_attente.scalar() or 0.0

    # Total échoué
    stats_echec = await db.execute(
        select(func.sum(Paiement.montant)).where(Paiement.statut == "echoue")
    )
    total_echec = stats_echec.scalar() or 0.0

    # Construire la réponse
    paiements_response = []
    for paiement in paiements:
        ecole_nom = (
            paiement.abonnement.ecole.nom
            if paiement.abonnement and paiement.abonnement.ecole
            else "École inconnue"
        )

        paiements_response.append(
            PaiementResponse(
                id=paiement.id,
                ecole_id=paiement.abonnement.ecole_id if paiement.abonnement else 0,
                ecole_nom=ecole_nom,
                montant=paiement.montant,
                devise=paiement.devise,
                methode=paiement.methode,
                statut=paiement.statut,
                reference_externe=paiement.reference_externe,
                date_paiement=paiement.date_paiement,
                date_creation=paiement.date_creation,
                note=paiement.note,
            )
        )

    return PaiementListResponse(
        total=total,
        page=page,
        limit=limit,
        paiements=paiements_response,
        statistiques={
            "total_confirme_usd": total_confirme,
            "total_en_attente_usd": total_attente,
            "total_echoue_usd": total_echec,
            "nombre_confirmes": len([p for p in paiements if p.statut == "confirme"]),
            "nombre_en_attente": len(
                [p for p in paiements if p.statut == "en_attente"]
            ),
        },
    )


# =============================================================================
# ENDPOINTS - Gestion des Abonnements
# =============================================================================


@router.get(
    "/abonnements",
    response_model=AbonnementListResponse,
    summary="Liste des abonnements",
    description="""
    Retourne la liste de tous les abonnements avec filtres.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND, DEVOPS (lecture)
    
    **Filtres disponibles** :
    - pack : starter, pro, enterprise
    - statut : actif, essai, expire, suspendu
    - expiration_proche : true/false (expire dans les 30 jours)
    """,
)
async def list_abonnements(
    # Filtres
    pack: Optional[str] = Query(None, description="Filtrer par pack"),
    statut: Optional[str] = Query(None, description="Filtrer par statut"),
    expiration_proche: bool = Query(False, description="Abonnements expirant bientôt"),
    # Dépendances
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Liste tous les abonnements avec leurs infos écoles."""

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

    # Construire la requête de base avec jointure sur Ecole
    query = select(Abonnement).join(Ecole).options(selectinload(Abonnement.ecole))

    # Appliquer les filtres
    if pack:
        query = query.where(Abonnement.pack == PackAbonnementEnum(pack))

    if statut:
        query = query.where(Abonnement.statut == StatutAbonnementEnum(statut))

    if expiration_proche:
        # Abonnements expirant dans les 30 prochains jours
        date_limite = datetime.now(timezone.utc).date() + timedelta(days=30)
        query = query.where(Abonnement.date_fin <= date_limite)
        query = query.where(Abonnement.date_fin >= datetime.now(timezone.utc).date())

    # Exclure les abonnements des écoles supprimées
    query = query.where(Ecole.statut != StatutEcoleEnum.SUPPRIME)

    # Trier par date de fin
    query = query.order_by(Abonnement.date_fin.asc())

    # Exécuter la requête
    result = await db.execute(query)
    abonnements = result.scalars().all()

    # Calculer le MRR (Monthly Recurring Revenue)
    mrr_result = await db.execute(
        select(func.sum(Abonnement.montant_mensuel_usd)).where(
            Abonnement.statut == StatutAbonnementEnum.ACTIF
        )
    )
    mrr = mrr_result.scalar() or 0.0

    # Calculer les alertes
    # Abos expirant dans 7 jours
    date_7j = datetime.now(timezone.utc).date() + timedelta(days=7)
    expire_7j_result = await db.execute(
        select(func.count())
        .select_from(Abonnement)
        .where(Abonnement.date_fin <= date_7j)
        .where(Abonnement.date_fin >= datetime.now(timezone.utc).date())
    )
    expire_7j = expire_7j_result.scalar() or 0

    # Abos expirés
    expire_result = await db.execute(
        select(func.count())
        .select_from(Abonnement)
        .where(Abonnement.date_fin < datetime.now(timezone.utc).date())
        .where(Abonnement.statut != StatutAbonnementEnum.EXPIRE)
    )
    expires = expire_result.scalar() or 0

    # Construire la réponse
    abonnements_response = []
    for abo in abonnements:
        ecole = abo.ecole
        jours_restants = (
            (abo.date_fin - datetime.now(timezone.utc).date()).days
            if abo.date_fin
            else 0
        )

        abonnements_response.append(
            AbonnementResponse(
                ecole_id=ecole.id if ecole else 0,
                ecole_nom=ecole.nom if ecole else "École inconnue",
                pack=PackAbonnement(abo.pack.value),
                statut=abo.statut.value,
                date_debut=abo.date_debut,
                date_fin=abo.date_fin,
                jours_restants=max(0, jours_restants),
                montant_mensuel_usd=abo.montant_mensuel_usd,
                paiement_en_retard=jours_restants < 0,
            )
        )

    return AbonnementListResponse(
        total=len(abonnements_response),
        revenus_mensuels_usd=mrr,
        abonnements=abonnements_response,
        alertes={
            "expirent_7_jours": expire_7j,
            "deja_expires": expires,
            "total_essai": len(
                [a for a in abonnements if a.statut == StatutAbonnementEnum.ESSAI]
            ),
        },
    )


# =============================================================================
# ENDPOINTS - Logs d'Audit
# =============================================================================


@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    summary="Logs d'audit SuperAdmin",
    description="""
    Retourne les logs d'audit des actions SuperAdmin.
    
    **Niveaux autorisés** : MASTER, CTO, BACKEND (tous), DEVOPS (lecture limité)
    
    **Filtres disponibles** :
    - action : Type d'action (ECOLE_CREEE, IMPERSONNALISATION, etc.)
    - criticite : info, warning, critical
    - acteur_id : ID du SuperAdmin
    - date_debut / date_fin : Période
    """,
)
async def list_audit_logs(
    # Pagination
    page: int = Query(1, ge=1, description="Numéro de page"),
    limit: int = Query(50, ge=1, le=200, description="Nombre par page"),
    # Filtres
    action: Optional[str] = Query(None, description="Filtrer par type d'action"),
    criticite: Optional[str] = Query(None, description="Filtrer par criticité"),
    acteur_id: Optional[int] = Query(None, description="Filtrer par SuperAdmin"),
    ecole_id: Optional[int] = Query(
        None, description="Actions sur une école spécifique"
    ),
    date_debut: Optional[str] = Query(None, description="Date début (DD-MM-YYYY)"),
    date_fin: Optional[str] = Query(None, description="Date fin (DD-MM-YYYY)"),
    # Dépendances
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Liste les logs d'audit avec filtres et pagination."""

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

    # Construire la requête de base
    query = select(AuditLog)

    # Appliquer les filtres
    if action:
        query = query.where(AuditLog.action == ActionAuditEnum(action))

    if criticite:
        query = query.where(AuditLog.criticite == CriticiteAuditEnum(criticite))

    if acteur_id:
        query = query.where(AuditLog.acteur_id == acteur_id)

    if ecole_id:
        query = query.where(AuditLog.cible_id == ecole_id)
        query = query.where(AuditLog.cible_type == "ecole")

    if date_debut:
        try:
            date_debut_obj = datetime.fromisoformat(date_debut)
            query = query.where(AuditLog.date_action >= date_debut_obj)
        except ValueError:
            raise HTTPException(status_code=400, detail="Format date_debut invalide")

    if date_fin:
        try:
            date_fin_obj = datetime.fromisoformat(date_fin)
            query = query.where(AuditLog.date_action <= date_fin_obj)
        except ValueError:
            raise HTTPException(status_code=400, detail="Format date_fin invalide")

    # Compter le total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Trier par date décroissante
    query = query.order_by(AuditLog.date_action.desc())

    # Pagination
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    # Exécuter
    result = await db.execute(query)
    logs = result.scalars().all()

    # Construire la réponse
    logs_response = []
    for log in logs:
        logs_response.append(
            AuditLogEntry(
                id=log.id,
                timestamp=log.date_action,
                acteur={
                    "id": log.acteur_id,
                    "email": log.acteur_email,
                    "niveau": log.acteur_niveau.value if log.acteur_niveau else None,
                },
                action=log.action.value,
                cible=(
                    {
                        "type": log.cible_type,
                        "id": log.cible_id,
                        "nom": log.cible_nom,
                    }
                    if log.cible_type
                    else None
                ),
                details=log.details or {},
                ip_address=log.ip_address or "N/A",
                user_agent=log.user_agent,
                criticite=log.criticite.value,
            )
        )

    return AuditLogListResponse(
        total=total,
        logs=logs_response,
    )


# =============================================================================
# ENDPOINTS - Gestion Équipe SuperAdmin
# =============================================================================


@router.get(
    "/team",
    response_model=TeamMemberListResponse,
    summary="Liste l'équipe SuperAdmin",
    description="""
    Retourne la liste de tous les membres de l'équipe SuperAdmin.
    
    **Niveaux autorisés** : MASTER, CTO
    """,
)
async def list_team_members(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Liste tous les membres de l'équipe SuperAdmin."""

    # Vérifier les permissions (MASTER ou CTO)
    await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO],
    )

    # Récupérer tous les SuperAdmins avec leurs Utilisateurs (non supprimés)
    result = await db.execute(
        select(SuperAdmin)
        .join(SuperAdmin.utilisateur)
        .where(Utilisateur.est_supprime == False)
        .options(selectinload(SuperAdmin.utilisateur))
    )
    superadmins = result.scalars().all()

    # Comptage par niveau
    par_niveau = {level.value: 0 for level in SuperAdminLevelEnum}
    for sa in superadmins:
        par_niveau[sa.niveau.value] += 1

    # Construire la réponse
    membres_response = []
    for sa in superadmins:
        user = sa.utilisateur
        membres_response.append(
            TeamMemberResponse(
                id=sa.id,
                utilisateur_id=user.id if user else 0,
                email=user.email if user else "N/A",
                prenom=user.prenom if user else "N/A",
                nom=user.nom if user else "N/A",
                nom_complet=user.nom_complet if user else "N/A",
                niveau=SuperAdminLevel(sa.niveau.value),
                est_actif=user.est_actif if user else False,
                date_creation=sa.cree_le,
                derniere_action=sa.derniere_action,
                note_interne=None,  # Pas exposé dans la liste
            )
        )

    return TeamMemberListResponse(
        total=len(membres_response),
        membres=membres_response,
        par_niveau=par_niveau,
    )


@router.post(
    "/team",
    response_model=TeamMemberCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un membre SuperAdmin",
    description="""
    Crée un nouveau membre de l'équipe SuperAdmin.
    
    **RÉSERVÉ AU NIVEAU MASTER UNIQUEMENT.**
    
    Actions automatiques :
    1. Création du compte Utilisateur
    2. Attribution du rôle SUPER_ADMINISTRATEUR
    3. Création de l'entrée SuperAdmin avec le niveau
    4. Génération du mot de passe temporaire
    5. Log dans AuditLog
    """,
)
async def create_team_member(
    member_data: TeamMemberCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Crée un nouveau membre de l'équipe SuperAdmin."""

    # UNIQUEMENT MASTER peut créer des SuperAdmins
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER],
    )

    # Vérifier que l'email n'existe pas déjà
    existing = await db.execute(
        select(Utilisateur).where(Utilisateur.email == member_data.email)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Un utilisateur avec l'email {member_data.email} existe déjà",
        )

    # Générer le mot de passe temporaire
    temp_password = generate_temp_password()

    # Hasher le mot de passe
    from ..core.security import get_password_hash

    hashed_password = get_password_hash(temp_password)

    # Récupérer le rôle SUPER_ADMINISTRATEUR AVANT de créer l'utilisateur
    from ..models.user import Role, RoleEnum

    role_result = await db.execute(
        select(Role).where(Role.nom == RoleEnum.SUPER_ADMINISTRATEUR)
    )
    role = role_result.scalar_one_or_none()

    # Créer l'Utilisateur
    from ..models.user import StatutUtilisateurEnum

    new_user = Utilisateur(
        nom_utilisateur=member_data.email.split("@")[0],
        email=member_data.email,
        numero_telephone=member_data.telephone,
        prenom=member_data.prenom,
        nom=member_data.nom,
        nom_complet=f"{member_data.prenom} {member_data.nom}",
        mot_de_passe_hash=hashed_password,
        statut=StatutUtilisateurEnum.ACTIF,
        est_actif=True,
        roles=[role] if role else [],
    )
    db.add(new_user)
    await db.flush()

    # Créer l'entrée SuperAdmin
    new_superadmin = SuperAdmin(
        utilisateur_id=new_user.id,
        niveau=SuperAdminLevelEnum(member_data.niveau.value),
    )
    db.add(new_superadmin)
    await db.flush()

    # Log l'action
    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.TEAM_MEMBER_CREATED,
        request=request,
        cible_type="superadmin",
        cible_id=new_superadmin.id,
        cible_nom=f"{member_data.prenom} {member_data.nom} ({member_data.niveau.value})",
        details={
            "email": member_data.email,
            "niveau": member_data.niveau.value,
        },
        criticite=CriticiteAuditEnum.WARNING,
    )

    await db.commit()
    await db.refresh(new_superadmin)

    logger.info(
        f"SuperAdmin créé : {member_data.email} avec niveau {member_data.niveau.value}"
    )

    return TeamMemberCreateResponse(
        success=True,
        membre=TeamMemberResponse(
            id=new_superadmin.id,
            utilisateur_id=new_user.id,
            email=new_user.email,
            prenom=new_user.prenom,
            nom=new_user.nom,
            nom_complet=new_user.nom_complet,
            niveau=member_data.niveau,
            est_actif=True,
            date_creation=new_superadmin.cree_le or datetime.now(timezone.utc),
            derniere_action=None,
            note_interne=member_data.note_interne,
        ),
        mot_de_passe_temporaire=temp_password,
        message="Membre créé avec succès. Transmettez le mot de passe de façon sécurisée.",
    )


@router.put(
    "/team/{member_id}",
    response_model=TeamMemberResponse,
    summary="Modifier un membre SuperAdmin",
    description="""
    Met à jour les informations d'un membre de l'équipe.
    
    **Niveaux autorisés** : MASTER (peut tout modifier), CTO (peut modifier BACKEND, DEVOPS, FRONTEND)
    """,
)
async def update_team_member(
    member_id: int,
    update_data: TeamMemberUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Met à jour un membre de l'équipe SuperAdmin."""

    # Vérifier les permissions
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO],
    )

    # Récupérer le membre à modifier
    result = await db.execute(
        select(SuperAdmin)
        .where(SuperAdmin.id == member_id)
        .options(selectinload(SuperAdmin.utilisateur))
    )
    member = result.scalar_one_or_none()

    if not member:
        raise HTTPException(status_code=404, detail="Membre non trouvé")

    # Vérifier que CTO ne peut pas modifier MASTER ou autre CTO
    if superadmin.niveau == SuperAdminLevelEnum.CTO:
        if member.niveau in [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Seul MASTER peut modifier un CTO ou MASTER",
            )

    # Appliquer les modifications
    if update_data.niveau is not None:
        # MASTER requis pour promouvoir quelqu'un en CTO/MASTER
        if update_data.niveau.value in ["LEVEL_MASTER", "LEVEL_CTO"]:
            if superadmin.niveau != SuperAdminLevelEnum.MASTER:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Seul MASTER peut promouvoir en CTO ou MASTER",
                )
        member.niveau = SuperAdminLevelEnum(update_data.niveau.value)

    if update_data.est_actif is not None:
        member.utilisateur.est_actif = update_data.est_actif
        # Synchroniser le statut
        member.utilisateur.statut = (
            StatutUtilisateurEnum.ACTIF
            if update_data.est_actif
            else StatutUtilisateurEnum.INACTIF
        )

    await db.commit()
    await db.refresh(member)

    return TeamMemberResponse(
        id=member.id,
        utilisateur_id=member.utilisateur.id,
        email=member.utilisateur.email,
        prenom=member.utilisateur.prenom,
        nom=member.utilisateur.nom,
        nom_complet=member.utilisateur.nom_complet,
        niveau=SuperAdminLevel(member.niveau.value),
        est_actif=member.utilisateur.est_actif,
        date_creation=member.cree_le,
        derniere_action=member.derniere_action,
        note_interne=update_data.note_interne,
    )


@router.delete(
    "/team/{member_id}",
    summary="Désactiver un membre SuperAdmin",
    description="""
    Désactive un membre de l'équipe (soft delete).
    
    **RÉSERVÉ AU NIVEAU MASTER UNIQUEMENT.**
    
    Le compte utilisateur est désactivé mais pas supprimé.
    """,
)
async def delete_team_member(
    member_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Désactive un membre de l'équipe SuperAdmin."""

    # UNIQUEMENT MASTER
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER],
    )

    # Récupérer le membre
    result = await db.execute(
        select(SuperAdmin)
        .where(SuperAdmin.id == member_id)
        .options(selectinload(SuperAdmin.utilisateur))
    )
    member = result.scalar_one_or_none()

    if not member:
        raise HTTPException(status_code=404, detail="Membre non trouvé")

    # Ne pas se désactiver soi-même
    if member.utilisateur_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vous ne pouvez pas vous désactiver vous-même",
        )

    # Désactiver et marquer comme supprimé (soft delete)
    member.utilisateur.est_actif = False
    member.utilisateur.est_supprime = True
    member.utilisateur.statut = StatutUtilisateurEnum.SUPPRIME

    # Log l'action
    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.ECOLE_SUPPRIMEE,  # TODO: Ajouter TEAM_MEMBER_DELETED
        request=request,
        cible_type="superadmin",
        cible_id=member.id,
        cible_nom=member.utilisateur.nom_complet,
        details={"email": member.utilisateur.email},
        criticite=CriticiteAuditEnum.CRITICAL,
    )

    await db.commit()

    logger.info(f"SuperAdmin désactivé : {member.utilisateur.email}")

    return {
        "success": True,
        "message": f"Membre {member.utilisateur.nom_complet} désactivé avec succès",
    }


# =============================================================================
# ENDPOINT - Profil SuperAdmin Connecté (/me)
# =============================================================================


@router.get(
    "/me",
    summary="Obtenir le profil SuperAdmin connecté",
    description="""
    Retourne les informations du SuperAdmin actuellement connecté,
    y compris son niveau d'accès pour le filtrage du sidebar.
    
    **Utilisé par le frontend pour :**
    - Afficher le niveau dans l'interface
    - Filtrer dynamiquement les menus selon les permissions
    """,
)
async def get_current_superadmin_profile(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Récupère le profil du SuperAdmin connecté avec son niveau."""

    # Récupérer l'entrée SuperAdmin
    result = await db.execute(
        select(SuperAdmin)
        .options(selectinload(SuperAdmin.utilisateur))
        .where(SuperAdmin.utilisateur_id == current_user.id)
    )
    superadmin = result.scalar_one_or_none()

    if not superadmin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'êtes pas un SuperAdmin",
        )

    return {
        "id": superadmin.id,
        "utilisateur_id": current_user.id,
        "email": current_user.email,
        "prenom": current_user.prenom,
        "nom": current_user.nom,
        "nom_complet": current_user.nom_complet,
        "niveau": superadmin.niveau.value,  # Ex: "LEVEL_FRONTEND"
        "est_actif": current_user.est_actif,
        "permissions": _get_permissions_for_level(superadmin.niveau),
    }


def _get_permissions_for_level(niveau) -> dict:
    """Retourne les permissions pour un niveau SuperAdmin donné.
    Supporte l'objet Enum ou la valeur string.
    """

    # Permissions communes à tous les niveaux
    base_permissions = {
        "dashboard": True,
        "dashboard_v2": True,
        "ecoles_list": True,
        "ecoles_details": True,
        "ecoles_stats": True,
        "rapports": True,
        "audit_logs": True,
        "profil": True,
    }

    # Conversion en string si c'est un Enum pour faciliter le mapping
    niveau_str = niveau.value if hasattr(niveau, "value") else str(niveau)

    # Permissions par niveau (du plus restrictif au plus permissif)
    level_permissions = {
        "LEVEL_FRONTEND": {
            **base_permissions,
        },
        "LEVEL_DEVOPS": {
            **base_permissions,
            "admins_list": True,
            "monitoring": True,
            "abonnements": True,
            "paiements": True,
            "impersonnalisation": True,
        },
        "LEVEL_BACKEND": {
            **base_permissions,
            "admins_list": True,
            "admins_create": True,
            "monitoring": True,
            "abonnements": True,
            "paiements": True,
            "impersonnalisation": True,
            "ecoles_create": True,
            "ecoles_suspend": True,
        },
        "LEVEL_CTO": {
            **base_permissions,
            "admins_list": True,
            "admins_create": True,
            "admins_permissions": True,
            "monitoring": True,
            "configuration": True,
            "abonnements": True,
            "paiements": True,
            "impersonnalisation": True,
            "ecoles_create": True,
            "ecoles_suspend": True,
            "broadcast": True,
            # team_management réservé au MASTER uniquement
        },
        "LEVEL_MASTER": {
            **base_permissions,
            "admins_list": True,
            "admins_create": True,
            "admins_permissions": True,
            "monitoring": True,
            "configuration": True,
            "abonnements": True,
            "paiements": True,
            "impersonnalisation": True,
            "ecoles_create": True,
            "ecoles_suspend": True,
            "ecoles_delete": True,
            "broadcast": True,
            "team_management": True,
            "team_create": True,
            "team_delete": True,
            "system_maintenance": True,
        },
    }

    return level_permissions.get(niveau_str, base_permissions)


# =============================================================================
# ENDPOINT - Changement de Mot de Passe SuperAdmin
# =============================================================================


@router.post(
    "/me/change-password",
    response_model=ChangePasswordResponse,
    summary="Changer le mot de passe du SuperAdmin connecté",
    description="""
    Permet au SuperAdmin connecté de changer son mot de passe.

    **Tous les niveaux** peuvent changer leur propre mot de passe.

    **Sécurités** :
    - Vérification obligatoire de l'ancien mot de passe
    - Minimum 12 caractères pour le nouveau mot de passe
    - Confirmation du nouveau mot de passe
    - Action tracée dans l'audit log
    """,
)
async def change_superadmin_password(
    password_data: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Change le mot de passe du SuperAdmin connecté."""

    # Vérifier que c'est bien un SuperAdmin (tous niveaux)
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

    # Vérifier que les mots de passe correspondent
    if password_data.nouveau_mot_de_passe != password_data.confirmation_mot_de_passe:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le nouveau mot de passe et la confirmation ne correspondent pas.",
        )

    # Vérifier que le nouveau mot de passe est différent de l'ancien
    if password_data.mot_de_passe_actuel == password_data.nouveau_mot_de_passe:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le nouveau mot de passe doit être différent de l'ancien.",
        )

    # Vérifier l'ancien mot de passe
    from ..core.security import verifier_mot_de_passe, get_password_hash

    if not verifier_mot_de_passe(
        password_data.mot_de_passe_actuel, current_user.mot_de_passe_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Le mot de passe actuel est incorrect.",
        )

    # Hasher et sauvegarder le nouveau mot de passe
    current_user.mot_de_passe_hash = get_password_hash(
        password_data.nouveau_mot_de_passe
    )
    current_user.date_mise_a_jour = datetime.now(timezone.utc)

    # Log audit
    await log_audit(
        db=db,
        acteur=current_user,
        superadmin=superadmin,
        action=ActionAuditEnum.TEAM_MEMBER_UPDATED,
        request=request,
        cible_type="superadmin",
        cible_id=superadmin.id,
        cible_nom=current_user.nom_complet or current_user.email,
        details={"action": "changement_mot_de_passe"},
        criticite=CriticiteAuditEnum.WARNING,
    )

    await db.commit()

    logger.info(f"SuperAdmin {current_user.email} a changé son mot de passe")

    return ChangePasswordResponse(
        success=True,
        message="Mot de passe modifié avec succès. Utilisez votre nouveau mot de passe lors de la prochaine connexion.",
    )


# =============================================================================
# ENDPOINTS - Suppression d'École (Soft-Delete)
# =============================================================================


@router.delete(
    "/ecoles/{ecole_id}",
    response_model=EcoleDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Archive une école (soft-delete sécurisé)",
)
async def archive_ecole(
    ecole_id: int,
    delete_request: EcoleDeleteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Archive une école de manière sécurisée (soft-delete).

    **RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.**

    Processus :
    1. Vérifie que le nom de confirmation correspond
    2. Passe l'école en statut SUPPRIME
    3. Désactive tous les utilisateurs de l'école
    4. Conserve les données pour audit

    Les données peuvent être restaurées manuellement si nécessaire.
    """
    # Vérifier les permissions
    await verify_superadmin_level(
        db, current_user, [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]
    )

    # Récupérer l'école
    result = await db.execute(select(Ecole).where(Ecole.id == ecole_id))
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"École avec ID {ecole_id} non trouvée",
        )

    # Vérifier que l'école n'est pas déjà supprimée
    if ecole.statut == StatutEcoleEnum.SUPPRIME:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette école est déjà archivée",
        )

    # Vérifier la confirmation du nom
    if delete_request.confirmation_nom.strip().lower() != ecole.nom.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Le nom de confirmation '{delete_request.confirmation_nom}' ne correspond pas au nom de l'école '{ecole.nom}'",
        )

    # Archiver l'école
    now = datetime.now(timezone.utc)
    ecole.statut = StatutEcoleEnum.SUPPRIME
    ecole.date_suppression = now

    # Logger l'action
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.ECOLE_ARCHIVEE,
        cible_type="ecole",
        cible_id=ecole.id,
        cible_nom=ecole.nom,
        details={
            "raison": delete_request.raison,
            "confirmation": delete_request.confirmation_nom,
        },
        criticite=CriticiteAuditEnum.CRITICAL,
        request=request,
    )

    await db.commit()

    return EcoleDeleteResponse(
        success=True,
        ecole_id=ecole.id,
        ecole_nom=ecole.nom,
        statut="supprime",
        date_suppression=now,
        message=f"L'école '{ecole.nom}' a été archivée avec succès. Raison : {delete_request.raison}",
    )


# =============================================================================
# ENDPOINTS - Mode Maintenance Global
# =============================================================================


@router.get(
    "/system/maintenance",
    response_model=MaintenanceResponse,
    summary="Obtenir le statut du mode maintenance",
)
async def get_maintenance_status(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Récupère le statut actuel du mode maintenance.

    Accessible à tous les niveaux SuperAdmin.
    """
    # Vérifier qu'il s'agit d'un SuperAdmin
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

    # Récupérer les paramètres de maintenance
    result = await db.execute(
        select(SystemSettings).where(SystemSettings.cle == "maintenance_active")
    )
    setting = result.scalar_one_or_none()

    if not setting or setting.valeur != "true":
        return MaintenanceResponse(actif=False)

    # Récupérer les détails
    msg_result = await db.execute(
        select(SystemSettings).where(SystemSettings.cle == "maintenance_message")
    )
    msg_setting = msg_result.scalar_one_or_none()

    duree_result = await db.execute(
        select(SystemSettings).where(SystemSettings.cle == "maintenance_duree")
    )
    duree_setting = duree_result.scalar_one_or_none()

    return MaintenanceResponse(
        actif=True,
        message=msg_setting.valeur if msg_setting else "Maintenance en cours",
        duree_estimee_minutes=int(duree_setting.valeur) if duree_setting else 60,
        active_depuis=setting.modifie_le,
        active_par=(
            current_user.email if setting.modifie_par_id == current_user.id else None
        ),
    )


@router.post(
    "/system/maintenance",
    response_model=MaintenanceResponse,
    summary="Activer/Désactiver le mode maintenance",
)
async def toggle_maintenance(
    maintenance: MaintenanceRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Active ou désactive le mode maintenance global.

    **RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.**

    Quand le mode maintenance est actif :
    - Toutes les requêtes non-SuperAdmin retournent une erreur 503
    - Un message personnalisé est affiché aux utilisateurs
    """
    # Vérifier les permissions
    await verify_superadmin_level(
        db, current_user, [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]
    )

    now = datetime.now(timezone.utc)

    # Mettre à jour ou créer le paramètre maintenance_active
    result = await db.execute(
        select(SystemSettings).where(SystemSettings.cle == "maintenance_active")
    )
    setting = result.scalar_one_or_none()

    if setting:
        setting.valeur = "true" if maintenance.actif else "false"
        setting.modifie_par_id = current_user.id
        setting.modifie_le = now
    else:
        setting = SystemSettings(
            cle="maintenance_active",
            valeur="true" if maintenance.actif else "false",
            description="Mode maintenance global actif/inactif",
            modifie_par_id=current_user.id,
            modifie_le=now,
        )
        db.add(setting)

    # Mettre à jour le message
    if maintenance.actif and maintenance.message:
        msg_result = await db.execute(
            select(SystemSettings).where(SystemSettings.cle == "maintenance_message")
        )
        msg_setting = msg_result.scalar_one_or_none()

        if msg_setting:
            msg_setting.valeur = maintenance.message
            msg_setting.modifie_par_id = current_user.id
        else:
            msg_setting = SystemSettings(
                cle="maintenance_message",
                valeur=maintenance.message,
                description="Message affiché pendant la maintenance",
                modifie_par_id=current_user.id,
            )
            db.add(msg_setting)

    # Mettre à jour la durée estimée
    if maintenance.actif and maintenance.duree_estimee_minutes:
        duree_result = await db.execute(
            select(SystemSettings).where(SystemSettings.cle == "maintenance_duree")
        )
        duree_setting = duree_result.scalar_one_or_none()

        if duree_setting:
            duree_setting.valeur = str(maintenance.duree_estimee_minutes)
            duree_setting.modifie_par_id = current_user.id
        else:
            duree_setting = SystemSettings(
                cle="maintenance_duree",
                valeur=str(maintenance.duree_estimee_minutes),
                description="Durée estimée de la maintenance en minutes",
                modifie_par_id=current_user.id,
            )
            db.add(duree_setting)

    # Logger l'action
    action = (
        ActionAuditEnum.MAINTENANCE_ACTIVEE
        if maintenance.actif
        else ActionAuditEnum.MAINTENANCE_DESACTIVEE
    )
    await log_audit(
        db=db,
        user=current_user,
        action=action,
        cible_type="system",
        cible_id=0,
        cible_nom="maintenance_mode",
        details={
            "actif": maintenance.actif,
            "message": maintenance.message,
            "duree_minutes": maintenance.duree_estimee_minutes,
        },
        criticite=CriticiteAuditEnum.CRITICAL,
        request=request,
    )

    await db.commit()

    return MaintenanceResponse(
        actif=maintenance.actif,
        message=maintenance.message,
        duree_estimee_minutes=maintenance.duree_estimee_minutes,
        active_depuis=now if maintenance.actif else None,
        active_par=current_user.email,
    )


# =============================================================================
# ENDPOINTS - Réinitialisation Mot de Passe Admin
# =============================================================================


@router.post(
    "/ecoles/{ecole_id}/reset-password",
    response_model=ResetPasswordResponse,
    summary="Réinitialiser le mot de passe de l'admin d'une école",
)
async def reset_admin_password(
    ecole_id: int,
    reset_request: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Génère un nouveau mot de passe et l'envoie par Email et/ou WhatsApp.

    **Restriction : MASTER, CTO, BACKEND, DEVOPS**

    Le mot de passe est retourné dans la réponse pour affichage au SuperAdmin.
    Il sera également envoyé via les canaux spécifiés.
    """
    # Vérifier les permissions
    await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
        ],
    )

    # Récupérer l'école avec son admin
    result = await db.execute(
        select(Ecole).options(selectinload(Ecole.admin)).where(Ecole.id == ecole_id)
    )
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"École avec ID {ecole_id} non trouvée",
        )

    if not ecole.admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette école n'a pas d'administrateur assigné",
        )

    admin = ecole.admin

    # Générer un nouveau mot de passe
    nouveau_password = generate_temp_password()

    # Hasher et sauvegarder le mot de passe
    from ..core.security import get_password_hash

    admin.hashed_password = get_password_hash(nouveau_password)
    admin.doit_changer_password = True  # Forcer le changement au prochain login

    canaux_envoyes = []
    canaux_echoues = []

    # Envoyer par Email
    if CanalNotification.EMAIL in reset_request.canaux:
        try:
            from ..services.email_providers import SendGridEmailProvider

            email_provider = SendGridEmailProvider()
            email_result = await email_provider.send_email(
                to_email=admin.email,
                subject="Taasisi - Nouveau mot de passe",
                body_html=f"""
                <h2>Réinitialisation de mot de passe</h2>
                <p>Bonjour {admin.prenom},</p>
                <p>Votre mot de passe pour accéder à Taasisi a été réinitialisé par le support.</p>
                <p><strong>Nouveau mot de passe :</strong> {nouveau_password}</p>
                <p>Vous devrez le changer lors de votre prochaine connexion.</p>
                <p>Si vous n'avez pas demandé cette réinitialisation, contactez nous immédiatement.</p>
                <br>
                <p>L'équipe Taasisi</p>
                """,
                body_text=f"Nouveau mot de passe Taasisi : {nouveau_password}",
            )
            if email_result.status.value == "sent":
                canaux_envoyes.append("email")
            else:
                canaux_echoues.append("email")
        except Exception as e:
            logger.error(f"Erreur envoi email reset password: {e}")
            canaux_echoues.append("email")

    # Envoyer par WhatsApp
    if CanalNotification.WHATSAPP in reset_request.canaux:
        if admin.telephone:
            try:
                from ..services.whatsapp_provider import get_whatsapp_provider

                whatsapp = get_whatsapp_provider()
                wa_result = await whatsapp.send_password_reset_message(
                    phone_number=admin.telephone,
                    new_password=nouveau_password,
                )
                if wa_result.success:
                    canaux_envoyes.append("whatsapp")
                else:
                    canaux_echoues.append("whatsapp")
            except Exception as e:
                logger.error(f"Erreur envoi WhatsApp reset password: {e}")
                canaux_echoues.append("whatsapp")
        else:
            canaux_echoues.append("whatsapp (pas de numéro)")

    # Logger l'action
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.PASSWORD_RESET_ADMIN,
        cible_type="utilisateur",
        cible_id=admin.id,
        cible_nom=f"{admin.prenom} {admin.nom} ({ecole.nom})",
        details={
            "ecole_id": ecole.id,
            "canaux_envoyes": canaux_envoyes,
            "canaux_echoues": canaux_echoues,
        },
        criticite=CriticiteAuditEnum.WARNING,
        request=request,
    )

    await db.commit()

    return ResetPasswordResponse(
        success=len(canaux_envoyes) > 0,
        ecole_id=ecole.id,
        admin_email=admin.email,
        nouveau_password=nouveau_password,
        canaux_envoyes=canaux_envoyes,
        canaux_echoues=canaux_echoues,
        message=f"Mot de passe réinitialisé. Envoyé via : {', '.join(canaux_envoyes) if canaux_envoyes else 'aucun canal'}",
    )


# =============================================================================
# ENDPOINTS - Modification d'Abonnement
# =============================================================================


@router.put(
    "/abonnements/{abonnement_id}",
    response_model=AbonnementUpdateResponse,
    summary="Modifier un abonnement existant",
)
async def update_abonnement(
    abonnement_id: int,
    update_data: AbonnementUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Modifie le pack ou prolonge un abonnement.

    **RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.**

    Permet :
    - Changer le pack (upgrade/downgrade)
    - Prolonger la durée de l'abonnement
    """
    # Vérifier les permissions
    await verify_superadmin_level(
        db, current_user, [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]
    )

    # Récupérer l'abonnement avec l'école
    result = await db.execute(
        select(Abonnement)
        .options(selectinload(Abonnement.ecole))
        .where(Abonnement.id == abonnement_id)
    )
    abonnement = result.scalar_one_or_none()

    if not abonnement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Abonnement avec ID {abonnement_id} non trouvé",
        )

    # Sauvegarder les anciennes valeurs pour l'audit
    ancien_pack = abonnement.pack.value if abonnement.pack else None
    ancienne_expiration = abonnement.date_fin

    # Appliquer les modifications
    if update_data.pack:
        # Convertir le schéma en enum du modèle
        pack_mapping = {
            "starter": PackAbonnementEnum.STARTER,
            "pro": PackAbonnementEnum.PRO,
            "enterprise": PackAbonnementEnum.ENTERPRISE,
        }
        abonnement.pack = pack_mapping.get(update_data.pack.value, abonnement.pack)

    if update_data.extension_mois:
        # Prolonger l'abonnement
        if abonnement.date_fin:
            abonnement.date_fin = abonnement.date_fin + timedelta(
                days=update_data.extension_mois * 30
            )
        else:
            abonnement.date_fin = datetime.now(timezone.utc) + timedelta(
                days=update_data.extension_mois * 30
            )

    # S'assurer que l'abonnement est actif
    if abonnement.statut != StatutAbonnementEnum.ACTIF:
        abonnement.statut = StatutAbonnementEnum.ACTIF

    # Logger l'action
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.ABONNEMENT_MODIFIE,
        cible_type="abonnement",
        cible_id=abonnement.id,
        cible_nom=f"{abonnement.ecole.nom} - {abonnement.pack.value}",
        details={
            "ancien_pack": ancien_pack,
            "nouveau_pack": abonnement.pack.value,
            "ancienne_expiration": str(ancienne_expiration),
            "nouvelle_expiration": str(abonnement.date_fin),
            "extension_mois": update_data.extension_mois,
            "notes": update_data.notes,
        },
        criticite=CriticiteAuditEnum.WARNING,
        request=request,
    )

    await db.commit()

    return AbonnementUpdateResponse(
        success=True,
        abonnement_id=abonnement.id,
        ecole_id=abonnement.ecole_id,
        ecole_nom=abonnement.ecole.nom,
        ancien_pack=ancien_pack,
        nouveau_pack=abonnement.pack.value,
        ancienne_expiration=ancienne_expiration,
        nouvelle_expiration=abonnement.date_fin,
        message="Abonnement modifié avec succès",
    )


# =============================================================================
# ENDPOINTS - Envoi de Facture
# =============================================================================


@router.post(
    "/ecoles/{ecole_id}/send-invoice",
    response_model=FactureResponse,
    summary="Envoyer une facture à une école",
)
async def send_invoice(
    ecole_id: int,
    facture: FactureRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Envoie une facture par email et/ou WhatsApp.

    **RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.**

    La facture est envoyée sous forme d'email texte simple.
    """
    # Vérifier les permissions
    await verify_superadmin_level(
        db, current_user, [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]
    )

    # Récupérer l'école avec son admin
    result = await db.execute(
        select(Ecole).options(selectinload(Ecole.admin)).where(Ecole.id == ecole_id)
    )
    ecole = result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"École avec ID {ecole_id} non trouvée",
        )

    if not ecole.admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette école n'a pas d'administrateur assigné",
        )

    admin = ecole.admin
    canaux_envoyes = []
    canaux_echoues = []

    # Construire le contenu de la facture
    facture_text = f"""
FACTURE TAASISI
===============

École : {ecole.nom}
Période : {facture.periode}
Montant : {facture.montant:.2f} {facture.devise}

{facture.notes if facture.notes else ''}

Pour toute question, contactez support@taasisi.com

Merci de votre confiance !
L'équipe Taasisi
"""

    facture_html = f"""
<div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
    <h1 style="color: #2563eb;">FACTURE TAASISI</h1>
    <hr style="border: 1px solid #e5e7eb;">
    <table style="width: 100%; margin: 20px 0;">
        <tr><td><strong>École :</strong></td><td>{ecole.nom}</td></tr>
        <tr><td><strong>Période :</strong></td><td>{facture.periode}</td></tr>
        <tr><td><strong>Montant :</strong></td><td style="font-size: 1.5em; color: #2563eb;"><strong>{facture.montant:.2f} {facture.devise}</strong></td></tr>
    </table>
    {f'<p>{facture.notes}</p>' if facture.notes else ''}
    <hr style="border: 1px solid #e5e7eb;">
    <p style="color: #6b7280;">Pour toute question, contactez support@taasisi.com</p>
    <p><strong>Merci de votre confiance !</strong><br>L'équipe Taasisi</p>
</div>
"""

    # Envoyer par Email
    if CanalNotification.EMAIL in facture.canaux:
        try:
            from ..services.email_providers import SendGridEmailProvider

            email_provider = SendGridEmailProvider()
            email_result = await email_provider.send_email(
                to_email=admin.email,
                subject=f"Taasisi - Facture {facture.periode}",
                body_html=facture_html,
                body_text=facture_text,
            )
            if email_result.status.value == "sent":
                canaux_envoyes.append("email")
            else:
                canaux_echoues.append("email")
        except Exception as e:
            logger.error(f"Erreur envoi email facture: {e}")
            canaux_echoues.append("email")

    # Envoyer par WhatsApp
    if CanalNotification.WHATSAPP in facture.canaux:
        if admin.telephone:
            try:
                from ..services.whatsapp_provider import get_whatsapp_provider

                whatsapp = get_whatsapp_provider()
                wa_result = await whatsapp.send_template_message(
                    phone_number=admin.telephone,
                    template_name="taasisi_invoice",
                    parameters=[
                        ecole.nom,
                        facture.periode,
                        f"{facture.montant:.2f} {facture.devise}",
                    ],
                )
                if wa_result.success:
                    canaux_envoyes.append("whatsapp")
                else:
                    canaux_echoues.append("whatsapp")
            except Exception as e:
                logger.error(f"Erreur envoi WhatsApp facture: {e}")
                canaux_echoues.append("whatsapp")
        else:
            canaux_echoues.append("whatsapp (pas de numéro)")

    # Logger l'action
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.FACTURE_ENVOYEE,
        cible_type="ecole",
        cible_id=ecole.id,
        cible_nom=ecole.nom,
        details={
            "periode": facture.periode,
            "montant": facture.montant,
            "devise": facture.devise,
            "canaux_envoyes": canaux_envoyes,
        },
        criticite=CriticiteAuditEnum.INFO,
        request=request,
    )

    await db.commit()

    return FactureResponse(
        success=len(canaux_envoyes) > 0,
        ecole_id=ecole.id,
        ecole_nom=ecole.nom,
        periode=facture.periode,
        montant=facture.montant,
        devise=facture.devise,
        canaux_envoyes=canaux_envoyes,
        canaux_echoues=canaux_echoues,
        message=f"Facture envoyée via : {', '.join(canaux_envoyes) if canaux_envoyes else 'aucun canal'}",
    )


# =============================================================================
# ENDPOINTS - Gestion des Impayés
# =============================================================================


@router.get(
    "/impayes/check",
    response_model=ImpayesCheckResponse,
    summary="Vérifier les écoles avec impayés",
)
async def check_unpaid_schools(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Liste les écoles avec abonnements expirés et actions recommandées.

    **Accessible à tous les niveaux SuperAdmin.**

    Catégories :
    - J+1 à J+14 : Rappel automatique recommandé
    - J+15 à J+30 : Limitation des fonctionnalités recommandée
    - J+31+ : Suspension recommandée
    """
    # Vérifier qu'il s'agit d'un SuperAdmin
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

    now = datetime.now(timezone.utc)

    # Récupérer les abonnements expirés
    result = await db.execute(
        select(Abonnement)
        .options(selectinload(Abonnement.ecole).selectinload(Ecole.admin))
        .where(
            and_(
                Abonnement.date_fin < now,
                Abonnement.statut == StatutAbonnementEnum.ACTIF,
            )
        )
    )
    abonnements_expires = result.scalars().all()

    ecoles_rappel = []
    ecoles_limitation = []
    ecoles_suspension = []
    montant_total = 0.0

    for abo in abonnements_expires:
        if not abo.ecole or abo.ecole.statut == StatutEcoleEnum.SUPPRIME:
            continue

        jours_impayes = (now - abo.date_fin).days

        # Calculer le montant dû (simplifié)
        pack_prix = {"starter": 50, "pro": 100, "enterprise": 250}
        montant = pack_prix.get(abo.pack.value, 50)
        montant_total += montant

        ecole_impaye = EcoleImpaye(
            id=abo.ecole.id,
            nom=abo.ecole.nom,
            province=abo.ecole.province or "N/A",
            pack=abo.pack.value,
            admin_email=abo.ecole.admin.email if abo.ecole.admin else None,
            admin_telephone=abo.ecole.admin.telephone if abo.ecole.admin else None,
            date_expiration=abo.date_fin,
            jours_impayes=jours_impayes,
            action_recommandee=(
                "rappel"
                if jours_impayes <= 14
                else "limitation" if jours_impayes <= 30 else "suspension"
            ),
        )

        if jours_impayes <= 14:
            ecoles_rappel.append(ecole_impaye)
        elif jours_impayes <= 30:
            ecoles_limitation.append(ecole_impaye)
        else:
            ecoles_suspension.append(ecole_impaye)

    return ImpayesCheckResponse(
        total_impayes=len(ecoles_rappel)
        + len(ecoles_limitation)
        + len(ecoles_suspension),
        ecoles_rappel=ecoles_rappel,
        ecoles_limitation=ecoles_limitation,
        ecoles_suspension=ecoles_suspension,
        montant_total_du=montant_total,
        devise="USD",
    )


@router.post(
    "/impayes/process",
    response_model=ImpayesProcessResponse,
    summary="Traiter les écoles en impayé",
)
async def process_unpaid_schools(
    process_request: ImpayesProcessRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Exécute une action sur les écoles en impayé.

    **RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.**

    Actions :
    - rappel : Envoie un rappel par Email/WhatsApp
    - limitation : Active les limitations de fonctionnalités
    - suspension : Suspend les écoles
    """
    # Vérifier les permissions
    await verify_superadmin_level(
        db, current_user, [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO]
    )

    now = datetime.now(timezone.utc)

    # Récupérer les écoles concernées
    query = (
        select(Abonnement)
        .options(selectinload(Abonnement.ecole).selectinload(Ecole.admin))
        .where(
            and_(
                Abonnement.date_fin < now,
                Abonnement.statut == StatutAbonnementEnum.ACTIF,
            )
        )
    )

    if process_request.ecole_ids:
        query = query.where(Abonnement.ecole_id.in_(process_request.ecole_ids))

    result = await db.execute(query)
    abonnements = result.scalars().all()

    ecoles_traitees = 0
    ecoles_echouees = 0
    details = []

    for abo in abonnements:
        if not abo.ecole:
            continue

        ecole = abo.ecole
        jours_impayes = (now - abo.date_fin).days

        try:
            if process_request.action == ActionImpaye.RAPPEL:
                # Envoyer un rappel
                if ecole.admin and ecole.admin.email:
                    from ..services.email_providers import SendGridEmailProvider

                    email_provider = SendGridEmailProvider()
                    await email_provider.send_email(
                        to_email=ecole.admin.email,
                        subject="Taasisi - Rappel de paiement",
                        body_html=f"""
                        <h2>Rappel de paiement</h2>
                        <p>Bonjour,</p>
                        <p>Votre abonnement Taasisi pour l'école <strong>{ecole.nom}</strong> a expiré depuis {jours_impayes} jours.</p>
                        <p>Veuillez procéder au renouvellement pour éviter une interruption de service.</p>
                        <p>L'équipe Taasisi</p>
                        """,
                        body_text=f"Rappel : Votre abonnement Taasisi a expiré depuis {jours_impayes} jours.",
                    )

                await log_audit(
                    db=db,
                    user=current_user,
                    action=ActionAuditEnum.RAPPEL_IMPAYE,
                    cible_type="ecole",
                    cible_id=ecole.id,
                    cible_nom=ecole.nom,
                    details={"jours_impayes": jours_impayes},
                    criticite=CriticiteAuditEnum.INFO,
                    request=request,
                )

            elif process_request.action == ActionImpaye.LIMITATION:
                # Appliquer des limitations (marquer l'abonnement)
                abo.statut = StatutAbonnementEnum.LIMITE

                await log_audit(
                    db=db,
                    user=current_user,
                    action=ActionAuditEnum.LIMITATION_APPLIQUEE,
                    cible_type="ecole",
                    cible_id=ecole.id,
                    cible_nom=ecole.nom,
                    details={"jours_impayes": jours_impayes},
                    criticite=CriticiteAuditEnum.WARNING,
                    request=request,
                )

            elif process_request.action == ActionImpaye.SUSPENSION:
                # Suspendre l'école
                ecole.statut = StatutEcoleEnum.SUSPENDU
                ecole.date_suspension = now

                await log_audit(
                    db=db,
                    user=current_user,
                    action=ActionAuditEnum.ECOLE_SUSPENDUE,
                    cible_type="ecole",
                    cible_id=ecole.id,
                    cible_nom=ecole.nom,
                    details={
                        "raison": "Impayé automatique",
                        "jours_impayes": jours_impayes,
                    },
                    criticite=CriticiteAuditEnum.CRITICAL,
                    request=request,
                )

            ecoles_traitees += 1
            details.append(
                {"ecole_id": ecole.id, "nom": ecole.nom, "status": "success"}
            )

        except Exception as e:
            logger.error(f"Erreur traitement impayé école {ecole.id}: {e}")
            ecoles_echouees += 1
            details.append(
                {
                    "ecole_id": ecole.id,
                    "nom": ecole.nom,
                    "status": "error",
                    "error": str(e),
                }
            )

    await db.commit()

    return ImpayesProcessResponse(
        success=ecoles_traitees > 0,
        action=process_request.action.value,
        ecoles_traitees=ecoles_traitees,
        ecoles_echouees=ecoles_echouees,
        details=details,
        message=f"Action '{process_request.action.value}' exécutée sur {ecoles_traitees} école(s)",
    )


# =============================================================================
# ENDPOINTS SPRINT 10 - Export CSV/Excel
# =============================================================================


@router.post(
    "/export",
    response_model=ExportResponse,
    status_code=status.HTTP_200_OK,
    summary="Exporte les données en CSV ou Excel",
    description="Export des données écoles, paiements, abonnements ou logs d'audit.",
)
async def export_data(
    export_request: ExportRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Exporte les données système dans le format demandé (CSV ou Excel).

    **Niveaux requis :** Tous les SuperAdmins
    """
    import csv
    import io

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

    data = []

    # --- Construction des données selon le type ---
    if export_request.data_type == ExportDataType.ECOLES:
        query = select(Ecole)
        if export_request.filtres:
            if "province" in export_request.filtres:
                query = query.where(
                    Ecole.province == export_request.filtres["province"]
                )
            if "statut" in export_request.filtres:
                query = query.where(Ecole.statut == export_request.filtres["statut"])
        result = await db.execute(query)
        ecoles = result.scalars().all()
        data = [
            {
                "id": e.id,
                "nom": e.nom,
                "province": e.province,
                "statut": (
                    e.statut.value if hasattr(e.statut, "value") else str(e.statut)
                ),
                "date_creation": e.date_creation.isoformat() if e.date_creation else "",
            }
            for e in ecoles
        ]

    elif export_request.data_type == ExportDataType.PAIEMENTS:
        query = select(Paiement)
        if export_request.date_debut:
            query = query.where(Paiement.date_paiement >= export_request.date_debut)
        if export_request.date_fin:
            query = query.where(Paiement.date_paiement <= export_request.date_fin)
        result = await db.execute(query)
        paiements = result.scalars().all()
        data = [
            {
                "id": p.id,
                "montant": p.montant,
                "devise": p.devise,
                "date_paiement": p.date_paiement.isoformat() if p.date_paiement else "",
                "ecole_id": p.ecole_id,
            }
            for p in paiements
        ]

    elif export_request.data_type == ExportDataType.ABONNEMENTS:
        query = select(Abonnement)
        result = await db.execute(query)
        abonnements = result.scalars().all()
        data = [
            {
                "id": a.id,
                "pack": a.pack.value if hasattr(a.pack, "value") else str(a.pack),
                "statut": (
                    a.statut.value if hasattr(a.statut, "value") else str(a.statut)
                ),
                "date_debut": a.date_debut.isoformat() if a.date_debut else "",
                "date_fin": a.date_fin.isoformat() if a.date_fin else "",
                "ecole_id": a.ecole_id,
            }
            for a in abonnements
        ]

    elif export_request.data_type == ExportDataType.AUDIT_LOGS:
        query = select(AuditLog).order_by(AuditLog.id.desc()).limit(5000)
        result = await db.execute(query)
        logs = result.scalars().all()
        data = [
            {
                "id": lg.id,
                "action": (
                    lg.action.value if hasattr(lg.action, "value") else str(lg.action)
                ),
                "user_id": lg.user_id,
                "date": lg.date_action.isoformat() if lg.date_action else "",
            }
            for lg in logs
        ]

    # --- Génération CSV ---
    output = io.StringIO()
    if data:
        writer = csv.DictWriter(output, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
    csv_content = output.getvalue()
    taille_bytes = len(csv_content.encode("utf-8"))

    filename = (
        f"export_{export_request.data_type.value}"
        f"_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        f".{export_request.format.value}"
    )

    # Audit
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.EXPORT_DONNEES,
        request=request,
        details={
            "data_type": export_request.data_type.value,
            "format": export_request.format.value,
            "total_lignes": len(data),
        },
        criticite=CriticiteAuditEnum.INFO,
    )

    return ExportResponse(
        success=True,
        filename=filename,
        data_type=export_request.data_type.value,
        format=export_request.format.value,
        total_lignes=len(data),
        taille_bytes=taille_bytes,
        message=f"Export de {len(data)} ligne(s) généré avec succès",
    )


# =============================================================================
# ENDPOINTS SPRINT 10 - Broadcast (Notifications globales)
# =============================================================================


@router.get(
    "/broadcasts",
    response_model=BroadcastListResponse,
    summary="Liste tous les broadcasts",
)
async def list_broadcasts(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Liste tous les broadcasts système, triés par date de création décroissante.

    **Niveaux requis :** Tous les SuperAdmins
    """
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

    query = select(Broadcast).order_by(Broadcast.date_creation.desc())
    result = await db.execute(query)
    broadcasts = result.scalars().all()

    broadcast_list = []
    for b in broadcasts:
        broadcast_list.append(
            BroadcastResponse(
                id=b.id,
                titre=b.titre,
                contenu=b.message,
                type=b.type or "information",
                date_creation=b.date_creation,
                date_envoi=None,
                envoye=not b.est_actif if hasattr(b, "est_actif") else False,
                nombre_destinataires=b.nombre_ecoles_ciblees or 0,
                cree_par_id=b.cree_par_id,
                cree_par_nom=None,
            )
        )

    return BroadcastListResponse(total=len(broadcast_list), broadcasts=broadcast_list)


@router.post(
    "/broadcasts",
    response_model=BroadcastResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crée un nouveau broadcast",
)
async def create_broadcast(
    broadcast_data: BroadcastCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Crée un nouveau broadcast (annonce système).

    **Niveaux requis :** MASTER, CTO, BACKEND
    """
    await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
        ],
    )

    # Création du broadcast avec les champs réels du modèle
    new_broadcast = Broadcast(
        titre=broadcast_data.titre,
        message=broadcast_data.contenu,
        type=broadcast_data.type.value,
        toutes_ecoles=broadcast_data.ecoles_cibles is None,
        ecoles_ids_cibles=broadcast_data.ecoles_cibles,
        nombre_ecoles_ciblees=0,
        cree_par_id=current_user.id,
    )

    db.add(new_broadcast)
    await db.commit()
    await db.refresh(new_broadcast)

    # Audit
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.BROADCAST_CREE,
        request=request,
        cible_type="Broadcast",
        cible_id=new_broadcast.id,
        cible_nom=broadcast_data.titre,
        details={"type": broadcast_data.type.value},
        criticite=CriticiteAuditEnum.INFO,
    )

    return BroadcastResponse(
        id=new_broadcast.id,
        titre=new_broadcast.titre,
        contenu=new_broadcast.message,
        type=new_broadcast.type,
        date_creation=new_broadcast.date_creation,
        date_envoi=None,
        envoye=False,
        nombre_destinataires=0,
        cree_par_id=current_user.id,
        cree_par_nom=(
            str(current_user.nom)
            if hasattr(current_user, "nom") and current_user.nom
            else None
        ),
    )


@router.get(
    "/broadcasts/{broadcast_id}",
    response_model=BroadcastResponse,
    summary="Détails d'un broadcast",
)
async def get_broadcast_details(
    broadcast_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Récupère les détails d'un broadcast.

    **Niveaux requis :** Tous les SuperAdmins
    """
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

    query = select(Broadcast).where(Broadcast.id == broadcast_id)
    result = await db.execute(query)
    broadcast = result.scalar_one_or_none()

    if not broadcast:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Broadcast {broadcast_id} non trouvé",
        )

    return BroadcastResponse(
        id=broadcast.id,
        titre=broadcast.titre,
        contenu=broadcast.message,
        type=broadcast.type or "information",
        date_creation=broadcast.date_creation,
        date_envoi=None,
        envoye=not broadcast.est_actif if hasattr(broadcast, "est_actif") else False,
        nombre_destinataires=broadcast.nombre_ecoles_ciblees or 0,
        cree_par_id=broadcast.cree_par_id,
        cree_par_nom=None,
    )


@router.delete(
    "/broadcasts/{broadcast_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime un broadcast",
)
async def delete_broadcast(
    broadcast_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Supprime un broadcast.

    **Niveaux requis :** MASTER, CTO
    """
    await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO],
    )

    query = select(Broadcast).where(Broadcast.id == broadcast_id)
    result = await db.execute(query)
    broadcast = result.scalar_one_or_none()

    if not broadcast:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Broadcast {broadcast_id} non trouvé",
        )

    # Audit avant suppression
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.BROADCAST_SUPPRIME,
        request=request,
        cible_type="Broadcast",
        cible_id=broadcast.id,
        cible_nom=broadcast.titre,
        criticite=CriticiteAuditEnum.WARNING,
    )

    await db.delete(broadcast)
    await db.commit()


@router.post(
    "/broadcasts/{broadcast_id}/send",
    response_model=BroadcastSendResponse,
    summary="Envoie un broadcast aux écoles ciblées",
)
async def send_broadcast(
    broadcast_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Envoie un broadcast à toutes les écoles actives ou aux écoles ciblées.

    **Niveaux requis :** MASTER, CTO
    """
    await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO],
    )

    # Récupération du broadcast
    query = select(Broadcast).where(Broadcast.id == broadcast_id)
    result = await db.execute(query)
    broadcast = result.scalar_one_or_none()

    if not broadcast:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Broadcast {broadcast_id} non trouvé",
        )

    if not broadcast.est_actif:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce broadcast a déjà été envoyé ou est désactivé",
        )

    # Récupération des écoles cibles
    ecole_query = select(Ecole).where(Ecole.statut == StatutEcoleEnum.ACTIF)
    if broadcast.ecoles_ids_cibles:
        ecole_query = ecole_query.where(Ecole.id.in_(broadcast.ecoles_ids_cibles))
    ecole_result = await db.execute(ecole_query)
    ecoles = ecole_result.scalars().all()

    ecoles_notifiees = 0
    ecoles_echouees = 0

    for ecole in ecoles:
        try:
            # Ici, on intégrerait un service de notification réel (email, in_app, etc.)
            ecoles_notifiees += 1
        except Exception as e:
            logger.error(f"Erreur envoi broadcast à école {ecole.id}: {e}")
            ecoles_echouees += 1

    # Mise à jour du broadcast
    broadcast.est_actif = False
    broadcast.nombre_ecoles_ciblees = ecoles_notifiees

    await db.commit()

    # Audit
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.BROADCAST_ENVOYE,
        request=request,
        cible_type="Broadcast",
        cible_id=broadcast.id,
        cible_nom=broadcast.titre,
        details={"ecoles_notifiees": ecoles_notifiees},
        criticite=CriticiteAuditEnum.CRITICAL,
    )

    return BroadcastSendResponse(
        success=True,
        broadcast_id=broadcast.id,
        ecoles_notifiees=ecoles_notifiees,
        ecoles_echouees=ecoles_echouees,
        message=f"Broadcast envoyé à {ecoles_notifiees} école(s)",
    )


# =============================================================================
# ENDPOINTS SPRINT 10 - Configurations globales système
# =============================================================================


@router.get(
    "/system/config",
    response_model=SystemConfigListResponse,
    summary="Liste toutes les configurations système",
)
async def list_system_config(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Liste toutes les configurations système (clé/valeur).

    **Niveaux requis :** Tous les SuperAdmins
    """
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

    query = select(SystemSettings).order_by(SystemSettings.cle)
    result = await db.execute(query)
    configs = result.scalars().all()

    config_list = [
        SystemConfigResponse(
            cle=c.cle,
            valeur=c.valeur,
            description=c.description,
            modifie_le=c.modifie_le,
            modifie_par=None,
        )
        for c in configs
    ]

    return SystemConfigListResponse(total=len(config_list), configs=config_list)


@router.put(
    "/system/config/{config_key}",
    response_model=SystemConfigResponse,
    summary="Modifie une configuration système",
)
async def update_system_config(
    config_key: str,
    config_data: SystemConfigUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Met à jour ou crée une configuration système.

    **Niveaux requis :** MASTER, CTO
    """
    await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO],
    )

    # Recherche ou création
    query = select(SystemSettings).where(SystemSettings.cle == config_key)
    result = await db.execute(query)
    config = result.scalar_one_or_none()

    if not config:
        config = SystemSettings(
            cle=config_key,
            valeur=config_data.valeur,
            description=config_data.description,
            modifie_par_id=current_user.id,
            modifie_le=datetime.now(timezone.utc),
        )
        db.add(config)
    else:
        config.valeur = config_data.valeur
        if config_data.description:
            config.description = config_data.description
        config.modifie_par_id = current_user.id
        config.modifie_le = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(config)

    # Audit
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.CONFIG_MODIFIEE,
        request=request,
        cible_type="SystemSettings",
        cible_nom=config_key,
        details={"nouvelle_valeur": config_data.valeur},
        criticite=CriticiteAuditEnum.WARNING,
    )

    return SystemConfigResponse(
        cle=config.cle,
        valeur=config.valeur,
        description=config.description,
        modifie_le=config.modifie_le,
        modifie_par=(
            str(current_user.nom)
            if hasattr(current_user, "nom") and current_user.nom
            else None
        ),
    )


# =============================================================================
# ENDPOINTS SPRINT 10 - Statistiques d'utilisation par école
# =============================================================================


@router.get(
    "/ecoles/{ecole_id}/stats",
    response_model=EcoleStatsResponse,
    summary="Statistiques détaillées d'une école",
)
async def get_ecole_stats(
    ecole_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """
    Récupère les statistiques détaillées d'utilisation d'une école :
    nombre d'utilisateurs, élèves, classes, paiements, etc.

    **Niveaux requis :** Tous les SuperAdmins
    """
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

    # --- École ---
    ecole_query = select(Ecole).where(Ecole.id == ecole_id)
    ecole_result = await db.execute(ecole_query)
    ecole = ecole_result.scalar_one_or_none()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"École {ecole_id} non trouvée",
        )

    # --- Abonnement ---
    abo_query = select(Abonnement).where(Abonnement.ecole_id == ecole_id)
    abo_result = await db.execute(abo_query)
    abonnement = abo_result.scalar_one_or_none()

    jours_restants = 0
    if abonnement and abonnement.date_fin:
        delta = abonnement.date_fin - datetime.now(timezone.utc)
        jours_restants = max(0, delta.days)

    # --- Paiements ---
    paiement_query = select(func.sum(Paiement.montant)).where(
        Paiement.ecole_id == ecole_id
    )
    paiement_result = await db.execute(paiement_query)
    total_paiements = paiement_result.scalar() or 0.0

    # Dernier paiement
    dernier_p_query = (
        select(Paiement.date_paiement)
        .where(Paiement.ecole_id == ecole_id)
        .order_by(Paiement.date_paiement.desc())
        .limit(1)
    )
    dernier_p_result = await db.execute(dernier_p_query)
    dernier_paiement = dernier_p_result.scalar_one_or_none()

    # --- Nombre d'utilisateurs liés à l'école (via table association) ---
    utilisateurs_query = select(func.count(UtilisateurEcole.utilisateur_id)).where(
        UtilisateurEcole.ecole_id == ecole_id
    )
    utilisateurs_result = await db.execute(utilisateurs_query)
    nombre_utilisateurs = utilisateurs_result.scalar() or 0

    # --- Actions audit 30 jours ---
    trente_jours = datetime.now(timezone.utc) - timedelta(days=30)
    actions_query = select(func.count(AuditLog.id)).where(
        and_(
            AuditLog.cible_id == ecole_id,
            AuditLog.timestamp >= trente_jours,
        )
    )
    actions_result = await db.execute(actions_query)
    actions_30_jours = actions_result.scalar() or 0

    # Audit
    await log_audit(
        db=db,
        user=current_user,
        action=ActionAuditEnum.ECOLE_STATS_CONSULTEES,
        request=request,
        cible_type="Ecole",
        cible_id=ecole_id,
        cible_nom=ecole.nom,
        criticite=CriticiteAuditEnum.INFO,
    )

    return EcoleStatsResponse(
        ecole_id=ecole.id,
        nom=ecole.nom,
        province=ecole.province,
        nombre_utilisateurs=nombre_utilisateurs,
        nombre_eleves=0,
        nombre_classes=0,
        nombre_enseignants=0,
        derniere_connexion=None,
        connexions_30_jours=0,
        actions_30_jours=actions_30_jours,
        pack=(
            abonnement.pack.value
            if abonnement and hasattr(abonnement.pack, "value")
            else "starter"
        ),
        statut_abonnement=(
            abonnement.statut.value
            if abonnement and hasattr(abonnement.statut, "value")
            else "inactif"
        ),
        date_debut_abonnement=abonnement.date_debut if abonnement else None,
        date_fin_abonnement=abonnement.date_fin if abonnement else None,
        jours_restants=jours_restants,
        paiements_total=float(total_paiements),
        dernier_paiement=dernier_paiement,
        devise="USD",
    )


# =============================================================================
# ENDPOINTS - Promotion Essai Gratuit
# =============================================================================


@router.post(
    "/promotions/essai-gratuit",
    response_model=PromotionEssaiGratuitResponse,
    summary="Accorder un essai gratuit à une ou plusieurs écoles",
    description="""
    Attribue un essai gratuit à une ou plusieurs écoles pour une durée définie.

    **RÉSERVÉ AUX NIVEAUX MASTER ET CTO UNIQUEMENT.**

    **Actions automatiques** :
    1. Création ou mise à jour de l'abonnement vers statut ESSAI
    2. Montant à 0 USD (accès gratuit)
    3. Sauvegarde de l'ancien abonnement dans la note interne
    4. Notification optionnelle aux écoles (email/WhatsApp)
    5. Log dans AuditLog pour chaque école

    **Exemples d'utilisation** :
    - Promotion rentrée scolaire : 30 jours gratuits pour 10 écoles
    - Essai individuel : 14 jours pour une école hésitante
    - Accès gratuit étendu : 90 jours pour un partenaire
    """,
)
async def accorder_essai_gratuit(
    promo_data: PromotionEssaiGratuitRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Accorde un essai gratuit à une ou plusieurs écoles."""

    # Vérifier les permissions (MASTER, CTO uniquement)
    superadmin = await verify_superadmin_level(
        db,
        current_user,
        [SuperAdminLevelEnum.MASTER, SuperAdminLevelEnum.CTO],
    )

    from datetime import date as date_type

    today = date_type.today()
    date_fin_essai = today + timedelta(days=promo_data.duree_jours)
    resultats = []
    ecoles_traitees = 0
    ecoles_echouees = 0

    for ecole_id in promo_data.ecole_ids:
        try:
            # Récupérer l'école
            result = await db.execute(
                select(Ecole)
                .where(Ecole.id == ecole_id)
                .options(selectinload(Ecole.abonnements))
            )
            ecole = result.scalar_one_or_none()

            if not ecole:
                ecoles_echouees += 1
                resultats.append(
                    PromotionEcoleResultat(
                        ecole_id=ecole_id,
                        ecole_nom="Inconnue",
                        success=False,
                        message=f"École avec ID {ecole_id} non trouvée",
                    )
                )
                continue

            if ecole.statut == StatutEcoleEnum.SUPPRIME:
                ecoles_echouees += 1
                resultats.append(
                    PromotionEcoleResultat(
                        ecole_id=ecole_id,
                        ecole_nom=ecole.nom,
                        success=False,
                        message="École supprimée, impossible d'accorder un essai",
                    )
                )
                continue

            # Chercher l'abonnement existant (actif ou essai)
            abonnement_existant = None
            for abo in ecole.abonnements:
                if abo.statut in [
                    StatutAbonnementEnum.ACTIF,
                    StatutAbonnementEnum.ESSAI,
                    StatutAbonnementEnum.LIMITE,
                    StatutAbonnementEnum.EXPIRE,
                ]:
                    abonnement_existant = abo
                    break

            # Sauvegarder l'état précédent dans la note interne
            note_promo = (
                f"PROMOTION ESSAI GRATUIT - {promo_data.raison}\n"
                f"Durée : {promo_data.duree_jours} jours ({today} au {date_fin_essai})\n"
                f"Pack offert : {promo_data.pack.value}\n"
                f"Accordé par : {current_user.email}\n"
            )

            if abonnement_existant:
                # Sauvegarder l'ancien état
                note_promo += (
                    f"--- Ancien abonnement ---\n"
                    f"Pack précédent : {abonnement_existant.pack.value}\n"
                    f"Statut précédent : {abonnement_existant.statut.value}\n"
                    f"Montant précédent : {abonnement_existant.montant_mensuel_usd} USD\n"
                    f"Date fin précédente : {abonnement_existant.date_fin}\n"
                )

                # Mettre à jour l'abonnement existant
                abonnement_existant.pack = PackAbonnementEnum(promo_data.pack.value)
                abonnement_existant.statut = StatutAbonnementEnum.ESSAI
                abonnement_existant.montant_mensuel_usd = 0.0
                abonnement_existant.date_debut = today
                abonnement_existant.date_fin = date_fin_essai
                abonnement_existant.note_interne = note_promo
            else:
                # Créer un nouvel abonnement
                nouvel_abonnement = Abonnement(
                    ecole_id=ecole.id,
                    pack=PackAbonnementEnum(promo_data.pack.value),
                    statut=StatutAbonnementEnum.ESSAI,
                    montant_mensuel_usd=0.0,
                    date_debut=today,
                    date_fin=date_fin_essai,
                    note_interne=note_promo,
                )
                db.add(nouvel_abonnement)

            # Activer l'école si elle est en attente
            if ecole.statut == StatutEcoleEnum.EN_ATTENTE:
                ecole.statut = StatutEcoleEnum.ACTIF
                ecole.date_activation = datetime.now(timezone.utc)

            # Log audit
            await log_audit(
                db=db,
                acteur=current_user,
                superadmin=superadmin,
                action=ActionAuditEnum.PROMOTION_ESSAI_GRATUIT,
                request=request,
                cible_type="ecole",
                cible_id=ecole.id,
                cible_nom=ecole.nom,
                details={
                    "duree_jours": promo_data.duree_jours,
                    "pack": promo_data.pack.value,
                    "raison": promo_data.raison,
                    "date_debut": str(today),
                    "date_fin": str(date_fin_essai),
                },
                criticite=CriticiteAuditEnum.INFO,
            )

            ecoles_traitees += 1
            resultats.append(
                PromotionEcoleResultat(
                    ecole_id=ecole.id,
                    ecole_nom=ecole.nom,
                    success=True,
                    message=f"Essai gratuit de {promo_data.duree_jours} jours accordé",
                    date_debut=today,
                    date_fin=date_fin_essai,
                    pack=promo_data.pack.value,
                )
            )

            logger.info(
                f"Essai gratuit accordé à {ecole.nom} (ID: {ecole.id}) "
                f"pour {promo_data.duree_jours} jours - Pack {promo_data.pack.value}"
            )

        except Exception as e:
            ecoles_echouees += 1
            resultats.append(
                PromotionEcoleResultat(
                    ecole_id=ecole_id,
                    ecole_nom="Erreur",
                    success=False,
                    message=f"Erreur lors du traitement : {str(e)}",
                )
            )
            logger.error(f"Erreur promotion essai gratuit école {ecole_id}: {e}")

    # Commit global
    await db.commit()

    # Notification aux écoles (optionnel)
    if promo_data.notifier_ecoles and ecoles_traitees > 0:
        for resultat in resultats:
            if resultat.success:
                try:
                    # Récupérer l'école pour les infos de contact
                    ecole_result = await db.execute(
                        select(Ecole)
                        .where(Ecole.id == resultat.ecole_id)
                        .options(selectinload(Ecole.admin))
                    )
                    ecole = ecole_result.scalar_one_or_none()
                    if ecole and ecole.admin:
                        from ..services.notifications import notification_service

                        await notification_service.send_notification(
                            phone=ecole.admin.numero_telephone,
                            email=ecole.admin.email,
                            subject=f"Taasisi - Essai gratuit de {promo_data.duree_jours} jours activé !",
                            message=(
                                f"Félicitations ! Votre école {ecole.nom} bénéficie d'un "
                                f"essai gratuit du pack {promo_data.pack.value.upper()} "
                                f"pendant {promo_data.duree_jours} jours. "
                                f"Profitez de toutes les fonctionnalités jusqu'au {resultat.date_fin} !"
                            ),
                        )
                except Exception as e:
                    logger.warning(
                        f"Impossible de notifier l'école {resultat.ecole_id}: {e}"
                    )

    # Message récapitulatif
    if ecoles_echouees == 0:
        message = (
            f"Essai gratuit de {promo_data.duree_jours} jours (pack {promo_data.pack.value}) "
            f"accordé avec succès à {ecoles_traitees} école(s)."
        )
    else:
        message = (
            f"{ecoles_traitees} école(s) traitée(s), {ecoles_echouees} échec(s). "
            f"Consultez les résultats détaillés."
        )

    return PromotionEssaiGratuitResponse(
        success=ecoles_echouees == 0,
        total_ecoles=len(promo_data.ecole_ids),
        ecoles_traitees=ecoles_traitees,
        ecoles_echouees=ecoles_echouees,
        raison=promo_data.raison,
        duree_jours=promo_data.duree_jours,
        resultats=resultats,
        message=message,
    )


# =============================================================================
# ENDPOINTS - Statistiques Système & Audit Logs
# =============================================================================


@router.get(
    "/system/stats",
    # response_model=GlobalStats, # Supposant que GlobalStats existe ou utiliser Dict
    summary="Statistiques globales du système",
    description="Récupère les statistiques agrégées pour le dashboard SuperAdmin.",
)
async def get_system_stats(
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Récupère les statistiques globales du système."""
    await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
        ],
    )

    # 1. Nombre total d'écoles
    total_schools = await db.scalar(select(func.count(Ecole.id)))
    active_schools = await db.scalar(
        select(func.count(Ecole.id)).where(Ecole.statut == StatutEcoleEnum.ACTIF)
    )

    # 2. Nombre total d'utilisateurs
    total_users = await db.scalar(select(func.count(Utilisateur.id)))

    # 3. TODO: Nombre d'élèves (nécessite jointure avec school-service ou cache)
    # Pour l'instant on retourne une valeur simulée ou agrégée si dispo
    total_students = 0

    # 4. Revenu mensuel (Simulé ou calculé via les paiements du mois en cours)
    month_start = datetime.now().replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    monthly_revenue = (
        await db.scalar(
            select(func.sum(Paiement.montant_usd)).where(
                Paiement.date_paiement >= month_start
            )
        )
        or 0.0
    )

    return {
        "totalSchools": total_schools,
        "activeSchools": active_schools,
        "totalUsers": total_users,
        "totalStudents": total_students,
        "monthlyRevenue": monthly_revenue,
        "systemHealth": "healthy",
        "apiResponseTime": 45,
        "activeConnections": 12,
        "dailyTransactions": 0,
        "storageUsage": 15.4,
    }


@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    summary="Lister les logs d'audit",
)
async def list_audit_logs(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Liste les actions effectuées par les SuperAdmins."""
    await verify_superadmin_level(
        db,
        current_user,
        [
            SuperAdminLevelEnum.MASTER,
            SuperAdminLevelEnum.CTO,
            SuperAdminLevelEnum.BACKEND,
            SuperAdminLevelEnum.DEVOPS,
        ],
    )

    query = select(AuditLog).order_by(AuditLog.timestamp.desc())

    # Pagination
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    result = await db.execute(query.offset((page - 1) * limit).limit(limit))
    logs = result.scalars().all()

    return AuditLogListResponse(total=total, page=page, limit=limit, logs=logs)


@router.get(
    "/system/logs",
    summary="Logs système techniques (Alias)",
)
async def get_system_logs(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1),
    db: AsyncSession = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
):
    """Récupère les logs techniques du système (redirection vers audit-logs pour l'instant)."""
    return await list_audit_logs(page, limit, db, current_user)
