from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ParseReport:
    raw_rows: int = 0
    parsed_rows: int = 0
    failed_rows: int = 0
    invalid_orbits: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)
    validation_failures: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DownloadReport:
    started_at: str
    completed_at: str | None = None
    http_status: int | None = None
    bytes_downloaded: int = 0
    etag: str | None = None
    last_modified: str | None = None

    @classmethod
    def start(cls) -> "DownloadReport":
        return cls(datetime.now(timezone.utc).isoformat())

    def finish(self) -> None:
        self.completed_at = datetime.now(timezone.utc).isoformat()
