from rest_framework import serializers


class CalendarFeedSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
