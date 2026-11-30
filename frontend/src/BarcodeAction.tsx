/**
 * "Primary action" button on the stock item / stock location page header.
 *
 * The button itself (labelled with the barcode text) is rendered by InvenTree from the
 * data returned by EasyBarcodesPlugin.get_ui_primary_actions(); this module is loaded
 * when the button is clicked, and opens the barcode edit dialog.
 */
import { notifications } from '@mantine/notifications';

import {
  type InvenTreePluginContext,
  checkPluginVersion
} from '@inventreedb/ui';

import { type BarcodeModel, displayBarcode, openBarcodeEditor } from './editBarcode';

type ServerContext = {
  model: BarcodeModel;
  pk: number;
  barcode: string;
  url: string;
  can_edit: boolean;
};

export function getFeature({
  inventreeContext,
  serverContext
}: {
  featureContext?: any;
  inventreeContext: InvenTreePluginContext;
  serverContext: ServerContext;
}) {
  checkPluginVersion(inventreeContext);

  if (!serverContext?.pk || !serverContext?.model) {
    return;
  }

  if (!serverContext.can_edit) {
    // Read-only users: just show the full barcode value
    notifications.show({
      title: 'Barcode',
      message: serverContext.barcode
        ? displayBarcode(serverContext.barcode)
        : 'No barcode is linked',
      color: 'blue'
    });
    return;
  }

  openBarcodeEditor(inventreeContext, serverContext.model, serverContext.pk);
}
