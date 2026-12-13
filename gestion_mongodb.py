import re
import json
from datetime import datetime
import pandas as pd
from pymongo import MongoClient, ASCENDING, DESCENDING, TEXT

# ==============================================================================
# 4.1 y 4.2. CONEXIÓN A MONGODB Y CREACIÓN DE BASE DE DATOS Y COLECCIONES
# ==============================================================================
URI_MONGODB = "mongodb://localhost:27017/"
NOMBRE_BD = "db_steam_market"

print("=" * 72)
print("CAPÍTULO IV: ALMACENAMIENTO Y GESTIÓN DE DATOS EN MONGODB (NoSQL)")
print("=" * 72)

cliente = MongoClient(URI_MONGODB, serverSelectionTimeoutMS=5000)
cliente.admin.command("ping")
print(f"✓ Conexión exitosa a MongoDB ({URI_MONGODB})")

db = cliente[NOMBRE_BD]
col_categorias = db["categorias"]
col_videojuegos = db["videojuegos"]

# Limpieza previa para que el script sea 100% reproducible si se vuelve a ejecutar
col_categorias.drop()
col_videojuegos.drop()

# ==============================================================================
# 4.3 y 4.4. IMPORTACIÓN DE DOCUMENTOS DESDE PYTHON (JSON -> BSON)
# ==============================================================================
print("\n--- [4.4] IMPORTACIÓN DE DATOS DESDE PYTHON ---")

with open("steam_categorias.json", "r", encoding="utf-8") as f:
    datos_categorias = json.load(f)

with open("steam_videojuegos.json", "r", encoding="utf-8") as f:
    datos_videojuegos = json.load(f)

# Convertir fecha_extraccion de string ISO a tipo BSON ISODate real
for doc in datos_videojuegos:
    try:
        doc["fecha_extraccion"] = datetime.strptime(
            doc["fecha_extraccion"], "%Y-%m-%dT%H:%M:%SZ"
        )
    except Exception:
        doc["fecha_extraccion"] = datetime.utcnow()

res_cat = col_categorias.insert_many(datos_categorias)
res_vid = col_videojuegos.insert_many(datos_videojuegos)

print(f"✓ Base de datos creada     : {NOMBRE_BD}")
print(f"✓ Colección 'categorias'   : {len(res_cat.inserted_ids)} documentos insertados")
print(f"✓ Colección 'videojuegos'  : {len(res_vid.inserted_ids)} documentos insertados")

# ==============================================================================
# 4.5. OPERACIONES CRUD SOBRE LOS DOCUMENTOS (Con registro de prueba)
# ==============================================================================
print("\n--- [4.5] OPERACIONES CRUD EN COLECCIÓN 'videojuegos' ---")

# 1) CREATE (Inserción de documento)
doc_prueba = {
    "_id": 9999999,
    "titulo": "Simulador Académico UNS (Prueba CRUD)",
    "categoria_id": "cat_simulacion",
    "fecha_lanzamiento": "13 DIC 2026",
    "url": "https://store.steampowered.com/app/9999999/",
    "descripcion": "Documento de prueba insertado para validar operaciones CRUD en MongoDB.",
    "etiquetas": ["Simulación", "Educativo", "Indie"],
    "plataformas": ["Windows", "Linux"],
    "precios": {
        "moneda": "PEN",
        "precio_original": 100.00,
        "precio_final": 100.00,
        "descuento_pct": 0,
        "es_gratuito": False,
    },
    "valoracion": {
        "resumen_texto": "Muy positivas",
        "porcentaje_positivo": 95,
        "total_resenas": 120,
        "nivel_confianza": "Bajo",
    },
    "fecha_extraccion": datetime.utcnow(),
}
ins = col_videojuegos.insert_one(doc_prueba)
print(f"1. CREATE (insert_one) -> Insertado documento con _id: {ins.inserted_id}")

# 2) READ (Consulta de documento)
encontrado = col_videojuegos.find_one(
    {"_id": 9999999},
    {"titulo": 1, "precios.precio_final": 1, "precios.descuento_pct": 1}
)
print(f"2. READ   (find_one)   -> Recuperado: {encontrado}")

# 3) UPDATE (Actualización de subdocumento embebido precios)
upd = col_videojuegos.update_one(
    {"_id": 9999999},
    {"$set": {"precios.precio_final": 60.00, "precios.descuento_pct": 40}}
)
actualizado = col_videojuegos.find_one(
    {"_id": 9999999},
    {"titulo": 1, "precios.precio_final": 1, "precios.descuento_pct": 1}
)
print(f"3. UPDATE (update_one) -> Modificados: {upd.modified_count} | Nuevo estado: {actualizado}")

# 4) DELETE (Eliminación del documento de prueba para conservar los 74 reales limpios)
dele = col_videojuegos.delete_one({"_id": 9999999})
print(f"4. DELETE (delete_one) -> Eliminados: {dele.deleted_count} | Total real vigente: {col_videojuegos.count_documents({})}")

