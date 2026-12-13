import re
import json
import time
from datetime import datetime
import requests
import pandas as pd
from bs4 import BeautifulSoup

# ==============================================================================
# CONFIGURACIÓN GENERAL
# ==============================================================================
URL_BASE_BUSQUEDA = "https://store.steampowered.com/search/"
PAGINAS_A_EXTRAER = 3  # 3 páginas ≈ 75 videojuegos reales de Steam Perú

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-PE,es;q=0.9,en;q=0.8",
}

# Cookies para evitar el filtro de edad en fichas de juegos +18 (ej. Cyberpunk 2077)
COOKIES_EDAD = {
    "birthtime": "568022401",
    "wants_mature_content": "1",
    "lastagecheckage": "1-0-1988",
}

# Catálogo maestro para la colección "categorias" (Relación por referencia 1:N)
CATALOGO_CATEGORIAS = [
    {
        "_id": "cat_accion",
        "nombre": "Acción",
        "slug": "accion",
        "descripcion": "Videojuegos centrados en combate, reflejos y ritmo dinámico",
        "url_filtro": "https://store.steampowered.com/tags/es/Acci%C3%B3n/?cc=pe",
    },
    {
        "_id": "cat_rpg",
        "nombre": "Rol (RPG)",
        "slug": "rpg",
        "descripcion": "Videojuegos enfocados en progresión de personajes y narrativa",
        "url_filtro": "https://store.steampowered.com/tags/es/Rol/?cc=pe",
    },
    {
        "_id": "cat_aventura",
        "nombre": "Aventura",
        "slug": "aventura",
        "descripcion": "Videojuegos basados en exploración, historia y resolución de retos",
        "url_filtro": "https://store.steampowered.com/tags/es/Aventura/?cc=pe",
    },
    {
        "_id": "cat_estrategia",
        "nombre": "Estrategia",
        "slug": "estrategia",
        "descripcion": "Videojuegos que priorizan la planificación táctica y gestión de recursos",
        "url_filtro": "https://store.steampowered.com/tags/es/Estrategia/?cc=pe",
    },
    {
        "_id": "cat_simulacion",
        "nombre": "Simulación",
        "slug": "simulacion",
        "descripcion": "Videojuegos que recrean sistemas, vehículos o actividades reales",
        "url_filtro": "https://store.steampowered.com/tags/es/Simuladores/?cc=pe",
    },
    {
        "_id": "cat_deportes",
        "nombre": "Deportes y Carreras",
        "slug": "deportes",
        "descripcion": "Videojuegos competitivos de disciplinas deportivas y automovilismo",
        "url_filtro": "https://store.steampowered.com/tags/es/Deportes/?cc=pe",
    },
    {
        "_id": "cat_indie",
        "nombre": "Indie",
        "slug": "indie",
        "descripcion": "Software de entretenimiento desarrollado por estudios independientes",
        "url_filtro": "https://store.steampowered.com/tags/es/Indie/?cc=pe",
    },
    {
        "_id": "cat_otros",
        "nombre": "Otros Géneros",
        "slug": "otros",
        "descripcion": "Títulos multigenéricos, casuales o de categorías especializadas",
        "url_filtro": "https://store.steampowered.com/search/?cc=pe&l=spanish",
    },
]


# ==============================================================================
# FUNCIONES DE LIMPIEZA Y PARSEO
# ==============================================================================
def limpiar_precio(texto):
    """Convierte cadenas como 'S/. 199.00' o 'Gratuito' a float en soles (PEN)."""
    if not texto:
        return 0.0
    t = texto.strip().lower()
    if any(p in t for p in ["gratuito", "gratis", "free"]):
        return 0.0
    # Busca el valor numérico (ej. 199.00 o 89,55)
    coincidencia = re.search(r"(\d[\d.,]*)", t)
    if not coincidencia:
        return 0.0
    num = coincidencia.group(1)
    # Normaliza separadores decimales
    if "," in num and "." in num:
        num = num.replace(",", "")
    elif "," in num:
        num = num.replace(",", ".")
    try:
        return round(float(num), 2)
    except ValueError:
        return 0.0


