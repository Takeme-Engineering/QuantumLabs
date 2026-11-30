import hmac
import os
import re
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from qdrant_client.models import PointStruct
from sqlalchemy import text

from app.database import SessionLocal
from app.embedding import embed_text
from app.qdrant_client import get_qdrant

_BEARER_TOKEN = re.compile(r"[A-Za-z0-9._~+/\-]+=*")


def require_service_auth(authorization: Optional[str] = Header(default=None)) -> None:
    expected = os.getenv("MEMORY_SERVICE_API_KEY", "")
    scheme, _, supplied = (authorization or "").partition(" ")
    if (
        not _BEARER_TOKEN.fullmatch(expected)
        or scheme.lower() != "bearer"
        or not _BEARER_TOKEN.fullmatch(supplied)
        or not hmac.compare_digest(supplied, expected)
    ):
        raise HTTPException(
            status_code=401, detail="unauthorized", headers={"WWW-Authenticate": "Bearer"},
        )


app = FastAPI(title="QuantumLabs Memory Service", openapi_url=None)
private = APIRouter(dependencies=[Depends(require_service_auth)])


@app.get("/health")
@app.get("/")
def health():
    return {"status": "ok"}


@private.get("/db-health")
def db_health():
    try:
        db = SessionLocal()
        db.close()
        return {"database": "ok"}
    except Exception as e:
        return {"database": "error", "detail": str(e)}


@private.get("/db-test")
def db_test():
    try:
        db = SessionLocal()
        result = db.execute(text("SELECT NOW()"))
        current_time = result.scalar()
        db.close()

        return {
            "database": "ok",
            "time": str(current_time)
        }

    except Exception as e:
        return {
            "database": "error",
            "detail": str(e)
        }



@private.get("/vector-health")
def vector_health():
    try:
        collections = get_qdrant().get_collections()
        return {
            "vector_db": "ok",
            "collections": len(collections.collections)
        }
    except Exception as e:
        return {
            "vector_db": "error",
            "detail": str(e)
        }


class MemoryCreate(BaseModel):
    user_id: str
    content: str

@private.post("/memories")
def create_memory(memory: MemoryCreate):
    return {
        "status": "stored",
        "user_id": memory.user_id,
        "content": memory.content
    }


@private.post("/memories-db")
def create_memory_db(memory: MemoryCreate):
    try:
        db = SessionLocal()

        db.execute(
            text("""
                INSERT INTO memories (user_id, content)
                VALUES (:user_id, :content)
            """),
            {
                "user_id": memory.user_id,
                "content": memory.content
            }
        )

        db.commit()
        db.close()

        return {"status": "stored_in_db"}

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

@private.get("/memories/{user_id}")
def get_memories(user_id: str):
    try:
        db = SessionLocal()

        result = db.execute(
            text("""
                SELECT id, user_id, content, created_at
                FROM memories
                WHERE user_id = :user_id
                ORDER BY created_at DESC
            """),
            {"user_id": user_id}
        )

        rows = result.fetchall()
        db.close()

        return {
            "user_id": user_id,
            "memories": [
                {
                    "id": row.id,
                    "user_id": row.user_id,
                    "content": row.content,
                    "created_at": str(row.created_at)
                }
                for row in rows
            ]
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }

@private.post("/memories-semantic")
def create_memory_semantic(memory: MemoryCreate):
    try:
        vector = embed_text(memory.content)
        point_id = str(uuid4())

        db = SessionLocal()
        db.execute(
            text("""
                INSERT INTO memories (user_id, content)
                VALUES (:user_id, :content)
            """),
            {
                "user_id": memory.user_id,
                "content": memory.content
            }
        )
        db.commit()
        db.close()

        get_qdrant().upsert(
            collection_name="memories",
            points=[
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={
                        "user_id": memory.user_id,
                        "content": memory.content
                    }
                )
            ]
        )

        return {
            "status": "stored_semantic",
            "vector_size": len(vector)
        }

    except Exception as e:
        return {
            "status": "error",
            "detail": str(e)
        }


app.include_router(private)
