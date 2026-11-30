"""Serializers for the EasyBarcodes plugin."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied as DRFPermissionDenied

from InvenTree.helpers import hash_barcode
from plugin.registry import registry
from stock.models import StockItem, StockLocation
from stock.serializers import LocationSerializer, StockItemSerializer

# Both models share the barcode fields from InvenTreeBarcodeMixin
BARCODE_MAX_LENGTH = StockItem._meta.get_field('barcode_data').max_length


# ---------------------------------------------------------------------------
# List serializers: the core serializers, plus the (read-only) barcode data
# ---------------------------------------------------------------------------


class StockItemWithBarcodeSerializer(StockItemSerializer):
    """The core StockItem serializer, plus the custom barcode data."""

    class Meta(StockItemSerializer.Meta):
        """Metaclass options."""

        fields = [*StockItemSerializer.Meta.fields, 'barcode_data']
        read_only_fields = [*StockItemSerializer.Meta.read_only_fields, 'barcode_data']

    barcode_data = serializers.CharField(read_only=True, label=_('Barcode'))


class StockLocationWithBarcodeSerializer(LocationSerializer):
    """The core StockLocation serializer, plus the custom barcode data."""

    class Meta(LocationSerializer.Meta):
        """Metaclass options."""

        fields = [*LocationSerializer.Meta.fields, 'barcode_data']
        read_only_fields = [*LocationSerializer.Meta.read_only_fields, 'barcode_data']

    barcode_data = serializers.CharField(read_only=True, label=_('Barcode'))


# ---------------------------------------------------------------------------
# Edit serializers: view / link / replace / unlink a single object's barcode
# ---------------------------------------------------------------------------


def barcode_field(help_text):
    """The editable 'barcode' field (maps to the model's barcode_data)."""
    return serializers.CharField(
        source='barcode_data',
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        max_length=BARCODE_MAX_LENGTH,
        label=_('Barcode'),
        help_text=help_text,
    )


class BarcodeEditSerializer(serializers.ModelSerializer):
    """View / edit the custom barcode linked to a single object.

    - Empty value: unlink the barcode
    - Same value as now: no-op
    - New value: link it (replacing any existing one), after the same
      "is this barcode already in use?" checks as the core /api/barcode/link/ endpoint

    Subclasses set Meta.model and declare the 'barcode' field.
    """

    class Meta:
        """Metaclass options."""

        fields = ['pk', 'barcode']
        read_only_fields = ['pk']

    def _check_not_in_use(self, barcode: str):
        """Raise a validation error if the barcode already resolves to any database object.

        Mirrors BarcodeAssign.handle_barcode in plugin/base/barcodes/api.py:
        only the built-in 'inventreebarcode' plugin is consulted, which matches
        InvenTree's own barcode formats and any linked (third-party) barcode hash,
        across all models (stock items, locations, parts, ...).
        """
        barcode_plugin = registry.get_plugin('inventreebarcode')

        if not barcode_plugin:
            return

        request = self.context.get('request')
        user = getattr(request, 'user', None)

        try:
            result = barcode_plugin.scan(barcode, user=user)
        except (DjangoPermissionDenied, DRFPermissionDenied):
            # Matches an object the user is not allowed to see - still "in use"
            raise serializers.ValidationError({
                'barcode': _('Barcode matches existing item')
            })

        if result is None:
            return

        # Describe the match, e.g. "stocklocation #12", to help find the conflicting object
        match = ''
        for key, value in result.items():
            if isinstance(value, dict) and 'pk' in value:
                match = f' ({key} #{value["pk"]})'
                break

        raise serializers.ValidationError({
            'barcode': f'{_("Barcode matches existing item")}{match}'
        })

    def update(self, instance, validated_data):
        """Link, replace or unlink the custom barcode."""
        if 'barcode_data' not in validated_data:
            return instance

        barcode = (validated_data['barcode_data'] or '').strip()
        model = self.Meta.model

        with transaction.atomic():
            obj = model.objects.select_for_update().get(pk=instance.pk)

            if not barcode:
                if obj.barcode_hash or obj.barcode_data:
                    obj.unassign_barcode()
                return obj

            barcode_hash = hash_barcode(barcode)

            if barcode_hash == obj.barcode_hash:
                # Same barcode as before: nothing to do
                return obj

            self._check_not_in_use(barcode)

            try:
                obj.assign_barcode(barcode_data=barcode, barcode_hash=barcode_hash)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({'barcode': exc.messages})

        return obj


class StockItemBarcodeSerializer(BarcodeEditSerializer):
    """View / edit the custom barcode of a StockItem."""

    class Meta(BarcodeEditSerializer.Meta):
        """Metaclass options."""

        model = StockItem

    barcode = barcode_field(
        _('Custom barcode linked to this stock item. Leave empty to unlink.')
    )


class StockLocationBarcodeSerializer(BarcodeEditSerializer):
    """View / edit the custom barcode of a StockLocation."""

    class Meta(BarcodeEditSerializer.Meta):
        """Metaclass options."""

        model = StockLocation

    barcode = barcode_field(
        _('Custom barcode linked to this stock location. Leave empty to unlink.')
    )
