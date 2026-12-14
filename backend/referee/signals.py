from django.db.models.signals import post_delete
from django.dispatch import receiver

from helper.models import Address

from .models import Referee


@receiver(post_delete, sender=Referee)
def delete_personal_address(sender, instance, **kwargs):
    """Delete the address of a deleted referee if nothing uses it.

    Args:
        sender: The referee model.
        instance: The deleted referee.
        **kwargs: Other arguments of the signal.
    """
    if instance.address_id is not None:
        Address.objects.delete_unused(instance.address_id)
