# -*- coding: utf-8 -*-
{
    'name': 'MobiPine HMS Department Report Extras',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Department report: every department shown, clickable boxes that open the '
               'invoices behind them, and invoices placed by Hospital Invoice Type',
    'description': """
Extends the HMS Department Report of mp_finance_insights_ext without editing it.

* Every configured department shows a box, a chart bar and a table row, at 0 when
  it has no revenue in the period.
* A click on a department box opens the invoices and credit notes behind it.
* The invoice's Hospital Invoice Type (Hospital Info tab) places lines that nothing
  else places, so they stop landing in Unallocated. Configured per department in
  Insights > HMS > Configuration > Departments.

Uninstalling this module returns the report to its original behaviour.
""",
    'depends': ['mp_finance_insights_ext'],
    'data': [
        'views/department_views.xml',
        'report/department_report_pdf.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'assets': {
        'web.assets_backend': [
            'mp_hms_dept_report_ext/static/src/department_report/*.js',
            'mp_hms_dept_report_ext/static/src/department_report/*.xml',
        ],
    },
    'author': 'MobiPine Limited',
    'website': 'https://mobipine.com',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
