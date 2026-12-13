"""Tanılama: dron görüntüsünün harita ölçeğine göre boyutunu ve koordinat kuralını bulur.

Pencere GPS etrafında alınır (kahin/oracle), dron görüntüsü farklı boyutlara küçültülüp eşleştirilir.
Hangi boyutta en çok inlier çıkıyorsa dron karesinin haritadaki kapsamı odur. Bu yalnızca tanılamadır;
asıl değerlendirme (`degerlendir.py`) GPS'i kullanmaz.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from eslestir import eslestir_donel, merkez_izdusum
from veri import mesafe_m, ucus_yukle

ap = argparse.ArgumentParser()
ap.add_argument("--ucus", default="07")
ap.add_argument("--pencere", type=int, default=1080)
ap.add_argument("--boylar", type=int, nargs="+", default=[200, 300, 400, 550, 750, 1000])
ap.add_argument("--n", type=int, default=15, help="ilk n dron karesi (eşit aralıkla seçilir)")
ap.add_argument("--on_isleme", choices=["yok", "gri", "gri_ters"], default="yok",
                help="termal kareler için: gri tonlama (ve ters çevirme), harita da griye çevrilir")
ap.add_argument("--ad", default=None, help="çıktı adı (varsayılan ucusXX)")
a = ap.parse_args()


def on_isle(x, ters=False):
    if a.on_isleme == "yok":
        return x
    g = cv2.cvtColor(x, cv2.COLOR_RGB2GRAY)
    g = cv2.createCLAHE(2.0, (8, 8)).apply(255 - g if ters else g)
    return np.dstack([g] * 3)

u = ucus_yukle(a.ucus)
M = u.mozaik_kur()
idx = np.linspace(0, len(u.dron) - 1, min(a.n, len(u.dron))).astype(int)
sonuc = {}
for boy in a.boylar:
    kayit = []
    for i in idx:
        r = u.dron.iloc[i]
        sr, sc = u.geo2piksel(r.lat, r.lon)
        y0 = int(np.clip(sr - a.pencere / 2, 0, max(0, M.shape[0] - a.pencere)))
        x0 = int(np.clip(sc - a.pencere / 2, 0, max(0, M.shape[1] - a.pencere)))
        P = M[y0:y0 + a.pencere, x0:x0 + a.pencere]
        D = np.asarray(Image.open(r.yol).convert("RGB").resize((boy, boy), Image.BILINEAR))
        H, inl, _ = eslestir_donel(on_isle(D, a.on_isleme == "gri_ters"), on_isle(P))
        hata = kuzey = dogu = None
        if H is not None and inl >= 15:
            x, y = merkez_izdusum(H, boy, boy)
            la, lo = u.piksel2geo(y0 + y, x0 + x)
            hata = float(mesafe_m(r.lat, r.lon, la, lo))
            kuzey = float((la - r.lat) * 111320)
            dogu = float((lo - r.lon) * 111320 * np.cos(np.radians(r.lat)))
        kayit.append({"kare": r.filename, "inlier": inl, "hata_m": hata, "kuzey_m": kuzey, "dogu_m": dogu})
    inl = [k["inlier"] for k in kayit]
    hat = [k["hata_m"] for k in kayit if k["hata_m"] is not None]
    sonuc[boy] = {"medyan_inlier": float(np.median(inl)), "basari": len(hat) / len(kayit),
                  "medyan_hata_m": float(np.median(hat)) if hat else None, "kareler": kayit}
    print(boy, sonuc[boy]["medyan_inlier"], sonuc[boy]["basari"], sonuc[boy]["medyan_hata_m"], flush=True)

out = Path("results/olcek_tani") / f"{a.ad or 'ucus' + a.ucus}.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"ucus": a.ucus, "pencere": a.pencere, "m_per_px": u.m_per_px(), "sonuc": sonuc},
                          indent=1, ensure_ascii=False))
