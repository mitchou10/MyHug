import pytest

from myhug import Column, Failed, InvalidResult, Item, Preannotator
from tests.test_preannotator_examples import load


class Describer(Preannotator):
    name = "ada/describer"
    task_types = ("column_schema",)

    def __init__(self, make):
        self.make = make

    def predict(self, task, items):
        return [self.make(task, item) for item in items]


def trial(make, *columns, labels=("feature", "target")):
    p = Describer(make)
    return p.dry_run(p.task("column_schema", labels), list(columns))


def test_a_column_is_described_with_its_name_and_the_role_by_name() -> None:
    got = trial(
        lambda t, i: t.column(i, type="amount", role="feature", unit="EUR", formats=["0.00"], description="Rent"),
        Column("price", "double", values=("300", "150")),
    )[0]
    assert got.payload["column"] == {
        "name": "price", "value_type": "amount", "formats": ["0.00"], "unit": "EUR",
        "description": "Rent", "role_label_id": "label:feature",
    }  # fmt: skip


def test_what_the_platform_would_refuse_is_told_before_sending() -> None:
    with pytest.raises(InvalidResult, match="one of: text, date"):
        trial(lambda t, i: t.column(i, type="colour"), Column("a"))
    with pytest.raises(InvalidResult, match="at most 20 formats"):
        trial(lambda t, i: t.column(i, formats=["x"] * 21), Column("a"))
    with pytest.raises(ValueError, match="no label"):
        trial(lambda t, i: t.column(i, role="nobody"), Column("a"))
    with pytest.raises(ValueError, match="not a column"):
        trial(lambda t, i: t.column(Item(ref="x")), Column("a"))
    other = Describer(lambda t, i: t.column(Item(ref="y", column=Column("b"))))
    with pytest.raises(InvalidResult, match="of the column 'a'"):
        other.dry_run(other.task("column_schema"), [Column("a")])


def test_the_example_guesses_the_type_of_a_column_from_its_values() -> None:
    columns = load("describe_columns").Columns()
    task = columns.task("column_schema")
    got = columns.dry_run(
        task,
        [
            Column("day", values=("2024-01-02", "2024-02-03")),
            Column("id", values=("1", "2")),
            Column("city", values=("Paris",)),
            Column("empty"),
        ],
    )
    assert [r.payload.get("column", {}).get("value_type") for r in got] == ["date", "identifier", "text", None]
    assert got[3].error == "The column has no value to read" and Failed("x").error == "x"
