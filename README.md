# Comparam — apartamento más económico por m² en Bogotá

Escribes un barrio de Bogotá y la app te devuelve la lista de apartamentos
ordenada de **menor a mayor precio por metro cuadrado**. Por defecto solo muestra
anuncios **de dueño directo (sin inmobiliaria)**, junto con su **teléfono**
y un botón de WhatsApp.

## Usarla desde el celular (publicarla gratis en Render)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/djsierra2020-design/Comparam2)

1. Abre el botón de arriba e inicia sesión en Render con tu cuenta de GitHub.
2. Pulsa **Deploy Blueprint** y espera unos minutos.
3. Render te da una dirección tipo `https://comparam-xxxx.onrender.com`: ábrela en el celular.

**Actualización automática:** el archivo `.github/workflows/deploy-render.yml` corre las pruebas
y avisa a Render cada vez que cambia `main`. Requiere guardar el *Deploy Hook* de Render
(Settings → Deploy Hook) como secreto `RENDER_DEPLOY_HOOK` en GitHub
(Settings → Secrets and variables → Actions).

El plan gratis se «duerme» si nadie lo usa; la primera búsqueda después puede tardar ~1 minuto.

## Mis gastos (`/gastos`)

App de gastos personales para responder «¿en qué se me va la plata?». Ábrela en
`https://<tu-app>.onrender.com/gastos` y, desde el menú del navegador, **Agregar a la pantalla
de inicio** (se instala como una app aparte, con su propio ícono).

- **Cierre del día**: cada día te pregunta cuánto tienes **en el banco** y **en efectivo**.
- **Cuadre**: compara con el cierre anterior y con lo que anotaste. Lo que falta aparece como
  **«Se te fueron sin anotar $X»**, y con un toque lo asignas a una categoría.
- **Categorías**: Consignaciones, Transporte, Comida, Póker, Niños y Otros (puedes agregar más).
  Las ganancias de póker se anotan como ingreso, así el resumen muestra el **póker neto**.
- **Resumen** por 7 días, mes, mes pasado o todo: en qué se fue la plata (incluido lo «sin
  explicar»), promedio diario y la evolución de tu dinero.
- **Recordatorio diario**: Ajustes → *Agregar recordatorio diario al calendario* (archivo .ics).
- **Privacidad**: los datos se guardan solo en tu celular (no en el servidor). Descarga una
  copia de seguridad de vez en cuando (Ajustes); también se puede exportar a Excel (CSV).
- Funciona sin internet después de abrirla una vez.

## Landings IA (`/landing`)

Herramienta para crear landing pages de **Google Ads** listas para **WordPress**, con IA.

**Dirección propia (sin el nombre de Comparam):** `render.yaml` incluye el sitio estático
**landings-ia** (gratis y no se «duerme»). En Render: *Blueprints* → el blueprint de este repositorio →
**Sync** (o *New → Blueprint* con este repositorio) y aprueba el servicio nuevo `landings-ia`. Queda en
`https://landings-ia.onrender.com` (si el nombre está ocupado, Render agrega unas letras). Se instala
como app con el botón «Instalar app». También sigue disponible en `https://<tu-app>.onrender.com/landing`.

**Cómo se trabaja**

1. **⚙ IA**: elige el proveedor y pega su clave (queda solo en tu navegador):
   - **Google Gemini**: clave en <https://aistudio.google.com/apikey>. El nivel gratuito tiene límites
     bajos y se satura en horas pico; la suscripción Gemini Advanced **no** incluye la API (para quitar
     límites, «Configurar la facturación» en AI Studio).
   - **OpenRouter** (gratis): clave en <https://openrouter.ai/keys>; con modelo «auto» usa solo modelos
     gratuitos (DeepSeek, Llama, Qwen…) y salta al siguiente si uno está ocupado.
   - **Groq** (gratis y muy rápido): clave en <https://console.groq.com/keys>.
   - **Claude**: de pago, el más estable. «Demostración» funciona sin clave.
