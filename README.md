# Monitor de fraude y lavado

Portal local que reúne noticias y documentos públicos sobre fraude, lavado de activos y hackeos vinculados a bancos, billeteras y PSP en Argentina. Agrupa las notas en casos únicos, estima el dinero de cada caso y lo muestra en un calendario y una vista de análisis.

No usa IA ni servicios pagos. Requiere Python 3.10 o superior, sin dependencias.

> **Uso responsable.** Los datos se leen con reglas automáticas y pueden tener errores. Que una persona o empresa aparezca en un caso no significa que sea responsable: puede ser víctima, denunciante o alguien sin condena. Verificá siempre en la fuente original. Este repositorio contiene solo el código; no incluye noticias ni bases de datos.

- **Abrir:** doble clic en `iniciar.bat` (o `python app.py`). Queda en http://127.0.0.1:9765 y solo se ve desde esta computadora.
- **Actualizar:** botón «Actualizar». Con el portal abierto, también se actualiza solo cada 12 horas.
- **Primera vez:** el portal arranca vacío y junta lo reciente en unos minutos. Para sumar historia, corré la carga histórica (ver «Fuentes»).
- **Datos:** `datos/portal.db`, que se crea solo y no se sube al repositorio. Para respaldar, copiá la carpeta `datos` con el portal cerrado.
- **Pruebas:** `python pruebas.py`.

## Qué incluye

| Sección | Contenido |
|---|---|
| Eventos | Total en dólares, calendario por días o semanas y ficha de cada caso para confirmar, corregir el monto, unir o separar notas |
| Análisis | Series de tiempo, movimientos, etapa judicial, modalidad, provincia, seguimiento de hackeos y cruce con sanciones de la UIF |
| Documentos judiciales | Sanciones de la UIF y sumarios de jurisprudencia de SAIJ |
| Fuentes | Estado de la última lectura, notas descartadas y alta manual de enlaces |

## Archivos

| Archivo | Función |
|---|---|
| `app.py` | Servidor local y API |
| `recolector.py` | Fuentes, lectura de notas y agrupación en casos |
| `extraer.py` | Reglas de relevancia, montos, entidades, etapa y modalidad |
| `base.py` | Base SQLite y conversión a dólares |
| `seguimiento.py` | Del hackeo a la estafa, 90 días |
| `cruce_uif.py` | Cruce con empresas sancionadas |
| `web/` | Interfaz, sin librerías externas |
| `pruebas.py` | Pruebas de las reglas, con ejemplos ficticios |

## Cómo decide

| Tema | Regla |
|---|---|
| Repetidos | Cada caso es un evento. Para sumarse, una nota tiene que parecerse al menos a un tercio de las notas del caso; que mencione de paso a la misma persona no alcanza. Una nota nueva del mismo caso se suma como novedad; no crea otro evento ni vuelve a sumar dinero. |
| Monto | Un monto por caso (si confirmaste el caso, no cambia por notas nuevas): fuente oficial primero, después título y bajada, después el texto. Multas, embargos y dinero secuestrado se guardan pero no suman. Una cifra de US$ 500 M o más no suma sola: hay que cargarla desde la ficha. |
| Total | En dólares, al tipo de cambio oficial del BCRA del día de la primera noticia. Separa lo confirmado por vos de lo que falta revisar. |
| Sobreseimiento | Se marca según lo último que informen el título o la bajada de las notas. El monto sigue sumando. |
| Hackeo a estafa | Durante 90 días desde un hackeo se buscan estafas nuevas de esa entidad. Avisa si está en el título o la bajada; si solo está en el texto, queda como mención de paso. Los fallos, multas y juicios no avisan, porque tratan de estafas anteriores. Las entidades reconocidas están en `INSTITUCIONES`, en `extraer.py`. |
| Cruce con la UIF | Compara empresas, no personas. «Coincide el nombre» es nombre completo; «parcial» hay que verificarla. Quedan afuera las sanciones con iniciales y las anuladas. De cada nota se guardan los nombres propios para poder volver a cruzar. |
| Análisis | Etapa, modalidad y provincia se leen del título y la bajada. Antes del primer uso solo hay historia de las fuentes que la publican (ver «Fuentes»). |
| Respaldo | «Fuente oficial» (sitio .gob.ar o .gov.ar), «Corroborada» (dos medios o más) o «Una sola fuente». Dos medios pueden repetir el mismo cable. |
| Hackeos | Solo si afectan a bancos, billeteras o pagos. La ficha muestra otros casos con la misma entidad, como pista y no como prueba. |

Las reglas están en `extraer.py` (palabras, roles de montos, entidades) y `recolector.py` (fuentes, agrupación).

## Fuentes

Ministerio Público Fiscal, fiscalías de Córdoba y Santa Fe, UIF (sanciones), SAIJ (jurisprudencia), BCRA (tipo de cambio), RSS de Infobae, La Nación, Clarín, Ámbito, iProUP, Perfil, La Capital, La Gaceta, Río Negro y El Día, y Bing Noticias.

Carga histórica: `python recolector.py --historico` recorre los últimos 24 meses de los fiscales federales, las dos fiscalías provinciales y esos cuatro diarios. Se puede repetir sin duplicar. Los demás medios no tienen historia completa. Respeta la pausa que pide cada sitio (El Día: 5 segundos por página), por eso puede tardar bastante.

El recolector respeta el `robots.txt` de los sitios que lee. Por eso no recorre el buscador de sentencias de la Corte/CIJ ni Google Noticias.
De cada nota se guarda título, bajada, enlace, nombres propios y frases cortas con cifras; no el texto completo.

## Licencia

[MIT](LICENSE). Cubre el código; las noticias y los documentos que lee pertenecen a sus autores.
