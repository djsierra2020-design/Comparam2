# Staking Club — venta de acciones de jugadores de poker (MVP con créditos)

Los jugadores profesionales venden un porcentaje de su acción en un torneo y los inversionistas
lo compran con **créditos**. El dinero real nunca pasa por la app: el inversionista le paga al
administrador por fuera (transferencia, Nequi, efectivo…) y este le **carga créditos**; para
cobrar, el administrador le paga y le **retira créditos**.

## Cómo funciona una oferta

1. **El jugador se registra** y completa su perfil (con enlace a sus resultados). **El administrador lo verifica**.
2. **El jugador publica un torneo**: buy-in, % a la venta y *markup* (1 = sin sobreprecio, 1,2 = 20 % más).
   Precio del 1 % = buy-in × markup ÷ 100.
3. **Los inversionistas compran** porcentajes. Sus créditos quedan **en custodia** (no los recibe el jugador todavía).
   Si la oferta se cancela, se devuelven automáticamente.
4. **El administrador cierra la venta** («Cerrar venta e iniciar torneo»): los créditos en custodia pasan al jugador.
5. **El jugador reporta el resultado**: premio cobrado (0 si no cobró) y una prueba (foto o resultados oficiales).
6. **El administrador valida.** Si hubo premio, el jugador le entrega la parte de los inversionistas, el
   administrador se la carga en créditos y al aprobar se reparte: cada inversionista recibe premio × su %.
   Si la prueba no sirve, se rechaza con un motivo y el jugador reporta de nuevo.

## Control del dinero

- **Libro contable de doble entrada**: cada movimiento suma cero entre cuentas (usuario, custodia de la
  oferta y «caja»). Los registros **no se pueden editar ni borrar** (lo impide la base de datos).
- **Créditos en circulación** (panel del administrador) = cargados − retirados = el dinero real que el
  administrador debe tener guardado para responder a todos los usuarios.
- No se puede vender más del % ofrecido, comprar sin saldo, comprar tu propia acción ni retirar más del saldo.

## Usarla en tu computador

```bash
pip install -r requirements.txt
flask --app staking.app:create_app demo          # datos de ejemplo (opcional)
python -m staking                                # → http://localhost:5050
```

Cuentas de ejemplo (contraseña `123456`): `admin@demo.co`, `ana@demo.co` y `leo@demo.co` (jugadores),
`carlos@demo.co` y `maria@demo.co` (inversionistas).

Para una base real, sin datos de ejemplo, crea el administrador:

```bash
flask --app staking.app:create_app crear-admin
```

Variables de entorno: `STAKING_DB` (ruta de la base SQLite; por defecto `staking/instancia/staking.db`) y
`STAKING_SECRET_KEY` (obligatoria en producción para que las sesiones no se cierren al reiniciar).

## Versión de prueba en Render

En Render: **New → Web Service** → repositorio `Comparam2` → rama `ccr-e193535f-u0q953`.
Build command `pip install -r requirements.txt`; start command
`gunicorn "staking.app:create_app()" --bind 0.0.0.0:$PORT --workers 1 --threads 4`;
variables `STAKING_DEMO=1`, `STAKING_DB=/tmp/staking.db` y `STAKING_SECRET_KEY` (cualquier texto largo).
Con `STAKING_DEMO=1` la app arranca con los datos de ejemplo. En el plan gratis la base se borra al
reiniciar, así que sirve solo para probar.

## Pruebas

```bash
python -m pytest -q staking
```

## Pendiente para siguientes versiones

- Publicarla en internet (Render u otro) con disco persistente para la base de datos.
- Agentes (como en PPPoker) que carguen créditos a sus propios clientes.
- Subir fotos de prueba directamente (hoy se pega un enlace).
- Notificaciones (correo / WhatsApp) y recuperación de contraseña.
- Verificación de identidad y términos y condiciones revisados por un abogado.
