from odoo import api, fields, models, _
from datetime import date, timedelta
import logging
from odoo.exceptions import ValidationError, UserError
from odoo.http import request
import re

_logger = logging.getLogger(__name__)

class MemoModel(models.Model):
    _inherit = 'memo.model'
    
    @api.depends('name', 'code')
    def _compute_display_name(self):
        for record in self:
            if self.env.context.get('show_code_in_name'):
                name = record.code or ''
                record.display_name = name
            else:
                record.display_name = record.name

    def _search_display_name(self, operator, value):
        return ['|', ('name', operator, value), ('code', operator, value)]

class WarehouseInventoryExtension(models.Model):
    _inherit = 'stock.picking'
    _order = "id desc"
    
    @api.model
    def create(self, vals):
        vals['is_saved'] = True
        result = super(WarehouseInventoryExtension, self).create(vals)
        return result

    # NEW FIELDS AS PER REQUIREMENTS
    period_date_filter = fields.Date(
        string="Period Date Filter",
        help="Define the period window for storage days calculation. Use date range picker to set period start and end dates."
    )
    
    
    days_multi = fields.Float(
        string="Days Multi",
        compute="_compute_days_multi",
        store=True,
        help="Multiplies modified date (as per date filtered) × Chargeable area"
    )
    
    total_area_new = fields.Float(
        string="New Total Area (m²)",
        compute="_compute_total_area_new", 
        store=True,
        help="New Total Area calculation = area per line item × quantity stored"
    )
    
    new_chargeable_area = fields.Float(
        string="New Chargeable Area (m²)",
        compute="_compute_new_chargeable_area",
        store=True,
        help="Sum of all Area M² in the shipment landing area"
    )
    
    # dispatch_date_display is now defined as computed field in inventory.py
    # Removed duplicate definition to prevent conflicts

    # PICKING LEVEL DIMENSION FIELDS
    weight_total_picking = fields.Float(String="Total Weight (kg)", compute='_compute_picking_dimensions', store=True)
    area_total_picking = fields.Float(String="Total Area (m²)", compute='_compute_picking_dimensions', store=True)
    volume_total_picking = fields.Float(String="Total Volume (m³)", compute='_compute_picking_dimensions', store=True)
    total_area_chargeable = fields.Float(String="Total Chargeable Area (m²)", compute='_compute_picking_dimensions', store=True)
    
    # PRODUCTION-COMPATIBLE FIELDS
    area_chargeable = fields.Float(String="Area Chargeable", compute='_compute_move_item_properties', store=True)
    length_mtr = fields.Float(String="Length (m)", compute='_compute_move_item_properties', store=True)
    width_mtr = fields.Float(String="Width (m)", compute='_compute_move_item_properties', store=True)
    height_mtr = fields.Float(String="Height (m)", compute='_compute_move_item_properties', store=True)
    volume_m3 = fields.Float(String="Volume (m³)", compute='_compute_move_item_properties', store=True)
    weight_kg = fields.Float(String="Weight (kg)", compute='_compute_move_item_properties', store=True)

    is_saved = fields.Boolean(default=False)

    # COMPUTED FIELD FOR CLEAN PRODUCT DISPLAY
    product_summary = fields.Char(string="Products", compute='_compute_product_summary', store=False)
    
    # COMPUTED FIELD FOR PRODUCT INFO (for badges)
    product_count_info = fields.Selection([
        ('single', 'Single Product'),
        ('multiple', 'Multiple Products'),
        ('none', 'No Products')
    ], string="Product Info", compute='_compute_product_summary', store=False)
    
    # SPECIFIC FILTER FIELDS FOR EACH REPORT TYPE
    dispatch_filter_status = fields.Selection([
        ('awaiting_dispatch', 'Awaiting Dispatch'),
        ('dispatch', 'Dispatched')
    ], string="Status", compute='_compute_filter_status', store=False, default=False)
    
    receipt_filter_status = fields.Selection([
        ('draft', 'Draft'),
        ('arrived', 'Allocated'),
        ('allocated', 'Put Away'),
        ('done', 'Stored'),
        ('cancelled', 'Cancelled')
    ], string="Status", compute='_compute_filter_status', store=False, default=False)
    
    current_inventory_filter_status = fields.Selection([
        ('arrived', 'Allocated'),
        ('allocated', 'Put Away'),
        ('done', 'Stored'),
        ('awaiting_dispatch', 'Awaiting Dispatch')
    ], string="Status", compute='_compute_filter_status', store=False, default=False)
    
    storage_report_filter_status = fields.Selection([
        ('arrived', 'Allocated'),
        ('allocated', 'Put Away'),
        ('done', 'Stored'),
        ('awaiting_dispatch', 'Awaiting Dispatch'),
        ('dispatch', 'Dispatched')
    ], string="Status", compute='_compute_filter_status', store=False, default=False)
    
    period_storage_filter_status = fields.Selection([
        ('arrived', 'Allocated'),
        ('allocated', 'Put Away'),
        ('done', 'Stored'),
        ('awaiting_dispatch', 'Awaiting Dispatch'),
        ('dispatch', 'Dispatched')
    ], string="Status", compute='_compute_filter_status', store=False, default=False)
    
    @api.depends('inventory_status')
    def _compute_filter_status(self):
        """Simple computed field that mirrors inventory_status for clean filtering"""
        for record in self:
            # Only set the value if it's valid for each specific field
            
            # Dispatch filter: only awaiting_dispatch, dispatch
            if record.inventory_status in ['awaiting_dispatch', 'dispatch']:
                record.dispatch_filter_status = record.inventory_status
            else:
                record.dispatch_filter_status = False
                
            # Receipt filter: draft, arrived, allocated, done, cancelled  
            if record.inventory_status in ['draft', 'arrived', 'allocated', 'done', 'cancelled']:
                record.receipt_filter_status = record.inventory_status
            else:
                record.receipt_filter_status = False
                
            # Current inventory filter: arrived, allocated, done, awaiting_dispatch
            if record.inventory_status in ['arrived', 'allocated', 'done', 'awaiting_dispatch']:
                record.current_inventory_filter_status = record.inventory_status
            else:
                record.current_inventory_filter_status = False
                
            # Storage report filter: arrived, allocated, done, awaiting_dispatch, dispatch
            if record.inventory_status in ['arrived', 'allocated', 'done', 'awaiting_dispatch', 'dispatch']:
                record.storage_report_filter_status = record.inventory_status
            else:
                record.storage_report_filter_status = False
                
            # Period storage filter: arrived, allocated, done, awaiting_dispatch, dispatch
            if record.inventory_status in ['arrived', 'allocated', 'done', 'awaiting_dispatch', 'dispatch']:
                record.period_storage_filter_status = record.inventory_status
            else:
                record.period_storage_filter_status = False

    @api.depends('move_ids_without_package', 'move_ids_without_package.product_id')
    def _compute_product_summary(self):
        """Compute a clean product summary for display in tree views"""
        for record in self:
            if record.move_ids_without_package:
                products = record.move_ids_without_package.mapped('product_id.name')
                # Remove duplicates and join with commas
                unique_products = list(dict.fromkeys(products))  # Preserves order while removing duplicates
                
                if len(unique_products) == 1:
                    record.product_summary = unique_products[0]
                    record.product_count_info = 'single'
                elif len(unique_products) <= 3:
                    record.product_summary = ', '.join(unique_products)
                    record.product_count_info = 'multiple'
                else:
                    # Show first 2 products + count
                    display_products = ', '.join(unique_products[:2])
                    remaining_count = len(unique_products) - 2
                    record.product_summary = f"{display_products} (+{remaining_count} more)"
                    record.product_count_info = 'multiple'
            else:
                record.product_summary = "No Products"
                record.product_count_info = 'none'

    # NEW COMPUTED METHODS - Fixed calculation for period storage reporting
    @api.depends('actual_date_of_arrival', 'dispatch_date', 'inventory_status', 'total_area_chargeable')
    def _compute_days_multi(self):
        """
        Compute storage days per period for reporting.
        This should match the logic from _compute_storage_days_per_period in inventory.py
        """
        for record in self:
            # Get current month as default period if no specific filter is set
            today = fields.Date.today()
            filter_start = today.replace(day=1)  # First day of current month
            filter_end = today  # Today's date
            
            storage_days = 0
            
            if record.actual_date_of_arrival:
                # Determine the start date for calculation
                if record.actual_date_of_arrival >= filter_start:
                    # Item arrived during the filter period
                    calc_start = record.actual_date_of_arrival
                else:
                    # Item arrived before the filter period
                    calc_start = filter_start
                
                # Determine the end date for calculation
                if record.inventory_status == 'dispatch' and record.dispatch_date:
                    # For dispatched items, use dispatch date as end
                    calc_end = min(record.dispatch_date, filter_end)
                else:
                    # For current inventory items, use filter end date
                    calc_end = filter_end
                
                # Calculate the difference in days
                if calc_start <= calc_end:
                    storage_days = (calc_end - calc_start).days + 1  # +1 to include both start and end days
            
            # Set the computed value
            record.days_multi = storage_days

    @api.depends('move_ids_without_package', 'move_ids_without_package.unit_area_m2', 'move_ids_without_package.product_uom_qty')
    def _compute_total_area_new(self):
        for record in self:
            total_area = 0.0
            for move in record.move_ids_without_package:
                line_total_area = move.unit_area_m2 * move.product_uom_qty
                total_area += line_total_area
            record.total_area_new = total_area

    @api.depends('move_ids_without_package', 'move_ids_without_package.unit_area_m2')
    def _compute_new_chargeable_area(self):
        for record in self:
            total_area = 0.0
            for move in record.move_ids_without_package:
                total_area += move.unit_area_m2
            record.new_chargeable_area = total_area

    @api.depends('move_ids_without_package.total_weight_kg', 'move_ids_without_package.total_area_m2', 'move_ids_without_package.total_volume_m3')
    def _compute_picking_dimensions(self):
        """Compute picking-level dimensions"""
        for picking in self:
            picking.weight_total_picking = sum(picking.move_ids_without_package.mapped('total_weight_kg'))
            picking.area_total_picking = sum(picking.move_ids_without_package.mapped('total_area_m2'))
            picking.volume_total_picking = sum(picking.move_ids_without_package.mapped('total_volume_m3'))
            picking.total_area_chargeable = sum(picking.move_ids_without_package.mapped('total_area_m2'))

    @api.depends('move_ids_without_package', 'move_ids_without_package.product_id', 'move_ids_without_package.length_mtr', 'move_ids_without_package.height_mtr', 'move_ids_without_package.width_mtr', 'move_ids_without_package.weight_kg')
    def _compute_move_item_properties(self):
        """Compute move item properties - MATCHES PRODUCTION EXACTLY"""
        for picking in self:
            items_length_mtr = picking.move_ids_without_package.mapped('length_mtr')
            items_width_mtr = picking.move_ids_without_package.mapped('width_mtr')
            picking.length_mtr = sum(items_length_mtr)
            picking.width_mtr = sum(items_width_mtr)
            max_width = max(items_width_mtr, default=0.0)
            picking.area_chargeable = sum([item * max_width for item in items_length_mtr])
            picking.height_mtr = sum(picking.move_ids_without_package.mapped('height_mtr'))
            picking.volume_m3 = sum(picking.move_ids_without_package.mapped('volume_m3'))
            picking.weight_kg = sum(picking.move_ids_without_package.mapped('weight_kg'))

