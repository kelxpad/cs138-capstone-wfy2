"""Controlled, dimensionless-concentration PDE experiments, not QC predictions."""
from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class PilotConfig:
    length_m: float = 5000.0
    dx_m: float = 100.0
    duration_s: float = 7200.0
    diffusion_m2_s: float = 10.0
    background: float = 1.0
    safety: float = 0.8
    source_per_hour: float = 0.1


def stable_dt(dx, dy, u, v, diffusion, safety=0.8):
    """Combined monotonicity bound for Euler/upwind/central diffusion."""
    if not all(math.isfinite(x) for x in (dx,dy,u,v,diffusion,safety)):
        raise ValueError("PDE parameters must be finite.")
    if dx <= 0 or dy <= 0 or diffusion < 0 or not 0 < safety <= 1:
        raise ValueError("Positive spacings, nonnegative D, and 0 < safety <= 1 required.")
    rate = abs(u)/dx + abs(v)/dy + 2*diffusion*(1/dx**2 + 1/dy**2)
    return safety/rate if rate else math.inf


def advance(field, dt, dx, dy, u, v, diffusion, source, background=1.0):
    """One explicit step; arrays are [northing, easting]. Boundaries are fixed."""
    if dt <= 0 or dt > stable_dt(dx,dy,u,v,diffusion,1.0)*(1+1e-12):
        raise ValueError("Time step violates the combined stability bound.")
    if not np.isfinite(field).all() or not np.isfinite(source).all():
        raise ValueError("Field and source must be finite.")
    center = field[1:-1,1:-1]
    cx = ((center-field[1:-1,:-2])/dx if u >= 0 else (field[1:-1,2:]-center)/dx)
    cy = ((center-field[:-2,1:-1])/dy if v >= 0 else (field[2:,1:-1]-center)/dy)
    lap = (field[1:-1,2:]-2*center+field[1:-1,:-2])/dx**2
    lap += (field[2:,1:-1]-2*center+field[:-2,1:-1])/dy**2
    result = field.copy()
    src = source if np.isscalar(source) else source[1:-1,1:-1]
    result[1:-1,1:-1] = center + dt*(-u*cx-v*cy+diffusion*lap+src)
    result[[0,-1],:] = background
    result[:,[0,-1]] = background
    return result


def run_pilot(u, v, traffic_profile, config=PilotConfig(), dt_factor=1.0):
    """Use two normalized bins [07-08,08-09]; split steps at each hour."""
    cfg = config
    if cfg.duration_s != 7200 or len(traffic_profile) != 2:
        raise ValueError("The pilot requires exactly two one-hour source bins.")
    if not 0 < dt_factor <= 1 or any(not math.isfinite(q) or q < 0 for q in traffic_profile):
        raise ValueError("Invalid time-step factor or traffic profile.")
    intervals = round(cfg.length_m/cfg.dx_m)
    if not math.isclose(intervals*cfg.dx_m,cfg.length_m):
        raise ValueError("Grid spacing must divide the domain length.")
    coords = np.linspace(0,cfg.length_m,intervals+1)
    x,y = np.meshgrid(coords,coords)
    center = cfg.length_m/2
    field = cfg.background + 0.2*np.exp(-((x-center)**2+(y-center)**2)/(2*500**2))
    field[[0,-1],:] = cfg.background
    field[:,[0,-1]] = cfg.background
    initial = field.copy()
    # Fixed physical 500 m width, 2500 m length, independent of resolution.
    road = (abs(x-center) < 250) & (abs(y-center) < 1250)
    step_limit = stable_dt(cfg.dx_m,cfg.dx_m,u,v,cfg.diffusion_m2_s,cfg.safety)*dt_factor
    t, max_dt, steps = 0.0, 0.0, 0
    snapshots = [initial.copy()]
    for hour, profile in enumerate(traffic_profile):
        end = (hour+1)*3600.0
        source = cfg.source_per_hour/3600*profile*road
        while t < end-1e-9:
            dt = min(step_limit,end-t)
            field = advance(field,dt,cfg.dx_m,cfg.dx_m,u,v,cfg.diffusion_m2_s,source,cfg.background)
            t += dt
            max_dt = max(max_dt,dt)
            steps += 1
        snapshots.append(field.copy())
    rate = abs(u)/cfg.dx_m+abs(v)/cfg.dx_m+4*cfg.diffusion_m2_s/cfg.dx_m**2
    return {"coords":coords,"initial":initial,"final":field,"snapshots":snapshots,
            "max_dt_s":max_dt,"steps":steps,"stability_number":max_dt*rate,
            "minimum":float(field.min()),"maximum":float(field.max())}
