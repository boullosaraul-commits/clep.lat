# Mesa editorial del piloto

En un clon actualizado de la rama editorial/reingenieria-2 con permiso de escritura, ejecutar `python editorial2/mesa.py`. Requiere Python, Pillow, Git y la identidad del editor configurada en Git. El servidor escucha sólo en la dirección de retorno y muestra una contraseña aleatoria de sesión. El navegador solicita usuario editor y esa contraseña. Las operaciones que cambian una revisión requieren además origen local y protección CSRF. GitHub autoriza cada escritura con las credenciales habituales del clon. No introducir claves de Facebook en la mesa.

Desde Incorporar obra se capturan la referencia, URL, localizador, procedencia, fundamento de uso, síntesis, texto definitivo e imagen. Guardar conserva la revisión en la rama. Aprobar vincula el acuerdo a sus huellas. Una corrección anterior a la reserva exige una aprobación posterior. Programar exige una fecha ISO con zona y antelación suficiente. Publicar solicita la primera franja disponible. En ambos casos Actions reserva, programa y verifica. Un intento reservado requiere reconciliación antes de iniciar una acción adicional. El registro de Facebook conserva los enlaces externos verificados.

El despliegue de la mesa se comprobó en loopback con HTTP real y un clon Git de prueba. El adaptador de distribución se ejecutó con GitHub Actions. La mesa local debe abrirse en el equipo que tiene las credenciales de escritura del repositorio.

## Reversión

Suspender nuevos disparadores y consultar estado, identificador, cita y permalink antes de modificar los workflows. Conservar la base transaccional y los resultados de Meta durante cualquier reversión. Para una solicitud en curso, comprobar /posts y /scheduled_posts antes de volver a enviar. Un identificador reservado o programado pertenece a su expediente y canal. La reversión del código no cancela la programación externa. La PR sigue aislada del sistema ordinario y el piloto no tiene cron.

## Alcance de la segunda pieza

El selector de fondo contrasta la huella del resumen fuente contra la síntesis revisada, el estado de acceso, la selección temática y el historial de la cola. Seleccionó el estudio de las temporeras de Ñuble entre los registros existentes. La composición y la programación se realizan automáticamente. La síntesis precede al despliegue y ya había pasado por revisión humana. El flujo de fondo no acredita generación autónoma de una investigación nueva.
