from dataclasses import dataclass

from consolidation.load.journals import JournalBatch, load_journals
from consolidation.load.reference import (
    Entity,
    FxRate,
    GroupAccount,
    IntercompanyDocument,
    Mapping,
    MonthlyAmount,
    PriorYearEquity,
    SubledgerControl,
    load_entities,
    load_fx_rates,
    load_group_accounts,
    load_intercompany,
    load_mappings,
    load_monthly_pl,
    load_prior_year_equity,
    load_subledger_controls,
)
from consolidation.load.trial_balances import load_trial_balances
from consolidation.model import Line
from consolidation.pack import LoadedPack


@dataclass(frozen=True)
class Inputs:
    entities: tuple[Entity, ...]
    group_accounts: dict[str, GroupAccount]
    mappings: dict[str, tuple[Mapping, ...]]
    trial_balances: dict[str, tuple[Line, ...]]
    monthly_pl: dict[str, tuple[MonthlyAmount, ...]]
    fx_rates: tuple[FxRate, ...]
    subledger_controls: tuple[SubledgerControl, ...]
    prior_year_equity: tuple[PriorYearEquity, ...]
    intercompany: tuple[IntercompanyDocument, ...]
    journals: JournalBatch

    def counts(self) -> dict[str, object]:
        return {
            "trial_balance_lines": {e: len(t) for e, t in self.trial_balances.items()},
            "monthly_pl_lines": {e: len(m) for e, m in self.monthly_pl.items()},
            "mappings": {e: len(m) for e, m in self.mappings.items()},
            "group_accounts": len(self.group_accounts),
            "fx_rates": len(self.fx_rates),
            "subledger_controls": len(self.subledger_controls),
            "prior_year_equity": len(self.prior_year_equity),
            "intercompany_documents": len(self.intercompany),
            "journals": len(self.journals.journals),
        }


def load_inputs(pack: LoadedPack) -> Inputs:
    entities = load_entities(pack)
    return Inputs(
        entities=entities,
        group_accounts=load_group_accounts(pack),
        mappings=load_mappings(pack, entities),
        trial_balances=load_trial_balances(pack, entities),
        monthly_pl=load_monthly_pl(pack, entities),
        fx_rates=load_fx_rates(pack),
        subledger_controls=load_subledger_controls(pack),
        prior_year_equity=load_prior_year_equity(pack),
        intercompany=load_intercompany(pack),
        journals=load_journals(pack),
    )
