"""Tests for the EasyBarcodes plugin.

Run from an InvenTree development environment (with this plugin pip-installed), with
INVENTREE_PLUGINS_ENABLED=1 INVENTREE_PLUGIN_TESTING=1 INVENTREE_PLUGIN_TESTING_SETUP=1:

    invoke dev.test -r easy_barcodes.tests.test_api
"""

from django.test import SimpleTestCase
from django.urls import reverse

from common.models import InvenTreeSetting
from InvenTree.helpers import hash_barcode
from InvenTree.unit_test import InvenTreeAPITestCase
from plugin.registry import registry
from stock.models import StockItem, StockLocation

from easy_barcodes.core import display_barcode, parse_pk

SLUG = 'easy-barcodes'
STOCK_LIST_URL = f'/plugin/{SLUG}/stock/'
LOCATION_LIST_URL = f'/plugin/{SLUG}/location/'


def stock_url(pk: int) -> str:
    """URL of the barcode endpoint for a stock item."""
    return f'/plugin/{SLUG}/stock/{pk}/barcode/'


def location_url(pk: int) -> str:
    """URL of the barcode endpoint for a stock location."""
    return f'/plugin/{SLUG}/location/{pk}/barcode/'


def results(response) -> list:
    """Extract results from a (possibly paginated) list response."""
    data = response.data
    return data['results'] if isinstance(data, dict) else data


class HelperTests(SimpleTestCase):
    """Tests for helper functions which do not need a database."""

    def test_display_barcode(self):
        """Control characters become visible, long values are truncated."""
        self.assertEqual(display_barcode('STOCK_AB12'), 'STOCK_AB12')
        self.assertEqual(display_barcode('[)>\x1e06\x1dP123'), '[)>␞06␝P123')
        self.assertEqual(display_barcode('A' * 50, 10), 'AAAAAAAAA…')
        self.assertEqual(len(display_barcode('A' * 50)), 40)

    def test_parse_pk(self):
        """Primary keys are parsed safely."""
        self.assertEqual(parse_pk('12'), 12)
        self.assertIsNone(parse_pk(None))
        self.assertIsNone(parse_pk('abc'))
        self.assertIsNone(parse_pk('0'))
        self.assertIsNone(parse_pk('-3'))


class EasyBarcodesTestBase(InvenTreeAPITestCase):
    """Common setup for API tests."""

    fixtures = ['category', 'part', 'location', 'stock', 'company', 'supplier_part']
    roles = ['stock.view', 'stock_location.view', 'part.view']

    @classmethod
    def setUpTestData(cls):
        """Activate the plugin and the UI integration."""
        super().setUpTestData()
        InvenTreeSetting.set_setting('ENABLE_PLUGINS_INTERFACE', True, change_user=None)
        InvenTreeSetting.set_setting('ENABLE_PLUGINS_URL', True, change_user=None)

        # Load the registry, activate this plugin, then reload so its URLs are mounted
        registry.reload_plugins(full_reload=True, force_reload=True, collect=True)
        registry.set_plugin_state(SLUG, True)
        registry.reload_plugins(full_reload=True, force_reload=True, collect=True)

    @staticmethod
    def link(model, pk: int, barcode: str):
        """Link a barcode directly via the model."""
        obj = model.objects.get(pk=pk)
        obj.assign_barcode(barcode_data=barcode)
        return obj


