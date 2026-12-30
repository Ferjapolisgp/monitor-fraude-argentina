# datos · Tu base local

Acá se crea `portal.db` la primera vez que abrís el portal. **De esta carpeta solo se publica este README:** la base tiene nombres de personas sin condena, y tus notas y revisiones.

| Archivo | Qué es |
|---|---|
| `portal.db` | Casos, notas, montos, revisiones, sanciones y registros oficiales, en SQLite |
| `portal.db-wal`, `portal.db-shm` | Temporales de SQLite mientras el portal está abierto. No los borres |

- **Respaldar:** cerrá el portal y copiá la carpeta.
- **Restaurar:** cerrá el portal y volvé a poner la copia de `portal.db`.
- **Empezar de cero:** cerrá el portal y mové `portal.db` a otro lugar. Se pierden tus revisiones si no guardás la copia.
- **Usar otra ubicación:** variable `PORTAL_DB`.

Con Docker la base no está acá, sino en el volumen `datos`.
