# -*- coding: utf-8 -*-
"""Extends the HMS Department report of mp_finance_insights_ext, without editing it.

Three additions, each through a method the original already has:

* _select_moves  also reads each invoice's Hospital Invoice Type.
* _split_move    places a line nothing else places by that type, instead of Unallocated.
* _build_payload adds a row, box and chart bar, at 0, for every department that had no
                 revenue in the period.

get_department_invoices_action returns the invoices behind one department's figures.
"""
from collections import defaultdict, namedtuple

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

# Private helpers of the original module: the resolver, the invoice row type, the
# placeholder department code and the cent allocator. Imported rather than copied so
# the two modules cannot drift apart on how an amount is split.
from odoo.addons.mp_finance_insights_ext.models.hms.department_report import (
    UNALLOCATED, DepartmentResolver, MoveRow, _allocate)

MoveRowWithType = namedtuple('MoveRowWithType', MoveRow._fields + ('hospital_invoice_type',))


class _TypedResolver:
    """Wraps the original resolver for one invoice: a line the resolver leaves in
    Unallocated goes to `fallback`, the department that owns the invoice's Hospital
    Invoice Type. Category, line source type and invoice source keep their priority."""

    def __init__(self, base, fallback):
        self._base = base
        self._fallback = fallback

    def resolve(self, *args, **kwargs):
        code = self._base.resolve(*args, **kwargs)
        return self._fallback if code == UNALLOCATED else code


