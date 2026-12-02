"""Spatiotemporal Inverse Distance Weighting (IDW) over a 3D k-d tree.

Implements the spatiotemporal IDW formulation of Li et al. (2014) and
querying nearest neighbors via Elliot's implementation in knearestneighbors.py.
"""

import math, pandas as pd

from dataclasses import dataclass
from knearestneighbors import Axis, TreeNode, buildTree, nearest_neighbors
from pandas import DataFrame


@dataclass(frozen=True)
class SpatiotemporalPoint:
    """Air-quality observatoin at some position and time"""
    id: int
    station_id: int
    x: float
    y: float
    t: float
    w_i: float  # the actual pm2.5 concentration

    @property
    def pm25(self) -> float:
        return self.w_i



def convertToCartesian(origin: tuple[float, float], point: tuple[float, float]) -> tuple[float, float]: 
    """
    The arguments are in degrees of latitude and longitude. While these are not 
    precisely convertable to flat units of distance, QC is small enough that the 
    error should be negligible.

    https://www.nhc.noaa.gov/gccalc.shtml
    According to this lat/long distance calculator, the distance between 121.039702 E
    and 121.028112 E (0.01159 degrees longitude) at 14.720596 N is rounded up to 1 km, 
    and the distance between 14.720596 N and 14.690552 N (0.030044 degrees latitude) at 
    121.039702 E is rounded up to 3 km. To simplify things, we will apply the conversion
    factor of 0.01 degrees lat/long = 1 km. 

    1 unit is roughly 1 km, since Novaliches is very far.
    """
    lat: int = round((point[0] - origin[0])) * 100
    long: int = round((point[1] - origin[1]) * 100)

    return (lat, long)

def createSTPoints(origin: tuple[float, float], data: DataFrame, locations: DataFrame) -> list[SpatiotemporalPoint]: 
    points: list[SpatiotemporalPoint] = list() 
    point_id: int = 0

    # go column by column
    for loc in data.columns[1:]: 
        if loc == "Batasan Hills Barangay Hall": 
            continue
        else: 
            station: DataFrame = (locations[locations["Station Name"] == loc])
            print(station.values)
            lat, long = convertToCartesian(origin, (station.values[3], station.values[4]))
            time = 1        # use day of the month

            concentrations = data[loc].astype(float)
            assert len(concentrations) == 30

            for i in range(30): 
                st_point = SpatiotemporalPoint(point_id, station.values[0], lat, long, time, concentrations[i])
                points.append(st_point)
                time += 1

            point_id += 1

    return points

def build_spatiotemporal_tree(st_points: list[SpatiotemporalPoint], c: float) -> tuple[TreeNode | None, dict[int, float]]:
    """Build a 3D k-d tree over (x, y, c * t) and return the (root, pm25s)"""
    if c <= 0:
        raise ValueError("Scaling factor c must be positive.")

    tree_points = [
        (stp.id, (stp.x, stp.y, c * stp.t))
        for stp in st_points
    ]

    pm25s = {stp.id: stp.pm25 for stp in st_points}  # for easier access
    root = buildTree(tree_points, 0, len(tree_points), Axis.X, dims=3)

    return (root, pm25s)


def compute_station_weights(distances: list[float], p: float) -> list[float]:
    """Calculate station weights using the inverse distance power law formula."""
    numer = [(1 / d_i) ** p for d_i in distances]
    denom = sum(numer)

    return [num / denom for num in numer]


def get_concentration(
    root: TreeNode | None,
    pm25s: dict[int, float],
    x: float,
    y: float,
    t: float,
    c: float,
    N: int = 5,  # how many neighbors
    p: float = 2.0,
    exclude_id: int | None = None,
    ) -> float:
    """Estimate pollution concentration w(x, y, ct)
    
    """
    # for querying the k-nearest st points
    neighbors = nearest_neighbors(
        root, 
        query=(x, y, c * t),
        k=N,
        exclude_id=exclude_id,
    )

    if not neighbors:
        # not sure yet what value it should be
        print("No neighbors, or k = 0")
        return pm25s[root.id] if root is not None else (-1.0 )      # this just returns the exact PM2.5 value at root

    # for exact space-time matches, where the distance is close to 0 to avoid div/zero
    w_exact = [pm25s[nei.id] for nei in neighbors if nei.distance_sq <= 1e-18]

    if w_exact:
        return sum(w_exact) / len(w_exact)

    distances = [math.sqrt(nei.distance_sq) for nei in neighbors]

    # station weight lambda_i
    lambdas = compute_station_weights(distances, p)
    # concentration w_i
    ws = [pm25s[nei.id] for nei in neighbors]

    return sum(lambda_i * w_i for lambda_i, w_i in zip(lambdas, ws))