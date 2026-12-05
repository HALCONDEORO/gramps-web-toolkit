# Rodeos: ways round a record you cannot read

When the book that would prove a person is restricted, missing or not digitised, the fact can still be bounded from other sources. Each row of this table is one way round that worked: what it gives, what it never gives, and the pattern to repeat it. None of these replaces the act: everything here is an indicio until an act is read.

## Tabla de vías

| Fuente | Dato | Qué no da | Patrón | Estado |
|---|---|---|---|---|
| AGRM, Catastro de Ensenada 3851 Beniel (1757) | Cabeza de familia y cuota | Los padres | `https://archivoconsulta.carm.es/ArchiDocWeb/pages/tiles/imagenes2/FINAL/VOLHACIENDA_3851///HACIENDA_3851_NNNN.jpg` con NNNN de 0001 a 0064; curl con pausa de 4 s | Abierta |
| AGRM 3937 y 3883 | — | — | No digitalizadas: la URL de imagen da 404 | Cerrada |
| AGRM, vecindario de la huerta 3908/3909 (1771) | Edad, estado, oficio, hijos | Los padres | Índice: Santomera fols. 186-197, El Raal 205-211; Beniel no está en el índice | Abierta |
| FamilySearch, colección Cartagena 1503-1969 | Hijos de unos padres | El acta si el libro es restringido | Búsqueda por padres (`q.fatherGivenName`, etc.); cobertura hasta ~1900 | Abierta |
| FamilySearch, texto completo | Abuelos paternos nombrados en un bautismo | Los libros cerrados | Buscar "abuelos paternos X y Y" en bautismos de libros abiertos (ej. Ana Águeda Torrecillas, Beniel 1783, ark 3:1:S3HT-D1Z9-1NN) | Abierta |
| Bodas de los hijos | Abuelos nombrados | Fechas exactas | 4 hijas Soriano x Bernal, Esparragal 1850-56: cada boda nombra a los abuelos | Cerrada (agotada) |
| Márgenes en registros franceses (AD37) | Apellidos por vista | El acta completa | iipsrv a 1100 px, recortar un 13% por lado, montar 7 vistas por hoja, leer apellidos, subir a 2200 px solo las buenas | Abierta |
| Índice mecanografiado del propio libro restringido | Folio y acta sin abrir el libro | El contenido del acta | DGS 4444124 (Murcia, San Bartolomé-Santa María, matrimonios 1920-35), imágenes 327-333; negativo sólido: ningún novio Asensio ni Tebar/Tevar; Ballester solo López y Tortosa | Cerrada |

## AD37: imágenes sin el visor

Las imágenes de AD37 salen con curl, sin visor ni lease, en dos pasos con pausa de 3 s entre peticiones:

1. `https://archives.touraine.fr/visualizer/api?arkName=<ark>&start=0&end=<N>&group=0` da la lista de UUIDs.
2. `https://archives.touraine.fr/images/<uuid>.jpg` da cada imagen.

Antes de bajar por mitades, mirar la estructura del libro: en 6NUM7/281/005 los bautismos van directos (vista 1-281) y los matrimonios al revés (vista ~283-323). Antes de ~1690 los márgenes no llevan apellidos.

## Descartadas

- Cementerios (Find a Grave y similares): sin valor para Beniel.
