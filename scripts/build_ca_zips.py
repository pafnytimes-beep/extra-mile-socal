import csv
import io
import json
import zipfile
import requests

GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_zcta_national.zip"
OUTPUT_FILE = "public/data/ca-zips.json"

resp = requests.get(GAZ_URL, timeout=60)
resp.raise_for_status()

ca_zips = {}
with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
    txt_name = [n for n in zf.namelist() if n.endswith(".txt")][0]
    with zf.open(txt_name) as raw_file:
        text_stream = io.TextIOWrapper(raw_file, encoding="utf-8")
        reader = csv.DictReader(text_stream, delimiter="|")
        for row in reader:
            clean = {k.strip(): v.strip() for k, v in row.items() if k}
            zcta = clean.get("GEOID", "")
            if zcta.isdigit() and 90000 <= int(zcta) <= 96199:
                ca_zips[zcta] = [
                    round(float(clean["INTPTLAT"]), 4),
                    round(float(clean["INTPTLONG"]), 4),
                ]

with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    json.dump(ca_zips, f, separators=(",", ":"))

print(f"Saved {len(ca_zips)} California ZCTAs to {OUTPUT_FILE}")