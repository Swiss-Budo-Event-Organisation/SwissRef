"""
What the expense endpoints accept (see competition.expense_sheet): the
sheet of all referees, which the head referees and admins save, and the
own row of a referee. Amounts are francs with two decimals, never negative;
empty (null) clears an amount.
"""

from django.utils.translation import gettext as _
from rest_framework import serializers

from competition.models import Expense

AMOUNT = {
    "max_digits": 8,
    "decimal_places": 2,
    "min_value": 0,
    "allow_null": True,
    "required": False,
}


def valid_iban(value: str) -> bool:
    """Check an IBAN by its length and checksum (ISO 13616, mod 97).

    Args:
        value: The IBAN, with or without spaces.

    Returns:
        True if it is valid.
    """
    iban = value.replace(" ", "").upper()
    if not 15 <= len(iban) <= 34 or not iban.isalnum():
        return False
    moved = iban[4:] + iban[:4]
    digits = "".join(str(int(c, 36)) for c in moved)
    return int(digits) % 97 == 1


class DayAmountSerializer(serializers.Serializer):
    """The amount of one competition day; null removes it."""

    competition = serializers.IntegerField()
    amount = serializers.DecimalField(**AMOUNT)


class AmountsSerializer(serializers.Serializer):
    """The amounts of a row: three costs and the days."""

    travel = serializers.DecimalField(**AMOUNT)
    meals = serializers.DecimalField(**AMOUNT)
    accommodation = serializers.DecimalField(**AMOUNT)
    days = DayAmountSerializer(many=True, required=False)

    def validate_days(self, days: list[dict]) -> list[dict]:
        """Refuse a day given twice."""
        ids = [d["competition"] for d in days]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(_("A day is given twice."))
        return days


class SheetRowSerializer(AmountsSerializer):
    """The row of one referee on the sheet."""

    referee = serializers.IntegerField()


class SheetSerializer(serializers.Serializer):
    """The sheet of an event: the rows and the split."""

    rows = SheetRowSerializer(many=True)
    split = serializers.IntegerField(min_value=2, allow_null=True, required=False)

    def validate_rows(self, rows: list[dict]) -> list[dict]:
        """Refuse a referee given twice."""
        ids = [r["referee"] for r in rows]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(_("A referee is given twice."))
        return rows


class RequestSerializer(serializers.Serializer):
    """The request to confirm: for whom, which fields are locked, the IBAN."""

    referees = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, required=False
    )
    all = serializers.BooleanField(default=False)
    locked_fields = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    ask_iban = serializers.BooleanField(default=False)

    def validate_locked_fields(self, names: list[str]) -> list[str]:
        """Allow the three costs and days as `day:<competition id>`."""
        for name in names:
            day = name.removeprefix("day:")
            if name not in Expense.AMOUNT_FIELDS and not (
                name.startswith("day:") and day.isdigit()
            ):
                raise serializers.ValidationError(
                    _("Unknown field: %(name)s") % {"name": name}
                )
        return names

    def validate(self, attrs: dict) -> dict:
        """Ask for the referees or for all, one of them."""
        if bool(attrs.get("referees")) == attrs["all"]:
            raise serializers.ValidationError(_("Give either referees or all."))
        return attrs


class OwnSerializer(AmountsSerializer):
    """What a referee saves of their own row, with the IBAN if asked for."""

    iban = serializers.CharField(max_length=34, required=False, allow_blank=False)

    def validate_iban(self, value: str) -> str:
        """Check the IBAN and write it without spaces in groups of four."""
        if not valid_iban(value):
            raise serializers.ValidationError(_("This is not a valid IBAN."))
        compact = value.replace(" ", "").upper()
        return " ".join(compact[i : i + 4] for i in range(0, len(compact), 4))
