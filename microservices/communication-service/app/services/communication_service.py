"""
Service pour la gestion des communications générales.
Centralise la logique métier liée aux communications pour alléger les endpoints.
"""
import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from sqlalchemy import update, delete
from fastapi import UploadFile

from app.models.communication import (
    Communication, ReceptionCommunication, PieceJointe,
    TypeCommunication, StatutCommunication, PrioriteCommunication
)
from app.schemas.communication import (
    CommunicationCreate, CommunicationUpdate,
    CommunicationDetail, CommunicationList
)
from app.utils.error_handling import (
    DatabaseError, NotFoundError, ValidationError, ForbiddenError
)
from app.utils.cache_manager import invalidate_cache
from app.utils.service_metrics import measure_execution_time, log_performance_data
from app.utils.cache import get_cache, set_cache, invalidate_cache_for_tenant
from app.utils.messaging import publish_message
import time

# Configuration du logger
logger = logging.getLogger("communication-service.services.communication")


class CommunicationService:
    """
    Service pour la gestion des communications.
    Regroupe toutes les opérations relatives aux communications.
    """
    
    @staticmethod
    async def create_communication(
        db: AsyncSession,
        communication: CommunicationCreate,
        user_id: int,
        tenant_id: str,
        user_role: str
    ) -> Dict[str, Any]:
        """
        Crée une nouvelle communication.
        
        Args:
            db: Session de base de données
            communication: Données de la communication à créer
            user_id: ID de l'utilisateur qui crée la communication
            tenant_id: ID du tenant
            user_role: Rôle de l'utilisateur
            
        Returns:
            La communication créée avec ses détails
            
        Raises:
            ValidationError: Si les données sont invalides
            DatabaseError: Si une erreur de base de données survient
        """
        # Vérifier les autorisations
        if user_role not in ["enseignant", "secretaire", "directeur", "admin"]:
            raise ForbiddenError(
                message="Vous n'avez pas les droits pour créer une communication",
                details={"required_role": "enseignant ou supérieur"}
            )
        
        try:
            # Créer la communication
            db_communication = Communication(
                titre=communication.titre,
                contenu=communication.contenu,
                expediteur_id=communication.expediteur_id or user_id,
                type=TypeCommunication.COMMUNICATION,
                statut=communication.statut or StatutCommunication.BROUILLON,
                priorite=communication.priorite or PrioriteCommunication.NORMALE,
                signature_requise=communication.signature_requise or False,
                portee=communication.portee,
                date_creation=datetime.now(),
                tenant_id=tenant_id
            )
            
            # Si la communication est à envoyer immédiatement, définir la date d'envoi
            if db_communication.statut == StatutCommunication.ENVOYE:
                db_communication.date_envoi = datetime.now()
            
            db.add(db_communication)
            await db.commit()
            await db.refresh(db_communication)
            
            # Ajouter les pièces jointes si fournies
            if communication.pieces_jointes_ids:
                for piece_id in communication.pieces_jointes_ids:
                    stmt = """
                    INSERT INTO pieces_jointes_communication 
                    (communication_id, piece_jointe_id) VALUES (:comm_id, :piece_id)
                    """
                    await db.execute(
                        stmt, 
                        {"comm_id": db_communication.id, "piece_id": piece_id}
                    )
                await db.commit()
            
            # Ajouter les destinataires
            if communication.destinataires:
                for dest in communication.destinataires:
                    stmt = """
                    INSERT INTO destinataires_communication 
                    (communication_id, groupe_id, type_destinataire, tenant_id) 
                    VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)
                    """
                    await db.execute(
                        stmt, 
                        {
                            "comm_id": db_communication.id,
                            "groupe_id": dest.groupe_id,
                            "type_dest": dest.type_destinataire,
                            "tenant_id": tenant_id
                        }
                    )
                await db.commit()
            
            # Si la communication est à envoyer immédiatement, envoyer les notifications
            if db_communication.statut == StatutCommunication.ENVOYE:
                await CommunicationService.envoyer_communication(
                    db, db_communication.id, tenant_id
                )
            
            # Préparer le résultat détaillé
            result = db_communication.__dict__.copy()
            result.pop("_sa_instance_state", None)
            
            # Récupérer les destinataires
            stmt = """
            SELECT groupe_id, type_destinataire 
            FROM destinataires_communication 
            WHERE communication_id = :comm_id
            """
            destinataires_result = await db.execute(
                stmt, {"comm_id": db_communication.id}
            )
            destinataires = destinataires_result.fetchall()
            result["destinataires"] = [
                {"groupe_id": d.groupe_id, "type_destinataire": d.type_destinataire}
                for d in destinataires
            ]
            
            # Récupérer les pièces jointes
            stmt = """
            SELECT piece_jointe_id 
            FROM pieces_jointes_communication 
            WHERE communication_id = :comm_id
            """
            pieces_result = await db.execute(
                stmt, {"comm_id": db_communication.id}
            )
            pieces = pieces_result.fetchall()
            result["pieces_jointes_ids"] = [p.piece_jointe_id for p in pieces]
            
            return result
            
        except IntegrityError as e:
            await db.rollback()
            logger.error(f"Erreur d'intégrité lors de la création d'une communication: {str(e)}")
            raise DatabaseError(
                message="Erreur d'intégrité lors de la création de la communication",
                details={"error": str(e)}
            )
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de la création d'une communication: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la création de la communication: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("communication", "get_communications")
    async def get_communications(
        db: AsyncSession,
        tenant_id: str,
        user_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
        type_communication: Optional[TypeCommunication] = None,
        statut: Optional[StatutCommunication] = None,
        expediteur_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Récupère la liste des communications avec filtrage possible et gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Mesure précise du temps d'exécution pour le monitoring des performances
        - Mise en cache des résultats fréquemment demandés pour réduire la charge de la base de données
        - Requêtes SQL optimisées et sélection sélective des colonnes nécessaires
        - Filtrage dynamique selon les paramètres fournis
        - Pagination efficace et optimisée
        - Formatage des données optimisé pour l'API
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            tenant_id: ID du tenant pour l'isolation des données
            user_id: ID optionnel de l'utilisateur pour filtrer ses communications uniquement
            skip: Nombre d'éléments à sauter pour la pagination (défaut: 0)
            limit: Nombre maximum d'éléments à retourner (défaut: 100)
            type_communication: Filtre optionnel par type de communication
            statut: Filtre optionnel par statut de la communication
            expediteur_id: Filtre optionnel par ID de l'expéditeur
            
        Returns:
            List[Dict[str, Any]]: Liste des communications formatées avec leurs attributs principaux
            
        Raises:
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Générer une clé de cache unique pour cette requête
            cache_params = f"{type_communication}:{statut}:{expediteur_id}:{user_id}:{skip}:{limit}"
            cache_key = f"communications_list:{tenant_id}:{hashlib.md5(cache_params.encode()).hexdigest()}"
            
            # Vérifier si les données sont en cache
            cached_data = await get_cache(cache_key, tenant_id)
            if cached_data:
                # Journaliser l'utilisation du cache
                elapsed_time = time.time() - start_time
                log_performance_data("get_communications_cache_hit", elapsed_time, {
                    "tenant_id": tenant_id,
                    "type_communication": str(type_communication) if type_communication else "None",
                    "statut": str(statut) if statut else "None",
                    "skip": skip,
                    "limit": limit
                })
                return cached_data
            
            # Construire la requête SQL optimisée avec sélection sélective des colonnes
            # Utilisation de SQL natif pour de meilleures performances
            base_query = """
            SELECT id, titre, date_creation, date_mise_a_jour, type_communication, 
                   statut, expediteur_id, priorite, tenant_id
            FROM communications
            WHERE tenant_id = :tenant_id
            """
            
            # Ajouter les filtres si fournis
            conditions = []
            params = {"tenant_id": tenant_id}
            
            if type_communication:
                conditions.append("type_communication = :type_comm")
                params["type_comm"] = type_communication.value if hasattr(type_communication, 'value') else type_communication
            
            if statut:
                conditions.append("statut = :statut")
                params["statut"] = statut.value if hasattr(statut, 'value') else statut
            
            if expediteur_id:
                conditions.append("expediteur_id = :expediteur_id")
                params["expediteur_id"] = expediteur_id
            
            if user_id:
                # Si user_id est fourni, rechercher dans les communications où l'utilisateur est expéditeur
                # ou destinataire via une sous-requête optimisée
                conditions.append("""
                (expediteur_id = :user_id OR id IN (
                    SELECT DISTINCT communication_id 
                    FROM destinataires_communication 
                    WHERE groupe_id = :user_id AND tenant_id = :tenant_id
                ))
                """)
                params["user_id"] = user_id
            
            # Ajouter les conditions à la requête
            if conditions:
                base_query += " AND " + " AND ".join(conditions)
            
            # Ajouter le tri (du plus récent au plus ancien)
            base_query += " ORDER BY date_creation DESC"
            
            # Ajouter la pagination
            base_query += " LIMIT :limit OFFSET :skip"
            params["skip"] = skip
            params["limit"] = limit
            
            # Exécuter la requête optimisée
            result = await db.execute(base_query, params)
            communications = result.fetchall()
            
            # Convertir en dictionnaires pour le retour
            formatted_communications = []
            for comm in communications:
                comm_dict = dict(comm._mapping)
                
                # Ajouter le nombre de destinataires (sans les récupérer tous pour optimiser)
                dest_count_query = """
                SELECT COUNT(*) FROM destinataires_communication 
                WHERE communication_id = :comm_id AND tenant_id = :tenant_id
                """
                dest_result = await db.execute(
                    dest_count_query, 
                    {"comm_id": comm_dict["id"], "tenant_id": tenant_id}
                )
                comm_dict["destinataires_count"] = dest_result.scalar_one() or 0
                
                # Ajouter le nombre de pièces jointes (sans les récupérer toutes pour optimiser)
                pieces_count_query = """
                SELECT COUNT(*) FROM pieces_jointes_communication 
                WHERE communication_id = :comm_id AND tenant_id = :tenant_id
                """
                pieces_result = await db.execute(
                    pieces_count_query, 
                    {"comm_id": comm_dict["id"], "tenant_id": tenant_id}
                )
                comm_dict["pieces_jointes_count"] = pieces_result.scalar_one() or 0
                
                formatted_communications.append(comm_dict)
            
            # Mettre en cache les résultats (TTL: 5 minutes)
            await set_cache(cache_key, formatted_communications, tenant_id, ttl=300)
            
            # Journaliser les performances
            elapsed_time = time.time() - start_time
            log_performance_data("get_communications", elapsed_time, {
                "tenant_id": tenant_id,
                "type_communication": str(type_communication) if type_communication else "None",
                "statut": str(statut) if statut else "None",
                "expediteur_id": expediteur_id,
                "user_id": user_id,
                "communications_count": len(formatted_communications),
                "skip": skip,
                "limit": limit
            })
            
            return formatted_communications
            
        except Exception as e:
            # Log détaillé pour le débogage
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors de la récupération des communications pour le tenant {tenant_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("get_communications_error", elapsed_time, {
                "error_type": type(e).__name__,
                "tenant_id": tenant_id,
                "type_communication": str(type_communication) if type_communication else "None",
                "statut": str(statut) if statut else "None",
            })
            
            raise DatabaseError(
                message=f"Erreur lors de la récupération des communications: {str(e)}",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "tenant_id": tenant_id
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "get_communication")
    async def get_communication(
        db: AsyncSession,
        communication_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Récupère une communication spécifique avec ses détails complets.
        
        Méthode optimisée avec:
        - Mise en cache des résultats pendant 15 minutes pour améliorer les performances
        - Jointure optimisée pour récupérer les relations en une seule requête quand possible
        - Récupération efficace des relations (destinataires, pièces jointes, réceptions)
        - Sélection précise des données pour réduire le volume transféré
        - Formatage des données optimisé pour l'API
        - Gestion d'exceptions spécifiques pour un meilleur diagnostic
        
        Args:
            db: Session de base de données asynchrone
            communication_id: ID unique de la communication à récupérer
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            Dict[str, Any]: Détails complets de la communication avec ses relations
            
        Raises:
            NotFoundError: Si la communication demandée n'existe pas
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Générer une clé de cache unique pour cette requête
            cache_key = f"communication_detail:{communication_id}"
            
            # Vérifier si les données sont en cache
            cached_data = await get_cache(cache_key, tenant_id)
            if cached_data:
                # Journaliser l'utilisation du cache
                elapsed_time = time.time() - start_time
                log_performance_data("get_communication_cache_hit", elapsed_time, {
                    "communication_id": communication_id,
                    "tenant_id": tenant_id
                })
                return cached_data
            
            # Récupérer la communication avec une requête SQL optimisée
            communication_query = """
            SELECT id, titre, contenu, date_creation, date_mise_a_jour, type_communication,
                   statut, expediteur_id, tenant_id, metadata, priorite
            FROM communications 
            WHERE id = :comm_id AND tenant_id = :tenant_id
            LIMIT 1
            """
            
            result = await db.execute(
                communication_query, 
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            communication_data = result.fetchone()
            
            if not communication_data:
                elapsed_time = time.time() - start_time
                logger.warning(
                    f"Communication {communication_id} non trouvée (exécution: {elapsed_time:.3f}s)"
                )
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Préparer le résultat détaillé avec les champs de base
            result = dict(communication_data._mapping)
            
            # Récupérer les destinataires avec une requête SQL optimisée
            destinataires_query = """
            SELECT groupe_id, type_destinataire 
            FROM destinataires_communication 
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            """
            destinataires_result = await db.execute(
                destinataires_query, 
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            destinataires = destinataires_result.fetchall()
            result["destinataires"] = [
                {"groupe_id": d.groupe_id, "type_destinataire": d.type_destinataire}
                for d in destinataires
            ]
            
            # Récupérer les pièces jointes avec une requête SQL optimisée
            pieces_query = """
            SELECT piece_jointe_id, nom_fichier, taille 
            FROM pieces_jointes_communication 
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            """
            pieces_result = await db.execute(
                pieces_query, 
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            pieces = pieces_result.fetchall()
            result["pieces_jointes"] = [
                {
                    "id": p.piece_jointe_id,
                    "nom_fichier": p.nom_fichier,
                    "taille": p.taille
                } if hasattr(p, 'nom_fichier') else {"id": p.piece_jointe_id}
                for p in pieces
            ]
            
            # Récupérer les réceptions avec une requête SQL optimisée et enrichie
            receptions_query = """
            SELECT id, destinataire_id, date_reception, est_lu, date_lecture, signature_id 
            FROM receptions_communication 
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            ORDER BY date_reception DESC
            """
            receptions_result = await db.execute(
                receptions_query, 
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            receptions = receptions_result.fetchall()
            result["receptions"] = [
                {
                    "id": r.id,
                    "destinataire_id": r.destinataire_id,
                    "date_reception": r.date_reception,
                    "est_lu": r.est_lu,
                    "date_lecture": r.date_lecture,
                    "est_signe": bool(r.signature_id)
                }
                for r in receptions
            ]
            
            # Récupérer les signatures si elles existent
            if any(r.signature_id for r in receptions if hasattr(r, 'signature_id')):
                signatures_query = """
                SELECT s.id, s.reception_id, s.date_signature, s.commentaire,
                       s.ip_signature, s.appareil, r.destinataire_id
                FROM signatures_communication s
                JOIN receptions_communication r ON s.reception_id = r.id
                WHERE r.communication_id = :comm_id AND s.tenant_id = :tenant_id
                ORDER BY s.date_signature DESC
                """
                signatures_result = await db.execute(
                    signatures_query, 
                    {"comm_id": communication_id, "tenant_id": tenant_id}
                )
                signatures = signatures_result.fetchall()
                result["signatures"] = [
                    {
                        "id": s.id,
                        "reception_id": s.reception_id,
                        "destinataire_id": s.destinataire_id,
                        "date_signature": s.date_signature,
                        "commentaire": s.commentaire,
                        "ip_signature": s.ip_signature,
                        "appareil": s.appareil
                    }
                    for s in signatures
                ]
            else:
                result["signatures"] = []
            
            # Mettre en cache les résultats (TTL: 15 minutes)
            await set_cache(cache_key, result, tenant_id, ttl=900)
            
            # Journaliser les performances
            elapsed_time = time.time() - start_time
            log_performance_data("get_communication", elapsed_time, {
                "communication_id": communication_id,
                "tenant_id": tenant_id,
                "destinataires_count": len(result["destinataires"]) if "destinataires" in result else 0,
                "pieces_jointes_count": len(result["pieces_jointes"]) if "pieces_jointes" in result else 0,
                "receptions_count": len(result["receptions"]) if "receptions" in result else 0,
                "signatures_count": len(result["signatures"]) if "signatures" in result else 0
            })
            
            return result
            
        except NotFoundError as e:
            # Log des erreurs métier attendues
            elapsed_time = time.time() - start_time
            logger.warning(
                f"Communication {communication_id} non trouvée pour la récupération: "
                f"{str(e)} (exécution: {elapsed_time:.3f}s)"
            )
            raise
        except Exception as e:
            # Log détaillé pour le débogage
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors de la récupération de la communication {communication_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("get_communication_error", elapsed_time, {
                "error_type": type(e).__name__,
                "communication_id": communication_id,
                "tenant_id": tenant_id
            })
            
            raise DatabaseError(
                message=f"Erreur lors de la récupération de la communication: {str(e)}",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "communication_id": communication_id,
                    "tenant_id": tenant_id
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "update_communication")
    async def update_communication(
        db: AsyncSession,
        communication_id: int,
        update_data: CommunicationUpdate,
        user_id: int,
        tenant_id: str,
        user_role: str
    ) -> Dict[str, Any]:
        """
        Met à jour une communication existante avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Invalidation précise du cache pour la communication modifiée
        - Exécution automatique des tâches associées (envoi) si nécessaire
        - Optimisation des requêtes SQL avec utilisation directe de l'API SQL
        - Vérification des autorisations avant toute modification
        
        Args:
            db: Session de base de données asynchrone
            communication_id: ID de la communication à mettre à jour
            update_data: Données de mise à jour structurées
            user_id: ID de l'utilisateur qui effectue la mise à jour
            tenant_id: ID du tenant pour l'isolation des données
            user_role: Rôle de l'utilisateur pour les vérifications d'autorisation
            
        Returns:
            Dict[str, Any]: La communication mise à jour avec tous ses détails
            
        Raises:
            NotFoundError: Si la communication demandée n'existe pas
            ForbiddenError: Si l'utilisateur n'a pas les droits suffisants
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Récupérer la communication avec une requête SQL optimisée
            # Sélectionner uniquement les colonnes nécessaires pour la vérification initiale
            query = """
            SELECT id, expediteur_id, statut, tenant_id, type_communication
            FROM communications
            WHERE id = :comm_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                query, 
                {
                    "comm_id": communication_id,
                    "tenant_id": tenant_id
                }
            )
            communication = result.fetchone()
            
            if not communication:
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Vérifier les autorisations avec validation sécurisée
            if (communication.expediteur_id != user_id and 
                user_role not in ["directeur", "admin"]):
                logger.warning(
                    f"Tentative non autorisée de modification de la communication {communication_id} "
                    f"par l'utilisateur {user_id} avec le rôle {user_role}"
                )
                raise ForbiddenError(
                    message="Vous n'avez pas les droits pour modifier cette communication",
                    details={
                        "required_role": "être l'expéditeur ou directeur/admin",
                        "communication_id": communication_id,
                        "user_id": user_id,
                        "user_role": user_role
                    }
                )
            
            # Mettre à jour les champs
            update_dict = update_data.dict(exclude_unset=True)
            
            # Si statut passe à ENVOYE, ajouter la date d'envoi
            current_time = None
            if update_dict.get("statut") == StatutCommunication.ENVOYE:
                current_time = datetime.now()
                update_dict["date_envoi"] = current_time
            
            # Gérer toutes les opérations en une seule transaction
            async with db.begin():
                # Préparer les champs à mettre à jour (excluant les relations)
                update_fields = {}
                for key, value in update_dict.items():
                    if key not in ["destinataires", "pieces_jointes_ids"]:
                        update_fields[key] = value
                
                if update_fields:
                    # Construire la requête de mise à jour dynamiquement
                    set_clauses = [f"{key} = :{key}" for key in update_fields]
                    update_query = f"""
                    UPDATE communications
                    SET {', '.join(set_clauses)}
                    WHERE id = :comm_id AND tenant_id = :tenant_id
                    """
                    
                    # Ajouter les paramètres nécessaires
                    params = {**update_fields, "comm_id": communication_id, "tenant_id": tenant_id}
                    
                    # Exécuter la mise à jour
                    await db.execute(update_query, params)
                
                # Gérer les pièces jointes si modifiées
                if "pieces_jointes_ids" in update_dict:
                    # Approche en batch: supprimer puis ajouter en masse
                    # Supprimer les anciennes associations
                    await db.execute(
                        """DELETE FROM pieces_jointes_communication 
                           WHERE communication_id = :comm_id AND tenant_id = :tenant_id""", 
                        {"comm_id": communication_id, "tenant_id": tenant_id}
                    )
                    
                    # Préparer les insertions en batch si liste non vide
                    if update_dict["pieces_jointes_ids"]:
                        # Préparer les données pour insertion multiple
                        values_list = []
                        for piece_id in update_dict["pieces_jointes_ids"]:
                            values_list.append(f"({communication_id}, {piece_id}, '{tenant_id}')")
                        
                        # Insertion en batch si des valeurs existent
                        if values_list:
                            values_clause = ", ".join(values_list)
                            batch_insert = f"""
                            INSERT INTO pieces_jointes_communication 
                            (communication_id, piece_jointe_id, tenant_id)
                            VALUES {values_clause}
                            """
                            await db.execute(batch_insert)
                
                # Gérer les destinataires si modifiés
                if "destinataires" in update_dict:
                    # Approche en batch: supprimer puis ajouter en masse
                    # Supprimer les anciens destinataires
                    await db.execute(
                        """DELETE FROM destinataires_communication 
                           WHERE communication_id = :comm_id AND tenant_id = :tenant_id""", 
                        {"comm_id": communication_id, "tenant_id": tenant_id}
                    )
                    
                    # Préparer les insertions en batch si liste non vide
                    if update_dict["destinataires"]:
                        # Préparer les données pour insertion multiple
                        values_list = []
                        for dest in update_dict["destinataires"]:
                            values_list.append(
                                f"({communication_id}, {dest['groupe_id']}, '{dest['type_destinataire']}', '{tenant_id}')"
                            )
                        
                        # Insertion en batch si des valeurs existent
                        if values_list:
                            values_clause = ", ".join(values_list)
                            batch_insert = f"""
                            INSERT INTO destinataires_communication 
                            (communication_id, groupe_id, type_destinataire, tenant_id)
                            VALUES {values_clause}
                            """
                            await db.execute(batch_insert)
            
            # Si statut passe à ENVOYE, envoyer les notifications
            # Cette opération est hors de la transaction principale car elle est autonome
            if update_dict.get("statut") == StatutCommunication.ENVOYE:
                try:
                    await CommunicationService.envoyer_communication(
                        db, communication_id, tenant_id
                    )
                except Exception as e:
                    # Log de l'erreur mais sans interrompre le flux principal
                    logger.error(
                        f"Erreur lors de l'envoi automatique de la communication {communication_id}: {str(e)}"
                    )
                    # On n'arrête pas le traitement pour autant, la communication a bien été mise à jour
            
            # Mesurer le temps d'exécution total
            elapsed_time = time.time() - start_time
            
            # Invalider de façon précise et exhaustive les données en cache
            # On utilise des patterns pour cibler précisément les données concernées
            await invalidate_cache_for_tenant(f"communication_detail:{communication_id}", tenant_id)
            await invalidate_cache_for_tenant("communications_list:*", tenant_id)
            
            # Invalidation du cache pour l'expéditeur et les destinataires 
            # (récupérés via une requête optimisée)
            destinataires_query = """
            SELECT DISTINCT groupe_id FROM destinataires_communication
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                destinataires_query,
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            destinataires = [row[0] for row in result.fetchall()]
            
            # Invalider le cache pour chaque utilisateur concerné
            if hasattr(communication, 'expediteur_id') and communication.expediteur_id:
                await invalidate_cache_for_tenant(f"user_communications:{communication.expediteur_id}:*", tenant_id)
            
            for dest_id in destinataires:
                if dest_id:
                    await invalidate_cache_for_tenant(f"user_communications:{dest_id}:*", tenant_id)
            
            # Publier un événement de mise à jour
            event_data = {
                "event_type": "communication.updated",
                "communication_id": communication_id,
                "type_communication": communication.type_communication if hasattr(communication, 'type_communication') else None,
                "tenant_id": tenant_id,
                "user_id": user_id,
                "fields_updated": list(update_dict.keys()),
                "timestamp": datetime.now().isoformat()
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="communication.updated",
                body=event_data
            )
            
            # Journaliser les performances avec des métadonnées complètes
            log_performance_data("communication_update", elapsed_time, {
                "communication_id": communication_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "updated_fields": list(update_dict.keys()),
                "destinataires_count": len(destinataires) if destinataires else 0
            })
            
            # Récupérer la communication complète avec ses détails via une méthode optimisée
            return await CommunicationService.get_communication(
                db, communication_id, tenant_id
            )
            
        except (NotFoundError, ForbiddenError, ValidationError) as e:
            # Log des erreurs métier attendues sans rollback (déjà géré par la transaction)
            elapsed_time = time.time() - start_time
            logger.warning(
                f"Erreur métier lors de la mise à jour de la communication {communication_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)"
            )
            raise
        except IntegrityError as e:
            # Rollback en cas d'erreur d'intégrité et log détaillé
            await db.rollback()
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur d'intégrité lors de la mise à jour de la communication {communication_id}: "
                f"{str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("communication_update_integrity_error", elapsed_time, {
                "error_type": "IntegrityError",
                "communication_id": communication_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "constraint": str(e).split("constraint")[1].strip() if "constraint" in str(e) else "unknown"
            })
            
            raise DatabaseError(
                message="Erreur d'intégrité lors de la mise à jour de la communication",
                details={
                    "error": str(e),
                    "error_type": "IntegrityError",
                    "communication_id": communication_id
                }
            )
        except Exception as e:
            # Rollback et log détaillé pour toute autre erreur
            await db.rollback()
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors de la mise à jour de la communication {communication_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("communication_update_error", elapsed_time, {
                "error_type": type(e).__name__,
                "communication_id": communication_id,
                "user_id": user_id,
                "tenant_id": tenant_id
            })
            
            raise DatabaseError(
                message=f"Erreur lors de la mise à jour de la communication: {str(e)}",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "communication_id": communication_id,
                    "tenant_id": tenant_id,
                    "user_id": user_id
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "delete_communication")
    async def delete_communication(
        db: AsyncSession,
        communication_id: int,
        user_id: int,
        tenant_id: str,
        user_role: str
    ) -> bool:
        """
        Supprime une communication avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Utilisation d'une seule transaction pour garantir l'atomicité
        - Invalidation précise du cache après suppression
        - Gestion fine des erreurs avec rollback automatique
        - Vérifications d'autorisation optimisées
        - Journalisation complète des performances et erreurs
        
        Args:
            db: Session de base de données asynchrone
            communication_id: ID unique de la communication à supprimer
            user_id: ID de l'utilisateur qui effectue la suppression
            tenant_id: ID du tenant pour l'isolation des données
            user_role: Rôle de l'utilisateur pour les vérifications d'autorisation
            
        Returns:
            bool: True si la suppression a réussi
            
        Raises:
            NotFoundError: Si la communication demandée n'existe pas
            ForbiddenError: Si l'utilisateur n'a pas les droits suffisants
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        try:
            # Récupérer la communication
            query = select(Communication).where(
                Communication.id == communication_id,
                Communication.tenant_id == tenant_id
            )
            result = await db.execute(query)
            communication = result.scalar_one_or_none()
            
            if not communication:
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Vérifier les autorisations
            if (communication.expediteur_id != user_id and 
                user_role not in ["directeur", "admin"]):
                raise ForbiddenError(
                    message="Vous n'avez pas les droits pour supprimer cette communication",
                    details={"required_role": "être l'expéditeur ou directeur/admin"}
                )
            
            # Supprimer les associations (pièces jointes, destinataires, réceptions)
            # La suppression en cascade est généralement configurée dans les modèles
            
            # Mesurer le temps d'exécution
            start_time = time.time()
            
            # Supprimer les associations en utilisant des requêtes SQL directes pour de meilleures performances
            async with db.begin():
                # Supprimer les réceptions liées à cette communication
                query = """
                DELETE FROM receptions_communication 
                WHERE communication_id = :comm_id AND tenant_id = :tenant_id
                """
                await db.execute(query, {"comm_id": communication_id, "tenant_id": tenant_id})
                
                # Supprimer les destinataires liés à cette communication
                query = """
                DELETE FROM destinataires_communication 
                WHERE communication_id = :comm_id AND tenant_id = :tenant_id
                """
                await db.execute(query, {"comm_id": communication_id, "tenant_id": tenant_id})
                
                # Supprimer les pièces jointes liées à cette communication
                query = """
                DELETE FROM pieces_jointes_communication 
                WHERE communication_id = :comm_id
                """
                await db.execute(query, {"comm_id": communication_id})
                
                # Supprimer les notifications liées à cette communication
                query = """
                DELETE FROM notifications 
                WHERE communication_id = :comm_id AND tenant_id = :tenant_id
                """
                await db.execute(query, {"comm_id": communication_id, "tenant_id": tenant_id})
                
                # Supprimer la communication elle-même
                query = """
                DELETE FROM communications 
                WHERE id = :comm_id AND tenant_id = :tenant_id
                """
                await db.execute(query, {"comm_id": communication_id, "tenant_id": tenant_id})
            
            # Invalider de façon précise les données en cache
            await invalidate_cache_for_tenant(f"communication_detail:{communication_id}", tenant_id)
            await invalidate_cache_for_tenant("communications_list:*", tenant_id)
            
            # Si c'est une notification, invalider aussi les caches de notification
            if communication.type_communication == TypeCommunication.NOTIFICATION:
                # Invalider les caches des notifications pour tous les destinataires potentiels
                await invalidate_cache_for_tenant("user_notifications:*", tenant_id)
            
            # Publier un événement de suppression
            event_data = {
                "event_type": "communication.deleted",
                "communication_id": communication_id,
                "expediteur_id": communication.expediteur_id,
                "tenant_id": tenant_id
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="communication.deleted",
                body=event_data
            )
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("communication_delete", elapsed_time, {
                "communication_id": communication_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "type_communication": communication.type_communication.value if communication.type_communication else None
            })
            
            return True
            
        except (NotFoundError, ForbiddenError):
            raise
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de la suppression d'une communication: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la suppression de la communication: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("communication", "envoyer_communication")
    async def envoyer_communication(
        db: AsyncSession,
        communication_id: int,
        tenant_id: str
    ) -> bool:
        """
        Envoie une communication aux destinataires avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Validation des données avant traitement
        - Requêtes SQL optimisées pour la récupération des destinataires
        - Création en batch des réceptions pour de meilleures performances
        - Invalidation fine du cache après envoi
        - Publication d'événements asynchrones pour notifier d'autres services
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            communication_id: ID unique de la communication à envoyer
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            bool: True si l'envoi a réussi
            
        Raises:
            NotFoundError: Si la communication demandée n'existe pas
            ValidationError: Si la communication n'a pas de destinataires
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Récupérer la communication avec une requête SQL optimisée
            query = """
            SELECT id, type_communication, expediteur_id, statut, titre
            FROM communications
            WHERE id = :comm_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                query, 
                {
                    "comm_id": communication_id,
                    "tenant_id": tenant_id
                }
            )
            communication = result.fetchone()
            
            if not communication:
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Vérifier qu'il y a des destinataires avec une requête optimisée
            stmt = """
            SELECT COUNT(*) FROM destinataires_communication 
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                stmt, 
                {
                    "comm_id": communication_id,
                    "tenant_id": tenant_id
                }
            )
            count = result.scalar_one()
            
            if count == 0:
                raise ValidationError(
                    message="Impossible d'envoyer une communication sans destinataires",
                    details={"communication_id": communication_id}
                )
            
            # Mettre à jour le statut de la communication en une seule transaction
            async with db.begin():
                # Mettre à jour le statut de la communication avec une requête SQL directe
                update_stmt = """
                UPDATE communications
                SET statut = :statut, date_envoi = :date_envoi
                WHERE id = :comm_id AND tenant_id = :tenant_id
                """
                
                await db.execute(
                    update_stmt, 
                    {
                        "comm_id": communication_id,
                        "tenant_id": tenant_id,
                        "statut": StatutCommunication.ENVOYE.value,
                        "date_envoi": datetime.now()
                    }
                )
            
            # Récupérer les destinataires pour traitement avec une requête optimisée
            stmt = """
            SELECT groupe_id, type_destinataire 
            FROM destinataires_communication 
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            """
            destinataires_result = await db.execute(
                stmt, 
                {
                    "comm_id": communication_id,
                    "tenant_id": tenant_id
                }
            )
            destinataires = destinataires_result.fetchall()
            
            # Créer un tableau pour stocker toutes les insertions à faire
            receptions_a_creer = []
            
            # Pour chaque destinataire, déterminer les utilisateurs concernés
            for dest in destinataires:
                # Cette partie dépend de la logique spécifique de l'application
                # pour déterminer les utilisateurs d'un groupe
                
                if dest.type_destinataire == "UTILISATEUR":
                    # Le groupe_id est directement l'ID de l'utilisateur
                    utilisateur_ids = [dest.groupe_id]
                else:
                    # Requête optimisée pour récupérer les utilisateurs du groupe
                    stmt = """
                    SELECT utilisateur_id FROM utilisateurs_groupes 
                    WHERE groupe_id = :groupe_id AND type_groupe = :type_groupe
                    AND tenant_id = :tenant_id
                    """
                    users_result = await db.execute(
                        stmt, 
                        {
                            "groupe_id": dest.groupe_id,
                            "type_groupe": dest.type_destinataire,
                            "tenant_id": tenant_id
                        }
                    )
                    utilisateur_ids = [r.utilisateur_id for r in users_result.fetchall()]
                
                # Préparer les entrées de réception pour chaque utilisateur
                date_reception = datetime.now()
                for utilisateur_id in utilisateur_ids:
                    receptions_a_creer.append({
                        "communication_id": communication_id,
                        "destinataire_id": utilisateur_id,
                        "est_lu": False,
                        "date_reception": date_reception,
                        "tenant_id": tenant_id
                    })
            
            # Créer toutes les réceptions en une seule transaction pour de meilleures performances
            if receptions_a_creer:
                async with db.begin():
                    # Insérer toutes les réceptions avec une requête SQL directe
                    stmt = """
                    INSERT INTO receptions_communication
                    (communication_id, destinataire_id, est_lu, date_reception, tenant_id)
                    VALUES (:communication_id, :destinataire_id, :est_lu, :date_reception, :tenant_id)
                    """
                    
                    # Exécuter en batch pour optimiser les performances
                    await db.execute(stmt, receptions_a_creer)
            
            # Si c'est une notification, créer les notifications
            if communication.type_communication == TypeCommunication.NOTIFICATION:
                async with db.begin():
                    # Créer une notification avec une requête SQL directe
                    notification_stmt = """
                    INSERT INTO notifications
                    (communication_id, type_notification, est_automatique, tenant_id)
                    VALUES (:comm_id, :type_notif, :est_auto, :tenant_id)
                    RETURNING id
                    """
                    
                    result = await db.execute(
                        notification_stmt, 
                        {
                            "comm_id": communication_id,
                            "type_notif": TypeNotification.GENERALE.value,
                            "est_auto": True,
                            "tenant_id": tenant_id
                        }
                    )
                    notification_id = result.scalar_one()
                
                # Envoyer la notification
                await NotificationService.envoyer_notification(
                    db, notification_id, tenant_id
                )
            
            # Invalider de façon précise les données en cache
            await invalidate_cache_for_tenant(f"communication_detail:{communication_id}", tenant_id)
            await invalidate_cache_for_tenant("communications_list:*", tenant_id)
            
            # Invalider les caches des utilisateurs concernés
            for reception in receptions_a_creer:
                await invalidate_cache_for_tenant(f"user_communications:{reception['destinataire_id']}:*", tenant_id)
                if communication.type_communication == TypeCommunication.NOTIFICATION:
                    await invalidate_cache_for_tenant(f"user_notifications:{reception['destinataire_id']}:*", tenant_id)
            
            # Publier un événement d'envoi
            event_data = {
                "event_type": "communication.sent",
                "communication_id": communication_id,
                "expediteur_id": communication.expediteur_id,
                "titre": communication.titre,
                "type_communication": communication.type_communication,
                "tenant_id": tenant_id,
                "destinataires_count": len(receptions_a_creer)
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="communication.sent",
                body=event_data
            )
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("communication_envoi", elapsed_time, {
                "communication_id": communication_id,
                "destinataires_count": len(receptions_a_creer),
                "tenant_id": tenant_id,
                "type_communication": communication.type_communication
            })
            
            return True
            
        except (NotFoundError, ValidationError) as e:
            # Log des erreurs métier attendues mais pas de rollback nécessaire
            elapsed_time = time.time() - start_time
            logger.warning(
                f"Erreur métier lors de l'envoi de la communication {communication_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)"
            )
            raise
        except Exception as e:
            # Rollback en cas d'erreur inattendue
            await db.rollback()
            
            # Log détaillé pour le débogage
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors de l'envoi de la communication {communication_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("communication_envoi_error", elapsed_time, {
                "communication_id": communication_id,
                "tenant_id": tenant_id,
                "error_type": type(e).__name__
            })
            
            # Lever une exception métier avec contexte
            raise DatabaseError(
                message=f"Erreur lors de l'envoi de la communication: {str(e)}",
                details={
                    "error": str(e),
                    "communication_id": communication_id,
                    "tenant_id": tenant_id,
                    "error_type": type(e).__name__
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "upload_piece_jointe")
    async def upload_piece_jointe(
        db: AsyncSession,
        fichier: UploadFile,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Télécharge une pièce jointe pour les communications avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Mesure précise du temps d'exécution pour le monitoring des performances
        - Validation des données avant traitement avec contrôles de sécurité
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Invalidation fine du cache après création
        - Publication d'événements asynchrones pour notifier d'autres services
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            fichier: Fichier à télécharger (UploadFile de FastAPI)
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            Dict[str, Any]: Détails de la pièce jointe créée (sans le contenu binaire)
            
        Raises:
            ValidationError: Si le fichier est invalide ou vide
            SecurityError: Si le type de fichier n'est pas autorisé
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Lire le contenu du fichier
            contenu = await fichier.read()
            
            # Validation des données
            if not contenu:
                raise ValidationError(
                    message="Le fichier est vide",
                    details={"fichier": fichier.filename}
                )
            
            # Vérifier la taille du fichier
            if len(contenu) > 10 * 1024 * 1024:  # 10 MB
                raise ValidationError(
                    message="Le fichier est trop volumineux",
                    details={"fichier": fichier.filename, "taille": len(contenu), "taille_max": 10 * 1024 * 1024}
                )
            
            # Vérifier les types de fichiers autorisés
            types_autorises = [
                "application/pdf", "image/jpeg", "image/png", "image/gif",
                "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "application/vnd.ms-powerpoint", "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                "text/plain", "application/zip"
            ]
            
            if fichier.content_type not in types_autorises:
                raise SecurityError(
                    message="Type de fichier non autorisé",
                    details={"fichier": fichier.filename, "type": fichier.content_type, "types_autorises": types_autorises}
                )
            
            # Générer un identifiant unique pour le fichier
            fichier_uuid = str(uuid.uuid4())
            
            # Créer l'entrée de pièce jointe avec une transaction
            async with db.begin():
                # Dans un environnement de prod, on stockerait le fichier dans un service de stockage d'objets
                # (S3, Azure Blob Storage, etc.) et on ne conserverait que la référence en base de données
                piece_jointe = PieceJointe(
                    uuid=fichier_uuid,
                    nom_fichier=fichier.filename,
                    type_mime=fichier.content_type,
                    taille=len(contenu),
                    contenu=contenu,
                    tenant_id=tenant_id,
                    date_creation=datetime.now()
                )
                
                db.add(piece_jointe)
                await db.flush()
                piece_jointe_id = piece_jointe.id
            
            # Récupérer l'entrée fraîchement créée
            query = select(PieceJointe).where(PieceJointe.id == piece_jointe_id)
            result = await db.execute(query)
            piece_jointe = result.scalar_one()
            
            # Publier un événement d'upload
            event_data = {
                "event_type": "piece_jointe.created",
                "piece_jointe_id": piece_jointe_id,
                "nom_fichier": fichier.filename,
                "type_mime": fichier.content_type,
                "taille": len(contenu),
                "uuid": fichier_uuid,
                "tenant_id": tenant_id
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="piece_jointe.created",
                body=event_data
            )
            
            # Ne pas retourner le contenu binaire dans la réponse
            response_data = piece_jointe.__dict__.copy()
            response_data.pop("contenu", None)
            response_data.pop("_sa_instance_state", None)
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("piece_jointe_upload", elapsed_time, {
                "piece_jointe_id": piece_jointe_id,
                "taille": len(contenu),
                "type_mime": fichier.content_type,
                "tenant_id": tenant_id
            })
            
            return response_data
            
        except (ValidationError, SecurityError) as e:
            # Log des erreurs métier attendues mais pas de rollback nécessaire
            elapsed_time = time.time() - start_time
            logger.warning(
                f"Erreur métier lors du téléchargement d'une pièce jointe: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)"
            )
            
            # Métriques de performances pour les erreurs de validation
            log_performance_data("piece_jointe_upload_validation_error", elapsed_time, {
                "error_type": type(e).__name__,
                "fichier_name": fichier.filename,
                "fichier_type": fichier.content_type,
                "tenant_id": tenant_id
            })
            
            raise
        except Exception as e:
            # Rollback en cas d'erreur inattendue
            await db.rollback()
            
            # Log détaillé pour le débogage
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors du téléchargement d'une pièce jointe: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("piece_jointe_upload_error", elapsed_time, {
                "error_type": type(e).__name__,
                "tenant_id": tenant_id,
                "fichier_name": fichier.filename if hasattr(fichier, 'filename') else 'unknown'
            })
            
            # Lever une exception métier avec contexte
            raise DatabaseError(
                message=f"Erreur lors du téléchargement de la pièce jointe: {str(e)}",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "fichier": fichier.filename if hasattr(fichier, 'filename') else 'unknown',
                    "tenant_id": tenant_id
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "signer_communication")
    async def signer_communication(
        db: AsyncSession,
        signature: SignatureCommunicationCreate,
        user_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Signe une communication par un utilisateur avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Mesure précise du temps d'exécution pour le monitoring des performances
        - Validation des données et contrôle des droits d'accès avant traitement
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Invalidation fine du cache après signature
        - Publication d'événements asynchrones pour notifier d'autres services
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            signature: Modèle contenant les données de signature (données, commentaire, IP, appareil)
            user_id: ID de l'utilisateur qui effectue la signature
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            Dict[str, Any]: Détails complets de la signature créée
            
        Raises:
            NotFoundError: Si la réception demandée n'existe pas
            ForbiddenError: Si l'utilisateur n'a pas les droits pour signer cette communication
            ValidationError: Si la signature est invalide ou déjà existante
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Vérifier que la réception existe avec une requête SQL optimisée
            reception_query = """
            SELECT id, communication_id, destinataire_id, est_lu, tenant_id
            FROM receptions_communication
            WHERE id = :reception_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                reception_query, 
                {
                    "reception_id": signature.reception_id,
                    "tenant_id": tenant_id
                }
            )
            reception = result.fetchone()
            
            if not reception:
                raise NotFoundError(
                    resource_type="ReceptionCommunication",
                    resource_id=signature.reception_id
                )
            
            # Vérifier que la réception concerne le bon utilisateur
            if reception.destinataire_id != user_id:
                raise ForbiddenError(
                    message="Vous n'êtes pas autorisé à signer cette communication",
                    details={
                        "required_user": reception.destinataire_id,
                        "current_user": user_id
                    }
                )
            
            # Vérifier que la communication nécessite une signature avec une requête optimisée
            comm_query = """
            SELECT id, signature_requise, expediteur_id, type_communication, titre
            FROM communications
            WHERE id = :comm_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                comm_query, 
                {
                    "comm_id": reception.communication_id,
                    "tenant_id": tenant_id
                }
            )
            communication = result.fetchone()
            
            if not communication or not communication.signature_requise:
                raise ValidationError(
                    message="Cette communication ne nécessite pas de signature",
                    details={"communication_id": reception.communication_id}
                )
            
            # Vérifier si une signature existe déjà avec une requête optimisée
            signature_query = """
            SELECT COUNT(*) 
            FROM signatures_communication
            WHERE reception_id = :reception_id AND tenant_id = :tenant_id
            """
            result = await db.execute(
                signature_query, 
                {
                    "reception_id": signature.reception_id,
                    "tenant_id": tenant_id
                }
            )
            signature_count = result.scalar_one()
            
            if signature_count > 0:
                raise ValidationError(
                    message="Cette communication a déjà été signée",
                    details={"reception_id": signature.reception_id}
                )
            
            # Gérer toutes les opérations en une seule transaction
            async with db.begin():
                # Créer la signature avec une requête SQL directe
                current_time = datetime.now()
                
                signature_insert = """
                INSERT INTO signatures_communication
                (reception_id, donnees_signature, commentaire, ip_signature, 
                appareil_signature, date_signature, tenant_id)
                VALUES (:reception_id, :donnees, :commentaire, :ip, :appareil, :date, :tenant_id)
                RETURNING id
                """
                
                result = await db.execute(
                    signature_insert, 
                    {
                        "reception_id": signature.reception_id,
                        "donnees": signature.donnees_signature,
                        "commentaire": signature.commentaire,
                        "ip": signature.ip_signature,
                        "appareil": signature.appareil_signature,
                        "date": current_time,
                        "tenant_id": tenant_id
                    }
                )
                signature_id = result.scalar_one()
                
                # Mettre à jour la réception avec une requête SQL directe
                reception_update = """
                UPDATE receptions_communication
                SET est_lu = TRUE, date_lecture = :date_lecture
                WHERE id = :reception_id AND tenant_id = :tenant_id
                """
                
                await db.execute(
                    reception_update, 
                    {
                        "reception_id": signature.reception_id,
                        "date_lecture": current_time,
                        "tenant_id": tenant_id
                    }
                )
            
            # Récupérer les détails complets de la signature
            signature_details_query = """
            SELECT id, reception_id, donnees_signature, commentaire, 
                   ip_signature, appareil_signature, date_signature, tenant_id
            FROM signatures_communication
            WHERE id = :signature_id
            """
            
            result = await db.execute(
                signature_details_query, 
                {"signature_id": signature_id}
            )
            db_signature = result.fetchone()
            
            # Publier un événement de signature de façon standardisée
            event_data = {
                "event_type": "communication.signee",
                "communication_id": communication.id,
                "reception_id": reception.id,
                "signature_id": db_signature.id,
                "destinataire_id": reception.destinataire_id,
                "expediteur_id": communication.expediteur_id,
                "type_communication": communication.type_communication,
                "titre": communication.titre,
                "date_signature": db_signature.date_signature.isoformat() if hasattr(db_signature, 'date_signature') else current_time.isoformat(),
                "tenant_id": tenant_id
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="communication.signee",
                body=event_data
            )
            
            # Invalider de façon précise les données en cache
            await invalidate_cache_for_tenant(f"communication_detail:{communication.id}", tenant_id)
            await invalidate_cache_for_tenant(f"user_communications:{reception.destinataire_id}:*", tenant_id)
            await invalidate_cache_for_tenant(f"user_communications:{communication.expediteur_id}:*", tenant_id)
            await invalidate_cache_for_tenant("communications_list:*", tenant_id)
            
            # Créer la réponse en filtrant les données sensibles
            signature_data = dict(db_signature) if isinstance(db_signature, dict) else db_signature.__dict__.copy()
            if not isinstance(signature_data, dict):
                signature_data = {}
            
            if "_sa_instance_state" in signature_data:
                signature_data.pop("_sa_instance_state", None)
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("communication_signature", elapsed_time, {
                "communication_id": communication.id,
                "signature_id": db_signature.id if hasattr(db_signature, 'id') else signature_id,
                "destinataire_id": reception.destinataire_id,
                "tenant_id": tenant_id
            })
            
            return signature_data
            
        except (NotFoundError, ForbiddenError, ValidationError) as e:
            # Log des erreurs métier attendues mais pas de rollback nécessaire
            elapsed_time = time.time() - start_time
            logger.warning(
                f"Erreur métier lors de la signature de la communication {signature.reception_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)"
            )
            raise
        except Exception as e:
            # Rollback en cas d'erreur inattendue
            await db.rollback()
            
            # Log détaillé pour le débogage
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors de la signature de la communication {signature.reception_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("communication_signature_error", elapsed_time, {
                "error_type": type(e).__name__,
                "reception_id": signature.reception_id,
                "tenant_id": tenant_id
            })
            
            # Lever une exception métier avec contexte
            raise DatabaseError(
                message=f"Erreur lors de la signature de la communication: {str(e)}",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "reception_id": signature.reception_id,
                    "tenant_id": tenant_id
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "get_receptions")
    async def get_receptions(
        db: AsyncSession,
        communication_id: int,
        tenant_id: str,
        est_lu: Optional[bool] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Récupère la liste des réceptions pour une communication avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Mesure précise du temps d'exécution pour le monitoring des performances
        - Vérification optimisée de l'existence de la communication avec requête SQL directe
        - Sélection sélective des colonnes nécessaires pour réduire le volume de données
        - Filtrage dynamique sur le statut de lecture
        - Mise en cache des résultats fréquemment demandés
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            communication_id: ID unique de la communication dont on récupère les réceptions
            tenant_id: ID du tenant pour l'isolation des données
            est_lu: Filtre optionnel sur le statut de lecture (True/False) ou None pour tout récupérer
            skip: Nombre d'éléments à sauter pour la pagination
            limit: Nombre maximum d'éléments à retourner (défaut: 100)
            
        Returns:
            List[Dict[str, Any]]: Liste des réceptions formattées avec leurs attributs
            
        Raises:
            NotFoundError: Si la communication demandée n'existe pas
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Générer une clé de cache unique pour cette requête
            cache_key = f"communication_receptions:{communication_id}:{est_lu}:{skip}:{limit}"
            
            # Vérifier si les données sont en cache
            cached_data = await get_cache(cache_key, tenant_id)
            if cached_data:
                # Journaliser l'utilisation du cache
                elapsed_time = time.time() - start_time
                log_performance_data("get_receptions_cache_hit", elapsed_time, {
                    "communication_id": communication_id,
                    "tenant_id": tenant_id,
                    "est_lu": est_lu,
                    "skip": skip,
                    "limit": limit
                })
                return cached_data
            
            # Vérifier que la communication existe avec une requête SQL optimisée
            verify_query = """
            SELECT 1 FROM communications 
            WHERE id = :comm_id AND tenant_id = :tenant_id
            LIMIT 1
            """
            
            result = await db.execute(
                verify_query, 
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            exists = result.scalar_one_or_none()
            
            if not exists:
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Construire la requête SQL optimisée pour récupérer les réceptions
            # Sélection sélective des colonnes nécessaires uniquement
            reception_query = """
            SELECT id, communication_id, destinataire_id, date_reception, est_lu, date_lecture, tenant_id
            FROM receptions_communication
            WHERE communication_id = :comm_id AND tenant_id = :tenant_id
            """
            
            # Ajouter le filtre de lecture si spécifié
            params = {"comm_id": communication_id, "tenant_id": tenant_id}
            if est_lu is not None:
                reception_query += " AND est_lu = :est_lu"
                params["est_lu"] = est_lu
            
            # Ajouter le tri et la pagination
            reception_query += """
            ORDER BY date_reception DESC
            LIMIT :limit OFFSET :skip
            """
            params["limit"] = limit
            params["skip"] = skip
            
            # Exécuter la requête optimisée
            result = await db.execute(reception_query, params)
            receptions = result.fetchall()
            
            # Convertir en format de retour
            formatted_receptions = [{
                "id": r.id,
                "communication_id": r.communication_id,
                "destinataire_id": r.destinataire_id,
                "date_reception": r.date_reception,
                "est_lu": r.est_lu,
                "date_lecture": r.date_lecture,
                "tenant_id": r.tenant_id
            } for r in receptions]
            
            # Mettre en cache les résultats (TTL: 5 minutes)
            await set_cache(cache_key, formatted_receptions, tenant_id, ttl=300)
            
            # Journaliser les performances
            elapsed_time = time.time() - start_time
            log_performance_data("get_receptions", elapsed_time, {
                "communication_id": communication_id,
                "tenant_id": tenant_id,
                "est_lu": est_lu,
                "reception_count": len(formatted_receptions),
                "skip": skip,
                "limit": limit
            })
            
            return formatted_receptions
            
        except NotFoundError as e:
            # Log des erreurs métier attendues
            elapsed_time = time.time() - start_time
            logger.warning(
                f"Communication {communication_id} non trouvée pour la récupération des réceptions: "
                f"{str(e)} (exécution: {elapsed_time:.3f}s)"
            )
            raise
        except Exception as e:
            # Log détaillé pour le débogage
            elapsed_time = time.time() - start_time
            logger.error(
                f"Erreur critique lors de la récupération des réceptions pour la communication {communication_id}: "
                f"{type(e).__name__} - {str(e)} (exécution: {elapsed_time:.3f}s)",
                exc_info=True
            )
            
            # Métriques de performances pour les erreurs
            log_performance_data("get_receptions_error", elapsed_time, {
                "error_type": type(e).__name__,
                "communication_id": communication_id,
                "tenant_id": tenant_id
            })
            
            raise DatabaseError(
                message=f"Erreur lors de la récupération des réceptions: {str(e)}",
                details={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "communication_id": communication_id,
                    "tenant_id": tenant_id
                }
            )
    
    @staticmethod
    @measure_execution_time("communication", "get_communication")
    async def get_communication(
        db: AsyncSession,
        communication_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Fonction pour récupérer une communication spécifique.
        
        Args:
            db: Session de base de données asynchrone
            communication_id: ID unique de la communication à récupérer
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            Dict[str, Any]: Communication formattée avec ses attributs
            
        Raises:
            NotFoundError: Si la communication demandée n'existe pas
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        try:
            # Récupérer la communication
            query = select(Communication).where(
                Communication.id == communication_id,
                Communication.tenant_id == tenant_id
            )
            result = await db.execute(query)
            communication = result.scalar_one_or_none()
            
            if not communication:
                logger.error(f"Communication {communication_id} non trouvée")
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Convertir en format de retour
            formatted_communication = {
                "id": communication.id,
                "titre": communication.titre,
                "contenu": communication.contenu,
                "date_creation": communication.date_creation,
                "date_mise_a_jour": communication.date_mise_a_jour,
                "tenant_id": communication.tenant_id
            }
            
            return formatted_communication
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Erreur lors de la récupération de la communication: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la récupération de la communication: {str(e)}",
                details={"error": str(e)}
            )

    @staticmethod
    async def envoyer_communication(
        db: AsyncSession,
        communication_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Fonction pour envoyer une communication aux destinataires.
        Appelée en tâche de fond après la création ou la mise à jour d'une communication.
        
        Args:
            db: Session de base de données
            communication_id: ID de la communication
            tenant_id: ID du tenant
            
        Returns:
            Dict avec statut du succès et message
            
        Raises:
            NotFoundError: Si la communication n'existe pas
            DatabaseError: Si une erreur de base de données survient
        """
        try:
            # Récupérer la communication
            query = select(Communication).where(
                Communication.id == communication_id,
                Communication.tenant_id == tenant_id
            )
            result = await db.execute(query)
            communication = result.scalar_one_or_none()
            
            if not communication:
                logger.error(f"Communication {communication_id} non trouvée pour l'envoi")
                raise NotFoundError(
                    resource_type="Communication",
                    resource_id=communication_id
                )
            
            # Récupérer les destinataires (groupes et types)
            query = text(
                "SELECT groupe_id, type_destinataire FROM destinataires_communication "
                "WHERE communication_id = :comm_id AND tenant_id = :tenant_id"
            )
            result = await db.execute(
                query, 
                {"comm_id": communication_id, "tenant_id": tenant_id}
            )
            destinataires_groupes = result.fetchall()
            
            if not destinataires_groupes:
                logger.error(f"Aucun destinataire trouvé pour la communication {communication_id}")
                raise ValidationError(
                    message="Aucun destinataire trouvé",
                    details={"communication_id": communication_id}
                )
            
            # Pour chaque groupe de destinataires, trouver les utilisateurs
            utilisateurs_notifies = []
            for dest_groupe in destinataires_groupes:
                # Cette requête est simulée - dans un environnement réel, 
                # elle serait remplacée par un appel à l'API du service utilisateurs
                # ou une requête à une table de liaison
                
                # Simuler l'obtention des utilisateurs du groupe
                if dest_groupe.type_destinataire == "eleve":
                    # Obtenir les élèves du groupe (classe, niveau, etc.)
                    task_result = await publish_task(
                        queue="ecole.utilisateurs.taches",
                        task_name="obtenir_utilisateurs_groupe",
                        args=[dest_groupe.groupe_id, "eleve", tenant_id]
                    )
                    
                    # Simuler le résultat
                    utilisateurs_groupe = [
                        {"id": 1001, "nom": "Élève 1", "email": "eleve1@ecole.com"},
                        {"id": 1002, "nom": "Élève 2", "email": "eleve2@ecole.com"}
                    ]
                elif dest_groupe.type_destinataire == "parent":
                    # Obtenir les parents des élèves du groupe
                    task_result = await publish_task(
                        queue="ecole.utilisateurs.taches",
                        task_name="obtenir_parents_groupe",
                        args=[dest_groupe.groupe_id, tenant_id]
                    )
                    
                    # Simuler le résultat
                    utilisateurs_groupe = [
                        {"id": 2001, "nom": "Parent 1", "email": "parent1@mail.com"},
                        {"id": 2002, "nom": "Parent 2", "email": "parent2@mail.com"}
                    ]
                else:
                    # Enseignants, personnel administratif, etc.
                    task_result = await publish_task(
                        queue="ecole.utilisateurs.taches",
                        task_name="obtenir_utilisateurs_groupe",
                        args=[dest_groupe.groupe_id, dest_groupe.type_destinataire, tenant_id]
                    )
                    
                    # Simuler le résultat
                    utilisateurs_groupe = [
                        {"id": 3001, "nom": "Enseignant 1", "email": "prof1@ecole.com"},
                        {"id": 3002, "nom": "Enseignant 2", "email": "prof2@ecole.com"}
                    ]
                
                # Ajouter les utilisateurs au groupe des destinataires notifiés
                utilisateurs_notifies.extend(utilisateurs_groupe)
            
            # Éliminer les doublons
            utilisateurs_uniques = {}
            for user in utilisateurs_notifies:
                if user["id"] not in utilisateurs_uniques:
                    utilisateurs_uniques[user["id"]] = user
            
            utilisateurs_notifies = list(utilisateurs_uniques.values())
            
            # Créer des enregistrements de réception pour chaque destinataire
            receptions = []
            for user in utilisateurs_notifies:
                # Vérifier si une réception existe déjà pour cet utilisateur et cette communication
                query = select(ReceptionCommunication).where(
                    ReceptionCommunication.communication_id == communication_id,
                    ReceptionCommunication.destinataire_id == user["id"],
                    ReceptionCommunication.tenant_id == tenant_id
                )
                result = await db.execute(query)
                reception_existante = result.scalar_one_or_none()
                
                if not reception_existante:
                    # Créer une nouvelle réception
                    reception = ReceptionCommunication(
                        communication_id=communication_id,
                        destinataire_id=user["id"],
                        date_reception=datetime.now(),
                        est_lu=False,
                        tenant_id=tenant_id
                    )
                    db.add(reception)
                    receptions.append(reception)
            
            await db.commit()
            
            # Pour chaque réception créée, envoyer une notification
            for reception in receptions:
                # Publier un événement pour la notification
                await publish_message(
                    exchange="ecole.communications",
                    routing_key=f"{tenant_id}.communication.recue",
                    message={
                        "communication_id": communication_id,
                        "reception_id": reception.id,
                        "destinataire_id": reception.destinataire_id,
                        "date_reception": reception.date_reception.isoformat(),
                        "tenant_id": tenant_id
                    }
                )
            
            # Invalider le cache
            await invalidate_cache_for_tenant(
                f"communication_detail:{communication_id}", tenant_id
            )
            
            return {
                "success": True,
                "message": f"Communication envoyée à {len(receptions)} destinataires"
            }
            
        except NotFoundError:
            raise
        except ValidationError:
            raise
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de l'envoi de la communication: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de l'envoi de la communication: {str(e)}",
                details={"error": str(e)}
            )
