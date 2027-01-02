<div align="center">

<img src="web/icono.svg" alt="" width="112">

# Monitor de fraude y lavado

**Noticias y documentos públicos sobre fraude, lavado y hackeos a PSP, billeteras y bancos de Argentina, agrupados en casos únicos.**

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-c81e10?style=flat-square&labelColor=0b0b0b)
![Sin dependencias](https://img.shields.io/badge/dependencias-ninguna-c81e10?style=flat-square&labelColor=0b0b0b)
![Docker](https://img.shields.io/badge/Docker-listo-c81e10?style=flat-square&labelColor=0b0b0b)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-c81e10?style=flat-square&labelColor=0b0b0b)](LICENSE)

[Empezar](#empezar) · [Pantallas](#pantallas) · [Docker](#docker) · [Cómo decide](#cómo-decide) · [Fuentes](#fuentes)

</div>

![Eventos: total, calendario y lista de casos](docs/capturas/eventos.png)

<div align="center"><sub>Todas las capturas usan casos, personas y entidades ficticios.</sub></div>

Corre en tu computadora, sin IA ni servicios pagos. Diez notas sobre la misma causa cuentan como un caso, y su dinero suma una sola vez.

> [!IMPORTANT]
> **Uso responsable.** Los datos se leen con reglas automáticas y pueden tener errores. Que una persona o empresa aparezca en un caso no significa que sea responsable: puede ser víctima, denunciante o alguien sin condena. Verificá siempre en la fuente original. Este repositorio contiene solo el código; no incluye noticias ni bases de datos.

## Qué incluye

| Sección | Contenido |
|---|---|
| **Eventos** | Total en dólares, calendario por días o semanas y ficha de cada caso para confirmar, corregir el monto, unir o separar notas |
| **Expediente** | Juntar las noticias de un caso (por enlace, a mano o sumando casos ya cargados), datos clave, datos expuestos, desmentidas e historial de cambios |
| **Análisis** | Series de tiempo, movimientos, etapa judicial, modalidad, provincia, seguimiento de hackeos y cruce con sanciones de la UIF, alertas de la CNV y el registro de PSP del BCRA |
| **Documentos y registros** | Sanciones de la UIF, jurisprudencia de SAIJ, alertas de la CNV y PSP inscriptos en el BCRA |
| **Fuentes** | Estado de la última lectura, notas descartadas y alta manual de enlaces |

## Empezar

| Quiero… | Comando | Dirección |
|---|---|---|
| Verlo con datos ficticios | `python demo.py` | http://127.0.0.1:9766 |
| Usarlo en Windows | doble clic en `iniciar.bat` | http://127.0.0.1:9765 |
| Usarlo en cualquier sistema | `python app.py` | http://127.0.0.1:9765 |
| Usarlo con Docker | `docker compose up -d` | http://127.0.0.1:9765 |

Sin Docker hace falta Python 3.10 o superior, y nada más.

La primera vez arranca vacío y junta lo reciente en unos minutos. Después se actualiza cada 12 horas mientras esté abierto, o con el botón «Actualizar». Para sumar historia, mirá [Fuentes](#fuentes).

## Pantallas

**Ficha del caso:** cronología, enlaces y la frase de donde salió cada cifra.

![Ficha de un caso](docs/capturas/ficha.png)

**Análisis:** montos, casos y movimientos en el tiempo.

![Vista de análisis](docs/capturas/analisis.png)

<details>
<summary><b>Más pantallas:</b> vista por semanas y tema claro</summary>

El tema claro u oscuro sigue al del sistema.

![Calendario por semanas](docs/capturas/semanas.png)
![Tema claro](docs/capturas/eventos-claro.png)

</details>

## Docker

```sh
docker compose up -d                       # iniciar
docker compose logs -f                     # ver qué está haciendo
docker compose down                        # detener; los datos quedan
docker compose --profile demo up demo      # demostración con datos ficticios
```

Los datos quedan en el volumen `datos`. **`docker compose down -v` los borra.**

<details>
<summary><b>Llevar a Docker una base que ya tenés</b></summary>

Con el portal cerrado y antes del primer `up`:

```sh
docker compose run --rm -v "./datos:/origen:ro" portal python base.py importar /origen/portal.db
```

Copia la base sin modificar la original. Si la de Docker ya tiene casos, no reemplaza nada. Desde ese momento son dos bases separadas: lo que revises en una no pasa a la otra.

</details>

<details>
<summary><b>Carga histórica y respaldo</b></summary>

```sh
docker compose exec portal python recolector.py --historico
docker compose stop
docker compose cp portal:/datos ./respaldo
docker compose start
```

</details>

> [!WARNING]
> El portal no tiene usuarios ni contraseña. Por eso `compose.yaml` lo publica solo en `127.0.0.1`. No lo expongas a internet ni a una red compartida.

## Conectar Claude (MCP)

`mcp_admin.py` permite que Claude consulte, resuma y arme expedientes. Con el portal abierto:

```sh
claude mcp add monitor-fraude -- python RUTA/DEL/PROYECTO/mcp_admin.py
```

Claude Code abierto en esta carpeta ya lo encuentra por `.mcp.json` y pide aprobarlo. El comando de arriba sirve para usarlo desde otra.

Es de administración: puede cambiar casos. Todo cambio queda en el historial como hecho «por Claude (MCP)».

## Configuración

| Variable | Para qué | Valor inicial |
|---|---|---|
| `PORTAL_PUERTO` | Puerto del portal | `9765` |
| `PORTAL_DB` | Ubicación de la base | `datos/portal.db` |
| `PORTAL_HOST` | Dirección en la que escucha. Cambiala solo dentro de un contenedor | `127.0.0.1` |

## Cómo decide

| Tema | Regla |
|---|---|
| Repetidos | Cada caso es un evento. Para sumarse, una nota tiene que parecerse al menos a un tercio de las notas del caso; que mencione de paso a la misma persona no alcanza. Una nota nueva del mismo caso se suma como novedad; no crea otro evento ni vuelve a sumar dinero. |
| Monto | Un monto por caso (si confirmaste el caso, no cambia por notas nuevas): fuente oficial primero, después título y bajada, después el texto. Multas, embargos y dinero secuestrado se guardan pero no suman. Una cifra de US$ 500 M o más no suma sola: hay que cargarla desde la ficha. |
| Total | En dólares, al tipo de cambio oficial del BCRA del día de la primera noticia. Separa lo confirmado por vos de lo que falta revisar. |
| Sobreseimiento | Se marca según lo último que informen el título o la bajada de las notas. El monto sigue sumando. |
| Hackeo a estafa | Durante 90 días desde un hackeo se buscan estafas nuevas de esa entidad. Avisa si está en el título o la bajada; si solo está en el texto, queda como mención de paso. Los fallos, multas y juicios no avisan, porque tratan de estafas anteriores. Las entidades reconocidas están en `INSTITUCIONES`, en `extraer.py`. |
| Cruce con la UIF | Compara empresas, no personas. «Coincide el nombre» es nombre completo; «parcial» hay que verificarla. Quedan afuera las sanciones con iniciales y las anuladas. De cada nota se guardan los nombres propios para poder volver a cruzar. |
| Registro de PSP y alertas de la CNV | Compara nombres con las listas de hoy, no con las de la fecha del caso. Las marcas que son palabras comunes («COIN», «Lista») solo coinciden por su razón social. No se cruzan personas ni órdenes de cese levantadas, y no se guardan DNI. Que una entidad no aparezca no prueba que opere sin permiso. |
| Análisis | Etapa, modalidad y provincia se leen del título y la bajada. Antes del primer uso solo hay historia de las fuentes que la publican (ver «Fuentes»). |
| Respaldo | «Fuente oficial» (sitio .gob.ar o .gov.ar), «Corroborada» (dos medios o más) o «Una sola fuente». Dos medios pueden repetir el mismo cable. |
| Desmentidas | Se marca si el título o la bajada informan que algo se desmiente o se niega. No dice quién: hay que leer la nota. Se puede fijar a mano. |
| Datos expuestos | En los hackeos, las categorías nombradas junto a una filtración o robo. El riesgo sale de la más sensible: salud o tarjeta, muy alto; DNI, CUIT, CBU o claves, alto; domicilio o teléfono, medio; correo, bajo. Sin categorías queda sin determinar. |
| Unir casos | Conserva notas propias, monto manual y datos clave, y se puede deshacer desde el historial. |
| Hackeos | Solo si afectan a bancos, billeteras o pagos. La ficha muestra otros casos con la misma entidad, como pista y no como prueba. |

Las reglas están en `extraer.py` (palabras, roles de montos, entidades) y `recolector.py` (fuentes, agrupación).

## Fuentes

Ministerio Público Fiscal, fiscalías de Córdoba y Santa Fe, UIF (sanciones), SAIJ (jurisprudencia), BCRA (tipo de cambio y registro de PSP), CNV (ceses, denuncias penales, PSAV y otras entidades no inscriptas), RSS de Infobae, La Nación, Clarín, Ámbito, iProUP, Perfil, La Capital, La Gaceta, Río Negro y El Día, y Bing Noticias.

**Carga histórica.** `python recolector.py --historico` recorre los últimos 24 meses de los fiscales federales, las dos fiscalías provinciales y esos cuatro diarios. Se puede repetir sin duplicar. Los demás medios no tienen historia completa. Respeta la pausa que pide cada sitio (El Día: 5 segundos por página), por eso puede tardar bastante.

El recolector respeta el `robots.txt` de los sitios que lee. Por eso no recorre el buscador de sentencias de la Corte/CIJ ni Google Noticias.
De cada nota se guarda título, bajada, enlace, nombres propios y frases cortas con cifras; no el texto completo.

## Estructura

```text
├── app.py             servidor local y API
├── expediente.py      expediente, historial y unión de casos
├── mcp_admin.py       MCP para conectar Claude
├── recolector.py      fuentes, lectura de notas y agrupación en casos
├── extraer.py         reglas de relevancia, montos, entidades, etapa y modalidad
├── base.py            base SQLite, conversión a dólares e importación
├── seguimiento.py     del hackeo a la estafa, 90 días
├── cruce_uif.py       cruce con empresas sancionadas
├── registros.py       registro de PSP del BCRA y alertas de la CNV
├── demo.py            portal de demostración con casos ficticios
├── pruebas.py         pruebas de las reglas
├── iniciar.bat        abre el portal en Windows
├── Dockerfile · compose.yaml
├── web/               interfaz, sin librerías externas
├── datos/             tu base; no se publica
├── docs/              capturas
└── .claude/           configuración para abrirlo desde Claude Code
```

Cada carpeta tiene su propio README: [web](web/README.md), [datos](datos/README.md), [docs](docs/README.md) y [.claude](.claude/README.md).

Para probar las reglas después de un cambio: `python pruebas.py`.

## Licencia

[MIT](LICENSE). Cubre el código; las noticias y los documentos que lee pertenecen a sus autores.
