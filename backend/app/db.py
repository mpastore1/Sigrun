import os
from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine

def _default_url() -> str:
    # On a Hugging Face Space with persistent storage attached, /data survives restarts.
    if os.path.isdir("/data") and os.access("/data", os.W_OK):
        return "sqlite:////data/sigrun.db"
    return "sqlite:///./sigrun.db"


DATABASE_URL = os.getenv("DATABASE_URL") or _default_url()

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session