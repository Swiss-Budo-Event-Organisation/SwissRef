from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from helper.models import Address
from helper.models import Location


def public_address(address: Address | None) -> Address | None:
    """Validate that the address is not a referee's personal address."""
    if address is not None and address.is_personal:
        raise serializers.ValidationError(_("This is a personal address."))
    return address


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ["id", "street", "house_number", "area_code", "city", "country"]


class NewAddressSerializer(AddressSerializer):
    """
    A new address. A personal one becomes the requester's own address,
    replacing their previous one; any other is public.
    """

    personal = serializers.BooleanField(default=True, write_only=True)

    class Meta(AddressSerializer.Meta):
        fields = [*AddressSerializer.Meta.fields, "personal"]


class LocationSerializer(serializers.ModelSerializer):
    """
    A location, for reading only. New locations are created with an event
    (see NewLocationSerializer).
    """

    class Meta:
        model = Location
        fields = ["id", "name", "description", "address"]
        read_only_fields = fields


class NewLocationSerializer(serializers.ModelSerializer):
    """
    A new location with its new address, entered in the event form (see
    competition.serializers.EventFormSerializer).
    """

    address = AddressSerializer()

    class Meta:
        model = Location
        fields = ["name", "description", "address"]
        extra_kwargs = {"description": {"required": False, "allow_blank": True}}
