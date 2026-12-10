# CLEP Editorial 2.0 · rama de integración

## Corte reproducible

Base b016a775. Comparación de candidatos con 9d8dc3f. La hoja revision-28.csv conserva el identificador, título, puntuación y razones por fila. De los 28 en REVIEW el 8 de diciembre, 25 siguen en REVIEW y tres pasaron a INELIGIBLE. En el corte de 9,517 candidatos, ninguno tiene decisión PUBLISHABLE u OUTSTANDING. La función check_publishable exige una de esas decisiones y 7 puntos. El embudo impide la promoción académica antes de producir un gráfico. La revisión humana de una obra debe originar un expediente con vía manual.

La cola contiene 24 filas PUBLICADO con identificador externo. El archivo recovery/state/historical_recovery.json contiene 60 identificadores, 57 SIN_IDENTIFICAR y 3 OBRA_VERIFICADA. Los 1,040 de recovery/README.md corresponden a publicaciones con adjuntos en la extracción del 2 de octubre sobre 1,974 publicaciones maestras. Los archivos de extracción mencionados allí no están en el árbol del corte. El cruce completo requiere el volcado o una lectura autorizada de Meta. El estado bibliográfico y el estado de distribución tienen significados distintos.

## Contrato editorial

Cada fuente se identifica por URI y huella de la versión consultada. La obra admite varias ediciones referidas por ISBN, DOI o identificador local. Un candidato registra la propuesta de selección. Un expediente identifica una intervención de CLEP sobre una edición. Una nueva intervención recibe otro identificador. Cada activo se vincula por huella al expediente. La aprobación debe vincular actor, fecha y revisión exacta del contenido. Los intentos se registran por expediente y canal. La publicación efectiva requiere identificador externo y la verificación posterior exige evidencia de lectura. Un registro histórico conserva la procedencia de los identificadores antiguos, incluso cuando la identificación bibliográfica está pendiente.

El expediente piloto conserva el JSON procedente de 60381a10, la síntesis, el texto definitivo y la imagen cuadrada recibida. Su manifiesto conserva las huellas, la fuente, el localizador y el bloqueo de derechos. El panel local permite leer la ficha y ver la composición. El registro SQLite implementa transiciones y exclusión local por expediente y canal. El adaptador de producción todavía no está conectado a este registro. La persistencia compartida entre ejecutores efímeros requiere integración.

## Operación y verificación

Ejecutar desde la raíz:

    python editorial2/control.py validar
    python editorial2/control.py panel
    python -m unittest discover -s editorial2

Abrir editorial2/index.html junto con su carpeta expedientes. El panel es de consulta local. Validar comprueba correspondencia de bytes con el manifiesto. Para una revisión editorial hay que documentar problema, argumento, resultados del autor, interpretación de CLEP y páginas de apoyo. Preservar la síntesis y la pieza aprobadas byte por byte. Las cuatro series admitidas figuran en control.py. El formato preferido es cuadrado a 1080 px. El original aprobado tiene 1254 px por lado. Registrar la procedencia y el derecho de difusión antes de distribuir.

El flujo facebook-publish.yml usa el grupo clep-editorial, reserva en Git antes de contactar con Meta y ejecuta reconciliación, verificación y cierre de reemplazos. historical-recovery.yml comparte grupo y escribe la misma cola. Los secretos referenciados son CLEP_FB_PAGE_ID y CLEP_FB_TOKEN. Otros flujos pueden requerir OPENAI_API_KEY. Las referencias YAML no certifican que los secretos estén vigentes. Evitar disparar la cola completa para probar un único expediente. Mantener el despliegue anterior hasta verificar distribución aislada, reconciliación remota y recuperación. Esta rama puede retirarse sin migración inversa de datos productivos.

## Aceptación al corte

Integridad de bytes del piloto verificada. Dos pruebas locales del registro simulan el ciclo por canal, rechazan confirmación sin ID, evitan un segundo intento en curso y permiten otro canal. La batería heredada ejecutó 264 pruebas con cinco fallos de prioridad editorial y una omisión. Continúan pendientes la prueba con Meta, publicación automática, administración autenticada, migración integral y conmutación de producción.