class StockPickingType(models.Model):
    _inherit = 'stock.picking.type'

    def action_resequence(self):
        self.ensure_one()
        if not self.sequence_id:
            raise UserError(_("This operation type does not have a dedicated sequence."))

        self.env.cr.execute("""
            SELECT name FROM stock_picking
            WHERE picking_type_id = %s AND name IS NOT NULL
            ORDER BY id DESC
            LIMIT 2000
        """, (self.id,))
        
        matches = [re.search(r'(\d+)$', rec[0]) for rec in self.env.cr.fetchall()]
        numbers = [int(m.group(1)) for m in matches if m]

        if not numbers:
            raise UserError(_("No existing records with a number suffix found to resequence from."))

        max_number = max(numbers)
        self.sequence_id.sudo().number_next_actual = max_number + 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Sequence Updated"),
                'message': _("The next number for this operation has been set to %s.", max_number + 1),
                'type': 'success',
                'sticky': False,
            }
        }

class StockReturnPicking(models.TransientModel):
    _inherit = 'stock.return.picking'
    _order = "id desc"
    
    def create_returns(self):
        picking_id = self.picking_id
        
        res = super(StockReturnPicking, self).create_returns()
        picking_id.inventory_status = 'draft'
        picking_id.state = 'draft'
        picking_id.is_saved = True
        for r in picking_id.move_ids:
            r.state = "draft"
        for r in picking_id.move_ids_without_package:
            r.state = "draft"
        return res