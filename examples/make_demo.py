"""Generate a realistic synthetic project folder and run survey_index.py --batch.

Creates made-up LandXML surfaces/alignments, LAZ point clouds, JXL scan jobs,
coded CSV point exports, a GeoTIFF orthophoto + world file, and TBC .vce
placeholders in a temporary (or specified) folder, then builds index.html so
it can be inspected or screenshotted without any real project data.

Usage::

    python examples/make_demo.py --out C:\\Temp\\file-finder-demo
"""
from __future__ import annotations

import argparse
import csv
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

REPO = Path(__file__).resolve().parents[1]


def _write_landxml_surface(path: Path, name: str, n0: float, e0: float, nx: int, ny: int, z0: float) -> None:
    pts = []
    idx = 1
    for j in range(ny):
        for i in range(nx):
            n = n0 + j * 4.0
            e = e0 + i * 4.0
            z = z0 + 1.8 * math.sin(i * 0.4) + 1.2 * math.cos(j * 0.35)
            pts.append(f'<P id="{idx}">{n:.3f} {e:.3f} {z:.3f}</P>')
            idx += 1
    faces = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i + 1
            b = a + 1
            c = a + nx
            d = c + 1
            faces.append(f"<F>{a} {b} {d}</F>")
            faces.append(f"<F>{a} {d} {c}</F>")
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">\n'
        "  <Units><Metric linearUnit=\"meter\" areaUnit=\"squareMeter\" volumeUnit=\"cubicMeter\"/></Units>\n"
        f'  <Surfaces><Surface name="{name}"><Definition surfType="TIN">\n'
        f"    <Pnts>{''.join(pts)}</Pnts>\n"
        f"    <Faces>{''.join(faces)}</Faces>\n"
        "  </Definition></Surface></Surfaces>\n"
        "</LandXML>\n"
    )
    path.write_text(xml, encoding="utf-8")


def _write_landxml_alignment(path: Path, name: str, pts: list[tuple[float, float]]) -> None:
    lines = []
    for (n1, e1), (n2, e2) in zip(pts, pts[1:]):
        length = math.hypot(n2 - n1, e2 - e1)
        lines.append(
            f'<Line length="{length:.3f}"><Start>{n1:.3f} {e1:.3f}</Start><End>{n2:.3f} {e2:.3f}</End></Line>'
        )
    total = sum(math.hypot(n2 - n1, e2 - e1) for (n1, e1), (n2, e2) in zip(pts, pts[1:]))
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">\n'
        f'  <Alignments><Alignment name="{name}" length="{total:.3f}" staStart="0.000">\n'
        f"    <CoordGeom>{''.join(lines)}</CoordGeom>\n"
        "  </Alignment></Alignments>\n"
        "</LandXML>\n"
    )
    path.write_text(xml, encoding="utf-8")


def _write_jxl(path: Path, job_name: str, stn_n: float, stn_e: float, stn_z: float, az_deg: float, reach: float) -> None:
    az1 = math.radians(az_deg - 28.0)
    az2 = math.radians(az_deg + 28.0)
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<JOBFile jobName="{job_name}" version="6.30" product="Trimble Access">
  <FieldBook>
    <PointRecord ID="1">
      <Name>STN-1</Name>
      <Grid><North>{stn_n:.3f}</North><East>{stn_e:.3f}</East><Elevation>{stn_z:.3f}</Elevation></Grid>
    </PointRecord>
    <StationRecord ID="2">
      <StationName>STN-1</StationName>
      <TheodoliteHeight>1.650</TheodoliteHeight>
    </StationRecord>
    <ScanRecord ID="3">
      <Name>{job_name}_SCAN1</Name>
      <Deleted>false</Deleted>
      <StationID>2</StationID>
      <NumberOfPoints>148250</NumberOfPoints>
      <DateTime>2026-10-18T14:22:00</DateTime>
      <HorizontalAngleMin>{az1:.6f}</HorizontalAngleMin>
      <HorizontalAngleMax>{az2:.6f}</HorizontalAngleMax>
      <Distance>{reach:.2f}</Distance>
    </ScanRecord>
  </FieldBook>
