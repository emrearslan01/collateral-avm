# Learning notes

One section per step of [PLAN.md](../PLAN.md).

## Step 1 — Repo skeleton, settings and data download

### English

**What we built**
- The folder structure from PLAN.md, a `.gitignore` that keeps data out of git, and a pinned `requirements.txt`.
- `config/settings.yaml`: every number the project uses (cities, cleaning thresholds, split months, stress scenarios, seed 42).
- `src/config.py`: two small functions, `load_settings()` and `get_path()`.
- `src/ingest/download.py`: downloads the Kaggle zip and unpacks 19 CSV files into `data/raw/`.
- `src/ingest/data_dictionary.py`: measures the real files and writes `docs/data_dictionary.md`.
- `tests/test_config.py` and a GitHub Actions workflow that runs pytest on every push.

**Why this design**
- *One settings file.* If the test months or the price-shock scenarios change, we edit one line instead of hunting through scripts. Scripts stay free of "magic numbers".
- *Raw data is not committed.* It is 50 MB of someone else's data and can be re-downloaded with one command. Git holds code; the pipeline rebuilds data. This is what "reproducible" means.
- *`pathlib` instead of string paths.* `PROJECT_ROOT / "data" / "raw"` works on Windows (`\`) and Linux (`/`) without changes.
- *Scripts are run as modules* (`python -m src.ingest.download`) from the project root, so `from src.config import ...` works without path tricks.
- *Inspect before modelling.* The plan listed "expected" columns; we measured the real ones first. Result: the columns match, but the data has only 11 months, is already filtered at the source (25–150 m²), and has many missing values in `condition` (75%) and `buildingMaterial` (40%).

**Alternatives rejected**
- *Kaggle CLI / API key* (the original plan): needs an account and a secret on every machine and in CI. The dataset is public, so a plain HTTPS download is simpler and has nothing to leak.
- *Hand-written data dictionary:* it would go stale. A generated one is always true for the files on disk.
- *Installing every library now* (LightGBM, SHAP, MLflow...): slower installs and CI for no benefit yet. Each step adds what it needs.

**Key code**

```python
# download.py - stream the file in 1 MB chunks instead of loading 17 MB into memory
with requests.get(url, stream=True, timeout=120) as response:
    response.raise_for_status()          # fail loudly on HTTP errors
    with open(zip_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            f.write(chunk)
```

```python
# data_dictionary.py - the month is not a column, it lives in the file name
year, month = path.stem.split("_")[-2:]   # "apartments_pl_2023_08" -> "2023", "08"
df["snapshot_month"] = f"{year}-{month}"
```

The download is *idempotent*: running it twice does not download twice (it checks for existing CSVs; `--force` overrides).

**What the data told us**
- 195,568 sale rows but only 92,967 unique ids: on average a listing appears in about two monthly snapshots. Without deduplication the same flat would sit in both train and test (data leakage) — that is step 2.
- Inside a single month every id is unique, so the id looks reliable as a key.

### Türkçe

**Ne yaptık**
- PLAN.md'deki klasör yapısını, veriyi git dışında tutan `.gitignore` dosyasını ve sürümleri sabitlenmiş (pinned) `requirements.txt` dosyasını kurduk.
- `config/settings.yaml`: projedeki bütün sayılar tek yerde (şehirler, cleaning eşikleri, split ayları, stress senaryoları, seed 42).
- `src/config.py`: iki küçük fonksiyon, `load_settings()` ve `get_path()`.
- `src/ingest/download.py`: Kaggle zip dosyasını indirir ve 19 CSV'yi `data/raw/` içine açar.
- `src/ingest/data_dictionary.py`: gerçek dosyaları ölçer ve `docs/data_dictionary.md` dosyasını üretir.
- `tests/test_config.py` ve her push'ta pytest çalıştıran GitHub Actions workflow'u.

**Neden bu tasarım**
- *Tek settings dosyası.* Test ayları ya da fiyat şoku senaryoları değişirse tek satır değiştiririz; script'lerin içinde "magic number" kalmaz.
- *Raw data commit edilmez.* 50 MB'lık başkasına ait veri, tek komutla yeniden indirilebilir. Git kodu tutar, pipeline veriyi yeniden üretir. "Reproducible" tam olarak budur.
- *String path yerine `pathlib`.* `PROJECT_ROOT / "data" / "raw"` Windows'ta da Linux'ta da aynı şekilde çalışır.
- *Script'ler module olarak çalışır* (`python -m src.ingest.download`), böylece `from src.config import ...` ek ayar gerektirmez.
- *Modellemeden önce veriyi incele.* Planda "beklenen" kolonlar vardı; önce gerçek kolonları ölçtük. Sonuç: kolonlar uyuyor, ama veri sadece 11 ay, kaynakta zaten filtrelenmiş (25–150 m²) ve `condition` (%75) ile `buildingMaterial` (%40) kolonlarında çok fazla missing value var.

**Reddedilen alternatifler**
- *Kaggle CLI / API key* (ilk plan): her makinede ve CI'da hesap ve secret gerekir. Dataset public olduğu için düz HTTPS download daha basit ve sızabilecek bir secret yok.
- *Elle yazılmış data dictionary:* zamanla eskir. Üretilen dosya, diskteki veriyle her zaman uyumludur.
- *Bütün kütüphaneleri şimdi kurmak:* kurulum ve CI yavaşlar, henüz faydası yok. Her adım kendi ihtiyacını ekler.

**Önemli kod**
- `stream=True` ile dosya 1 MB'lık chunk'lar halinde diske yazılır; tamamı belleğe alınmaz.
- `raise_for_status()` HTTP hatasında script'i açık bir hata ile durdurur (sessizce bozuk dosya yazmaz).
- Ay bilgisi kolon değil, dosya adında: `apartments_pl_2023_08` → `snapshot_month = "2023-08"`.
- Download *idempotent*: iki kez çalıştırınca iki kez indirmez (`--force` ile zorlanır).

**Veri bize ne söyledi**
- 195.568 satış satırı var ama sadece 92.967 unique id: bir ilan ortalama iki aylık snapshot'ta görünüyor. Deduplication yapılmazsa aynı daire hem train hem test setinde olur (data leakage) — bu 2. adımın işi.
- Tek bir ayın içinde her id unique, yani id anahtar (key) olarak güvenilir görünüyor.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| AVM (Automated Valuation Model) | Otomatik değerleme modeli |
| Collateral | Teminat |
| Asking price | İlan (talep edilen) fiyat |
| Transaction price | Gerçekleşen satış fiyatı |
| Snapshot | Belirli bir andaki veri görüntüsü (aylık kopya) |
| Data dictionary | Veri sözlüğü (kolonların anlamı ve tipleri) |
| Missing value | Eksik değer |
| Idempotent | Tekrar çalıştırılınca sonucu değiştirmeyen |
| Reproducible | Yeniden üretilebilir |
| Pinned version | Sabitlenmiş sürüm |
| Data leakage | Veri sızıntısı (test bilgisinin eğitime karışması) |

### Interview questions

- Q: Why is the raw data not in the repository?
  A: It is large, belongs to someone else, and can be rebuilt with one command (`python -m src.ingest.download`). Keeping only code in git makes the project reproducible and the repo small.
- Q: Why did you not use the Kaggle API as planned?
  A: The dataset is public, so the public download URL works without credentials. That removes a secret from every developer machine and from CI. If the dataset were private I would use the API with a key stored as a GitHub secret.
- Q: What was the first thing you checked in the data, and what did you find?
  A: Whether the real columns matched the plan, and how many rows per id. Columns matched, but there were 195k rows for 93k ids, so the same listing repeats across months and must be deduplicated before any train/test split.
- Q: These are asking prices. Why does that matter for a bank?
  A: Collateral value should reflect what the flat would sell for. Asking prices are usually a few percent above transaction prices, so LTV computed from them is optimistic. The project handles this with a configurable negotiation discount (0% default, 3–8% sensitivity).
- Q: Why pin library versions?
  A: So that Windows, Linux and CI run the same code. An unpinned upgrade (for example a new pandas major version) can change results or break the pipeline without any change in the repo.
- Q: Why keep thresholds in a YAML file instead of in the code?
  A: One place to change, easy to review, and non-programmers (a risk analyst) can read the assumptions without opening Python files.

## Step 2 — Combine snapshots and deduplicate listings

### English

**What we built**
- `sql/10_combine_snapshots.sql`: stacks the 11 monthly sale files into `sale_snapshots` (195,568 rows) and the 8 rent files into `rent_snapshots`, adding `snapshot_month` from the file name.
- `sql/20_dedup_listings.sql`: builds `listings`, **one row per id** (92,967 rows), with the listing's history: first/last month, months listed, first/last price, price change %, number of price changes, gap flag.
- `src/ingest/build_listings.py`: runs the two SQL files in DuckDB, saves three Parquet files to `data/interim/`, writes `docs/dedup_report.md`.
- `tests/test_dedup.py`: runs the real SQL on tiny fake CSVs and checks every rule.

**Why this design**
- *Why deduplicate at all?* The dataset is a monthly photo of the listing site. A flat listed for four months appears four times. If we split rows into train and test, the model would be tested on flats it has already seen — **data leakage** — and the accuracy would look better than it really is. 52.5% of the raw rows were such repeats.
- *Why `id` as the key?* We checked: an id never appears twice in one month and never changes city. So it identifies an offer reliably.
- *Why keep the last snapshot's attributes?* Sellers correct their offers (area changed for 1,181 ids, coordinates for 2,752). The latest version is the best description. Prices are different: both the first and the last price are useful, so we keep both.
- *Why not merge by fingerprint?* 27.5% of listings share city + coordinates + area + rooms + floor with another id. Some are the same flat relisted or advertised by two agencies, others are identical flats in a new building. The data cannot tell which, and merging would delete real flats. So the fingerprint is kept as a column (`property_key`) and used later: the train/test split will keep all ids with the same key on the same side.
- *Why SQL in DuckDB and not pandas?* This is a set operation (group, first, last), which SQL expresses directly, and banks run this kind of logic in SQL warehouses. DuckDB needs no server: it is a library that reads CSV and writes Parquet.
- *Why Parquet?* Column types are stored in the file (no re-parsing of CSV), it is compressed, and DuckDB/pandas read only the columns they need.

**Key code**

```sql
-- value of price in the row with the latest snapshot_month
arg_max(price, snapshot_month) AS last_price,
arg_min(price, snapshot_month) AS first_price,
```

```sql
-- previous month's price of the same listing, to count price changes
LAG(price) OVER (PARTITION BY id ORDER BY snapshot_month) AS previous_price
...
COUNT(*) FILTER (WHERE price <> previous_price) AS n_price_changes
```

```sql
-- a gap: seen in fewer months than the span between first and last month
months_listed < date_diff('month', first, last) + 1 AS has_listing_gap
```

`'YYYY-MM'` text sorts in the same order as time, so `MIN`/`MAX` and `ORDER BY` work on it without converting to dates.

**What the data told us**
- Half of the listings (51%) are seen in only one snapshot; the average is 2.1 months.
- 11.1% of listings cut their price while listed (median cut −3.9%); 2.7% raised it. This is direct evidence for the negotiation-discount assumption (3–8%) used later.
- Listings in smaller cities stay longer (radom 3.5 months on average vs warszawa 1.9) — a liquidity signal.
- `months_listed` is *censored*: a listing first seen in 2023-08 or still present in 2024-06 may have been listed longer than we can observe.

**Alternatives rejected**
- `SELECT DISTINCT` or "keep the first row": loses the price history, which we need for the mortgage book and for market features.
- `ROW_NUMBER() ... WHERE rn = 1` then join back the first row: correct, but `arg_min`/`arg_max` say the same thing in one line each.
- A persistent `.duckdb` database file: one more artifact to manage; Parquet files are enough and can be opened by any tool.

### Türkçe

**Ne yaptık**
- `sql/10_combine_snapshots.sql`: 11 aylık satış dosyasını `sale_snapshots` tablosunda (195.568 satır), 8 kira dosyasını `rent_snapshots` tablosunda birleştirir; `snapshot_month` dosya adından gelir.
- `sql/20_dedup_listings.sql`: `listings` tablosunu kurar, **her id için tek satır** (92.967 satır) ve ilanın geçmişi: ilk/son ay, kaç ay listelendiği, ilk/son fiyat, fiyat değişimi %, fiyat değişikliği sayısı, gap flag.
- `src/ingest/build_listings.py`: iki SQL dosyasını DuckDB'de çalıştırır, üç Parquet dosyasını `data/interim/` içine yazar ve `docs/dedup_report.md` raporunu üretir.
- `tests/test_dedup.py`: gerçek SQL'i küçük sahte CSV'ler üzerinde çalıştırır ve her kuralı kontrol eder.

**Neden bu tasarım**
- *Neden deduplication?* Dataset, ilan sitesinin aylık fotoğrafı gibi. Dört ay ilanda kalan daire dört kez görünür. Satırları train ve test'e bölersek model daha önce gördüğü daire üzerinde test edilir — **data leakage** — ve doğruluk olduğundan iyi görünür. Raw satırların %52,5'i böyle tekrarlardı.
- *Neden key olarak `id`?* Kontrol ettik: bir id aynı ayda iki kez görünmüyor ve şehri hiç değişmiyor. Yani ilanı güvenilir şekilde tanımlıyor.
- *Neden son snapshot'ın özellikleri?* Satıcılar ilanlarını düzeltiyor (1.181 id'de alan, 2.752 id'de koordinat değişmiş). En güncel hali en doğru tanımdır. Fiyat farklı: hem ilk hem son fiyat işe yarar, ikisini de tutuyoruz.
- *Neden fingerprint ile birleştirmedik?* İlanların %27,5'i şehir + koordinat + alan + oda + kat bilgisini başka bir id ile paylaşıyor. Bazıları yeniden yayınlanan ya da iki emlakçının verdiği aynı daire, bazıları yeni binadaki birbirinin aynısı daireler. Veri bunları ayırt edemiyor; birleştirirsek gerçek daireleri sileriz. Bu yüzden fingerprint bir kolon olarak tutuluyor (`property_key`) ve sonra kullanılacak: train/test split aynı key'e sahip bütün id'leri aynı tarafa koyacak.
- *Neden pandas değil DuckDB'de SQL?* Bu bir küme işlemi (group, first, last); SQL bunu doğrudan ifade eder ve bankalar bu tür mantığı SQL warehouse'larında çalıştırır. DuckDB server gerektirmez: CSV okuyup Parquet yazan bir kütüphanedir.
- *Neden Parquet?* Kolon tipleri dosyada saklanır (CSV'yi tekrar parse etmek yok), sıkıştırılmıştır ve sadece gereken kolonlar okunur.

**Önemli kod**
- `arg_max(price, snapshot_month)`: "en son snapshot_month'a sahip satırdaki price değeri". `arg_min` ilk ay için aynısı.
- `LAG(price) OVER (PARTITION BY id ORDER BY snapshot_month)`: aynı ilanın bir önceki aydaki fiyatı; fiyat değişikliklerini saymak için.
- Gap: ilanın görüldüğü ay sayısı, ilk ve son ay arasındaki süreden azsa ilan bir ara kaybolup geri gelmiştir.
- `'YYYY-MM'` metni zaman sırasıyla aynı sıralanır; bu yüzden `MIN`/`MAX` tarihe çevirmeden çalışır.

**Veri bize ne söyledi**
- İlanların yarısı (%51) sadece bir snapshot'ta görünüyor; ortalama 2,1 ay.
- İlanların %11,1'i listedeyken fiyat indirmiş (medyan indirim −%3,9); %2,7'si artırmış. Bu, ileride kullanacağımız negotiation discount varsayımı (%3–8) için doğrudan kanıt.
- Küçük şehirlerde ilanlar daha uzun kalıyor (radom ortalama 3,5 ay, warszawa 1,9) — bir likidite sinyali.
- `months_listed` *censored*: 2023-08'de ilk görülen ya da 2024-06'da hâlâ duran bir ilan, görebildiğimizden daha uzun süredir listede olabilir.

**Reddedilen alternatifler**
- `SELECT DISTINCT` ya da "ilk satırı tut": fiyat geçmişi kaybolur; mortgage book ve market feature'ları için ona ihtiyacımız var.
- `ROW_NUMBER() ... WHERE rn = 1`: doğru ama `arg_min`/`arg_max` aynı şeyi tek satırda söylüyor.
- Kalıcı `.duckdb` dosyası: yönetilecek bir dosya daha; Parquet yeterli ve her araçla açılır.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Deduplication | Tekrarlayan kayıtların teke indirilmesi |
| Data leakage | Veri sızıntısı (test bilgisinin eğitime karışması) |
| Primary key | Birincil anahtar |
| Fingerprint | Parmak izi (özelliklerden üretilen kimlik) |
| Window function | Pencere fonksiyonu |
| Aggregate | Toplulaştırma (gruplama sonucu tek değer) |
| Relisting | İlanın yeniden yayınlanması |
| Censored data | Sansürlü veri (gerçek süre gözlem penceresinin dışına taşıyor) |
| Time on market | İlanda kalma süresi |
| Liquidity | Likidite (ne kadar hızlı satılabildiği) |
| Columnar format (Parquet) | Kolon bazlı dosya formatı |

### Interview questions

- Q: Why did you deduplicate before splitting into train and test?
  A: The data is monthly snapshots, so the same listing appears in several months. Splitting rows would put the same flat in train and test. The model would partly memorise prices and the test metrics would be too optimistic. One row per listing removes that leakage.
- Q: How did you decide that `id` is a reliable key?
  A: I tested it: no id appears twice within a month, and no id ever changes city. I also built a fingerprint from city, rounded coordinates, area, rooms and floor to see how many ids might describe the same flat.
- Q: 27% of listings share a fingerprint with another id. Why did you not merge them?
  A: Because the collisions are ambiguous: relistings, several agencies, but also identical flats in one new building, often in the same month. Merging would delete real, different flats. I kept the fingerprint as `property_key` and use it as a group in the split, which prevents leakage without losing data.
- Q: What does `arg_max(price, snapshot_month)` do, and how would you write it in a database without it?
  A: It returns the price from the row with the largest snapshot_month in each group. Without it: `ROW_NUMBER() OVER (PARTITION BY id ORDER BY snapshot_month DESC)` and keep the rows where it equals 1.
- Q: When a seller changed the area between snapshots, which value did you keep and why?
  A: The last one. An edit is usually a correction, so the latest version is the most accurate description of the flat.
- Q: What is wrong with using `months_listed` as "time on market"?
  A: It is censored. We only see 11 months, so listings present in the first or last snapshot may have a longer real duration. It is also a lower bound in general because the snapshots are monthly.
- Q: What business insight came out of this step?
  A: About 11% of listings cut their asking price, with a median cut of about 4%. That supports applying a negotiation discount when using asking prices as collateral values.
- Q: Why DuckDB?
  A: It runs SQL inside the Python process with no server, reads CSV and Parquet directly, and is fast enough for millions of rows on a laptop. The SQL files would run with small changes on a real warehouse.
