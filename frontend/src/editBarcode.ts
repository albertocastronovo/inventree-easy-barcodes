import type { InvenTreePluginContext } from '@inventreedb/ui';

/** Models whose custom barcode can be edited. */
export type BarcodeModel = 'stockitem' | 'stocklocation';

const MODEL_PATHS: Record<BarcodeModel, string> = {
  stockitem: 'stock',
  stocklocation: 'location'
};

/** URL of the plugin's barcode endpoint for an object. */
export function barcodeUrl(model: BarcodeModel, pk: number | string): string {
  return `/plugin/easy-barcodes/${MODEL_PATHS[model]}/${pk}/barcode/`;
}

/**
 * Make barcode data printable: control characters (e.g. the GS separators in
 * distributor DataMatrix codes) are shown as their Unicode "control picture".
 */
export function displayBarcode(barcode: string | null | undefined): string {
  return (barcode ?? '').replace(/[\u0000-\u001f\u007f]/g, (c) =>
    c === '\u007f' ? '␡' : String.fromCharCode(0x2400 + c.charCodeAt(0))
  );
}

/**
 * Open InvenTree's standard edit dialog for the custom barcode of a stock item
 * or stock location. The current value is loaded from the server; an empty
 * value unlinks the barcode.
 */
export function openBarcodeEditor(
  context: InvenTreePluginContext,
  model: BarcodeModel,
  pk: number | string,
  onSaved?: (data: any) => void
): void {
  context.forms.openEdit({
    url: barcodeUrl(model, pk),
    title: 'Edit barcode',
    fields: {
      barcode: {
        placeholder: 'Scan or type the barcode'
      }
    },
    successMessage: 'Barcode updated',
    onFormSuccess: (data: any) => {
      // Refresh the header button label, and the object shown on the page
      // (so the native "Barcode Actions" menu switches between Link / Unlink)
      context.queryClient.invalidateQueries({
        queryKey: ['custom-ui-features', 'primary_action']
      });
      context.queryClient.invalidateQueries({ queryKey: ['instance'] });

      onSaved?.(data);
    }
  });
}