2. **Cliente y Playbook**: «+ Nuevo cliente» guarda todo lo que la IA debe saber de ese negocio:
   servicios (también llenan el desplegable del formulario), zonas, **datos reales** (años, reseñas,
   licencias: la IA solo usa esas cifras), tono, teléfono/WhatsApp, logo, colores, estilo
   predeterminado, medición de Google Ads, a dónde llegan los formularios y reglas fijas para la IA.
3. **Nueva landing**: nombre, H1 (opcional), **enfoque** (de marca, servicio específico, urgencia,
   ciudad/zona, oferta), **tipo** (completa SEO local con diagnóstico, servicios, 3 pasos, beneficios,
   mapa y 8–10 preguntas · corta para Google Ads · captura mínima), servicio, ciudad, palabras clave,
   foto principal, fotos de trabajos, posición del formulario, barra fija en celular e instrucciones extra.
4. **Estilo visual**: la IA decide la estructura y los textos, pero con el sistema de diseño de una
   referencia (tipografía, colores, botones, íconos, anclas `#lp-form`/`tel:` y barra fija):
   - *Ref. 1 · Presupuesto*: azul marino + rojo, Montserrat, formulario en tarjeta, franja de confianza.
   - *Ref. 2 · Reparación urgente*: negro + rojo, Oswald en mayúsculas, ciudad resaltada, señales
     numeradas y barra roja «Llama al…».
   - *Desde mis capturas*: la IA copia el diseño completo de las capturas guardadas en el Playbook.
   La cabecera, el formulario, el mapa, el pie y la barra fija los arma la app, así siempre quedan bien.
5. **Criterios fijos del builder** (no hay que pedirlos): títulos contenidos (H1 44–48 px en escritorio,
   30–34 px en móvil; secciones 30–34 / 25–28), secciones de 48–60 px de alto (32–40 en móvil), 3–4 puntos
   por sección (máximo 4 tarjetas, también las de categorías con foto), 4–5 preguntas, sin repetir beneficios, y todo coherente con el
   servicio de la landing (también las opciones del formulario y el nombre del archivo). Si la IA se pasa,
   la app recorta.
6. **Contenido real**: en el Playbook, el **sitio web del cliente** («Leer sitio») da servicios, datos,
   reseñas y fotos reales; las **reseñas reales** (una por línea, «texto — Nombre»), la calificación y el
   enlace a Google arman la sección de reseñas (la IA no inventa reseñas: solo se aceptan textos que
   estén en el Playbook o, tal cual, en el sitio). En cada landing se puede dar una **LP de referencia**
   (URL) para imitar su estructura. El servidor lee las páginas en `/api/leer-url` (solo direcciones
   públicas); si no responde, se usa el lector público r.jina.ai.
7. El formulario **valida** los campos y muestra la confirmación solo si el envío funcionó.
8. Revisa en **Vista previa** (escritorio/celular), edita textos sobre la página o pide cambios con
   «Pedir cambios a la IA», y **guarda** la landing en el cliente.

Cada landing registra la conversión de Google Ads (formulario, WhatsApp, llamadas), guarda
`gclid`/UTM en el formulario y cambia el H1 si la URL final lleva `?kw={keyword}`. También genera
los **textos del anuncio** (15 títulos, 4 descripciones, palabras clave y negativas, CSV para Ads Editor).

**Exportar**: `⬇ HTML` o `⬇ WordPress` (bloque para «HTML personalizado»/Elementor y plantilla de
página PHP). Los clientes y landings se guardan en el navegador del equipo donde se crean.

## Alertas NBA (`/nba`)

Avisa en vivo cuando un partido de la NBA entra en una situación que, en el historial, terminó
igual **80 % o más** de las veces (el umbral se cambia en Ajustes). Ábrela en
`https://<tu-app>.onrender.com/nba` y agrégala a la pantalla de inicio.

