/** @odoo-module **/

import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { useService } from "@web/core/utils/hooks";

console.log("🔥🔥🔥 CUSTOM STOCK MOVE WIDGET LOADED! 🔥🔥🔥");

export class CustomStockMoveListController extends ListController {
    setup() {
        console.log("🚀 CustomStockMoveListController setup() called!");
        super.setup();
        this.action = useService("action");
        console.log("✅ CustomStockMoveListController setup complete!");
    }

    async openRecord(record, mode) {
        console.log("🎯 OPENRECORD CALLED!!!", {
            record: record,
            mode: mode,
            resId: record.resId,
            timestamp: new Date().toISOString()
        });
        
        // Override the record opening to use our custom view
        const context = {
            ...this.props.context,
            default_picking_id: this.props.context.default_picking_id,
            default_location_id: this.props.context.default_location_id,
            default_location_dest_id: this.props.context.default_location_dest_id,
            show_custom_fields: true,
        };

        console.log("📋 Context prepared:", context);

        try {
            console.log("🔍 Getting custom view ID...");
            const customViewId = await this._getCustomViewId();
            console.log("✅ Custom view ID retrieved:", customViewId);
            
            const actionData = {
                type: "ir.actions.act_window",
                res_model: "stock.move",
                res_id: record.resId,
                views: [[customViewId, "form"]],
                view_mode: "form",
                target: "new",
                context: context,
                flags: {
                    mode: mode || "readonly",
                },
            };
            
            console.log("🚀 Calling doAction with:", actionData);
            return this.action.doAction(actionData);
        } catch (error) {
            console.error("❌ Error opening custom stock move form:", error);
            console.log("🔄 Falling back to default behavior");
            // Fallback to default behavior
            return super.openRecord(record, mode);
        }
    }

    async _getCustomViewId() {
        // Get the ID of our custom view with error handling
        try {
            console.log("🔍 Calling RPC for view ID...");
            const result = await this.env.services.rpc("/web/dataset/call_kw", {
                model: "ir.model.data",
                method: "xmlid_to_res_id",
                args: ["warehousing_system.view_stock_move_popup_form"],
                kwargs: {},
            });
            console.log("✅ RPC result:", result);
            return result;
        } catch (error) {
            console.error("❌ Error getting custom view ID:", error);
            return false; // Will use default view
        }
    }
}

export const customStockMoveListView = {
    ...listView,
    Controller: CustomStockMoveListController,
};

console.log("📝 Registering custom_stock_move_list view...");
registry.category("views").add("custom_stock_move_list", customStockMoveListView);
console.log("✅ custom_stock_move_list view registered!");