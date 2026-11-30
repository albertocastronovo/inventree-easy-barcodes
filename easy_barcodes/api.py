"""API endpoints for the EasyBarcodes plugin.

Served below /plugin/easy-barcodes/ (requires the ENABLE_PLUGINS_URL global setting).
Permissions use InvenTree's default DRF permission classes, which derive the
required role from the queryset model:
- stock items: 'stock' view / change
- stock locations: 'stock_location' view / change
"""

from django.db.models import Q

from InvenTree.helpers import str2bool
from InvenTree.mixins import RetrieveUpdateAPI
from stock.api import StockList, StockLocationList
from stock.models import StockItem, StockLocation

from . import serializers


class HasBarcodeFilterMixin:
    """Read-only list endpoint with an extra 'has_barcode=true|false' query parameter."""

    http_method_names = ['get', 'head', 'options']

    def filter_queryset(self, queryset):
        """Apply the extra 'has_barcode' filter."""
        queryset = super().filter_queryset(queryset)

        has_barcode = self.request.query_params.get('has_barcode', None)

        if has_barcode not in [None, '']:
            no_barcode = Q(barcode_hash='') | Q(barcode_hash__isnull=True)

            if str2bool(has_barcode):
                queryset = queryset.exclude(no_barcode)
            else:
                queryset = queryset.filter(no_barcode)

        return queryset


# --- Stock items ---


class StockItemBarcodeDetail(RetrieveUpdateAPI):
    """GET / PATCH the custom barcode of a single stock item."""

    queryset = StockItem.objects.all()
    serializer_class = serializers.StockItemBarcodeSerializer


class StockItemBarcodeList(HasBarcodeFilterMixin, StockList):
    """Read-only stock item list which also returns (and searches) the custom barcode.

    Reuses the core StockList endpoint, so all of its filters, ordering,
    pagination and permissions apply unchanged.
    """

    serializer_class = serializers.StockItemWithBarcodeSerializer

    search_fields = [*StockList.search_fields, 'barcode_data']

    ordering_fields = [*StockList.ordering_fields, 'barcode_data']


# --- Stock locations ---


class StockLocationBarcodeDetail(RetrieveUpdateAPI):
    """GET / PATCH the custom barcode of a single stock location."""

    queryset = StockLocation.objects.all()
    serializer_class = serializers.StockLocationBarcodeSerializer


class StockLocationBarcodeList(HasBarcodeFilterMixin, StockLocationList):
    """Read-only stock location list which also returns (and searches) the custom barcode.

    Reuses the core StockLocationList endpoint (parent / cascade / ... filters).
    """

    serializer_class = serializers.StockLocationWithBarcodeSerializer

    search_fields = [*StockLocationList.search_fields, 'barcode_data']

    ordering_fields = [*StockLocationList.ordering_fields, 'barcode_data']
