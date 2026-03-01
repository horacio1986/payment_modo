# -*- coding: utf-8 -*-
import base64
import logging
from io import BytesIO

import qrcode

from odoo import fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# Mapeo de estados MODO → estados Odoo
# Fuente: doc Aceptador PCT Online (docs.modo.com.ar)
MODO_STATUS_MAP = {
    'APPROVED':       'done',
    'IN_PROCESS':     'pending',
    'REJECTED':       'cancel',
    'REFUNDED':       'cancel',
    'PARTIAL_REFUND': 'cancel',
    'UNDEFINED':      'pending',
}


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    # ── Campos MODO ──────────────────────────────────────────────────────────
    modo_payment_id = fields.Char(
        string="MODO Payment ID",
        readonly=True,
        copy=False,
    )
    modo_qr_string = fields.Text(
        string="MODO QR String",
        readonly=True,
        copy=False,
    )
    modo_qr_b64 = fields.Text(
        string="MODO QR Image (base64)",
        readonly=True,
        copy=False,
    )
    modo_expires_at = fields.Char(
        string="MODO QR Expira",
        readonly=True,
        copy=False,
    )
    modo_status = fields.Char(
        string="Estado MODO",
        readonly=True,
        copy=False,
    )

    # ── Rendering: genera el QR al mostrar el formulario de pago ─────────────

    def _get_specific_rendering_values(self, processing_values):
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'modo_pct':
            return res

        provider = self.provider_id
        session = cert_path = key_path = None

        try:
            session, cert_path, key_path = provider._get_modo_session()
            payment_data = self._modo_create_payment(session)
        except ValidationError:
            raise
        except Exception as e:
            _logger.exception("MODO PCT - Error inesperado creando pago")
            raise ValidationError(
                _("No se pudo iniciar el pago con MODO. Intentá nuevamente.")
            ) from e
        finally:
            if cert_path or key_path:
                provider._modo_cleanup_session(cert_path, key_path)

        # Persistir datos en la transacción
        self.sudo().write({
            'modo_payment_id': payment_data['paymentId'],
            'modo_qr_string':  payment_data['qrString'],
            'modo_expires_at': payment_data.get('expiresAt', ''),
            'modo_qr_b64':     self._modo_generate_qr_b64(payment_data['qrString']),
        })

        return {
            'qr_b64':     self.modo_qr_b64,
            'expires_at': self.modo_expires_at,
            'payment_id': self.modo_payment_id,
            'tx_ref':     self.reference,
        }

    def _modo_create_payment(self, session):
        """
        Llama al endpoint PCT Online de MODO para crear un pago y obtener el QR.

        Args:
            session: requests.Session con mTLS configurado

        Returns:
            dict con paymentId, qrString, expiresAt (mínimo)
        """
        provider = self.provider_id
        base_url = provider._get_modo_base_url()

        # ⚠️ Endpoint y payload a confirmar con MODO al recibir documentación
        url = f"{base_url}/pct-online/payments"

        payload = {
            'merchantId':   provider.modo_merchant_id,
            'amount':       int(round(self.amount * 100)),  # en centavos ARS
            'currency':     'ARS',
            'reference':    self.reference,
            'description':  f"Pago {self.reference}",
            'callbackUrl':  self._modo_webhook_url(),
            'destinationAccount': {
                'cbu': provider.modo_account_cbu,
            },
        }

        _logger.info(
            "MODO PCT - Creando pago | merchant=%s | amount=%s | ref=%s",
            provider.modo_merchant_id, payload['amount'], self.reference,
        )

        try:
            resp = session.post(url, json=payload, timeout=20)
            resp.raise_for_status()
        except Exception as e:
            _logger.error("MODO PCT - Error en request: %s", e)
            raise ValidationError(
                _("No se pudo conectar con MODO. Verificá la configuración.")
            ) from e

        data = resp.json()
        _logger.info("MODO PCT - Pago creado OK | paymentId=%s", data.get('paymentId'))
        return data

    # ── Webhook: procesa la notificación de MODO ─────────────────────────────

    def _process_notification_data(self, notification_data):
        """Procesa los datos del webhook de MODO y actualiza el estado."""
        super()._process_notification_data(notification_data)
        if self.provider_code != 'modo_pct':
            return

        status = notification_data.get('status', 'UNDEFINED')
        odoo_status = MODO_STATUS_MAP.get(status, 'pending')

        _logger.info(
            "MODO PCT - Webhook recibido | paymentId=%s | status=%s → odoo=%s",
            notification_data.get('paymentId'), status, odoo_status,
        )

        # Guardar el estado MODO original para trazabilidad
        self.sudo().modo_status = status

        if odoo_status == 'done':
            self._set_done()
        elif odoo_status == 'cancel':
            self._set_canceled(
                state_message=_("MODO estado: %s") % status
            )
        # 'pending' → no hace nada, espera próximo webhook o polling

    # ── Utilidades ───────────────────────────────────────────────────────────

    def _modo_webhook_url(self):
        """Retorna la URL pública del webhook para que MODO notifique."""
        base_url = self.provider_id.get_base_url()
        return f"{base_url}/payment/modo_pct/webhook"

    @staticmethod
    def _modo_generate_qr_b64(qr_string):
        """Genera una imagen PNG del QR en base64 a partir del string MODO."""
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=4,
        )
        qr.add_data(qr_string)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = BytesIO()
        img.save(buf, format='PNG')
        return base64.b64encode(buf.getvalue()).decode('utf-8')
