# web · Interfaz

HTML, CSS y JavaScript sin librerías ni compilación. Los sirve `app.py`: después de un cambio alcanza con recargar la página.

| Archivo | Función |
|---|---|
| `index.html` | Estructura de las cinco secciones |
| `portal.js` | Eventos, calendario, ficha, documentos y registros, y fuentes |
| `analitica.js` | Vista Análisis y sus gráficos SVG |
| `expediente.js` | Vista Expediente, enlaces directos y arranque |
| `portal.css` | Estilos. Los colores son variables en `:root`, con tema claro y oscuro |
| `icono.svg` | Ícono completo: encabezado y tamaños grandes |
| `icono-chico.svg` | Ícono simplificado: pestaña del navegador |
| `icono.ico` | Ícono de Windows, de 16 a 256 píxeles |

**Para sumar un archivo**, agregalo también a la lista de rutas de `app.py`. El servidor solo entrega los que están ahí.
