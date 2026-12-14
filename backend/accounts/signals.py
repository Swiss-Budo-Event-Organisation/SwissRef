from typing import Any

from django.contrib.auth.models import User
from django.db.models import Model
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from referee.models import Referee

from .models import Account


@receiver(post_save, sender=User)
def set_up_user(
    sender: type[Model], instance: User, created: bool, **kwargs: Any
) -> None:
    """Give every new user an account and a referee profile.

    Users created active (by staff, in the admin or on the command line)
    count as approved and onboarded; registrations start inactive.

    Args:
        sender: The user model.
        instance: The saved user.
        created: Whether the user was just created.
        **kwargs: Other arguments of the signal.
    """
    if created:
        Referee.objects.get_or_create(user=instance)
        Account.objects.get_or_create(
            user=instance,
            defaults={
                "approved": timezone.now() if instance.is_active else None,
                "onboarded": instance.is_active,
            },
        )
