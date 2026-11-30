import{c as a,d as c,o as d}from"./assets/editBarcode-C0dRP5lJ.js";const n=window.MantineNotifications.notifications;function f({inventreeContext:o,serverContext:i}){if(a(o),!(!i?.pk||!i?.model)){if(!i.can_edit){n.show({title:"Barcode",message:i.barcode?c(i.barcode):"No barcode is linked",color:"blue"});return}d(o,i.model,i.pk)}}export{f as getFeature};
//# sourceMappingURL=BarcodeAction.js.map
