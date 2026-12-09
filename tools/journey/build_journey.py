"""
PARALLAX journey: the scene list (site/public/journey/journey.json), from the portfolio facts.

    python3 build_journey.py

Facts come only from app/src/content/portfolio.json (with its sources); which projects are shown, and how the owner's
role is described, from site/src/content/publication.json. Images: the film's frames and the project's own renders
(public, in site/public/journey/scenes) and the portfolio's plates and drawings (private: site/public/journey/private,
never committed). Annotations are short facts from the record, never new claims.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = json.load(open(os.path.join(ROOT, "app/src/content/portfolio.json")))
PUB = json.load(open(os.path.join(ROOT, "site/src/content/publication.json")))
BY = {p["id"]: p for p in P}

# the seven projects the portfolio illustrates, in its own order, with their plates, drawings and notes (facts only)
WORKS = [
    ("beverly-hills-high-school", "Beverly Hills", "intimate",
     dict(hero="bhhs_campus", drawing="bhhs_elevation", gallery=[],
          notes=["the 1928 building, kept", "a school open throughout the works"])),
    ("javits", "Javits", "monumental",
     dict(hero="javits_corner", drawing="javits_section", drawing2="javits_skin",
          gallery=["javits_11th", "javits_ballroom", "javits_atrium"],
          notes=["~500,000 SF contiguous hall", "one-acre rooftop farm", "glass pavilion for 1,500"])),
    ("mercedes-benz-stadium", "Mercedes-Benz", "monumental",
     dict(hero="mbs_skyline", drawing="mbs_elevation", gallery=["mbs_aerial", "mbs_suites"],
          notes=["eight triangular roof petals", "1,800,000 SF"])),
    ("zhumadian", "Zhumadian", "cultural",
     dict(hero="zmd_entrance", drawing="zmd_elevation", drawing2="zmd_plan", gallery=["zmd_courtyard", "zmd_hall"],
          notes=["a rounded triangular seed", "earth · heaven · people"])),
    ("amador", "Amador", "monumental",
     dict(hero="amador_aerial", drawing="amador_massing", drawing2="amador_plan", gallery=["amador_facade", "amador_concourse"],
          notes=["between the Canal and the old city", "an undulating glass facade"])),
    ("longgang", "Longgang", "cultural",
     dict(hero="longgang_entrance", drawing="longgang_diagrams", gallery=["longgang_forms", "longgang_site"],
          notes=["the pipa and the violin", "light through the sound holes"])),
    ("guangzhou", "Guangzhou", "monumental",
     dict(hero="gz_bridge", drawing="gz_phasing", gallery=["gz_canopy", "gz_masterplan"],
          notes=["15,000,000 SF", "beside the airport"])),
]

S = "scenes/"
V = "private/"
MAN = json.load(open(os.path.join(ROOT, "site/public/journey/private/portfolio_manifest.json"))) if os.path.exists(
    os.path.join(ROOT, "site/public/journey/private/portfolio_manifest.json")) else {}


def wide(d):
    """A drawing wide enough to run beneath or beside a plate (otherwise it belongs on the project's second page)."""
    sz = MAN.get(d, {}).get("size")
    return bool(sz) and sz[0] / sz[1] >= 2.0


def project_meta(p):
    status = {"completed": "Completed", "competition": "Competition entry", "not-stated": ""}.get(p.get("status", ""), "")
    year = (p.get("completion") or "").split(" ")[0] if p.get("completion") else ""
    meta = [p.get("location", ""), p.get("typology", "")]
    if p.get("area"):
        meta.append(p["area"].split(" (")[0].split(";")[0])
    if status:
        meta.append(status + (f" {year}" if year[:2] in ("19", "20") else ""))
    return [m for m in meta if m]


def role_text(pid):
    inv = PUB.get("projects", {}).get(pid, {}).get("involvement", "unconfirmed")
    return {"designed": "Designed by Gustavo Bustamante", "managed": "Managed by Gustavo Bustamante",
            "contributed": "A contribution by Gustavo Bustamante", "conceptual": "A conceptual study",
            "third-party": "Shown for context", "unconfirmed": ""}.get(inv, "")


def main():
    scenes = []
    add = lambda **k: scenes.append({a: b for a, b in k.items() if b is not None})
    # Prologue: the arrival, as the film left it (the same frame the live world began from)
    add(id="arrival", chapter="", kind="full", image="../film/handoff.jpg", depth=S + "handoff_d.png",
        kicker="PARALLAX", title="The arrival", text="Walk on. Scroll, swipe, or use the arrow keys.", light="sunset")
    # I. The city: the film's golden hour, then the precinct at dusk and blue hour
    add(id="city", chapter="I", kind="full", image=S + "film_aerial.jpg", depth=S + "film_aerial_d.png",
        kicker="I · The city", title="A city on the shelf between the ocean and the mountains",
        notes=[["ocean, to the west", 0.16, 0.62], ["the mountains", 0.78, 0.34], ["the spire", 0.48, 0.12]],
        lines="skyline", light="sunset")
    add(id="residences", chapter="I", kind="full", image=S + "film_residences.jpg", depth=S + "film_residences_d.png",
        kicker="I · The city", title="Houses held in the cliff", notes=[["terraces, pools, the slope", 0.7, 0.78]],
        light="sunset")
    add(id="fins", chapter="I", kind="full", image=S + "film_fins.jpg", depth=S + "film_fins_d.png",
        kicker="I · The city", title="Glass that catches the last sun", light="sunset")
    add(id="dusk", chapter="I", kind="full", image=S + "r_plate_dusk.jpg", depth=S + "r_plate_dusk_d.png",
        kicker="I · The city", title="Dusk", text="The light goes down as you walk.", light="dusk")
    add(id="skyline", chapter="I", kind="full", image=S + "r_skyline_blue.jpg", depth=S + "r_skyline_blue_d.png",
        kicker="I · The city", title="Blue hour", notes=[["the towers, 90–240 m", 0.36, 0.22]], lines="skyline", light="blue")
    add(id="meridian", chapter="I", kind="full", image=S + "r_meridian_blue.jpg", depth=S + "r_meridian_blue_d.png",
        kicker="I · The city", title="The Meridian", text="Nine glass fins, a split crown.", light="blue")
    # II. Works: an index of all twenty, then the seven the portfolio illustrates
    idx = []
    for p in P:
        pub = PUB.get("projects", {}).get(p["id"], {}).get("publish", "pending")
        if pub == "hidden":
            continue
        idx.append({"id": p["id"], "name": p["name"], "location": p.get("location", ""),
                    "visit": any(w[0] == p["id"] for w in WORKS)})
    add(id="works", chapter="II", kind="index", kicker="II · Works", title="Works",
        text="Twenty projects from the portfolio. Seven can be visited; the others are recorded here.", index=idx, light="night")
    for n, (pid, short, mood, w) in enumerate(WORKS, 1):
        p = BY[pid]
        meta = project_meta(p)
        credits = p.get("teamCredits", [])
        d1 = w["drawing"] if wide(w["drawing"]) else None
        d2 = w.get("drawing2") or (None if d1 else w["drawing"])
        add(id=pid, chapter="II", kind="plate", project=pid, mood=mood, number=f"{n:02d}", image=V + w["hero"] + ".jpg",
            depth=V + w["hero"] + "_d.png", drawing=(V + d1 + ".png") if d1 else None, kicker=f"II · Works · {n:02d}",
            title=p["name"], meta=meta, notes=w["notes"], role=role_text(pid),
            text=p.get("description", "")[:420], light="night")
        if w["gallery"] or d2:
            add(id=pid + "-2", chapter="II", kind="gallery", project=pid, mood=mood,
                images=[V + g + ".jpg" for g in w["gallery"]], drawing=(V + d2 + ".png") if d2 else None,
                kicker=f"II · Works · {n:02d}", title=short,
                responsibilities=p.get("responsibilities", [])[:5],
                credits=credits[:6], light="night",
                source="Images and drawings: the owner's portfolio (renderings and photographs by the project teams).")
    # III. The museum
    add(id="museum", chapter="III", kind="full", image=S + "r_museum_blue.jpg", depth=S + "r_museum_blue_d.png",
        kicker="III · The museum", title="The museum",
        text="Glass rooms over still water; inside, art and the Cube. (The canvases shown are placeholders.)",
        light="blue")
    add(id="cube", chapter="III", kind="full", image=S + "cube_entrance.jpg", depth=S + "cube_entrance_d.png",
        kicker="III · The museum", title="The Cube",
        text="Forty feet of concrete on every side. A path across still water to a single chair, a light from above, "
             "and the city's lines passing along the walls like a memory.", light="night")
    add(id="cube-water", chapter="III", kind="full", image=S + "cube_water.jpg", depth=S + "cube_water_d.png",
        kicker="III · The museum", title="Water, light, memory",
        text="An installation in development. The projection will one day be personal; here it is the architect's.",
        light="night")
    add(id="gallery", chapter="III", kind="full", image=S + "r_gallery_blue.jpg", depth=S + "r_gallery_blue_d.png",
        kicker="III · The museum", title="The gallery",
        text="Step inside and walk. The canvases and sculptures are placeholders until the collection is chosen.",
        action="walk-gallery", light="night")
    json.dump({"scenes": scenes, "note": "Generated by tools/journey/build_journey.py; facts from portfolio.json."},
              open(os.path.join(ROOT, "site/public/journey/journey.json"), "w"), indent=1, ensure_ascii=False)
    print(len(scenes), "scenes")


if __name__ == "__main__":
    main()
