"""Shared season, film collection and single subtitle operations."""

from .collection_import import ImportOperations
from .delivery import DeliveryOperations


class CollectionOperations(ImportOperations, DeliveryOperations):
    """Public operations composed into ProjectService."""