class StockItemBarcodeTests(EasyBarcodesTestBase):
    """Tests for GET / PATCH /plugin/easy-barcodes/stock/<pk>/barcode/."""

    def test_plugin_active(self):
        """The plugin is installed and active."""
        plugin = registry.get_plugin(SLUG)
        self.assertIsNotNone(plugin)
        self.assertTrue(plugin.is_active())

    def test_get(self):
        """The current barcode is returned."""
        self.link(StockItem, 1, 'STOCK_AAAA')

        response = self.get(stock_url(1))
        self.assertEqual(response.data, {'pk': 1, 'barcode': 'STOCK_AAAA'})

        response = self.get(stock_url(2))
        self.assertEqual(response.data['barcode'], '')

        self.get(stock_url(99999), expected_code=404)

    def test_edit_requires_change_permission(self):
        """A user with only 'view' permission cannot edit."""
        self.patch(stock_url(1), {'barcode': 'STOCK_NOPE'}, expected_code=403)
        self.assertEqual(StockItem.objects.get(pk=1).barcode_hash, '')

        # Location 'change' permission does not allow editing stock items
        self.assignRole('stock_location.change')
        self.patch(stock_url(1), {'barcode': 'STOCK_NOPE'}, expected_code=403)

    def test_set_replace_unlink(self):
        """Link, replace (without unlinking first), no-op and unlink."""
        self.assignRole('stock.change')

        # Link (whitespace is stripped)
        response = self.patch(stock_url(1), {'barcode': '  STOCK_AB12 '})
        self.assertEqual(response.data['barcode'], 'STOCK_AB12')
        item = StockItem.objects.get(pk=1)
        self.assertEqual(item.barcode_data, 'STOCK_AB12')
        self.assertEqual(item.barcode_hash, hash_barcode('STOCK_AB12'))

        # Replace an existing barcode directly
        response = self.patch(stock_url(1), {'barcode': 'STOCK_CD34'})
        self.assertEqual(response.data['barcode'], 'STOCK_CD34')
        item.refresh_from_db()
        self.assertEqual(item.barcode_hash, hash_barcode('STOCK_CD34'))

        # Same value again: accepted, nothing changes
        response = self.patch(stock_url(1), {'barcode': 'STOCK_CD34'})
        self.assertEqual(response.data['barcode'], 'STOCK_CD34')

        # The core scan endpoint finds the item by its new barcode
        response = self.post(
            reverse('api-barcode-scan'), {'barcode': 'STOCK_CD34'}, expected_code=200
        )
        self.assertEqual(response.data['stockitem']['pk'], 1)

        # No field supplied: nothing changes
        self.patch(stock_url(1), {})
        item.refresh_from_db()
        self.assertEqual(item.barcode_data, 'STOCK_CD34')

        # Empty value: unlink
        response = self.patch(stock_url(1), {'barcode': ''})
        self.assertEqual(response.data['barcode'], '')
        item.refresh_from_db()
        self.assertEqual(item.barcode_data, '')
        self.assertEqual(item.barcode_hash, '')

        # Unlinking an item without a barcode is fine too
        self.patch(stock_url(1), {'barcode': ''})

    def test_duplicates_rejected(self):
        """A barcode already in use elsewhere is rejected, and nothing changes."""
        self.assignRole('stock.change')
        self.link(StockItem, 1, 'STOCK_KEEP')
        self.link(StockItem, 2, 'STOCK_DUPE')
        self.link(StockLocation, 5, 'LOC_DUPE')

        response = self.patch(stock_url(1), {'barcode': 'STOCK_DUPE'}, expected_code=400)
        self.assertIn('stockitem #2', str(response.data['barcode']))

        # A barcode linked to a location cannot be reused for a stock item
        response = self.patch(stock_url(1), {'barcode': 'LOC_DUPE'}, expected_code=400)
        self.assertIn('stocklocation #5', str(response.data['barcode']))

        # InvenTree's own (internal) barcode formats are rejected as well
        self.patch(stock_url(1), {'barcode': '{"stockitem": 521}'}, expected_code=400)
        self.patch(stock_url(1), {'barcode': '{"stocklocation": 7}'}, expected_code=400)

        item = StockItem.objects.get(pk=1)
        self.assertEqual(item.barcode_data, 'STOCK_KEEP')
        self.assertEqual(item.barcode_hash, hash_barcode('STOCK_KEEP'))

    def test_too_long(self):
        """Values longer than the model field are rejected."""
        self.assignRole('stock.change')
        self.patch(stock_url(1), {'barcode': 'X' * 501}, expected_code=400)

    def test_options(self):
        """OPTIONS metadata (used by the frontend form) describes the field."""
        self.assignRole('stock.change')
        response = self.options(stock_url(1))
        field = response.data['actions']['PUT']['barcode']
        self.assertEqual(field['type'], 'string')
        self.assertFalse(field['required'])
        self.assertIn('stock item', str(field['help_text']))


