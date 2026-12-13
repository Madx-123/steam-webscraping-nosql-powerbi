# steam-webscraping-nosql-powerbi
Aplicación de Web Scraping con Python, almacenamiento NoSQL en MongoDB y visualización en Power BI (Steam Perú)

# Análisis del Mercado de Steam (Perú) — Web Scraping, MongoDB y Power BI

Proyecto académico de la asignatura **Base de Datos II (Ciclo VI)** — Escuela Profesional de Ingeniería de Sistemas e Informática, **Universidad Nacional del Santa (UNS)**.

## Descripción
Aplicación integral de ingeniería de datos que extrae información pública del catálogo de videojuegos de Steam para la región Perú (moneda PEN), la almacena en una base de datos NoSQL documental (**MongoDB**) y presenta indicadores interactivos en **Power BI Desktop**.

## Tecnologías utilizadas
- **Python 3.14:** `requests`, `beautifulsoup4`, `pandas`, `pymongo`
- **Base de datos NoSQL:** MongoDB 9.0.9 + MongoDB Compass (`db_steam_market`)
- **Inteligencia de Negocios:** Microsoft Power BI Desktop (Power Query y DAX)

## Estructura del repositorio
- `scraper_steam.py`: Extracción HTML (datos estructurados y no estructurados), limpieza y validación en Pandas.
- `gestion_mongodb.py`: Importación en MongoDB, operaciones CRUD, creación de índices, consultas (`$lookup`, `$group`, `$text`) y exportación.
- `export_steam_powerbi.csv`: Conjunto de datos consolidado (74 videojuegos × 24 atributos) para Power BI.
- `tema_steam_pro.json` y `Dashboard_Steam_Peru.pbix`: Tema visual personalizado y dashboard interactivo.

## Ejecución rápida
```bash
pip install requests beautifulsoup4 pandas pymongo
python scraper_steam.py
python gestion_mongodb.py
