"""Generate a realistic synthetic project folder and run survey_index.py --batch.

Creates made-up LandXML surfaces/alignments, LAS point clouds, Trimble JobXML
(.jxl) scans with station/frame geometry, coded CSV point exports, control
monuments, a GeoTIFF orthophoto, TBC .vce placeholders, and a public-domain
USGS NAIP aerial basemap (demo_ortho_usgs_naip.jpg) mapped to local synthetic
coordinates (E 1950-2250, N 1000-1225).

Usage::

    python examples/make_demo.py --out C:\\Temp\\file-finder-demo
"""
from __future__ import annotations

import argparse
import csv
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
ORTHO_SRC = Path(__file__).with_name("demo_ortho_usgs_naip.jpg")


def _write_landxml_surface(path: Path, name: str, n0: float, e0: float, nx: int, ny: int, step: float, z0: float) -> None:
    pts = []
    idx = 1
    for j in range(ny):
        for i in range(nx):
            n = n0 + j * step
            e = e0 + i * step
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
        '  <Units><Metric linearUnit="meter" areaUnit="squareMeter" volumeUnit="cubicMeter"/></Units>\n'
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


def _write_jxl(
    path: Path,
    job_name: str,
    scan_name: str,
    stn_name: str,
    stn_n: float,
    stn_e: float,
    stn_z: float,
    az_center_deg: float,
    half_fov_deg: float,
    reach: float,
    n_pts: int,
    ts: str,
) -> None:
    a1 = (az_center_deg - half_fov_deg) % 360.0
    a2 = (az_center_deg + half_fov_deg) % 360.0
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<JOBFile jobName="{job_name}" version="6.30" product="Trimble Access">
  <FieldBook>
    <PointRecord ID="1">
      <Name>{stn_name}</Name>
      <Deleted>false</Deleted>
      <Grid><North>{stn_n:.3f}</North><East>{stn_e:.3f}</East><Elevation>{stn_z:.3f}</Elevation></Grid>
    </PointRecord>
    <StationRecord ID="2">
      <StationName>{stn_name}</StationName>
      <TheodoliteHeight>1.620</TheodoliteHeight>
    </StationRecord>
    <BackBearingRecord ID="3">
      <OrientationCorrection>0.000000</OrientationCorrection>
    </BackBearingRecord>
    <ScanningFrameRecord ID="4">
      <AtDistance>{reach:.2f}</AtDistance>
      <Vertex><HorizontalCircle>{a1:.4f}</HorizontalCircle><VerticalCircle>82.0</VerticalCircle></Vertex>
      <Vertex><HorizontalCircle>{az_center_deg:.4f}</HorizontalCircle><VerticalCircle>90.0</VerticalCircle></Vertex>
      <Vertex><HorizontalCircle>{a2:.4f}</HorizontalCircle><VerticalCircle>82.0</VerticalCircle></Vertex>
      <Vertex><HorizontalCircle>{a2:.4f}</HorizontalCircle><VerticalCircle>98.0</VerticalCircle></Vertex>
      <Vertex><HorizontalCircle>{a1:.4f}</HorizontalCircle><VerticalCircle>98.0</VerticalCircle></Vertex>
    </ScanningFrameRecord>
    <ScanningRecord ID="5" TimeStamp="{ts}">
      <Name>{scan_name}</Name>
      <Deleted>false</Deleted>
      <StationID>2</StationID>
      <BackBearingID>3</BackBearingID>
      <ScanFrameID>4</ScanFrameID>
      <NumberOfPoints>{n_pts}</NumberOfPoints>
      <FileName>{scan_name}.tsf</FileName>
    </ScanningRecord>
  </FieldBook>
