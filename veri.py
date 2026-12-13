"""UAV-VisLoc uçuş verisini okur, uydu karolarından mozaik kurar ve piksel <-> enlem/boylam dönüşümü yapar.

Karo adı `satelliteXX_<satır>_<sütun>.jpg`: karonun büyük haritadaki sol-üst pikseli.
CSV'deki enlem/boylam, karonun sol-üst köşesine aittir (bkz. README "Koordinat kuralı").
Harita enlem/boylam derecesinde doğrusal (eşdikdörtgen) kabul edilir; katsayılar CSV'den
en küçük kareler ile kestirilir.
"""
from __future__ import annotations

import os
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

KOK = Path(os.environ.get("VISLOC_ROOT", Path(__file__).parent / "data"))
R_DUNYA = 6371008.8


def mesafe_m(lat1, lon1, lat2, lon2):
    """Haversine ile iki nokta arası metre."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R_DUNYA * np.arcsin(np.sqrt(a))


@dataclass
class Ucus:
    ad: str
    dron: pd.DataFrame          # filename, lat, lon, height, yol
    karolar: pd.DataFrame       # dosya, satir, sutun, lat, lon
    karo_boy: int
    lat_ab: tuple[float, float]  # lat = a + b * satir
    lon_ab: tuple[float, float]  # lon = a + b * sutun
    mozaik: np.ndarray | None = None

    def piksel2geo(self, satir, sutun):
        return (self.lat_ab[0] + self.lat_ab[1] * np.asarray(satir),
                self.lon_ab[0] + self.lon_ab[1] * np.asarray(sutun))

    def geo2piksel(self, lat, lon):
        return ((np.asarray(lat) - self.lat_ab[0]) / self.lat_ab[1],
                (np.asarray(lon) - self.lon_ab[0]) / self.lon_ab[1])

    def m_per_px(self):
        lat0 = self.karolar.lat.mean()
        return (abs(self.lat_ab[1]) * 111320.0,
                abs(self.lon_ab[1]) * 111320.0 * np.cos(np.radians(lat0)))

    def mozaik_kur(self):
        if self.mozaik is not None:
            return self.mozaik
        H = int(self.karolar.satir.max()) + self.karo_boy
        W = int(self.karolar.sutun.max()) + self.karo_boy
        m = np.zeros((H, W, 3), np.uint8)
        d = KOK / "ex" / self.ad / "satellite-tile"
        for r in self.karolar.itertuples():
            m[r.satir:r.satir + self.karo_boy, r.sutun:r.sutun + self.karo_boy] = np.asarray(
                Image.open(d / r.dosya).convert("RGB"))
        self.mozaik = m
        return m


def cikar(ad: str):
    hedef = KOK / "ex" / ad
    if not hedef.exists():
        zipfile.ZipFile(KOK / "raw" / f"{ad}.zip").extractall(KOK / "ex")
    return hedef


def ucus_yukle(ad: str) -> Ucus:
    d = cikar(ad)
    dron = pd.read_csv(d / f"{ad}-UAV-coordinates.csv")
    dron["yol"] = [str(d / "UAV-image" / f) for f in dron.filename]
    k = pd.read_csv(d / f"{ad}-satellite-tile-coordinates.csv")
    rc = k.patchname.str.replace(".jpg", "", regex=False).str.split("_", expand=True).astype(int)
    k = pd.DataFrame({"dosya": f"satellite{ad}_" + k.patchname, "satir": rc[0], "sutun": rc[1],
                      "lat": k.latitude, "lon": k.longitude})
    boy = Image.open(d / "satellite-tile" / k.dosya.iloc[0]).size[0]
    lat_ab = tuple(np.polyfit(k.satir, k.lat, 1)[::-1]) if k.satir.nunique() > 1 else None
    lon_ab = tuple(np.polyfit(k.sutun, k.lon, 1)[::-1])
    if lat_ab is None:  # tek satır: enlem ölçeğini boylamdan (derece eşit) varsay
        lat_ab = (k.lat.iloc[0], -lon_ab[1])
    return Ucus(ad, dron, k, boy, lat_ab, lon_ab)
