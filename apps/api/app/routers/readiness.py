from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter()


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT PostGIS_Version()"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="database not ready") from exc
    return {"status": "ready", "database": "ok", "postgis": "ok"}
