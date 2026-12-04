"""One reader per ERP export format. Lines are signed debit positive, credit negative.

The reader is chosen by the entity's erp_system in entities.csv, never by entity id.
"""

from collections.abc import Callable

from consolidation.load.csv_table import read_table
from consolidation.load.fields import (
    parse_decimal,
    parse_optional_decimal,
    signed_by_flag,
)
from consolidation.load.reference import Entity
from consolidation.model import InputFormatError, Line
from consolidation.pack import LoadedPack


def read_netsuite(pack: LoadedPack, entity: Entity) -> tuple[Line, ...]:
    header = ("account_code", "account_name", "debit", "credit")
    return tuple(
        Line(
            entity=entity.entity_id,
            account=r["account_code"],
            name=r["account_name"],
            amount=parse_decimal(r["debit"], r.where("debit"))
            - parse_decimal(r["credit"], r.where("credit")),
            currency=entity.functional_currency,
            sources=(r.source,),
        )
        for r in read_table(pack, entity.tb_file, header)
    )


def read_sage50(pack: LoadedPack, entity: Entity) -> tuple[Line, ...]:
    header = (
        "nominal_code",
        "description",
        "cost_centre",
        "txn_currency",
        "txn_amount",
        "balance",
    )
    lines = []
    for r in read_table(pack, entity.tb_file, header):
        foreign = r["txn_currency"] != entity.functional_currency
        lines.append(
            Line(
                entity=entity.entity_id,
                account=r["nominal_code"],
                name=r["description"],
                amount=parse_decimal(r["balance"], r.where("balance")),
                currency=entity.functional_currency,
                sources=(r.source,),
                foreign_amount=parse_optional_decimal(
                    r["txn_amount"], r.where("txn_amount")
                )
                if foreign
                else None,
                foreign_currency=r["txn_currency"] if foreign else None,
            )
        )
    return tuple(lines)


def read_tally_prime(pack: LoadedPack, entity: Entity) -> tuple[Line, ...]:
    header = ("ledger_code", "ledger_name", "period", "amount", "dr_cr")
    return tuple(
        Line(
            entity=entity.entity_id,
            account=r["ledger_code"],
            name=r["ledger_name"],
            amount=signed_by_flag(
                parse_decimal(r["amount"], r.where("amount")),
                r["dr_cr"],
                r.where("dr_cr"),
            ),
            currency=entity.functional_currency,
            sources=(r.source,),
        )
        for r in read_table(pack, entity.tb_file, header)
    )


READERS: dict[str, Callable[[LoadedPack, Entity], tuple[Line, ...]]] = {
    "NetSuite": read_netsuite,
    "Sage 50": read_sage50,
    "Tally Prime": read_tally_prime,
}


def load_trial_balances(
    pack: LoadedPack, entities: tuple[Entity, ...]
) -> dict[str, tuple[Line, ...]]:
    trial_balances = {}
    for entity in entities:
        reader = READERS.get(entity.erp_system)
        if reader is None:
            raise InputFormatError(
                f"{entity.source}: no reader for ERP {entity.erp_system!r}"
            )
        trial_balances[entity.entity_id] = reader(pack, entity)
    return trial_balances
