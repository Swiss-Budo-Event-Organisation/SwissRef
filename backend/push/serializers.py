from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from push.endpoints import is_allowed


class KeysSerializer(serializers.Serializer):
    p256dh = serializers.CharField(max_length=200)
    auth = serializers.CharField(max_length=100)


class PushSubscriptionSerializer(serializers.Serializer):
    """A subscription as the browser gives it (PushSubscription.toJSON())."""

    endpoint = serializers.URLField(max_length=1000)
    keys = KeysSerializer()

    def validate_endpoint(self, endpoint: str) -> str:
        """Check that the endpoint belongs to a known push service, over https.

        Args:
            endpoint: The endpoint of the subscription.

        Returns:
            The endpoint.

        Raises:
            ValidationError: If the endpoint is not an https URL of a push service.
        """
        if not endpoint.startswith("https://"):
            raise serializers.ValidationError(
                _("Push services are reached over https.")
            )
        if not is_allowed(endpoint):
            raise serializers.ValidationError(_("This is not a known push service."))
        return endpoint


class NotificationSerializer(serializers.Serializer):
    """A kind of notification the user may choose, and whether they did."""

    key = serializers.SlugField()
    name = serializers.CharField()
    description = serializers.CharField()
    subscribed = serializers.BooleanField()


class ChosenNotificationsSerializer(serializers.Serializer):
    """The keys of the kinds the user chooses; all others are switched off."""

    subscribed = serializers.ListField(child=serializers.SlugField(), allow_empty=True)
