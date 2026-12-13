# GPS'siz Görsel Konum Kestirimi: Drone Görüntüsünü Uydu Haritasıyla Eşleştirme

GPS karıştırıldığında (jamming) ya da kesildiğinde bir İHA'nın konumunu **yalnızca kamera görüntüsünden** bulmak:
drone karesi, önceden elde bulunan ve koordinatları bilinen uydu görüntüsüyle eşleştirilir, karenin merkezi
haritaya izdüşürülür ve enlem/boylam hesaplanır. Kestirim sırasında drone'un GPS'i **kullanılmaz**; yalnızca hatayı
ölçmek için kullanılır.

> **Kısa sonuç (ölçülen):** Görüntü ve uydu haritası aynı tür (RGB) ve benzer mevsimdeyse yöntem çalışıyor:
> uçuş 07'de kalibrasyon sonrası medyan konum hatası **3,3 m** (önceki konum bilgisi olmadan, küresel arama) ve
> **2,5 m** (iz modu, kare başına 0,68 sn). Ama test edilen 5 uçuşun yalnızca biri bu koşulu sağlıyor:
> uçuş 10'da mevsim farkı (yazın yeşil tarla, uydu görüntüsünde kışın çıplak toprak) yüzünden karelerin yalnızca
> %5'inde konum bulunabildi; 18, 19 ve 20 numaralı uçuşlar **termal** kamerayla çekilmiş ve RGB haritayla hiç
> eşleşmedi. Asıl darboğaz eşleştirici değil, **görüntü ile harita arasındaki alan farkı** (mevsim, sensör türü).

## Sonuçlar (ölçülen)

Tüm sayılar `results/<ad>/metrics.json` dosyalarından. Konum, ancak en az 25 RANSAC inlier'ı varsa verilir
("kapsama" = konum verilen karelerin oranı). Hata metre cinsinden; üç türü aşağıda "Koordinat sapması" bölümünde
tanımlandı. RTX 4060 Laptop GPU.

| Uçuş | Kamera / durum | Kare | İrtifa (m) | Harita (px) |
|---|---|---|---|---|
| 07 | RGB, benzer görünüm | 30 | ~689 | 405 × 3375 |
| 10 | RGB, mevsim farkı | 144 | ~773 | 4935 × 6580 |
| 18 | termal | 305 | ~167 | 3445 × 2535 |
| 19 | termal | 352 | ~169 | 3100 × 3900 |
| 20 | termal | 350 | ~169 | 2470 × 4355 |

İrtifa CSV'deki `height` sütununun medyanıdır (deniz seviyesine göre mi, yere göre mi olduğu belirtilmemiş).

### Küresel mod: önceki konum bilgisi yok (`kuresel_lg`, `kuresel_lg_20`)

| Uçuş | Kapsama | Ham medyan | Kalibre: kapsama / medyan / p90 | Tanı (sapmasız) medyan | Recall@1 / @5 | sn/kare |
|---|---|---|---|---|---|---|
| 07 | %90 | 77,2 m | %96 / **3,3 m** / 4,2 m | 1,3 m | 0,47 / **1,00** | 3,2 |
| 10 | %4,9 | 72,1 m | – (ilk 5 karede konum yok) | 8,9 m (7 kare) | 0,18 / 0,43 | 3,9 |
| 18, 19, 20 | %0 | – | – | – | – | 4,3–4,4 |

Recall@K: tanı sapması düzeltilmiş gerçek konumu içeren pencerenin, DINOv2'nin ilk K adayı arasında olma oranı.

### İz modu: yalnızca kalkış noktası bilinir (`iz_lg_v3`)

| Uçuş | Ölçüm alınan kare | Ham medyan | Kalibre medyan / p90 | Tanı medyan | sn/kare |
|---|---|---|---|---|---|
| 07 | 25 / 30 | 77,3 m | **2,5 m / 3,8 m** | 1,5 m | **0,68** |
| 10 | 0 / 144 | 846 m | 755 m / 1095 m | – | 7,3 |

İz modunda ölçüm alınamayan karelerde Kalman tahmini kullanılır, bu yüzden her kare için bir konum vardır.
Uçuş 10'da hiç ölçüm alınamadığı için filtre yalnızca tahminle kaydı; bu satır sistemin **çalışmadığını** gösterir.

### Klasik taban çizgisi: ORB (`kuresel_orb`)

| Uçuş | Kapsama | Ham medyan | Kalibre medyan |
|---|---|---|---|
| 07 | %0 | – | – |
| 10 | %19 | 535 m | 610 m |

ORB uçuş 07'de hiç konum veremedi. Uçuş 10'da karelerin %19'unda yeterli inlier buldu ama bunlar yanlış
eşleşmeler (medyan 535 m). Yani ORB'nin "kapsaması", LightGlue'dan yüksek görünse de güvenilmez: aynı inlier eşiği
ORB'de yanlış pozitifleri ayıklamaya yetmiyor.

### Termal kareler için ek deneme (`results/olcek_tani/ucus19_*.json`)

