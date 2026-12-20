# Recuperación EN→ES · 18 de diciembre de 2026

## Evidencia

[17 de diciembre](https://github.com/boullosaraul-commits/clep.lat/actions/runs/50109718110), 8f84d33e. El registro anunció 58 actualizaciones y ningún cambio Git. Al recorrer las 10 491 filas de ese commit con el selector original se cuentan 58 y cero solicitudes al motor. El contador sumaba uno por cada fila completa aunque ambos campos estuvieran guardados.

[18 de diciembre](https://github.com/boullosaraul-commits/clep.lat/actions/runs/50340291402/job/155290743665), 2aeca760. Mismo script, 10 565 filas, dos campos pendientes de «Seniority rules and selection into job loss». La primera llamada de título (línea 72) llega a CachedTranslation → PackageTranslation → split_sentences → Stanza tokenizer trainer.py:84. PyTorch rechaza con UnpicklingError el checkpoint antiguo sin formato ZIP al exigir weights_only=True. Se aborta antes de inferir y antes de reemplazar el CSV. Ninguna de estas dos ejecuciones tiene artefactos descargables. La instalación silenciosa sin versiones fijadas impide asignar una versión exacta de PyTorch al runner.

[Diario posterior](https://github.com/boullosaraul-commits/clep.lat/actions/runs/50341418654). Crossref reportó 19 altas, CEPAL 10 y Dialnet artículos 100. El monitor estadístico reportó un error. Meta no tenía intentos ambiguos. Esto verifica la ruta vacía de conciliación. El diario es independiente del job de traducción.

## Intervención

La ingesta alimenta candidatos.csv. El traductor limpia espacios, filtra papers EN no archivados, bloquea incompletos y omite traducciones completas. Para campos ausentes mantiene la caché por párrafo de Argos y sustituye únicamente el segmentador del paquete directo. Comprueba la reconstrucción exacta del inglés normalizado. SentencePiece y CTranslate2 traducen los segmentos y Argos decodifica los tokens concatenados. Se exige salida no vacía y se reemplaza el CSV al completar el lote. VERIFIED conserva su significado técnico, sin certificar calidad lingüística. La sinopsis puede consumir el resumen traducido verificado. Evaluación, planificación, cola y publicación Meta siguen en procesos independientes que esta prueba no invoca.

Los contadores de artículos se distinguen de campos. Un acierto de caché reutiliza una hipótesis en memoria. persisted_fields cuenta inferencias nuevas tras el reemplazo local. El push remoto es otro paso. Ante error se emiten métricas y se propaga la excepción. La prueba de fallos distingue generación parcial de escritura exitosa.

## Reproducción aislada

Python 3.12.16, Argos Translate 1.11.0, Stanza 1.10.1, torch 2.16.0+cpu, CTranslate2 4.9.4, spaCy 3.8.21. Paquete translate-en_es 1.0 del índice de Argos, SHA-256 d698d0ef87ad70d5d184b7fa6965905bf4368f09a2bb9ffb165a79bac96af0c4. En un entorno virtual limpio con PyTorch CPU y HOME temporal:

    export TORCH_FORCE_WEIGHTS_ONLY_LOAD=1 OMP_NUM_THREADS=1
    python -m pip install argostranslate==1.11.0
    python scripts/editorial/instalar_argos_en_es.py
    python scripts/editorial/salud_traduccion.py
    python -m unittest discover -s tests -p test_paper_translation.py

La sonda usa dos procesos nuevos y un CSV temporal. Corpus previo 07d829e6 sin coincidencias del título ni del resumen. El script de producción original falló con el mismo UnpicklingError sobre esa entrada. En el corregido, 1 título y 3 frases, 2 intentos, 2 completados, 2 persistidos, 0 caché. Relectura con originales y autor intactos, anclas ordenadas sin repetición. Segunda ejecución con 1 existente, 0 intentos y archivo idéntico.

**Public investment and effective demand in a two-sector economy**

We study the effects of public investment on employment and effective demand. Following Kalecki (1968), we assume that workers spend all their wages. When investment rises by 3.75%, employment increases in both sectors.

**Inversión pública y demanda efectiva en una economía de dos sectores**

Estudiamos los efectos de la inversión pública en el empleo y la demanda efectiva. Siguiendo a Kalecki (1968), asumimos que los trabajadores gastan todos sus salarios. Cuando la inversión aumenta en un 3,75%, el empleo aumenta en ambos sectores.

## Comparación

Un pase CPU por alternativa con el mismo motor sin caché. Tiempos de traducción del texto de estrés de test_academic_boundaries, incluidas segmentación e inferencia. Son observaciones individuales.

| Método | Fragmentos esperados 4 | Segundos | Observación |
|---|---:|---:|---|
| Corte tras puntuación y espacio | 9 | 0.212 | Rompe Dr., U.S. y pierde el paréntesis de apertura de (3) |
| spaCy blank en + sentencizer | 5 | 0.267 | Rompe (2020), une ecuación y frase siguiente |
| EnglishSentences | 4 | 0.313 | Conserva (2020), 2,5%, Fig. 2, Eq. (3) y P = I + C |

Ninguna alternativa requiere cargar pesos de segmentación. Las reglas usan la biblioteca estándar. spaCy ya era dependencia indirecta. Las tres produjeron el mismo resumen y tradujeron mal «Effective demand and wage shares in a two-sector economy» como «Participación efectiva en la demanda y el salario en una economía de dos sectores». Se conserva este contraejemplo. Las abreviaturas al final de frase, iniciales, fórmulas largas y terminología requieren revisión. La interfaz interna de Argos debe volver a probarse al actualizar. No hay garantía general de fidelidad semántica.

## Regresiones y reversión

Copia de 10 722 filas, 4 716 papers, 58 existentes, 3 pendientes. Solo cambiaron CAND-6F450E57D84EFA5B, CAND-FD8CCF9154F47CB5 y CAND-9DDB0C02C3C8270A. Se generaron y guardaron 6 campos sin caché. Segundo proceso con 61 existentes y 0 intentos. SHA-256 en ambos pases 49744f2f840cb85cc474da30662818b6cdde611501e71af6c3897b1f9772179a. Otro ensayo reutilizó un campo en memoria y generó tres.

Suite original 264 pruebas y propuesta 268. Ambas con 5 fallos de EditorialPriorityTests y 1 omisión. Pasan traducción 9, ingesta y deduplicación 4, cola 11, sinopsis 6, reglas 43 y esquema 32. Conciliación local con red bloqueada en el adaptador y cero pendientes. Verificador de cola sin bloqueos. Blob de cola antes y después f5254933c5238a9339dc176ada7d1c413635956f. Sin llamadas de publicación.

Para retirar la propuesta basta cerrar el PR. Si se integrara, revertir el commit de integración mediante revisión, sin restaurar datos antiguos. Volvería la incompatibilidad original. Repetir la sonda aislada antes de reanudar traducciones.
