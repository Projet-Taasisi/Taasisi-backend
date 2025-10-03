"""Modèle de base pour les entités SQLAlchemy.

Ce module définit une classe de base pour tous les modèles de l'application,
implémentant des fonctionnalités communes comme l'horodatage automatique,
le suivi des modifications, et la conversion en dictionnaire.
"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Column, DateTime, Integer, func
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import Session, declarative_base

Base = declarative_base()


class BaseModel(Base):
    """Classe de base pour tous les modèles SQLAlchemy.
    
    Fonctionnalités:
    - ID automatique
    - Horodatage de création/modification
    - Conversion en dictionnaire
    - Journalisation des modifications
    
    Tous les modèles doivent hériter de cette classe.
    """

    __abstract__ = True

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    date_creation = Column(DateTime, default=datetime.now, nullable=False)
    date_modification = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)

    @declared_attr
    def __tablename__(cls) -> str:
        """Génère automatiquement le nom de la table en minuscules."""
        return cls.__name__.lower()

    def to_dict(self) -> Dict[str, Any]:
        """Convertit l'instance en dictionnaire."""
        result = {}
        for column in self.__table__.columns:
            value = getattr(self, column.name)
            if isinstance(value, datetime):
                value = value.isoformat()
            result[column.name] = value
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BaseModel":
        """Crée une instance à partir d'un dictionnaire."""
        return cls(**data)

    def update_from_dict(self, data: Dict[str, Any]) -> None:
        """Met à jour l'instance à partir d'un dictionnaire."""
        for key, value in data.items():
            if hasattr(self, key):
                setattr(self, key, value)

    @classmethod
    def get_by_id(cls, db: Session, id: int) -> Optional["BaseModel"]:
        """Récupère une instance par son ID."""
        return db.query(cls).filter(cls.id == id).first()

    @classmethod
    def get_all(cls, db: Session, skip: int = 0, limit: int = 100) -> List["BaseModel"]:
        """Récupère toutes les instances avec pagination."""
        return db.query(cls).offset(skip).limit(limit).all()

    @classmethod
    def create(cls, db: Session, data: Dict[str, Any]) -> "BaseModel":
        """Crée une nouvelle instance."""
        instance = cls.from_dict(data)
        db.add(instance)
        db.commit()
        db.refresh(instance)
        return instance

    def update(self, db: Session, data: Dict[str, Any]) -> "BaseModel":
        """Met à jour une instance existante."""
        self.update_from_dict(data)
        db.commit()
        db.refresh(self)
        return self

    def delete(self, db: Session) -> None:
        """Supprime l'instance."""
        db.delete(self)
        db.commit()

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        return f"<{self.__class__.__name__}(id={self.id})>"