Pencere GPS etrafında alınıp (kahin) termal kare ve harita gri tonlamaya çevrildi (CLAHE ile kontrast; termal
kare ayrıca ters çevrilerek de denendi), 250/400/600 px boyutlarında eşleştirildi. Medyan inlier 5–6, hiçbir
karede konum verilemedi. Hazır SuperPoint+LightGlue ağırlıkları termal-RGB eşleştirmesi için uygun değil.

### Yorum

- **Eşleştirme doğru bölgeyi bulduğunda hassasiyet yüksek.** Uçuş 07'de sapma çıkarıldıktan sonra hata 1,3–1,5 m,
  yani 0,23–0,30 m/px haritada ~5 piksel. Kalibre hatanın (2,5–3,3 m) bundan büyük olması, sapmanın ilk birkaç
  kareden kestirilmesinin getirdiği ek hatadır.
- **Geri getirme tek başına yetmiyor, ama adayları iyi daraltıyor.** Uçuş 07'de doğru pencere ilk adayda %47,
  ilk 5'te %100. En yakın pencerenin merkezini konum saymak (kaba tahmin) medyan 245 m hata verirken LightGlue ile
  3,3 m'ye iniyor.
- **İz modu 5 kat hızlı ve biraz daha hassas** (07'de 0,68 sn/kare, 2,5 m): arama yalnızca beklenen konum etrafında.
  Ama bir kez kaybolunca toparlanması zor; uçuş 10'da hiç başlayamadı.
- **Sistematik sapma iki RGB uçuşta benzer yönde:** 07'de ~66 m güney / ~41 m doğu, 10'da ~48 m güney / ~47 m
  doğu (harita pikseli × m/px). Karo koordinat kuralı veri setinde tanımlı olmadığı için kaynağı belirlenemedi.
- **Başarısızlıkların hepsi alan farkından:** mevsim (10) ve sensör türü (18–20). Eşleştiriciyi değiştirmek
  (ORB → LightGlue) aynı görünümde büyük fark yaratıyor, ama görünüm farkını kapatmıyor.

### Bilinen hatalı ilk koşular

`results/iz_lg` ve `results/iz_lg_v2` iz modunun hatalı ilk sürümleridir; silinmedi, ama sonuç olarak
kullanılmamalı. İlkinde Kalman filtresinin başlangıç belirsizliği ~20 px idi; ~300 px'lik harita-GPS sapması
yüzünden doğru ölçümler aykırı sayılıp reddedildi. İkincisinde ilk kareler kaybolunca arama penceresi tek parça
büyütüldü ve anahtar noktalar seyreldi. `iz_lg_v3` alt pencerelere bölerek arar.

## Sınırlamalar

- **Çalışan tek RGB uçuşu kısa (30 kare).** Disk ve süre için en küçük 5 arşiv seçildi; bunların üçü termal çıktı.
  Sonuçların genellenmesi için daha çok RGB uçuşu gerekli (ölçülmedi).
- Sapma kalibrasyonu, kalkışta GPS'in çalıştığını varsayar. Kalibrasyon olmadan ham hata ~70–80 m.
- Kamera iç parametreleri ve kamera eğimi yok; homografi düz zemin varsayar. Binalı alanlarda paralaks hata katar.
- Geri getirme, harita küçük olduğu için tüm mozaikte yapıldı. Kilometrelerce harita için pencere sayısı ve süre artar.
- Tek ölçüm koşusu; GPU'da başka iş yokken ölçüldü, süreler küçük oynayabilir. Jetson üzerinde ölçülmedi.

## Veri seti

[UAV-VisLoc](https://zenodo.org/records/19603534) (Zenodo 19603534, v1.0). Lisans: yalnızca akademik araştırma.
Uydu karoları Google Earth Pro kaynaklıdır. Veri depoya **dahil değildir**.

Her uçuş için: drone kareleri (1414×1414 px, kırpılmış), CSV'de kare başına GPS enlem/boylam ve irtifa, ayrıca
uydu karoları (270×270 px, %50 üst üste binen; adı `satelliteXX_<satır>_<sütun>.jpg`) ve her karonun enlem/boylamı.
Kamera iç parametreleri verilmemiştir, bu yüzden tam 6 serbestlik dereceli poz değil, yalnızca 2B konum kestirilir.

Disk ve süre bütçesi nedeniyle 30 uçuştan yalnızca küçük arşivli 5 tanesi kullanıldı: 07, 10, 18, 19, 20
(toplam ~0,9 GB). Bu seçim boyuta göredir, zorluğa göre değil.

## Yöntem

```
drone karesi ──► [1] geri getirme (DINOv2) ──► K aday pencere ──► [2] SuperPoint + LightGlue
                                                                   + yön araması (8 açı)
                                                                   + RANSAC (MAGSAC) homografi
                                                         ──► kare merkezi → harita pikseli → enlem/boylam
```

1. **Mozaik ve coğrafi dönüşüm** (`veri.py`): karolar adlarındaki satır/sütuna göre tek bir haritaya yerleştirilir.
   Piksel → enlem/boylam dönüşümü, karo CSV'sinden en küçük karelerle kestirilen doğrusal bir ilişkidir
   (enlem satıra, boylam sütuna bağlı).
2. **Geri getirme** (`degerlendir.py`, yalnızca `kuresel` modda): harita 1080 px'lik, yarı yarıya örtüşen
   pencerelere bölünür. Her pencere ve drone karesi (4 dik açıyla döndürülmüş) için DINOv2-S tanımlayıcısı
   (CLS + ortalama yama vektörü) hesaplanır; kosinüs benzerliği en yüksek K=5 pencere aday olur.
3. **Yerel eşleştirme** (`eslestir.py`): drone karesi 400 px'e küçültülür, 45°'lik 8 açıyla döndürülür (pusula
   kullanılmaz; drone'un yönü de bu aramayla bulunur). Her açıda SuperPoint anahtar noktaları LightGlue ile
   eşleştirilir, MAGSAC ile homografi kestirilir. En çok inlier veren aday ve açı seçilir. 25'ten az inlier varsa
   o kare için konum **verilmez**.
4. **İz modu** (`--mod iz`): yalnızca kalkış noktası bilinir. Sonraki karelerde pencere, piksel uzayında sabit hızlı
   bir Kalman filtresinin tahmini etrafında açılır; ölçüm χ² kapısını geçemezse aykırı sayılıp atılır, art arda
   kayıpta pencere büyütülür.
5. **Klasik taban çizgisi**: ORB + oran testi (`--yontem orb`).

### Koordinat sapması ve kalibrasyon

Tanılamada (`olcek_tani.py`) eşleşmeler tutarlı olduğu hâlde her uçuşta neredeyse **sabit bir sapma** görüldü
(ör. uçuş 07'de tüm karelerde ~66 m güney, ~40 m doğu, kareler arası değişim ~1 m). Yani hata eşleştirmeden değil,
haritanın coğrafi kaydı ile drone GPS'i arasındaki tutarsızlıktan geliyor (karo koordinat kuralı veri setinde
belgelenmemiş). Bu yüzden üç hata raporlanır:

- **ham**: hiçbir düzeltme yok.
- **kalibre**: gerçekçi senaryo. GPS henüz çalışırken ilk 5 karede harita-GPS sapması ölçülür, kalan karelerde
  (GPS yokmuş gibi) bu sapma çıkarılarak hata hesaplanır.
- **tanı (sapmasız)**: tüm uçuşun medyan sapması çıkarılır. GPS'i kullandığı için gerçek bir yöntem değil; yalnızca
  eşleştirmenin kendi hassasiyetini göstermek içindir.

## Nasıl çalıştırılır

[drone-yolo](https://github.com/biaZaas/drone-yolo) sanal ortamı kullanılır (PyTorch + CUDA). Ek paket: LightGlue.

```powershell
..\drone-yolo\.venv\Scripts\python.exe -m pip install "git+https://github.com/cvg/LightGlue.git"

# Veri (~0,9 GB) data\raw altına
mkdir data\raw; cd data\raw
foreach ($f in "gt.json","07.zip","10.zip","18.zip","19.zip","20.zip") { curl.exe -L -C - -o $f "https://zenodo.org/api/records/19603534/files/$f/content" }
cd ..\..

$env:PYTHONIOENCODING="utf-8"
# Tanılama: ölçek ve sapma (GPS etrafında pencere; yalnızca tanı)
..\drone-yolo\.venv\Scripts\python.exe olcek_tani.py --ucus 07
# Değerlendirme (sonuçlar results\<ad>\metrics.json)
..\drone-yolo\.venv\Scripts\python.exe degerlendir.py --ucuslar 07 10 18 19 20 --mod kuresel --ad kuresel_lg
..\drone-yolo\.venv\Scripts\python.exe degerlendir.py --ucuslar 07 10 18 19 20 --mod iz --ad iz_lg
..\drone-yolo\.venv\Scripts\python.exe degerlendir.py --ucuslar 07 10 18 19 20 --mod kuresel --yontem orb --ad kuresel_orb
```

| Dosya | Görev |
|---|---|
| `veri.py` | Uçuş okuma, mozaik, piksel ↔ enlem/boylam, haversine mesafe |
| `eslestir.py` | SuperPoint+LightGlue ve ORB eşleştirme, yön araması, homografi |
| `degerlendir.py` | `kuresel` / `iz` modlarında kestirim ve metrikler |
| `olcek_tani.py` | Tanılama: GPS etrafında pencerede ölçek ve sapma |
| `docs/tasarim.md` | Tasarım belgesi |

## Kaynaklar

- Xu ve ark., *UAV-VisLoc: A Large-scale Dataset for UAV Visual Localization*, arXiv:2405.11936, 2024.
- DeTone ve ark., *SuperPoint*, CVPRW 2018. Lindenberger ve ark., *LightGlue*, ICCV 2023.
- Oquab ve ark., *DINOv2*, TMLR 2024.
- Barath ve ark., *MAGSAC++*, CVPR 2020.
