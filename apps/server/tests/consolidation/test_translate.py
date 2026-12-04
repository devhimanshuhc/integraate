from decimal import Decimal
from pathlib import Path

from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR
from consolidation.pipeline import RunResult, run
from consolidation.translate import TRANSLATION_RESERVE, EntityTranslation

CENT = Decimal("0.01")
RESULT = run(DEFAULT_DATA_DIR, DEFAULT_OVERRIDES)


def entity(result: RunResult, entity_id: str) -> EntityTranslation:
    return next(
        t for t in result.translation.entities if t.entity.entity_id == entity_id
    )


def test_rates_follow_policy_2_for_each_entity() -> None:
    rates = {
        t.entity.entity_id: {name: rate.value for name, rate in t.rates.items()}
        for t in RESULT.translation.entities
    }

    assert rates["US"] == {
        "closing": Decimal("1.2530"),
        "average": Decimal("1.2780"),
        "equity": Decimal("1.2730"),
    }
    assert rates["IN"] == {
        "closing": Decimal("107.281860"),
        "average": Decimal("107.791800"),
        "equity": Decimal("105.446655"),
    }
    assert set(rates["UK"].values()) == {Decimal(1)}


def test_each_entity_nets_to_zero_with_its_translation_difference() -> None:
    for translation in RESULT.translation.entities:
        total = sum((line.amount for line in translation.lines), Decimal(0))
        assert total + translation.difference.amount == 0
        assert translation.difference.group_account == TRANSLATION_RESERVE


def test_india_translation_difference_recomputed_from_net_assets_and_profit() -> None:
    india = entity(RESULT, "IN")
    rates = india.rates
    closing, average, spot = (rates[k].value for k in ("closing", "average", "equity"))
    assert closing and average and spot
    at_acquisition = Decimal("678000000")
    post_acquisition_profit = Decimal("39600000")

    loss = at_acquisition * (1 / spot - 1 / closing) + post_acquisition_profit * (
        1 / average - 1 / closing
    )

    assert india.difference.amount.quantize(CENT) == loss.quantize(CENT)


def test_translated_lines_keep_their_rate_rows() -> None:
    revenue = next(
        line
        for line in entity(RESULT, "IN").lines
        if line.account == "IN-REV" and line.foreign_amount == Decimal("-642000000.00")
    )

    assert [str(s) for s in revenue.sources][-2:] == [
        "fx_rates.csv:4",
        "fx_rates.csv:9",
    ]
    assert revenue.foreign_currency == "INR"


def test_missing_average_rate_leaves_the_entity_out_with_an_issue(
    data_copy: Path, edit_input
) -> None:
    edit_input(
        "fx_rates.csv",
        "USD,INR,h2_average,83.95,2024-07-01 to 2024-12-31,INR per 1 USD\r\n",
        "",
    )

    result = run(data_copy, DEFAULT_OVERRIDES)

    assert [t.entity.entity_id for t in result.translation.entities] == ["US", "UK"]
    assert [(i.rule, i.action) for i in result.translation.issues] == [
        ("fx.rate_missing", "blocked")
    ]
