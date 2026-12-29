"""Chores – The jar of bubbles the pets caught their days in."""

from fastapi import APIRouter

import pet_jar
from database import get_connection

router = APIRouter(prefix="/api/pets/jar", tags=["pets"])


@router.get("")
async def jar():
    """Every bubble, newest first."""
    return pet_jar.bubbles(get_connection())
