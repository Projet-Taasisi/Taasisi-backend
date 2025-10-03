"""
Service pour la gestion des événements scolaires.
Centralise la logique métier liée aux événements pour alléger les endpoints.
"""
import logging
import time
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.communication import (
    EvenementScolaire, Communication, StatutCommunication, TypeEvenement,
    CategorieCommunication, Importance
)
from app.models.destinataire import DestinataireCommunication
from app.models.piece_jointe import PieceJointeCommunication
from app.schemas.communication import (
    EvenementCreate, EvenementUpdate, EvenementFilter,
    DestinataireCommunication
)
from app.utils.error_handling import DatabaseError, ValidationError, PermissionDeniedError, NotFoundError
from app.utils.service_metrics import measure_execution_time, log_performance_data
from app.utils.cache import get_cache, set_cache, invalidate_cache_for_tenant
from app.services.communication_service import CommunicationService

logger = logging.getLogger(__name__)

class EvenementService:
    """
    Service pour la gestion des événements scolaires.
    Regroupe toutes les opérations relatives aux événements.
    """
    
    @staticmethod
    @measure_execution_time("evenement", "create")
    async def create_evenement(
        db: AsyncSession,
        evenement: EvenementCreate,
        user_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Crée un nouvel événement scolaire avec sa communication associée.
        
        Cette méthode implémente:
        - Une vérification des données d'entrée (validation)
        - Création associée de la communication via CommunicationService
        - Création de l'événement avec référence à la communication
        - Mesure des temps d'exécution pour le monitoring
        - Gestion des erreurs avec messages détaillés

        Args:
            db: Session de base de données asynchrone
            evenement: Données de l'événement à créer (schema EvenementCreate)
            user_id: ID de l'utilisateur créant l'événement
            tenant_id: ID du tenant pour l'isolation des données

        Returns:
            Dict[str, Any]: Détails complets de l'événement créé, incluant sa communication

        Raises:
            ValidationError: Si les données fournies sont invalides ou incomplètes
            DatabaseError: Si une erreur de base de données survient pendant la création
        """
        start_time = time.time()
        try:
            # Vérifier que le tenant_id correspond
            if evenement.tenant_id != tenant_id:
                raise ValidationError(
                    message="Le tenant_id ne correspond pas",
                    details={"tenant_id": tenant_id}
                )

            # Créer la communication associée
            communication_data = {
                "titre": evenement.titre,
                "contenu": evenement.description,
                "expediteur_id": user_id,
                "type": CategorieCommunication.EVENEMENT,
                "importance": Importance.NORMALE,
                "tenant_id": tenant_id,
                "destinataires": (evenement.communication.destinataires
                               if evenement.communication.destinataires else [])
            }

            communication_result = await CommunicationService.create_communication(
                db=db,
                communication=communication_data,
                user_id=user_id,
                tenant_id=tenant_id
            )

            # Créer l'événement
            db_evenement = EvenementScolaire(
                titre=evenement.titre,
                date_debut=evenement.date_debut,
                date_fin=evenement.date_fin,
                heure_debut=evenement.heure_debut,
                heure_fin=evenement.heure_fin,
                lieu=evenement.lieu,
                type_evenement=evenement.type_evenement,
                organisateur=evenement.organisateur,
                mots_cles=evenement.mots_cles if evenement.mots_cles else [],
                communication_id=communication_result["id"],
                tenant_id=tenant_id
            )
            
            db.add(db_evenement)
            await db.commit()
            await db.refresh(db_evenement)
            
            # Récupérer la communication complète
            db_communication = await db.get(Communication, communication_result["id"])
            
            # Construire la réponse détaillée
            result = db_evenement.__dict__.copy()
            result.pop("_sa_instance_state", None)
            
            result["communication"] = {
                "id": db_communication.id,
                "titre": db_communication.titre,
                "contenu": db_communication.contenu,
                "expediteur_id": db_communication.expediteur_id,
                "date_creation": db_communication.date_creation.isoformat()
                if db_communication.date_creation else None,
                "statut": db_communication.statut,
                "destinataires": [
                    {
                        "id": dest.id,
                        "groupe_id": dest.groupe_id,
                        "type_destinataire": dest.type_destinataire
                    }
                    for dest in communication_result.get("destinataires", [])
                ]
            }
            
            execution_time = time.time() - start_time
            logger.info(f"Événement {db_evenement.id} créé en {execution_time:.4f}s")
            
            return result
            
        except Exception as e:
            await db.rollback()
            execution_time = time.time() - start_time
            log_performance_data("evenement", "create", execution_time, success=False)
            logger.error(f"Erreur lors de la création de l'événement: {str(e)}")
            
            if isinstance(e, (ValidationError, NotFoundError, PermissionDeniedError)):
                raise
                
            raise DatabaseError(
                message="Erreur lors de la création de l'événement",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("evenement", "get_list")
    async def get_evenements(
        db: AsyncSession,
        tenant_id: str,
        type_evenement: Optional[TypeEvenement] = None,
        date_debut: Optional[date] = None,
        date_fin: Optional[date] = None,
        lieu: Optional[str] = None,
        organisateur: Optional[str] = None,
        mots_cles: Optional[str] = None,
        a_venir: Optional[bool] = None,
        expediteur_id: Optional[int] = None,
        statut: Optional[StatutCommunication] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Récupère la liste des événements avec filtrage possible.
        
        Méthode optimisée avec:
        - Mise en cache des résultats pour réduire les temps de réponse
        - Sélection sélective des colonnes pour réduire le volume de données
        - Utilisation optimisée des index pour les recherches textuelles
        - Construction dynamique des filtres pour minimiser les coûts d'exécution
        - Pagination efficace pour les grands ensembles de données
        
        Args:
            db: Session de base de données asynchrone
            tenant_id: ID du tenant pour l'isolation des données
            type_evenement: Type d'événement pour filtrer (enum TypeEvenement)
            date_debut: Date de début minimale pour filtrer les événements
            date_fin: Date de fin maximale pour filtrer les événements
            lieu: Lieu de l'événement (recherche partielle, utilise les index)
            organisateur: Organisateur de l'événement (recherche partielle, utilise les index)
            mots_cles: Mots-clés à rechercher (séparés par des espaces, utilise les index)
            a_venir: Si True, retourne uniquement les événements à venir (filtre optimisé par date)
            expediteur_id: ID de l'expéditeur pour filtrer les communications
            statut: Statut de la communication associée pour filtrage
            skip: Nombre d'éléments à sauter pour la pagination
            limit: Nombre maximum d'éléments à retourner (limité à 100 par défaut)

        Returns:
            List[Dict[str, Any]]: Liste des événements correspondant aux critères avec pagination

        Raises:
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        start_time = time.time()
        
        # Générer une clé de cache basée sur les paramètres
        cache_params = {
            "tenant_id": tenant_id,
            "type_evenement": type_evenement.value if type_evenement else None,
            "date_debut": date_debut.isoformat() if date_debut else None,
            "date_fin": date_fin.isoformat() if date_fin else None,
            "lieu": lieu,
            "organisateur": organisateur,
            "mots_cles": mots_cles,
            "a_venir": a_venir,
            "expediteur_id": expediteur_id,
            "statut": statut.value if statut else None,
            "skip": skip,
            "limit": limit
        }
        cache_key = f"evenements:{hash(str(cache_params))}"
        
        try:
            # Vérifier d'abord le cache
            cached_result = await get_cache(cache_key, tenant_id)
            if cached_result:
                logger.info(f"Récupération des événements depuis le cache: {cache_key}")
                execution_time = time.time() - start_time
                log_performance_data("evenement", "get_list_cache", execution_time)
                return cached_result

            # Construire la requête de base avec jointure
            query = select(
                EvenementScolaire.id,
                EvenementScolaire.titre,
                EvenementScolaire.date_debut,
                EvenementScolaire.date_fin,
                EvenementScolaire.lieu,
                EvenementScolaire.type_evenement,
                EvenementScolaire.organisateur,
                Communication.statut,
                Communication.expediteur_id
            ).join(
                Communication,
                EvenementScolaire.communication_id == Communication.id
            ).where(
                EvenementScolaire.tenant_id == tenant_id
            )

            # Appliquer les filtres
            if type_evenement:
                query = query.where(EvenementScolaire.type_evenement == type_evenement)
                
            if date_debut:
                query = query.where(EvenementScolaire.date_debut >= date_debut)
                
            if date_fin:
                query = query.where(EvenementScolaire.date_fin <= date_fin)
                
            if lieu:
                query = query.where(EvenementScolaire.lieu.ilike(f"%{lieu}%"))
                
            if organisateur:
                query = query.where(EvenementScolaire.organisateur.ilike(f"%{organisateur}%"))
                
            if mots_cles:
                # Convertir la chaîne de mots-clés en liste
                keywords = mots_cles.split()
                # Créer une condition pour chaque mot-clé (recherche OR)
                for keyword in keywords:
                    query = query.where(EvenementScolaire.mots_cles.any(keyword))
                    
            if a_venir:
                today = date.today()
                query = query.where(EvenementScolaire.date_debut >= today)
                
            if expediteur_id:
                query = query.where(Communication.expediteur_id == expediteur_id)
                
            if statut:
                query = query.where(Communication.statut == statut)

            # Appliquer la pagination
            query = query.order_by(EvenementScolaire.date_debut.desc())
            query = query.offset(skip).limit(limit)

            # Exécuter la requête
            result = await db.execute(query)
            rows = result.all()

            # Construire la réponse
            evenements = []
            for row in rows:
                event = {
                    "id": row.id,
                    "titre": row.titre,
                    "date_debut": row.date_debut.isoformat() if row.date_debut else None,
                    "date_fin": row.date_fin.isoformat() if row.date_fin else None,
                    "lieu": row.lieu,
                    "type_evenement": row.type_evenement,
                    "organisateur": row.organisateur,
                    "communication": {
                        "statut": row.statut,
                        "expediteur_id": row.expediteur_id
                    }
                }
                evenements.append(event)

            # Mettre en cache le résultat (15 minutes = 900 secondes)
            await set_cache(cache_key, evenements, tenant_id, 900)

            execution_time = time.time() - start_time
            logger.info(f"Récupération de {len(evenements)} événements en {execution_time:.4f}s")

            return evenements

        except Exception as e:
            execution_time = time.time() - start_time
            log_performance_data("evenement", "get_list", execution_time, success=False)
            logger.error(f"Erreur lors de la récupération des événements: {str(e)}")
            raise DatabaseError(
                message="Erreur lors de la récupération des événements",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("evenement", "get_detail")
    async def get_evenement(
        db: AsyncSession,
        evenement_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Récupère un événement spécifique avec ses détails complets.
        
        Méthode optimisée avec:
        - Mise en cache des résultats pendant 15 minutes pour améliorer les performances
        - Jointure optimisée avec la communication associée en une seule requête
        - Récupération efficace des relations (destinataires, pièces jointes)
        - Sélection précise des colonnes pour réduire le volume de données
        - Formatage des données optimisé pour l'API
        - Gestion d'exceptions spécifiques pour un meilleur diagnostic

        Args:
            db: Session de base de données asynchrone
            evenement_id: ID unique de l'événement à récupérer
            tenant_id: ID du tenant pour l'isolation des données

        Returns:
            Dict[str, Any]: Détails complets de l'événement, incluant sa communication,
                          ses destinataires et pièces jointes

        Raises:
            NotFoundError: Si l'événement demandé n'existe pas
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        start_time = time.time()
        
        # Clé de cache pour cet événement
        cache_key = f"evenement_detail:{evenement_id}"
        
        try:
            # Vérifier d'abord le cache
            cached_result = await get_cache(cache_key, tenant_id)
            if cached_result:
                logger.info(f"Récupération de l'événement {evenement_id} depuis le cache")
                execution_time = time.time() - start_time
                log_performance_data("evenement", "get_detail_cache", execution_time)
                return cached_result

            # Récupérer l'événement et sa communication associée en une seule requête
            query = select(
                EvenementScolaire,
                Communication
            ).join(
                Communication,
                EvenementScolaire.communication_id == Communication.id
            ).where(
                EvenementScolaire.id == evenement_id,
                EvenementScolaire.tenant_id == tenant_id
            )

            result = await db.execute(query)
            row = result.first()

            if not row:
                raise NotFoundError(
                    message=f"Événement {evenement_id} non trouvé",
                    details={"id": evenement_id}
                )

            db_evenement, db_communication = row

            # Récupérer les destinataires de la communication
            dest_query = text(
                "SELECT d.id, d.groupe_id, d.type_destinataire "
                "FROM destinataires_communication d "
                "WHERE d.communication_id = :comm_id AND d.tenant_id = :tenant_id"
            )
            dest_result = await db.execute(
                dest_query,
                {"comm_id": db_communication.id, "tenant_id": tenant_id}
            )
            destinataires = dest_result.all()

            # Récupérer les pièces jointes de la communication
            pj_query = text(
                "SELECT p.id, p.nom_fichier, p.type_mime, p.taille "
                "FROM pieces_jointes pj "
                "JOIN pieces_jointes_communication pc ON pj.id = pc.piece_jointe_id "
                "WHERE pc.communication_id = :comm_id"
            )
            pj_result = await db.execute(pj_query, {"comm_id": db_communication.id})
            pieces_jointes = pj_result.all()

            # Construire la réponse détaillée
            evenement_dict = {
                "id": db_evenement.id,
                "titre": db_evenement.titre,
                "date_debut": db_evenement.date_debut.isoformat() if db_evenement.date_debut else None,
                "date_fin": db_evenement.date_fin.isoformat() if db_evenement.date_fin else None,
                "heure_debut": db_evenement.heure_debut,
                "heure_fin": db_evenement.heure_fin,
                "lieu": db_evenement.lieu,
                "type_evenement": db_evenement.type_evenement,
                "organisateur": db_evenement.organisateur,
                "mots_cles": db_evenement.mots_cles,
                "tenant_id": db_evenement.tenant_id,
                "communication_id": db_evenement.communication_id,
                "communication": {
                    "id": db_communication.id,
                    "titre": db_communication.titre,
                    "contenu": db_communication.contenu,
                    "expediteur_id": db_communication.expediteur_id,
                    "date_creation": db_communication.date_creation.isoformat()
                    if db_communication.date_creation else None,
                    "date_modification": db_communication.date_modification.isoformat()
                    if db_communication.date_modification else None,
                    "statut": db_communication.statut,
                    "destinataires": [
                        {
                            "id": d.id,
                            "groupe_id": d.groupe_id,
                            "type_destinataire": d.type_destinataire
                        } for d in destinataires
                    ],
                    "pieces_jointes": [
                        {
                            "id": pj.id,
                            "nom_fichier": pj.nom_fichier,
                            "type_mime": pj.type_mime,
                            "taille": pj.taille
                        } for pj in pieces_jointes
                    ]
                }
            }

            # Mettre en cache le résultat (15 minutes = 900 secondes)
            await set_cache(cache_key, evenement_dict, tenant_id, 900)

            execution_time = time.time() - start_time
            logger.info(f"Événement {evenement_id} récupéré en {execution_time:.4f}s")

            return evenement_dict

        except NotFoundError:
            # Propager cette erreur spécifique
            raise
        except Exception as e:
            execution_time = time.time() - start_time
            log_performance_data("evenement", "get_detail", execution_time, success=False)
            logger.error(f"Erreur lors de la récupération de l'événement {evenement_id}: {str(e)}")

            raise DatabaseError(
                message=f"Erreur lors de la récupération de l'événement {evenement_id}",
                details={"error": str(e)}
            )

    @staticmethod
    @measure_execution_time("evenement", "delete")
    async def delete_evenement(
        db: AsyncSession,
        evenement_id: int,
        user_id: int,
        tenant_id: str,
        user_role: str
    ) -> Dict[str, Any]:
        """
        Supprime un événement et sa communication associée.

        Args:
            db: Session de base de données
            evenement_id: ID de l'événement à supprimer
            user_id: ID de l'utilisateur effectuant la suppression
            tenant_id: ID du tenant
            user_role: Rôle de l'utilisateur

        Returns:
            Résultat de la suppression

        Raises:
            NotFoundError: Si l'événement n'existe pas
            PermissionDeniedError: Si l'utilisateur n'a pas les droits
            DatabaseError: Si une erreur de base de données survient
        """
        start_time = time.time()
        
        try:
            # Récupérer l'événement avec sa communication en une seule requête
            query = select(
                EvenementScolaire,
                Communication
            ).join(
                Communication,
                EvenementScolaire.communication_id == Communication.id
            ).where(
                EvenementScolaire.id == evenement_id,
                EvenementScolaire.tenant_id == tenant_id
            )

            result = await db.execute(query)
            row = result.first()

            if not row:
                raise NotFoundError(
                    message=f"Événement {evenement_id} non trouvé",
                    details={"id": evenement_id}
                )

            db_evenement, db_communication = row

            # Vérifier les droits d'accès
            if hasattr(db_evenement, 'created_by') and \
               db_evenement.created_by != user_id and \
               user_role not in ["directeur", "admin"]:
                raise PermissionDeniedError(
                    message="Droits insuffisants pour supprimer cet événement",
                    details={"required_role": "directeur, admin ou créateur"}
                )

            # Récupérer l'ID de la communication pour la suppression
            communication_id = db_evenement.communication_id

            # Utiliser une transaction pour garantir l'atomicité
            async with db.begin():
                # 1. Supprimer l'événement (utiliser une requête SQL directe pour les performances)
                delete_event_query = text(
                    "DELETE FROM evenements_scolaires "
                    "WHERE id = :id AND tenant_id = :tenant_id"
                )
                await db.execute(
                    delete_event_query,
                    {"id": evenement_id, "tenant_id": tenant_id}
                )
                
                # 2. Supprimer les relations pour la communication
                await db.execute(
                    text("DELETE FROM pieces_jointes_communication "
                         "WHERE communication_id = :comm_id"),
                    {"comm_id": communication_id}
                )
                
                await db.execute(
                    text("DELETE FROM destinataires_communication "
                         "WHERE communication_id = :comm_id"),
                    {"comm_id": communication_id}
                )
                
                await db.execute(
                    text("DELETE FROM receptions_communication "
                         "WHERE communication_id = :comm_id"),
                    {"comm_id": communication_id}
                )
                
                # 3. Supprimer la communication
                await db.execute(
                    text("DELETE FROM communications "
                         "WHERE id = :id"),
                    {"id": communication_id}
                )

            # Invalider les caches concernés
            await invalidate_cache_for_tenant(tenant_id, "evenements:*")
            await invalidate_cache_for_tenant(tenant_id, f"evenement_detail:{evenement_id}")

            execution_time = time.time() - start_time
            logger.info(f"Événement {evenement_id} supprimé en {execution_time:.4f}s")

            return {
                "success": True,
                "message": f"Événement {evenement_id} supprimé avec succès"
            }

        except (NotFoundError, PermissionDeniedError):
            # Propager ces erreurs spécifiques
            raise
        except Exception as e:
            execution_time = time.time() - start_time
            log_performance_data("evenement", "delete", execution_time, success=False)
            logger.error(
                f"Erreur lors de la suppression de l'événement {evenement_id}: {str(e)}"
            )
            raise DatabaseError(
                message="Erreur lors de la suppression de l'événement",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("evenement", "update")
    async def update_evenement(
        db: AsyncSession,
        evenement_id: int,
        update_data: EvenementUpdate,
        user_id: int,
        tenant_id: str,
        user_role: str
    ) -> Dict[str, Any]:
        """
        Met à jour un événement existant de manière optimisée.
        
        Cette implémentation utilise une approche efficace avec:
        - Gestion de cache (mise en cache et invalidation)
        - Une seule transaction pour garantir l'atomicité
        - Requêtes SQL directes pour les opérations batch (destinataires, pièces jointes)
        - Vérification optimisée des permissions
        - Rollback automatique en cas d'erreur

        Args:
            db: Session de base de données asynchrone
            evenement_id: ID de l'événement à mettre à jour
            update_data: Données de mise à jour de l'événement
            user_id: ID de l'utilisateur effectuant la mise à jour
            tenant_id: ID du tenant pour l'isolation des données
            user_role: Rôle de l'utilisateur pour la vérification des permissions

        Returns:
            Dict[str, Any]: Événement mis à jour avec ses relations

        Raises:
            NotFoundError: Si l'événement n'existe pas
            PermissionDeniedError: Si l'utilisateur n'a pas les droits nécessaires
            ValidationError: Si les données fournies sont invalides
            DatabaseError: Si une erreur de base de données survient pendant la transaction
        """
        start_time = time.time()
        
        try:
            # Vérifier le cache pour éviter des mises à jour inutiles
            cache_key = f"evenement_detail:{evenement_id}"
            cached_result = await get_cache(cache_key, tenant_id)
            if cached_result and cached_result.get("_etag") == update_data.dict().get("_etag"):
                logger.info(f"Pas de modification détectée pour l'événement {evenement_id}")
                return cached_result

            # Vérifier que le tenant_id correspond
            if update_data.tenant_id != tenant_id:
                raise ValidationError(
                    message="Tenant ID incorrect",
                    details={"tenant_id": f"Doit être {tenant_id}"}
                )

            # Optimisation: Récupérer à la fois l'événement et sa communication
            # avec une seule requête (jointure)
            query = select(
                EvenementScolaire,
                Communication
            ).join(
                Communication,
                EvenementScolaire.communication_id == Communication.id
            ).where(
                EvenementScolaire.id == evenement_id,
                EvenementScolaire.tenant_id == tenant_id
            )

            result = await db.execute(query)
            row = result.first()

            if not row:
                raise NotFoundError(
                    message=f"Evenement {evenement_id} non trouvé",
                    details={"id": evenement_id}
                )

            db_evenement, db_communication = row

            # Vérifier les droits d'accès
            if hasattr(db_evenement, 'created_by') and \
               db_evenement.created_by != user_id and \
               user_role not in ["directeur", "admin"]:
                raise PermissionDeniedError(
                    message="Droits insuffisants pour modifier cet événement",
                    details={"required_role": "directeur, admin ou créateur"}
                )

            # Utiliser une transaction pour garantir l'atomicité
            async with db.begin():
                # 1. Mettre à jour les champs de l'événement
                update_fields = update_data.dict(
                    exclude_unset=True,
                    exclude={"communication"}
                )

                for key, value in update_fields.items():
                    setattr(db_evenement, key, value)

                # 2. Mettre à jour la communication si nécessaire
                if update_data.communication:
                    comm_update = update_data.communication.dict(exclude_unset=True)

                    # Mettre à jour les champs simples
                    for key, value in comm_update.items():
                        if key not in ["destinataires", "pieces_jointes_ids"]:
                            setattr(db_communication, key, value)

                    # Mettre à jour la date de modification
                    db_communication.date_modification = datetime.now()

                    # 3. Gestion optimisée des destinataires
                    if "destinataires" in comm_update and comm_update["destinataires"]:
                        # Supprimer les anciens destinataires en une seule requête
                        await db.execute(
                            text("DELETE FROM destinataires_communication "
                                 "WHERE communication_id = :comm_id"),
                            {"comm_id": db_communication.id}
                        )

                        # Préparer l'insertion des nouveaux destinataires en batch
                        # pour réduire le nombre de requêtes
                        if comm_update["destinataires"]:
                            values_sql = ",".join([
                                f"({db_communication.id}, "
                                f"{dest.groupe_id}, "
                                f"'{dest.type_destinataire}', "
                                f"'{tenant_id}')"
                                for dest in comm_update["destinataires"]
                            ])

                            if values_sql:
                                await db.execute(
                                    text(f"INSERT INTO destinataires_communication "
                                         f"(communication_id, groupe_id, "
                                         f"type_destinataire, tenant_id) "
                                         f"VALUES {values_sql}")
                                )

                    # 4. Gestion optimisée des pièces jointes
                    if "pieces_jointes_ids" in comm_update and \
                       comm_update["pieces_jointes_ids"]:
                        # Supprimer les anciennes associations en une seule requête
                        await db.execute(
                            text("DELETE FROM pieces_jointes_communication "
                                 "WHERE communication_id = :comm_id"),
                            {"comm_id": db_communication.id}
                        )
                    
                        # Préparer l'insertion des nouvelles associations en batch
                        if comm_update["pieces_jointes_ids"]:
                            values_sql = ",".join([
                                f"({db_communication.id}, {pj_id})"
                                for pj_id in comm_update["pieces_jointes_ids"]
                            ])

                            if values_sql:
                                await db.execute(
                                    text(f"INSERT INTO pieces_jointes_communication "
                                         f"(communication_id, piece_jointe_id) "
                                         f"VALUES {values_sql}")
                                )

            # Construire la réponse optimisée
            evenement_dict = {
                "id": db_evenement.id,
                "titre": db_evenement.titre,
                "date_debut": db_evenement.date_debut.isoformat() if db_evenement.date_debut else None,
                "date_fin": db_evenement.date_fin.isoformat() if db_evenement.date_fin else None,
                "heure_debut": db_evenement.heure_debut,
                "heure_fin": db_evenement.heure_fin,
                "lieu": db_evenement.lieu,
                "type_evenement": db_evenement.type_evenement,
                "organisateur": db_evenement.organisateur,
                "mots_cles": db_evenement.mots_cles,
                "tenant_id": db_evenement.tenant_id,
                "communication_id": db_evenement.communication_id,
                "communication": {
                    "id": db_communication.id,
                    "titre": db_communication.titre,
                    "contenu": db_communication.contenu,
                    "expediteur_id": db_communication.expediteur_id,
                    "date_creation": db_communication.date_creation.isoformat()
                    if db_communication.date_creation else None,
                    "date_modification": db_communication.date_modification.isoformat()
                    if db_communication.date_modification else None,
                    "statut": db_communication.statut
                },
                "_etag": hash(str(update_data.dict()))  # Tag pour détecter les changements
            }

            # Invalider et mettre à jour le cache
            await set_cache(cache_key, evenement_dict, tenant_id, 900)
            await invalidate_cache_for_tenant(tenant_id, "evenements:*")

            execution_time = time.time() - start_time
            logger.info(f"Événement {evenement_id} mis à jour en {execution_time:.4f}s")

            return evenement_dict

        except (NotFoundError, PermissionDeniedError, ValidationError):
            # Propager les erreurs spécifiques
            raise
        except Exception as e:
            await db.rollback()
            execution_time = time.time() - start_time
            log_performance_data("evenement", "update", execution_time, success=False)
            logger.error(
                f"Erreur mise à jour événement {evenement_id}: {str(e)}"
            )
            raise DatabaseError(
                message="Erreur lors de la mise à jour de l'événement",
                details={"error": str(e)}
            )
