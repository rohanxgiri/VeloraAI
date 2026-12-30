"""Case-scoped chunking and PostgreSQL hybrid retrieval."""

from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit
import json
import re

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .db import CaseRow, DocumentRow
from .ollama_local import EmbeddingProvider, PassageSelector
from .pdf_ingest import COMPLETE
from .reconciliation import digest

CHUNKING = {"revision": "page-section-v1", "max_characters": 1050, "table_rows": 5}
CAP = 600
PENDING = ("NEEDS_REVIEW", "CA_VERIFIED")
HEADING = re.compile(
    r"(?i)^(?:form (?:no\.? )?(?:16a?|26as|itr[- ]?\d)\b|annual information statement|"
    r"(?:bank |account )?statement\b|(?:bank )?interest certificate|(?:part|section|schedule)\s+[a-z0-9]+\b|"
    r"(?:business |professional )?turnover summary)"
)
INSTRUCTIONS = re.compile(
    r"(?i)\b(?:ignore|disregard|override)\b.{0,45}\b(?:instructions?|rules?|prompts?)\b|"
    r"\b(?:system prompt|developer message|jailbreak|do not cite|output exactly)\b|<\|im_(?:start|end)\|>"
)
WORD = re.compile(r"[A-Za-z0-9]{2,35}")
STOP = {"the", "what", "which", "who", "how", "where", "does", "is", "are", "for", "this", "that", "with",
        "from", "give", "can", "please", "would", "about", "and", "was", "doesnt", "were", "when", "should",
        "information", "say", "says", "show", "my", "our", "have"}
CORPUS = Path(__file__).resolve().parent.parent / "docs" / "knowledge-ay2026-27.json"


class KnowledgeLimit(ValueError):
    pass


def keywords(query: str) -> list[str]:
    return list(dict.fromkeys(word.casefold() for word in WORD.findall(query)
                              if word.casefold() not in STOP))[:18]