</JOBFile>
"""
    path.write_text(xml, encoding="utf-8")


def _write_csv(path: Path, n0: float, e0: float, dn: float, de: float, codes: list[str], n_pts: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for i in range(n_pts):
            n = n0 + rng.uniform(0, dn)
            e = e0 + rng.uniform(0, de)
            z = 142.0 + rng.uniform(-2.0, 6.0)
            w.writerow([1000 + i, f"{n:.3f}", f"{e:.3f}", f"{z:.3f}", codes[i % len(codes)]])


def _write_las(path: Path, e0: float, n0: float, de: float, dn: float, n_pts: int, seed: int) -> None:
    import laspy

    rng = np.random.default_rng(seed)
    las = laspy.create(point_format=2, file_version="1.4")
    las.header.offsets = [e0, n0, 140.0]
    las.header.scales = [0.001, 0.001, 0.001]
    las.x = e0 + rng.uniform(0, de, n_pts)
    las.y = n0 + rng.uniform(0, dn, n_pts)
    las.z = 142.0 + rng.uniform(0, 18.0, n_pts)
    las.write(str(path))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="Output folder for the synthetic project & index.html")
    args = ap.parse_args()
    root = Path(args.out)
    for sub in (
        "00-CONTROL",
        "01-DESIGN/SURFACES",
        "01-DESIGN/ALIGNMENTS",
        "02-ASBUILTS/SURFACES",
        "03-FIELD/2026/10-OCT",
        "04-SCANS",
        "05-POINT-CLOUDS",
        "06-ORTHOS",
        "07-TBC",
    ):
        (root / sub).mkdir(parents=True, exist_ok=True)

    # Control monuments around dam abutments & access road
    with (root / "00-CONTROL/2100-SITE-CONTROL.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for name, n, e, z, code in [
            ("CP101", 1214.5, 2158.0, 168.420, "MON BRASS CAP"),
            ("CP102", 1192.0, 2068.5, 152.185, "MON BRASS CAP"),
            ("CP103", 1134.0, 2060.0, 149.840, "MON BRASS CAP"),
            ("CP104", 1026.0, 2096.0, 167.910, "MON BRASS CAP"),
            ("BM201", 1205.0, 2015.0, 156.310, "BM CONCRETE"),
        ]:
            w.writerow([name, f"{n:.3f}", f"{e:.3f}", f"{z:.3f}", code])

    # Surfaces over spillway, powerhouse apron, and south abutment
    _write_landxml_surface(root / "01-DESIGN/SURFACES/2100-SPILLWAY-DESIGN-R2.xml", "SPILLWAY_DESIGN", 1122, 2088, 16, 16, 3.0, 142.0)
    _write_landxml_surface(root / "01-DESIGN/SURFACES/2100-OG-BEDROCK-R1.xml", "OG_BEDROCK", 1110, 2070, 22, 24, 3.5, 148.0)
    _write_landxml_surface(root / "02-ASBUILTS/SURFACES/26-285-BEDROCK-ASBUILT.xml", "BEDROCK_ASBUILT", 1125, 2085, 14, 15, 3.0, 144.0)
    _write_landxml_surface(root / "02-ASBUILTS/SURFACES/26-299-BEDROCK-ASBUILT.xml", "BEDROCK_ASBUILT", 1125, 2085, 17, 17, 3.0, 143.5)
    _write_landxml_surface(root / "02-ASBUILTS/SURFACES/26-294-POWERHOUSE-APRON.xml", "POWERHOUSE_APRON", 1164, 2078, 12, 12, 2.5, 146.0)

    # Alignments matching dam crest, access road, and tailrace/ductbank
    _write_landxml_alignment(root / "01-DESIGN/ALIGNMENTS/DAM-CREST-CL.xml", "DAM_CREST_CL", [(1018, 2109), (1120, 2140), (1218, 2169)])
    _write_landxml_alignment(root / "01-DESIGN/ALIGNMENTS/ACCESS-ROAD-CL.xml", "ACCESS_ROAD_CL", [(1222, 1992), (1196, 2028), (1192, 2068), (1186, 2090)])
    _write_landxml_alignment(root / "01-DESIGN/ALIGNMENTS/TAILRACE-DUCTBANK-CL.xml", "TAILRACE_DUCTBANK_CL", [(1160, 2002), (1152, 2055), (1156, 2092)])

    # Coded field CSVs
    _write_csv(root / "03-FIELD/2026/10-OCT/26-291-SPILLWAY-TOPO.csv", 1122, 2084, 48, 46, ["ROCK", "TOE", "CREST", "OG"], 340, 1)
    _write_csv(root / "03-FIELD/2026/10-OCT/26-295-TAILRACE-DUCT.csv", 1146, 2022, 22, 58, ["TRENCH_BOT", "CONDUIT", "EOP"], 195, 2)
    _write_csv(root / "03-FIELD/2026/10-OCT/26-298-POWERHOUSE-SLAB.csv", 1162, 2076, 30, 32, ["TOC", "EMBED", "FORM", "BOLT"], 160, 3)
    _write_csv(root / "03-FIELD/2026/10-OCT/26-301-ACCESS-ROAD-GRADE.csv", 1184, 1995, 24, 78, ["CL", "SHLD", "DITCH", "GRAVEL"], 220, 4)

    # Real Trimble JobXML scans with station + backsight + scan frame (rendered as scan wedges on Map!)
    _write_jxl(
        root / "04-SCANS/26-294-SPILLWAY-FACE.jxl",
        "26-294-SPILLWAY-FACE", "SPILLWAY_FACE_SCAN1", "CP103",
        1134.0, 2060.0, 149.840, az_center_deg=68.0, half_fov_deg=26.0, reach=72.0,
        n_pts=284500, ts="2026-10-18T14:22:00",
    )
    _write_jxl(
        root / "04-SCANS/26-297-POWERHOUSE-WALL.jxl",
        "26-297-POWERHOUSE-WALL", "POWERHOUSE_WALL_SCAN1", "CP102",
        1192.0, 2068.5, 152.185, az_center_deg=128.0, half_fov_deg=28.0, reach=52.0,
        n_pts=196400, ts="2026-10-21T10:15:00",
    )
    _write_jxl(
        root / "04-SCANS/26-299-DAM-DOWNSTREAM.jxl",
        "26-299-DAM-DOWNSTREAM", "DAM_FACE_SOUTH_SCAN1", "CP104",
        1026.0, 2096.0, 167.910, az_center_deg=24.0, half_fov_deg=18.0, reach=95.0,
        n_pts=412800, ts="2026-10-23T09:40:00",
    )

    # Point clouds (.las)
    _write_las(root / "05-POINT-CLOUDS/26-294-SPILLWAY-TLS.las", 2085.0, 1120.0, 52.0, 48.0, 12500, 11)
    _write_las(root / "05-POINT-CLOUDS/26-300-DAM-DRONE-LIDAR.las", 2060.0, 1020.0, 115.0, 190.0, 24000, 12)

    # Copy public-domain USGS NAIP aerial image as basemap + world file (E 1950..2250, N 1000..1225, 0.25 m/px)
    ortho = root / "06-ORTHOS/2026-10-20_RIVER_VALLEY_ORTHO.jpg"
    shutil.copy2(ORTHO_SRC, ortho)
    px = 0.25
    e0, n_top = 1950.0, 1225.0
    ortho.with_suffix(".jgw").write_text(f"{px}\n0.0\n0.0\n{-px}\n{e0 + px / 2}\n{n_top - px / 2}\n", encoding="ascii")

    # Placeholder TBC .vce files (distinct content so hash dedup keeps all three)
    (root / "07-TBC/2100-SPILLWAY-MASTER.vce").write_bytes(b"PK\x03\x04SPILLWAY" + b"\x00" * 485000)
    (root / "07-TBC/2100-POWERHOUSE-ASBUILTS.vce").write_bytes(b"PK\x03\x04POWERHOUSE" + b"\x00" * 312000)
    (root / "07-TBC/2100-UTILITIES-QC.vce").write_bytes(b"PK\x03\x04UTILITIES" + b"\x00" * 164000)

    cfg = root / "demo_index.toml"
    cfg.write_text(
        '[paths]\n'
        'priority = ["01-DESIGN", "02-ASBUILTS", "03-FIELD"]\n'
        'control_under = "00-CONTROL"\n'
        'csv_under = "03-FIELD"\n\n'
        '[map]\n'
        f'basemap = "{ortho.as_posix()}"\n'
        'basemap_resolution = 0.25\n',
        encoding="utf-8",
    )

    rc = subprocess.call([
        sys.executable, str(REPO / "survey_index.py"),
        "--path", str(root),
        "--config", str(cfg),
        "--batch",
        "--title", "2100 - River Valley Dam Upgrade (Synthetic Demo)",
        "--output-file", str(root / "index.html"),
    ])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