class StockLocationBarcodeTests(EasyBarcodesTestBase):
    """Tests for GET / PATCH /plugin/easy-barcodes/location/<pk>/barcode/."""

    def test_get(self):
        """The current barcode is returned."""
        self.link(StockLocation, 4, 'LOC_AB12')

        response = self.get(location_url(4))
        self.assertEqual(response.data, {'pk': 4, 'barcode': 'LOC_AB12'})

        response = self.get(location_url(5))
        self.assertEqual(response.data['barcode'], '')

        self.get(location_url(99999), expected_code=404)

    def test_edit_requires_location_change_permission(self):
        """Editing needs the 'stock_location' change role (not 'stock')."""
        self.patch(location_url(4), {'barcode': 'LOC_NOPE'}, expected_code=403)

        self.assignRole('stock.change')
        self.patch(location_url(4), {'barcode': 'LOC_NOPE'}, expected_code=403)
        self.assertEqual(StockLocation.objects.get(pk=4).barcode_hash, '')

    def test_set_replace_unlink(self):
        """Link, replace (without unlinking first), no-op and unlink a LOC_ label."""
        self.assignRole('stock_location.change')

        response = self.patch(location_url(4), {'barcode': ' LOC_AB12 '})
        self.assertEqual(response.data['barcode'], 'LOC_AB12')
        location = StockLocation.objects.get(pk=4)
        self.assertEqual(location.barcode_data, 'LOC_AB12')
        self.assertEqual(location.barcode_hash, hash_barcode('LOC_AB12'))

        # Replace directly
        response = self.patch(location_url(4), {'barcode': 'LOC_CD34'})
        self.assertEqual(response.data['barcode'], 'LOC_CD34')

        # Same value: no-op
        self.patch(location_url(4), {'barcode': 'LOC_CD34'})

        # The core scan endpoint finds the location by its new barcode
        response = self.post(
            reverse('api-barcode-scan'), {'barcode': 'LOC_CD34'}, expected_code=200
        )
        self.assertEqual(response.data['stocklocation']['pk'], 4)

        # Empty value: unlink
        self.patch(location_url(4), {'barcode': ''})
        location.refresh_from_db()
        self.assertEqual(location.barcode_data, '')
        self.assertEqual(location.barcode_hash, '')

    def test_duplicates_rejected(self):
        """Barcodes used by other locations or stock items are rejected."""
        self.assignRole('stock_location.change')
        self.link(StockLocation, 4, 'LOC_KEEP')
        self.link(StockLocation, 5, 'LOC_DUPE')
        self.link(StockItem, 1, 'STOCK_DUPE')

        response = self.patch(location_url(4), {'barcode': 'LOC_DUPE'}, expected_code=400)
        self.assertIn('stocklocation #5', str(response.data['barcode']))

        response = self.patch(location_url(4), {'barcode': 'STOCK_DUPE'}, expected_code=400)
        self.assertIn('stockitem #1', str(response.data['barcode']))

        self.patch(location_url(4), {'barcode': '{"stocklocation": 7}'}, expected_code=400)

        location = StockLocation.objects.get(pk=4)
        self.assertEqual(location.barcode_data, 'LOC_KEEP')


