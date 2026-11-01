import os
import time

import geopandas as gpd
import pandas as pd
from dotenv import load_dotenv
from overturemaps import geodataframe
from sqlalchemy import create_engine


load_dotenv()

print("Libraries imported!")


# ---------- CONFIG ----------

DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set.")

CITIES_SCHEMA = "boundaries"
CITIES_TABLE = "gr_cities"
CITY_NAME_COL = "city_name"
CITY_GEOM_COL = "geom"

OUTPUT_SCHEMA = "raw"
CRS = "EPSG:4326"

LAYERS = {
    "pois": {
        "overture_type": "place",
        "table": "overture_gr_pois",
        "geometry_types": ["Point", "MultiPoint"],
    },
}

engine = create_engine(DATABASE_URL)

print("Database engine created!")


# ---------- EXTRACT ----------

def load_cities():
    query = f"""
    SELECT
        {CITY_NAME_COL},
        {CITY_GEOM_COL}
    FROM {CITIES_SCHEMA}.{CITIES_TABLE}
    WHERE {CITY_GEOM_COL} IS NOT NULL
    """

    cities = gpd.read_postgis(
        query,
        engine,
        geom_col=CITY_GEOM_COL,
    ).to_crs(CRS)

    print(f"Loaded {len(cities)} cities.")

    return cities


def download_city_layer(city, layer):
    city_name = city[CITY_NAME_COL]
    city_geom = city[CITY_GEOM_COL]
    bbox = city_geom.bounds

    print(f"Downloading {layer['overture_type']} for {city_name}...")

    gdf = geodataframe(
        layer["overture_type"],
        bbox=bbox,
    )

    return gdf, city_name, city_geom


# ---------- TRANSFORM ----------

def normalize_geometry(gdf):
    return (
        gdf.rename(columns={"geometry": "geom"})
        .set_geometry("geom")
        .set_crs(CRS, allow_override=True)
    )


def clean_layer(gdf, city_name, city_geom, geometry_types):
    if gdf is None or gdf.empty:
        return None

    gdf = gdf.set_crs(CRS) if gdf.crs is None else gdf.to_crs(CRS)

    gdf = gdf.dropna(subset=["geometry"])
    gdf = gdf[~gdf.geometry.is_empty]
    gdf = gdf[gdf.geometry.geom_type.isin(geometry_types)]

    if gdf.empty:
        return None

    gdf = gpd.clip(gdf, city_geom)

    if gdf.empty:
        return None

    gdf = normalize_geometry(gdf)
    gdf["city_name"] = city_name

    return gdf


def build_layer_gdf(cities, layer_name, layer):
    start = time.perf_counter()
    city_results = []

    print(f"\n--- Starting layer: {layer_name} ---")

    for _, city in cities.iterrows():
        try:
            raw_gdf, city_name, city_geom = download_city_layer(city, layer)

            city_gdf = clean_layer(
                gdf=raw_gdf,
                city_name=city_name,
                city_geom=city_geom,
                geometry_types=layer["geometry_types"],
            )

            if city_gdf is not None:
                city_results.append(city_gdf)

        except Exception as error:
            city_name = city[CITY_NAME_COL]
            print(f"Skipped {city_name} for {layer_name}: {error}")

    if not city_results:
        print(f"No data found for {layer_name}.")
        return None

    layer_gdf = gpd.GeoDataFrame(
        pd.concat(city_results, ignore_index=True),
        geometry="geom",
        crs=CRS,
    )

    elapsed = time.perf_counter() - start
    print(f"Finished {layer_name}: {len(layer_gdf)} features in {elapsed:.2f}s")

    return layer_gdf


# ---------- LOAD ----------

def export_to_postgis(gdf, table_name):
    gdf.to_postgis(
        name=table_name,
        con=engine,
        schema=OUTPUT_SCHEMA,
        if_exists="replace",
        index=False,
    )

    print(f"Exported {OUTPUT_SCHEMA}.{table_name}")


# ---------- RUN PIPELINE ----------

def run():
    start = time.perf_counter()

    cities = load_cities()

    for layer_name, layer in LAYERS.items():
        layer_gdf = build_layer_gdf(
            cities=cities,
            layer_name=layer_name,
            layer=layer,
        )

        if layer_gdf is not None:
            export_to_postgis(layer_gdf, layer["table"])

    elapsed = time.perf_counter() - start
    print(f"\nAll done! Time: {elapsed:.2f}s")


if __name__ == "__main__":
    run()