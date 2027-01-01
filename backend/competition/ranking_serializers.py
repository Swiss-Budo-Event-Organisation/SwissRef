"""The request and the response of the ranking, see competition.ranking."""

from rest_framework import serializers

from competition.ranking import DEFAULT_PERIOD
from competition.ranking import Period


class RankingQuerySerializer(serializers.Serializer):
    """The query parameters of the ranking."""

    period = serializers.ChoiceField(choices=list(Period), default=DEFAULT_PERIOD)
    category = serializers.ListField(
        child=serializers.IntegerField(min_value=1), default=list, max_length=100
    )

    def validate_period(self, value: str) -> Period:
        """Give the period as a Period."""
        return Period(value)


class RankedCategorySerializer(serializers.Serializer):
    """The one category of an event of the ranking."""

    id = serializers.IntegerField()
    name = serializers.CharField()


class RankedEventSerializer(serializers.Serializer):
    """An event with at least one grade in the ranking."""

    id = serializers.IntegerField()
    name = serializers.CharField()
    start = serializers.DateTimeField()
    category = RankedCategorySerializer(allow_null=True)


class RankingSerializer(serializers.Serializer):
    """A referee of the ranking."""

    position = serializers.IntegerField()
    referee = serializers.IntegerField()
    name = serializers.CharField()
    events = serializers.IntegerField()
    average = serializers.DecimalField(max_digits=3, decimal_places=1, allow_null=True)


class DetailedRankingSerializer(RankingSerializer):
    """A referee of the ranking with their grade at each event, by its id."""

    grades = serializers.DictField(
        child=serializers.DecimalField(max_digits=4, decimal_places=2)
    )
