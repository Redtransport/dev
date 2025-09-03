from odoo import api, fields, models, _
import io
import base64
import qrcode
from odoo.exceptions import ValidationError
from odoo.osv import expression
import logging
from lxml import etree

_logger = logging.getLogger(__name__)

class StockMove(models.Model):
    _inherit = 'stock.move'

    active = fields.Boolean(default=True)
    is_label_printed = fields.Boolean(String="Label Printed")
    item_value = fields.Float(
        String="Items Value", 
        compute="_compute_item_value", 
        store=True, 
        invisible=True,
        groups="base.group_portal"  # Hide from everyone
    )
    
    # Temporary placeholder fields to prevent parsing errors while we find the problematic views
    # These will return 0 and be invisible everywhere
    def _compute_placeholder_fields(self):
        for move in self:
            move.length_mtr = 0
            move.width_mtr = 0
            move.height_mtr = 0
            move.weight_kg = move.total_weight_kg
            move.area_m2 = move.total_area_m2
            move.volume_m3 = move.total_volume_m3
            move.area_chargeable = move.total_area_m2  # Add area_chargeable here
    
    # Standard dimension fields - HIDDEN from EVERYONE by using portal group
    length_mtr = fields.Float(
        compute="_compute_placeholder_fields", 
        invisible=True,
        groups="base.group_portal"  # Only portal users can see (effectively hides from everyone)
    )
    width_mtr = fields.Float(
        compute="_compute_placeholder_fields",
        groups="base.group_portal"  # Only portal users can see (effectively hides from everyone)
    )
    height_mtr = fields.Float(
        compute="_compute_placeholder_fields",
        groups="base.group_portal"  # Only portal users can see (effectively hides from everyone)
    )
    weight_kg = fields.Float(
        compute="_compute_placeholder_fields")
    area_m2 = fields.Float(
        compute="_compute_placeholder_fields")
    volume_m3 = fields.Float(
        compute="_compute_placeholder_fields")
    
    # Area chargeable - add to compute function
    area_chargeable = fields.Float(
        compute="_compute_placeholder_fields",
        string="Chargeable Space(m2)")
    
    # Unit dimensions (for bottom table) - from first line only
    unit_length_mtr = fields.Float(String="Length (m)", compute="_compute_unit_dimensions", store=True)
    unit_width_mtr = fields.Float(String="width", compute="_compute_unit_dimensions", store=True)
    unit_height_mtr = fields.Float(String="Height (m)", compute="_compute_unit_dimensions", store=True)
    unit_weight_kg = fields.Float(String="Weight per item (Kg)", compute="_compute_unit_dimensions", store=True)
    unit_area_m2 = fields.Float(String="Area per item (m²)", compute="_compute_unit_dimensions", store=True)
    unit_volume_m3 = fields.Float(String="Volume per item (m³)", compute="_compute_unit_dimensions", store=True)
    
    
    # Total dimensions (for modal form) - summed from all lines
    total_weight_kg = fields.Float(String="Total Weight (kg)", compute="_compute_total_dimensions", store=True)
    total_area_m2 = fields.Float(String="Total Area (m²)", compute="_compute_total_dimensions", store=True)
    total_volume_m3 = fields.Float(String="Total Volume (m³)", compute="_compute_total_dimensions", store=True)
    
    area_chargeable = fields.Float(String="Chargeable Space(m2)", compute="_compute_area_chargeable", store=True)


    @api.depends('move_line_ids.length_mtr', 'move_line_ids.width_mtr', 'move_line_ids.height_mtr', 'move_line_ids.weight_per_item')
    def _compute_unit_dimensions(self):
        """Get unit dimensions from first line (not summed)"""
        for move in self:
            if move.move_line_ids:
                first_line = move.move_line_ids[0]
                move.unit_length_mtr = first_line.length_mtr
                move.unit_width_mtr = first_line.width_mtr
                move.unit_height_mtr = first_line.height_mtr
                move.unit_weight_kg = first_line.weight_per_item
                move.unit_area_m2 = first_line.length_mtr * first_line.width_mtr
                move.unit_volume_m3 = first_line.length_mtr * first_line.width_mtr * first_line.height_mtr
            else:
                move.unit_length_mtr = 0.0
                move.unit_width_mtr = 0.0
                move.unit_height_mtr = 0.0
                move.unit_weight_kg = 0.0
                move.unit_area_m2 = 0.0
                move.unit_volume_m3 = 0.0

    @api.depends('move_line_ids.area_m2', 'move_line_ids.volume_m3', 'move_line_ids.weight_per_item', 'move_line_ids.quantity')
    def _compute_total_dimensions(self):
        """Sum total dimensions from all lines"""
        for move in self:
            total_area = 0.0
            total_volume = 0.0
            total_weight = 0.0
            
            for line in move.move_line_ids:
                # Use the computed fields for consistency
                line_area = line.area_m2  # Already computed as length_mtr * width_mtr
                line_volume = line.volume_m3  # Already computed as length_mtr * width_mtr * height_mtr
                
                total_area += line_area * line.quantity
                total_volume += line_volume * line.quantity
                total_weight += line.weight_per_item * line.quantity
            
            move.total_area_m2 = total_area
            move.total_volume_m3 = total_volume
            move.total_weight_kg = total_weight

    @api.depends('total_area_m2')
    def _compute_area_chargeable(self):
        """Area chargeable is the same as total area"""
        for move in self:
            move.area_chargeable = move.total_area_m2

    @api.depends('move_line_ids.item_value')
    def _compute_item_value(self):
        for move in self:
            move.item_value = sum(move.move_line_ids.mapped('item_value'))

    show_details_visible = fields.Boolean('Details Visible', default=True)
    no_of_items = fields.Float('No. of items', help="No of item in each box")
    item_picture = fields.Binary("Picture")
    qr_code = fields.Binary(string="QR Code")
    dispatch_picking_id = fields.Many2one(
        'stock.picking',
        string="Dispatch Stock Picking",
    )
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'stock_move_attachment_ids_rel',
        'attachment_id',
        'stock_id'
    )
    critical_equipment = fields.Selection([
        ('none', "None Critical"),
        ('safety', "Safety Critical"),
        ('operations', "Operations Critical"),
        ('date_sensitive', "Date Sensitive"),
        ('hazard', "Hazard Material"),
    ], string="Critical Equipment")
    
    item_classification_critical = fields.Boolean(string="Critical")
    item_classification_dangerous = fields.Boolean(
        string="Dangerous Goods",
        help="Class of Dangerous Goods", invisible=True)
    
    dangerous_goods_class = fields.Selection(selection=[
        ('explosives', 'Class 1- Explosives'),
        ('flammable_gases', 'Class 2 - Fammable Gases'),
        ('flammable_liquids', 'Class 3 - Flammable Liquids'),
        ('flammable_solids', 'Class 4 - Flammable Solids'),
        ('oxidising', 'Class 5 - Oxidising'),
        ('toxic_and_infectious', 'Class 6 - Toxic & Infectious'),
        ('radioactive', 'Class 7 - Radioactive'),
        ('corrosives', 'Class 8 - Corrosives'),
        ('miscellaneous', 'Class 9 - Miscellaneous')
    ])
    item_classification_temperature = fields.Boolean(string="Temperature Sensitive")
    
    # Field for text hijacking (helps with form inheritance) 
    packaging_weight_display = fields.Char(string="Custom Display", compute="_compute_display_text")
    
    def _compute_display_text(self):
        for record in self:
            record.packaging_weight_display = "SUMMARY OF TOTAL WEIGHTS AND DIMENSIONS"
    
    # Smart field hiding via Python - you can control visibility dynamically
    hide_standard_fields = fields.Boolean(string="Hide Standard Fields", compute="_compute_hide_fields")
    
    def _compute_hide_fields(self):
        for record in self:
            # You can add logic here to hide fields based on conditions
            # For example: hide if this is a warehouse inventory item
            record.hide_standard_fields = record.picking_id.is_warehouse_inventory if record.picking_id else False
    po_number_supplier = fields.Char(string="Suplier Po No.", copy=True)
    
    picking_code = fields.Selection(related='picking_id.picking_type_id.code',
        string="Picking Type Code", store=True)
    
    restrict_partner_id = fields.Many2one(
        'res.partner', 'Owner ', related='picking_id.customer_id',check_company=True,
        index='btree_not_null')

    def _get_customer_remaining_qty(self, product, customer_id, location_id):
        """Calculate what's still in stock for this customer+location."""
        inc = self.env['stock.move'].search([
            ('product_id', '=', product.id),
            ('restrict_partner_id', '=', customer_id),
            ('location_dest_id', '=', location_id),
            ('picking_type_id.code', '=', 'incoming'),
            ('state', '=', 'done'),
        ])
        total_in = sum(inc.mapped('product_uom_qty'))
        out = self.env['stock.move'].search([
            ('product_id', '=', product.id),
            ('restrict_partner_id', '=', customer_id),
            ('location_id', '=', location_id),
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', '=', 'done'),
        ])
        total_out = sum(out.mapped('product_uom_qty'))
        return max(0.0, total_in - total_out)
    
    remaining_qty = fields.Float(
        string="Quantity in Stock",
        compute="_compute_remaining_qty",
        store=True)
    
    @api.depends('product_id', 'restrict_partner_id', 'location_id')
    def _compute_remaining_qty(self):
        for move in self:
            if move.product_id and move.restrict_partner_id and move.location_id:
                move.remaining_qty = self._get_customer_remaining_qty(
                    move.product_id,
                    move.restrict_partner_id.id,
                    move.location_id.id,
                )
            else:
                move.remaining_qty = 0.0
    
    balance_qty = fields.Float(
        string="Balance Qty", 
        compute="_compute_balance_qty",
        store=True
        )
    
    @api.depends('remaining_qty', 'product_uom_qty')
    def _compute_balance_qty(self):
        for move in self:
            move.balance_qty = move.remaining_qty - move.product_uom_qty
            
    @api.onchange('product_id')
    def _auto_fill_description_picking(self):
        if self.picking_type_id.code == 'outgoing' and self.product_id:
            
            owner = self.picking_id.owner_id
            if not owner:
                self.description_picking = False
                return

            domain = [
                ('picking_id.picking_type_code', '=', 'incoming'),
                ('picking_id.state', '=', 'done'),
                ('product_id', '=', self.product_id.id),
                ('picking_id.owner_id', '=', owner.id)
            ]
            most_recent_incoming_move = self.env['stock.move'].search(
                domain,
                order='date desc',
                limit=1
            )
            if most_recent_incoming_move:
                self.description_picking = most_recent_incoming_move.description_picking
            else:
                self.description_picking = False
        else:
            return
        
    def _build_qr_payload(self, move_line=None):
        """Build QR code payload with warehouse information"""
        self.ensure_one()
        product_name = self.product_id.name or ""
        critical_flag = "Yes" if self.item_classification_critical else "No"
        danger_flag = f"Yes ({self.dangerous_goods_class})" if self.item_classification_dangerous else "No"
        temp_flag = "Yes" if self.item_classification_temperature else "No"
        unit_name = self.product_uom.name or ""
        inbound_name = self.picking_id.related_inbound_shipment.name or ""
        arrival_date = (self.picking_id.actual_date_of_arrival or "").strftime('%Y-%m-%d') if self.picking_id.actual_date_of_arrival else ""
        customer_name = self.restrict_partner_id.name or ""
        supplier_po = self.picking_id.supplier_po_number or ""
        customer_po = self.picking_id.receiving_waybill_number or ""
        file_number = self.picking_id.financial_id.code or ""
        
        location_name = ""
        warehouse_name = ""
        owner_name = ""
        quantity = ""
        
        if move_line:
            location_name = move_line.location_dest_id.name or ""
            warehouse_name = move_line.location_dest_id.warehouse_id.name or ""
            owner_name = move_line.owner_id.name or ""
            quantity = str(move_line.quantity or "")
            uom = move_line.product_uom_id.name
            weight = str(move_line.weight_per_item)
            length = str(move_line.length_mtr)
            width = str(move_line.width_mtr)
            height = str(move_line.height_mtr)
            area = str(move_line.length_mtr * move_line.width_mtr)
            vol = str(move_line.length_mtr * move_line.width_mtr * move_line.height_mtr)
            value = str(move_line.item_value)
        
        lines = [
            f"Item Description: {product_name}",
            f"Critical Level: {critical_flag}",
            f"Temperature Sensitive: {temp_flag}",
            f"Dangerous?: {danger_flag}",
            f"Unit: {unit_name}",
            f"Related Inbound Shipment: {inbound_name}",
            f"Arrival Time: {arrival_date}",
            f"Customer: {customer_name}",
            f"Supplier PO Number: {supplier_po}",
            f"Customer PO Number: {customer_po}",
            f"Our File Number: {file_number}",
        ]
        
        if move_line:
            lines.extend([
                f"Location: {location_name}",
                f"Owner: {owner_name}",
                f"Quantity: {quantity}",
                f"Unit: {uom}",
                f"Weight(Kg): {weight}",
                f"Length(m): {length}",
                f"Width(m): {width}",
                f"Height(m): {height}",
                f"Area(m2): {area}",
                f"vol(m3): {vol}",
                f"Item Value(Naira): {value}",
                f"Warehouse: {warehouse_name}",
            ])
        
        return "\n".join(lines)
    
    def _create_qr_code(self, code):
        qr = qrcode.QRCode(box_size=10, border=4)
        qr.add_data(code)
        qr.make(fit=True)
        return qr.make_image(fill_color="black", back_color="white")
    
    def generate_qr_code(self): 
        self.ensure_one()
        payload = self._build_qr_payload()
        img = self._create_qr_code(payload)
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        self.write({
            'qr_code': img_str,
        })
        
    def generate_location_specific_qr_code(self, move_line):
        """Generate QR code for a specific move line with location information"""
        self.ensure_one()
        payload = self._build_qr_payload(move_line)
        img = self._create_qr_code(payload)
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        return img_str
        
    def print_way_bill_item(self):
        self.is_label_printed = True 
        self.generate_qr_code()
        return self.env.ref('warehousing_system.print_waybill_item_report').report_action(self)

    def validate_dispatch_lines(self):
        if self.move_line_ids:
            for count, ml in enumerate(self.move_line_ids, 1):
                total_stock_availability_in_location = self.env['stock.quant'].sudo()._get_available_quantity(ml.product_id, ml.location_dest_id, allow_negative=False)
                if ml.quantity > total_stock_availability_in_location:
                    raise ValidationError(f"At line {count}: The quantity to dispatch is lesser than the amount remaining in the inventory location. The product {(ml.product_id.name)} available quantity is {total_stock_availability_in_location}")
        else:
            raise ValidationError("""
                                 This dispatch does not have any product / items 
                                 allocation during receipts""")

    @api.constrains('move_line_ids')
    def check_stock_allocation_quantity(self):
        for move in self:
            total_move_qty = sum(line.quantity for line in move.move_line_ids)
            if move.product_uom_qty < total_move_qty:
                raise ValidationError(_(
                    "Ops, you cannot proceed because the Allocated Store line total quantity "
                    "(%s) is greater than the quantity to receive (%s)."
                ) % (total_move_qty, move.product_uom_qty))
            
    @api.onchange('product_id')
    def _onchange_product_id_set_remaining_qty(self):
        """Set remaining quantity when product is selected"""
        if self.product_id and self.restrict_partner_id and self.location_id:
            self.remaining_qty = self._get_customer_remaining_qty(
                self.product_id, 
                self.restrict_partner_id.id, 
                self.location_id.id
            )
        else:
            self.remaining_qty = 0
            
    def action_open_picking(self):
        """
        This method is called when the 'View Picking' button is clicked.
        It returns an action to open the form view of the associated stock.picking.
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_id.id,
            'target': 'current',
        }
        
    @api.onchange('product_uom')
    def _onchange_product_uom_update_lines(self):
        """
        When the UoM on the move changes, this method instantly updates the UoM
        on all existing move lines currently visible in the form.
        """
        if self.product_uom:
            for line in self.move_line_ids:
                line.product_uom_id = self.product_uom


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    is_label_printed = fields.Boolean(String="Label Printed")
    length_mtr = fields.Float(String="Length (m)", default=0.0)
    width_mtr = fields.Float(String="Width (m)", default=0.0)
    height_mtr = fields.Float(String="Height (m)", default=0.0)
    item_value = fields.Float(String="Item Value (Naira)", default=0.0)
    weight_per_item = fields.Float(String="Weight per item (Kg)", default=0.0)
    area_chargeable = fields.Float(String="Chargeable Space(m2)")
    
    # Computed dimension fields for compatibility
    area_m2 = fields.Float(String="Area (m²)", compute="_compute_area_m2", store=True)
    volume_m3 = fields.Float(String="Volume (m³)", compute="_compute_volume_m3", store=True)
    weight_kg = fields.Float(String="Weight (kg)", compute="_compute_weight_kg", store=True)
    
    # Related fields to show parent move totals in the table
    total_weight_from_move = fields.Float(related='move_id.total_weight_kg', string="Total Weight (kg)", readonly=True)
    total_area_from_move = fields.Float(related='move_id.total_area_m2', string="Total Area (m²)", readonly=True)
    total_volume_from_move = fields.Float(related='move_id.total_volume_m3', string="Total Volume (m³)", readonly=True)
    
    picking_code = fields.Selection(related='picking_id.picking_type_id.code',
        string="Picking Type Code", store=True)
    
    @api.depends('length_mtr', 'width_mtr')
    def _compute_area_m2(self):
        for line in self:
            line.area_m2 = line.length_mtr * line.width_mtr
    
    @api.depends('length_mtr', 'width_mtr', 'height_mtr')
    def _compute_volume_m3(self):
        for line in self:
            line.volume_m3 = line.length_mtr * line.width_mtr * line.height_mtr
    
    @api.depends('weight_per_item', 'quantity')
    def _compute_weight_kg(self):
        for line in self:
            line.weight_kg = line.weight_per_item * line.quantity
    
    @api.onchange('quant_id')
    def _onchange_quant_id_fill_details(self):
        """
        When a Quant is selected on a dispatch line, this finds the
        original incoming line for that product/location/owner and copies its dimension details.
        """
        
        if self.picking_id.picking_type_id.code == 'outgoing' and self.quant_id:
            
            _logger.info(f"Quant selected: {self.quant_id.id}, Product: {self.quant_id.product_id.name}, Location: {self.quant_id.location_id.name}")
            
            product_id = self.quant_id.product_id.id
            location_id = self.quant_id.location_id.id
            owner_id = self.quant_id.owner_id.id if self.quant_id.owner_id else False
            lot_id = self.quant_id.lot_id.id if self.quant_id.lot_id else False
            
            domain = [
                ('product_id', '=', product_id),
                ('location_dest_id', '=', location_id),
                ('picking_id.state', '=', 'done'),
                ('picking_id.picking_type_id.code', '=', 'incoming'),
            ]
            
            if owner_id:
                domain.append(('owner_id', '=', owner_id))
            
            if lot_id:
                domain.append(('lot_id', '=', lot_id))
            
            _logger.info(f"Search domain: {domain}")
            
            original_move_line = self.env['stock.move.line'].search(
                domain, 
                order='date desc', 
                limit=1
            )
            
            if original_move_line:
                _logger.info(f"Found original move line: {original_move_line.id}")
                self.length_mtr = original_move_line.length_mtr
                self.width_mtr = original_move_line.width_mtr
                self.height_mtr = original_move_line.height_mtr
                self.weight_per_item = original_move_line.weight_per_item
                self.item_value = original_move_line.item_value
                
            else:
                _logger.info("No original move line found, clearing fields")
                self.length_mtr = 0.0
                self.width_mtr = 0.0
                self.height_mtr = 0.0
                self.weight_per_item = 0.0
                self.item_value = 0.0
        else:
            return


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        args = args or []
        context = dict(self.env.context)

        picking_code  = context.get('filter_picking_code')
        customer_id   = context.get('filter_customer_id')
        location_id   = context.get('filter_location_id')
        warehouse_id   = context.get('filter_warehouse_id')
        
        _logger.info(
            f"name_search triggered. Context received: "
            f"customer_id={customer_id}, location_id={location_id}, picking_code={picking_code}"
        )
        if picking_code != 'outgoing' or not customer_id or not location_id:
            return super().name_search(name, args, operator, limit)

        domain = [
            ('owner_id', '=', customer_id),
            ('quantity', '>', 0),
            ('location_id', 'child_of', location_id),
        ]
        
        _logger.info(f"Searching stock.quant with domain: {domain}")
        
        grouped = self.env['stock.quant'].read_group(
            domain, ['product_id','quantity'], ['product_id'], lazy=False,
        )
        product_map = {
            g['product_id'][0]: g['quantity'] for g in grouped
        }
        product_ids = list(product_map)
        if not product_ids:
            return []

        prod_domain = [('id','in', product_ids)]
        if name:
            prod_domain.append(('name', operator, name))
        prods = self.search(prod_domain + args, limit=limit)

        result = []
        for p in prods:
            avail = product_map.get(p.id, 0.0)
            if avail <= 0:
                continue
            disp = _("%s (Available: %.2f)") % (p.name, avail)
            result.append((p.id, disp))
        return result