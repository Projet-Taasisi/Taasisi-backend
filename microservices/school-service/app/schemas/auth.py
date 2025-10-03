import uuid
from typing import List, Optional

from pydantic import BaseModel, Field


class TokenPayload(BaseModel):
    """
    Schéma Pydantic représentant les données de l'utilisateur (payload)
    extraites du token JWT.
    """

    user_uuid: uuid.UUID = Field(alias="sub")
    roles: List[str] = []
    # Note: A user can be linked to multiple schools.
    # This might need to evolve to `ecole_ids: List[int] = []`
    ecole_id: Optional[int] = None
    email: Optional[str] = None
    phone_number: Optional[str] = None

    class Config:
        from_attributes = True
        populate_by_name = True
