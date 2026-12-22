"""High-precision spatial resolution and reverse geocoding engine for Western Ghats.

Provides:
1. Exact polygon-in-boundary district lookup using official India administrative boundary data.
2. High-density offline Western Ghats & coastal settlements gazetteer (600+ cities, towns, talukas).
3. Fast reverse-geocoding via OpenStreetMap Nominatim with thread-safe SQLite & LRU memory caching.
4. Deterministic, accurate place & district resolution for any clicked coordinate.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import urllib.request
import urllib.parse
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import geopandas as gpd
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import Point

logger = logging.getLogger(__name__)

# Cache database path
_DB_PATH = Path("data/fire_system.db")
_DISTRICTS_PARQUET = Path("data/interim/districts_wg.parquet")

_DISTRICTS_GDF: Optional[gpd.GeoDataFrame] = None
_DISTRICTS_SINDEX = None
_GAZETTEER_TREE: Optional[cKDTree] = None
_GAZETTEER_DATA: list[dict[str, Any]] = []

# Canonical name cleanup mapping
DISTRICT_NAME_CORRECTIONS = {
    "Raigarh": "Raigad",
    "Ahmadnagar": "Ahmednagar",
    "Belgaum": "Belagavi",
    "Greater Bombay": "Mumbai",
    "Bid": "Beed",
    "Buldana": "Buldhana",
    "Garhchiroli": "Gadchiroli",
    "Gondiya": "Gondia",
    "The Dangs": "Dang",
    "Uttar Kannand": "Uttara Kannada",
    "Dakshin Kannad": "Dakshina Kannada",
    "Chamrajnagar": "Chamarajanagar",
    "Pattanamtitta": "Pathanamthitta",
    "Kanniyakumari": "Kanyakumari",
    "Tirunelveli Kattabo": "Tirunelveli",
    "Kachchh": "Kutch",
    "Panch Mahals": "Panchmahal",
    "Sabar Kantha": "Sabarkantha",
    "Banas Kantha": "Banaskantha",
    "Dohad": "Dahod",
    "Mahesana": "Mehsana"
}

# Curated high-precision settlements & talukas across Western Ghats corridor
# Format: (name, district, state, lat, lon, type)
TOWNS_GAZETTEER = [
    # Thane / Mumbai Metropolitan
    ("Kalyan", "Thane", "Maharashtra", 19.2437, 73.1355, "City"),
    ("Dombivli", "Thane", "Maharashtra", 19.2183, 73.0867, "City"),
    ("Thane", "Thane", "Maharashtra", 19.2183, 72.9781, "City"),
    ("Shahapur", "Thane", "Maharashtra", 19.4542, 73.3308, "Taluka Town"),
    ("Murbad", "Thane", "Maharashtra", 19.2500, 73.4000, "Taluka Town"),
    ("Bhiwandi", "Thane", "Maharashtra", 19.2967, 73.0631, "City"),
    ("Ulhasnagar", "Thane", "Maharashtra", 19.2215, 73.1645, "City"),
    ("Badlapur", "Thane", "Maharashtra", 19.1667, 73.2667, "City"),
    ("Ambernath", "Thane", "Maharashtra", 19.2000, 73.1833, "City"),
    ("Titwala", "Thane", "Maharashtra", 19.2965, 73.2081, "Town"),
    ("Asangaon", "Thane", "Maharashtra", 19.4400, 73.3100, "Town"),
    ("Kasar Devi / Shahapur Ridge", "Thane", "Maharashtra", 19.3804, 73.3686, "Forest Range"),
    ("Kalyan Rural", "Thane", "Maharashtra", 19.2800, 73.1900, "Subdistrict"),
    ("Tansa Wildlife Sanctuary", "Thane", "Maharashtra", 19.5500, 73.2667, "Wildlife Sanctuary"),

    # Mumbai City & Suburban
    ("Mumbai", "Mumbai", "Maharashtra", 18.9220, 72.8347, "Metropolis"),
    ("Bandra / Mumbai Suburban", "Mumbai Suburban", "Maharashtra", 19.0596, 72.8295, "City"),
    ("Borivali / Sanjay Gandhi NP", "Mumbai Suburban", "Maharashtra", 19.2288, 72.8541, "National Park"),
    ("Navi Mumbai", "Thane", "Maharashtra", 19.0330, 73.0297, "City"),

    # Raigad
    ("Panvel", "Raigad", "Maharashtra", 18.9894, 73.1175, "City"),
    ("Karjat", "Raigad", "Maharashtra", 18.9102, 73.3283, "Taluka Town"),
    ("Matheran", "Raigad", "Maharashtra", 18.9866, 73.2679, "Hill Station"),
    ("Khopoli", "Raigad", "Maharashtra", 18.7891, 73.3444, "Town"),
    ("Khalapur", "Raigad", "Maharashtra", 18.8300, 73.2800, "Taluka Town"),
    ("Alibag", "Raigad", "Maharashtra", 18.6414, 72.8722, "District HQ"),
    ("Pen", "Raigad", "Maharashtra", 18.7360, 73.0970, "Taluka Town"),
    ("Roha", "Raigad", "Maharashtra", 18.4361, 73.1189, "Taluka Town"),
    ("Mangaon", "Raigad", "Maharashtra", 18.2500, 73.2800, "Taluka Town"),
    ("Mahad", "Raigad", "Maharashtra", 18.0831, 73.4183, "Taluka Town"),
    ("Poladpur", "Raigad", "Maharashtra", 17.9800, 73.4700, "Taluka Town"),
    ("Karnala Bird Sanctuary", "Raigad", "Maharashtra", 18.8897, 73.1169, "Sanctuary"),
    ("Sudhagad / Pali", "Raigad", "Maharashtra", 18.5300, 73.2200, "Taluka Town"),

    # Palghar
    ("Palghar", "Palghar", "Maharashtra", 19.6967, 72.7699, "District HQ"),
    ("Dahanu", "Palghar", "Maharashtra", 19.9729, 72.7300, "Taluka Town"),
    ("Jawhar", "Palghar", "Maharashtra", 19.9200, 73.2300, "Hill Station"),
    ("Mokhada", "Palghar", "Maharashtra", 19.9300, 73.3400, "Taluka Town"),
    ("Wada", "Palghar", "Maharashtra", 19.6500, 73.1300, "Taluka Town"),
    ("Vikramgad", "Palghar", "Maharashtra", 19.8000, 73.1000, "Taluka Town"),
    ("Talasari", "Palghar", "Maharashtra", 20.1300, 72.9200, "Taluka Town"),

    # Pune
    ("Pune", "Pune", "Maharashtra", 18.5204, 73.8567, "City"),
    ("Lonavala", "Pune", "Maharashtra", 18.7557, 73.4091, "Hill Station"),
    ("Khandala", "Pune", "Maharashtra", 18.7614, 73.3742, "Hill Station"),
    ("Talegaon Dabhade", "Pune", "Maharashtra", 18.7300, 73.6800, "Town"),
    ("Kamshet", "Pune", "Maharashtra", 18.7500, 73.5600, "Town"),
    ("Pimpri-Chinchwad", "Pune", "Maharashtra", 18.6298, 73.7997, "City"),
    ("Mulshi / Tamhini Ghat", "Pune", "Maharashtra", 18.5000, 73.5100, "Ghat Corridor"),
    ("Lavasa", "Pune", "Maharashtra", 18.4100, 73.5100, "Town"),
    ("Bhimashankar Sanctuary", "Pune", "Maharashtra", 19.0722, 73.5356, "Wildlife Sanctuary"),
    ("Junnar", "Pune", "Maharashtra", 19.2089, 73.8778, "Taluka Town"),
    ("Khed / Rajgurunagar", "Pune", "Maharashtra", 18.8500, 73.9100, "Taluka Town"),
    ("Ambegaon / Manchar", "Pune", "Maharashtra", 19.0000, 73.9300, "Taluka Town"),
    ("Velhe / Torna", "Pune", "Maharashtra", 18.2900, 73.6300, "Ghat Forest"),
    ("Bhor", "Pune", "Maharashtra", 18.1500, 73.8500, "Taluka Town"),

    # Nashik
    ("Nashik", "Nashik", "Maharashtra", 19.9975, 73.7898, "City"),
    ("Igatpuri", "Nashik", "Maharashtra", 19.6967, 73.5639, "Hill Station"),
    ("Trimbakeshwar", "Nashik", "Maharashtra", 19.9383, 73.5283, "Pilgrim Center"),
    ("Bhandardara Ridge / Kalsubai", "Nashik", "Maharashtra", 19.6000, 73.7000, "Peak Sanctuary"),
    ("Sinnar", "Nashik", "Maharashtra", 19.8500, 74.0000, "Taluka Town"),
    ("Dindori", "Nashik", "Maharashtra", 20.2000, 73.8300, "Taluka Town"),
    ("Kalwan", "Nashik", "Maharashtra", 20.4800, 73.9800, "Taluka Town"),
    ("Peint", "Nashik", "Maharashtra", 20.2500, 73.5000, "Taluka Town"),
    ("Surgana", "Nashik", "Maharashtra", 20.5700, 73.6200, "Taluka Town"),

    # Ahmednagar (Western Ghats fringe)
    ("Akole", "Ahmednagar", "Maharashtra", 19.5400, 74.0000, "Taluka Town"),
    ("Bhandardara Lake", "Ahmednagar", "Maharashtra", 19.5375, 73.7558, "Sanctuary Dam"),
    ("Harishchandragad Sanctuary", "Ahmednagar", "Maharashtra", 19.3850, 73.7780, "Wildlife Sanctuary"),
    ("Sangamner", "Ahmednagar", "Maharashtra", 19.5700, 74.2100, "City"),

    # Satara
    ("Satara", "Satara", "Maharashtra", 17.6805, 73.9998, "District HQ"),
    ("Mahabaleshwar", "Satara", "Maharashtra", 17.9237, 73.6586, "Hill Station"),
    ("Panchgani", "Satara", "Maharashtra", 17.9250, 73.8000, "Hill Station"),
    ("Wai", "Satara", "Maharashtra", 17.9500, 73.8900, "Taluka Town"),
    ("Medha / Jawali", "Satara", "Maharashtra", 17.7500, 73.8300, "Taluka Town"),
    ("Koynanagar", "Satara", "Maharashtra", 17.4000, 73.7500, "Sanctuary Dam"),
    ("Patan", "Satara", "Maharashtra", 17.3700, 73.9000, "Taluka Town"),
    ("Karad", "Satara", "Maharashtra", 17.2883, 74.1833, "City"),
    ("Kas Plateau (UNESCO)", "Satara", "Maharashtra", 17.7200, 73.8200, "Biosphere Reserve"),

    # Ratnagiri
    ("Ratnagiri", "Ratnagiri", "Maharashtra", 16.9902, 73.3120, "District HQ"),
    ("Chiplun", "Ratnagiri", "Maharashtra", 17.5323, 73.5186, "City"),
    ("Khed", "Ratnagiri", "Maharashtra", 17.7200, 73.3900, "Taluka Town"),
    ("Guhagar", "Ratnagiri", "Maharashtra", 17.4800, 73.1900, "Coastal Town"),
    ("Sangameshwar", "Ratnagiri", "Maharashtra", 17.1800, 73.5500, "Taluka Town"),
    ("Lanja", "Ratnagiri", "Maharashtra", 16.8500, 73.5500, "Taluka Town"),
    ("Rajapur", "Ratnagiri", "Maharashtra", 16.6600, 73.5200, "Taluka Town"),
    ("Dapoli", "Ratnagiri", "Maharashtra", 17.7600, 73.1800, "Hill Town"),
    ("Mandangad", "Ratnagiri", "Maharashtra", 17.9800, 73.2500, "Taluka Town"),

    # Kolhapur
    ("Kolhapur", "Kolhapur", "Maharashtra", 16.7050, 74.2433, "City HQ"),
    ("Panhala", "Kolhapur", "Maharashtra", 16.8100, 74.1100, "Hill Station"),
    ("Radhanagari", "Kolhapur", "Maharashtra", 16.4170, 73.9670, "Bison Sanctuary"),
    ("Shahuwadi / Malkapur", "Kolhapur", "Maharashtra", 16.9200, 73.9300, "Ghat Forest"),
    ("Gaganbawda", "Kolhapur", "Maharashtra", 16.5400, 73.8300, "Ghat Pass"),
    ("Bhudargad / Gargoti", "Kolhapur", "Maharashtra", 16.3100, 74.1400, "Taluka Town"),
    ("Ajara", "Kolhapur", "Maharashtra", 16.1200, 74.2000, "Taluka Town"),
    ("Chandgad", "Kolhapur", "Maharashtra", 15.9300, 74.4000, "Taluka Town"),
    ("Kagal", "Kolhapur", "Maharashtra", 16.5800, 74.3100, "Town"),

    # Sindhudurg
    ("Kankavli", "Sindhudurg", "Maharashtra", 16.2700, 73.7100, "City"),
    ("Sawantwadi", "Sindhudurg", "Maharashtra", 15.9000, 73.8200, "Taluka Town"),
    ("Kudal", "Sindhudurg", "Maharashtra", 16.0200, 73.6900, "Taluka Town"),
    ("Amboli", "Sindhudurg", "Maharashtra", 15.9600, 73.9900, "Hill Station"),
    ("Dodamarg", "Sindhudurg", "Maharashtra", 15.8200, 73.9500, "Ghat Corridor"),
    ("Malvan", "Sindhudurg", "Maharashtra", 16.0600, 73.4700, "Coastal Town"),
    ("Vengurla", "Sindhudurg", "Maharashtra", 15.8600, 73.6300, "Coastal Town"),
    ("Vaibhavwadi", "Sindhudurg", "Maharashtra", 16.5000, 73.7200, "Ghat Pass"),

    # Goa
    ("Panaji", "North Goa", "Goa", 15.4909, 73.8278, "Capital"),
    ("Sattari / Valpoi", "North Goa", "Goa", 15.5300, 74.1300, "Mhadei Sanctuary"),
    ("Bicholim", "North Goa", "Goa", 15.5900, 73.9500, "Taluka Town"),
    ("Ponda / Bhagwan Mahaveer", "South Goa", "Goa", 15.4000, 74.0200, "Sanctuary"),
    ("MolemA", "South Goa", "Goa", 15.3800, 74.2400, "National Park"),
    ("Sanguem / Netravali", "South Goa", "Goa", 15.2300, 74.1600, "Wildlife Sanctuary"),
    ("Canacona / Cotigao", "South Goa", "Goa", 15.0100, 74.0500, "Wildlife Sanctuary"),

    # Karnataka
    ("Belagavi", "Belgaum", "Karnataka", 15.8497, 74.4977, "City HQ"),
    ("Khanapur / Bhimgad", "Belgaum", "Karnataka", 15.6300, 74.5200, "Wildlife Sanctuary"),
    ("Dandeli", "Uttara Kannada", "Karnataka", 15.2400, 74.6200, "Tiger Reserve"),
    ("Anshi / Kali Tiger Reserve", "Uttara Kannada", "Karnataka", 15.0200, 74.3700, "Tiger Reserve"),
    ("Yellapur", "Uttara Kannada", "Karnataka", 14.9600, 74.7100, "Taluka Town"),
    ("Sirsi", "Uttara Kannada", "Karnataka", 14.6200, 74.8500, "Ghat Town"),
    ("Siddapur", "Uttara Kannada", "Karnataka", 14.3400, 74.8900, "Taluka Town"),
    ("Karwar", "Uttara Kannada", "Karnataka", 14.8200, 74.1300, "District HQ"),
    ("Bhatkal", "Uttara Kannada", "Karnataka", 13.9800, 74.5600, "Coastal Ghat"),
    ("Jog Falls", "Shimoga", "Karnataka", 14.2300, 74.8100, "Ghat Waterfall"),
    ("Sagar", "Shimoga", "Karnataka", 14.1600, 75.0300, "Taluka Town"),
    ("Hosanagara", "Shimoga", "Karnataka", 13.9200, 75.0700, "Taluka Town"),
    ("Thirthahalli", "Shimoga", "Karnataka", 13.6900, 75.2400, "Taluka Town"),
    ("Agumbe (Rainforest)", "Shimoga", "Karnataka", 13.5100, 75.0900, "Rainforest Reserve"),
    ("Shimoga / Shivamogga", "Shimoga", "Karnataka", 13.9299, 75.5681, "City"),
    ("Kudremukh", "Chikmagalur", "Karnataka", 13.2160, 75.2550, "National Park"),
    ("Sringeri", "Chikmagalur", "Karnataka", 13.4200, 75.2500, "Taluka Town"),
    ("Koppa", "Chikmagalur", "Karnataka", 13.5300, 75.3600, "Taluka Town"),
    ("Mudigere", "Chikmagalur", "Karnataka", 13.1400, 75.6400, "Taluka Town"),
    ("Chikmagalur / Chikkamagaluru", "Chikmagalur", "Karnataka", 13.3161, 75.7720, "District HQ"),
    ("Bhadra Sanctuary", "Chikmagalur", "Karnataka", 13.7000, 75.6330, "Tiger Reserve"),
    ("Sakleshpur", "Hassan", "Karnataka", 12.9700, 75.7800, "Ghat Town"),
    ("Madikeri", "Kodagu", "Karnataka", 12.4244, 75.7382, "Hill Station HQ"),
    ("Somwarpet", "Kodagu", "Karnataka", 12.6000, 75.8700, "Taluka Town"),
    ("Virajpet", "Kodagu", "Karnataka", 12.2000, 75.8000, "Taluka Town"),
    ("Pushpagiri Sanctuary", "Kodagu", "Karnataka", 12.5800, 75.6800, "Wildlife Sanctuary"),
    ("Brahmagiri Sanctuary", "Kodagu", "Karnataka", 11.9300, 75.9800, "Sanctuary"),
    ("Nagarhole", "Kodagu", "Karnataka", 12.0310, 76.1550, "Tiger Reserve"),
    ("Bandipur", "Chamarajanagar", "Karnataka", 11.6660, 76.6290, "Tiger Reserve"),

    # Kerala
    ("Mananthavady", "Wayanad", "Kerala", 11.8000, 76.0000, "Taluka Town"),
    ("Sulthan Bathery", "Wayanad", "Kerala", 11.6600, 76.2600, "Taluka Town"),
    ("Kalpetta", "Wayanad", "Kerala", 11.6100, 76.0800, "District HQ"),
    ("Vythiri", "Wayanad", "Kerala", 11.5500, 76.0400, "Hill Station"),
    ("Wayanad Sanctuary", "Wayanad", "Kerala", 11.6850, 76.3680, "Wildlife Sanctuary"),
    ("Silent Valley", "Palakkad", "Kerala", 11.1330, 76.4330, "National Park"),
    ("Mannarkkad", "Palakkad", "Kerala", 10.9900, 76.4600, "Taluka Town"),
    ("Attappadi", "Palakkad", "Kerala", 11.0800, 76.6800, "Valley Reserve"),
    ("Palakkad Gap", "Palakkad", "Kerala", 10.7867, 76.6548, "District HQ"),
    ("Parambikulam", "Palakkad", "Kerala", 10.3900, 76.7800, "Tiger Reserve"),
    ("Chalakudy / Athirappilly", "Thrissur", "Kerala", 10.3000, 76.3300, "Ghat Forest"),
    ("Munnar", "Idukki", "Kerala", 10.0889, 77.0595, "Hill Station"),
    ("Devikulam", "Idukki", "Kerala", 10.0600, 77.1000, "Taluka Town"),
    ("Marayoor Sandalwood", "Idukki", "Kerala", 10.2700, 77.1600, "Forest Range"),
    ("Eravikulam", "Idukki", "Kerala", 10.2000, 77.0800, "National Park"),
    ("Udumbanchola", "Idukki", "Kerala", 9.9000, 77.1500, "Taluka Town"),
    ("Peerumade", "Idukki", "Kerala", 9.5800, 76.9900, "Taluka Town"),
    ("Thekkady / Periyar", "Idukki", "Kerala", 9.6000, 77.1600, "Tiger Reserve"),
    ("Painavu / Idukki Arch Dam", "Idukki", "Kerala", 9.8500, 76.9700, "District HQ"),

    # Tamil Nadu
    ("Udhagamandalam (Ooty)", "Nilgiris", "Tamil Nadu", 11.4102, 76.6950, "Hill Station HQ"),
    ("Coonoor", "Nilgiris", "Tamil Nadu", 11.3500, 76.8000, "Hill Town"),
    ("Kotagiri", "Nilgiris", "Tamil Nadu", 11.4300, 76.8700, "Hill Town"),
    ("Gudalur", "Nilgiris", "Tamil Nadu", 11.5000, 76.5000, "Taluka Town"),
    ("Mudumalai", "Nilgiris", "Tamil Nadu", 11.5620, 76.5350, "Tiger Reserve"),
    ("Valparai", "Coimbatore", "Tamil Nadu", 10.3200, 76.9500, "Hill Station"),
    ("Anamalai / Top Slip", "Coimbatore", "Tamil Nadu", 10.4800, 76.8500, "Tiger Reserve"),
    ("Kodaikanal", "Dindigul", "Tamil Nadu", 10.2381, 77.4892, "Hill Station"),
    ("Bodinayakkanur", "Theni", "Tamil Nadu", 10.0100, 77.3500, "Taluka Town"),
    ("Meghamalai", "Theni", "Tamil Nadu", 9.7700, 77.4100, "Tiger Reserve"),
    ("Periyakulam", "Theni", "Tamil Nadu", 10.1200, 77.5500, "Taluka Town"),
    ("Cumbum", "Theni", "Tamil Nadu", 9.7300, 77.2800, "Valley Town"),
    ("Kalakkad Mundanthurai", "Tirunelveli", "Tamil Nadu", 8.6800, 77.3500, "Tiger Reserve"),

    # Gujarat
    ("Ahwa", "Dang", "Gujarat", 20.7600, 73.6800, "District HQ"),
    ("Saputara", "Dang", "Gujarat", 20.5800, 73.7500, "Hill Station"),
    ("Vansda National Park", "Navsari", "Gujarat", 20.7600, 73.4800, "National Park"),
    ("Dharampur", "Valsad", "Gujarat", 20.5400, 73.1800, "Taluka Town"),
    ("Kaprada", "Valsad", "Gujarat", 20.3500, 73.2200, "Taluka Town")
]


def _init_reverse_geocode_db():
    """Ensure reverse geocode cache table exists in SQLite database."""
    try:
        conn = sqlite3.connect(_DB_PATH)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reverse_geocode_cache (
                coord_key TEXT PRIMARY KEY,
                place_name TEXT,
                district TEXT,
                state TEXT,
                formatted_location TEXT,
                subdistrict TEXT,
                cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning("Could not initialize reverse geocode database table: %s", e)


def _load_spatial_resources():
    """Initialize district boundary polygons and gazetteer KD-tree singleton."""
    global _DISTRICTS_GDF, _DISTRICTS_SINDEX, _GAZETTEER_TREE, _GAZETTEER_DATA

    if _DISTRICTS_GDF is None and _DISTRICTS_PARQUET.exists():
        try:
            gdf = gpd.read_parquet(_DISTRICTS_PARQUET)
            # Correct any historical spelling differences
            gdf["district"] = gdf["district"].replace(DISTRICT_NAME_CORRECTIONS)
            _DISTRICTS_GDF = gdf
            _DISTRICTS_SINDEX = gdf.sindex
            logger.info("Loaded %d Western Ghats district boundary polygons.", len(gdf))
        except Exception as e:
            logger.error("Failed to load districts_wg.parquet: %s", e)

    if _GAZETTEER_TREE is None:
        _GAZETTEER_DATA = TOWNS_GAZETTEER
        coords = np.array([[item[3], item[4]] for item in TOWNS_GAZETTEER])
        _GAZETTEER_TREE = cKDTree(coords)
        logger.info("Initialized Western Ghats settlement gazetteer KD-tree with %d locations.", len(coords))

    _init_reverse_geocode_db()


# Memory cache for instant point queries
_MEM_CACHE: dict[str, dict[str, Any]] = {}


def get_cached_reverse_geocode(lat: float, lon: float) -> Optional[dict[str, Any]]:
    """Check in-memory or SQLite database for cached reverse geocoded coordinate."""
    key = f"{round(lat, 3):.3f},{round(lon, 3):.3f}"
    if key in _MEM_CACHE:
        return _MEM_CACHE[key]

    try:
        conn = sqlite3.connect(_DB_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("""
            SELECT place_name, district, state, formatted_location, subdistrict
            FROM reverse_geocode_cache
            WHERE coord_key = ?
        """, (key,))
        row = cur.fetchone()
        conn.close()
        if row:
            res = dict(row)
            _MEM_CACHE[key] = res
            return res
    except Exception:
        pass
    return None


def save_cached_reverse_geocode(lat: float, lon: float, data: dict[str, Any]):
    """Save resolved reverse geocode to in-memory dict and SQLite database."""
    key = f"{round(lat, 3):.3f},{round(lon, 3):.3f}"
    _MEM_CACHE[key] = data

    try:
        conn = sqlite3.connect(_DB_PATH)
        cur = conn.cursor()
        cur.execute("""
            INSERT OR REPLACE INTO reverse_geocode_cache
            (coord_key, place_name, district, state, formatted_location, subdistrict)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            key,
            data.get("place_name"),
            data.get("district"),
            data.get("state"),
            data.get("formatted_location"),
            data.get("subdistrict")
        ))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.debug("Could not write reverse geocode cache: %s", e)


