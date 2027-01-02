`gwt-report estimated-batch`: estima tambien la DEFUNCION, no solo el nacimiento. Las reglas de muerte ya estaban en
`estimated-years` (`burial`, `last-event`, `children-born`, `padrino-alive`) y ahora el lote las usa.

- `--vital birth|death|both` (el defecto es `both`): una fila por persona y tipo, con su regla, su rango y sus eventos.
- La salida pasa a `schema_version` 2: cada fila lleva `vital` (`birth` o `death`) y `way` (`about`, `after` o
  `before`), y `rules` deja de ser un mapa plano de reglas para ser `{birth: {...}, death: {...}}`. Se mantienen
  `birth_year` y `death_year` con el nombre de antes, y `kinds` cuenta las filas de cada tipo.
- La puerta de los posibles vivos vale para los dos tipos: quien no esta probado difunto (sin entierro ni nacimiento
  hasta 1900) no recibe ni nacimiento ni defuncion estimados, asi que el CSV nunca ofrece una defuncion que el apply
  rechazaria.
- Una defuncion no se estima cuando el ano es el del unico acto propio de la persona.
- El CSV escribe `Birth` o `Death` en la segunda columna, y una defuncion no pasa por el filtro del ano del acta (eso
  solo vale para el nacimiento leido de una edad).
