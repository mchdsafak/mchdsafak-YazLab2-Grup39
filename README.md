# Gerçek Zamanlı Adaptif Trafik Sinyal Kontrolü

YazLab Proje II, Grup 39: Mücahid Şafak, Harun Avcu

İstanbul Bağdat Caddesi'ndeki üç bağlantılı kavşak SUMO ile simüle edilir. Trafik verisi
Kafka ve Spark ile gerçek zamanlı işlenir. Yoğunluk eşiği aşılınca karar servisi sinyal
planını değiştirir. Sonuçlar ClickHouse'da saklanır ve Grafana'da canlı izlenir.

```
OpenStreetMap -> SUMO/TraCI -> Kafka -> Spark -> ClickHouse -> Grafana
                      ^                   |
                      +-- Karar servisi <-+
```

Karar servisi ile Spark ve SUMO arasındaki mesajlar da Kafka üzerinden geçer.

Ayrıntılar: [proje raporu (PDF)](docs/YazLab2_Grup39_Rapor.pdf)

## Çalıştırma

Gereken: Docker (Compose v2 ile) ve ilk kurulumda internet bağlantısı. SUMO veya Python
kurmak gerekmez.

```
docker compose up -d --build
```

İlk çalıştırmada imajlar indirildiği için birkaç dakika sürebilir. Ardından pano açılır:
**http://localhost:3000** (giriş gerekmez)

Bu komut 15 dakikalık bir koşu başlatır: ana yol yoğun senaryosu, adaptif kontrol. Ek trafik
5. dakikada gelir; ilk plan değişikliği genellikle 7-8. dakikada görülür.

| İş | Komut |
|---|---|
| Servislerin durumu | `docker compose ps -a` |
| Simülasyonu izle | `docker logs -f traffic-simulation` |
| Kararları izle | `docker logs -f traffic-decision` |
| Koşuyu yeniden başlat | `docker compose up -d simulation` |
| Durdur (veriler kalır) | `docker compose stop` |
| Verilerle birlikte sil | `docker compose down -v` |

`init` servisinin `Exited (0)` görünmesi normaldir: topic'leri ve tabloları oluşturup kapanır.

### Başka senaryo

`.env.example` dosyasını `.env` adıyla kopyalayıp değiştirin, sonra
`docker compose up -d simulation` çalıştırın.

| Ayar | Değerler |
|---|---|
| `SCENARIO` | `normal`, `main_surge` (ana yol yoğun), `side_surge` (yan yol yoğun) |
| `CONTROL` | `fixed` (sabit), `adaptive` (adaptif) |
| `SEED` | Rastgelelik tohumu; 42-44 deneylere ayrılmıştır |

## Deneyler

3 senaryo x 2 kontrol x 3 tohum = 18 koşu, yaklaşık 45 dakika:

```
docker compose run --rm simulation python scripts/run_experiments.py
docker compose run --rm simulation python scripts/compare_results.py
```

Yeni sonuçlar `output/results/` içine yazılır. Teslim edilen sonuçlar `results/` içindedir:
[tablo](results/comparison.md), [grafik](results/comparison.png).

| Adaptif kontrolün sabit plana göre etkisi | Normal | Ana yol yoğun | Yan yol yoğun |
|---|---|---|---|
| Bekleme süresi | değişmedi | %18,9 azaldı | %10,6 azaldı |
| Kuyruk uzunluğu | değişmedi | %19,2 azaldı | %6,0 azaldı |
| Seyahat süresi | değişmedi | %6,3 kısaldı | %2,5 kısaldı |

## Windows'ta SUMO penceresiyle çalıştırma

Yalnızca simülasyonu haritada izlemek için gerekir. Python 3.12 ile:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\baslat main_surge --gui
```

`.\durdur` her şeyi durdurur. `.\sifirla` deney koşuları dışındaki verileri siler.

Testler: `.\.venv\Scripts\python.exe -m unittest discover tests`

## Klasörler

| Klasör | İçerik |
|---|---|
| `config/` | Ayarlar: yol ağı, senaryolar, sinyal planları, eşikler, deney planı |
| `simulation/` | SUMO ağı, rota üretimi, Kafka üreticisi, planların uygulanması |
| `spark/` | Spark akışı, ClickHouse tabloları, Grafana panosu |
| `control/` | Eşik tabanlı karar servisi |
| `scripts/` | Kurulum, deney ve karşılaştırma betikleri |
| `docker/` | İmaj tanımları |
| `results/` | 18 koşunun sonuçları |
| `docs/` | [Proje raporu](docs/YazLab2_Grup39_Rapor.pdf), [Konum seçimi](docs/konum_secimi.md), [mesaj formatı](docs/mesaj_formati.md) |

## Sorun giderme

- **Port kullanımda:** 3000, 4040, 8123, 9000 ve 29092 portları boş olmalıdır.
- **Pano boş:** Üstteki "Koşu" listesinden koşuyu, sağ üstten zaman aralığını seçin.
- **Servis başlamadı:** `docker logs traffic-spark` veya `docker logs traffic-init` çıktısına bakın.

## Kaynaklar

Harita verisi © OpenStreetMap katkıcıları, [ODbL](https://www.openstreetmap.org/copyright).
Kullanılan araçlar: Eclipse SUMO, Apache Kafka, Apache Spark, ClickHouse, Grafana.
