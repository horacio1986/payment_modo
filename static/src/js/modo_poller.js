/** @odoo-module **/

/**
 * MODO PCT Online - Payment Status Poller
 * Archivo: payment_modo/static/src/js/payment_modo_form.js
 *
 * ⚠️  Renombrá modo_poller.js → payment_modo_form.js
 *     para que coincida con el __manifest__.py
 */

const POLL_INTERVAL_MS  = 3000;        // consulta cada 3 segundos
const MAX_DURATION_MS   = 10 * 60 * 1000; // se detiene a los 10 minutos

function initModoPoller() {
    const poller = document.getElementById('modo_status_poller');
    if (!poller) return; // no estamos en la página de pago MODO

    const paymentId = poller.dataset.paymentId;
    if (!paymentId) return;

    const statusDiv = document.getElementById('modo_payment_status');
    const errorDiv  = document.getElementById('modo_payment_error');

    let elapsed = 0;

    const intervalId = setInterval(async () => {
        elapsed += POLL_INTERVAL_MS;

        // ── Timeout ──────────────────────────────────────────────────────────
        if (elapsed >= MAX_DURATION_MS) {
            clearInterval(intervalId);
            if (statusDiv) {
                statusDiv.innerHTML = `
                    <div class="alert alert-warning mt-2">
                        El tiempo de espera expiró.
                        <a href="" class="alert-link">Recargá la página</a>
                        para verificar el estado.
                    </div>`;
            }
            return;
        }

        // ── Consultar estado al backend Odoo ─────────────────────────────────
        try {
            const resp = await fetch(
                `/payment/modo_pct/status/${encodeURIComponent(paymentId)}`,
                { method: 'GET', headers: { 'Accept': 'application/json' } }
            );

            if (!resp.ok) {
                console.warn('MODO poller: respuesta HTTP', resp.status);
                return; // error transitorio, reintentar en el próximo tick
            }

            const data = await resp.json();

            // ── Pago aprobado ─────────────────────────────────────────────────
            if (data.status === 'done') {
                clearInterval(intervalId);

                if (statusDiv) {
                    statusDiv.innerHTML = `
                        <div class="alert alert-success mt-2">
                            <strong>✓ ¡Pago aprobado!</strong> Redirigiendo...
                        </div>`;
                }

                setTimeout(() => {
                    window.location.href = data.redirect_url || '/payment/status';
                }, 1500);
            }

            // ── Pago rechazado / cancelado ────────────────────────────────────
            else if (data.status === 'cancel') {
                clearInterval(intervalId);

                // Ocultar spinner
                if (statusDiv) statusDiv.classList.add('d-none');

                // Mostrar alerta de error (ya existe en el template)
                if (errorDiv) errorDiv.classList.remove('d-none');
            }

            // 'pending' / 'draft' → seguir esperando

        } catch (err) {
            // Error de red transitorio: loguear pero NO detener el polling
            console.error('MODO poller: error de red', err);
        }

    }, POLL_INTERVAL_MS);
}

// ── Punto de entrada compatible con Odoo 18 ──────────────────────────────────
// Odoo 18 carga los assets después del DOMContentLoaded estándar,
// por eso usamos ambos eventos como fallback.
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initModoPoller);
} else {
    // El DOM ya está listo (caso frecuente en navegación SPA de Odoo)
    initModoPoller();
}
```

---

## Acción requerida de tu parte

**Renombrá el archivo:**
```
static/src/js/modo_poller.js  →  static/src/js/payment_modo_form.js