**De dónde salen los datos:** marcador público de ESPN (puntos por cuarto y línea de puntos
pre-partido). La tarea **NBA historial** de GitHub Actions (`.github/workflows/nba.yml`) descarga
las últimas 3 temporadas (~3.700 partidos) en `data/nba/partidos.json` cada mañana. La primera vez
corre sola al llegar a `main`; también se puede correr a mano en *Actions → NBA historial → Run workflow*.

**Momentos que revisa:** fin del 1.er cuarto, medio tiempo y fin del 3.er cuarto.

**Patrones:**
- *El que va ganando gana el partido*, según la ventaja (1-3, 4-6, 7-9, 10-12, 13-15, 16-19, 20+) y si es local.
- *El que pierde al medio tiempo pierde el 3.er o el 4.º cuarto.*
- *Más / menos puntos que la línea* según el ritmo: puntos que llevan contra los que «tocaban» por la línea.
- *Líneas de puntos* del partido y de cada equipo que se superaron (o no se alcanzaron) en 80 % de los
  casos parecidos, con una calculadora para la línea en vivo de tu casa de apuestas.

Cada alerta muestra la probabilidad, cuántos partidos la respaldan (mínimo 30), la **validación**
(el patrón calculado sin la última temporada y comprobado en ella) y la **cuota mínima** (1 ÷
probabilidad): por debajo de esa cuota la apuesta pierde plata a largo plazo, aunque acierte mucho.

Avisos con sonido, vibración y notificación **mientras la app esté abierta** (revisa cada 45 s;
opción de mantener la pantalla encendida). Terminal: `python -m comparam.nba patrones`.

## Instalación

```bash
pip install -r requirements.txt
```

## Uso

### Web
```bash
python app.py          # abre http://localhost:5000
```
Escribe el barrio (con autocompletado), elige venta o arriendo y busca.
Filtros: incluir inmobiliarias, solo con teléfono, área mínima, precio máximo y fuentes.

API JSON: `GET /api/buscar?barrio=Cedritos&operacion=venta&con_telefono=1`

### Terminal
```bash
python -m comparam.cli Cedritos
python -m comparam.cli "Chicó Navarra" --arriendo --con-telefono --exportar resultados.csv
python -m comparam.cli Cedritos --fuente ejemplo     # datos de ejemplo, sin internet
```

## Cómo funciona

1. **Fuentes**: Finca Raíz, Metrocuadrado, Ciencuadras, Habi y Houm (estos dos son empresas: sus anuncios cuentan para el precio del m² del barrio pero no como dueño directo) (`comparam/sources/portales.py`),
   más cualquier CSV propio (`--csv archivo.csv` o variable `COMPARAM_CSV`).
2. **Extracción**: los portales incrustan los resultados como JSON en el HTML
   (`__NEXT_DATA__`, JSON-LD…). El extractor genérico (`comparam/sources/extractor.py`)
   recorre ese JSON y reconoce cualquier objeto con precio y área, así que resiste
   cambios menores en la estructura de los portales.
3. **Dueño directo vs. inmobiliaria**: usa el tipo de anunciante que publica el portal
   y, si no existe, el texto del anuncio («dueño directo», «sin intermediarios»,
   «abstenerse inmobiliarias», «SAS», «inmobiliaria»…). Ver `comparam/parsing.py`.
4. **Teléfonos**: se toman de los campos de contacto del anuncio, del texto de la
   descripción (celulares `3xx xxx xxxx` y fijos `601 xxx xxxx`) y, para anuncios de
   dueño directo sin teléfono, de los enlaces `tel:`/WhatsApp de la ficha del anuncio.
5. Se eliminan duplicados entre portales y se ordena por precio/m².
6. **Precio de oferta del m² de la zona**: mediana del precio/m² de todos los anuncios encontrados
   en el barrio (dueños directos e inmobiliarias, antes de los filtros). Cada apartamento
   muestra cuánto está por debajo o por encima de ese valor. La página indica con cuántos
   anuncios se calculó y permite ver la lista. No es el avalúo catastral.

