# Tasarım: GPS'siz Görsel Konum Kestirimi (gorsel-konum)

## Amaç ve neden
Baykar hedefi: "bilinen yer işaretlerine göre konum hesaplanması". GPS karıştırıldığında İHA'nın konumunu yalnızca
kamera görüntüsünü önceden elde bulunan uydu görüntüsüyle eşleştirerek bulmak. Portföyde drone-yolo (tespit+takip)
yanına üçüncü bir Baykar maddesi eklemek.

## Hedefler
- Bir drone karesi için, koordinatları bilinen uydu karolarından (chip) yararlanarak **enlem/boylam** tahmini.
- İki aşama: (1) **geri getirme** (retrieval): adaya en benzeyen K karoyu bul; (2) **eşleştirme + geometri**:
  SuperPoint+LightGlue ile özellik eşle, RANSAC homografi ile drone görüntü merkezinin karodaki pikselini bul,
  pikseli karonun coğrafi koordinatına çevir.
- Ardışık karelerde (uçuş izi) basit bir Kalman filtresiyle izi yumuşatma ve aykırı tahminleri eleme.
- **Ölçüm (metre)**: medyan / %90 konum hatası, Recall@1/@5 (doğru karo ilk K'da mı), başarısızlık oranı;
  irtifa ve sahne tipine göre ayrı ayrı. Her şey `results/*.json` içinde.

## Hedef dışı
- Uçuşta gerçek zamanlı gömülü (Jetson) çalıştırma; model eğitimi (hazır ağırlıklar kullanılır; ince ayar ölçümlerden
  sonra ancak gerekirse).
- Tam 6-DoF poz (veri setinde kamera iç parametreleri yok); yalnızca 2B konum.

## Başarısızlık sayılacak durum
Sonuçların eğitim/test sızıntısıyla şişirilmesi veya yalnızca iyi sekansların raporlanması.

## Kısıtlar
- Veri: UAV-VisLoc (Zenodo 19603534), akademik kullanım lisansı. Uydu verisi büyük GeoTIFF değil, koordinatlı JPG
  karolar + CSV. Kamera iç parametreleri yok, "çekim açısı" sütunu belirsiz.
- Disk/zaman: yalnızca küçük uçuş arşivleri indirilir (07, 10, 18, 19, 20; toplam ~0,9 GB) + gt.json.
- Donanım: RTX 4060 Laptop 8 GB, 15 GB RAM.

## Yaklaşımlar
1. **Retrieval + yerel eşleştirme (seçilen).** Global tanımlayıcı (DINOv2 CLS / NetVLAD benzeri) ile aday karo,
   LightGlue ile hassas konum. Artısı: hazır ağırlıklarla eğitimsiz çalışır, her aşama ayrı ölçülür.
2. Yalnızca retrieval (karo merkezi = tahmin). Basit ama hata karo boyutuyla sınırlı; taban çizgisi olarak raporlanır.
3. Uçtan uca öğrenen model (UAVLocNet). Eğitim maliyeti yüksek; ileride karşılaştırma için.

## Builder'a kalan
Global tanımlayıcı seçimi (DINOv2-S önerilir), K değeri, RANSAC eşikleri, Kalman gürültü parametreleri.
Klasik taban çizgisi olarak ORB+BFMatcher ile LightGlue karşılaştırılır.
