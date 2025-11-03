import frappe

def get_context(context):
    app_name = frappe.form_dict.get("app")
    if not app_name:
        frappe.throw("App not specified")

    app = frappe.get_doc("App", app_name)
    context.app = app
    context.title = app.app_name
    return context
 web_idlistack/www/apps.py