# MobiPine HMS Department Report Extras (`mp_hms_dept_report_ext`)

Standalone extension of the HMS Department Report in `mp_finance_insights_ext`.
It does not edit that module. Depends only on `mp_finance_insights_ext`.

## What it does
1. **Every department is shown.** Each configured department gets a box, a chart bar and a
   table row, at 0 when it has no revenue in the period. A period with no invoices at all
   keeps the original empty state. Unallocated still shows only when it has revenue.
2. **Boxes open the invoices behind them.** A click on a department box opens the invoices
   and credit notes behind it (same filters as the box). An invoice with lines in several
   departments is listed under each. This replaces the original click, which only filtered
   the table.
3. **Hospital Invoice Type places invoices.** The invoice's Hospital Invoice Type (Hospital
   Info tab) places lines that nothing else places, as the last fallback after product
   category, the line's source type and the invoice source. Configure it per department
   under Insights > HMS > Configuration > Departments ("Hospital Invoice Types").

Defaults, set once on install where a department has none: appointment and treatment to
Consultation; procedure, laboratory, pharmacy and radiology to their department;
mp_health_package to Health Package (only where `mp_hms_product_pack` is installed).
`patient` and `commission` are not mapped.

## How it hooks in
| Original method | Extension |
|---|---|
| `_select_moves` | also reads each invoice's Hospital Invoice Type |
| `_split_move` | places an otherwise unallocated line by that type |
| `_build_payload` | adds a zero row, box and chart bar for departments without revenue |

New: `get_department_invoices_action`, an OWL patch of the report's box click, a
field `invoice_types` on `mp.hms.department`, and a QWeb
inheritance so a zero-width PDF bar keeps its `data-width`.

## Uninstall
Uninstalling returns the report to its original behaviour and removes the added field.

## Tests
`odoo -d <db> -i mp_hms_dept_report_ext --test-tags /mp_hms_dept_report_ext`

With this module installed, five tests in `mp_finance_insights_ext` that assert the old
"departments without revenue are hidden" behaviour fail by design:
`test_credit_notes_are_positive_and_subtract_in_net`,
`test_header_strategy_groups_by_invoice_source_only`, `test_invoice_source_filter`,
`test_linked_credit_note_follows_the_original_invoice` and
`test_zero_value_line_counts_the_invoice_but_makes_no_box`.
