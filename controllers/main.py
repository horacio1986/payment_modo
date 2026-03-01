# -*- coding: utf-8 -*-
import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class ModoPCTController(http.Controller):

    # ── Webhook: MODO notifica el resultado del pago ─────────────────────────

    @http.route(
        '/payment/modo_pct/webhook',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
        save_session=False,
    )
    def modo_webhook(self, **kwargs):
        """
        Recibe la notificación de pago de MODO (Aceptador PCT Online).

        MODO llama a esta URL con el resultado del pago.
        Estructura esperada del body JSON:
        {
            "paymentId": "...",
            "status": "APPROVED" | "REJECTED" | "IN_PROCESS" | ...
        }
        """
        try:
            raw_data = request.httprequest.data
            if not raw_data:
                _logger.warning("MODO PCT Webhook: body vacío")
                return request.make_response(
                    json.dumps({'error': 'empty body'}),
                    headers=[('Content-Type', 'application/json')],
                    status=400,
                )

            data = json.loads(raw_data)
            _logger.info("MODO PCT Webhook recibido: %s", data)

            payment_id = data.get('paymentId')
            if not payment_id:
                _logger.warning("MODO PCT Webhook: paymentId ausente en %s", data)
                return request.make_response(
                    json.dumps({'error': 'missing paymentId'}),
                    headers=[('Content-Type', 'application/json')],
                    status=400,
                )

            # Buscar la transacción correspondiente
            tx = request.env['payment.transaction'].sudo().search([
                ('modo_payment_id', '=', payment_id),
                ('provider_code', '=', 'modo_pct'),
            ], limit=1)

            if not tx:
                _logger.warning(
                    "MODO PCT Webhook: no se encontró transacción para paymentId=%s",
                    payment_id,
                )
                # Retornamos 200 para que MODO no reintente indefinidamente
                return request.make_response(
                    json.dumps({'status': 'not_found'}),
                    headers=[('Content-Type', 'application/json')],
                )

            # Procesar el cambio de estado
            tx._process_notification_data(data)

            return request.make_response(
                json.dumps({'status': 'ok'}),
                headers=[('Content-Type', 'application/json')],
            )

        except json.JSONDecodeError as e:
            _logger.error("MODO PCT Webhook: JSON inválido - %s", e)
            return request.make_response(
                json.dumps({'error': 'invalid json'}),
                headers=[('Content-Type', 'application/json')],
                status=400,
            )
        except Exception as e:
            _logger.exception("MODO PCT Webhook: error inesperado")
            return request.make_response(
                json.dumps({'error': 'internal error'}),
                headers=[('Content-Type', 'application/json')],
                status=500,
            )

    # ── Polling: el portal JS consulta el estado de la transacción ───────────

    @http.route(
        '/payment/modo_pct/status/<string:payment_id>',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False,
        save_session=False,
    )
    def modo_check_status(self, payment_id, **kwargs):
        """
        Endpoint de polling para que el portal JS consulte si el pago fue aprobado.

        Retorna JSON con:
        - status: estado Odoo de la transacción (draft/pending/done/cancel/error)
        - redirect_url: URL de redirección cuando el pago fue exitoso
        """
        try:
            tx = request.env['payment.transaction'].sudo().search([
                ('modo_payment_id', '=', payment_id),
                ('provider_code', '=', 'modo_pct'),
            ], limit=1)

            if not tx:
                return request.make_response(
                    json.dumps({'status': 'unknown'}),
                    headers=[('Content-Type', 'application/json')],
                )

            response_data = {
                'status': tx.state,
                'modo_status': tx.modo_status or '',
                'redirect_url': '/payment/status' if tx.state == 'done' else None,
            }

            return request.make_response(
                json.dumps(response_data),
                headers=[('Content-Type', 'application/json')],
            )

        except Exception as e:
            _logger.exception("MODO PCT Status: error consultando estado")
            return request.make_response(
                json.dumps({'status': 'error', 'message': str(e)}),
                headers=[('Content-Type', 'application/json')],
                status=500,
            )
