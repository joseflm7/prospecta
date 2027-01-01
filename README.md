<p align="center"><img src="docs/logo.png" alt="Prospecta · Buscador de clientes" width="420"></p>

# Prospecta · buscador de clientes

Herramienta de escritorio para quien vende **páginas web y mejora de perfiles de Google** a negocios locales. Quita las partes lentas de buscar clientes:

| Antes (a mano) | Con Prospecta |
|---|---|
| Buscar negocios uno por uno en Google Maps | Escribes giro y ciudad, y trae hasta 60 negocios de un jalón |
| Revisar a cada uno qué le falta | Detecta sin página web, página que es solo Facebook, pocas fotos, pocas reseñas, sin horario y calificación baja, y les da un puntaje |
| Escribir un mensaje para cada uno | Arma un mensaje personalizado con lo que le falta a ese negocio |
| Copiar el número y abrir WhatsApp | Fila de un clic: se abre WhatsApp con el mensaje listo |
| Buscar ciudad por ciudad | Varios giros en varias ciudades de una tanda (hasta 40 búsquedas), con listas rápidas de ciudades cercanas |
| Adivinar a quién escribirle primero | **Probabilidad de respuesta** aprendida de tus resultados: por giro, ciudad, tamaño y página web. La fila pone primero a los que se parecen a los que sí te contestan |
| Saber qué te funciona | Tabla de respuesta por giro, ciudad y mensaje, y sugerencias de giros parecidos a los que mejor te contestan |
| Recordar a quién ya le escribiste | Estados, notas, historial, **hasta 3 seguimientos** (el último con un mensaje de despedida) y exportación a Excel |
| Ir lento con la fila | **Ronda del día**: primero los seguimientos y luego los nuevos, con atajos de teclado (Enter, E, N, S) |
| Mandar tu presentación a los que contestan | Pestaña "Contestaron": el mensaje con tu video y tu propuesta, listo para enviar |
| Llevar cada página que vendes | Proyectos con etapas, pagos y saldo, lista de pendientes, siguiente paso, dominio y soporte |
| Demostrarle al cliente que su página funciona | Visitas por día, de dónde llegan y desde qué dispositivo (Cloudflare Web Analytics, gratis) y un reporte listo para mandar por WhatsApp |

![Fila de WhatsApp](docs/fila.png)

## Lo que hace y lo que no hace, a propósito

- **No envía WhatsApp automáticamente.** Las reglas de WhatsApp prohíben los envíos masivos y automáticos, y los números que lo hacen terminan bloqueados. Prospecta deja todo listo y tú das clic en enviar. Además lleva un límite diario configurable.
- **No revisa en automático qué números tienen WhatsApp.** También va contra las reglas de WhatsApp. Si el número no tiene WhatsApp, WhatsApp te avisa al abrir el chat y lo marcas con un clic.
- **Correo, en tandas pequeñas.** Cuando un negocio publica su correo (en OpenStreetMap o en su página web), Prospecta puede escribirle en automático, con pausas entre correos, límite diario, tu nombre y cómo pedir la baja.
- **Lista de "no contactar".** A quien pide que no le escribas no vuelve a aparecer, aunque salga en otra búsqueda.
- **Mensajes honestos.** Solo menciona lo que la fuente realmente informa: con OpenStreetMap dice "no aparece una página web", nunca "no tiene".

## Fuentes de datos

| Fuente | Costo | Qué trae |
|---|---|---|
| **Google Places API (New)**, clave con facturación | Cuota gratuita mensual; pide tarjeta | Teléfono, página web, horario, **fotos, reseñas y calificación** |
| Google, **clave demo** | Gratis, sin tarjeta, 100 consultas al día | Teléfono, página web y horario. Google la permite solo para pruebas |
| **OpenStreetMap** (Nominatim + Overpass) | Gratis, sin cuenta | Teléfono, página web y a veces correo; menos negocios en ciudades chicas |

## Uso

**Windows:** descarga `Prospecta.exe` de [Releases](../../releases) y ábrelo. Se abre en tu navegador. Cuando sale una versión nueva, el programa te avisa y se actualiza con un clic (comprueba la huella SHA-256 del archivo antes de cambiarlo); tus datos no se tocan.

**Desde el código:**

```bash
pip install -r requirements.txt
cd web && npm ci && npm run build && cd ..
python escritorio.py
```

Tus prospectos, notas y claves se guardan en un archivo de tu computadora (`%LOCALAPPDATA%\Prospecta` en Windows). La app solo acepta conexiones de la propia computadora.

## Cómo está hecho

- **Backend:** FastAPI + SQLite. Fuentes intercambiables (`app/fuentes/`), normalización de teléfonos de México (+52, 044, 01, varios números en un campo), deduplicación por ID y por teléfono entre fuentes, puntaje de oportunidad y plantillas con variables que se reparten entre los negocios.
- **Seguridad local:** solo responde a `127.0.0.1`/`localhost` (protege contra DNS rebinding), exige una cabecera propia en toda modificación (CSRF) y nunca devuelve las claves guardadas a la interfaz.
- **Trabajos en segundo plano:** envío de correos con pausas aleatorias y búsqueda de correos públicos en las páginas de los negocios, con progreso y botón para detener.
- **Interfaz:** React 19 + Vite, Chart.js para el embudo.
- **Pruebas:** 79 pruebas con Google, OpenStreetMap y Cloudflare simulados (`httpx.MockTransport`) y SMTP falso. Corren en GitHub Actions, y otro flujo arma y prueba el `.exe` de Windows con PyInstaller.

```bash
pip install -r requirements-dev.txt
pytest
```

![Inicio](docs/inicio.png)
![Prospectos](docs/prospectos.png)

*Las capturas usan negocios ficticios.*

---

Hecho por [José Francisco López Macías](https://joseflm7.github.io).
