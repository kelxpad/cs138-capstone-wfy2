"""Finite-difference advection-diffusion solver."""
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


def _transport_rate(dx, dy, u, v, diffusion):
    return abs(u) / dx + abs(v) / dy + 2 * diffusion * (1 / dx**2 + 1 / dy**2)


def stable_dt(dx, dy, u, v, diffusion, safety=0.8):
    """Conservative combined timestep cap for upwind advection and centered diffusion."""
    if not all(math.isfinite(x) for x in (dx,dy,u,v,diffusion,safety)):
        raise ValueError("PDE parameters must be finite.")
    if dx <= 0 or dy <= 0 or diffusion < 0 or not 0 < safety <= 1:
        raise ValueError("Positive spacings, nonnegative D, and 0 < safety <= 1 required.")
    rate = _transport_rate(dx, dy, u, v, diffusion)
    return safety/rate if rate else math.inf


def _interior_tendency(field, dx, dy, u, v, diffusion, source):
    center = field[1:-1,1:-1]
    cx = ((center-field[1:-1,:-2])/dx if u >= 0 else (field[1:-1,2:]-center)/dx)
    cy = ((center-field[:-2,1:-1])/dy if v >= 0 else (field[2:,1:-1]-center)/dy)
    lap = (field[1:-1,2:]-2*center+field[1:-1,:-2])/dx**2
    lap += (field[2:,1:-1]-2*center+field[:-2,1:-1])/dy**2
    return -u * cx - v * cy + diffusion * lap + source


def advance(field, dt, dx, dy, u, v, diffusion, source, background=1.0):
    """Take one RK4 step with a constant source and fixed scalar or grid edges."""
    if not math.isfinite(dt) or dt <= 0 or dt > stable_dt(dx, dy, u, v, diffusion, 1.0) * (1 + 1e-12):
        raise ValueError("Time step violates the combined stability bound.")
    if not np.isfinite(field).all() or not np.isfinite(source).all():
        raise ValueError("Field and source must be finite.")

    result = field.copy() if np.issubdtype(field.dtype, np.inexact) else field.astype(float)
    edges = np.broadcast_to(background, field.shape)
    result[[0, -1], :] = edges[[0, -1], :]
    result[:, [0, -1]] = edges[:, [0, -1]]
    stage = result.copy()
    interior = np.s_[1:-1, 1:-1]
    center = result[interior]
    src = source if np.isscalar(source) else source[interior]

    k1 = _interior_tendency(result, dx, dy, u, v, diffusion, src)
    stage[interior] = center + (dt / 2) * k1
    k2 = _interior_tendency(stage, dx, dy, u, v, diffusion, src)
    stage[interior] = center + (dt / 2) * k2
    k3 = _interior_tendency(stage, dx, dy, u, v, diffusion, src)
    stage[interior] = center + dt * k3
    k4 = _interior_tendency(stage, dx, dy, u, v, diffusion, src)
    center[:] = center + (dt / 6) * (k1 + 2 * k2 + 2 * k3 + k4)
    return result


def _evolve(initial, dx, dy, u, v, diffusion, source_bins, background, step_limit):
    field = initial.copy()
    snapshots = [field.copy()]
    t, max_dt, steps = 0.0, 0.0, 0
    for end, source in source_bins:
        while t < end:
            dt = min(step_limit, end - t)
            field = advance(field, dt, dx, dy, u, v, diffusion, source, background)
            t += dt
            if end - t <= 1e-9:
                t = end
            max_dt = max(max_dt, dt)
            steps += 1
        snapshots.append(field.copy())
    return {
        "initial": initial, "final": field, "snapshots": snapshots,
        "max_dt_s": max_dt, "steps": steps,
        "stability_number": max_dt * _transport_rate(dx, dy, u, v, diffusion),
        "minimum": float(field.min()), "maximum": float(field.max()),
    }


def run_transport(initial, dx, dy, u, v, diffusion, duration_s, safety=0.8):
    """Evolve a [northing, easting] concentration grid without emissions.

    Keep the supplied field's edge values fixed throughout the run.
    """
    initial = np.array(initial, dtype=float, copy=True)
    if initial.ndim != 2 or min(initial.shape) < 3 or not np.isfinite(initial).all():
        raise ValueError("The initial field must be a finite 2D grid with an interior.")
    if not math.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("The duration must be finite and positive.")
    step_limit = stable_dt(dx, dy, u, v, diffusion, safety)
    return _evolve(initial, dx, dy, u, v, diffusion, [(duration_s, 0.0)], initial, step_limit)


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
    # Fixed physical 500 m width, 2500 m length, independent of resolution.
    road = (abs(x-center) < 250) & (abs(y-center) < 1250)
    step_limit = stable_dt(cfg.dx_m,cfg.dx_m,u,v,cfg.diffusion_m2_s,cfg.safety)*dt_factor
    source_bins = (
        (hour * 3600.0, cfg.source_per_hour / 3600 * profile * road)
        for hour, profile in enumerate(traffic_profile, start=1)
    )
    return {"coords": coords, **_evolve(
        field, cfg.dx_m, cfg.dx_m, u, v, cfg.diffusion_m2_s, source_bins, cfg.background, step_limit
    )}
