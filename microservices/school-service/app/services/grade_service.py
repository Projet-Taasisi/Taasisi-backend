from sqlalchemy.orm import Session
from typing import List, Optional

from app.models.grades import Note
from app.schemas.grades import NoteCreate, NoteUpdate


class GradeService:
    def __init__(self, db: Session):
        self.db = db

    def create_note(self, note: NoteCreate) -> Note:
        db_note = Note(**note.dict())
        self.db.add(db_note)
        self.db.commit()
        self.db.refresh(db_note)
        return db_note

    def get_note(self, note_id: int) -> Optional[Note]:
        return self.db.query(Note).filter(Note.id == note_id).first()

    def get_notes_by_eleve(self, eleve_id: int) -> List[Note]:
        return self.db.query(Note).filter(Note.eleve_id == eleve_id).all()

    def update_note(self, note_id: int, note_update: NoteUpdate) -> Optional[Note]:
        db_note = self.get_note(note_id)
        if db_note:
            update_data = note_update.dict(exclude_unset=True)
            for key, value in update_data.items():
                setattr(db_note, key, value)
            self.db.commit()
            self.db.refresh(db_note)
        return db_note

    def delete_note(self, note_id: int) -> Optional[Note]:
        db_note = self.get_note(note_id)
        if db_note:
            self.db.delete(db_note)
            self.db.commit()
        return db_note
