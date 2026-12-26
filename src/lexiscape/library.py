"""Durable review evidence, independent of rendered albums."""

import hashlib
import json
from sqlite3 import Connection

from .matching import match as match
from .matching import quality as quality
from .models import (
    Approved,
    Decision,
    Decisions,
    Edges,
    Origin,
    Pool,
    ReviewInput,
    Status,
)
from .review import MODEL, PROMPT, senses

# Bump when the crop or request semantics change.
POLICY = hashlib.sha256((MODEL + PROMPT + "center-402x874-v1").encode()).hexdigest()


def signature(row: ReviewInput) -> str:
    data = [row["photo_id"], row["lemma"], row["keyword"], senses(row["translation"])]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def setup(db: Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS decisions(
        photo_id TEXT, lemma TEXT, keyword TEXT, signature TEXT, origin TEXT,
        policy TEXT, digest TEXT, status TEXT, gloss TEXT, model TEXT, batch TEXT,
        PRIMARY KEY(photo_id,lemma,signature,origin,policy))""")
    db.commit()


def remember(
    db: Connection,
    row: ReviewInput,
    origin: Origin,
    digest: str,
    status: Status,
    gloss: str,
    batch: str,
) -> None:
    if status not in ("accept", "reject", "invalid"):
        return
    if status == "accept" and gloss not in senses(row["translation"]):
        raise ValueError("Gloss outside dictionary")
    db.execute(
        """INSERT OR REPLACE INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (
            row["photo_id"],
            row["lemma"],
            row["keyword"],
            signature(row),
            origin,
            POLICY,
            digest,
            status,
            gloss,
            MODEL,
            batch,
        ),
    )


def active(db: Connection, pool: Pool) -> Decisions:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='decisions'").fetchone():
        return {}
    found: Decisions = {}
    for pid, word, sig, status, gloss, origin, digest in db.execute(
        """
        SELECT photo_id,lemma,signature,status,gloss,origin,digest FROM decisions
        WHERE policy=? ORDER BY CASE origin WHEN 'trial-A' THEN 0 WHEN 'reference' THEN 1 ELSE 2 END
    """,
        (POLICY,),
    ):
        key = pid, word
        if key in pool and signature(pool[key]) == sig:
            found[key] = Decision(status, gloss, origin, digest)
    return found


def approved(pool: Pool, decisions: Decisions) -> Edges:
    return {
        k: Approved(**pool[k], gloss=g, audit=origin, digest=digest)
        for k, (status, g, origin, digest) in decisions.items()
        if status == "accept"
    }
