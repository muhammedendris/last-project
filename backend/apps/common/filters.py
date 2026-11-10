"""Filter shared parent IDs without consulting a tenant-private choice list."""
from django_filters import rest_framework as filters


class SharedParentFilterSet(filters.FilterSet):
    @classmethod
    def filter_for_lookup(cls, field, lookup_type):
        related_model = getattr(field, "related_model", None)
        if (lookup_type == "exact" and related_model is not None
                and related_model._meta.label_lower in {"projects.project", "bidding.bid"}):
            # The view's authorized queryset remains the source of access control.
            # A collaborator may select a client-owned project or tender, while
            # an unrelated ID can only narrow that queryset to no results.
            return filters.NumberFilter, {}
        return super().filter_for_lookup(field, lookup_type)


class SharedParentFilterBackend(filters.DjangoFilterBackend):
    filterset_base = SharedParentFilterSet
