/**
 * "Barcodes" panel on stock location pages (including /web/stock/location/index).
 *
 * A switch selects between two tables, each with a clickable Barcode column:
 * - Stock items below the location (plugin endpoint /plugin/easy-barcodes/stock/)
 * - Sublocations below the location (plugin endpoint /plugin/easy-barcodes/location/)
 *
 * Both endpoints are the core InvenTree list endpoints plus the custom barcode data.
 */
import { Anchor, SegmentedControl, Stack, Text, Tooltip } from '@mantine/core';
import { useCallback, useMemo, useState } from 'react';

import {
  type InvenTreePluginContext,
  InvenTreeTable,
  ModelType,
  type TableColumn,
  type TableFilter,
  checkPluginVersion,
  useTable
} from '@inventreedb/ui';

import { type BarcodeModel, displayBarcode, openBarcodeEditor } from './editBarcode';

type TableInfo = {
  list_url: string;
  can_edit: boolean;
};

type PanelContext = {
  location: number | null;
  tables: Partial<Record<BarcodeModel, TableInfo>>;
};

type TableProps = {
  context: InvenTreePluginContext;
  location: number | string | null;
  info: TableInfo;
};

const HAS_BARCODE_FILTER: TableFilter = {
  name: 'has_barcode',
  label: 'Has Barcode',
  description: 'Show only entries which have a custom barcode linked'
};

const CASCADE_FILTER: TableFilter = {
  name: 'cascade',
  label: 'Include Sublocations',
  description: 'Include entries in all sublocations (not only direct children)'
};

/** Table cell showing the barcode; click to edit it. */
function BarcodeCell({
  record,
  canEdit,
  onEdit
}: {
  record: any;
  canEdit: boolean;
  onEdit: (record: any) => void;
}) {
  const barcode: string = record.barcode_data ?? '';

  const click = (event: React.MouseEvent) => {
    // Do not trigger the row click (which navigates to the item / location)
    event.stopPropagation();
    event.preventDefault();
    onEdit(record);
  };

  if (!canEdit) {
    return barcode ? (
      <Text size='sm' ff='monospace'>
        {displayBarcode(barcode)}
      </Text>
    ) : (
      <Text size='sm' c='dimmed'>
        -
      </Text>
    );
  }

  return (
    <Tooltip label={barcode ? 'Edit barcode' : 'Link a barcode'} openDelay={500}>
      <Anchor
        size='sm'
        onClick={click}
        ff={barcode ? 'monospace' : undefined}
        c={barcode ? undefined : 'dimmed'}
        fs={barcode ? undefined : 'italic'}
      >
        {barcode ? displayBarcode(barcode) : 'Link barcode'}
      </Anchor>
    </Tooltip>
  );
}

/** The Barcode column, shared by both tables. */
function useBarcodeColumn(
  context: InvenTreePluginContext,
  model: BarcodeModel,
  canEdit: boolean,
  refresh: () => void
): TableColumn {
  const editBarcode = useCallback(
    (record: any) => openBarcodeEditor(context, model, record.pk, refresh),
    [context, model, refresh]
  );

  return useMemo(
    () => ({
      accessor: 'barcode_data',
      title: 'Barcode',
      sortable: true,
      switchable: false,
      render: (record: any) => (
        <BarcodeCell record={record} canEdit={canEdit} onEdit={editBarcode} />
      )
    }),
    [canEdit, editBarcode]
  );
}

