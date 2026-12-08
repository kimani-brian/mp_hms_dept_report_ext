# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.mp_finance_insights_ext.tests.hms.common import AUG, HmsDepartmentReportCommon


@tagged('post_install', '-at_install')
class TestDeptReportExt(HmsDepartmentReportCommon):

    # ------------------------------------------------------------ helpers

    def _typed_move(self, lines, invoice_type, **kwargs):
        move = self._move(lines, post=False, **kwargs)
        move.hospital_invoice_type = invoice_type
        move.action_post()
        return move

    def _report_model(self):
        return self.env['mp.hms.department.report'].with_user(self.user).with_context(
            allowed_company_ids=[self.company.id, self.company_2.id])

    def _department_moves(self, department, **options):
        opts = dict(AUG, company_ids=[self.company.id])
        opts.update(options)
        action = self._report_model().get_department_invoices_action(opts, department)
        self.assertEqual(action['res_model'], 'account.move')
        domain = action['domain']
        self.assertEqual(domain[0][:2], ('id', 'in'))
        return set(domain[0][2]), action

    # ----------------------------------------------- every department shown

    def test_departments_without_revenue_show_at_zero(self):
        self._move([self._line(self.p_lab, 100.0)])
        data = self._report()
        codes = self.env['mp.hms.department'].search([]).mapped('code')
        self.assertEqual({b['key'] for b in data['boxes']}, set(codes))
        self.assertEqual({r['key'] for r in data['rows']}, set(codes))
        self.assertEqual(len(data['chart']['labels']), len(codes))
        self.assertEqual(len(data['chart']['values']), len(codes))
        pharmacy = next(b for b in data['boxes'] if b['key'] == 'pharmacy')
        self.assertEqual((pharmacy['net'], pharmacy['share']), (0.0, 0.0))
        self.assertEqual(self._row(data, 'pharmacy')['invoice_count'], 0)
        self.assertEqual(data['boxes'][0]['key'], 'laboratory')
        self.assertIsNone(self._row(data, 'unallocated'))
        self.assertEqual(data['hidden_department_count'], 0)

    def test_totals_are_unchanged_by_the_zero_rows(self):
        self._move([self._line(self.p_lab, 100.0), self._line(self.p_pharmacy, 50.0)])
        data = self._report()
        self.assertEqual(sum(r['net'] for r in data['rows']), data['totals']['net'])
        self.assertEqual(sum(b['net'] for b in data['boxes']), data['totals']['net'])
        self.assertEqual(data['totals']['invoice_count'], 1)

    def test_unallocated_still_shows_only_when_it_has_revenue(self):
        self._move([self._line(None, 40.0), self._line(self.p_lab, 60.0)])
        data = self._report()
        self.assertEqual(self._row(data, 'unallocated')['net'], 40.0)
        self.assertTrue(self._row(data, 'unallocated')['is_unallocated'])

    def test_empty_period_keeps_the_empty_state(self):
        self._move([self._line(self.p_lab, 100.0)])
        data = self._report(date_from='2026-03-01', date_to='2026-03-31')
        self.assertTrue(data['meta']['empty'])
        self.assertEqual(data['rows'], [])
        self.assertEqual(data['boxes'], [])

    def test_zero_value_line_gives_a_zero_box(self):
        self._move([self._line(self.p_lab, 0.0)])
        data = self._report()
        self.assertEqual(self._row(data, 'laboratory')['invoice_count'], 1)
        box = next(b for b in data['boxes'] if b['key'] == 'laboratory')
        self.assertEqual(box['net'], 0.0)
        self.assertEqual(data['hidden_department_count'], 0)

    def test_zero_row_shows_the_change_from_the_previous_period(self):
        self._move([self._line(self.p_lab, 100.0)], day='2026-07-10')
        self._move([self._line(self.p_pharmacy, 30.0)])
        data = self._report()
        lab = self._row(data, 'laboratory')
        self.assertEqual(lab['net'], 0.0)
        self.assertEqual(lab['change'], {'previous_net': 100.0, 'delta': -100.0, 'pct': -100.0})
        radiology = self._row(data, 'radiology')
        self.assertEqual(radiology['change'], {'previous_net': 0.0, 'delta': 0.0, 'pct': None})

    def test_amount_due_is_blank_on_zero_rows_while_a_payment_status_is_selected(self):
        invoice = self._move([self._line(self.p_lab, 100.0)])
        self._pay(invoice)
        data = self._report(payment_states=['paid'])
        self.assertIsNone(self._row(data, 'pharmacy')['amount_due'])
        self.assertEqual(self._row(self._report(), 'pharmacy')['amount_due'], 0.0)

    def test_product_type_grouping_shows_every_product_type(self):
        self.company.mp_hms_department_strategy = 'product_type'
        self._move([self._line(self.p_lab, 100.0)])
        data = self._report()
        selection = self.env['product.template']._fields['hospital_product_type']._description_selection(self.env)
        self.assertEqual({r['key'] for r in data['rows'] if r['key'] != 'unallocated'},
                         {'type_' + key for key, _label in selection})

    # ------------------------------------------- Hospital Invoice Type fallback

    def test_hospital_invoice_type_places_a_line_nothing_else_places(self):
        self._typed_move([self._line(None, 300.0)], 'appointment')
        self._typed_move([self._line(None, 200.0)], 'radiology')
        self._typed_move([self._line(None, 90.0)], 'treatment')
        data = self._report()
        self.assertEqual(self._row(data, 'consultation')['tax_excluded'], 390.0)
        self.assertEqual(self._row(data, 'radiology')['tax_excluded'], 200.0)
        self.assertEqual(self._row(data, 'consultation')['invoice_count'], 2)
        self.assertIsNone(self._row(data, 'unallocated'))

    def test_hospital_invoice_type_is_the_last_fallback(self):
        # The product category beats the invoice type.
        self._typed_move([self._line(self.p_lab, 100.0), self._line(None, 25.0)], 'appointment')
        # So does the line's own source type, and the invoice source it gives the invoice.
        self._typed_move([self._line(None, 40.0, source='radiology'), self._line(None, 5.0)], 'appointment')
        data = self._report()
        self.assertEqual(self._row(data, 'laboratory')['tax_excluded'], 100.0)
        self.assertEqual(self._row(data, 'radiology')['tax_excluded'], 45.0)
        self.assertEqual(self._row(data, 'consultation')['tax_excluded'], 25.0)

    def test_unmapped_or_missing_type_stays_unallocated(self):
        self._move([self._line(None, 70.0)])
        self._typed_move([self._line(None, 30.0)], 'patient')
        self.assertEqual(self._row(self._report(), 'unallocated')['tax_excluded'], 100.0)

    def test_header_strategy_also_uses_the_type(self):
        self.company.mp_hms_department_strategy = 'header'
        self._typed_move([self._line(None, 80.0)], 'laboratory')
        data = self._report()
        self.assertEqual(self._row(data, 'laboratory')['tax_excluded'], 80.0)

    def test_product_type_grouping_ignores_the_invoice_type(self):
        self.company.mp_hms_department_strategy = 'product_type'
        self._typed_move([self._line(None, 80.0)], 'laboratory')
        self.assertEqual(self._row(self._report(), 'unallocated')['tax_excluded'], 80.0)

    def test_a_credit_note_follows_a_type_placed_invoice(self):
        original = self._typed_move([self._line(None, 600.0)], 'appointment')
        self._move([self._line(None, 200.0)], move_type='out_refund', reversed_entry=original)
        row = self._row(self._report(), 'consultation')
        self.assertEqual((row['total'], row['credit_notes'], row['net']), (600.0, 200.0, 400.0))

    def test_invoice_type_constraints(self):
        with self.assertRaises(ValidationError):
            self.dept_lab.invoice_types = 'not_a_type'
        with self.assertRaises(ValidationError):
            self.dept_lab.invoice_types = 'laboratory,pharmacy'  # pharmacy belongs to Pharmacy

    def test_defaults_are_set_on_the_standard_departments(self):
        by_code = {d.code: d.invoice_types for d in self.env['mp.hms.department'].search([])}
        self.assertEqual(by_code['laboratory'], 'laboratory')
        self.assertEqual(by_code['pharmacy'], 'pharmacy')
        self.assertEqual(by_code['consultation'], 'appointment,treatment')

    # ------------------------------------------------ invoices behind a box

    def test_action_lists_the_invoices_behind_the_box(self):
        lab = self._move([self._line(self.p_lab, 100.0)])
        both = self._move([self._line(self.p_lab, 50.0), self._line(self.p_pharmacy, 60.0)])
        pharmacy = self._move([self._line(self.p_pharmacy, 70.0)])
        outside = self._move([self._line(self.p_lab, 10.0)], day='2026-03-01')
        lab_ids, action = self._department_moves('laboratory')
        self.assertEqual(lab_ids, {lab.id, both.id})
        self.assertIn('Laboratory', action['name'])
        self.assertEqual(self._department_moves('pharmacy')[0], {both.id, pharmacy.id})
        self.assertNotIn(outside.id, lab_ids)

    def test_action_includes_credit_notes_and_unallocated(self):
        original = self._move([self._line(self.p_lab, 600.0)])
        credit = self._move([self._line(self.p_lab, 200.0)], move_type='out_refund', reversed_entry=original)
        loose = self._move([self._line(None, 400.0)])
        self.assertEqual(self._department_moves('laboratory')[0], {original.id, credit.id})
        self.assertEqual(self._department_moves('unallocated')[0], {loose.id})

    def test_action_follows_the_report_filters(self):
        paid = self._move([self._line(self.p_lab, 100.0)])
        self._move([self._line(self.p_lab, 100.0)])
        self._pay(paid)
        self.assertEqual(self._department_moves('laboratory', payment_states=['paid'])[0], {paid.id})

    def test_action_follows_the_invoice_type_placement(self):
        move = self._typed_move([self._line(None, 300.0)], 'appointment')
        self.assertEqual(self._department_moves('consultation')[0], {move.id})
        self.assertEqual(self._department_moves('unallocated')[0], set())

    def test_action_for_a_zero_department_is_empty(self):
        self._move([self._line(self.p_lab, 100.0)])
        self.assertEqual(self._department_moves('procedure')[0], set())

    def test_action_rejects_an_unknown_department(self):
        with self.assertRaises(UserError):
            self._department_moves('no_such_department')

    def test_action_needs_report_access(self):
        outsider = new_test_user(self.env, login='hms_ext_outsider', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.env['mp.hms.department.report'].with_user(outsider).get_department_invoices_action(
                dict(AUG), 'laboratory')

    def test_action_agrees_with_the_report_counts(self):
        """Parity: for every department, the listed invoices are the report's invoice
        count, and the listed credit notes are those that moved its figures."""
        original = self._move([self._line(self.p_lab, 600.0), self._line(self.p_pharmacy, 200.0)])
        self._move([self._line(self.p_lab, 150.0)], move_type='out_refund', reversed_entry=original)
        self._move([self._line(self.p_pharmacy, 25.0)], move_type='out_refund')
        self._move([self._line(self.p_lab, 80.0)])
        self._typed_move([self._line(None, 90.0)], 'appointment')
        self._move([self._line(None, 15.0)])
        for options in ({}, {'payment_states': ['paid']}):
            data = self._report(**options)
            for row in data['rows']:
                ids, _action = self._department_moves(row['key'], **options)
                moves = self.env['account.move'].browse(ids)
                invoices = moves.filtered(lambda m: m.move_type == 'out_invoice')
                credits = moves.filtered(lambda m: m.move_type == 'out_refund')
                self.assertEqual(len(invoices), row['invoice_count'], row['key'])
                self.assertEqual(bool(credits), bool(row['credit_notes']), row['key'])

    # ----------------------------------------------------------- PDF

    def test_pdf_keeps_a_bar_for_a_department_at_zero(self):
        self._move([self._line(self.p_lab, 100.0)])
        options = dict(AUG, company_ids=[self.company.id])
        html = self.env['ir.actions.report'].with_user(self.user).with_context(
            allowed_company_ids=[self.company.id])._render_qweb_html(
            'mp_finance_insights_ext.report_hms_department', [], data={'options': options})[0]
        from lxml import html as lxml_html
        doc = lxml_html.fromstring(html)
        bars = doc.xpath('//div[contains(@class, "o_mp_hms_pdf_bar")]')
        codes = self.env['mp.hms.department'].search([]).mapped('code')
        self.assertEqual(len(bars), len(codes))
        self.assertTrue(all(b.get('data-width') is not None for b in bars))
        self.assertEqual(sorted(float(b.get('data-width')) for b in bars)[0], 0.0)
        self.assertEqual(max(float(b.get('data-width')) for b in bars), 100.0)