def limpiar_descuento(texto):
    """Extrae el porcentaje entero de cadenas como '-55%' -> 55."""
    if not texto:
        return 0
    coincidencia = re.search(r"(\d+)", texto)
    return int(coincidencia.group(1)) if coincidencia else 0


def parsear_resenas(tooltip_html):
    """Extrae resumen textual, % positivo y total de reseñas del atributo tooltip."""
    if not tooltip_html:
        return "Sin reseñas", 0, 0, "Sin reseñas"

    partes = tooltip_html.split("<br>")
    resumen_texto = BeautifulSoup(partes[0], "html.parser").get_text(strip=True)
    detalle = BeautifulSoup(partes[1], "html.parser").get_text(strip=True) if len(partes) > 1 else ""

    # Porcentaje positivo (ej. "84 %" o "84%")
    m_pct = re.search(r"(\d+)\s*%", detalle)
    porcentaje_pos = int(m_pct.group(1)) if m_pct else 0

    # Total de reseñas (soporta español e inglés)
    m_tot = re.search(r"(?:de las|of the)\s+([\d.,]+)", detalle, re.IGNORECASE)
    if m_tot:
        total_resenas = int(re.sub(r"[.,]", "", m_tot.group(1)))
    else:
        total_resenas = 0

    if total_resenas >= 10000:
        confianza = "Alto"
    elif total_resenas >= 1000:
        confianza = "Medio"
    elif total_resenas > 0:
        confianza = "Bajo"
    else:
        confianza = "Sin reseñas"

    return resumen_texto, porcentaje_pos, total_resenas, confianza


def asignar_categoria_id(etiquetas):
    """Asigna el categoria_id principal según las etiquetas extraídas."""
    texto_tags = " ".join(etiquetas).lower()
    reglas = [
        ("cat_rpg", ["rol", "rpg", "jrpg", "mmorpg"]),
        ("cat_estrategia", ["estrategia", "strategy", "táctico", "rts"]),
        ("cat_simulacion", ["simulador", "simulación", "simulation"]),
        ("cat_deportes", ["deportes", "carreras", "racing", "sports", "fútbol"]),
        ("cat_aventura", ["aventura", "adventure", "mundo abierto"]),
        ("cat_accion", ["acción", "action", "disparos", "fps", "combate", "shooter"]),
        ("cat_indie", ["indie"]),
    ]
    for cat_id, palabras in reglas:
        if any(p in texto_tags for p in palabras):
            return cat_id
    return "cat_otros"


def extraer_detalle_ficha(url_juego, sesion):
    """Extrae datos NO estructurados (descripción y etiquetas) desde la ficha del juego."""
    try:
        resp = sesion.get(url_juego, headers=HEADERS, cookies=COOKIES_EDAD, timeout=15)
        if resp.status_code != 200:
            return "Descripción no disponible.", []
        sopa = BeautifulSoup(resp.text, "html.parser")

        # Descripción breve (dato no estructurado)
        desc_el = sopa.select_one("div.game_description_snippet")
        descripcion = desc_el.get_text(" ", strip=True) if desc_el else "Sin descripción pública disponible."

        # Etiquetas comunitarias (dato no estructurado multivaluado)
        tags_el = sopa.select("a.app_tag")
        etiquetas = [t.get_text(strip=True) for t in tags_el if t.get_text(strip=True)][:8]

        return descripcion, etiquetas
    except Exception:
        return "Descripción no disponible.", []


