# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HmsDepartment(models.Model):
    _inherit = 'mp.hms.department'

    invoice_types = fields.Char(
        string='Hospital Invoice Types',
        help="Comma separated Hospital Invoice Type values from the invoice's Hospital Info "
             "tab, for example 'laboratory' or 'appointment,treatment'. The last fallback, "
             "used when neither the line's product category, its own source type nor the "
             "invoice's Invoice Source places the line.",
    )

    def _invoice_type_list(self):
        self.ensure_one()
        return [s.strip() for s in (self.invoice_types or '').split(',') if s.strip()]

    @api.constrains('invoice_types', 'active')
    def _check_invoice_types(self):
        allowed = {key for key, _label in
                   self.env['account.move']._fields['hospital_invoice_type']._description_selection(self.env)}
        seen = {}
        for dept in self.search([('active', '=', True)]):
            for kind in dept._invoice_type_list():
                if kind not in allowed:
                    raise ValidationError(_(
                        "Department %(dept)s: '%(kind)s' is not a Hospital Invoice Type. "
                        "Allowed: %(allowed)s", dept=dept.name, kind=kind,
                        allowed=', '.join(sorted(allowed))))
                if kind in seen and seen[kind] != dept:
                    raise ValidationError(_(
                        "Hospital Invoice Type '%(kind)s' is set on both %(a)s and %(b)s.",
                        kind=kind, a=seen[kind].name, b=dept.name))
                seen[kind] = dept
