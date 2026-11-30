# inventree-easy-barcodes

InvenTree plugin to **see and edit the custom (third-party) barcode** linked to
**stock items** and **stock locations**: e.g. SmartParts `STOCK_XXXX` / `LOC_XXXX` labels,
or distributor DataMatrix codes.

InvenTree stores these barcodes, but its UI never shows them: "View Barcode" only shows
InvenTree's own generated code, and once a barcode is linked the only option is "Unlink".

Tested against InvenTree **1.7.3**.

## What it adds

### Header button: stock item and stock location pages

On `/web/stock/item/<id>` and `/web/stock/location/<id>`, a button in the page header is
labelled with the linked barcode (or *Link barcode* when there is none). Clicking it opens
InvenTree's standard edit dialog, pre-filled with the current value:

- type or scan a new value → it **replaces** the old one (no unlink needed)
- clear the field → the barcode is **unlinked**
- a barcode already used by **any** other object (stock item, location, part, ...) is
  **rejected**, with a hint naming the object that uses it, e.g.
  *Barcode matches existing item (stocklocation #3)*. These are the same checks as
  InvenTree's own *Link Barcode*.

Control characters (e.g. the GS/RS separators in DigiKey/Mouser DataMatrix codes) are shown
as visible symbols (`␝`, `␞`); long values are shortened on the button.

The top-level `/web/stock/location/index` page is not a real location, so it has no button.

### "Barcodes" tab: stock location pages

On `/web/stock/location/<id>` and `/web/stock/location/index`, a **Barcodes** tab with a
switch between two tables, both with a clickable *Barcode* column:

| Table | Shows | Filters |
| --- | --- | --- |
| **Stock Items** | stock items in the location and its sublocations | *Has Barcode*, *In Stock*, *Include Sublocations* |
| **Sublocations** | all locations below it (every location on the index page) | *Has Barcode*, *Include Sublocations* |

- click a barcode (or *Link barcode*) → same edit dialog; the row updates in place
- the search box also matches barcode text (e.g. search `LOC_` or `STOCK_`)
- clicking a row opens that stock item / location

> A plugin cannot add a column to InvenTree's built-in tables, or rows to its details grids:
> InvenTree offers no extension point for those. That is why the tables live in a separate
> tab and the value on detail pages is a header button.

### Permissions

These follow InvenTree's roles:

| | View | Edit |
| --- | --- | --- |
| Stock item barcodes | *Stock Items → View* | *Stock Items → Change* |
| Location barcodes | *Stock Locations → View* | *Stock Locations → Change* |

Read-only users get a non-editing button (click it to see the full value) and read-only
tables. A table is hidden from the Barcodes tab if the user cannot view it.

## Requirements

In **Admin Center → System Settings → Plugins**, enable:

- *Enable URL integration* (`ENABLE_PLUGINS_URL`)
- *Enable interface integration* (`ENABLE_PLUGINS_INTERFACE`)

## Installation (Docker, `plugins.txt`)

The compiled frontend is committed in `easy_barcodes/static/`, so no Node.js is needed
on the server.

1. Make the package reachable by pip inside the container, either:
   - from a git repository: add `git+https://<your-git-host>/<you>/inventree-easy-barcodes.git`
     to `plugins.txt` in the InvenTree data volume, **or**
   - from a local copy: copy this folder into the data volume
     (e.g. `<data volume>/src/inventree-easy-barcodes`) and add its *container* path,
     e.g. `/home/inventree/data/src/inventree-easy-barcodes`, to `plugins.txt`.
2. Restart the stack (plugins from `plugins.txt` are installed at startup), e.g.
   `docker compose restart` or `docker compose run --rm inventree-server invoke update`.
3. **Admin Center → Plugins**: activate *Easy Barcodes*.
4. Reload the browser page.

## Development

Backend tests (from an InvenTree development environment with this package
`pip install -e`'d):

```bash
export INVENTREE_PLUGINS_ENABLED=1 INVENTREE_PLUGIN_TESTING=1 INVENTREE_PLUGIN_TESTING_SETUP=1
invoke dev.test -r easy_barcodes.tests.test_api
```

Frontend (React + TypeScript, built with Vite; React/Mantine are provided by InvenTree at runtime):

```bash
cd frontend
npm install
npm run build      # type-check + build into ../easy_barcodes/static/ (commit the result)
npm run dev        # live reload, with `plugin_dev: {slug: easy-barcodes, host: http://localhost:5174}`
                   # in the InvenTree dev server config
```

### API

All endpoints are below `/plugin/easy-barcodes/`:

| Endpoint | Methods | Purpose |
| --- | --- | --- |
| `stock/<pk>/barcode/` | GET, PATCH `{"barcode": "..."}` | view / link / replace / unlink (empty) a stock item barcode |
| `location/<pk>/barcode/` | GET, PATCH `{"barcode": "..."}` | same, for a stock location |
| `stock/` | GET | core stock list + `barcode_data`; `search` includes barcodes; extra `has_barcode` filter |
| `location/` | GET | core location list + `barcode_data`; `search` includes barcodes; extra `has_barcode` filter |

### Layout

| Path | Purpose |
| --- | --- |
| `easy_barcodes/core.py` | Plugin class: URLs, header button, location panel |
| `easy_barcodes/api.py` | API endpoints (see above) |
| `easy_barcodes/serializers.py` | Link / replace / unlink logic with duplicate checks |
| `frontend/src/BarcodeAction.tsx` | Header button click handler |
| `frontend/src/BarcodeTablePanel.tsx` | Location "Barcodes" tab (stock items / sublocations) |
| `frontend/src/editBarcode.ts` | Shared edit dialog |
