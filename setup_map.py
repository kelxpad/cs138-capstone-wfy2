import geopandas as gpd
import numpy as np
import numpy.typing as npt

from shapely.geometry import Point
from dataclasses import dataclass
from enum import IntEnum
from pyproj import Transformer

## Sugar for fast conversion
TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:32651",
    always_xy=True
)

class LocationType(IntEnum):
    WEATHER_STATION = 0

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
        self.x, self.y = x, y 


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

    print(points)
    print(grid)
    # grid.to_file("grid.geojson", driver="GeoJSON")

def convert_latlong_to_projected(
    latitude: float,
    longitude: float
) -> tuple[float, float]:
    x, y = TRANSFORMER.transform(longitude, latitude)
    return x, y

if __name__ == "__main__":
    main()