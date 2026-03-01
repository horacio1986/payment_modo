# -*- coding: utf-8 -*-
import os
import tempfile
import logging
import requests

from odoo import fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('modo_pct', 'MODO PCT Online')],
        ondelete={'modo_pct': 'set default'},
    )

    # ── Credenciales mTLS ────────────────────────────────────────────────────
    modo_cert_pem = fields.Text(
        string="Certificado TLS (.pem)",
        help="Certificado de cliente provisto por MODO para autenticación mTLS.",
        groups='base.group_system',
    )
    modo_key_pem = fields.Text(
        string="Clave Privada TLS (.pem)",
        help="Clave privada correspondiente al certificado mTLS.",
        groups='base.group_system',
    )

    # ── Datos del Merchant ───────────────────────────────────────────────────
    modo_merchant_id = fields.Char(
        string="Merchant ID",
        help="Identificador de comercio asignado por MODO.",
    )
    modo_account_cbu = fields.Char(
        string="CBU/CVU destino",
        help="CBU o CVU de la cuenta donde se acreditarán los pagos.",
    )

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _get_modo_base_url(self):
        """Retorna la URL base de la API MODO según el estado del proveedor."""
        self.ensure_one()
        if self.state == 'test':
            # URL de sandbox — confirmar con MODO al recibir credenciales
            return 'https://api.preprod.modo.com.ar'
        return 'https://api.modo.com.ar'

    def _get_modo_session(self):
        """
        Crea y retorna una sesión requests configurada con mTLS.

        Escribe los PEM en archivos temporales (necesario para requests).
        El llamador es responsable de eliminar los archivos con
        _modo_cleanup_session().

        Returns:
            tuple: (session, cert_path, key_path)
        """
        self.ensure_one()

        if not self.modo_cert_pem or not self.modo_key_pem:
            raise UserError(_(
                "MODO PCT: Faltan el certificado o la clave TLS. "
                "Configurálos en el proveedor de pago."
            ))

        session = requests.Session()

        # Archivos temporales con delete=False para que persistan
        # hasta que el llamador los limpie explícitamente
        cert_file = tempfile.NamedTemporaryFile(
            mode='w', suffix='.pem', delete=False, prefix='modo_cert_'
        )
        cert_file.write(self.modo_cert_pem)
        cert_file.flush()
        cert_file.close()

        key_file = tempfile.NamedTemporaryFile(
            mode='w', suffix='.pem', delete=False, prefix='modo_key_'
        )
        key_file.write(self.modo_key_pem)
        key_file.flush()
        key_file.close()

        session.cert = (cert_file.name, key_file.name)
        # Verificación SSL del servidor de MODO (producción)
        session.verify = True

        return session, cert_file.name, key_file.name

    @staticmethod
    def _modo_cleanup_session(cert_path, key_path):
        """Elimina los archivos temporales del certificado mTLS."""
        for path in (cert_path, key_path):
            try:
                if path and os.path.exists(path):
                    os.unlink(path)
            except OSError as e:
                _logger.warning("MODO PCT: No se pudo eliminar archivo temporal %s: %s", path, e)