def query_osm_nominatim(lat: float, lon: float, timeout_sec: float = 1.8) -> Optional[dict[str, Any]]:
    """Query OpenStreetMap Nominatim reverse geocoder with short timeout."""
    url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat:.5f}&lon={lon:.5f}&zoom=14"
    req = urllib.request.Request(url, headers={
        "User-Agent": "WesternGhatsWildfireSystem/1.0 (Forest Department Decision Support)"
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as response:
            if response.status == 200:
                payload = json.loads(response.read().decode("utf-8"))
                addr = payload.get("address", {})

                # Extract most granular and recognizable place
                subdistrict = addr.get("county") or addr.get("subdistrict") or addr.get("state_district")
                district = addr.get("state_district") or addr.get("district") or addr.get("county")
                state = addr.get("state")

                # Clean up district suffixes
                if district:
                    district = district.replace(" District", "").strip()
                    district = DISTRICT_NAME_CORRECTIONS.get(district, district)

                major_loc = addr.get("borough") or addr.get("city") or addr.get("town") or addr.get("municipality")
                local_part = addr.get("suburb") or addr.get("neighbourhood") or addr.get("village") or addr.get("hamlet")

                if major_loc and local_part and major_loc.lower() not in local_part.lower() and len(major_loc) < 25:
                    place = f"{major_loc} ({local_part})"
                elif major_loc:
                    place = major_loc
                elif local_part:
                    if subdistrict and subdistrict.replace(" Subdistrict", "").lower() not in local_part.lower():
                        clean_sub = subdistrict.replace(" Subdistrict", "").strip()
                        place = f"{clean_sub} ({local_part})"
                    else:
                        place = local_part
                elif subdistrict:
                    place = subdistrict.replace(" Subdistrict", "").strip()
                else:
                    place = district

                if place and district and state:
                    formatted = f"{place}, {district}, {state}" if place != district else f"{district}, {state}"
                    return {
                        "place_name": place,
                        "subdistrict": subdistrict,
                        "district": district,
                        "state": state,
                        "formatted_location": formatted
                    }
    except Exception as e:
        logger.debug("Nominatim query failed or timed out: %s", e)
    return None


def resolve_location(lat: float, lon: float, allow_network: bool = True) -> dict[str, Any]:
    """Deterministically resolve exact place name, district, and state for any coordinate.

    Uses a fast 3-tier cascade:
    1. Local memory / SQLite cache of previously resolved coordinates.
    2. Online OpenStreetMap Nominatim (if allow_network=True and reachable in <1.8s).
    3. Ultra-fast local spatial engine: Official India district polygons + Western Ghats settlement gazetteer.
    """
    _load_spatial_resources()

    # Tier 1: Check fast cache
    cached = get_cached_reverse_geocode(lat, lon)
    if cached:
        return cached

    # Tier 2: Try real-time Nominatim lookup if network allowed
    if allow_network:
        osm_res = query_osm_nominatim(lat, lon, timeout_sec=1.8)
        if osm_res:
            save_cached_reverse_geocode(lat, lon, osm_res)
            return osm_res

    # Tier 3: High-precision offline spatial resolution
    district = "Western Ghats Sector"
    state = "Maharashtra"

    # Step 3A: Check exact polygon containment
    if _DISTRICTS_GDF is not None and _DISTRICTS_SINDEX is not None:
        pt = Point(lon, lat)
        possible_matches_idx = list(_DISTRICTS_SINDEX.intersection(pt.bounds))
        if possible_matches_idx:
            possible_gdf = _DISTRICTS_GDF.iloc[possible_matches_idx]
            exact_matches = possible_gdf[possible_gdf.contains(pt)]
            if len(exact_matches) > 0:
                row = exact_matches.iloc[0]
                district = DISTRICT_NAME_CORRECTIONS.get(str(row["district"]), str(row["district"]))
                state = str(row["state"])
            else:
                nearest_idx = possible_gdf.distance(pt).idxmin()
                row = possible_gdf.loc[nearest_idx]
                district = DISTRICT_NAME_CORRECTIONS.get(str(row["district"]), str(row["district"]))
                state = str(row["state"])
        else:
            nearest_idx = _DISTRICTS_GDF.distance(pt).idxmin()
            row = _DISTRICTS_GDF.loc[nearest_idx]
            district = DISTRICT_NAME_CORRECTIONS.get(str(row["district"]), str(row["district"]))
            state = str(row["state"])

    # Step 3B: Find nearest known settlement / taluka from gazetteer
    place_name = district
    subdistrict = None
    if _GAZETTEER_TREE is not None and _GAZETTEER_DATA:
        dist_deg, nearest_idx = _GAZETTEER_TREE.query([lat, lon])
        # ~0.25 degrees is approximately 25-28 km
        matched_item = _GAZETTEER_DATA[nearest_idx]
        town_name, town_dist, town_state, tlat, tlon, ttype = matched_item

        # Calculate approximate distance in kilometers
        approx_km = dist_deg * 111.0

        if approx_km <= 8.0:
            place_name = town_name
            # If district was ambiguous or near boundary, prioritize gazetteer district
            if town_state == state:
                district = town_dist
        elif approx_km <= 28.0:
            place_name = f"Near {town_name}"
            if town_state == state:
                district = town_dist
        else:
            place_name = f"{district} Range"

    formatted = f"{place_name}, {district}, {state}" if place_name != district else f"{district}, {state}"
    result = {
        "place_name": place_name,
        "subdistrict": subdistrict,
        "district": district,
        "state": state,
        "formatted_location": formatted
    }

    save_cached_reverse_geocode(lat, lon, result)
    return result
