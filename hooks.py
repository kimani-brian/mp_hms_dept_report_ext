# -*- coding: utf-8 -*-

# Hospital Invoice Type per default department. The department records belong to
# mp_finance_insights_ext and are noupdate, so the values are set here, once, and only
# where a department has none yet. mp_health_package exists only where
# mp_hms_product_pack is installed, so it is added only there. 'patient' and
# 'commission' are not mapped: no department is obviously theirs.
DEFAULT_INVOICE_TYPES = {
    'laboratory': 'laboratory',
    'radiology': 'radiology',
    'pharmacy': 'pharmacy',
    'consultation': 'appointment,treatment',
    'procedure': 'procedure',
    'health_package': 'mp_health_package',
}


def post_init_hook(env):
    allowed = {key for key, _label in
               env['account.move']._fields['hospital_invoice_type']._description_selection(env)}
    departments = env['mp.hms.department'].with_context(active_test=False).search([])
    taken = set()
    for dept in departments:
        taken.update(dept._invoice_type_list())
    for dept in departments:
        wanted = DEFAULT_INVOICE_TYPES.get(dept.code)
        if wanted and not dept.invoice_types:
            kinds = [k for k in wanted.split(',') if k in allowed and k not in taken]
            if kinds:
                dept.invoice_types = ','.join(kinds)
                taken.update(kinds)
