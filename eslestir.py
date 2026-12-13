"""Yerel özellik eşleştirme: SuperPoint+LightGlue (öğrenen) ve ORB (klasik taban çizgisi).

`eslestir(dron, harita)` -> (H, inlier_sayisi). H dron pikselini harita penceresine götürür.
"""
from __future__ import annotations

import cv2
import numpy as np
import torch

CIHAZ = "cuda" if torch.cuda.is_available() else "cpu"
_sp = _lg = None


def _tensor(img: np.ndarray):
    return torch.from_numpy(img).permute(2, 0, 1).float().div(255).to(CIHAZ)


def _homografi(k0, k1, esik=8.0):
    if len(k0) < 8:
        return None, 0
    H, maske = cv2.findHomography(k0, k1, cv2.USAC_MAGSAC, esik, maxIters=5000, confidence=0.999)
    if H is None:
        return None, 0
    return H, int(maske.sum())


@torch.inference_mode()
def eslestir_lg(dron: np.ndarray, harita: np.ndarray, maks_nokta=2048):
    global _sp, _lg
    from lightglue import LightGlue, SuperPoint
    from lightglue.utils import rbd
    if _sp is None:
        _sp = SuperPoint(max_num_keypoints=maks_nokta).eval().to(CIHAZ)
        _lg = LightGlue(features="superpoint").eval().to(CIHAZ)
    f0, f1 = _sp.extract(_tensor(dron)), _sp.extract(_tensor(harita))
    m = rbd(_lg({"image0": f0, "image1": f1}))["matches"]
    k0 = rbd(f0)["keypoints"][m[:, 0]].cpu().numpy()
    k1 = rbd(f1)["keypoints"][m[:, 1]].cpu().numpy()
    return _homografi(k0, k1)


_orb = cv2.ORB_create(4000)
_bf = cv2.BFMatcher(cv2.NORM_HAMMING)


def eslestir_orb(dron: np.ndarray, harita: np.ndarray):
    g0, g1 = (cv2.cvtColor(x, cv2.COLOR_RGB2GRAY) for x in (dron, harita))
    a, da = _orb.detectAndCompute(g0, None)
    b, db = _orb.detectAndCompute(g1, None)
    if da is None or db is None:
        return None, 0
    iyi = [m for m, n in (p for p in _bf.knnMatch(da, db, k=2) if len(p) == 2) if m.distance < 0.8 * n.distance]
    k0 = np.float32([a[m.queryIdx].pt for m in iyi])
    k1 = np.float32([b[m.trainIdx].pt for m in iyi])
    return _homografi(k0, k1)


def eslestir(dron, harita, yontem="lg"):
    return (eslestir_lg if yontem == "lg" else eslestir_orb)(dron, harita)


def eslestir_donel(dron, harita, yontem="lg", adim=45):
    """Pusula kullanmadan yön bulma: dron görüntüsü `adim` derecelik açılarla döndürülür,
    en çok inlier veren açı seçilir. Dönen H yine orijinal dron pikselini haritaya götürür.
    -> (H, inlier, aci)"""
    h, w = dron.shape[:2]
    en = (None, 0, None)
    for aci in range(0, 360, adim):
        R = np.vstack([cv2.getRotationMatrix2D((w / 2, h / 2), aci, 1.0), [0, 0, 1]])
        D = cv2.warpAffine(dron, R[:2], (w, h)) if aci else dron
        H, inl = eslestir(D, harita, yontem)
        if H is not None and inl > en[1]:
            en = (H @ R, inl, aci)
    return en


def merkez_izdusum(H, w, h):
    """Dron görüntü merkezinin haritadaki pikseli (x, y)."""
    p = H @ np.array([w / 2, h / 2, 1.0])
    return p[:2] / p[2]
