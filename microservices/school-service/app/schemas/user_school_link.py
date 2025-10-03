"""Pydantic schemas for the User-School association."""

import uuid

from pydantic import BaseModel

from app.schemas.role import RoleEnum


# Shared properties


class UserSchoolLinkBase(BaseModel):
    user_uuid: uuid.UUID
    ecole_id: int
    role: RoleEnum


# Properties to receive on item creation


class UserSchoolLinkCreate(UserSchoolLinkBase):
    pass


# Properties to receive on item update


class UserSchoolLinkUpdate(BaseModel):
    role: RoleEnum


# Properties stored in DB


class UserSchoolLinkInDB(UserSchoolLinkBase):
    id: int

    class Config:
        from_attributes = True


# Properties to return to client


class UserSchoolLink(UserSchoolLinkInDB):
    pass
