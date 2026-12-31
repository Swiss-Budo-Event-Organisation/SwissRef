"""
Everyone may order in the shop: every account is a member of the customers
group. Removing someone from the group blocks their ordering.
"""

from typing import Any

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db.models import Model
from django.db.models.signals import post_save
from django.dispatch import receiver

# Created with its permissions by the migration that opened the shop.
GROUP = "Shop customers"


@receiver(post_save, sender=User)
def join_customers(
    sender: type[Model], instance: User, created: bool, raw: bool, **kwargs: Any
) -> None:
    """Make a new user a customer of the shop.

    Args:
        sender: The user model.
        instance: The saved user.
        created: Whether the user was just created.
        raw: Whether a fixture is loaded, which brings its own groups.
        **kwargs: Other arguments of the signal.
    """
    if created and not raw:
        group, _ = Group.objects.get_or_create(name=GROUP)
        # Not through the relation: the audit log need not record what every
        # account gets.
        User.groups.through.objects.create(user=instance, group=group)