# ==============================================================================
# 4.7. CREACIÓN Y ADMINISTRACIÓN DE ÍNDICES (Según Tabla 6 del Capítulo II)
# ==============================================================================
print("\n--- [4.7] CREACIÓN Y ADMINISTRACIÓN DE ÍNDICES ---")

col_categorias.create_index([("slug", ASCENDING)], unique=True, name="idx_cat_slug_unico")
col_videojuegos.create_index([("categoria_id", ASCENDING)], name="idx_vid_categoria")
col_videojuegos.create_index([("etiquetas", ASCENDING)], name="idx_vid_etiquetas_multikey")
col_videojuegos.create_index(
    [("precios.precio_final", ASCENDING), ("precios.descuento_pct", DESCENDING)],
    name="idx_vid_precio_descuento_compuesto"
)
col_videojuegos.create_index(
    [("valoracion.porcentaje_positivo", DESCENDING)],
    name="idx_vid_valoracion_desc"
)
col_videojuegos.create_index(
    [("titulo", TEXT), ("descripcion", TEXT)],
    default_language="spanish",
    name="idx_vid_busqueda_texto"
)

print("Índices activos en 'categorias':")
for idx_info in col_categorias.list_indexes():
    print(f"  • {idx_info['name']}: {dict(idx_info['key'])}")

print("Índices activos en 'videojuegos':")
for idx_info in col_videojuegos.list_indexes():
    print(f"  • {idx_info['name']}: {dict(idx_info['key'])}")

# ==============================================================================
# 4.6 y 4.8. RELACIONES ($lookup + EMBEBIDOS) Y CONSULTAS DE RECUPERACIÓN
# ==============================================================================
print("\n--- [4.6] RELACIÓN POR REFERENCIA ($lookup) + SUBDOCUMENTOS EMBEBIDOS ---")
pipeline_relacion = [
    {"$match": {"precios.descuento_pct": {"$gte": 50}}},
    {
        "$lookup": {
            "from": "categorias",
            "localField": "categoria_id",
            "foreignField": "_id",
            "as": "info_categoria",
        }
    },
    {"$unwind": "$info_categoria"},
    {"$sort": {"precios.descuento_pct": -1, "valoracion.porcentaje_positivo": -1}},
    {"$limit": 5},
    {
        "$project": {
            "_id": 0,
            "titulo": 1,
            "categoria": "$info_categoria.nombre",
            "precio_original": "$precios.precio_original",
            "precio_final": "$precios.precio_final",
            "descuento_pct": "$precios.descuento_pct",
            "valoracion_pct": "$valoracion.porcentaje_positivo",
        }
    },
]
print("Top 5 videojuegos con mayor descuento (>=50%) unidos con su categoría:")
for r in col_videojuegos.aggregate(pipeline_relacion):
    print(
        f"  • {r['titulo'][:34]:<34} | {r['categoria']:<12} | "
        f"S/.{r['precio_original']:>6.2f} -> S/.{r['precio_final']:>6.2f} "
        f"(-{r['descuento_pct']}%) | {r['valoracion_pct']}% pos."
    )

print("\n--- [4.8] CONSULTA ANALÍTICA 1: RESUMEN POR CATEGORÍA ($lookup + $group) ---")
pipeline_resumen_cat = [
    {
        "$lookup": {
            "from": "categorias",
            "localField": "categoria_id",
            "foreignField": "_id",
            "as": "cat",
        }
    },
    {"$unwind": "$cat"},
    {
        "$group": {
            "_id": "$cat.nombre",
            "cantidad_juegos": {"$sum": 1},
            "precio_promedio_pen": {"$avg": "$precios.precio_final"},
            "descuento_promedio_pct": {"$avg": "$precios.descuento_pct"},
            "valoracion_promedio_pct": {"$avg": "$valoracion.porcentaje_positivo"},
        }
    },
    {"$sort": {"cantidad_juegos": -1}},
]
for r in col_videojuegos.aggregate(pipeline_resumen_cat):
    print(
        f"  • {r['_id']:<20} | Juegos: {r['cantidad_juegos']:>2} | "
        f"Precio prom: S/.{r['precio_promedio_pen']:>6.2f} | "
        f"Desc. prom: {r['descuento_promedio_pct']:>4.1f}% | "
        f"Reseñas pos.: {r['valoracion_promedio_pct']:>4.1f}%"
    )

print("\n--- [4.8] CONSULTA ANALÍTICA 2: BÚSQUEDA CON ÍNDICE DE TEXTO ($text) ---")
termino = "mundo abierto"
resultados_texto = list(
    col_videojuegos.find(
        {"$text": {"$search": termino}},
        {"titulo": 1, "precios.precio_final": 1, "score": {"$meta": "textScore"}},
    ).sort([("score", {"$meta": "textScore"})]).limit(5)
)
print(f"Coincidencias para búsqueda textual '{termino}' (top 5):")
for r in resultados_texto:
    print(f"  • {r['titulo']} (S/. {r['precios']['precio_final']:.2f}) | Relevancia: {r['score']:.2f}")