class StockItemListTests(EasyBarcodesTestBase):
    """Tests for GET /plugin/easy-barcodes/stock/."""

    def test_list(self):
        """Barcode data is returned, searchable, filterable and sortable."""
        self.link(StockItem, 1, 'STOCK_LST1')
        self.link(StockItem, 2, 'STOCK_LST2')

        rows = results(self.get(STOCK_LIST_URL))
        self.assertEqual(len(rows), StockItem.objects.count())
        self.assertIn('barcode_data', rows[0])
        self.assertEqual({r['pk']: r for r in rows}[1]['barcode_data'], 'STOCK_LST1')

        # Search matches barcode text
        rows = results(self.get(STOCK_LIST_URL, {'search': 'STOCK_LST'}))
        self.assertEqual({row['pk'] for row in rows}, {1, 2})

        # has_barcode filter
        with_barcode = StockItem.objects.exclude(barcode_hash='').count()
        rows = results(self.get(STOCK_LIST_URL, {'has_barcode': 'true'}))
        self.assertEqual(len(rows), with_barcode)
        rows = results(self.get(STOCK_LIST_URL, {'has_barcode': 'false'}))
        self.assertEqual(len(rows), StockItem.objects.count() - with_barcode)

        # Core filters still work
        rows = results(self.get(STOCK_LIST_URL, {'location': 7, 'cascade': True}))
        self.assertTrue(len(rows) > 0)
        self.assertTrue(all(row['location'] == 7 for row in rows))

        # Ordering by barcode, with pagination
        response = self.get(
            STOCK_LIST_URL,
            {'has_barcode': 'true', 'ordering': '-barcode_data', 'limit': 2},
        )
        self.assertEqual(response.data['results'][0]['barcode_data'], 'STOCK_LST2')

    def test_read_only(self):
        """Write methods are not allowed on the list endpoint."""
        self.assignRole('stock.add')
        self.assignRole('stock.delete')
        self.post(STOCK_LIST_URL, {'part': 1, 'quantity': 1}, expected_code=405)
        self.delete(STOCK_LIST_URL, {'items': [1]}, expected_code=405)


class StockLocationListTests(EasyBarcodesTestBase):
    """Tests for GET /plugin/easy-barcodes/location/."""

    def test_list(self):
        """Barcode data is returned, searchable, filterable and sortable."""
        self.link(StockLocation, 5, 'LOC_LST1')
        self.link(StockLocation, 6, 'LOC_LST2')

        rows = results(self.get(LOCATION_LIST_URL))
        self.assertEqual(len(rows), StockLocation.objects.count())
        self.assertIn('barcode_data', rows[0])
        self.assertEqual({r['pk']: r for r in rows}[5]['barcode_data'], 'LOC_LST1')

        # Search matches barcode text
        rows = results(self.get(LOCATION_LIST_URL, {'search': 'LOC_LST'}))
        self.assertEqual({row['pk'] for row in rows}, {5, 6})

        # has_barcode filter
        rows = results(self.get(LOCATION_LIST_URL, {'has_barcode': 'true'}))
        self.assertEqual({row['pk'] for row in rows}, {5, 6})
        rows = results(self.get(LOCATION_LIST_URL, {'has_barcode': 'false'}))
        self.assertEqual(len(rows), StockLocation.objects.count() - 2)

        # Core parent / cascade filters still work: sublocations of 'Office' (4)
        rows = results(self.get(LOCATION_LIST_URL, {'parent': 4, 'cascade': True}))
        self.assertEqual({row['pk'] for row in rows}, {5, 6, 7})

        # Ordering by barcode
        rows = results(
            self.get(LOCATION_LIST_URL, {'has_barcode': 'true', 'ordering': '-barcode_data'})
        )
        self.assertEqual(rows[0]['barcode_data'], 'LOC_LST2')

    def test_read_only(self):
        """Write methods are not allowed on the list endpoint."""
        self.assignRole('stock_location.add')
        self.post(LOCATION_LIST_URL, {'name': 'New'}, expected_code=405)
        self.assertFalse(StockLocation.objects.filter(name='New').exists())

    def test_requires_location_view_permission(self):
        """Users without location view permission cannot list locations."""
        self.clearRoles()
        self.assignRole('stock.view')
        self.get(LOCATION_LIST_URL, expected_code=403)


