# From ecommons work

from pandas import DataFrame


def speed_category(speed: int) -> str:
    """Convert speed value into a categorical value.

    Args:
        speed: speed limit

    Returns:
        a string for the speed category
    """
    if speed <= 40:
        return "40-"
    elif speed == 50:
        return "50"
    elif speed <= 70:
        return "60-70"
    else:
        return "80+"


def temp_category(temperature: int) -> str:
    """Convert temperature to temperature category.

    Args:
        temperature: input air temperature

    Returns:
        temperature category
    """
    if temperature == -99:
        return "Unknown"
    if temperature <= 1:
        return "Slippery"
    if temperature >= 18:
        return "Summery"
    else:
        return "Average"


def prec_category(precipitation_mm: float) -> str:
    """Convert precipitation to precipitation category.

    Args:
        precipitation_mm: precipitation in millimeters

    Returns:
        a string representing the precipitation category
    """
    if precipitation_mm == -99:
        return "Unknown"
    elif precipitation_mm == 0.0:
        return "Dry"
    elif precipitation_mm <= 2.5:
        return "Mild rain"
    elif precipitation_mm <= 7.5:
        return "Moderate rain"
    else:
        return "Heavy rain"

def make_model_data(df: DataFrame) -> DataFrame:
    """Convert the raw data into data for a trained model.

    Args:
        df: raw data

    Returns:
        a pandas DataFrame with data suitable for a trained model
    """
    # speed_column = "max_speed"
    speed_column = "max_speed"
    road_class_column = "road_class"
    temp_column = "air_temperature_C"
    prec_column = "precipitation_mm"

    exposure_col = "exposure_year_km"
    model_df = df.copy().rename(
        columns={"hogsta_tillatna_hastighet": speed_column, "klass": road_class_column}
    )

    # model_df[road_class_column] = model_df[road_class_column].astype(int).apply(lambda x: x if x != 6 else 5)
    model_df[speed_column] = model_df[speed_column].apply(
        lambda x: 5 if x == "gångfart" else int(x)
    )
    model_df[f"{speed_column}_cat"] = model_df[speed_column].apply(
        speed_category
    )  # .apply(lambda x: x if x != 60 else 50)
    model_df[f"{temp_column}_cat"] = model_df[temp_column].apply(temp_category)
    model_df[f"{prec_column}_cat"] = model_df[prec_column].apply(prec_category)
    # model_df["crashes"] = model_df["weight"]
    return model_df
