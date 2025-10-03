from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_async_db
from app.dependencies.security import (
    NOTE_CREATE_ACCESS,
    NOTE_READ_ACCESS,
    NOTE_UPDATE_ACCESS,
    NOTE_DELETE_ACCESS,
)
from app.services.grade_service import GradeService
from app.schemas.grades import Note, NoteCreate, NoteUpdate

router = APIRouter()


@router.post("/", response_model=Note, status_code=status.HTTP_201_CREATED)
async def create_note(
    note_create: NoteCreate,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(NOTE_CREATE_ACCESS),
):
    grade_service = GradeService(db)
    return await grade_service.create_note(note_create)


@router.get("/{note_id}", response_model=Note)
async def read_note(
    note_id: int,
    db: AsyncSession = Depends(get_async_db),
    security_data: dict = Depends(NOTE_READ_ACCESS),
):
    return security_data.get("note")


@router.put("/{note_id}", response_model=Note)
async def update_note(
    note_id: int,
    note_update: NoteUpdate,
    db: AsyncSession = Depends(get_async_db),
    security_data: dict = Depends(NOTE_UPDATE_ACCESS),
):
    grade_service = GradeService(db)
    updated_note = await grade_service.update_note(note_id, note_update)
    if updated_note is None:  # Should not happen due to security check
        raise HTTPException(status_code=404, detail="Note not found")
    return updated_note


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    note_id: int,
    db: AsyncSession = Depends(get_async_db),
    security_data: dict = Depends(NOTE_DELETE_ACCESS),
):
    grade_service = GradeService(db)
    deleted_note = await grade_service.delete_note(note_id)
    if deleted_note is None:  # Should not happen due to security check
        raise HTTPException(status_code=404, detail="Note not found")
    return
