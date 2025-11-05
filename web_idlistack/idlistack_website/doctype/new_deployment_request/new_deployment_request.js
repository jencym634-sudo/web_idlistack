// Copyright (c) 2025, T4GC and contributors
// For license information, please see license.txt

// frappe.ui.form.on("New Deployment Request", {
// 	refresh(frm) {

// 	},
// });
frappe.ui.form.on('New Deployment Request', {
    refresh: function (frm) {
        // initialize once per form
        setup_realtime_listener(frm);
        setup_progress_bar(frm);
    },
    deploy: function (frm) {
        frappe.call({
            method: 'web_idlistack.api.start_deployment_process',
            args: {
                docname: frm.doc.name
            },
            callback: function (r) {
                if (!r.exc) {
                    frappe.show_alert({
                        message: __(r.message.message),
                        indicator: 'green'
                    }, 5);
                }
            }
        });
    }
});

function setup_progress_bar(frm) {
    const field = frm.fields_dict.deployment_progress;
    if (!field) return; // make sure field exists

    // Create HTML structure inside the field wrapper
    const wrapper = field.$wrapper;
    wrapper.html(`
        <div style="padding:10px;">
            <div id="progress-message" style="margin-bottom:6px;">Waiting for deployment...</div>
            <div class="progress" style="height:20px;">
                <div id="progress-bar" class="progress-bar progress-bar-striped progress-bar-animated" 
                     role="progressbar" style="width: 0%;" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100">
                </div>
            </div>
        </div>
    `);

    // Subscribe to realtime event
    frappe.realtime.on('deployment_progress', (data) => {
        if (data.docname !== frm.doc.name) return; // only update this form’s record

        const bar = wrapper.find('#progress-bar');
        const msg = wrapper.find('#progress-message');

        bar.css('width', `${data.percent}%`);
        bar.attr('aria-valuenow', data.percent);
        msg.text(data.msg);

        // Optional: when 100%, mark as success
        if (data.percent === 100) {
            bar.removeClass('progress-bar-animated');
            bar.addClass('bg-success');
            msg.text('✅ ' + data.msg);
        }
    });
}