class HmsDepartmentReport(models.AbstractModel):
    _inherit = 'mp.hms.department.report'

    # ------------------------------------------------ Hospital Invoice Type

    @api.model
    def _select_moves(self, domain):
        rows, ids = super()._select_moves(domain)
        if not rows:
            return rows, ids
        # Same ids the original's ORM search returned, so record rules already apply.
        self.env['account.move'].flush_model(['hospital_invoice_type'])
        self.env.cr.execute(SQL(
            "SELECT id, hospital_invoice_type FROM account_move WHERE id = ANY(%s)", list(ids)))
        kinds = dict(self.env.cr.fetchall())
        return {i: MoveRowWithType(*row, kinds.get(i)) for i, row in rows.items()}, ids

    @api.model
    def _type_departments(self, resolver):
        """{Hospital Invoice Type: department code}, read once per resolver (one report call)."""
        mapping = getattr(resolver, '_hospital_type_map', None)
        if mapping is None:
            departments = self.env['mp.hms.department'].search_fetch([], ['code', 'invoice_types'])
            mapping = {kind: dept.code for dept in departments for kind in dept._invoice_type_list()}
            resolver._hospital_type_map = mapping
        return mapping

    @api.model
    def _split_move(self, move, rows, resolver, scale):
        kind = getattr(move, 'hospital_invoice_type', None)
        # Not for the Hospital Product Type grouping: its rows are product types.
        if kind and resolver.strategy != 'product_type':
            fallback = self._type_departments(resolver).get(kind)
            if fallback:
                resolver = _TypedResolver(resolver, fallback)
        return super()._split_move(move, rows, resolver, scale)

    # ------------------------------------------------ every department shown

    @api.model
    def _build_payload(self, opts, current, previous, previous_opts):
        payload = super()._build_payload(opts, current, previous, previous_opts)
        if payload['meta']['empty']:
            return payload  # a period with no invoices keeps the original empty state
        resolver = current['resolver']
        scale = 10 ** opts['currency'].decimal_places
        show_due = not opts['payment_states']
        previous_buckets = previous['buckets'] if previous is not None else None

        rows = payload['rows']
        present = {r['key'] for r in rows}
        for code in resolver.order:
            if code in present:
                continue
            change = None
            if previous_buckets is not None:
                bucket = previous_buckets.get(code)
                before = (bucket.total - bucket.credit) if bucket else 0
                change = {
                    'previous_net': before / scale,
                    'delta': -before / scale,
                    'pct': round(100.0 * -before / abs(before), 2) if before else None,
                }
            rows.append({
                'key': code,
                'name': resolver.names.get(code, _("Unallocated")),
                'is_unallocated': False,
                'invoice_count': 0,
                'gross': 0.0,
                'discount': 0.0,
                'tax_excluded': 0.0,
                'tax': 0.0,
                'total': 0.0,
                'credit_notes': 0.0,
                'credit_notes_tax_excluded': 0.0,
                'net': 0.0,
                'share': 0.0,
                'average_invoice': None,
                'amount_due': 0.0 if show_due else None,
                'patients': 0,
                'change': change,
            })
        # The original's order: highest net first, Unallocated last among equals, then name.
        rows.sort(key=lambda r: (-r['net'], r['is_unallocated'], r['name']))

        payload['boxes'] = [{'key': r['key'], 'name': r['name'], 'net': r['net'], 'share': r['share'],
                             'is_unallocated': r['is_unallocated']} for r in rows]
        payload['chart'] = {'labels': [b['name'] for b in payload['boxes']],
                            'values': [b['net'] for b in payload['boxes']]}
        payload['hidden_department_count'] = 0
        return payload

    # ------------------------------------------------ invoices behind a box

    @api.model
    def get_department_invoices_action(self, options=None, department=None):
        """The invoices and credit notes behind one department's figures, as a list
        action, for the same options the report was loaded with. An invoice with lines
        in several departments is listed under each of them, as the report counts it."""
        self._check_report_access()
        opts = self._sanitize_options(options or {})
        resolver = DepartmentResolver(self.env, opts['strategy'])
        if department != UNALLOCATED and department not in resolver.names:
            raise UserError(_("Unknown department: %s", department))
        move_ids = sorted(self._department_move_ids(opts, resolver).get(department, ()))
        list_view = self.env.ref('account.view_out_invoice_tree', raise_if_not_found=False)
        return {
            'type': 'ir.actions.act_window',
            'name': _("%(department)s: invoices and credit notes, %(date_from)s to %(date_to)s",
                      department=resolver.names.get(department, _("Unallocated")),
                      date_from=fields.Date.to_string(min(opts['effective_from'].values())),
                      date_to=fields.Date.to_string(opts['date_to'])),
            'res_model': 'account.move',
            'views': [(list_view.id if list_view else False, 'list'), (False, 'form')],
            'view_mode': 'list,form',
            'domain': [('id', 'in', move_ids)],
            'context': {'default_move_type': 'out_invoice', 'create': False},
            'help': _("No invoices or credit notes in this department for this period."),
            'target': 'current',
        }

    @api.model
    def _department_move_ids(self, opts, resolver):
        """{department code: set of move ids}. Follows the original _aggregate step by
        step (same moves, same payment status rule, same credit note allocation), keeping
        the ids it discards. Tests compare it with the report's own counts."""
        scale = 10 ** opts['currency'].decimal_places
        rows, move_ids = self._select_moves(self._move_domain(opts))
        wanted_originals = {r.reversed_entry_id for r in rows.values()
                            if r.move_type == 'out_refund' and r.reversed_entry_id} - rows.keys()
        if wanted_originals:
            readable, _ids = self._select_moves([('id', 'in', sorted(wanted_originals))])
            rows.update(readable)

        in_period = [rows[i] for i in move_ids]
        credit_notes = [r for r in in_period if r.move_type == 'out_refund']
        if opts['payment_states']:
            wanted = set(opts['payment_states'])
            invoices = [r for r in in_period if r.move_type == 'out_invoice' and r.payment_state in wanted]
            credit_notes = [
                r for r in credit_notes
                if (rows[r.reversed_entry_id].payment_state if r.reversed_entry_id in rows else r.payment_state) in wanted]
        else:
            invoices = [r for r in in_period if r.move_type == 'out_invoice']
        originals = {r.reversed_entry_id for r in credit_notes if r.reversed_entry_id in rows}

        companies = self.env['res.company'].browse(opts['company_ids'])
        rows_by_move = defaultdict(list)
        line_move_ids = {r.id for r in invoices} | {r.id for r in credit_notes} | originals
        for move_id, *rest in self._line_rows(sorted(line_move_ids), self._discount_products(companies)):
            rows_by_move[move_id].append(tuple(rest))

        members = defaultdict(set)
        for inv in invoices:
            _parts, present = self._split_move(inv, rows_by_move[inv.id], resolver, scale)
            for dept in present:
                members[dept].add(inv.id)

        for credit in credit_notes:
            credit_untaxed_c = round(-credit.amount_untaxed_signed * scale)
            credit_total_c = round(-credit.amount_total_signed * scale)
            target = None
            original = rows.get(credit.reversed_entry_id) if credit.reversed_entry_id else None
            if original:
                orig_parts, _present = self._split_move(original, rows_by_move[original.id], resolver, scale)
                weights = {d: v[1] for d, v in orig_parts.items() if d != UNALLOCATED}
                if any(w > 0 for w in weights.values()):
                    target = weights
            if target is None:
                own_parts, _present = self._split_move(credit, rows_by_move[credit.id], resolver, scale)
                target = {d: v[1] for d, v in own_parts.items()}
            totals = _allocate(credit_total_c, target) or {UNALLOCATED: credit_total_c}
            untaxeds = _allocate(credit_untaxed_c, target) or {UNALLOCATED: credit_untaxed_c}
            for dept in set(totals) | set(untaxeds):
                if totals.get(dept) or untaxeds.get(dept):
                    members[dept].add(credit.id)
        return members
