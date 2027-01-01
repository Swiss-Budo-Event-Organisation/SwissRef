"""
Groups belonging to a competition category.

Every category has four groups: one with the category's name for its
members (it grants the permission to apply), one with the suffix "Admin" for
those managing its competitions, one with the suffix "Observer" for those who
may view them and one with the suffix "Viewer" for those who may only read the
applications, invitations and attendance. The viewer group grants no
permissions: being in it is all it takes (see
competition.backends.is_category_viewer).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.db.models import Q

if TYPE_CHECKING:
    from competition.models import CompetitionCategory

ADMIN_SUFFIX = "Admin"
OBSERVER_SUFFIX = "Observer"
VIEWER_SUFFIX = "Viewer"

# Permissions both admin and observer groups grant: they write e-mails to
# users (see competition.mailing).
COMMON_PERMISSIONS = [("accounts", "send_email")]

# Permission the member groups of the categories grant: their members may
# apply for the competitions of the category (see competition.applications).
MEMBER_PERMISSIONS = [("competition", "apply_competition")]

# Models admins manage (full CRUD) and observers may view.
MANAGED_MODELS = {
    "competition": [
        "event",
        "competition",
        "competitioncategory",
        "accommodation",
        "application",
        "invitation",
    ],
    # Addresses of locations, accommodations and examinations (see
    # helper.models.Address); personal addresses are protected separately.
    "helper": ["address"],
}
# Models admins and observers may view only.
VIEW_ONLY_MODELS = {
    "referee": ["referee", "refereelicense", "examination"],
}
# Permissions only observer groups grant: their members enter grades, and
# admins and head referees only if they are observers too (see
# competition.grades).
OBSERVER_ONLY_PERMISSIONS = [
    ("competition", "view_grade"),
    ("competition", "change_grade"),
]
# Admins must not edit categories, as that would let them change which group
# administers a category.
CATEGORY_PERMISSIONS = [
    "add_competitioncategory",
    "change_competitioncategory",
    "delete_competitioncategory",
]


def group_names(name: str) -> tuple[str, str, str, str]:
    """Names of the member, admin, observer and viewer group of a category."""
    return (
        name,
        f"{name} {ADMIN_SUFFIX}",
        f"{name} {OBSERVER_SUFFIX}",
        f"{name} {VIEWER_SUFFIX}",
    )


def _codenames(
    models: dict[str, Iterable[str]], actions: Iterable[str]
) -> list[tuple[str, str]]:
    """List the permissions to grant as pairs of app label and codename.

    Args:
        models: The model names by app label.
        actions: The actions, such as "view".

    Returns:
        One pair for each model and action.
    """
    return [
        (app_label, f"{action}_{model}")
        for app_label, model_list in models.items()
        for model in model_list
        for action in actions
    ]


def member_codenames() -> list[tuple[str, str]]:
    """App label and codename of each permission of a member group."""
    return list(MEMBER_PERMISSIONS)


def admin_codenames() -> list[tuple[str, str]]:
    """App label and codename of each permission of an admin group."""
    managed = _codenames(MANAGED_MODELS, ["add", "change", "delete", "view"])
    return (
        [
            (app_label, codename)
            for app_label, codename in managed
            if codename not in CATEGORY_PERMISSIONS
        ]
        + _codenames(VIEW_ONLY_MODELS, ["view"])
        + COMMON_PERMISSIONS
    )


def observer_codenames() -> list[tuple[str, str]]:
    """App label and codename of each permission of an observer group."""
    return (
        _codenames(MANAGED_MODELS, ["view"])
        + _codenames(VIEW_ONLY_MODELS, ["view"])
        + OBSERVER_ONLY_PERMISSIONS
        + COMMON_PERMISSIONS
    )


def permissions_query(codenames: list[tuple[str, str]]) -> Q:
    """Filter for the permissions given as (app label, codename)."""
    query = Q(pk__in=[])
    for app_label, codename in codenames:
        query |= Q(content_type__app_label=app_label, codename=codename)
    return query


# The system administrators' group acts in every category: it holds the model
# permissions on events and competitions, which the permission to act in all
# categories extends to every category (see competition.backends), the
# permissions to act beyond the categories, and the addresses. Staff members
# were added to it by a migration and are added by hand since; being staff
# alone grants nothing.
SYSTEM_ADMIN_GROUP = "System Administrators"
SYSTEM_ADMIN_PERMISSIONS = [
    *_codenames(
        {"competition": ["event", "competition"]}, ["add", "change", "delete", "view"]
    ),
    *_codenames({"helper": ["address"]}, ["add", "change", "delete"]),
    ("competition", "manage_all_categories"),
    ("competition", "invite_any_competition"),
    ("competition", "grade_all_events"),
    ("competition", "edit_locked_records"),
    ("competition", "purge_application"),
]


def create_category_groups(category: CompetitionCategory) -> None:
    """Create the four groups of a category and link them to it.

    Nothing is created if the category already has groups assigned.

    Args:
        category: The category.
    """
    member_name, admin_name, observer_name, viewer_name = group_names(category.name)

    changes = {}
    if category.members_id is None:
        member, created = Group.objects.get_or_create(name=member_name)
        if created:
            member.permissions.add(
                *Permission.objects.filter(permissions_query(member_codenames()))
            )
        changes["members"] = member
    if category.admins_id is None:
        admin, created = Group.objects.get_or_create(name=admin_name)
        if created:
            admin.permissions.add(
                *Permission.objects.filter(permissions_query(admin_codenames()))
            )
        changes["admins"] = admin
    if category.observers_id is None:
        observer, created = Group.objects.get_or_create(name=observer_name)
        if created:
            observer.permissions.add(
                *Permission.objects.filter(permissions_query(observer_codenames()))
            )
        changes["observers"] = observer
    if category.viewers_id is None:
        changes["viewers"], _ = Group.objects.get_or_create(name=viewer_name)

    if changes:
        # update() instead of save() so that post_save is not sent again.
        type(category).objects.filter(pk=category.pk).update(**changes)
        for field, group in changes.items():
            setattr(category, field, group)


def rename_category_groups(category: CompetitionCategory, old_name: str) -> None:
    """Rename the groups of a category after the category was renamed.

    The linked groups are renamed only while they still carry the default
    name for the old category name, so groups assigned by hand keep their
    names. A group is also left alone if a group with the new name exists
    already.

    Args:
        category: The renamed category.
        old_name: The name it had before.
    """
    old_names = group_names(old_name)
    new_names = group_names(category.name)
    linked = [
        category.members_id,
        category.admins_id,
        category.observers_id,
        category.viewers_id,
    ]
    for old, new, linked_id in zip(old_names, new_names, linked, strict=True):
        if linked_id is None or Group.objects.filter(name=new).exists():
            continue
        Group.objects.filter(name=old, pk=linked_id).update(name=new)
