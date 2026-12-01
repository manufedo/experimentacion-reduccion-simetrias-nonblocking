# Experimentación: Generalización de la reducción por simetrías para la versión modular de Non-blocking

Scripts, resultados y análisis de la experimentación de la tesis de licenciatura *Generalización de la reducción por simetrías para la versión modular de Non-blocking* (Departamento de Computación, FCEyN, UBA).

## Contenido

| Archivo | Qué es |
|---|---|
| `run_benchmark.py` | Corre los benchmarks con cada configuración de MTSA y va agregando los resultados al CSV. |
| `resultados_experimentacion.csv` | Resultados crudos usados en la tesis. |
| `analisis.ipynb` | Genera, a partir del CSV, las tablas y figuras del capítulo de experimentación. |

## Configuraciones

| Nombre en el CSV | Nombre en la tesis |
|---|---|
| `MonolithicController` | Monolítico |
| `DirectedController` | OTF |
| `PORController` | Sim. Braier |
| `PORGeneralizedController` | Sim. Gen. |
| `PORControllerGivenIsomorphisms` | Iso. dados (Sim. Braier sin calcular el isomorfismo: los grupos de componentes isomorfos se arman a mano para cada problema) |

Los problemas son AT (*Air-Traffic Management*), BW (*Bidding Workflow*) y CM (*Cat and Mouse*), con $1 \le n, k \le 15$.

## Resultados (`resultados_experimentacion.csv`)

Una fila por instancia corrida (problema, n, k, algoritmo). `status` es:

- `OK`: terminó;
- `OM`: se quedó sin memoria (o MTSA terminó con error);
- `TO`: superó el límite de 30 minutos.

Las métricas (`synthesis_time_ms`, `max_memory_mb`, `expanded_states`, etc.) son las que reporta MTSA y sólo están en las filas `OK`.

No todas las combinaciones están en el CSV: si una instancia no terminó, las más grandes que dependen de ella no se corrieron y cuentan como no resueltas (ver `caso_anterior` en `run_benchmark.py`).

## Cómo reproducir

### 1. Correr los experimentos

Hace falta Java 25 y MTSA en el commit [`3f9ba2a`](https://git.exactas.uba.ar/lafhis/mtsa/-/tree/3f9ba2ae97b051887c1d255dd41b10bd45cb3cff), compilado con `mvn package`:

```bash
python run_benchmark.py --mtsa /ruta/a/mtsa --java /ruta/a/java
```

El script retoma desde el CSV existente: para correr todo de cero hay que borrarlo o moverlo antes. Los resultados de la tesis se obtuvieron en una computadora con un AMD Ryzen 5 2400G, con 10 GB de heap para la JVM y 30 minutos por instancia.

### 2. Generar tablas y figuras

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
jupyter notebook analisis.ipynb
```

Al ejecutarlo, escribe las tablas en `salida/tablas/` y los heatmaps en `salida/figuras/heatmaps/`.
