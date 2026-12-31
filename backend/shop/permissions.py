"""Who may do what with the catalogue of the shop."""

from rest_framework.permissions import DjangoModelPermissions


class CataloguePermissions(DjangoModelPermissions):
    """
    The model permissions for every method: unlike DRF's own class, reading
    needs the permission to view.
    """

    perms_map = {
        **DjangoModelPermissions.perms_map,
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
    }
