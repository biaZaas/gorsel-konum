"""GPS'siz konum kestirimi ve ölçümü. Kestirim sırasında dron GPS'i KULLANILMAZ; yalnızca hata hesabında kullanılır.

Modlar:
  kuresel : önceki konum bilgisi yok. Mozaik pencerelere bölünür, DINOv2 ile en benzer K pencere bulunur
            (geri getirme), her adayda SuperPoint+LightGlue + yön araması yapılır, en çok inlier'lı aday seçilir.
  iz      : yalnızca ilk karenin konumu bilinir (kalkış noktası). Sonraki karelerde arama penceresi sabit hızlı
            Kalman filtresinin tahmini etrafında açılır; ölçüm yoksa pencere büyütülür.

Çıktı: results/<ad>/metrics.json (+ kare bazında kayıtlar).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from eslestir import CIHAZ, eslestir_donel, merkez_izdusum
from veri import mesafe_m, ucus_yukle

ap = argparse.ArgumentParser()
ap.add_argument("--ucuslar", nargs="+", default=["07", "10"])
ap.add_argument("--mod", choices=["kuresel", "iz"], default="kuresel")
ap.add_argument("--yontem", choices=["lg", "orb"], default="lg")
ap.add_argument("--pencere", type=int, default=1080, help="arama penceresi (harita pikseli)")
ap.add_argument("--dron_boy", type=int, default=400, help="dron görüntüsünün yeniden boyutu (px)")
ap.add_argument("--k", type=int, default=5, help="kuresel modda LightGlue'ya giden aday sayısı")
ap.add_argument("--min_inlier", type=int, default=25)
ap.add_argument("--adim", type=int, default=1, help="her n'inci kare")
ap.add_argument("--ad", required=True)
a = ap.parse_args()

_dino = None


@torch.inference_mode()
def dino(imgs):
    """DINOv2-S CLS + ortalama yama tanımlayıcısı, L2 normlu."""
    global _dino
    if _dino is None:
        _dino = torch.hub.load("facebookresearch/dinov2", "dinov2_vits14").eval().to(CIHAZ)
    ort = torch.tensor([0.485, 0.456, 0.406], device=CIHAZ)[:, None, None]
    std = torch.tensor([0.229, 0.224, 0.225], device=CIHAZ)[:, None, None]
    x = torch.stack([torch.from_numpy(np.asarray(Image.fromarray(i).resize((224, 224)))).permute(2, 0, 1)
                     for i in imgs]).float().div(255).to(CIHAZ)
    o = _dino.forward_features((x - ort) / std)
    v = torch.cat([o["x_norm_clstoken"], o["x_norm_patchtokens"].mean(1)], 1)
    return torch.nn.functional.normalize(v, dim=1)


def pencere(M, cy, cx, W):
    y0 = int(np.clip(cy - W / 2, 0, max(0, M.shape[0] - W)))
    x0 = int(np.clip(cx - W / 2, 0, max(0, M.shape[1] - W)))
    return M[y0:y0 + W, x0:x0 + W], y0, x0


def konumla(D, P, y0, x0):
    H, inl, aci = eslestir_donel(D, P, a.yontem)
    if H is None or inl < a.min_inlier:
        return None, inl, aci
    x, y = merkez_izdusum(H, D.shape[1], D.shape[0])
    if not (-P.shape[1] <= x <= 2 * P.shape[1] and -P.shape[0] <= y <= 2 * P.shape[0]):
        return None, inl, aci  # dejenere homografi
    return (y0 + y, x0 + x), inl, aci


class Kalman:
    """Piksel uzayında sabit hızlı model: durum [y, x, vy, vx]."""

    def __init__(self, y, x, q=50.0, r=400.0, p0=400.0 ** 2):
        # p0: başlangıç konum belirsizliği (px^2). Harita-GPS sapması ~300 px olabildiği için geniş tutulur;
        # dar tutulursa ilk doğru ölçümler de kapıda reddedilir ve filtre yalnızca tahminle kayar.
        self.s = np.array([y, x, 0, 0], float)
        self.P = np.diag([p0, p0, 1e4, 1e4])
        self.F = np.eye(4); self.F[0, 2] = self.F[1, 3] = 1
        self.Q = np.eye(4) * q
        self.Hm = np.eye(2, 4)
        self.R = np.eye(2) * r

    def tahmin(self):
        self.s = self.F @ self.s
        self.P = self.F @ self.P @ self.F.T + self.Q
        return self.s[:2]

    def guncelle(self, z, kapi=9.21):
        yv = np.asarray(z) - self.Hm @ self.s
        S = self.Hm @ self.P @ self.Hm.T + self.R
        if yv @ np.linalg.solve(S, yv) > kapi:  # chi2(2) %99 kapısı: aykırı ölçüm
            return False
        Kg = self.P @ self.Hm.T @ np.linalg.inv(S)
        self.s = self.s + Kg @ yv
        self.P = (np.eye(4) - Kg @ self.Hm) @ self.P
        return True


def calistir(ad):
    u = ucus_yukle(ad)
    M = u.mozaik_kur()
    W, adim = a.pencere, a.pencere // 2
    kayit = []
    if a.mod == "kuresel":
        merkezler = [(y + W / 2, x + W / 2) for y in range(0, max(1, M.shape[0] - W + 1), adim)
                     for x in range(0, max(1, M.shape[1] - W + 1), adim)]
        pv = torch.cat([dino([pencere(M, cy, cx, W)[0] for cy, cx in merkezler[i:i + 32]])
                        for i in range(0, len(merkezler), 32)])
    else:
        r0 = u.dron.iloc[0]
        kf = Kalman(*u.geo2piksel(r0.lat, r0.lon))
        kayip = 0
    for i in range(0, len(u.dron), a.adim):
        r = u.dron.iloc[i]
        D = np.asarray(Image.open(r.yol).convert("RGB").resize((a.dron_boy, a.dron_boy)))
        gy, gx = u.geo2piksel(r.lat, r.lon)  # yalnızca değerlendirme için
        t0 = time.perf_counter()
        sonuc, inl, aci, kaba, recall_k = None, 0, None, None, None
        if a.mod == "kuresel":
            dv = dino([np.rot90(D, k).copy() for k in range(4)])
            ben = (dv @ pv.T).max(0).values
            sira = ben.argsort(descending=True)[:a.k].tolist()
            kaba = merkezler[sira[0]]
            recall_k = [merkezler[s] for s in sira]
            for s in sira:
                P, y0, x0 = pencere(M, *merkezler[s], W)
                z, n, ac = konumla(D, P, y0, x0)
                if z is not None and n > inl:
                    sonuc, inl, aci = z, n, ac
        else:
            if i == 0:
                sonuc = kf.s[:2].copy(); inl = -1  # kalkış noktası bilinir
            else:
                cy, cx = kf.tahmin()
                kaba = (cy, cx)
                # Kayıpta arama alanı büyür (en çok 2W), ama eşleştirme hep W boyutlu alt pencerelerde yapılır:
                # tek büyük pencerede anahtar noktalar seyrelir ve doğru bölgeye az nokta düşer.
                Wk = int(min(W * (1 + 0.5 * kayip), 2 * W))
                z, inl, aci = None, 0, None
                for dy in np.arange(-(Wk - W) / 2, (Wk - W) / 2 + 1, W / 2):
                    for dx in np.arange(-(Wk - W) / 2, (Wk - W) / 2 + 1, W / 2):
                        P, y0, x0 = pencere(M, cy + dy, cx + dx, W)
                        zz, n, ac = konumla(D, P, y0, x0)
                        if zz is not None and n > inl:
                            z, inl, aci = zz, n, ac
                if z is not None and kf.guncelle(z):
                    kayip = 0
                else:
                    kayip += 1
                sonuc = tuple(kf.s[:2])
        sure = time.perf_counter() - t0
        k = {"kare": r.filename, "inlier": inl, "aci": aci, "sure_s": sure, "adaylar": recall_k,
             "gps_px": [float(gy), float(gx)], "tahmin_px": None if sonuc is None else [float(v) for v in sonuc],
             "kaba_px": None if kaba is None else [float(v) for v in kaba]}
        for ad_, p in (("hata_m", sonuc), ("kaba_hata_m", kaba)):
            if p is not None:
                la, lo = u.piksel2geo(*p)
                k[ad_] = float(mesafe_m(r.lat, r.lon, la, lo))
                if ad_ == "hata_m":
                    k["kuzey_m"] = float((la - r.lat) * 111320)
                    k["dogu_m"] = float((lo - r.lon) * 111320 * np.cos(np.radians(r.lat)))
        kayit.append(k)
    return u, kayit


N_KAL = 5  # kalibrasyon: GPS henüz varken ilk N_KAL karede harita-GPS sapması ölçülür


def _istat(h, on=""):
    h = np.asarray(h)
    if not len(h):
        return {}
    return {on + "medyan_m": float(np.median(h)), on + "p90_m": float(np.percentile(h, 90)),
            on + "alti_10m": float((h < 10).mean()), on + "alti_25m": float((h < 25).mean())}


def ozet(kayit, u):
    """Ham hata, kalibre hata (sapma ilk N_KAL karedeki konum veren karelerden; ölçüm geri kalan karelerde)
    ve tanılama amaçlı tüm-uçuş sapması düzeltilmiş hata."""
    K = [k for k in kayit if k["inlier"] != -1]
    n = len(K)
    ok = [k for k in K if k["tahmin_px"] is not None and "hata_m" in k]
    o = {"kare": n, "konum_veren": len(ok), "kapsama": len(ok) / max(1, n)}
    o.update(_istat([k["hata_m"] for k in ok], "ham_"))

    def m(k, s):  # sapma s (piksel) çıkarıldıktan sonraki metre hatası
        p = np.array(k["tahmin_px"]) - s
        la, lo = u.piksel2geo(*p)
        r = u.dron[u.dron.filename == k["kare"]].iloc[0]
        return float(mesafe_m(r.lat, r.lon, la, lo))

    if ok:
        d = np.array([np.subtract(k["tahmin_px"], k["gps_px"]) for k in ok])
        s_tum = np.median(d, 0)
        o["tum_ucus_sapma_px"] = s_tum.tolist()
        o.update(_istat([m(k, s_tum) for k in ok], "tani_sapmasiz_"))
        kal = [k for k in K[:N_KAL] if k in ok]
        if kal:
            s_kal = np.median([np.subtract(k["tahmin_px"], k["gps_px"]) for k in kal], 0)
            test = [k for k in K[N_KAL:]]
            tok = [k for k in test if k in ok]
            o["kalibre"] = {"kalibrasyon_kare": len(kal), "test_kare": len(test),
                            "kapsama": len(tok) / max(1, len(test)), **_istat([m(k, s_kal) for k in tok])}
        if a.mod == "kuresel":
            W = a.pencere
            rk = []
            for k in K:
                gy, gx = np.add(k["gps_px"], s_tum)
                rk.append(next((j + 1 for j, c in enumerate(k["adaylar"])
                                if abs(c[0] - gy) <= W / 2 and abs(c[1] - gx) <= W / 2), None))
            o["recall@1"] = float(np.mean([x == 1 for x in rk]))
            o[f"recall@{a.k}"] = float(np.mean([x is not None for x in rk]))
    o["medyan_sure_s"] = float(np.median([k["sure_s"] for k in K]))
    return o


out = Path("results") / a.ad
if out.exists():
    raise SystemExit(f"{out} zaten var; yeni bir --ad verin")
out.mkdir(parents=True)
tum = {}
for ad in a.ucuslar:
    u, kayit = calistir(ad)
    tum[ad] = {"ozet": ozet(kayit, u), "m_per_px": u.m_per_px(), "harita_px": list(u.mozaik.shape[:2]),
               "kareler": kayit}
    print(ad, json.dumps(tum[ad]["ozet"], ensure_ascii=False), flush=True)
(out / "metrics.json").write_text(json.dumps({"ayarlar": vars(a), "ucuslar": tum}, indent=1, ensure_ascii=False))