class UserInterfaceTests(EasyBarcodesTestBase):
    """Tests for the UI features provided by the plugin."""

    def features(self, feature: str, **params) -> list:
        """Fetch the UI features of this plugin."""
        url = reverse('api-plugin-ui-feature-list', kwargs={'feature': feature})
        response = self.get(url, params)
        return [f for f in response.data if f['plugin_name'] == SLUG]

    def test_stock_item_primary_action(self):
        """Header button on stock item pages."""
        self.link(StockItem, 1, 'STOCK_HEAD')

        actions = self.features('primary_action', target_model='stockitem', target_id=1)
        self.assertEqual(len(actions), 1)
        action = actions[0]
        self.assertEqual(action['title'], 'STOCK_HEAD')
        self.assertEqual(action['context']['model'], 'stockitem')
        self.assertEqual(action['context']['barcode'], 'STOCK_HEAD')
        self.assertEqual(action['context']['url'], stock_url(1))
        self.assertFalse(action['context']['can_edit'])
        self.assertIn('BarcodeAction', action['source'])
        self.assertTrue(action['source'].endswith(':getFeature'))

        # No barcode, view-only user
        actions = self.features('primary_action', target_model='stockitem', target_id=2)
        self.assertEqual(actions[0]['title'], 'No barcode')

        # No barcode, user can edit
        self.assignRole('stock.change')
        actions = self.features('primary_action', target_model='stockitem', target_id=2)
        self.assertEqual(actions[0]['title'], 'Link barcode')
        self.assertTrue(actions[0]['context']['can_edit'])

    def test_location_primary_action(self):
        """Header button on stock location pages (not on the index page)."""
        self.link(StockLocation, 4, 'LOC_HEAD')

        actions = self.features('primary_action', target_model='stocklocation', target_id=4)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]['title'], 'LOC_HEAD')
        self.assertEqual(actions[0]['context']['model'], 'stocklocation')
        self.assertEqual(actions[0]['context']['url'], location_url(4))
        self.assertFalse(actions[0]['context']['can_edit'])

        # Stock 'change' does not grant location editing
        self.assignRole('stock.change')
        actions = self.features('primary_action', target_model='stocklocation', target_id=5)
        self.assertEqual(actions[0]['title'], 'No barcode')

        self.assignRole('stock_location.change')
        actions = self.features('primary_action', target_model='stocklocation', target_id=5)
        self.assertEqual(actions[0]['title'], 'Link barcode')
        self.assertTrue(actions[0]['context']['can_edit'])

        # Index page (no id): no button
        self.assertEqual(self.features('primary_action', target_model='stocklocation'), [])

    def test_primary_action_not_shown(self):
        """Not shown on other pages, for missing objects, or without permission."""
        self.assertEqual(self.features('primary_action', target_model='part', target_id=1), [])
        self.assertEqual(self.features('primary_action', target_model='stockitem'), [])
        self.assertEqual(
            self.features('primary_action', target_model='stockitem', target_id=99999), []
        )
        self.assertEqual(
            self.features('primary_action', target_model='stocklocation', target_id=99999),
            [],
        )

        self.clearRoles()
        self.assertEqual(
            self.features('primary_action', target_model='stockitem', target_id=1), []
        )
        self.assertEqual(
            self.features('primary_action', target_model='stocklocation', target_id=4), []
        )

    def test_location_panel(self):
        """The 'Barcodes' tab is offered on location pages, including the index."""
        panels = self.features('panel', target_model='stocklocation', target_id=7)
        self.assertEqual(len(panels), 1)
        panel = panels[0]
        self.assertEqual(panel['key'], 'easy-barcodes')
        self.assertEqual(panel['context']['location'], 7)
        tables = panel['context']['tables']
        self.assertEqual(tables['stockitem']['list_url'], STOCK_LIST_URL)
        self.assertEqual(tables['stocklocation']['list_url'], LOCATION_LIST_URL)
        self.assertFalse(tables['stockitem']['can_edit'])
        self.assertFalse(tables['stocklocation']['can_edit'])

        panels = self.features('panel', target_model='stocklocation')
        self.assertEqual(len(panels), 1)
        self.assertIsNone(panels[0]['context']['location'])

        self.assertEqual(self.features('panel', target_model='part', target_id=1), [])

    def test_location_panel_permissions(self):
        """Each table is only offered if the user may view it; edit flags follow roles."""
        self.assignRole('stock_location.change')
        tables = self.features('panel', target_model='stocklocation')[0]['context'][
            'tables'
        ]
        self.assertFalse(tables['stockitem']['can_edit'])
        self.assertTrue(tables['stocklocation']['can_edit'])

        self.clearRoles()
        self.assignRole('stock_location.view')
        tables = self.features('panel', target_model='stocklocation')[0]['context'][
            'tables'
        ]
        self.assertEqual(set(tables.keys()), {'stocklocation'})