# ==============================================================================
# PROCESO PRINCIPAL DE EXTRACCIÓN (WEB SCRAPING)
# ==============================================================================
def ejecutar_scraping():
    print("=" * 70)
    print("INICIANDO WEB SCRAPING DEL CATÁLOGO DE STEAM (REGIÓN PERÚ - PEN)")
    print("=" * 70)

    sesion = requests.Session()
    registros_crudos = []
    fecha_actual = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")

    for pagina in range(1, PAGINAS_A_EXTRAER + 1):
        params = {
            "cc": "pe",
            "l": "spanish",
            "filter": "topsellers",
            "category1": "998",  # Solo videojuegos (excluye DLCs/hardware)
            "page": pagina,
        }
        print(f"\n[Página {pagina}/{PAGINAS_A_EXTRAER}] Solicitando catálogo HTML...")
        resp = sesion.get(URL_BASE_BUSQUEDA, params=params, headers=HEADERS, timeout=20)
        print(f"  -> Código HTTP recibido: {resp.status_code}")

        if resp.status_code != 200:
            print("  -> Error al descargar la página, continuando...")
            continue

        sopa = BeautifulSoup(resp.text, "html.parser")
        filas = sopa.select("a.search_result_row")
        print(f"  -> Elementos HTML detectados: {len(filas)}")

        for fila in filas:
            app_id_raw = fila.get("data-ds-appid")
            if not app_id_raw or "," in app_id_raw:
                continue  # Ignora paquetes múltiples sin ID único

            app_id = int(app_id_raw)
            url_limpia = f"https://store.steampowered.com/app/{app_id}/?cc=pe&l=spanish"

            # 1. Datos estructurados del listado
            titulo_el = fila.select_one("span.title")
            titulo = titulo_el.get_text(strip=True) if titulo_el else ""

            fecha_el = fila.select_one("div.search_released")
            fecha_lanz = fecha_el.get_text(strip=True) if fecha_el else "Sin fecha"
            if not fecha_lanz:
                fecha_lanz = "Sin fecha"

            # Plataformas compatibles
            plataformas = []
            if fila.select_one("span.platform_img.win"):
                plataformas.append("Windows")
            if fila.select_one("span.platform_img.mac"):
                plataformas.append("macOS")
            if fila.select_one("span.platform_img.linux"):
                plataformas.append("Linux")
            if not plataformas:
                plataformas = ["Windows"]

            # Precios y descuento
            desc_el = fila.select_one("div.discount_pct")
            orig_el = fila.select_one("div.discount_original_price")
            final_el = fila.select_one("div.discount_final_price")

            descuento_pct = limpiar_descuento(desc_el.get_text(strip=True) if desc_el else "")
            precio_final = limpiar_precio(final_el.get_text(strip=True) if final_el else "")
            precio_original = limpiar_precio(orig_el.get_text(strip=True) if orig_el else "")

            if precio_original == 0.0 and precio_final > 0.0:
                precio_original = precio_final

            es_gratuito = (precio_final == 0.0 and descuento_pct == 0)

            # Reseñas
            rev_el = fila.select_one("span.search_review_summary")
            tooltip = rev_el.get("data-tooltip-html") if rev_el else ""
            resumen_txt, pct_pos, tot_res, confianza = parsear_resenas(tooltip)

            # 2. Datos no estructurados desde la ficha individual
            descripcion, etiquetas = extraer_detalle_ficha(url_limpia, sesion)
            categoria_id = asignar_categoria_id(etiquetas)

            registros_crudos.append({
                "_id": app_id,
                "titulo": titulo,
                "categoria_id": categoria_id,
                "fecha_lanzamiento": fecha_lanz,
                "url": f"https://store.steampowered.com/app/{app_id}/",
                "descripcion": descripcion,
                "etiquetas": etiquetas,
                "plataformas": plataformas,
                "precio_original": precio_original,
                "precio_final": precio_final,
                "descuento_pct": descuento_pct,
                "es_gratuito": es_gratuito,
                "resumen_texto": resumen_txt,
                "porcentaje_positivo": pct_pos,
                "total_resenas": tot_res,
                "nivel_confianza": confianza,
                "fecha_extraccion": fecha_actual,
            })

            print(f"     ✓ [{app_id}] {titulo[:38]:<38} | S/. {precio_final:>6.2f} | -{descuento_pct:>2}% | {pct_pos:>3}% pos.")
            time.sleep(0.35)  # Pausa ética entre peticiones

    # ==========================================================================
    # LIMPIEZA, TRANSFORMACIÓN Y VALIDACIÓN CON PANDAS (Sección 3.6)
    # ==========================================================================
    print("\n" + "=" * 70)
    print("LIMPIEZA, TRANSFORMACIÓN Y VALIDACIÓN DE DATOS (PANDAS)")
    print("=" * 70)

    df = pd.DataFrame(registros_crudos)
    total_inicial = len(df)

    # Eliminar duplicados por _id y registros con título vacío
    df = df.drop_duplicates(subset=["_id"], keep="first")
    df = df[df["titulo"].str.strip() != ""].copy()

    # Validación de coherencia en precios
    df.loc[df["precio_original"] < df["precio_final"], "precio_original"] = df["precio_final"]
    total_final = len(df)

    print(f"Registros crudos recolectados : {total_inicial}")
    print(f"Registros válidos tras limpieza: {total_final}")
    print(f"Duplicados / inválidos quitados: {total_inicial - total_final}")

    # ==========================================================================
    # CONSTRUCCIÓN DE DOCUMENTOS BSON/JSON PARA MONGODB Y EXPORTACIÓN CSV
    # ==========================================================================
    documentos_mongodb = []
    for _, row in df.iterrows():
        doc = {
            "_id": int(row["_id"]),
            "titulo": row["titulo"],
            "categoria_id": row["categoria_id"],
            "fecha_lanzamiento": row["fecha_lanzamiento"],
            "url": row["url"],
            "descripcion": row["descripcion"],
            "etiquetas": row["etiquetas"],
            "plataformas": row["plataformas"],
            "precios": {
                "moneda": "PEN",
                "precio_original": float(row["precio_original"]),
                "precio_final": float(row["precio_final"]),
                "descuento_pct": int(row["descuento_pct"]),
                "es_gratuito": bool(row["es_gratuito"]),
            },
            "valoracion": {
                "resumen_texto": row["resumen_texto"],
                "porcentaje_positivo": int(row["porcentaje_positivo"]),
                "total_resenas": int(row["total_resenas"]),
                "nivel_confianza": row["nivel_confianza"],
            },
            "fecha_extraccion": row["fecha_extraccion"],
        }
        documentos_mongodb.append(doc)

    # Guardar archivos generados
    with open("steam_categorias.json", "w", encoding="utf-8") as f:
        json.dump(CATALOGO_CATEGORIAS, f, ensure_ascii=False, indent=2)

    with open("steam_videojuegos.json", "w", encoding="utf-8") as f:
        json.dump(documentos_mongodb, f, ensure_ascii=False, indent=2)

    df_plano = df.copy()
    df_plano["etiquetas"] = df_plano["etiquetas"].apply(lambda x: ", ".join(x))
    df_plano["plataformas"] = df_plano["plataformas"].apply(lambda x: ", ".join(x))
    df_plano.to_csv("steam_videojuegos_limpios.csv", index=False, encoding="utf-8-sig")

    # ==========================================================================
    # RESUMEN DE RESULTADOS DE LA EXTRACCIÓN (Sección 3.8)
    # ==========================================================================
    juegos_pago = df[~df["es_gratuito"]]
    juegos_oferta = df[df["descuento_pct"] > 0]

    print("\n" + "=" * 70)
    print("RESUMEN ESTADÍSTICO DE LA EXTRACCIÓN")
    print("=" * 70)
    print(f"Total videojuegos extraídos   : {len(df)}")
    print(f"Juegos gratuitos (Free-to-Play): {int(df['es_gratuito'].sum())}")
    print(f"Juegos de pago                : {len(juegos_pago)}")
    print(f"Juegos con descuento activo   : {len(juegos_oferta)}")
    if len(juegos_pago) > 0:
        print(f"Precio final promedio (pago)  : S/. {juegos_pago['precio_final'].mean():.2f}")
        print(f"Precio máximo detectado       : S/. {juegos_pago['precio_final'].max():.2f}")
    if len(juegos_oferta) > 0:
        print(f"Descuento promedio (ofertas)  : {juegos_oferta['descuento_pct'].mean():.1f}%")
    print(f"Promedio de reseñas positivas : {df[df['total_resenas'] > 0]['porcentaje_positivo'].mean():.1f}%")
    print("\nDistribución por categoría principal:")
    print(df["categoria_id"].value_counts().to_string())
    print("\nArchivos generados correctamente:")
    print("  1. steam_categorias.json")
    print("  2. steam_videojuegos.json")
    print("  3. steam_videojuegos_limpios.csv")


if __name__ == "__main__":
    ejecutar_scraping()




    