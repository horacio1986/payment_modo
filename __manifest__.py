{
    'name': 'Payment Modo',
    'version': '1.0.0',
    'category': 'Accounting/Payment',
    'summary': 'Módulo de integración de pagos con MODO',
    'description': 'Integración de pasarela de pagos MODO para Odoo',
    'author': 'Tu Empresa',
    'website': 'https://tuempresa.com',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'account',
        'payment',
    ],
    'data': [
        'data/payment_provider_data.xml',
        'views/payment_modo_templates.xml',
        'views/payment_provider_views.xml'
    ],
    'assets': {
        'web.assets_frontend': [
            'payment_modo/static/src/js/payment_form.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'application': False,
}
