#!/usr/bin/env python3
"""TFF sitesinden Eskişehirspor fikstürünü ve grubun puan durumunu çekip data.json yazar."""
import json, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from bs4 import BeautifulSoup

BASE = "https://www.tff.org/Default.aspx"
PAGE_ID = 971          # Nesine 3. Lig puan cetveli ve fikstür sayfası
GRUP_ID = 3544         # 2026-27 sezonu 02. Grup (her sezon değişir)
CLUB_ID = "3"          # Eskişehirspor kulüp numarası (TFF'deki kulupID)
WEEKS = 34
LEAGUE, SEASON = "Nesine 3. Lig 2. Grup", "2026-2027"
HEADERS = {"User-Agent": "Mozilla/5.0 (kisisel eskisehirspor fikstur uygulamasi)"}
OUT = Path(__file__).with_name("data.json")

SHORT = {
 "ESKİŞEHİRSPOR KULÜBÜ": "Eskişehirspor", "ETİMESGUT SPOR KULÜBÜ": "Etimesgut Spor",
 "BALIKESİRSPOR": "Balıkesirspor", "GEMLİK SÜMERBEY FUTBOL SPOR A.Ş.": "Gemlik Sümerbey",
 "KARŞIYAKA": "Karşıyaka", "BURSA YILDIRIM SPOR KULÜBÜ": "Bursa Yıldırım",
 "BİGASPOR": "Bigaspor", "ESKİŞEHİR ANADOLU SPOR FAALİYETLERİ A.Ş.": "Eskişehir Anadolu",
 "AYVALIKGÜCÜ BELEDİYESPOR": "Ayvalıkgücü", "GAZİEMİR G.O.G. SPOR YAT. A.Ş.": "Gaziemir GOG",
 "ALANYA 1221 FUTBOL SPOR KULÜBÜ": "Alanya 1221", "KEPEZ SPOR FUTBOL A.Ş.": "Kepez Spor",
 "UŞAK SPOR A.Ş.": "Uşakspor", "1922 AKŞEHİR SPOR KULÜBÜ": "1922 Akşehir",
 "SÖKE 1970 SPOR KULÜBÜ": "Söke 1970", "ALTAY": "Altay", "BUCASPOR 1928": "Bucaspor 1928",
 "DENİZLİ İDMANYURDU 1959 SPOR KULÜBÜ": "Denizli İdmanyurdu",
}

def tr_title(s):
    s = s.replace("I", "ı").replace("İ", "i").lower()
    return " ".join(w[:1].replace("i", "İ").upper() + w[1:] for w in s.split())

def short(name):
    name = " ".join(name.split())
    return SHORT.get(name.upper().replace("i", "İ"), tr_title(name))

def get(week=None):
    params = {"pageID": PAGE_ID, "grupID": GRUP_ID}
    if week:
        params["hafta"] = week
    for attempt in range(3):
        try:
            r = requests.get(BASE, params=params, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            print(f"hafta={week} deneme {attempt+1} başarısız: {e}", file=sys.stderr)
            time.sleep(2)
    return None

def href(a): return a.get("href", "").lower()
def is_team(a): return "pageid=28" in href(a) and "kulupid=" in href(a)
def club(a): return re.search(r"kulupid=(\d+)", href(a)).group(1)
def has(parent, el): return any(x is el for x in parent.find_all("a"))

DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})\s+(\d{2}):(\d{2})")
SCORE_RE = re.compile(r"^(\d+)\s*-\s*(\d+)$")

def parse_matches(soup, week):
    """Sadece sayfanın üstündeki o haftanın maçlarını alır (alttaki sezon listesini atlar)."""
    links = soup.find_all("a", href=True)
    marker = soup.find(string=re.compile(r"Sezonu\s+Puan\s+Cetveli"))
    top = {id(a) for a in marker.find_all_previous("a", href=True)} if marker else None
    found = {}
    for i, a in enumerate(links):
        h = href(a)
        if "pageid=29" not in h or "macid=" not in h or i == 0 or i + 1 >= len(links):
            continue
        if top is not None and id(a) not in top:
            continue
        txt = a.get_text(strip=True)
        s = SCORE_RE.match(txt)
        if not s and txt != "-":          # "Detaylar" gibi bağlantıları atla
            continue
        home, away = links[i - 1], links[i + 1]
        if not (is_team(home) and is_team(away)):
            continue
        if CLUB_ID not in (club(home), club(away)):
            continue
        box = a.parent
        while box is not None and not (has(box, home) and has(box, away)):
            box = box.parent
        d = DATE_RE.search(box.get_text(" ")) if box is not None else None
        date = f"{d[3]}-{d[2]}-{d[1]}T{d[4]}:{d[5]}:00+03:00" if d else None
        mac = re.search(r"macid=(\d+)", h).group(1)
        found[mac] = {"week": week, "date": date,
                      "home": short(home.get_text()), "away": short(away.get_text()),
                      "hs": int(s[1]) if s else None, "as": int(s[2]) if s else None}
    return list(found.values())

def parse_standings(soup):
    rows = []
    for tr in soup.find_all("tr"):
        teams = [a for a in tr.find_all("a", href=True) if is_team(a)]
        if len(teams) != 1 or tr.find("a", href=re.compile("macid=", re.I)):
            continue
        cells = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
        nums = [int(c) for c in cells if re.fullmatch(r"-?\d+", c)]
        if len(nums) < 8:
            continue
        o, g, b, m, a, y, _av, p = nums[-8:]
        pos = re.match(r"\s*(\d+)\.", tr.get_text(" "))
        pos = int(pos[1]) if pos else len(rows) + 1
        if rows and pos == 1:      # İç/Dış saha tabloları başlıyor, dur
            break
        rows.append({"pos": pos, "team": short(re.sub(r"^\s*\d+\.\s*", "", teams[0].get_text())),
                     "o": o, "g": g, "b": b, "m": m, "a": a, "y": y, "p": p})
    return rows

def main():
    soup = get()
    standings = parse_standings(soup) if soup else []
    fixtures = []
    for w in range(1, WEEKS + 1):
        s = get(w)
        if s:
            fixtures += parse_matches(s, w)
        time.sleep(0.5)
    uniq = {}
    for m in fixtures:
        k = (m["home"], m["away"])
        if k not in uniq or (m["date"] and not uniq[k]["date"]):
            uniq[k] = m
    fixtures = sorted(uniq.values(), key=lambda m: m["week"])
    if len(standings) < 10 or len(fixtures) < 10:
        sys.exit(f"Veri eksik (puan satırı: {len(standings)}, maç: {len(fixtures)}), data.json değiştirilmedi.")
    data = {"league": LEAGUE, "season": SEASON, "standings": standings, "fixtures": fixtures}
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if {k: v for k, v in old.items() if k != "updated"} == data:
            print("Değişiklik yok."); return
    data["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("data.json güncellendi:", len(fixtures), "maç,", len(standings), "takım")

if __name__ == "__main__":
    main()
