#!/usr/bin/env python3
"""Fetch public apartment inventory and publish only dashboard fields."""
import json
import shutil
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://netanel-kiryat-gat-compound-5.mishtacken.co.il/"

class PageData(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = False
        self.buff = []
        self.candidates = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-page" in attrs:
            if attrs["data-page"]:
                self.candidates.append(attrs["data-page"])
            if tag == "script":
                self.active = True
                self.buff = []
    def handle_data(self, data):
        if self.active:
            self.buff.append(data)
    def handle_endtag(self, tag):
        if tag == "script" and self.active:
            self.candidates.append("".join(self.buff))
            self.active = False

def extract(html):
    p = PageData()
    p.feed(html)
    for candidate in p.candidates:
        try:
            properties = json.loads(candidate)["props"]["properties"]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(properties, list) and properties:
            return properties
    raise ValueError("No properties array in HTML data-page")

def snapshot(properties):
    # Validate before publishing: a partial response must not look like sold-out stock.
    if len(properties) != 157 or len({p["id"] for p in properties}) != 157:
        raise ValueError("Unexpected inventory size or duplicate IDs; review source")
    target = [p for p in properties if p["classification"] == "mishtaken"]
    if len(target) != 79:
        raise ValueError("Unexpected price-target allocation; review source")
    rows = []
    for p in target:
        a = p.get("additional") or {}
        parking = a.get("parking") or ""
        rows.append(dict(
            building=str(p["building"]), title=str(p["title"]),
            rooms=str(p["rooms"]), level=p["level"], sqm=p["sqm"],
            status=p["status"], type=p.get("type"),
            balcony=a.get("balcony_sqm"), garden=a.get("garden_sqm"),
            parking=parking, parkingCount=len([x for x in str(parking).split(",") if x.strip()]),
        ))
    return dict(updatedAt=datetime.now(timezone.utc).isoformat(),total=len(properties),
                apartments=rows)

def main():
    request = Request(URL, headers={"User-Agent":"DiraInventory/1.0", "Accept":"text/html", "Cache-Control":"no-cache"})
    with urlopen(request, timeout=35) as response:
        html = response.read().decode(response.headers.get_content_charset() or "utf-8")
    data = snapshot(extract(html))
    output = Path("_site")
    output.mkdir(exist_ok=True)
    shutil.copyfile("index.html", output / "index.html")
    (output / "apartments.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Fetched",data["total"],"properties; available:",sum(p["status"]=="for_sale" for p in data["apartments"]))

if __name__ == "__main__":
    main()
