`gwt-report estimated-batch`: estima tambien la DEFUNCION, no solo el nacimiento. Las reglas de muerte ya estaban en
`estimated-years` (`burial`, `last-event`, `children-born`, `padrino-alive`) y ahora el lote las usa: `--vital birth|death|both`
(el defecto es `both`), una fila por persona y tipo con su regla, su rango y sus eventos, y el CSV escribe en la
segunda columna `Birth` o `Death`. Los recuentos se separan por tipo en `kinds`, y una defuncion estimada no se
filtra por el ano del acta (eso solo vale para el nacimiento leido de una edad).