function StockItemBarcodeTable({ context, location, info }: TableProps) {
  const tableState = useTable('plugin-easy-barcodes-stock');

  const barcodeColumn = useBarcodeColumn(
    context,
    'stockitem',
    info.can_edit,
    tableState.refreshTable
  );

  const columns: TableColumn[] = useMemo(
    () => [
      {
        accessor: 'part',
        title: 'Part',
        sortable: true,
        switchable: false,
        render: (record: any) => {
          const part = record.part_detail ?? {};
          return context.thumbnail({
            src: part.thumbnail ?? part.image,
            text: part.full_name ?? part.name
          });
        }
      },
      {
        accessor: 'part_detail.IPN',
        title: 'IPN',
        sortable: true,
        ordering: 'IPN'
      },
      {
        accessor: 'part_detail.description',
        title: 'Description',
        ellipsis: true
      },
      {
        accessor: 'quantity',
        title: 'Stock',
        sortable: true,
        ordering: 'stock',
        render: (record: any) =>
          record.serial && record.quantity == 1
            ? `# ${record.serial}`
            : record.quantity
      },
      {
        accessor: 'batch',
        title: 'Batch',
        sortable: true
      },
      {
        accessor: 'location',
        title: 'Location',
        sortable: true,
        render: (record: any) =>
          record.location_detail?.pathstring ?? record.location_detail?.name ?? '-'
      },
      barcodeColumn
    ],
    [context, barcodeColumn]
  );

  const tableFilters: TableFilter[] = useMemo(
    () => [
      HAS_BARCODE_FILTER,
      {
        name: 'in_stock',
        label: 'In Stock',
        description: 'Show items which are in stock'
      },
      CASCADE_FILTER
    ],
    []
  );

  const params = useMemo(() => {
    const p: Record<string, any> = {
      part_detail: true,
      location_detail: true
    };

    if (location) {
      // Include stock in sublocations by default (toggle with the filter)
      p.location = location;
      p.cascade = true;
    }

    return p;
  }, [location]);

  return (
    <InvenTreeTable
      url={info.list_url}
      tableState={tableState}
      columns={columns}
      context={context}
      props={{
        params: params,
        modelType: ModelType.stockitem,
        tableFilters: tableFilters,
        enableSearch: true,
        enableRefresh: true,
        enablePagination: true,
        enableDownload: false,
        enableSelection: false,
        noRecordsText: 'No stock items found'
      }}
    />
  );
}

function StockLocationBarcodeTable({ context, location, info }: TableProps) {
  const tableState = useTable('plugin-easy-barcodes-location');

  const barcodeColumn = useBarcodeColumn(
    context,
    'stocklocation',
    info.can_edit,
    tableState.refreshTable
  );

  const columns: TableColumn[] = useMemo(
    () => [
      {
        accessor: 'name',
        title: 'Name',
        sortable: true,
        switchable: false
      },
      {
        accessor: 'description',
        title: 'Description',
        ellipsis: true
      },
      {
        accessor: 'pathstring',
        title: 'Path',
        sortable: true
      },
      {
        accessor: 'items',
        title: 'Stock Items',
        sortable: true
      },
      barcodeColumn
    ],
    [barcodeColumn]
  );

  const tableFilters: TableFilter[] = useMemo(
    () => [HAS_BARCODE_FILTER, CASCADE_FILTER],
    []
  );

  const params = useMemo(() => {
    // All sublocations at any depth by default (toggle with the filter);
    // on the index page (no location) this lists every location
    const p: Record<string, any> = { cascade: true };

    if (location) {
      p.parent = location;
    }

    return p;
  }, [location]);

  return (
    <InvenTreeTable
      url={info.list_url}
      tableState={tableState}
      columns={columns}
      context={context}
      props={{
        params: params,
        modelType: ModelType.stocklocation,
        tableFilters: tableFilters,
        enableSearch: true,
        enableRefresh: true,
        enablePagination: true,
        enableDownload: false,
        enableSelection: false,
        noRecordsText: 'No sublocations found'
      }}
    />
  );
}

function BarcodePanel({ context }: { context: InvenTreePluginContext }) {
  const panelContext: PanelContext = context.context ?? { location: null, tables: {} };
  const location = panelContext.location ?? context.id ?? null;
  const tables = panelContext.tables ?? {};

  const options = useMemo(() => {
    const opts: { value: BarcodeModel; label: string }[] = [];
    if (tables.stockitem) opts.push({ value: 'stockitem', label: 'Stock Items' });
    if (tables.stocklocation) opts.push({ value: 'stocklocation', label: 'Sublocations' });
    return opts;
  }, [tables]);

  const [selected, setSelected] = useState<BarcodeModel>(
    options[0]?.value ?? 'stockitem'
  );

  const current = tables[selected] ? selected : options[0]?.value;

  return (
    <Stack gap='xs'>
      {options.length > 1 && (
        <SegmentedControl
          aria-label='easy-barcodes-table-select'
          data={options}
          value={current}
          onChange={(value) => setSelected(value as BarcodeModel)}
          style={{ alignSelf: 'flex-start' }}
        />
      )}
      {current === 'stockitem' && tables.stockitem && (
        <StockItemBarcodeTable
          context={context}
          location={location}
          info={tables.stockitem}
        />
      )}
      {current === 'stocklocation' && tables.stocklocation && (
        <StockLocationBarcodeTable
          context={context}
          location={location}
          info={tables.stocklocation}
        />
      )}
    </Stack>
  );
}

/**
 * Called by InvenTree to render the panel content.
 */
export function renderPanel(context: InvenTreePluginContext) {
  checkPluginVersion(context);
  return <BarcodePanel context={context} />;
}
