from django.conf import settings
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from push.models import Notification
from push.models import PushSubscription
from push.notify import enabled
from push.serializers import ChosenNotificationsSerializer
from push.serializers import NotificationSerializer
from push.serializers import PushSubscriptionSerializer


class PushKeyView(APIView):
    """
    The public key browsers subscribe with; empty while push notifications
    are off on the server.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Give the public key to subscribe with.

        Args:
            request: The current request.

        Returns:
            The key, empty if push notifications are not set up.
        """
        return Response({"public_key": settings.VAPID_PUBLIC_KEY if enabled() else ""})


class PushSubscriptionView(APIView):
    """
    Turn push notifications on for the device the request comes from (POST),
    or off again (DELETE, with the endpoint). A device belongs to the user
    who turned them on there last.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        """Save the browser's push subscription for the user.

        Args:
            request: The current request, with the endpoint and keys.

        Returns:
            201 for a new subscription, 200 for a known one, 400 if push
            notifications are not set up.
        """
        if not enabled():
            return Response(
                {"detail": _("Push notifications are not available.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = PushSubscriptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        _subscription, created = PushSubscription.objects.update_or_create(
            endpoint=data["endpoint"],
            defaults={
                "user": request.user,
                "p256dh": data["keys"]["p256dh"],
                "auth": data["keys"]["auth"],
                "user_agent": request.headers.get("User-Agent", "")[:300],
            },
        )
        return Response(
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )

    def delete(self, request: Request) -> Response:
        """Delete the user's subscription of the endpoint.

        Args:
            request: The current request, with the endpoint.

        Returns:
            204, also if there was none.
        """
        PushSubscription.objects.filter(
            user=request.user, endpoint=str(request.data.get("endpoint", ""))
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class NotificationsView(APIView):
    """
    The kinds of notification the user may choose on the channel (`push` or
    `email`) and whether they chose them (GET), or the keys of those they
    choose now (PUT); the others of the channel are switched off. Push
    notifications go to every device the user turned them on for, e-mails
    to their address.
    """

    permission_classes = [IsAuthenticated]

    def channel(self) -> str:
        """Read the channel from the URL.

        Returns:
            The channel.

        Raises:
            NotFound: If it is not a channel of notifications.
        """
        channel = self.kwargs["channel"]
        if channel not in Notification.Channel.values:
            raise NotFound()
        return channel

    def listing(self, user: User) -> list[dict]:
        """List the notifications the user may choose on the channel.

        Args:
            user: The user.

        Returns:
            The kinds, each with whether the user subscribed.
        """
        chosen = set(user.notifications.values_list("pk", flat=True))
        return NotificationSerializer(
            [
                {
                    "key": kind.key,
                    "name": kind.name,
                    "description": kind.description,
                    "subscribed": kind.pk in chosen,
                }
                for kind in Notification.offered_to(user, self.channel())
            ],
            many=True,
        ).data

    def get(self, request: Request, channel: str) -> Response:
        """Show the notifications of the channel and the user's choice.

        Args:
            request: The current request.
            channel: The channel from the URL.

        Returns:
            The listing.
        """
        return Response(self.listing(request.user))

    def put(self, request: Request, channel: str) -> Response:
        """Set the notifications the user chooses on the channel.

        The others of the channel are switched off.

        Args:
            request: The current request, with the keys of the chosen ones.
            channel: The channel from the URL.

        Returns:
            The listing after the change, or 400 for keys that cannot be chosen.
        """
        serializer = ChosenNotificationsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        keys = set(serializer.validated_data["subscribed"])
        offered = {
            kind.key: kind
            for kind in Notification.offered_to(request.user, self.channel())
        }
        unknown = sorted(keys - offered.keys())
        if unknown:
            return Response(
                {
                    "subscribed": [
                        _("These notifications can't be chosen: %(keys)s.")
                        % {"keys": ", ".join(unknown)}
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.notifications.remove(
            *[kind for key, kind in offered.items() if key not in keys]
        )
        request.user.notifications.add(*[offered[key] for key in keys])
        return Response(self.listing(request.user))
