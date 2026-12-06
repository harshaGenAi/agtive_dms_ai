"""Per-user in-memory file store for chat uploads and generated files.

Files expire after a TTL (checked lazily on every call). Each owner may hold a limited number of
PENDING files (anything that is neither a template nor consumed); templates are capped separately
(MAX_TEMPLATES_PER_USER, the oldest evicted first) and consumed files only expire by TTL, so a normal
multi-round session (template, sheet, working copies, re-attach) never fills up. Owners are isolated:
a file is only visible to its owner.
File bytes are never logged. No module-level singleton lives here.
"""
import hashlib
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Literal


class FileNotFound(Exception):
    """No such live file for this owner (missing, expired, or someone else's)."""


class FileStoreFull(Exception):
    """The owner already holds the maximum number of pending files."""


MAX_TEMPLATES_PER_USER = 3


@dataclass
class StoredFile:
    file_id: str
    owner: str
    name: str
    content: bytes
    kind: Literal["upload", "template", "failed_rows", "working", "companion"]
    created: float
    sha256: str
    inspection: dict | None = None
    confirmed: bool = False
    consumed: bool = False
    sends: int = 0  # how many times this file was sent to the backend (a re-upload leaves `consumed` as it was)
    outcome_unknown: bool = False
    source_id: str | None = None
    row_map: dict[int, int] = field(default_factory=dict)
    staged: list[dict] = field(default_factory=list)
    proposal_id: str | None = None  # id of the staged proposal; approve/reject must name it


class FileStore:
    def __init__(
        self,
        ttl: float,
        max_per_user: int,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._ttl = ttl
        self._max = max_per_user
        self._clock = clock
        self._files: dict[str, StoredFile] = {}

    def _purge(self) -> None:
        now = self._clock()
        expired = [k for k, f in self._files.items() if now - f.created > self._ttl]
        for k in expired:
            del self._files[k]

    def put(
        self,
        owner: str,
        name: str,
        content: bytes,
        kind: str = "upload",
        source_id: str | None = None,
    ) -> StoredFile:
        self._purge()
        if kind == "template":
            templates = [f for f in self._files.values() if f.owner == owner and f.kind == "template"]
            templates.sort(key=lambda f: f.created)  # stable: insertion order breaks ties
            for old in templates[: max(0, len(templates) - MAX_TEMPLATES_PER_USER + 1)]:
                del self._files[old.file_id]
        elif sum(1 for f in self._files.values() if f.owner == owner and self._counts(f)) >= self._max:
            raise FileStoreFull(f"at most {self._max} pending files per user")
        stored = StoredFile(
            file_id=uuid.uuid4().hex,
            owner=owner,
            name=name,
            content=content,
            kind=kind,  # type: ignore[arg-type]
            created=self._clock(),
            sha256=hashlib.sha256(content).hexdigest(),
            source_id=source_id,
        )
        self._files[stored.file_id] = stored
        return stored

    @staticmethod
    def _counts(f: StoredFile) -> bool:
        """Pending files count towards the per-user cap; templates and consumed files do not."""
        return f.kind != "template" and not f.consumed

    def get(self, owner: str, file_id: str) -> StoredFile:
        self._purge()
        f = self._files.get(file_id)
        if f is None or f.owner != owner:
            raise FileNotFound(file_id)
        return f

    def delete(self, owner: str, file_id: str) -> None:
        self._purge()
        f = self._files.get(file_id)
        if f is not None and f.owner == owner:
            del self._files[file_id]

    def find_consumed_duplicate(self, owner: str, sha256: str) -> StoredFile | None:
        self._purge()
        for f in self._files.values():
            if f.owner == owner and f.consumed and f.sha256 == sha256:
                return f
        return None
