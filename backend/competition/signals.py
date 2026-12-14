from django.db.models.signals import post_save
from django.db.models.signals import pre_save
from django.dispatch import receiver

from .groups import create_category_groups
from .groups import rename_category_groups
from .models import CompetitionCategory


@receiver(pre_save, sender=CompetitionCategory)
def remember_category_name(sender, instance, raw=False, **kwargs):
    """Keep the stored name so that post_save can detect a rename."""
    instance._previous_name = None
    if raw or instance.pk is None:
        return
    instance._previous_name = (
        sender.objects.filter(pk=instance.pk).values_list("name", flat=True).first()
    )


@receiver(post_save, sender=CompetitionCategory)
def sync_category_groups(sender, instance, created, raw=False, **kwargs):
    """Create or rename the groups of a category.

    Every new category gets its member, admin and observer group, and these
    groups are renamed when the category is renamed.

    Args:
        sender: The category model.
        instance: The saved category.
        created: Whether it was just created.
        raw: Whether it is loaded from a fixture.
        **kwargs: Other arguments of the signal.
    """
    if raw:
        return
    if created:
        create_category_groups(instance)
        return
    previous = getattr(instance, "_previous_name", None)
    if previous is not None and previous != instance.name:
        rename_category_groups(instance, previous)
