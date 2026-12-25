# Konum seçimi

**Seçilen yer:** Bağdat Caddesi, Caddebostan - Erenköy arası, Kadıköy / İstanbul

## Kavşaklar

Trafik Bağdat Caddesi'nde tek yönlüdür; kavşaklar akış sırasıyla:

| Kimlik | Kavşak | Önceki kavşağa uzaklık |
|---|---|---|
| `noyan` | Bağdat Cd. - Abdül Kadir Noyan Sk. | - |
| `ethem_efendi` | Bağdat Cd. - Ethem Efendi Cd. | yaklaşık 210 m |
| `iskele` | Bağdat Cd. - Caddebostan İskele Sk. | yaklaşık 175 m |

Mesafeler SUMO ağındaki yol uzunluklarıdır.

## Neden burası?

- Üç ışıklı kavşak art arda ve birbirine yakın. Birinde oluşan kuyruk bir
  öncekini etkileyebilir.
- Ana yol 3 şeritli; her kavşağa ayrıca bir yan yol giriyor. Hem ana yolda ani
  artış hem de yan yoldan yoğun katılım senaryosu kurulabilir.
- OSM'deki kavşaklar SUMO'ya elle düzeltme gerektirmeden çevrildi.

## Karşılaştırılan diğer yerler

| Yer | Sonuç |
|---|---|
| Operatör Cemil Topuzlu Cd., Kadıköy | Uygun, ancak yan yolları daha küçük. Yedek seçenek. |
| Gazi Mustafa Kemal Blv. - Necip Fazıl Cd., İzmit | Kavşaklar SUMO'da 6-8 metrelik parçalara bölündü, çok elle düzeltme ister. |

## Varsayımlar

- Işık süreleri sahadan ölçülmedi. Yeşil süreleri sentetik talebe göre hesaplandı
  ve `config/signal_plans.yaml` dosyasında tanımlandı; sarı süreleri SUMO'nun
  ürettiği gibi bırakıldı.
- Trafik miktarı sentetiktir, sayım verisi kullanılmadı.
- Haritada hız sınırı yazmayan yollarda ana yollar 50, sokaklar 30 km/s alındı.

## Kaynak

Harita verisi © OpenStreetMap katkıcıları, ODbL lisansı
(https://www.openstreetmap.org/copyright). Overpass API ile 17.12.2026'da indirildi.
