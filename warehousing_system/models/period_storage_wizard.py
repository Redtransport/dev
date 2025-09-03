from odoo import api, fields, models
from odoo.exceptions import ValidationError
from datetime import date
import logging

_logger = logging.getLogger(__name__)

class PeriodStorageWizard(models.TransientModel):
    _name = 'period.storage.wizard'
    _description = 'Period Storage Report Wizard'

    period_start_date = fields.Date(
        string="From Date", 
        required=True,
        default=lambda self: date.today().replace(day=1),  # First day of current month
        help="Start date for period calculation"
    )
    
    period_end_date = fields.Date(
        string="To Date", 
        required=True,
        default=fields.Date.today,  # Today
        help="End date for period calculation"
    )
    
    # NEW: Add these fields to display default dates dynamically
    default_start_display = fields.Char(
        string="Default Start Date",
        compute="_compute_default_dates",
        help="Shows the default start date (1st of current month)"
    )
    
    default_end_display = fields.Char(
        string="Default End Date", 
        compute="_compute_default_dates",
        help="Shows the default end date (today)"
    )
    
    # NEW: Add this method to compute the default dates
    @api.depends()
    def _compute_default_dates(self):
        """Compute the default date range for display"""
        today = date.today()
        first_of_month = today.replace(day=1)
        
        for record in self:
            record.default_start_display = first_of_month.strftime('%Y-%m-%d')
            record.default_end_display = today.strftime('%Y-%m-%d')
    
    @api.constrains('period_start_date', 'period_end_date')
    def _check_dates(self):
        for record in self:
            if record.period_start_date > record.period_end_date:
                raise ValidationError("Start date cannot be later than end date.")
    
    def action_generate_default_report(self):
        """Generate default report (current month: 1st to today)"""
        today = date.today()
        first_of_month = today.replace(day=1)
        
        return self._generate_report(first_of_month, today, "Default Report (Current Month)")
    
    def action_generate_custom_report(self):
        """Generate report with custom date range"""
        return self._generate_report(
            self.period_start_date, 
            self.period_end_date, 
            f"Custom Report ({self.period_start_date} to {self.period_end_date})"
        )
    
    def _generate_report(self, start_date, end_date, report_name):
        """Internal method to generate the report with given dates"""
        
        # Prepare context with date range
        context = dict(self.env.context)
        context.update({
            'period_start_date': start_date.strftime('%Y-%m-%d'),
            'period_end_date': end_date.strftime('%Y-%m-%d'),
            'search_default_period_applied': 1,
        })
        
        # Base domain for the report
        base_domain = [
            '&',
                '&',
                    '|', 
                        # Warehouse Dispatch records (awaiting_dispatch, dispatch)
                        '&', ('inventory_status', 'in', ['awaiting_dispatch', 'dispatch']), 
                             ('picking_type_code','=','outgoing'),
                        # Current Inventory records (exclude draft, dispatch, cancelled)  
                        '&', ('inventory_status', 'not in', ['draft', 'dispatch', 'cancelled']), 
                             ('picking_type_code','=','incoming'),
                    '|', ('financial_id', '!=', False), ('is_warehouse_inventory', '=', True),
                # Add date filtering for arrival date within or before the period
                '|',
                    ('actual_date_of_arrival', '<=', end_date.strftime('%Y-%m-%d')),
                    ('actual_date_of_arrival', '=', False)
        ]
        
        return {
            'name': report_name,
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'tree,form',
            'views': [
                (self.env.ref('warehousing_system.view_period_storage_report_tree').id, 'tree'),
                (False, 'form')
            ],
            'search_view_id': self.env.ref('warehousing_system.view_period_storage_report_search').id,
            'domain': base_domain,
            'context': context,
            'target': 'current',
        }