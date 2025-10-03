from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.ecole import Ecole


async def get(db: AsyncSession, id: int) -> Optional[Ecole]:
    """Get a school by its ID."""
    result = await db.execute(select(Ecole).filter(Ecole.id == id))
    return result.scalars().first()
