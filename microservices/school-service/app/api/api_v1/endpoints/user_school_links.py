"""API endpoints for managing user-school links."""

import uuid
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import user_school_link as crud_user_school_link
from app.crud import ecole as crud_ecole
from app.schemas import user_school_link as schemas_user_school_link
from app.db.database import get_async_db
from fastapi_cache import FastAPICache
from fastapi_cache.decorator import cache

router = APIRouter()


@router.post(
    "/",  # Path is relative to the router's prefix
    response_model=schemas_user_school_link.UserSchoolLink,
    status_code=status.HTTP_201_CREATED,
    summary="Link a user to a school",
)
async def link_user_to_school(
    *,
    ecole_id: int,  # Injected from path prefix
    db: AsyncSession = Depends(get_async_db),
    link_in: schemas_user_school_link.UserSchoolLinkCreate,
) -> Any:
    """Create a new link between a user and a school with a specific role."""
    school = await crud_ecole.get(db, id=ecole_id)
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The school with this ID does not exist.",
        )

    # Ensure link_in.ecole_id matches the path ecole_id
    if link_in.ecole_id != ecole_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "The ecole_id in the path does not match the ecole_id in "
                "the request body."
            ),
        )

    existing_link = await crud_user_school_link.get_by_user_and_school(
        db, user_uuid=str(link_in.user_uuid), ecole_id=ecole_id
    )
    if existing_link:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This user is already linked to this school.",
        )

    # TODO: Verify user exists by calling auth-service

    link = await crud_user_school_link.create(db, obj_in=link_in)
    await FastAPICache.clear(namespace=f"users_in_school:{ecole_id}")
    await FastAPICache.clear(namespace=f"user_school_link:{ecole_id}", key=f"{link_in.user_uuid}")
    return link


@cache(namespace="users_in_school:{ecole_id}", expire=3600)
@router.get(
    "/",  # Path is relative to the router's prefix
    response_model=List[schemas_user_school_link.UserSchoolLink],
    summary="List users in a school",
)
async def list_users_in_school(
    ecole_id: int,  # Injected from path prefix
    db: AsyncSession = Depends(get_async_db),
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """Retrieve a list of users associated with a specific school."""
    school = await crud_ecole.get(db, id=ecole_id)
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The school with this ID does not exist.",
        )

    links = await crud_user_school_link.get_multi_by_school(
        db, ecole_id=ecole_id, skip=skip, limit=limit
    )
    return links


@router.get(
    "/{user_uuid}",
    response_model=schemas_user_school_link.UserSchoolLink,
    summary="Get a specific user's link to a school",
)
@cache(namespace="user_school_link:{ecole_id}", key_builder=lambda *args, **kwargs: f"{kwargs['user_uuid']}")
async def get_user_link(
    *,
    ecole_id: int,
    user_uuid: uuid.UUID,
    db: AsyncSession = Depends(get_async_db),
) -> Any:
    """Retrieve a specific link between a user and a school."""
    link = await crud_user_school_link.get_by_user_and_school(
        db, user_uuid=str(user_uuid), ecole_id=ecole_id
    )
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The user is not linked to this school.",
        )
    return link


@router.put(
    "/{user_uuid}",  # Path is relative to the router's prefix
    response_model=schemas_user_school_link.UserSchoolLink,
    summary="Update a user's role in a school",
)
async def update_user_link(
    *,
    ecole_id: int,  # Injected from path prefix
    user_uuid: uuid.UUID,
    db: AsyncSession = Depends(get_async_db),
    link_in: schemas_user_school_link.UserSchoolLinkUpdate,
) -> Any:
    """Update the role of a user linked to a school."""
    link = await crud_user_school_link.get_by_user_and_school(
        db, user_uuid=str(user_uuid), ecole_id=ecole_id
    )
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The user is not linked to this school.",
        )

    updated_link = await crud_user_school_link.update(db, db_obj=link, obj_in=link_in)
    await FastAPICache.clear(namespace=f"users_in_school:{ecole_id}")
    await FastAPICache.clear(
        namespace=f"user_school_link:{ecole_id}", key=f"{user_uuid}"
    )
    return updated_link


@router.delete(
    "/{user_uuid}",  # Path is relative to the router's prefix
    response_model=schemas_user_school_link.UserSchoolLink,
    summary="Unlink a user from a school",
)
async def unlink_user_from_school(
    *,
    ecole_id: int,  # Injected from path prefix
    user_uuid: uuid.UUID,
    db: AsyncSession = Depends(get_async_db),
) -> Any:
    """Remove the link between a user and a school."""
    link = await crud_user_school_link.get_by_user_and_school(
        db, user_uuid=str(user_uuid), ecole_id=ecole_id
    )
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The user is not linked to this school.",
        )

    unlinked = await crud_user_school_link.remove(db, id=link.id)
    await FastAPICache.clear(namespace=f"users_in_school:{ecole_id}")
    await FastAPICache.clear(
        namespace=f"user_school_link:{ecole_id}",
        key=f"{user_uuid}"
    )
    return unlinked
