## code from automated-crash-prediction ecommons support

import sqlite3
from argparse import ArgumentParser
from typing import Dict, List, Literal

import geopandas as gpd
import pandas as pd
import requests
from loguru import logger
from statsmodels.genmod.generalized_linear_model import GLMResults

from indicator_risk_model import make_model_data

DOWNLOAD_URL_PREFIX = (
    "https://opendata-download-metobs.smhi.se/api/version/1.0/parameter/"
)
DOWNLOAD_URL_SUFFIX = "/station-set/all/period/latest-hour/data.json"

MEASUREMENT_TYPES: Dict[Literal["1", "7", "12"], str] = {
    "1": "air_temperature_C",
    "7": "precipitation_mm",
    "12": "visibility_km",
}

query = """
SELECT
r.*,
l.weather_station_id,
l.measurement_type
FROM
roads AS r
LEFT JOIN link_roads_weather_stations AS l
ON l.ogc_fid = r.ogc_fid
"""


def get_live_data(measurement_type: Literal["1", "7", "12"]) -> Dict:
    """Retrieve the latest measurement values from the SMHI API

    Args:
        measurement_type: which measurement type to get the measurement values for

    Returns:
        measurement data in JSON form
    """
    # with open(f"../data/live-data-{measurement_type}.json") as file:
    #     data = json.load(file)
    logger.info(f"Querying SMHI for {MEASUREMENT_TYPES[measurement_type]}...")
    data = requests.get(
        f"{DOWNLOAD_URL_PREFIX}{measurement_type}{DOWNLOAD_URL_SUFFIX}"
    ).json()

    return data


def parse_json(json_body: Dict, weather_station_ids: List[str]) -> Dict:
    """Parse the JSON body from the SMHI API

    Args:
        json_body: SMHI API response body
        weather_station_ids: list of weather station IDs available in our own database

    Returns:
        dictionary of station IDs and measurement values
    """
    stations = json_body["station"]
    measurements = {}
    # iterate over full response body (containing measurements for entirety of Sweden)
    for item in stations:
        # Check if it is one of "our" measurement stations
        # and whether it contains measurements
        if ((station_id := item["key"]) in weather_station_ids) and (
            len((value := item["value"])) > 0
        ):
            # If it contains multiple measurements, append only the last one
            last_measurement = value[-1]["value"]
            measurements.update({station_id: last_measurement})
    return measurements


def get_weather_station_ids(dbname: str):
    """Get the individual weather station IDs from our own database.

    Args:
        dbname: SQLite database file

    Returns:
        list of station IDs
    """
    with sqlite3.connect(dbname) as conn:
        weather_station_ids = conn.execute(
            "SELECT weather_station_id FROM weather_stations;"
        ).fetchall()
    return [item[0] for item in weather_station_ids]


def make_data(dbname: str, datatype: Literal["1", "7", "12"]):
    """Make a table of current weather observations

    Args:
        dbname: filename of our own database
        datatype: which type of measurement to get from SMHI

    Returns:

    """
    weather_station_ids = get_weather_station_ids(dbname=dbname)
    data = get_live_data(datatype)
    measurements = parse_json(data, weather_station_ids=weather_station_ids)
    df = pd.DataFrame(
        data={
            "weather_station_id": list(measurements.keys()),
            "measurement_value": list(measurements.values()),
            "measurement_type": MEASUREMENT_TYPES[datatype],
        }
    )
    # Visibility is given in meters, the model uses kilometers, clipped at 2.1 km
    if datatype == "12":
        df["measurement_value"] = df["measurement_value"].apply(
            lambda x: min(float(x) / 1000, 2.1)
        )
    # All other measurements are converted to float
    else:
        df["measurement_value"] = df["measurement_value"].apply(lambda x: float(x))

    return df


def main(dbname: str, model_file: str):
    """Make a new prediction based on current weather data.

    Args:
        dbname: filename of SQLite file
        model_file: file with pickled `statsmodels` model
    """
    data = pd.concat(
        [make_data(dbname=dbname, datatype=id) for id in MEASUREMENT_TYPES.keys()],
        ignore_index=True,
    )

    roads = gpd.read_file(dbname, sql="SELECT * FROM roads;")
    with sqlite3.connect(dbname) as conn:
        link_table = pd.read_sql("select * from link_roads_weather_stations", con=conn)

    all_data = pd.merge(
        link_table, data, on=["weather_station_id", "measurement_type"], how="left"
    )

    pivoted = all_data.pivot(
        index="segment_number", columns="measurement_type", values="measurement_value"
    )
    model_data = pd.merge(roads, pivoted, on="segment_number", how="left").fillna(-99)

    model_data = make_model_data(model_data)

    assert model_data.shape[0] == roads.shape[0]

    model = GLMResults.load(model_file)

    roads["prediction"] = model.predict(model_data)

    roads.to_file("risk_prediction.gpkg")


if __name__ == "__main__":
    parser = ArgumentParser(prog="setup_database")

    parser.add_argument(
        "-d", "--dbname", type=str, required=True, help="database connection string"
    )
    parser.add_argument("-m", "--model", type=str, required=True, help="Saved GLM file")

    args = parser.parse_args()
    dbname = args.dbname
    model_file = args.model

    main(dbname=dbname, model_file=model_file)