### Buscar en toda Bogotá
Botón **«Buscar en toda Bogotá»** (o `python -m comparam.cli` sin barrio). La app lee varias
páginas de cada portal para toda la ciudad, agrupa los anuncios por barrio, calcula la mediana
del precio del m² de cada barrio (con al menos 3 anuncios) y ordena los de dueño directo por
**cuánto más baratos están frente a su propio barrio**. Solo abre la ficha de los 15 mejores
para buscar teléfonos. Los resultados se guardan 15 minutos para que cambiar filtros sea rápido.

Páginas por portal: variable `COMPARAM_PAGINAS_CIUDAD` (por defecto 5). Más páginas = más
anuncios de dueño directo, pero la búsqueda tarda más.

### Metrocuadrado, Habi y Houm (navegador en la revisión diaria)
Estos portales cargan los anuncios con JavaScript y abrirlos con navegador en Render (512 MB) daba
error 502. Por eso la revisión diaria de GitHub instala Chromium y los abre una vez al día
(`COMPARAM_NAVEGADOR=1`, `COMPARAM_PAGINAS_NAVEGADOR=3`); sus anuncios quedan en el historial y la
app los muestra desde ahí (`comparam/sources/guardados.py`, anuncios vistos en las últimas 48 h).

### Habi y Houm (navegador)
Estos portales cargan los anuncios con JavaScript, así que se abren con un navegador sin ventana
(Playwright + Chromium). En Render: **Build Command** `bash build.sh` y **Start Command**
`gunicorn app:app --bind 0.0.0.0:$PORT --timeout 300 --workers 1 --threads 4`. Está **apagado por
defecto** (en Render daba error 502); se enciende con `COMPARAM_NAVEGADOR=1`.

### Envío diario de anuncios nuevos
Cada mañana (6:00 a.m. Bogotá) GitHub Actions corre `python -m comparam.diario`
(`.github/workflows/diario.yml`): revisa los barrios de `data/diario_config.json`, guarda el
historial en `data/historial/anuncios.json` (primera y última vez visto, cambios de precio, fecha de
publicación si el portal la da) y el resumen del día en `data/diario/AAAA-MM-DD.json`. Luego
actualiza Render. La página **/nuevos** muestra los dueños directos nuevos con el mensaje listo
para WhatsApp. El primer día solo se guarda el punto de partida. No se guardan nombres ni
teléfonos (el repositorio es público).

### Si un portal cambia su URL
Las URL de búsqueda se pueden cambiar sin tocar código:
```bash
export COMPARAM_URL_FINCARAIZ="https://www.fincaraiz.com.co/{operacion}/apartamentos/{barrio}/bogota/pagina{pagina}"
export COMPARAM_URL_CIUDAD_FINCARAIZ="https://www.fincaraiz.com.co/{operacion}/apartamentos/bogota/pagina{pagina}"
```

### Importar tus propios anuncios (CSV)
Columnas reconocidas: `titulo, barrio, operacion, precio, area_m2, telefono,
publicado_por, habitaciones, banos, url, descripcion` (ver `data/ejemplo.csv`).

## Limitaciones
- Algunos portales ocultan el teléfono tras un botón «Ver teléfono» que exige
  iniciar sesión; en esos casos la app muestra «Teléfono no publicado — ver anuncio».
- Los portales pueden bloquear consultas automáticas o cambiar su estructura; cada
  fuente falla de forma independiente y el error se muestra sin detener la búsqueda.
- Usa la herramienta de forma razonable (pocas páginas, con pausas) y respeta los
  términos de uso de cada portal. Los teléfonos son datos personales: úsalos solo para
  contactar sobre el inmueble.
- `data/ejemplo.csv` contiene datos **ficticios** solo para probar la app.

## Pruebas
```bash
python -m pytest
```