print("\n--- [4.8] CONSULTA ANALÍTICA 3: TOP 5 JUEGOS CON MÁS RESEÑAS ---")
top_resenas = col_videojuegos.find(
    {}, {"titulo": 1, "valoracion.total_resenas": 1, "valoracion.porcentaje_positivo": 1, "precios.es_gratuito": 1}
).sort("valoracion.total_resenas", DESCENDING).limit(5)
for r in top_resenas:
    tipo = "Gratuito" if r["precios"]["es_gratuito"] else "De pago"
    print(
        f"  • {r['titulo'][:34]:<34} | {r['valoracion']['total_resenas']:>10,} reseñas "
        f"| {r['valoracion']['porcentaje_positivo']}% pos. | {tipo}"
    )

# ==============================================================================
# 4.9. EXPORTACIÓN DE DATOS DESDE MONGODB PARA POWER BI (CSV Y JSON)
# ==============================================================================
print("\n--- [4.9] EXPORTACIÓN DE DATOS DESDE MONGODB ---")

# Exportar dataset enriquecido y aplanado directo desde MongoDB para Power BI
pipeline_export = [
    {
        "$lookup": {
            "from": "categorias",
            "localField": "categoria_id",
            "foreignField": "_id",
            "as": "cat",
        }
    },
    {"$unwind": "$cat"},
]

filas_bi = []
docs_json_export = []

for doc in col_videojuegos.aggregate(pipeline_export):
    # Extraer año numérico de fecha_lanzamiento si existe
    m_anio = re.search(r"(19\d{2}|20\d{2})", str(doc.get("fecha_lanzamiento", "")))
    anio = int(m_anio.group(1)) if m_anio else None

    p_orig = float(doc["precios"]["precio_original"])
    p_fin = float(doc["precios"]["precio_final"])
    desc = int(doc["precios"]["descuento_pct"])
    es_free = bool(doc["precios"]["es_gratuito"])
    ahorro = round(max(0.0, p_orig - p_fin), 2)

    if es_free:
        rango_precio = "Gratuito (S/. 0)"
    elif p_fin <= 40:
        rango_precio = "Económico (S/. 1 - 40)"
    elif p_fin <= 100:
        rango_precio = "Medio (S/. 41 - 100)"
    else:
        rango_precio = "Alto (> S/. 100)"

    filas_bi.append({
        "app_id": doc["_id"],
        "titulo": doc["titulo"],
        "categoria_id": doc["categoria_id"],
        "categoria_nombre": doc["cat"]["nombre"],
        "fecha_lanzamiento": doc["fecha_lanzamiento"],
        "anio_lanzamiento": anio,
        "moneda": doc["precios"]["moneda"],
        "precio_original": p_orig,
        "precio_final": p_fin,
        "ahorro_soles": ahorro,
        "descuento_pct": desc,
        "tiene_descuento": "Con descuento" if desc > 0 else "Sin descuento",
        "modelo_precio": "Free-to-Play" if es_free else "De pago",
        "rango_precio": rango_precio,
        "resumen_valoracion": doc["valoracion"]["resumen_texto"],
        "porcentaje_positivo": int(doc["valoracion"]["porcentaje_positivo"]),
        "total_resenas": int(doc["valoracion"]["total_resenas"]),
        "nivel_confianza": doc["valoracion"]["nivel_confianza"],
        "num_etiquetas": len(doc.get("etiquetas", [])),
        "etiqueta_principal": doc["etiquetas"][0] if doc.get("etiquetas") else "Sin etiqueta",
        "etiquetas_lista": ", ".join(doc.get("etiquetas", [])),
        "plataformas": ", ".join(doc.get("plataformas", [])),
        "longitud_descripcion": len(doc.get("descripcion", "")),
        "url": doc["url"],
    })

    # Copia serializable para respaldo JSON
    doc_copia = dict(doc)
    doc_copia.pop("cat", None)
    if isinstance(doc_copia.get("fecha_extraccion"), datetime):
        doc_copia["fecha_extraccion"] = doc_copia["fecha_extraccion"].strftime("%Y-%m-%dT%H:%M:%SZ")
    docs_json_export.append(doc_copia)

df_bi = pd.DataFrame(filas_bi)
df_bi.to_csv("export_steam_powerbi.csv", index=False, encoding="utf-8-sig")

with open("export_videojuegos_mongodb.json", "w", encoding="utf-8") as f:
    json.dump(docs_json_export, f, ensure_ascii=False, indent=2)

print(f"✓ Exportación CSV para Power BI : export_steam_powerbi.csv ({len(df_bi)} filas)")
print(f"✓ Exportación JSON desde MongoDB: export_videojuegos_mongodb.json ({len(docs_json_export)} documentos)")
print("=" * 72)
print("PROCESO DE CAPÍTULO IV COMPLETADO CON ÉXITO")
print("=" * 72)