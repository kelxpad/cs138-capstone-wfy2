from __future__ import annotations
import geopandas as gpd
import numpy as np
import numpy.typing as npt
from shapely.geometry import Point
from dataclasses import dataclass
from enum import IntEnum
from pyproj import Transformer
import json
import requests

## install "pip install requests"

## Sugar for fast conversion
TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:32651",
    always_xy=True
)

def convert_latlong_to_projected(
    latitude: float,
    longitude: float
) -> tuple[float, float]:
    x, y = TRANSFORMER.transform(longitude, latitude)
    return x, y

## LET QC CIRCLE BE THE CENTER OF OUR MAP
CORRECTION = convert_latlong_to_projected(14.651608635653803, 121.0491865625429)

class LocationType(IntEnum):
    WEATHER_STATION = 0
    ROUTE_POINT = 1

@dataclass
class Location:
    name: str
    type: LocationType
    latitude: float
    longitude: float
    x: float
    y: float

    def __init__(self, name: str, type: LocationType, latitude: float, longitude: float):
        self.name = name
        self.latitude = latitude
        self.longitude = longitude
        self.type = type

        x, y = convert_latlong_to_projected(latitude, longitude)
        self.x, self.y = x - CORRECTION[0], y - CORRECTION[1] 

@dataclass
class Segment:
    start: Location
    end: Location
    unit: tuple[float, float] ## dis, time

def main():
    SPACING = 50

    ## Load map
    boundary = gpd.read_file(                       ## Coordinates are in (lat, long)
        "assets/ph.national-capital-region.metropolitan-manila.quezon-city.any.geo.json"
    )

    ## Convert to UTM Zone 51N
    boundary = boundary.to_crs(epsg=32651)          ## Coordinates are in (x [meters], y [meters]) 
    xmin, ymin, xmax, ymax = boundary.total_bounds 

    ## Generate valid x and y coordinates
    xs: npt.NDArray[np.float64] = np.arange(
        xmin + SPACING / 2, xmax, SPACING, dtype=np.float64
    )

    ys: npt.NDArray[np.float64] = np.arange(
        ymin + SPACING / 2, ymax, SPACING, dtype=np.float64
    )

    ## Generate points
    points: list[Point] = [
        Point(x, y)
        for x in xs
        for y in ys
    ]

    ## Reject points that go out of bounds
    area = boundary.geometry.union_all()
    points = [
        point for point in points
        if area.covers(point)
    ]

    grid = gpd.GeoDataFrame(
        geometry=points,
        crs="EPSG:32651"
    )

    ## load locations from json file
    locations = load_locations("route_sm_points.json")
    for x in locations:
        print(x)

    ## NOTE: THIS IS IN METERS
    SM_NORTH_ROUTE = [
        Segment(locations["commonwealth_u_turn"], locations["commonwealth_exit"],
                get_road_distance(locations["commonwealth_u_turn"], locations["commonwealth_exit"])),

        Segment(locations["commonwealth_exit"], locations["visayas_ave_entry"],
                get_road_distance(locations["commonwealth_exit"], locations["visayas_ave_entry"])),

        Segment(locations["visayas_ave_entry"], locations["north_ave_entry"],
                get_road_distance(locations["visayas_ave_entry"], locations["north_ave_entry"])),

        Segment(locations["north_ave_entry"], locations["sm_north"],
                get_road_distance(locations["north_ave_entry"], locations["sm_north"])),

        Segment(locations["sm_north"], locations["north_ave_exit"],
                get_road_distance(locations["sm_north"], locations["north_ave_exit"])),

        Segment(locations["north_ave_exit"], locations["quezon_ave_entry"],
                get_road_distance(locations["north_ave_exit"], locations["quezon_ave_entry"])),

        Segment(locations["quezon_ave_entry"], locations["east_ave_entry"],
                get_road_distance(locations["quezon_ave_entry"], locations["east_ave_entry"])),

        Segment(locations["east_ave_entry"], locations["kalayaan_ave_entry"],
                get_road_distance(locations["east_ave_entry"], locations["kalayaan_ave_entry"])),

        Segment(locations["kalayaan_ave_entry"], locations["commonwealth_ave_entry"],
                get_road_distance(locations["kalayaan_ave_entry"], locations["commonwealth_ave_entry"])),

        Segment(locations["commonwealth_ave_entry"], locations["univ_ave_entry"],
                get_road_distance(locations["commonwealth_ave_entry"], locations["univ_ave_entry"])),
    ]

    ## DEBUG: Check locs
    for x in SM_NORTH_ROUTE:
        print(x.unit[0])


    # print(points)
    # print(grid)
    # grid.to_file("grid.geojson", driver="GeoJSON")

##
## HELPER FUNCTIONS

def load_locations(filepath: str) -> dict[str, Location]:
    with open(filepath, "r") as file:
        data = json.load(file)

    locations = {}

    for location_id, coordinates in data.items():
        locations[location_id] = Location(
            name=location_id.replace("_", " ").title(),
            type=LocationType.ROUTE_POINT,
            latitude=coordinates["latitude"],
            longitude=coordinates["longitude"]
        )

    return locations

import requests

def get_road_distance(
    origin: Location,
    destination: Location
) -> tuple[float, float]:
    """
    Returns [dis, time]
    """

    url = (
        "https://router.project-osrm.org/route/v1/driving/"
        f"{origin.longitude},{origin.latitude};"
        f"{destination.longitude},{destination.latitude}"
    )

    response = requests.get(
        url,
        params={
            "overview": "false"
        },
        timeout=15
    )

    response.raise_for_status()
    data = response.json()

    if data["code"] != "Ok":
        raise ValueError(f"Routing failed: {data['code']}")

    route = data["routes"][0]

    distance = route["distance"]  # meters
    duration = route["duration"]  # seconds

    return distance, duration


## commonwealth u-turn: 14.65685149022156, 121.05798160703597
## commonwealth exit: 14.653194353134149, 121.0518629328059
## visayas ave entry: 14.6543032944387, 121.04779684196188
## visayas ave exit: 14.653997796788266, 121.04724464889253
## north ave entry: 14.652817272326889, 121.0465184930967
## sm north: 14.65544541048999, 121.03144177145735
## north ave exit: 14.651415175272941, 121.04653863125054
## quezon ave. entry: 14.650586491641143, 121.04680060901062
## quezon ave. exit: 14.649548495926219, 121.04756303613277
## east ave. entry: 14.649108731779517, 121.04798084126138
## east ave. exit: 14.648558374358705, 121.04938799401972
## kalayaan ave. entry: 14.648720051284657, 121.05086088346664
## kalayaan ave. exit: 14.648938126950812, 121.05117955610837
## commonwealth ave. entry: 14.65232953091885, 121.05172805299334
## univ ave. entry: 14.654216975154867, 121.05429297919302

## RUN

if __name__ == "__main__":
    main()