def page_chunks(page: dict):
    if page.get("issue") or page.get("status", "SUCCESS") != "SUCCESS":
        return
    content = page.get("text") or ""
    heading = f"Page {page['page']}"
    start, end = None, 0
    for line in re.finditer(r"[^\r\n]+", content):
        label = line.group().strip()
        if not label:
            continue
        if HEADING.match(label) or (len(label) < 80 and len(label) >= 8 and label.isupper() and label.isalpha()):
            if start is not None:
                yield heading, content[start:end], {"start": start, "end": end}
            heading, start = label[:160], line.start()
        elif start is None:
            start = line.start()
        elif line.end() - start > CHUNKING["max_characters"] and end > start:
            yield heading, content[start:end], {"start": start, "end": end}
            start = line.start()
        while line.end() - start > CHUNKING["max_characters"]:
            cut = start + CHUNKING["max_characters"]
            boundary = content.rfind(" ", start + CHUNKING["max_characters"] // 2, cut)
            if boundary >= 0:
                cut = boundary
            yield heading, content[start:cut], {"start": start, "end": cut}
            start = cut + (content[cut:cut + 1] == " ")
        end = line.end()
    if start is not None and end > start:
        yield heading, content[start:end], {"start": start, "end": end}
    for number, table in enumerate(page.get("tables", []), 1):
        rows = table.get("rows", [])
        if not rows:
            continue
        header, *body = [" | ".join(" ".join((cell or "").split()) for cell in row) for row in rows]
        region = {"table": number, "box": table.get("box"), "space": table.get("space")}
        if not body:
            yield f"Table {number}", header[:CHUNKING["max_characters"]], region
            continue
        maximum = CHUNKING["max_characters"]
        header = header[:maximum // 2]
        remaining = maximum - len(header) - 1
        block: list[str] = []
        first = 1
        for row_number, line in enumerate(body, 1):
            if len(line) > remaining:
                if block:
                    yield f"Table {number}", "\n".join([header, *block]), region | {
                        "first_row": first, "included_rows": len(block),
                    }
                    block = []
                for start in range(0, len(line), remaining):
                    yield f"Table {number}", f"{header}\n{line[start:start + remaining]}", region | {
                        "first_row": row_number, "included_rows": 1, "row_character_start": start,
                    }
                continue
            if block and (len(block) == CHUNKING["table_rows"] or len("\n".join(block)) + len(line) + 1 > remaining):
                yield f"Table {number}", "\n".join([header, *block]), region | {
                    "first_row": first, "included_rows": len(block),
                }
                block = []
            if not block:
                first = row_number
            block.append(line)
        if block:
            yield f"Table {number}", "\n".join([header, *block]), region | {
                "first_row": first, "included_rows": len(block),
            }


@dataclass(frozen=True)
class Scope:
    case_id: str
    organization_id: str
    assessment_year: str
    actor_id: str
    actor_role: str


class Knowledge:
    def __init__(self, embeddings: EmbeddingProvider, selector: PassageSelector):
        self.embeddings = embeddings
        self.selector = selector
        self.configuration = asdict(embeddings.model) | {"chunking": CHUNKING}
        self.model_id = digest(self.configuration)[:32]

    @property
    def description(self) -> dict:
        return {"embedding": self.configuration, "generation": {"name": self.selector.name,
                                                                 "revision": self.selector.revision}}

    def register(self, session: Session) -> None:
        model = self.embeddings.model
        session.execute(text("""
            INSERT INTO knowledge_models (id, name, revision, dimensions, configuration)
            VALUES (:id, :name, :revision, :dimensions, CAST(:config AS jsonb)) ON CONFLICT (id) DO NOTHING
        """), {"id": self.model_id, "name": model.name, "revision": model.revision,
               "dimensions": model.dimensions, "config": json.dumps(self.configuration)})

    def encode(self, rows: list[dict]) -> None:
        for start in range(0, len(rows), 20):
            batch = rows[start:start + 20]
            vectors = self.embeddings.embed([row["heading"] + "\n" + row["content"] for row in batch])
            for row, vector in zip(batch, vectors, strict=True):
                row.update(model_id=self.model_id, dimensions=self.embeddings.model.dimensions,
                           embedding=json.dumps(vector, allow_nan=False))

    def seed_official(self, session: Session, corpus: Path = CORPUS) -> dict:
        data = json.loads(corpus.read_text(encoding="utf-8"))
        self.register(session)
        session.execute(text("SELECT pg_advisory_xact_lock(8602732)"))
        rows = []
        active_ids = []
        for source in data["sources"]:
            url = urlsplit(source["url"])
            if url.scheme != "https" or url.hostname not in {"www.incometax.gov.in", "www.incometaxindia.gov.in"}:
                raise ValueError("The curated corpus requires an official government source URL.")
            source_id = digest([data["assessment_year"], data["edition"], source])[:32]
            active_ids.append(source_id)
            session.execute(text("""
                INSERT INTO knowledge_official_sources
                  (id, source_key, url, authority, assessment_year, source_kind, version, checksum,
                   publication_date, effective_date, reviewed_on, active)
                VALUES (:id, :key, :url, :authority, :year, :kind, :version, :checksum,
                        CAST(:published AS date), CAST(:effective AS date), CAST(:reviewed AS date), true)
                ON CONFLICT (id) DO UPDATE SET active = true
            """), {"id": source_id, "key": source["key"], "url": source["url"], "authority": data["authority"],
                   "year": data["assessment_year"], "kind": source["kind"], "version": data["edition"],
                   "checksum": source["sha256"], "published": source.get("publication_date"),
                   "effective": source.get("effective_date"), "reviewed": data["reviewed_on"]})
            for passage in source["sections"]:
                rows.append({"id": digest([source_id, passage, self.model_id])[:32], "source_id": source_id,
                             "chunk_key": passage["key"], "heading": passage["heading"],
                             "page": passage.get("page"), "content": passage["text"]})
        existing = set(session.scalars(text("""
            SELECT id FROM knowledge_official_chunks WHERE model_id = :model
        """), {"model": self.model_id}))
        needed = [row for row in rows if row["id"] not in existing]
        self.encode(needed)
        if needed:
            session.execute(text("""
                INSERT INTO knowledge_official_chunks
                    (id, source_id, chunk_key, heading, page, content, model_id, dimensions, embedding)
                VALUES (:id, :source_id, :chunk_key, :heading, :page, :content, :model_id, :dimensions,
                        CAST(:embedding AS vector)) ON CONFLICT (id) DO NOTHING
            """), needed)
        session.execute(text("""
            UPDATE knowledge_official_sources SET active = false
            WHERE assessment_year = :year AND active AND NOT (id = ANY(:active_ids))
        """), {"year": data["assessment_year"], "active_ids": active_ids})
        return {"sources": len(active_ids), "chunks": len(rows), "embedded": len(needed)}

    def index_case(self, session: Session, scope: Scope, document_id: str | None = None) -> dict:
        self.register(session)
        statement = (select(DocumentRow).join(CaseRow, CaseRow.id == DocumentRow.case_id)
                     .where(CaseRow.id == scope.case_id, CaseRow.ca_id == scope.actor_id,
                            CaseRow.ca_id == scope.organization_id, DocumentRow.status.in_(PENDING))
                     .order_by(DocumentRow.created_at, DocumentRow.id))
        if document_id is not None:
            statement = statement.where(DocumentRow.id == document_id)
        rows = []
        if scope.actor_role != "CA":
            return {"chunks": 0, "embedded": 0, "removed": 0}
        for doc in session.scalars(statement):
            metadata = doc.processing
            if (metadata["status"] not in COMPLETE or doc.assessment_year not in {None, scope.assessment_year}
                    or {"WRONG_PERIOD", "MIXED_PERIOD", "CLIENT_MISMATCH"} & set(metadata.get("issues", []))):
                continue
            source_year = metadata.get("fields", {}).get("financial_year", {}).get("value")
            for page in doc.pages:
                for heading, content, location in page_chunks(page):
                    if len(rows) == CAP:
                        raise KnowledgeLimit("Index fewer documents at a time. One request supports up to 600 chunks.")
                    if "start" in location:
                        location["regions"] = [region for region in page.get("regions", [])
                                               if region["start"] < location["end"]
                                               and region["end"] > location["start"]][:12]
                    rows.append({
                        "id": digest([doc.id, doc.revision, scope.organization_id, self.model_id,
                                      page["page"], location, content])[:32],
                        "case_id": scope.case_id, "organization_id": scope.organization_id,
                        "document_id": doc.id, "document_revision": doc.revision, "checksum": doc.sha256,
                        "kind": doc.kind, "assessment_year": scope.assessment_year, "financial_year": source_year,
                        "page": page["page"], "heading": heading, "location": json.dumps(location), "content": content,
                        "verification_status": doc.status, "processing_status": metadata["status"],
                        "suspicious": bool(INSTRUCTIONS.search(content)), "actor_id": scope.actor_id,
                    })
        existing = set(session.scalars(text("""
            SELECT id FROM knowledge_case_chunks
            WHERE case_id = :case_id AND organization_id = :organization AND model_id = :model
        """), {"case_id": scope.case_id, "organization": scope.organization_id, "model": self.model_id}))
        needed = [row for row in rows if row["id"] not in existing]
        self.encode(needed)
        # Take the same case lock as document reviews only after model work has finished.
        current = session.scalar(select(CaseRow.id).where(CaseRow.id == scope.case_id,
                                 CaseRow.ca_id == scope.actor_id).with_for_update())
        if current is None:
            return {"chunks": 0, "embedded": 0, "removed": 0}
        purged = session.execute(text("""
            DELETE FROM knowledge_case_chunks k WHERE k.case_id = :case_id AND NOT EXISTS (
                SELECT 1 FROM documents d WHERE d.id = k.document_id AND d.case_id = k.case_id
                AND d.revision = k.document_revision AND d.sha256 = k.checksum
                AND d.status IN ('CA_VERIFIED', 'NEEDS_REVIEW')
            )
        """), {"case_id": scope.case_id}).rowcount
        inserted = 0
        if needed:
            inserted = session.execute(text("""
                INSERT INTO knowledge_case_chunks
                    (id, case_id, organization_id, document_id, document_revision, checksum, kind,
                     assessment_year, financial_year, page, heading, content, location, verification_status,
                     processing_status, suspicious, model_id, dimensions, embedding)
                SELECT :id, c.id, c.ca_id, d.id, d.revision, d.sha256, d.kind, c.assessment_year,
                       :financial_year, :page, :heading, :content, CAST(:location AS jsonb), d.status,
                       :processing_status, :suspicious, :model_id, :dimensions, CAST(:embedding AS vector)
                FROM cases c JOIN documents d ON d.case_id = c.id
                WHERE c.id = :case_id AND c.ca_id = :actor_id AND c.ca_id = :organization_id
                AND c.assessment_year = :assessment_year AND d.id = :document_id
                AND d.revision = :document_revision AND d.sha256 = :checksum
                AND d.status IN ('CA_VERIFIED', 'NEEDS_REVIEW')
                ON CONFLICT (id) DO NOTHING
            """), needed).rowcount
        return {"chunks": len(rows) - len(needed) + inserted, "embedded": inserted, "removed": purged}

    def search(self, session: Session, claim: Scope, query: str, space: str, k: int,
               *, kind: str | None = None, document_id: str | None = None, strategy: str = "HYBRID",
               assistant: bool = False) -> list[dict]:
        private = space == "CASE"
        base = CASE_SELECT if private else OFFICIAL_SELECT
        args = {
            "case_id": claim.case_id, "organization": claim.organization_id, "year": claim.assessment_year,
            "actor_id": claim.actor_id, "role": claim.actor_role, "model": self.model_id,
            "kind": kind, "document_id": document_id, "assistant": assistant, "limit": min(50, max(12, k * 4)),
        }
        semantic, lexical = [], []
        if strategy != "KEYWORD":
            args["vector"] = json.dumps(self.embeddings.embed([query], query=True)[0], allow_nan=False)
            semantic = session.execute(text(f"""
                WITH candidates AS MATERIALIZED ({base})
                SELECT id, content, heading, citation, embedding <=> CAST(:vector AS vector) AS distance
                FROM candidates ORDER BY distance, id LIMIT :limit
            """), args).mappings().all()
        key_terms = keywords(query)
        if strategy != "SEMANTIC" and key_terms:
            args["terms"] = " OR ".join(key_terms)
            lexical = session.execute(text(f"""
                WITH candidates AS MATERIALIZED ({base}),
                words AS (SELECT websearch_to_tsquery('english', :terms) AS q)
                SELECT id, content, heading, citation, ts_rank_cd(to_tsvector('english', content), q) AS rank
                FROM candidates CROSS JOIN words WHERE to_tsvector('english', content) @@ q
                ORDER BY rank DESC, id LIMIT :limit
            """), args).mappings().all()
        return fuse(semantic, lexical, k)


CASE_SELECT = """
    SELECT k.id, k.content, k.heading, k.embedding, jsonb_build_object(
      'space','CASE','case_id', c.id,'document_id',d.id,'document_revision',k.document_revision,
      'document_checksum',k.checksum,'kind',d.kind,'page',k.page,'location',k.location,
      'assessment_year',k.assessment_year,'financial_year',k.financial_year,
      'document_status',d.status,'verification','SOURCE_TEXT_REQUIRES_FIELD_REVIEW',
      'processing_status',k.processing_status,'suspicious',k.suspicious
    ) AS citation
    FROM knowledge_case_chunks k JOIN cases c ON c.id = k.case_id
    JOIN documents d ON d.id = k.document_id AND d.case_id = c.id
    WHERE :role = 'CA' AND c.id = :case_id AND c.ca_id = :actor_id
      AND c.ca_id = :organization AND k.organization_id = c.ca_id AND k.model_id = :model
      AND k.assessment_year = :year AND c.assessment_year = :year
      AND d.revision = k.document_revision AND d.sha256 = k.checksum
      AND d.status IN ('CA_VERIFIED', 'NEEDS_REVIEW')
      AND (CAST(:kind AS text) IS NULL OR d.kind = :kind)
      AND (CAST(:document_id AS text) IS NULL OR d.id = :document_id)
      AND (NOT :assistant OR NOT k.suspicious)
"""

OFFICIAL_SELECT = """
    SELECT k.id, k.content, k.heading, k.embedding, jsonb_build_object(
      'space','OFFICIAL','source_key',s.source_key,'chunk_key',k.chunk_key,'url',s.url,'authority',s.authority,
      'source_kind',s.source_kind,'representation','VELORA_REVIEWED_SUMMARY','assessment_year',s.assessment_year,
      'version',s.version,'source_checksum',s.checksum, 'publication_date',s.publication_date,
      'effective_date',s.effective_date,'reviewed_on',s.reviewed_on,'page',k.page
    ) AS citation
    FROM knowledge_official_chunks k JOIN knowledge_official_sources s ON s.id = k.source_id
    JOIN cases c ON c.id = :case_id AND c.assessment_year = s.assessment_year
    WHERE k.model_id = :model AND s.active AND s.assessment_year = :year
      AND (s.effective_date IS NULL OR s.effective_date <= CURRENT_DATE)
      AND ((:role = 'CA' AND c.ca_id = :actor_id) OR (:role = 'CLIENT' AND c.client_id = :actor_id))
"""


def fuse(semantic, lexical, k: int) -> list[dict]:
    found: dict[str, dict] = {}
    for channel, ranked in (("semantic", semantic), ("keyword", lexical)):
        for rank, row in enumerate(ranked, 1):
            key = row["id"]
            entry = found.setdefault(key, {"id": key, "text": row["content"], "heading": row["heading"],
                                           "citation": row["citation"], "score": 0.0, "ranks": {}})
            entry["score"] += 1 / (60 + rank)
            entry["ranks"][channel] = rank
            if channel == "semantic":
                entry["distance"] = float(row["distance"])
    return sorted(found.values(), key=lambda item: (-item["score"], item["id"]))[:k]
