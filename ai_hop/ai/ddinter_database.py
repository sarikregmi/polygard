import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


DDINTER_CATEGORIES = ("A", "B", "D", "H", "L", "P", "R", "V")
DDINTER_COLUMNS = (
    "DDInterID_A",
    "Drug_A",
    "DDInterID_B",
    "Drug_B",
    "Level",
)
DDINTER_LEVELS = frozenset({"Minor", "Moderate", "Major", "Unknown"})
DDINTER_DOWNLOAD_BASE_URL = (
    "https://ddinter2.scbdd.com/static/media/download/"
)


class DDInterDatabaseError(RuntimeError):
    """Raised when the local DDInter data is missing or invalid."""


@dataclass(frozen=True)
class DDInterRecord:
    ddinter_id_a: str
    drug_a: str
    ddinter_id_b: str
    drug_b: str
    level: str
    source_file: str
    source_row: int

    @property
    def pair_key(self) -> tuple[str, str]:
        return tuple(sorted((self.ddinter_id_a, self.ddinter_id_b)))


@dataclass(frozen=True)
class DDInterDatabase:
    records: tuple[DDInterRecord, ...]
    drug_ids_by_name: Mapping[str, frozenset[str]]
    records_by_pair: Mapping[tuple[str, str], tuple[DDInterRecord, ...]]
    names_by_normalized_name_and_id: Mapping[tuple[str, str], str]

    def find_drug_ids(self, name: str) -> frozenset[str]:
        return self.drug_ids_by_name.get(normalize_ddinter_name(name), frozenset())

    def find_interaction(
        self,
        ddinter_id_a: str,
        ddinter_id_b: str,
    ) -> tuple[DDInterRecord, ...]:
        if ddinter_id_a == ddinter_id_b:
            return ()
        return self.records_by_pair.get(
            tuple(sorted((ddinter_id_a, ddinter_id_b))),
            (),
        )

    def name_for(self, name: str, ddinter_id: str) -> str | None:
        return self.names_by_normalized_name_and_id.get(
            (normalize_ddinter_name(name), ddinter_id)
        )


def normalize_ddinter_name(name: str) -> str:
    return "".join(character for character in name.casefold() if character.isalnum())


def load_ddinter_database(
    data_directory: str | Path | None = None,
) -> DDInterDatabase:
    """Load local DDInter files; the default dataset is cached for this process."""
    if data_directory is None:
        return _load_default_database()
    return _load_directory(Path(data_directory))


@lru_cache(maxsize=1)
def _load_default_database() -> DDInterDatabase:
    data_directory = Path(__file__).resolve().parents[1] / "data" / "ddinter"
    return _load_directory(data_directory)


def _load_directory(data_directory: Path) -> DDInterDatabase:
    records: list[DDInterRecord] = []
    drug_ids_by_name: dict[str, set[str]] = {}
    names_by_normalized_name_and_id: dict[tuple[str, str], str] = {}
    records_by_pair: dict[tuple[str, str], list[DDInterRecord]] = {}

    if not data_directory.is_dir():
        raise DDInterDatabaseError(
            f"DDInter data directory does not exist: {data_directory}"
        )

    for category in DDINTER_CATEGORIES:
        filename = f"ddinter_downloads_code_{category}.csv"
        path = data_directory / filename
        if not path.is_file() or path.stat().st_size == 0:
            raise DDInterDatabaseError(f"Missing or empty DDInter file: {path}")

        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                if reader.fieldnames is None or not set(DDINTER_COLUMNS).issubset(
                    reader.fieldnames
                ):
                    raise DDInterDatabaseError(
                        f"Invalid DDInter CSV header in {filename}; "
                        f"expected columns: {', '.join(DDINTER_COLUMNS)}"
                    )

                for source_row, row in enumerate(reader, start=2):
                    if None in row:
                        raise DDInterDatabaseError(
                            f"Unexpected extra CSV values in {filename} "
                            f"at row {source_row}"
                        )
                    values = {column: row.get(column) for column in DDINTER_COLUMNS}
                    if any(
                        not isinstance(value, str) or not value.strip()
                        for value in values.values()
                    ):
                        raise DDInterDatabaseError(
                            f"Missing required value in {filename} at row {source_row}"
                        )

                    ddinter_id_a = values["DDInterID_A"].strip()
                    drug_a = values["Drug_A"].strip()
                    ddinter_id_b = values["DDInterID_B"].strip()
                    drug_b = values["Drug_B"].strip()
                    level = values["Level"].strip()
                    if ddinter_id_a == ddinter_id_b:
                        raise DDInterDatabaseError(
                            f"Self-interaction in {filename} at row {source_row}"
                        )
                    if level not in DDINTER_LEVELS:
                        raise DDInterDatabaseError(
                            f"Unsupported DDInter level {level!r} in {filename} "
                            f"at row {source_row}"
                        )

                    record = DDInterRecord(
                        ddinter_id_a=ddinter_id_a,
                        drug_a=drug_a,
                        ddinter_id_b=ddinter_id_b,
                        drug_b=drug_b,
                        level=level,
                        source_file=filename,
                        source_row=source_row,
                    )
                    records.append(record)
                    records_by_pair.setdefault(record.pair_key, []).append(record)
                    for ddinter_id, drug_name in (
                        (ddinter_id_a, drug_a),
                        (ddinter_id_b, drug_b),
                    ):
                        normalized_name = normalize_ddinter_name(drug_name)
                        drug_ids_by_name.setdefault(normalized_name, set()).add(
                            ddinter_id
                        )
                        names_by_normalized_name_and_id[
                            (normalized_name, ddinter_id)
                        ] = drug_name
        except DDInterDatabaseError:
            raise
        except (OSError, UnicodeError, csv.Error) as error:
            raise DDInterDatabaseError(
                f"Unable to read DDInter file {path}: {error}"
            ) from error

    return DDInterDatabase(
        records=tuple(records),
        drug_ids_by_name=MappingProxyType(
            {name: frozenset(ids) for name, ids in drug_ids_by_name.items()}
        ),
        records_by_pair=MappingProxyType(
            {pair: tuple(pair_records) for pair, pair_records in records_by_pair.items()}
        ),
        names_by_normalized_name_and_id=MappingProxyType(
            names_by_normalized_name_and_id
        ),
    )