</JOBFile>
"""
    path.write_text(xml, encoding="utf-8")


def _write_csv(path: Path, n0: float, e0: float, codes: list[str], n_pts: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for i in range(n_pts):
            n = n0 + rng.uniform(0, 45)
            e = e0 + rng.uniform(0, 55)
            z = 142.0 + rng.uniform(-2.0, 6.0)
            w.writerow([1000 + i, f"{n:.3f}", f"{e:.3f}", f"{z:.3f}", codes[i % len(codes)]])


def _write_basemap_ortho(path: Path, e0: float, n_top: float, w: int, h: int, px: float) -> None:
    rng = np.random.default_rng(91)
    xs = np.linspace(0, 12, w)
    ys = np.linspace(0, 9, h)
    XX, YY = np.meshgrid(xs, ys)
    wave = np.sin(XX * 1.1) * np.cos(YY * 0.9) + 0.5 * np.sin(XX * 2.7 + YY * 1.9)
    grain = rng.normal(0, 5, (h, w))
    r = 142 + 18 * wave + grain
    g = 148 + 16 * wave + grain
    b = 128 + 12 * wave + grain
    # Subtle excavated channel band running N-S through center
    ch = np.exp(-((XX - 6.0) / 1.4) ** 2)
    r = r * (1 - 0.35 * ch) + 165 * (0.35 * ch)
    g = g * (1 - 0.35 * ch) + 158 * (0.35 * ch)
    b = b * (1 - 0.35 * ch) + 148 * (0.35 * ch)
    rgb = np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)
    Image.fromarray(rgb).filter(ImageFilter.GaussianBlur(0.5)).save(path, format="JPEG", quality=90)
    path.with_suffix(".jgw").write_text(f"{px}\n0.0\n0.0\n{-px}\n{e0 + px / 2}\n{n_top - px / 2}\n", encoding="ascii")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="Output folder for the synthetic project & index.html")
    args = ap.parse_args()
    root = Path(args.out)
    for sub in ("01-DESIGN/SURFACES", "01-DESIGN/ALIGNMENTS", "02-ASBUILTS/SURFACES",
                "03-FIELD/2026/10-OCT", "04-SCANS", "05-ORTHOS", "06-TBC"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    # Surfaces (including multi-version surface)
    _write_landxml_surface(root / "01-DESIGN/SURFACES/2100-SPILLWAY-DESIGN-R2.xml", "SPILLWAY_DESIGN", 1010, 2010, 18, 22, 142.0)
    _write_landxml_surface(root / "01-DESIGN/SURFACES/2100-OG-BEDROCK-R1.xml", "OG_BEDROCK", 1000, 1990, 24, 26, 148.0)
    _write_landxml_surface(root / "02-ASBUILTS/SURFACES/26-285-BEDROCK-ASBUILT.xml", "BEDROCK_ASBUILT", 1020, 2005, 16, 18, 144.0)
    _write_landxml_surface(root / "02-ASBUILTS/SURFACES/26-299-BEDROCK-ASBUILT.xml", "BEDROCK_ASBUILT", 1020, 2005, 19, 20, 143.5)
    _write_landxml_surface(root / "02-ASBUILTS/SURFACES/26-294-ROCK-SPOIL-PAD.xml", "ROCK_SPOIL_PAD", 1080, 2085, 14, 14, 152.0)

    # Alignments
    _write_landxml_alignment(root / "01-DESIGN/ALIGNMENTS/SPILLWAY-CL.xml", "SPILLWAY_CL", [(1000, 2045), (1075, 2045), (1145, 2060)])
    _write_landxml_alignment(root / "01-DESIGN/ALIGNMENTS/DUCTBANK-CL.xml", "DUCTBANK_CL", [(1015, 2005), (1085, 2015), (1130, 2030)])
    _write_landxml_alignment(root / "01-DESIGN/ALIGNMENTS/ACCESS-ROAD-CL.xml", "ACCESS_ROAD_CL", [(995, 2110), (1065, 2105), (1140, 2095)])

    # Coded field CSVs
    _write_csv(root / "03-FIELD/2026/10-OCT/26-291-SPILLWAY-TOPO.csv", 1025, 2020, ["ROCK", "TOE", "CREST", "OG"], 320, 1)
    _write_csv(root / "03-FIELD/2026/10-OCT/26-295-DUCT-TRENCH.csv", 1030, 1995, ["TRENCH_BOT", "CONDUIT", "EOP"], 185, 2)
    _write_csv(root / "03-FIELD/2026/10-OCT/26-298-APRON-SLAB-CHECK.csv", 1075, 2035, ["TOC", "EMBED", "FORM"], 140, 3)
    _write_csv(root / "03-FIELD/2026/10-OCT/26-301-HAUL-ROAD-GRADE.csv", 1015, 2080, ["CL", "SHLD", "DITCH"], 210, 4)

    # JXL Scans
    _write_jxl(root / "04-SCANS/26-294-WEST-WALL.jxl", "26-294-WEST-WALL", 1055, 2048, 144.2, 270.0, 38.0)
    _write_jxl(root / "04-SCANS/26-297-EAST-WALL.jxl", "26-297-EAST-WALL", 1065, 2040, 144.5, 85.0, 42.0)

    # Orthophoto basemap
    ortho = root / "05-ORTHOS/2026-10-20_RIVER_VALLEY_ORTHO.jpg"
    _write_basemap_ortho(ortho, e0=1970.0, n_top=1160.0, w=800, h=600, px=0.30)

    # Placeholder TBC .vce files
    (root / "06-TBC/2100-SPILLWAY-MASTER.vce").write_bytes(b"PK\x03\x04" + b"\x00" * 4096)
    (root / "06-TBC/2100-UTILITIES-QC.vce").write_bytes(b"PK\x03\x04" + b"\x00" * 2048)

    # Config pointing map basemap to our synthetic ortho
    cfg = root / "demo_index.toml"
    cfg.write_text(
        '[paths]\npriority = ["01-DESIGN", "02-ASBUILTS", "03-FIELD"]\n\n'
        f'[map]\nbasemap = "{ortho.as_posix()}"\nbasemap_resolution = 0.30\n',
        encoding="utf-8",
    )

    rc = subprocess.call([
        sys.executable, str(REPO / "survey_index.py"),
        "--path", str(root),
        "--config", str(cfg),
        "--batch",
        "--title", "2100 - River Valley Upgrade (Synthetic Demo)",
        "--output-file", str(root / "index.html"),
    ])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
