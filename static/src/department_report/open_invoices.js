/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { HmsDepartmentReport } from "@mp_finance_insights_ext/hms/department_report/department_report";

/** A click on a department box opens the invoices and credit notes behind it, as an
 * ordinary list built on the server from the same options as the box's own figures.
 * This replaces the original behaviour, which only filtered the table below. */
patch(HmsDepartmentReport.prototype, {
    async onSelectDepartment(key) {
        const action = await this.orm.call("mp.hms.department.report", "get_department_invoices_action", [
            this.rpcOptions(),
            key,
        ]);
        await this.action.doAction(action);
    },
});
