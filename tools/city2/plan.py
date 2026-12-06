"""
The compact coastal city: master plan data, in plan coordinates (metres).

  a: along the arrival axis, from the entrance camera toward azimuth 300 deg (the summer-solstice sunset, WNW)
  s: to the right of the axis (azimuth 30 deg, NNE)
  z: height; the city plain is z = 0; the sea is at z = SEA

Geography seen from the entrance: the ocean on the left (south-west), the mountains on the right (north-east), the
sun setting over the bay straight down the axis, behind the museum and between the towers of downtown.
The meridian wall keeps true north (it runs along world +y, i.e. diagonally across the plan).
"""
import math

SEA = -3.0

GRID = dict(a0=-1800.0, a1=5400.0, s0=-3000.0, s1=3600.0, res=4.5)

CAMERA_HERO = dict(a=0.0, s=0.0, z=1.65, heading_deg=300.0, pitch_deg=4.0, lens_mm=24.0, shift_y=0.06)

PLAZA = dict(a=(-25.0, 205.0), s=(-72.0, 72.0))
POOL = dict(a=(22.0, 188.0), s=(-5.0, 5.0), depth=0.35)
TREE_ROWS = dict(s=(-31.0, 31.0), a=(26.0, 178.0), step=15.2)
# the meridian wall: 60 m along world north from this plan point (it recedes diagonally to the right)
WALL = dict(a=60.0, s=15.0, length=60.0, height=12.0, thickness=1.0)
SUNDIAL = dict(a=44.0, s=24.0, radius=2.4)
MUSEUM = dict(a=(212.0, 320.0), s=(-96.0, 96.0), center=(264.0, 0.0), height=52.0)
CUBE = dict(a=150.0, s=-62.0, size=12.19)       # the 40 ft concrete cube (future installation), plaza south edge

# reserved sites for the architect's own projects (placeholders until real models are supplied)
PROJECT_SITES = [
    dict(id="P1", a=(48.0, 112.0), s=(-132.0, -84.0)),
    dict(id="P2", a=(-30.0, 30.0), s=(-160.0, -100.0)),
    dict(id="P3", a=(112.0, 186.0), s=(90.0, 150.0)),
    dict(id="P4", a=(18.0, 84.0), s=(96.0, 156.0)),
]

MUSEUM_HALF = 96.0
DOWNTOWN = dict(a=(430.0, 1380.0), s=(-240.0, 470.0), opening=78.0)
RESIDENTIAL = dict(a=(-700.0, 2300.0), s=(400.0, 1500.0))
# the headland: a long promontory across the bay on the left, rising to a plateau with layered sea cliffs
HEADLAND = dict(root=(-1300.0, -640.0), tip=(1780.0, -1150.0), w_root=560.0, w_tip=120.0, plateau=96.0)


def coast_s(a):
    """The mainland shoreline: water lies at s < coast_s(a). The city's waterfront runs along the bay; beyond
    downtown the coast turns right, so the axis (and the sunset) looks out over open sea; further on the mountains
    meet the water."""
    s = -280.0 + 22.0 * math.sin(a / 230.0) + 9.0 * math.sin(a / 71.0 + 1.3)
    if a > 1080.0:
        t = a - 1080.0
        s += 0.95 * t - 0.00011 * t * t
    if a < -520.0:                                    # behind the camera the mainland joins the headland's root
        s -= 1.6 * (-520.0 - a)
    return s


def headland_dist(a, s):
    """Signed distance (m) inside the headland (> 0 on land); works on numpy arrays."""
    import numpy as np
    a0, s0 = HEADLAND["root"]
    a1, s1 = HEADLAND["tip"]
    da, ds = a1 - a0, s1 - s0
    L2 = da * da + ds * ds
    t = np.clip(((a - a0) * da + (s - s0) * ds) / L2, 0, 1)
    pa, ps = a0 + t * da, s0 + t * ds
    d = np.hypot(a - pa, s - ps)
    w = HEADLAND["w_tip"] + (HEADLAND["w_root"] - HEADLAND["w_tip"]) * (1 - t) ** 0.7
    return w - d, t


