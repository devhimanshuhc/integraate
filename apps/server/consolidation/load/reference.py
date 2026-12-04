"""Loaders for the reference files: entities, chart, mappings, FX, controls, history."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from consolidation.load.csv_table import CsvRow, read_table
from consolidation.load.fields import (
    parse_choice,
    parse_decimal,
    parse_iso_date,
    parse_month,
    parse_optional_decimal,
    signed_by_flag,
)
from consolidation.model import InputFormatError, SourceRef
from consolidation.pack import DATA_FILES, LoadedPack

RATE_TYPES = ("opening", "average", "h2_average", "spot", "closing")


@dataclass(frozen=True)
class Entity:
    entity_id: str
    legal_name: str
    functional_currency: str
    ownership: Decimal | None
    acquisition_date: date | None
    erp_system: str
    tb_file: str
    fiscal_year_start_month: int
    source: SourceRef


@dataclass(frozen=True)
class GroupAccount:
    code: str
    name: str
    account_type: str
    statement: str
    normal_balance: str
    source: SourceRef


@dataclass(frozen=True)
class Mapping:
    entity: str
    local_code: str
    local_name: str
    group_code: str
    source: SourceRef


@dataclass(frozen=True)
class FxRate:
    base: str
    quote: str
    rate_type: str
    rate: Decimal
    as_of: str
    source: SourceRef


@dataclass(frozen=True)
class SubledgerControl:
    entity: str
    ledger: str
    currency: str
    total: Decimal
    as_of: date
    source: SourceRef


@dataclass(frozen=True)
class PriorYearEquity:
    group_account: str
    name: str
    amount_gbp: Decimal
    as_of: date
    source: SourceRef


@dataclass(frozen=True)
class MonthlyAmount:
    entity: str
    account: str
    month: str
    amount: Decimal
    source: SourceRef


@dataclass(frozen=True)
class IntercompanyDocument:
    reporting_entity: str
    counterparty: str
    doc_ref: str
    doc_date: date
    doc_currency: str
    doc_amount: Decimal
    booked_currency: str
    booked_amount: Decimal
    description: str
    source: SourceRef


def entity_file(prefix: str, entity_id: str, suffix: str) -> str | None:
    name = f"{prefix}{entity_id.lower()}{suffix}"
    return name if name in DATA_FILES else None


def fiscal_year_start_month(row: CsvRow) -> int:
    """'31-Mar' -> 4: the year starts the month after it ends."""
    text = row["financial_year_end"]
    try:
        year_end = datetime.strptime(f"{text}-2001", "%d-%b-%Y")
    except ValueError as error:
        where = row.where("financial_year_end")
        raise InputFormatError(f"{where}: {text!r} is not like 31-Dec") from error
    return year_end.month % 12 + 1


def parse_entity(row: CsvRow) -> Entity:
    ownership = parse_optional_decimal(row["ownership_pct"], row.where("ownership_pct"))
    acquired = row["acquisition_date"]
    tb_file = row["tb_file"]
    if tb_file not in DATA_FILES:
        raise InputFormatError(f"{row.where('tb_file')}: {tb_file!r} is not listed")
    return Entity(
        entity_id=row["entity_id"],
        legal_name=row["legal_name"],
        functional_currency=row["functional_currency"],
        ownership=None if ownership is None else ownership / 100,
        acquisition_date=parse_iso_date(acquired, row.where("acquisition_date"))
        if acquired
        else None,
        erp_system=row["erp_system"],
        tb_file=tb_file,
        fiscal_year_start_month=fiscal_year_start_month(row),
        source=row.source,
    )


def load_entities(pack: LoadedPack) -> tuple[Entity, ...]:
    header = (
        "entity_id",
        "legal_name",
        "country",
        "functional_currency",
        "ownership_pct",
        "acquisition_date",
        "financial_year_end",
        "erp_system",
        "tb_file",
    )
    return tuple(parse_entity(row) for row in read_table(pack, "entities.csv", header))


def load_group_accounts(pack: LoadedPack) -> dict[str, GroupAccount]:
    header = (
        "account_code",
        "account_name",
        "account_type",
        "statement",
        "cash_flow_category",
        "normal_balance",
    )
    accounts = {}
    for row in read_table(pack, "group_coa.csv", header):
        accounts[row["account_code"]] = GroupAccount(
            code=row["account_code"],
            name=row["account_name"],
            account_type=row["account_type"],
            statement=parse_choice(
                row["statement"], ("BS", "PL"), row.where("statement")
            ),
            normal_balance=parse_choice(
                row["normal_balance"], ("Debit", "Credit"), row.where("normal_balance")
            ),
            source=row.source,
        )
    return accounts


def load_mappings(
    pack: LoadedPack, entities: tuple[Entity, ...]
) -> dict[str, tuple[Mapping, ...]]:
    """Entities without a map_<id>.csv report in group codes and get no entry."""
    header = ("local_code", "local_name", "group_code")
    mappings = {}
    for entity in entities:
        name = entity_file("map_", entity.entity_id, ".csv")
        if name is None:
            continue
        mappings[entity.entity_id] = tuple(
            Mapping(
                entity.entity_id,
                r["local_code"],
                r["local_name"],
                r["group_code"],
                r.source,
            )
            for r in read_table(pack, name, header)
        )
    return mappings


def parse_fx_rate(row: CsvRow) -> FxRate:
    base, quote = row["base_currency"], row["quote_currency"]
    expected = f"{quote} per 1 {base}"
    if row["convention"] != expected:
        raise InputFormatError(
            f"{row.where('convention')}: expected {expected!r}, "
            f"found {row['convention']!r}"
        )
    return FxRate(
        base=base,
        quote=quote,
        rate_type=parse_choice(row["rate_type"], RATE_TYPES, row.where("rate_type")),
        rate=parse_decimal(row["rate"], row.where("rate")),
        as_of=row["as_of"],
        source=row.source,
    )


def load_fx_rates(pack: LoadedPack) -> tuple[FxRate, ...]:
    header = (
        "base_currency",
        "quote_currency",
        "rate_type",
        "rate",
        "as_of",
        "convention",
    )
    return tuple(parse_fx_rate(row) for row in read_table(pack, "fx_rates.csv", header))


def load_subledger_controls(pack: LoadedPack) -> tuple[SubledgerControl, ...]:
    header = ("entity_id", "ledger", "currency", "control_total", "as_of")
    return tuple(
        SubledgerControl(
            entity=r["entity_id"],
            ledger=r["ledger"],
            currency=r["currency"],
            total=parse_decimal(r["control_total"], r.where("control_total")),
            as_of=parse_iso_date(r["as_of"], r.where("as_of")),
            source=r.source,
        )
        for r in read_table(pack, "subledger_controls.csv", header)
    )


def load_prior_year_equity(pack: LoadedPack) -> tuple[PriorYearEquity, ...]:
    header = ("group_account", "account_name", "amount_gbp", "as_of", "note")
    return tuple(
        PriorYearEquity(
            group_account=r["group_account"],
            name=r["account_name"],
            amount_gbp=parse_decimal(r["amount_gbp"], r.where("amount_gbp")),
            as_of=parse_iso_date(r["as_of"], r.where("as_of")),
            source=r.source,
        )
        for r in read_table(pack, "prior_year_group.csv", header)
    )


def load_monthly_pl(
    pack: LoadedPack, entities: tuple[Entity, ...]
) -> dict[str, tuple[MonthlyAmount, ...]]:
    """Entities with an <id>_pl_monthly.csv; amounts signed debit positive."""
    header = ("ledger_code", "ledger_name", "month", "amount", "dr_cr")
    monthly = {}
    for entity in entities:
        name = entity_file("", entity.entity_id, "_pl_monthly.csv")
        if name is None:
            continue
        monthly[entity.entity_id] = tuple(
            MonthlyAmount(
                entity=entity.entity_id,
                account=r["ledger_code"],
                month=parse_month(r["month"], r.where("month")),
                amount=signed_by_flag(
                    parse_decimal(r["amount"], r.where("amount")),
                    r["dr_cr"],
                    r.where("dr_cr"),
                ),
                source=r.source,
            )
            for r in read_table(pack, name, header)
        )
    return monthly


def load_intercompany(pack: LoadedPack) -> tuple[IntercompanyDocument, ...]:
    header = (
        "reporting_entity",
        "counterparty",
        "doc_ref",
        "doc_date",
        "doc_currency",
        "doc_amount",
        "booked_currency",
        "booked_amount",
        "description",
    )
    return tuple(
        IntercompanyDocument(
            reporting_entity=r["reporting_entity"],
            counterparty=r["counterparty"],
            doc_ref=r["doc_ref"],
            doc_date=parse_iso_date(r["doc_date"], r.where("doc_date")),
            doc_currency=r["doc_currency"],
            doc_amount=parse_decimal(r["doc_amount"], r.where("doc_amount")),
            booked_currency=r["booked_currency"],
            booked_amount=parse_decimal(r["booked_amount"], r.where("booked_amount")),
            description=r["description"],
            source=r.source,
        )
        for r in read_table(pack, "intercompany.csv", header)
    )
