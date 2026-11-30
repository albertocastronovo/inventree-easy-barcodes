"""EasyBarcodes plugin: show and edit custom (third-party) barcodes of stock items and locations."""

from typing import Optional

from plugin import InvenTreePlugin
from plugin.mixins import UrlsMixin, UserInterfaceMixin

from . import PLUGIN_VERSION

# Maximum number of characters of the barcode shown on the header button
TITLE_MAX_LENGTH = 40

# Supported models: page model type -> URL path segment, permission role, label
MODELS = {
    'stockitem': {'path': 'stock', 'role': 'stock', 'label': 'stock item'},
    'stocklocation': {
        'path': 'location',
        'role': 'stock_location',
        'label': 'stock location',
    },
}


def display_barcode(barcode: str, max_length: int = TITLE_MAX_LENGTH) -> str:
    """Make barcode data printable and short enough to show on a button.

    Control characters (e.g. the GS separators in distributor DataMatrix codes)
    are replaced by their visible Unicode "control picture" (e.g. '␝').
    """
    text = ''.join(
        chr(0x2400 + ord(c)) if ord(c) < 0x20 else ('␡' if ord(c) == 0x7F else c)
        for c in barcode
    )

    if len(text) > max_length:
        text = text[: max_length - 1] + '…'

    return text


def parse_pk(value) -> Optional[int]:
    """Parse a primary key from a query parameter, returning None if invalid."""
    try:
        pk = int(value)
    except (TypeError, ValueError):
        return None

    return pk if pk > 0 else None


def get_model_class(model_type: str):
    """Return the model class for a supported model type."""
    from stock.models import StockItem, StockLocation

    return {'stockitem': StockItem, 'stocklocation': StockLocation}[model_type]


class EasyBarcodesPlugin(UserInterfaceMixin, UrlsMixin, InvenTreePlugin):
    """Show and edit custom (third-party) barcodes of stock items and stock locations."""

    TITLE = 'Easy Barcodes'
    NAME = 'EasyBarcodes'
    SLUG = 'easy-barcodes'
    DESCRIPTION = 'Show and edit custom (third-party) barcodes of stock items and stock locations'
    VERSION = PLUGIN_VERSION
    AUTHOR = 'albertocastronovo'
    LICENSE = 'MIT'

    MIN_VERSION = '1.7.0'

    def setup_urls(self):
        """API endpoints, served below /plugin/easy-barcodes/."""
        from django.urls import path

        from . import api

        return [
            path(
                'stock/<int:pk>/barcode/',
                api.StockItemBarcodeDetail.as_view(),
                name='stock-item-barcode',
            ),
            path('stock/', api.StockItemBarcodeList.as_view(), name='stock-item-list'),
            path(
                'location/<int:pk>/barcode/',
                api.StockLocationBarcodeDetail.as_view(),
                name='stock-location-barcode',
            ),
            path(
                'location/',
                api.StockLocationBarcodeList.as_view(),
                name='stock-location-list',
            ),
        ]

    def list_url(self, model_type: str) -> str:
        """URL of the list endpoint for a model type."""
        return f'/{self.base_url}{MODELS[model_type]["path"]}/'

    def barcode_url(self, model_type: str, pk: int) -> str:
        """URL of the barcode endpoint for an object."""
        return f'{self.list_url(model_type)}{pk}/barcode/'

    def get_ui_primary_actions(self, request, context: dict, **kwargs):
        """Header button on stock item / location pages, labelled with the custom barcode."""
        from users.permissions import check_user_role

        model_type = context.get('target_model')

        if model_type not in MODELS:
            return []

        pk = parse_pk(context.get('target_id'))
        user = getattr(request, 'user', None)
        role = MODELS[model_type]['role']

        if pk is None or not check_user_role(user, role, 'view'):
            return []

        obj = (
            get_model_class(model_type)
            .objects.filter(pk=pk)
            .only('pk', 'barcode_data')
            .first()
        )

        if obj is None:
            return []

        barcode = obj.barcode_data or ''
        can_edit = check_user_role(user, role, 'change')

        if barcode:
            title = display_barcode(barcode)
            options = {}
        else:
            title = 'Link barcode' if can_edit else 'No barcode'
            options = {'color': 'gray'}

        return [
            {
                'key': 'easy-barcode',
                'title': title,
                'description': f'Custom barcode linked to this {MODELS[model_type]["label"]}',
                'icon': 'ti:barcode:outline',
                'options': options,
                'context': {
                    'model': model_type,
                    'pk': pk,
                    'barcode': barcode,
                    'url': self.barcode_url(model_type, pk),
                    'can_edit': can_edit,
                },
                'source': self.plugin_static_file('BarcodeAction.js:getFeature'),
            }
        ]

    def get_ui_panels(self, request, context: dict, **kwargs):
        """'Barcodes' tab on stock location pages (including the top-level index).

        It shows the stock items and the sublocations below the location,
        each with a clickable Barcode column.
        """
        from users.permissions import check_user_role

        if context.get('target_model') != 'stocklocation':
            return []

        user = getattr(request, 'user', None)

        tables = {}

        for model_type, info in MODELS.items():
            if check_user_role(user, info['role'], 'view'):
                tables[model_type] = {
                    'list_url': self.list_url(model_type),
                    'can_edit': check_user_role(user, info['role'], 'change'),
                }

        if not tables:
            return []

        return [
            {
                'key': 'easy-barcodes',
                'title': 'Barcodes',
                'description': 'Stock items and sublocations with their custom barcodes',
                'icon': 'ti:barcode:outline',
                'context': {
                    'location': parse_pk(context.get('target_id')),
                    'tables': tables,
                },
                'source': self.plugin_static_file('BarcodeTablePanel.js:renderPanel'),
            }
        ]
