"""OpenStreetMap haritasını SUMO yol ağına çevirir.

Harita dosyası depoda duruyorsa onu kullanır; böylece herkes aynı ağı elde
eder. Haritayı yeniden indirmek için: --download
"""
import argparse
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

import sumolib
import yaml

ROOT = Path(__file__).resolve().parent.parent


def download_osm(osm: dict, target: Path) -> None:
    """Seçilen dikdörtgendeki araç yollarını Overpass API'den indirir."""
    bbox = ",".join(str(value) for value in osm["bbox"])
    types = "|".join(osm["road_types"])
    query = (
        f'[out:xml][timeout:90];(way[highway~"^({types})$"]({bbox});'
        "relation[restriction](bw););(._;>;);out body;"
    )
    request = urllib.request.Request(
        osm["url"],
        data=urllib.parse.urlencode({"data": query}).encode(),
        headers={"User-Agent": "traffic-sim-student/1.0"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        target.write_bytes(response.read())


def convert(config: dict) -> None:
    """netconvert ile .osm dosyasını .net.xml dosyasına çevirir."""
    south, west, north, east = config["osm"]["bbox"]
    subprocess.run(
        [
            sumolib.checkBinary("netconvert"),
            "--osm-files", config["files"]["osm"],
            "--output-file", config["files"]["net"],
            "--type-files", config["files"]["types"],
            "--keep-edges.in-geo-boundary", f"{west},{south},{east},{north}",
            "--keep-edges.components", "1",     # kopuk yol parçalarını at
            "--geometry.remove", "true",        # gereksiz ara noktaları sil
            "--junctions.join", "true",         # bölünmüş kavşakları birleştir
            "--junctions.join-dist", "20",
            "--tls.guess-signals", "true",      # yaya geçidindeki ışığı kavşağa taşı
            "--tls.discard-simple", "true",     # kavşak olmayan ışıkları at
            "--tls.default-type", "static",     # sabit zamanlı sinyal
            "--tls.unset", ",".join(config["ignored_signals"]),
            "--no-turnarounds", "true",         # yol sonlarında U dönüşü yok
            "--output.street-names", "true",
        ],
        check=True,
        cwd=ROOT,  # ağ dosyasına bilgisayara özel yollar yazılmasın
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true",
                        help="haritayı OpenStreetMap'ten yeniden indir")
    args = parser.parse_args()

    config = yaml.safe_load(
        (ROOT / "config" / "network.yaml").read_text(encoding="utf-8"))
    osm_file = ROOT / config["files"]["osm"]
    net_file = ROOT / config["files"]["net"]

    if args.download or not osm_file.exists():
        print("Harita indiriliyor...")
        download_osm(config["osm"], osm_file)
    convert(config)

    net = sumolib.net.readNet(str(net_file))
    print(f"Ağ hazır: {len(net.getEdges())} yol, "
          f"{len(net.getTrafficLights())} ışıklı kavşak")
    found = {light.getID() for light in net.getTrafficLights()}
    for junction in config["junctions"]:
        if junction["signal"] not in found:
            raise SystemExit(f"HATA: {junction['name']} ağda bulunamadı.")
        print(f"  {junction['id']}: {junction['name']}")


if __name__ == "__main__":
    main()
