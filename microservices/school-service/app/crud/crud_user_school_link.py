"""CRUD operations for the UserSchoolLink model."""

from typing import Any, Dict, List, Optional, Union

from sqlalchemy.orm import Session

from app.models.ecole import UserSchoolLink
from app.schemas.user_school_link import (
    UserSchoolLinkCreate,
    UserSchoolLinkUpdate,
)


class CRUDUserSchoolLink:
    """CRUD operations for links between users and schools."""

    def get_by_user_and_school(
        self, db: Session, *, user_uuid: str, ecole_id: int
    ) -> Optional[UserSchoolLink]:
        """Retrieve a specific link between a user and a school."""
        return (
            db.query(UserSchoolLink)
            .filter(
                UserSchoolLink.user_uuid == user_uuid,
                UserSchoolLink.ecole_id == ecole_id,
            )
            .first()
        )

    def get_multi_by_school(
        self, db: Session, *, ecole_id: int, skip: int = 0, limit: int = 100
    ) -> List[UserSchoolLink]:
        """Retrieve all links for a given school with pagination."""
        return (
            db.query(UserSchoolLink)
            .filter(UserSchoolLink.ecole_id == ecole_id)
            .offset(skip)
            .limit(limit)
            .all()
        )

    def create(self, db: Session, *, obj_in: UserSchoolLinkCreate) -> UserSchoolLink:
        """Create a new link between a user and a school."""
        db_obj = UserSchoolLink(
            user_uuid=str(obj_in.user_uuid),
            ecole_id=obj_in.ecole_id,
            role=obj_in.role,
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(
        self,
        db: Session,
        *,
        db_obj: UserSchoolLink,
        obj_in: Union[UserSchoolLinkUpdate, Dict[str, Any]],
    ) -> UserSchoolLink:
        """Update a user-school link, e.g., to change a user's role."""
        if isinstance(obj_in, dict):
            update_data = obj_in
        else:
            update_data = obj_in.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(db_obj, field, value)

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, *, id: int) -> Optional[UserSchoolLink]:
        """Remove a user-school link by its ID."""
        db_obj = db.query(UserSchoolLink).get(id)
        if db_obj:
            db.delete(db_obj)
            db.commit()
        return db_obj


user_school_link = CRUDUserSchoolLink()