def districts():
    """Named zones for the plan diagram."""
    return [
        ("Arrival plaza", PLAZA["a"], PLAZA["s"]),
        ("Museum", MUSEUM["a"], MUSEUM["s"]),
        ("Downtown", DOWNTOWN["a"], DOWNTOWN["s"]),
        ("Hillside residences", RESIDENTIAL["a"], RESIDENTIAL["s"]),
        ("Headland (cliff houses)", (600.0, 1700.0), (-1300.0, -820.0)),
    ]


# camera views: eye (a, s, z) and target (a, s, z) in plan coordinates; lens in mm (36 mm sensor width)
VIEWS = {
    # D: hero compositions (A: the entrance camera at eye level; B: from the raised arrival terrace; C: wide)
    "hero":        dict(eye=(0.0, 0.0, 1.65), target=(1000.0, 0.0, 1.65 + 1000 * math.tan(math.radians(4.0))), lens=24.0, shift_y=0.06),
    "hero_high":   dict(eye=(-45.0, 18.0, 9.5), target=(1000.0, -60.0, 60.0), lens=24.0, shift_y=0.02),
    "hero_wide":   dict(eye=(-30.0, 4.0, 1.65), target=(1000.0, 0.0, 70.0), lens=18.0, shift_y=0.04),
    "aerial":      dict(eye=(-700.0, -620.0, 420.0), target=(760.0, 140.0, 40.0), lens=28.0),
    "aerial_far":  dict(eye=(-1500.0, -1100.0, 820.0), target=(700.0, 150.0, 0.0), lens=30.0),
    "plan_top":    dict(eye=(650.0, 150.0, 6000.0), target=(650.0, 150.0, 0.0), lens=50.0, up_a=True, ortho=3400.0),
    "skyline":     dict(eye=(1000.0, -640.0, 12.0), target=(900.0, 120.0, 130.0), lens=30.0),
    "street":      dict(eye=(640.0, 165.0, 1.7), target=(900.0, 150.0, 60.0), lens=20.0),
    "hills_down":  dict(eye=(1150.0, 980.0, ("ground", 14.0)), target=(650.0, 250.0, 40.0), lens=26.0),
    "hills_up":    dict(eye=(1124.0, 700.0, 88.0), target=(880.0, 1010.0, 96.0), lens=35.0),
    "hills_road":  dict(eye=(980.0, 560.0, 60.0), target=(1250.0, 900.0, 95.0), lens=32.0),
    "cliff":       dict(eye=(548.0, -463.0, 50.0), target=(527.0, -588.0, 68.0), lens=45.0),
    "cliff_coast": dict(eye=(330.0, -440.0, 32.0), target=(1000.0, -760.0, 70.0), lens=35.0),
    "coast":       dict(eye=(330.0, ("coast", 12.0), 1.7), target=(1500.0, -950.0, 12.0), lens=24.0),
    "museum_ext":  dict(eye=(150.0, -118.0, 1.7), target=(264.0, 0.0, 20.0), lens=22.0),
    "museum_gal":  dict(eye=(234.0, -48.0, 2.55), target=(241.6, -78.0, 4.0), lens=18.0),
    "museum_atr":  dict(eye=(236.0, -4.0, 2.55), target=(330.0, -12.0, 13.0), lens=18.0),
}


def solar_azimuth(elevation_deg, latitude=34.05, declination=23.44):
    """Azimuth (deg from north, clockwise) of the setting sun at a given elevation on the summer solstice."""
    la, de, el = (math.radians(v) for v in (latitude, declination, elevation_deg))
    cosH = (math.sin(el) - math.sin(la) * math.sin(de)) / (math.cos(la) * math.cos(de))
    H = math.acos(max(-1.0, min(1.0, cosH)))                      # hour angle, afternoon (positive)
    az = math.atan2(math.sin(H), math.cos(H) * math.sin(la) - math.tan(de) * math.cos(la))
    return (math.degrees(az) + 180.0) % 360.0
