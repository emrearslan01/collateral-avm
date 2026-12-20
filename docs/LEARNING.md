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

## Step 3 — Data quality report and cleaning

### English

**What we built**
- `src/clean/clean.py` with three small functions:
  1. `standardise()` — renames the raw camelCase columns to snake_case with units (`squareMeters` → `area_m2`) and adds `price_per_m2`.
  2. `removal_reason()` — returns, for each row, *why* it must be removed (or nothing). 1,858 of 92,967 listings (2.0%) were removed.
  3. `impute()` — fills missing values and adds `was_missing_*` flags.
- `src/clean/quality_report.py` — runs the same checks before and after cleaning and writes `docs/data_quality.md`.
- Outputs: `data/interim/listings_clean.parquet` (91,109 rows, no missing values) and `data/interim/removed_rows.csv` (every removed row with its reason).

**Why this design**
- *Reasons, not silent drops.* `df = df[df.area > 12]` loses the information of what was removed. Here every rule writes a text reason, the removed rows are saved, and the test checks `kept + removed = input`. A model validator at a bank will ask "what did you exclude and why?" — the CSV is the answer.
- *City-specific price bands.* 9,000 PLN/m² is cheap in Warsaw and far too expensive in Radom. One national threshold would cut real flats in one city and keep errors in another, so the 1st–99th percentile is computed per city.
- *Missing categories become `unknown`.* `condition` is missing for 75% of listings. Guessing "premium" or "low" would invent data. Missing is also informative: a seller with a renovated flat is more likely to say so.
- *Numeric gaps: group median + flag.* `build_year` (17% missing) is filled with the median of the same city and building type, and `was_missing_build_year = True` tells the model that this value is an estimate. Median, not mean, because it is not pulled by a few very old or very tall buildings.
- *Elevator from building height.* In the data 87% of buildings with more than 4 floors have an elevator and 76% of lower ones do not, so a missing value follows that rule.
- *Order matters:* removal rules run on the original values first; imputation comes after, so an imputed value can never cause a removal.

**Differences from PLAN.md**
- The source already filtered area (25–150 m²) and build year (1850–2024), so those rules removed nothing. They stay as a safety net for new data.
- The plan suggested imputing by city + building type + decade. The decade is derived from `build_year`, which is itself one of the missing columns, so the groups are city + building type (and city + number of floors for `floor`).
- New rule: `ownership = udział` (a share in a property, 7 listings) is removed because it is not a whole flat.
- The yes/no amenity columns are now typed as BOOLEAN in `sql/10_combine_snapshots.sql`.

**Key code**

```python
def mark(mask, text):
    reason[mask & reason.isna()] = text      # first matching rule wins

mark(df["floor"] > df["floor_count"], "floor above number of floors")
```

A comparison with a missing value is `False` in pandas, so a row with an unknown floor is never removed by the floor rule.

```python
group_median = df.groupby(["city", "building_type"])["build_year"].transform("median")
df["build_year"] = df["build_year"].fillna(group_median).fillna(city_median)
```

`transform` returns one value per row (the median of that row's group), so it lines up with the column and can be used directly in `fillna`.

**A known limitation**
The percentile bands and medians are computed on all months, including the months later used for testing. This is a small look-ahead, but it only touches outlier limits and feature gaps, not the target of individual rows. In production the bands and medians would be frozen at training time.

**Alternatives rejected**
- *Dropping rows with missing values:* would lose 75%+ of the data because of `condition` alone.
- *Model-based imputation (e.g. KNN):* more accurate in theory, but hard to explain and to reproduce in the browser app. LightGBM can also use the flags directly.
- *IQR or z-score outlier rules:* price per m² is skewed, so symmetric rules cut the expensive tail too hard. Percentiles make no assumption about the shape.

### Türkçe

**Ne yaptık**
- `src/clean/clean.py` üç küçük fonksiyondan oluşuyor:
  1. `standardise()` — raw camelCase kolonları birimli snake_case isimlere çevirir (`squareMeters` → `area_m2`) ve `price_per_m2` ekler.
  2. `removal_reason()` — her satır için *neden* silinmesi gerektiğini döndürür (ya da boş). 92.967 ilanın 1.858'i (%2,0) silindi.
  3. `impute()` — missing value'ları doldurur ve `was_missing_*` flag'lerini ekler.
- `src/clean/quality_report.py` — aynı kontrolleri cleaning öncesi ve sonrası çalıştırır, `docs/data_quality.md` dosyasını yazar.
- Çıktılar: `data/interim/listings_clean.parquet` (91.109 satır, missing value yok) ve `data/interim/removed_rows.csv` (silinen her satır ve sebebi).

**Neden bu tasarım**
- *Sessiz silme yok, sebep var.* `df = df[df.area > 12]` neyin silindiği bilgisini kaybeder. Burada her kural bir metin sebep yazar, silinen satırlar saklanır ve test `kept + removed = input` eşitliğini kontrol eder. Bankadaki model validator "neyi neden çıkardınız?" diye sorar — cevap o CSV'dir.
- *Şehre özel fiyat bantları.* 9.000 PLN/m² Varşova'da ucuz, Radom'da aşırı pahalıdır. Tek bir ülke eşiği bir şehirde gerçek daireleri keser, diğerinde hataları bırakır; bu yüzden 1.–99. percentile şehir bazında hesaplanır.
- *Missing kategoriler `unknown` olur.* `condition` ilanların %75'inde boş. "premium" ya da "low" diye tahmin etmek veri uydurmak olurdu. Ayrıca boş olması da bilgi taşır: dairesi yenilenmiş olan satıcı bunu yazmaya daha yatkındır.
- *Sayısal boşluklar: group median + flag.* `build_year` (%17 missing) aynı şehir ve bina tipinin median'ı ile doldurulur; `was_missing_build_year = True` modele bu değerin tahmin olduğunu söyler. Mean değil median, çünkü birkaç çok eski ya da çok yüksek bina median'ı kaydırmaz.
- *Asansör bina yüksekliğinden.* Veride 4 kattan yüksek binaların %87'sinde asansör var, alçak binaların %76'sında yok; missing value bu kuralı izler.
- *Sıra önemli:* silme kuralları önce orijinal değerler üzerinde çalışır, imputation sonra gelir; böylece doldurulmuş bir değer asla silmeye sebep olamaz.

**PLAN.md'den farklar**
- Kaynak, alanı (25–150 m²) ve yapım yılını (1850–2024) zaten filtrelemiş; bu kurallar hiçbir şey silmedi. Yeni veri için güvenlik ağı olarak duruyorlar.
- Plan, city + building type + decade ile imputation öneriyordu. Decade `build_year`'dan türetilir, o da eksik kolonlardan biri; bu yüzden gruplar city + building type (`floor` için city + kat sayısı).
- Yeni kural: `ownership = udział` (bir mülkte hisse, 7 ilan) tam bir daire olmadığı için silinir.
- yes/no amenity kolonları artık `sql/10_combine_snapshots.sql` içinde BOOLEAN.

**Önemli kod**
- `mark(mask, text)`: bir satıra sadece henüz sebebi yoksa sebep yazar — ilk eşleşen kural kazanır.
- pandas'ta missing value ile karşılaştırma `False` döner; katı bilinmeyen bir satır kat kuralı yüzünden silinmez.
- `groupby(...).transform("median")` her satır için kendi grubunun median'ını döndürür; bu yüzden doğrudan `fillna` içinde kullanılabilir.

**Bilinen bir kısıt**
Percentile bantları ve median'lar, sonradan test için kullanılacak aylar dahil tüm aylardan hesaplanıyor. Bu küçük bir look-ahead; ama sadece outlier sınırlarını ve feature boşluklarını etkiliyor, tek tek satırların target değerini değil. Production'da bantlar ve median'lar training anında dondurulur.

**Reddedilen alternatifler**
- *Missing value içeren satırları silmek:* sadece `condition` yüzünden verinin %75'inden fazlası giderdi.
- *Model-based imputation (ör. KNN):* teoride daha doğru, ama açıklaması ve browser app'te yeniden üretmesi zor. LightGBM flag'leri zaten doğrudan kullanabilir.
- *IQR ya da z-score outlier kuralları:* m² fiyatı çarpık (skewed) dağılır; simetrik kurallar pahalı kuyruğu fazla keser. Percentile dağılımın şekli hakkında varsayım yapmaz.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Data quality report | Veri kalitesi raporu |
| Outlier | Aykırı değer |
| Percentile | Yüzdelik dilim |
| Imputation | Eksik değer doldurma |
| Missing-value flag (indicator) | Eksik değer göstergesi |
| Group median | Grup medyanı |
| Skewed distribution | Çarpık dağılım |
| Look-ahead bias | Geleceğe bakma yanlılığı |
| Audit trail | Denetim izi |
| Model validation | Model doğrulama (bankada bağımsız kontrol) |

### Interview questions

- Q: How did you handle outliers?
  A: Price per m² must lie inside the 1st–99th percentile of its own city. Per city because price levels differ by a factor of two to three between Warsaw and smaller cities. This removed 2% of listings, and each removed row is logged with its reason.
- Q: 75% of `condition` is missing. What did you do?
  A: I did not impute it. Missing became the category `unknown`. With that much missing, any guess would be invented data, and the fact that a seller did not state the condition is itself a signal the model can use.
- Q: Why add `was_missing_*` flags when you already filled the values?
  A: After filling, an estimated build year looks exactly like a real one. The flag lets the model treat them differently and lets me later check whether errors are larger for listings with imputed values.
- Q: Why median and not mean?
  A: The median is robust: a few pre-war tenements or 29-floor towers do not move it. It also returns a value that exists in the data's scale (a real floor, a real year).
- Q: Is there any leakage in your cleaning?
  A: A small one that I document: percentile bands and medians use all months, including test months. It does not use any row's own target to predict it, and in production these values would be fixed when the model is trained.
- Q: How do you prove that nothing was dropped silently?
  A: A test asserts that kept rows plus removed rows equal the input, that every removed row has a reason, and that no id is in both tables. The removed rows are saved to `removed_rows.csv`.
- Q: What would you do if new data arrived with an 8 m² flat?
  A: The area rule (12–300 m²) from `settings.yaml` would remove it with the reason "area below minimum". The current data never triggers that rule, but the pipeline is ready for data that is not pre-filtered.

## Step 4 — Exploratory data analysis (EDA)

### English

**What we built**
`notebooks/01_eda.ipynb`: ten short sections, each with a chart or table and a written observation, ending with a table "finding → consequence for the model". Charts are saved to `docs/img/` for the README.

**Why this design**
- *Every chart answers a modelling question.* EDA is not a gallery. Each section ends with a decision: which target, which features, which validation.
- *matplotlib only.* Static images render on GitHub without running anything; interactive plotly charts do not.
- *Imputed values are excluded where they would mislead.* For "price by build decade" we use only rows with `was_missing_build_year == False`; otherwise the medians we filled in during cleaning would create an artificial peak.
- *Spearman rank correlation* instead of Pearson: it measures "when one goes up, does the other go up?" without assuming a straight line and is not dominated by extreme values. It is computed as the Pearson correlation of the ranks (`df.rank().corr()`).
- *City maps as plain scatter plots* of longitude/latitude, with colours scaled per city, so the pattern inside each city is visible.

**The main findings**
1. **Target:** price is right-skewed (skewness 1.85), log(price) is symmetric (0.1) → model `log(price)`.
2. **City is the strongest driver:** Warsaw 16,766 PLN/m² vs Radom 6,325 (factor 2.7). The spread inside a city is also large → fine location features are needed.
3. **Small flats cost more per m²:** 15,741 (1 room) vs 12,327 (4 rooms).
4. **Age is U-shaped:** 1970s–90s blocks are cheapest; pre-war and post-2000 are dearer.
5. **The centre effect depends on the city:** strong in Kraków (−0.49) and Warsaw (−0.46), absent or reversed in Łódź, Lublin, Szczecin.
6. **Raw amenity gaps mislead:** "storage room −14%" is about which buildings have storage rooms, not about the room itself (confounding).
7. **Prices rose 9–26% in 11 months**, mostly between August and December 2023 → the model must know the price level of the valuation month; a random split would hide this.
8. **Gross rental yield** is 4.9% (Kraków) to 7.5% (Radom): expensive cities have lower yields.
9. **11% of listings cut their price**, median cut 3.9% → supports the negotiation discount.

**Open point closed:** the lowest floor value is 1 and it is not cheaper than floor 2, so the data does not tell us whether 1 is the ground floor. The feature will be called `is_lowest_floor`.

**Key code**

```python
# Spearman correlation without scipy: Pearson correlation of the ranks
corr = listings[numeric].rank().corr()
```

```python
# price index: every city's median price per m2, first month = 100
monthly = sale.pivot_table(index="snapshot_month", columns="city",
                           values="price_per_m2", aggfunc="median")
index = 100 * monthly / monthly.iloc[0]
```

**Alternatives rejected**
- *Automatic profiling reports* (ydata-profiling etc.): hundreds of charts, no conclusions, and nothing I could explain line by line.
- *Interactive maps (folium/plotly) in the notebook:* they do not render on GitHub and make the file huge. The interactive map belongs in the React app.

### Türkçe

**Ne yaptık**
`notebooks/01_eda.ipynb`: on kısa bölüm; her birinde bir grafik ya da tablo ve yazılı bir gözlem var. Sonunda "bulgu → model için sonucu" tablosu bulunuyor. Grafikler README için `docs/img/` içine kaydediliyor.

**Neden bu tasarım**
- *Her grafik bir modelleme sorusunu cevaplıyor.* EDA bir galeri değildir. Her bölüm bir kararla biter: hangi target, hangi feature'lar, hangi validation.
- *Sadece matplotlib.* Statik görseller GitHub'da hiçbir şey çalıştırmadan görünür; interaktif plotly grafikleri görünmez.
- *Yanıltacağı yerde doldurulmuş (imputed) değerler hariç tutuldu.* "Yapım on yılına göre fiyat" için sadece `was_missing_build_year == False` satırlar kullanıldı; yoksa cleaning'de doldurduğumuz median'lar yapay bir tepe oluştururdu.
- *Pearson yerine Spearman rank correlation:* doğrusal ilişki varsaymadan "biri artınca diğeri artıyor mu?" sorusunu ölçer ve uç değerlerden etkilenmez. Rank'lerin Pearson correlation'ı olarak hesaplanır (`df.rank().corr()`).
- *Şehir haritaları* enlem/boylam scatter plot'u; renkler şehir içinde ölçeklendi, böylece her şehrin kendi içindeki desen görünür.

**Ana bulgular**
1. **Target:** fiyat sağa çarpık (skewness 1,85), log(price) simetrik (0,1) → `log(price)` modellenecek.
2. **En güçlü etken şehir:** Varşova 16.766 PLN/m², Radom 6.325 (2,7 kat). Şehir içi yayılım da büyük → ince lokasyon feature'ları gerekli.
3. **Küçük daireler m² başına daha pahalı:** 15.741 (1 oda) ve 12.327 (4 oda).
4. **Yaş etkisi U şeklinde:** 1970–90'ların blokları en ucuz; savaş öncesi ve 2000 sonrası daha pahalı.
5. **Merkeze uzaklık etkisi şehre göre değişiyor:** Krakov (−0,49) ve Varşova'da (−0,46) güçlü; Łódź, Lublin, Szczecin'de yok ya da ters.
6. **Ham amenity farkları yanıltıcı:** "storage room −%14" odanın kendisiyle değil, hangi binalarda olduğuyla ilgili (confounding).
7. **Fiyatlar 11 ayda %9–26 arttı**, çoğu Ağustos–Aralık 2023 arasında → model, değerleme ayının fiyat seviyesini bilmeli; random split bu sorunu gizlerdi.
8. **Gross rental yield** %4,9 (Krakov) ile %7,5 (Radom) arasında: pahalı şehirlerde getiri daha düşük.
9. **İlanların %11'i fiyat indirmiş**, medyan indirim %3,9 → negotiation discount varsayımını destekliyor.

**Kapanan açık nokta:** en düşük kat değeri 1 ve 2. kattan ucuz değil; yani veri, 1'in zemin kat olup olmadığını söylemiyor. Feature'ın adı `is_lowest_floor` olacak.

**Reddedilen alternatifler**
- *Otomatik profiling raporları:* yüzlerce grafik, sıfır sonuç; satır satır açıklayamayacağım bir şey.
- *Notebook'ta interaktif harita (folium/plotly):* GitHub'da görünmez ve dosyayı şişirir. İnteraktif harita React app'in işi.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Exploratory data analysis (EDA) | Keşifsel veri analizi |
| Right-skewed | Sağa çarpık |
| Log transformation | Logaritmik dönüşüm |
| Rank correlation (Spearman) | Sıra korelasyonu |
| Confounding | Karıştırıcı etki (üçüncü bir değişkenin yanıltması) |
| Interaction | Etkileşim (bir etkinin başka bir değişkene bağlı olması) |
| Price index | Fiyat endeksi |
| Gross rental yield | Brüt kira getirisi |
| Collinearity | Çoklu doğrusallık |

### Interview questions

- Q: Why do you model log(price) instead of price?
  A: Price is right-skewed and its spread grows with size. The log is close to symmetric, and an error in log terms is a percentage error, which is how valuation accuracy is judged (MAPE, PPE10).
- Q: Your raw data says a storage room lowers the price per m² by 14%. Is that true?
  A: No, that is confounding. Storage rooms are common in older blocks outside the centre. To estimate the real effect you must hold location, age and type constant, which is what the hedonic regression does.
- Q: What was the most important thing you learned from the EDA?
  A: That asking prices rose by 9–26% during the 11 months. It decides the validation design: a random split would mix future and past and look too good. With a time split the model needs a price-level feature for the valuation month.
- Q: Why Spearman and not Pearson correlation?
  A: Many relationships here are monotonic but not linear (distance, age), and prices have outliers. Spearman works on ranks, so it handles both.
- Q: Why did you exclude imputed values from some charts?
  A: Imputed build years are group medians. Including them would put thousands of flats on the same year and distort the decade chart. The flags from step 3 make it easy to leave them out.
- Q: Does distance to the centre lower the price?
  A: In Warsaw and Kraków clearly yes; in several smaller cities there is no effect or the opposite. So the model must allow the effect to differ by city.

## Step 5 — Feature engineering

### English

**What we built**
- `sql/30_market_aggregates.sql` → `market_monthly`: for each city and month the median asking price per m², a price index, the median rent per m², the gross rental yield, and the *previous month's* values.
- `src/features/build_features.py` → `data/processed/features.parquet`: 91,109 listings, 37 model features, the target and a `split` column.
- `tests/test_features.py`: among others, a test that **proves** the target encoding is out-of-fold.

**The features**

| Group | Features |
|---|---|
| Size | `area_m2`, `rooms`, `area_per_room` |
| Building | `building_age`, `floor`, `floor_count`, `floor_ratio`, `is_top_floor`, `is_lowest_floor`, type, material, condition, ownership, five amenity flags, three `was_missing_*` flags (`build_decade` is kept for the linear model) |
| Location | `latitude`, `longitude`, `centre_distance_km`, seven POI distances, `poi_count`, `city` |
| Neighbourhood price level | `te_h3_res8`, `te_h3_res7`, `te_city` (target encodings) |
| Market | `gross_yield_prev` (city rental yield, previous month) |

**Decision 1 — the target is a relative price**

The EDA showed prices rising 9–26% in 11 months. A tree model cannot extrapolate: if it has only seen Warsaw at 15,000–17,000 PLN/m², it will not predict 17,500 next month. So we remove the price level from the target:

```python
baseline_price = area_m2 * price_level_prev          # typical flat of this size, last month's city level
target = log(price) - log(baseline_price)
# and back:  price = exp(target) * baseline_price
```

The model learns "this flat is worth 12% more than a typical flat of its size in its city". That statement stays true when the market moves; the market level is supplied separately each month. The average target is about 0.01 in train, validation and test — the drift is gone.

`price_level_prev` is **last month's** median, not the current month's, because the current month's median already contains the prices we want to predict.

**Decision 2 — one observation per listing: last price, last month**

Each listing is valued in the month we last saw it, at its last asking price (after any cuts — the closest thing to a market-clearing price we have).

**Decision 3 — H3 cells and target encoding**

H3 is a grid of hexagons covering the earth. Resolution 8 cells are about 0.7 km² (a neighbourhood), resolution 7 about 5 km² (a district). We get 2,454 cells and 583 parent cells.

A cell id is a category with thousands of values. Instead of one-hot encoding we replace it with a number: the average target of the training listings in that cell ("this neighbourhood is 15% above the city level"). This is *target encoding*.

Small cells are noisy, so each cell is pulled towards its parent:

```python
te = (n * cell_mean + m * parent_value) / (n + m)     # m = 10
```

With 100 listings the cell speaks for itself; with 2 listings it is mostly the district's value; with 0 it *is* the district's value. District cells are smoothed towards the city in the same way.

**Decision 4 — out-of-fold, to avoid leakage**

If a training listing's own price is part of its cell average, the feature "knows" the answer. In a cell with 3 listings a third of the feature would be the target itself; the model would trust the feature too much and then fail on new flats, where the feature is honest.

So training rows are split into 5 folds, and each fold is encoded with averages computed from the other 4. Validation and test rows are encoded from all training rows. The test changes one training listing's price by ×5 and checks that its own features do not move, while its neighbours' features in other folds do.

Folds come from a hash of `property_key`, so identical flats under different ids share a fold, and the assignment is the same on every machine.

**Decision 5 — time split with a "seen before" guard**

| Split | Months | Listings |
|---|---|---|
| train | 2023-08 … 2024-03 | 54,704 |
| valid | 2024-04 | 6,309 |
| test | 2024-05, 2024-06 | 25,099 |
| excluded | 2024-04 … 06 | 4,997 |

`excluded` are validation/test listings whose `property_key` already occurs in an earlier period — possibly the same flat under a new id. Leaving them out makes the test slightly harder but honest.

**Differences from PLAN.md**
- *Months on market is not a model feature.* The bank values flats that are not listed; this feature would not exist at valuation time. The same goes for price cuts. They stay in the table for analysis.
- *The snapshot month is not a feature;* the trend is handled by the relative target and the city price level instead.
- *POI density* is `poi_count` (no POI coordinates in the data).
- Rent data starts in 2023-11, so earlier months use the first yield observed for the city.

**Alternatives rejected**
- *Target = log(price) with the month as a feature:* trees cannot extrapolate a trend into future months.
- *One-hot encoding of H3 cells:* 2,454 sparse columns, and no way to handle a cell never seen in training.
- *Leave-one-out target encoding:* also leak-free, but each row would get a slightly different encoder; folds are easier to explain and to test.
- *Using latitude/longitude only:* trees can cut on coordinates, but neighbourhood price level in one number is a much stronger and more interpretable signal (correlation with the target: 0.55 on test).

### Türkçe

**Ne yaptık**
- `sql/30_market_aggregates.sql` → `market_monthly`: her şehir ve ay için medyan ilan m² fiyatı, fiyat endeksi, medyan m² kirası, gross rental yield ve *bir önceki ayın* değerleri.
- `src/features/build_features.py` → `data/processed/features.parquet`: 91.109 ilan, 37 model feature'ı, target ve `split` kolonu.
- `tests/test_features.py`: target encoding'in out-of-fold olduğunu **kanıtlayan** test dahil.

**Karar 1 — target göreli fiyat**

EDA fiyatların 11 ayda %9–26 arttığını gösterdi. Tree modeli extrapolate edemez: Varşova'yı sadece 15.000–17.000 PLN/m² aralığında gördüyse gelecek ay 17.500 tahmin edemez. Bu yüzden fiyat seviyesini target'tan çıkardık:

`target = log(price) − log(area_m2 × şehrin geçen ayki m² fiyatı)`

Model "bu daire, şehrindeki aynı büyüklükteki tipik daireden %12 daha değerli" bilgisini öğrenir. Piyasa hareket etse de bu ifade doğru kalır; piyasa seviyesi her ay ayrıca verilir. Ortalama target train, validation ve test'te yaklaşık 0,01 — drift ortadan kalktı.

`price_level_prev` **geçen ayın** medyanıdır; bu ayın medyanı tahmin etmek istediğimiz fiyatları zaten içerir.

**Karar 2 — ilan başına tek gözlem: son fiyat, son ay**

Her ilan, son görüldüğü ayda ve son ilan fiyatıyla değerlenir (indirimlerden sonraki fiyat, elimizdeki piyasaya en yakın fiyattır).

**Karar 3 — H3 hücreleri ve target encoding**

H3, dünyayı altıgenlerle kaplayan bir grid. Resolution 8 hücreleri yaklaşık 0,7 km² (mahalle), resolution 7 yaklaşık 5 km² (semt). 2.454 hücre ve 583 parent hücre çıktı.

Hücre id'si binlerce değeri olan bir kategori. One-hot encoding yerine onu bir sayıyla değiştiriyoruz: o hücredeki training ilanlarının ortalama target'ı ("bu mahalle şehir seviyesinin %15 üstünde"). Buna *target encoding* denir.

Küçük hücreler gürültülü olduğu için her hücre parent'ına doğru çekilir (smoothing): `te = (n × hücre_ortalaması + m × parent_değeri) / (n + m)`, m = 10. 100 ilanı olan hücre kendi adına konuşur; 2 ilanı olan çoğunlukla semtin değerini alır; hiç ilanı olmayan doğrudan semtin değerini alır.

**Karar 4 — leakage olmaması için out-of-fold**

Bir training ilanının kendi fiyatı hücre ortalamasına girerse feature cevabı "bilir". 3 ilanlı bir hücrede feature'ın üçte biri target'ın kendisidir; model bu feature'a fazla güvenir ve feature'ın dürüst olduğu yeni dairelerde başarısız olur.

Bu yüzden training satırları 5 fold'a bölünür ve her fold, diğer 4 fold'dan hesaplanan ortalamalarla encode edilir. Validation ve test satırları tüm training satırlarından encode edilir. Test, bir training ilanının fiyatını 5 katına çıkarır ve o ilanın kendi feature'larının değişmediğini, başka fold'lardaki komşularınınkinin değiştiğini kontrol eder.

Fold'lar `property_key` hash'inden gelir; farklı id altındaki aynı daireler aynı fold'a düşer ve atama her makinede aynıdır.

**Karar 5 — "daha önce görüldü" korumalı time split**

train 2023-08…2024-03 (54.704), valid 2024-04 (6.309), test 2024-05 ve 06 (25.099), excluded (4.997). `excluded`: `property_key` değeri daha önceki bir dönemde zaten bulunan validation/test ilanları — muhtemelen yeni id altında aynı daire. Bunları dışarıda bırakmak testi biraz zorlaştırır ama dürüst kılar.

**PLAN.md'den farklar**
- *Months on market model feature'ı değil.* Banka ilanda olmayan daireleri değerler; bu feature değerleme anında yoktur. Fiyat indirimleri için de aynısı geçerli. Analiz için tabloda duruyorlar.
- *Snapshot month feature değil;* trend, göreli target ve şehir fiyat seviyesi ile çözüldü.
- *POI density* = `poi_count` (veride POI koordinatı yok).
- Kira verisi 2023-11'de başlıyor; önceki aylar şehir için gözlenen ilk yield değerini kullanıyor.

**Reddedilen alternatifler**
- *Target = log(price), ay da feature:* tree'ler trendi gelecek aylara extrapolate edemez.
- *H3 hücreleri için one-hot encoding:* 2.454 seyrek kolon ve training'de hiç görülmemiş hücre için çözüm yok.
- *Leave-one-out target encoding:* o da leakage'sız, ama fold'lar daha kolay anlatılır ve test edilir.
- *Sadece latitude/longitude:* tree'ler koordinattan kesebilir, ama mahalle fiyat seviyesini tek sayıda vermek çok daha güçlü ve yorumlanabilir bir sinyal (test'te target ile korelasyon 0,55).

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Feature engineering | Öznitelik mühendisliği |
| Target encoding | Kategoriyi hedef ortalamasıyla kodlama |
| Out-of-fold (OOF) | Satırın kendi fold'u dışındaki veriden hesaplanan |
| Smoothing / shrinkage | Yumuşatma / büzme (küçük grupları genel ortalamaya çekme) |
| Hexagonal grid (H3) | Altıgen grid |
| Time-based split | Zamana göre bölme |
| Extrapolation | Görülen aralığın dışına tahmin |
| Concept drift | Zamanla ilişkinin/seviyenin kayması |
| Price index | Fiyat endeksi |
| Baseline price | Referans fiyat |
| One-hot encoding | Her kategori için ayrı 0/1 kolon |

### Interview questions

- Q: What is target encoding and what is its main risk?
  A: Replacing a category (here an H3 cell) with the average target of training rows in that category. The risk is leakage: a row's own target becomes part of its feature. I prevent it with out-of-fold encoding for training rows and training-only statistics for validation and test rows.
- Q: How do you know your target encoding does not leak?
  A: There is a test. It multiplies one training listing's price by five, rebuilds the features, and asserts that this listing's encoded features are unchanged while those of neighbours in other folds change.
- Q: Why smooth the cell averages?
  A: A cell with two listings has a very noisy mean. Smoothing takes a weighted average of the cell and its parent district; the more listings, the more weight on the cell. It also gives a sensible value to cells with no training data.
- Q: Why is your target not simply log(price)?
  A: Prices rose 9–26% during the sample. Tree models cannot predict above the range they were trained on, so with a time split they would undervalue every later month. I model the price relative to last month's city level, which is stable over time, and multiply the level back in afterwards.
- Q: Why last month's price level and not the current month's?
  A: The current month's median is computed from the very prices I am predicting, so it would leak. Last month's level is what a valuer really knows at valuation time.
- Q: You left "months on market" out of the model although the plan listed it. Why?
  A: The model is used to value collateral that is not for sale. A feature that exists only for active listings cannot be supplied at prediction time, so training on it would make the model unusable.
- Q: What does H3 give you that a postcode would not?
  A: Equal-sized cells everywhere, a clean parent–child hierarchy for fallback, and the same function in Python and JavaScript, so the browser app can compute the cell from a map click.

## Step 6 — Validation design and the hedonic baseline

### English

**What we built**
- `src/models/evaluate.py`: `compute_metrics()` — MAE, MAPE, MdAPE, PPE10, PPE20, bias, all on prices in PLN.
- `src/models/common.py`: load the three splits, convert a predicted target back to PLN, MLflow set-up.
- `src/models/train_baseline.py`: four runs logged to MLflow, a spatial cross-validation, and `docs/baseline_coefficients.md`.

**Validation design**
1. **Time split** (from step 5): train on 2023-08…2024-03, validate on 2024-04, test on 2024-05…06. The model is always judged on months after the ones it learned from — the bank's real situation.
2. **No repeated properties:** validation/test listings whose `property_key` was seen earlier are excluded.
3. **Spatial check:** inside the training period, whole districts (H3 resolution 7) are held out in 5 folds. This asks a different question: how good are we in an area with no training data?
4. **The test set is used once per model,** to report. Tuning decisions use the validation month.

**Results on the test months (25,099 listings)**

| Run | MAPE | MdAPE | PPE10 | PPE20 | Bias |
|---|---|---|---|---|---|
| `naive_city_level` (area × city price level, no model) | 16.25% | 13.92% | 37.3% | 66.5% | +0.76% |
| `hedonic_log_price` (regression on log price, no market level) | 13.34% | 11.63% | 43.4% | 77.1% | **−8.38%** |
| `hedonic` (regression on the relative target) | 12.25% | 10.15% | 49.4% | 81.3% | +1.71% |
| `hedonic_neighbourhood` (+ H3 neighbourhood level) | 11.18% | 9.14% | **53.9%** | 85.1% | +1.43% |

What the table says:
- **The drift problem is real.** The regression on log(price) values test flats 8.4% too low on average, because it only knows the price level of the training months. The relative target removes the bias (+1.7%) and adds 6 points of PPE10.
- **The neighbourhood feature is worth 4.5 points of PPE10** even in a linear model.
- **The baseline to beat is PPE10 = 53.9%.**
- Train (53.9%), validation (54.3%) and test (53.9%) PPE10 are almost identical: a linear model with about 70 coefficients on 55,000 rows does not overfit.

**Spatial cross-validation (unseen districts)**

| Model | MAPE | PPE10 |
|---|---|---|
| `hedonic` | 12.80% | 48.3% |
| `hedonic_neighbourhood` | 13.69% | 45.5% |

In a district with no training listings the neighbourhood feature has nothing to say (it falls back to the city level), and the model that relies on it does *worse* than the plain one. Lesson for the bank: valuations in areas with few comparable listings deserve less trust — which is exactly what the prediction intervals in step 8 should express.

**Reading the coefficients** (model `hedonic`, everything else equal)
- Balcony +1.8%, elevator +4.1%, security +2.7%, parking +0.6%, storage room −1.1%, top floor −1.9%.
- Condition: premium +5.0%, low −7.8% (vs unknown). Apartment building +7.9% vs block of flats.
- Built in the 2010s/2020s: +16–17% vs the 1970s.
- One km further from the centre: −3.5% in Kraków, −2.7% in Warsaw, positive in several smaller cities.

Compare with the raw EDA gaps: elevator "+27%" shrinks to +4%, storage room "−14%" to −1%. That is confounding being removed.

**Key code**

```python
# city-specific slope: the distance counts only in the column of the listing's own city
for city in cities:
    X[f"centre_km:{city}"] = rows["centre_distance_km"] * (rows["city"] == city)
```

```python
# one 0/1 column per category value, except the reference value
if value != REFERENCE[column]:
    X[f"{column}={value}"] = (rows[column] == value).astype(int)
```

A reference category is left out because otherwise the dummy columns of a group always sum to 1 and duplicate the intercept (the "dummy variable trap"); coefficients are then read relative to the reference.

**Why MLflow?** Every run stores its parameters and metrics in a local database (`mlflow.db`). `mlflow ui --backend-store-uri sqlite:///mlflow.db` shows a table of all runs, so results are comparable and nothing depends on my memory of "which version gave 54%".

**Alternatives rejected**
- *Random train/test split:* would mix future and past months; the −8.4% bias above would be invisible.
- *K-fold CV over time:* with 11 months a single forward split is simpler and matches how the model is used.
- *Ridge/Lasso:* with 55,000 rows and about 70 features, plain least squares is stable, and its coefficients are easier to defend.
- *Building the design matrix with a scikit-learn pipeline:* fewer lines, but the hand-built matrix makes every column name and its meaning visible.

### Türkçe

**Ne yaptık**
- `src/models/evaluate.py`: `compute_metrics()` — MAE, MAPE, MdAPE, PPE10, PPE20, bias; hepsi PLN fiyat üzerinden.
- `src/models/common.py`: üç split'i yükler, tahmin edilen target'ı PLN'ye çevirir, MLflow ayarını yapar.
- `src/models/train_baseline.py`: MLflow'a loglanan dört run, spatial cross-validation ve `docs/baseline_coefficients.md`.

**Validation tasarımı**
1. **Time split:** train 2023-08…2024-03, validation 2024-04, test 2024-05…06. Model her zaman öğrendiği aylardan sonraki aylarda değerlendirilir — bankanın gerçek durumu budur.
2. **Tekrarlanan mülk yok:** `property_key` değeri daha önce görülmüş validation/test ilanları hariç tutulur.
3. **Spatial check:** training dönemi içinde bütün semtler (H3 resolution 7) 5 fold halinde dışarıda bırakılır. Bu başka bir soruyu sorar: hiç training verisi olmayan bölgede ne kadar iyiyiz?
4. **Test seti model başına bir kez,** raporlamak için kullanılır. Tuning kararları validation ayına göre verilir.

**Test aylarındaki sonuçlar (25.099 ilan)**

| Run | MAPE | PPE10 | Bias |
|---|---|---|---|
| `naive_city_level` (model yok) | %16,25 | %37,3 | +%0,76 |
| `hedonic_log_price` | %13,34 | %43,4 | **−%8,38** |
| `hedonic` (göreli target) | %12,25 | %49,4 | +%1,71 |
| `hedonic_neighbourhood` | %11,18 | **%53,9** | +%1,43 |

- **Drift sorunu gerçek.** log(price) üzerindeki regresyon test dairelerini ortalama %8,4 düşük değerliyor, çünkü sadece training aylarının fiyat seviyesini biliyor. Göreli target bias'ı yok ediyor ve PPE10'a 6 puan ekliyor.
- **Neighbourhood feature'ı** lineer modelde bile 4,5 puan PPE10 kazandırıyor.
- **Geçilecek baseline: PPE10 = %53,9.**
- Train, validation ve test PPE10 neredeyse aynı: 55.000 satırda ~70 katsayılı lineer model overfit etmiyor.

**Spatial cross-validation (görülmemiş semtler):** `hedonic` PPE10 %48,3; `hedonic_neighbourhood` %45,5. Training ilanı olmayan semtte neighbourhood feature'ının söyleyeceği bir şey yok (şehir seviyesine düşüyor) ve ona güvenen model düz modelden *daha kötü*. Banka için ders: karşılaştırılabilir ilanı az olan bölgelerdeki değerlemelere daha az güvenilmeli — 8. adımdaki prediction interval'ların ifade etmesi gereken tam olarak bu.

**Katsayıları okumak** (`hedonic` modeli, diğer her şey sabitken)
- Balkon +%1,8, asansör +%4,1, güvenlik +%2,7, otopark +%0,6, depo −%1,1, en üst kat −%1,9.
- Condition: premium +%5,0, low −%7,8. Apartment building, block of flats'e göre +%7,9.
- 2010'lar/2020'lerde yapılanlar 1970'lere göre +%16–17.
- Merkezden bir km uzaklaşmak: Krakov'da −%3,5, Varşova'da −%2,7; bazı küçük şehirlerde pozitif.

EDA'daki ham farklarla karşılaştır: asansör "+%27" → +%4, depo "−%14" → −%1. Confounding'in temizlenmesi budur.

**Önemli kod**
- Şehre özel eğim: `centre_km:<city>` kolonu sadece o şehirdeki ilanlar için mesafeyi taşır, diğerlerinde 0'dır.
- Her kategori değeri için 0/1 kolon, *reference* değer hariç. Reference dışarıda bırakılmazsa dummy kolonların toplamı hep 1 olur ve intercept'i tekrarlar ("dummy variable trap"); katsayılar reference'a göre okunur.

**Neden MLflow?** Her run parametrelerini ve metriklerini yerel bir veritabanına (`mlflow.db`) yazar. `mlflow ui --backend-store-uri sqlite:///mlflow.db` tüm run'ları tablo halinde gösterir; "hangi versiyon %54 vermişti" sorusu hafızaya kalmaz.

**Reddedilen alternatifler**
- *Random split:* gelecek ve geçmiş ayları karıştırır; yukarıdaki −%8,4 bias görünmez olurdu.
- *Ridge/Lasso:* 55.000 satır ve ~70 feature ile düz least squares zaten stabil ve katsayıları savunmak daha kolay.
- *scikit-learn pipeline ile design matrix:* daha az satır, ama elle kurulan matriste her kolonun adı ve anlamı görünür.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Hedonic regression | Hedonik regresyon (fiyatı özelliklerin toplamı olarak modelleme) |
| Baseline model | Referans (karşılaştırma) modeli |
| Coefficient | Katsayı |
| Reference category | Referans kategori |
| Dummy variable | Kukla değişken (0/1) |
| MAPE / MdAPE | Ortalama / medyan mutlak yüzde hata |
| PPE10 | Gerçek fiyatın ±%10'u içindeki tahminlerin yüzdesi |
| Bias | Sistematik sapma |
| Overfitting | Aşırı öğrenme |
| Spatial cross-validation | Mekânsal çapraz doğrulama |
| Experiment tracking | Deney takibi |

### Interview questions

- Q: What is PPE10 and why do AVM people prefer it to RMSE?
  A: The share of valuations within ±10% of the actual price. It is easy to explain to risk managers, it is not dominated by a few luxury flats, and lenders set acceptance thresholds on it.
- Q: Your first regression was 8% too low on the test months. Why, and how did you fix it?
  A: It predicted log(price) and had only seen the price level of earlier months, while the market kept rising. I changed the target to the price relative to last month's city level, so the model learns the stable part and the market level is supplied from fresh data. The bias dropped to under 2%.
- Q: How do you interpret a coefficient of 0.018 on `has_balcony`?
  A: With a log target, exp(0.018) − 1 ≈ 1.8%: holding the other features fixed, listings with a balcony ask about 1.8% more. It is an association in asking prices, not a proven causal effect.
- Q: Why leave one category out when creating dummy variables?
  A: Otherwise the dummies of a group sum to one in every row and are perfectly collinear with the intercept, so the coefficients are not uniquely defined. The omitted category becomes the reference.
- Q: What did the spatial cross-validation teach you?
  A: That the neighbourhood feature helps a lot where we have data and hurts slightly where we have none. So accuracy depends on local data density, and the uncertainty estimate must reflect it.
- Q: Why keep a simple baseline at all if you will train LightGBM?
  A: It is the model a validator can read line by line, it shows how much the complex model really adds, and if the complex model were only slightly better, the bank should prefer the simple one.
- Q: How do you know the baseline does not overfit?
  A: PPE10 is 53.9% on train, 54.3% on validation and 53.9% on test.

## Step 7 — Random Forest and LightGBM with Optuna

### English

**What we built**
- `model_matrix()` in `src/models/common.py`: the numeric input table for tree models — 22 numbers, 10 booleans as 0/1, and 5 categories one-hot encoded with a **fixed** list of values (59 columns).
- `src/models/train_ml.py`: trains a Random Forest, tunes LightGBM with Optuna (40 trials), logs everything to MLflow, runs the spatial check, and prints the comparison with the baseline.

**Results on the test months**

| Model | MAPE | MdAPE | PPE10 | PPE20 | Bias | Train PPE10 |
|---|---|---|---|---|---|---|
| Hedonic baseline | 11.18% | 9.14% | 53.9% | 85.1% | +1.43% | 53.9% |
| Random Forest | 9.75% | 7.79% | 60.8% | 89.4% | +0.47% | 90.5% |
| **LightGBM** | **9.38%** | **7.55%** | **62.0%** | **90.6%** | −0.64% | 85.0% |

LightGBM beats the baseline by 8 points of PPE10 (the "done when" criterion). In unseen districts (spatial CV) it reaches 51.3% PPE10 against 45.5% for the baseline.

**How the two models work (one sentence each)**
- *Random Forest:* many deep decision trees, each trained on a random sample of rows and features; the prediction is their average. Averaging cancels the errors of single trees.
- *Gradient boosting (LightGBM):* trees are built one after another; each new tree predicts the errors that the previous trees still make, and a small fraction of it (the learning rate) is added.

Both find interactions on their own (for example "distance to centre matters in Kraków but not in Łódź"), which the linear model needed hand-made columns for.

**Tuning with Optuna**
Optuna proposes a set of hyper-parameters, we train on `train`, measure the error on `valid`, and Optuna uses the results so far to propose better candidates (TPE sampler, seed 42). Best values: `learning_rate` 0.048, `num_leaves` 58, `min_child_samples` 29, `subsample` 0.86, `colsample_bytree` 0.54, 1,495 trees.

*Early stopping* chooses the number of trees: training stops when the validation error has not improved for 100 rounds.

**A deliberate trade-off: model size**
A first search up to 255 leaves found a model with 62.4% PPE10 — but 38 MB. The app loads three such models in the browser. Limiting the search to 63 leaves and 1,500 rounds gives 62.0% at 8 MB. Giving up 0.4 points for a model that is five times smaller is the right trade for this project, and the code comment says so.

**Train 85% vs test 62% — is that overfitting?**
The training score of a boosted model is always far better than its test score, because the trees partly memorise the training rows; many listings in one new building are near-copies of each other. What matters is that validation (64.0%) and test (62.0%) are close to each other and well above the baseline. The validation month — not the training score — chose the settings.

**Why one-hot with a fixed list?**
LightGBM can handle categories natively, but the model will be exported to ONNX and rebuilt feature-by-feature in JavaScript. A plain numeric matrix with a fixed column order is the same in Python, ONNX and the browser. The categories are small (15 cities at most), so one-hot costs nothing.

**Key code**

```python
model.fit(X["train"], y["train"], eval_X=X["valid"], eval_y=y["valid"], eval_metric="l1",
          callbacks=[lgb.early_stopping(100, verbose=False)])
```

```python
def objective(trial):
    params = {"learning_rate": trial.suggest_float("learning_rate", 0.03, 0.10, log=True), ...}
    model = fit_lightgbm(X, y, params, settings)
    return mean_absolute_error_on_valid      # Optuna minimises this
```

**Alternatives rejected**
- *Grid search:* 6 parameters × 5 values = 15,625 trainings. Optuna finds a good region in 40.
- *XGBoost / CatBoost:* similar accuracy; LightGBM is fast, has quantile loss built in (step 8) and a maintained ONNX converter.
- *Tuning on the test set:* then the test score would no longer be an honest estimate.
- *Retraining on train + validation before testing:* a common final step, skipped to keep one clear rule — the model never sees data after March 2024.

### Türkçe

**Ne yaptık**
- `src/models/common.py` içinde `model_matrix()`: tree modelleri için sayısal girdi tablosu — 22 sayı, 0/1 olarak 10 boolean ve **sabit** değer listesiyle one-hot encode edilmiş 5 kategori (59 kolon).
- `src/models/train_ml.py`: Random Forest eğitir, LightGBM'i Optuna ile tune eder (40 trial), her şeyi MLflow'a loglar, spatial check'i çalıştırır ve baseline ile karşılaştırmayı yazdırır.

**Test aylarındaki sonuçlar**

| Model | MAPE | PPE10 | PPE20 | Bias |
|---|---|---|---|---|
| Hedonic baseline | %11,18 | %53,9 | %85,1 | +%1,43 |
| Random Forest | %9,75 | %60,8 | %89,4 | +%0,47 |
| **LightGBM** | **%9,38** | **%62,0** | **%90,6** | −%0,64 |

LightGBM baseline'ı PPE10'da 8 puan geçiyor ("done when" kriteri). Görülmemiş semtlerde (spatial CV) PPE10 %51,3; baseline %45,5.

**İki model nasıl çalışır**
- *Random Forest:* her biri satırların ve feature'ların rastgele bir örneğiyle eğitilen çok sayıda derin karar ağacı; tahmin bunların ortalamasıdır. Ortalama almak tek tek ağaçların hatalarını söndürür.
- *Gradient boosting (LightGBM):* ağaçlar sırayla kurulur; her yeni ağaç öncekilerin hâlâ yaptığı hatayı tahmin eder ve küçük bir kısmı (learning rate) eklenir.

İkisi de interaction'ları kendisi bulur (ör. "merkeze uzaklık Krakov'da önemli, Łódź'da değil"); lineer modelde bunun için elle kolon üretmiştik.

**Optuna ile tuning**
Optuna bir hyper-parameter seti önerir; `train` üzerinde eğitir, `valid` üzerinde hatayı ölçeriz; Optuna o ana kadarki sonuçlara bakıp daha iyi adaylar önerir (TPE sampler, seed 42). *Early stopping* ağaç sayısını seçer: validation hatası 100 tur boyunca iyileşmezse eğitim durur.

**Bilinçli bir trade-off: model boyutu**
255 leaf'e kadar yapılan ilk arama %62,4 PPE10 veren ama 38 MB olan bir model buldu. App bu modellerden üçünü browser'da yükleyecek. Aramayı 63 leaf ve 1.500 tur ile sınırlamak 8 MB'da %62,0 veriyor. Beş kat küçük model için 0,4 puandan vazgeçmek bu proje için doğru tercih.

**Train %85, test %62 — overfitting mi?**
Boosted modelin training skoru her zaman test skorundan çok iyidir, çünkü ağaçlar training satırlarını kısmen ezberler; aynı yeni binadaki ilanlar birbirinin neredeyse kopyasıdır. Önemli olan validation (%64,0) ile test'in (%62,0) birbirine yakın ve baseline'ın epey üstünde olması. Ayarları training skoru değil, validation ayı seçti.

**Neden sabit listeyle one-hot?**
LightGBM kategorileri kendisi işleyebilir, ama model ONNX'e export edilecek ve feature'lar JavaScript'te yeniden kurulacak. Kolon sırası sabit, düz sayısal bir matris Python'da, ONNX'te ve browser'da aynıdır.

**Reddedilen alternatifler**
- *Grid search:* 6 parametre × 5 değer = 15.625 eğitim. Optuna iyi bölgeyi 40 denemede buluyor.
- *XGBoost / CatBoost:* benzer doğruluk; LightGBM hızlı, quantile loss hazır (8. adım) ve ONNX converter'ı bakımlı.
- *Test seti üzerinde tuning:* o zaman test skoru dürüst bir tahmin olmaktan çıkar.
- *Test öncesi train + validation ile yeniden eğitim:* yaygın bir son adım; "model Mart 2024'ten sonraki veriyi hiç görmez" kuralı net kalsın diye yapılmadı.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Decision tree | Karar ağacı |
| Ensemble | Topluluk modeli (birçok modelin birleşimi) |
| Bagging | Rastgele örneklerle eğitilen modellerin ortalaması |
| Gradient boosting | Hataları sırayla düzelten ağaçlar |
| Hyper-parameter | Eğitimden önce seçilen ayar |
| Learning rate | Öğrenme oranı |
| Early stopping | Erken durdurma |
| Hyper-parameter tuning | Ayar arama |
| Trial | Deneme |
| Model size budget | Model boyutu bütçesi |

### Interview questions

- Q: What is the difference between Random Forest and gradient boosting?
  A: A forest trains many trees independently on random samples and averages them, which mainly reduces variance. Boosting trains trees in sequence, each one correcting the remaining error, which mainly reduces bias. Boosting usually wins on tabular data but needs more careful tuning.
- Q: How did you tune LightGBM without touching the test set?
  A: Optuna trained on the training months and minimised the error on the validation month, with early stopping on the same month. The test months were scored once, after the settings were fixed.
- Q: Your training PPE10 is 85% and the test PPE10 is 62%. Is the model overfitted?
  A: The gap shows memorisation of training rows, which is normal for boosting. Overfitting in the harmful sense would mean that a simpler model does better out of sample. It does not: validation and test are close, and both are 8–10 points above the linear baseline.
- Q: Why did you restrict the hyper-parameter search?
  A: Because the model has to run in a browser. The unrestricted best model was 38 MB for +0.4 points of PPE10; the restricted one is 8 MB. Deployment constraints are part of model selection.
- Q: Why does the tree model beat the hedonic regression by so much?
  A: It captures non-linear effects and interactions automatically — size, age and location effects that differ by city and neighbourhood — which a linear model needs to be told about one by one.
- Q: What does early stopping do?
  A: It watches the validation error while trees are added and stops when it has not improved for 100 rounds, then keeps the best number of trees. It prevents adding trees that only fit noise.

## Step 8 — Quantile models and prediction intervals

### English

**What we built**
- `src/models/train_quantile.py`: three LightGBM models with the quantile loss (10%, 50%, 90%), an interval calibration on the validation month, and `predictions_quantile.parquet` with `q10_price`, `predicted_price` (the median) and `q90_price` for every validation and test listing.
- `interval_metrics()` in `evaluate.py`: coverage and average width.

**Results**

| Split | Coverage before calibration | After | Average width | Below / above |
|---|---|---|---|---|
| validation | 72.6% | 80.0% | 31.1% of the median | 10.0% / 10.0% |
| **test** | 72.8% | **80.0%** | 31.7% of the median | 8.4% / 11.5% |

The "done when" criterion (test coverage between 75% and 85%) is met. The median model alone has a test PPE10 of 61.7%, practically the same as the point model from step 7 (62.0%).

In words: for a flat valued at 700,000 PLN the model typically says "between about 600,000 and 820,000 with 80% confidence".

**Why the bank needs an interval**
A single number hides risk. Two flats valued at 700,000 PLN are not the same collateral if one interval is ±8% and the other ±25%. A cautious lender can base the LTV on `q10` instead of the median.

**How a quantile model works**
A normal regression minimises squared error and learns the *mean*. A quantile model minimises the *pinball loss*: for the 10% quantile, predicting too high costs nine times more than predicting too low, so the model settles at the level that 10% of similar flats fall below.

**Why calibration was needed**
The raw interval covered only 72.6% of validation prices instead of 80%. That is typical: the models learn the spread of the training data too tightly. *Conformalized quantile regression* fixes it with one number:

```python
miss = np.maximum(lower - y_valid, y_valid - upper)   # > 0: outside the interval, by how much
delta = np.quantile(miss, 0.80)                       # widen both ends by this
```

Here `delta` = +0.0202 on the log scale: each end of the interval moves outwards by about 2% of the price. The method makes no assumption about the shape of the errors. It only assumes that future flats resemble the validation flats — which the test months then confirm (80.0%).

**Honest limits**
- Coverage is 80% *on average*. It is not guaranteed for every city or segment; step 9 checks this.
- The misses are not perfectly symmetric on test (8.4% below, 11.5% above): the market kept rising slightly after the validation month.
- The training coverage (91%) is meaningless — the models have seen those rows.

**Key code**

```python
lgb.LGBMRegressor(**params, objective="quantile", alpha=0.10)   # alpha = which quantile
```

```python
np.sort(raw, axis=1)   # three separate models can cross in rare rows; sorting restores q10 <= q50 <= q90
```

**Alternatives rejected**
- *Point prediction ± 1.28 × standard deviation of errors:* assumes normal errors with the same spread for every flat. Quantile models give wider intervals where prices are harder to predict.
- *Bootstrap ensembles:* dozens of models to train and to ship to the browser.
- *No calibration:* the interval would be labelled "80%" while covering 73%. A risk number that is wrong in the optimistic direction is the worst kind.

### Türkçe

**Ne yaptık**
- `src/models/train_quantile.py`: quantile loss ile üç LightGBM modeli (%10, %50, %90), validation ayı üzerinde interval calibration ve her validation/test ilanı için `q10_price`, `predicted_price` (medyan), `q90_price` içeren `predictions_quantile.parquet`.
- `evaluate.py` içinde `interval_metrics()`: coverage ve ortalama genişlik.

**Sonuçlar**

| Split | Calibration öncesi coverage | Sonrası | Ortalama genişlik |
|---|---|---|---|
| validation | %72,6 | %80,0 | medyanın %31,1'i |
| **test** | %72,8 | **%80,0** | medyanın %31,7'si |

"Done when" kriteri (test coverage %75–85) sağlandı. Medyan modelin test PPE10'u %61,7; 7. adımdaki point model (%62,0) ile pratikte aynı.

Yani 700.000 PLN değerlenen bir daire için model tipik olarak "%80 güvenle yaklaşık 600.000 ile 820.000 arasında" diyor.

**Banka neden interval ister**
Tek bir sayı riski gizler. İkisi de 700.000 PLN değerlenen iki daire, birinin aralığı ±%8 diğerininki ±%25 ise aynı teminat değildir. Temkinli bir banka LTV'yi medyan yerine `q10` üzerinden hesaplayabilir.

**Quantile model nasıl çalışır**
Normal regresyon squared error'ı minimize eder ve *ortalamayı* öğrenir. Quantile model *pinball loss*'u minimize eder: %10 quantile için fazla yüksek tahmin, fazla düşük tahminden dokuz kat pahalıdır; model, benzer dairelerin %10'unun altında kaldığı seviyeye oturur.

**Calibration neden gerekti**
Ham interval validation fiyatlarının %80'i yerine sadece %72,6'sını kapsıyordu. Bu tipiktir: modeller training verisinin yayılımını fazla dar öğrenir. *Conformalized quantile regression* bunu tek sayıyla düzeltir: her validation dairesi için gerçek değerin interval'ın ne kadar *dışında* kaldığı (`miss`) hesaplanır; bunların 80. percentile'ı (`delta`) kadar iki uç da genişletilir. Burada `delta` = +0,0202 (log ölçeğinde): her uç fiyatın yaklaşık %2'si kadar dışarı kayar. Yöntem hataların şekli hakkında varsayım yapmaz; sadece gelecekteki dairelerin validation dairelerine benzediğini varsayar — test ayları bunu doğruluyor (%80,0).

**Dürüst sınırlar**
- Coverage *ortalamada* %80. Her şehir ya da segment için garanti değil; 9. adım bunu kontrol ediyor.
- Test'te ıskalar tam simetrik değil (%8,4 altında, %11,5 üstünde): piyasa validation ayından sonra hafifçe yükselmeye devam etti.
- Training coverage'ı (%91) anlamsız — modeller o satırları görmüş.

**Önemli kod**
- `objective="quantile", alpha=0.10`: alpha hangi quantile'ın öğrenileceğini söyler.
- `np.sort(raw, axis=1)`: ayrı eğitilen üç model nadiren kesişebilir; sıralamak q10 ≤ q50 ≤ q90 sırasını geri getirir.

**Reddedilen alternatifler**
- *Point tahmin ± 1,28 × hata standart sapması:* her daire için aynı yayılımda normal dağılmış hata varsayar. Quantile modeller fiyatın zor tahmin edildiği yerde daha geniş aralık verir.
- *Bootstrap ensemble:* eğitilecek ve browser'a gönderilecek onlarca model.
- *Calibration yapmamak:* aralık "%80" etiketiyle %73 kapsardı. İyimser yönde yanlış bir risk sayısı en kötüsüdür.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Prediction interval | Tahmin aralığı |
| Quantile | Kantil (dağılımın belirli yüzdesinin altında kaldığı değer) |
| Quantile regression | Kantil regresyonu |
| Pinball loss | Kantil kayıp fonksiyonu |
| Coverage | Kapsama oranı (gerçek değerin aralık içinde kalma yüzdesi) |
| Calibration | Kalibrasyon |
| Conformal prediction | Konformal tahmin (dağılım varsayımı gerektirmeyen aralık yöntemi) |
| Interval width | Aralık genişliği |
| Quantile crossing | Kantillerin kesişmesi |

### Interview questions

- Q: What is the difference between a confidence interval and a prediction interval?
  A: A confidence interval describes uncertainty about an average (for example a coefficient). A prediction interval describes where a single new observation — one flat's price — is likely to fall; it is always wider.
- Q: How does quantile regression work?
  A: It replaces squared error with the pinball loss, which penalises over- and under-prediction asymmetrically. With weights 0.9 and 0.1 the minimum is at the 10% quantile of the conditional distribution.
- Q: Your raw 80% interval covered only 73%. What did you do?
  A: I calibrated it with conformalized quantile regression on the validation month: compute how far each actual value lies outside the interval, take the 80th percentile, and widen both ends by that amount. On the test months the coverage is then 80.0%.
- Q: Does 80% coverage hold for every flat?
  A: No. It is a marginal guarantee — on average over flats like those in the calibration data. Coverage can differ by city or price segment, so I report it per city in the evaluation.
- Q: How would a bank use the interval?
  A: As a conservatism lever: compute LTV on the lower bound for risk decisions, and send flats with a very wide interval to a human valuer instead of trusting the model.
- Q: Why can quantiles cross and how do you handle it?
  A: The three quantiles are separate models, so for a rare row the 10% prediction can exceed the 50% one. I sort the three predictions per row, a standard and harmless fix.

## Step 9 — Evaluation and error analysis

### English

**What we built**
- The report part of `src/models/evaluate.py`: it joins the test listings with every model's saved predictions and writes `docs/model_results.md` plus four charts in `docs/img/`.
- `notebooks/02_model_comparison.ipynb`: the same results as a guided tour, plus an error histogram and an interval-quality check.

**How the code is organised**
- `load_test_predictions()` — one table: test listings, their features, and one `pred_<model>` column per model.
- `add_segments()` — adds the groups for the error analysis (price segment, age group, area group, city size).
- `metrics_by_group(table, column)` — the same seven numbers for each group: MAPE, MdAPE, PPE10, bias, coverage, interval width. Every table in the report is one call of this function.

**What we learned about the model**

| Finding | Evidence (test months) |
|---|---|
| LightGBM is best | PPE10 62.0% vs 60.8% (RF) and 53.9% (baseline) |
| Luxury flats are undervalued | Top 5% by price: bias −9.1%, PPE10 44.0%, coverage only 70.1% |
| Cheap flats are slightly overvalued | Cheapest 20%: bias +2.7% |
| Pre-war buildings are hard | Before 1945: PPE10 48.5%; tenements 50.2% |
| Large flats are hard | Over 70 m²: PPE10 about 50% vs 65% for 35–50 m² |
| Small cities are *not* much worse | Small 58.5%, large 63.2% |
| Missing data costs accuracy | Build year not stated: PPE10 55.6% vs 63.2% |
| The interval is honest by city | Coverage 75.7%–84.5% in all 15 cities |
| The interval is informative | Median error rises from 5.5% (narrowest tenth) to 11.7% (widest tenth) |

**Why over-valuing cheap and under-valuing expensive flats is expected**
The model only sees listed attributes. Two flats with identical attributes but different finish have different prices; the model predicts something in between. So truly expensive flats are predicted too low and cheap ones too high — *regression to the mean*. It is a property of missing information, not a bug. For a bank it is the safer direction on expensive collateral.

**Why error analysis matters more than the headline number**
"PPE10 = 62%" says how good the model is on average. A risk manager needs to know *where it must not be trusted*. The answer here is concrete: luxury flats, pre-war buildings, flats over 70 m², and any valuation with a wide interval go to a human valuer.

**Key code**

```python
table["price_segment"] = pd.qcut(table["price"], [0, 0.2, 0.4, 0.6, 0.8, 0.95, 1.0], labels=[...])
```

`qcut` cuts by quantiles (equal shares of listings), `cut` by fixed borders (years, m²).

**Alternatives rejected**
- *Only an overall table:* hides the luxury bias completely (the overall bias is −0.6%).
- *R² as the main metric:* on a relative target it is hard to interpret; percentage errors are what users ask about.
- *Segments by predicted price instead of actual price:* useful in production (the actual price is unknown), but for diagnosing the model the actual price shows the bias more clearly. The interval-width check covers the production view.

### Türkçe

**Ne yaptık**
- `src/models/evaluate.py` dosyasının rapor kısmı: test ilanlarını her modelin kaydedilmiş tahminleriyle birleştirir, `docs/model_results.md` ve `docs/img/` içine dört grafik yazar.
- `notebooks/02_model_comparison.ipynb`: aynı sonuçlar adım adım; ek olarak hata histogramı ve interval kalite kontrolü.

**Kod nasıl düzenlendi**
- `load_test_predictions()` — tek tablo: test ilanları, feature'ları ve model başına bir `pred_<model>` kolonu.
- `add_segments()` — hata analizi grupları (fiyat segmenti, yaş grubu, alan grubu, şehir büyüklüğü).
- `metrics_by_group(table, column)` — her grup için aynı yedi sayı. Rapordaki her tablo bu fonksiyonun tek bir çağrısıdır.

**Model hakkında öğrendiklerimiz**

| Bulgu | Kanıt (test ayları) |
|---|---|
| En iyi model LightGBM | PPE10 %62,0; RF %60,8; baseline %53,9 |
| Lüks daireler düşük değerleniyor | Fiyata göre üst %5: bias −%9,1, PPE10 %44,0, coverage sadece %70,1 |
| Ucuz daireler biraz yüksek değerleniyor | En ucuz %20: bias +%2,7 |
| Savaş öncesi binalar zor | 1945 öncesi: PPE10 %48,5; tenement %50,2 |
| Büyük daireler zor | 70 m² üstü: PPE10 ~%50; 35–50 m² için %65 |
| Küçük şehirler çok daha kötü *değil* | Küçük %58,5, büyük %63,2 |
| Eksik veri doğruluğu düşürüyor | Yapım yılı yazılmamış: PPE10 %55,6 (yazılmış: %63,2) |
| Interval şehir bazında dürüst | 15 şehrin hepsinde coverage %75,7–84,5 |
| Interval bilgi taşıyor | Medyan hata en dar onda birde %5,5, en geniş onda birde %11,7 |

**Ucuzun yüksek, pahalının düşük değerlenmesi neden beklenir**
Model sadece ilandaki özellikleri görür. Özellikleri aynı ama iç tasarımı farklı iki dairenin fiyatı farklıdır; model ikisinin arasında bir değer tahmin eder. Bu yüzden gerçekten pahalı daireler düşük, ucuzlar yüksek tahmin edilir — *regression to the mean*. Bu bir bug değil, eksik bilginin sonucudur. Banka için pahalı teminatta bu daha güvenli yöndür.

**Hata analizi neden başlık sayısından önemli**
"PPE10 = %62" modelin ortalamada ne kadar iyi olduğunu söyler. Risk yöneticisi modelin *nerede güvenilmemesi gerektiğini* bilmek ister. Buradaki cevap somut: lüks daireler, savaş öncesi binalar, 70 m² üstü daireler ve geniş interval'lı her değerleme uzman değerleyiciye gider.

**Önemli kod**
`qcut` quantile'lara göre (eşit ilan payları), `cut` sabit sınırlara göre (yıl, m²) böler.

**Reddedilen alternatifler**
- *Sadece genel tablo:* lüks bias'ını tamamen gizler (genel bias −%0,6).
- *Ana metrik olarak R²:* göreli target üzerinde yorumlaması zor; kullanıcıların sorduğu yüzde hatadır.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Error analysis | Hata analizi |
| Segment | Alt grup |
| Regression to the mean | Ortalamaya dönüş |
| Undervaluation / overvaluation | Düşük / yüksek değerleme |
| Luxury segment | Lüks segment |
| Human valuer (appraiser) | Uzman değerleyici (ekspertiz) |
| Headline metric | Başlık metriği |

### Interview questions

- Q: Where does your model perform worst, and what would you do about it?
  A: Luxury flats (bias −9%, PPE10 44%), pre-war buildings and flats above 70 m². In production I would route these, and any valuation with a wide interval, to a human valuer. To improve the model I would need data on finish and condition, for example from listing text or photos.
- Q: Why does the model undervalue expensive flats?
  A: Regression to the mean. Price differences caused by things not in the data cannot be predicted, so predictions are pulled towards the typical price for the listed attributes.
- Q: The overall bias is −0.6%. Is the model unbiased?
  A: On average yes, but the average hides opposite errors: +2.7% for the cheapest fifth and −9.1% for the top 5%. That is why I report metrics by segment.
- Q: How do you know your prediction interval is useful and not just correct on average?
  A: I grouped test flats by interval width. The median error grows steadily from 5.5% in the narrowest tenth to 11.7% in the widest, so a wide interval really flags a hard valuation.
- Q: Why are small cities not much worse than Warsaw?
  A: The target is relative to each city's own price level, and neighbourhood encodings fall back to district and city averages, so a city with few listings still gets a sensible level.

## Step 10 — Explainability with SHAP

### English

**What we built**
`src/models/explain.py` explains the median (q50) LightGBM model on 5,000 test listings and writes:
- `docs/explainability.md` with global importance, dependence plots and three example flats,
- three charts in `docs/img/`,
- `data/processed/shap_examples.json`: global importance and 20 per-flat explanations for the app.

**What SHAP does**
For one flat, SHAP splits the prediction into a sum:

```
prediction = base value + contribution(area) + contribution(neighbourhood) + ...
```

The base value is the model's average prediction. Each contribution says how much that feature moved *this* flat's valuation. The values come from game theory (Shapley values): a feature's contribution is its average effect over all orders in which features could be "revealed" to the model. For tree models `TreeExplainer` computes them exactly and fast.

Because our target is a log ratio, contributions convert to percentages: `exp(0.05) − 1 ≈ +5%`.

The script checks the defining property on every row: base value + all contributions = the model's prediction (maximum difference 9e-15).

**What the model relies on** (average size of the effect on the price)

| Group | Effect | | Feature | Effect |
|---|---|---|---|---|
| Location | 8.6% | | Building age | 5.6% |
| Building | 6.9% | | Neighbourhood price level | 5.1% |
| Size | 5.6% | | Area | 4.0% |
| Condition and amenities | 2.7% | | City rental yield | 2.3% |
| Surroundings | 2.1% | | Condition | 1.7% |
| Floor | 0.6% | | Distance to centre | 1.6% |

**What the dependence plots show**
- *Neighbourhood price level:* almost a straight line from −15% to +25% — the target encoding from step 5 works as intended.
- *Area:* small flats are worth up to 20% more per m² than the typical flat, large ones 5–15% less.
- *Building age:* new buildings (under 15 years) +5 to +15%; from about 25 years on, a flat −5%. This is the non-linear age effect seen in the EDA, learned without decade buckets.
- *Distance to centre:* a gentle slope from about +3% to −6%.

**One-hot columns are added up**
The model has 15 `city=...` columns. Their SHAP values are summed into one "City" value. This is valid because SHAP values are additive. A test checks that the total per flat is unchanged and that every model feature belongs to exactly one display group.

**A caution about correlated features**
City rental yield ranks fourth, but it has one value per city and month, so the model partly uses it as a label for "which city, which month". SHAP tells us what *the model* uses, not what causes prices. With correlated features the credit is shared between them in ways that are not unique.

**How the app will explain a valuation**
TreeSHAP cannot run inside ONNX in the browser. The app therefore shows (1) these exact SHAP results for example flats and the global ranking, and (2) for a user's own flat a *what-if* chart: each group of inputs is replaced by typical values and the model is run again; the change in price is that group's effect. It answers the same question with a method that needs only the model itself.

**Alternatives rejected**
- *LightGBM's built-in feature importance (split counts or gain):* global only, no direction, and biased towards features with many possible split points.
- *Permutation importance:* also global only.
- *LIME:* local, but based on random sampling and a surrogate model; results change from run to run. TreeSHAP is exact for trees.
- *Coefficients of the linear baseline:* fine for the baseline (step 6), but they do not describe the model that is actually used.

### Türkçe

**Ne yaptık**
`src/models/explain.py`, medyan (q50) LightGBM modelini 5.000 test ilanı üzerinde açıklar ve şunları yazar: `docs/explainability.md` (global importance, dependence plot'lar, üç örnek daire), `docs/img/` içine üç grafik ve app için `data/processed/shap_examples.json` (global importance + 20 daire bazlı açıklama).

**SHAP ne yapar**
Tek bir daire için tahmini bir toplama böler: `tahmin = base value + katkı(alan) + katkı(mahalle) + ...`. Base value modelin ortalama tahminidir. Her katkı, o feature'ın *bu* dairenin değerlemesini ne kadar oynattığını söyler. Değerler oyun teorisinden gelir (Shapley value): bir feature'ın katkısı, feature'ların modele "açılabileceği" tüm sıralar üzerindeki ortalama etkisidir. Tree modelleri için `TreeExplainer` bunu tam ve hızlı hesaplar.

Target log oranı olduğu için katkılar yüzdeye çevrilir: `exp(0,05) − 1 ≈ +%5`.

Script her satırda tanımlayıcı özelliği kontrol eder: base value + tüm katkılar = model tahmini.

**Model neye dayanıyor** (fiyat üzerindeki ortalama etki büyüklüğü)
Location %8,6 · Building %6,9 · Size %5,6 · Condition and amenities %2,7 · Surroundings %2,1 · Floor %0,6. Feature bazında: building age %5,6, neighbourhood price level %5,1, area %4,0.

**Dependence plot'lar ne gösteriyor**
- *Neighbourhood price level:* −%15'ten +%25'e neredeyse düz bir çizgi — 5. adımdaki target encoding tasarlandığı gibi çalışıyor.
- *Area:* küçük daireler tipik daireye göre m² başına %20'ye kadar daha değerli, büyükler %5–15 daha az.
- *Building age:* yeni binalar (15 yaş altı) +%5 ile +%15; yaklaşık 25 yaştan sonra sabit −%5. EDA'da görülen doğrusal olmayan yaş etkisi, decade bucket'ları olmadan öğrenilmiş.
- *Distance to centre:* yaklaşık +%3'ten −%6'ya hafif bir eğim.

**One-hot kolonlar toplanır**
Modelde 15 adet `city=...` kolonu var. SHAP değerleri tek bir "City" değerinde toplanır. SHAP değerleri additive olduğu için bu geçerlidir; bir test daire başına toplamın değişmediğini ve her model feature'ının tam bir gruba ait olduğunu kontrol eder.

**Korelasyonlu feature'lar hakkında uyarı**
City rental yield dördüncü sırada, ama şehir ve ay başına tek değeri var; model onu kısmen "hangi şehir, hangi ay" etiketi olarak kullanıyor. SHAP bize fiyatlara neyin *sebep olduğunu* değil, *modelin* neyi kullandığını söyler.

**App bir değerlemeyi nasıl açıklayacak**
TreeSHAP browser'da ONNX içinde çalışamaz. App bu yüzden (1) örnek daireler için bu gerçek SHAP sonuçlarını ve global sıralamayı, (2) kullanıcının kendi dairesi için bir *what-if* grafiği gösterecek: her girdi grubu tipik değerlerle değiştirilip model yeniden çalıştırılır; fiyattaki değişim o grubun etkisidir.

**Reddedilen alternatifler**
- *LightGBM'in kendi feature importance'ı:* sadece global, yön bilgisi yok.
- *Permutation importance:* yine sadece global.
- *LIME:* local, ama rastgele örneklemeye dayanır; sonuçlar çalıştırmadan çalıştırmaya değişir. TreeSHAP tree'ler için tamdır.

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Explainability / interpretability | Açıklanabilirlik / yorumlanabilirlik |
| Shapley value | Shapley değeri (oyun teorisinden adil pay) |
| Contribution | Katkı |
| Base value | Temel değer (ortalama tahmin) |
| Global vs local explanation | Model geneli / tek tahmin açıklaması |
| Dependence plot | Bağımlılık grafiği |
| Additivity | Toplanabilirlik |
| What-if analysis | Senaryo ("öyle olsaydı") analizi |

### Interview questions

- Q: What is a SHAP value?
  A: The contribution of one feature to one prediction, such that the model's average prediction plus all contributions equals the prediction. It is the feature's average marginal effect over all possible orders of adding features.
- Q: Why is explainability needed for a collateral model?
  A: A bank must be able to justify a valuation to a customer, an auditor and the supervisor, and model validators need to see that the model relies on sensible drivers (location, size, age) and not on artefacts.
- Q: Does a large SHAP value mean the feature causes higher prices?
  A: No. SHAP describes the model, not the world. Correlated features share credit; here the city rental yield partly stands in for city and month.
- Q: How did you handle one-hot encoded categories in SHAP?
  A: I summed the SHAP values of all columns of the same original feature. Additivity makes this exact, and a test checks that totals do not change.
- Q: How do you know your SHAP values are right?
  A: The script asserts that base value plus contributions reproduces the model output for all 5,000 explained rows, to within 1e-4.
- Q: What did SHAP confirm from the EDA?
  A: The non-linear age effect (new buildings +5 to +15%, older ones a flat −5%), the premium per m² for small flats, and the strong, almost linear effect of the neighbourhood price level.

## Step 11 — Mortgage book and stress test

### English

**What we built**
- `src/portfolio/build_mortgage_book.py`: 5,000 loans. The collateral is **real** (sampled listings), the loans are **synthetic**. Output: `data/processed/mortgage_book.parquet`.
- `src/portfolio/stress_test.py`: price-shock scenarios, negotiation-discount sensitivity, a conservative (q10) view and a per-city breakdown → `docs/stress_test.md` and `stress_results.json`.
- `notebooks/03_stress_test.ipynb`: the same analysis with charts and comments.

**How the book is built**
1. *Collateral:* listings first seen between 2023-08 and 2024-03 that were still listed after March 2024. They come "from earlier months", and the model never trained on them (their valuation month lies in the validation/test period), so the revaluation is out-of-sample. 8,856 qualify; 5,000 are sampled with seed 42.
2. *Loans:* origination month = first-seen month; origination value = first asking price; origination LTV from a triangular distribution (50%–90%, most likely 80%); annuity loan at 7.5% over 20, 25 or 30 years.
3. *Balance today* (2024-06) from the annuity formula.
4. *Value today:* the AVM (q10, median, q90) with June 2024 market inputs.

**The annuity balance**

```python
r = annual_rate / 12
balance = loan * ((1 + r)**n - (1 + r)**k) / ((1 + r)**n - 1)    # n = term, k = payments made
```

A test compares this formula with a month-by-month schedule (add interest, subtract the instalment).

**The stress test**

```python
stressed_value = avm_value * (1 - negotiation_discount) * (1 + price_shock)
ltv            = outstanding_balance / stressed_value
shortfall      = max(0, outstanding_balance - stressed_value)
```

**Results** (exposure 3.04 bn PLN, AVM median value, no discount)

| Price shock | Portfolio LTV | Loans > 80% LTV | Loans > 100% LTV | Shortfall |
|---|---|---|---|---|
| none | 74.0% | 30.0% | 152 | 13 m PLN |
| −10% | 82.2% | 53.8% | 556 | 41 m PLN |
| **−15%** | 87.1% | **66.1%** | 936 | 71 m PLN |
| −20% | 92.5% | 77.9% | 1,498 | 121 m PLN |
| −30% | 105.7% | 92.5% | 2,989 | 304 m PLN |

**What to take away**
- *Shortfall is convex.* Doubling the shock from 15% to 30% multiplies the shortfall by four: more loans cross 100% and the gap on each grows.
- *The negotiation discount is a second shock.* A 5% discount moves "loans above 80% LTV" from 30.0% to 41.5% before any stress — exactly like a 5% price fall.
- *Valuing at q10* is roughly a 15% haircut: 63.6% of loans above 80% LTV with no shock.
- *Why 152 loans are above 100% LTV with no shock at all:* the bank lent against the asking price; the AVM values some of those flats well below it. That is model disagreement, not a market move — and the reason to look at intervals.
- *Shortfall ≠ expected loss.* A loss also needs the borrower to default. Shortfall is the uncovered amount if all such borrowers defaulted (loss given default at 100% default rate, before costs).

**Honest limits**
- The book is very young (0–10 months), so there is almost no amortisation and LTVs are high. A real book has many old, well-amortised loans.
- The collateral pool is flats that stayed on the market for months — likelier to be overpriced. This is conservative for the bank's view.
- One uniform shock for all cities. Real downturns differ by city and segment.

**Alternatives rejected**
- *Sampling collateral from training listings:* the model has seen their prices, so the revaluation would look more accurate than it is.
- *Simulating defaults (PD) as well:* outside the project scope, which is collateral value. The output here is what a credit-risk model would take as an input (LTV → LGD).
- *Linear amortisation:* Polish mortgages are mostly annuity loans (equal instalments).

### Türkçe

**Ne yaptık**
- `src/portfolio/build_mortgage_book.py`: 5.000 kredi. Teminatlar **gerçek** (örneklenen ilanlar), krediler **sentetik**.
- `src/portfolio/stress_test.py`: fiyat şoku senaryoları, negotiation discount duyarlılığı, temkinli (q10) görünüm ve şehir kırılımı → `docs/stress_test.md`.
- `notebooks/03_stress_test.ipynb`: aynı analiz, grafikler ve yorumlarla.

**Book nasıl kuruldu**
1. *Teminat:* 2023-08 ile 2024-03 arasında ilk kez görülen ve Mart 2024'ten sonra hâlâ ilanda olan daireler. "Önceki aylardan" geliyorlar ve model onlarla hiç eğitilmedi (valuation month'ları validation/test döneminde); yani yeniden değerleme out-of-sample. 8.856 ilan uygun; seed 42 ile 5.000'i seçildi.
2. *Krediler:* origination ayı = ilk görülme ayı; origination değeri = ilk ilan fiyatı; origination LTV triangular dağılımdan (%50–90, en olası %80); 20, 25 ya da 30 yıl vadeli, %7,5 faizli annuity kredi.
3. *Bugünkü bakiye* (2024-06) annuity formülünden.
4. *Bugünkü değer:* Haziran 2024 piyasa girdileriyle AVM (q10, medyan, q90).

**Stres testi**
`stressed_value = avm_value × (1 − negotiation_discount) × (1 + price_shock)`, `LTV = bakiye / stressed_value`, `shortfall = max(0, bakiye − stressed_value)`.

**Sonuçlar** (exposure 3,04 milyar PLN)

| Fiyat şoku | Portföy LTV | LTV > %80 | LTV > %100 | Shortfall |
|---|---|---|---|---|
| yok | %74,0 | %30,0 | 152 | 13 m PLN |
| −%10 | %82,2 | %53,8 | 556 | 41 m PLN |
| **−%15** | %87,1 | **%66,1** | 936 | 71 m PLN |
| −%30 | %105,7 | %92,5 | 2.989 | 304 m PLN |

**Çıkarılacak dersler**
- *Shortfall convex.* Şoku %15'ten %30'a ikiye katlamak shortfall'u dört katına çıkarıyor: daha fazla kredi %100'ü geçiyor ve her birindeki açık büyüyor.
- *Negotiation discount ikinci bir şoktur.* %5 discount, hiçbir stres olmadan "LTV > %80" oranını %30,0'dan %41,5'e taşıyor — tıpkı %5 fiyat düşüşü gibi.
- *q10 ile değerleme* kabaca %15 haircut demek: şok yokken kredilerin %63,6'sı %80 LTV üstünde.
- *Şok yokken neden 152 kredi %100 LTV üstünde:* banka ilan fiyatına göre kredi verdi; AVM bu dairelerin bir kısmını bunun epey altında değerliyor. Bu piyasa hareketi değil, model farkı — interval'a bakmanın sebebi.
- *Shortfall ≠ expected loss.* Zarar için borçlunun temerrüde düşmesi de gerekir.

**Dürüst sınırlar**
- Book çok genç (0–10 ay); neredeyse hiç amortisation yok ve LTV'ler yüksek. Gerçek bir book'ta eski, iyi ödenmiş çok kredi olur.
- Teminat havuzu aylarca ilanda kalmış daireler — fiyatı yüksek olma ihtimali daha fazla. Banka açısından temkinli taraf.
- Tüm şehirlere aynı şok. Gerçek düşüşler şehre ve segmente göre farklıdır.

**Reddedilen alternatifler**
- *Teminatı training ilanlarından seçmek:* model fiyatlarını görmüş olurdu; yeniden değerleme olduğundan iyi görünürdü.
- *Default (PD) simülasyonu:* proje kapsamı teminat değeri. Buradaki çıktı bir credit risk modelinin girdisidir (LTV → LGD).

### Glossary (EN → TR)

| Term | Türkçe |
|---|---|
| Mortgage book | Konut kredisi portföyü |
| Loan-to-value (LTV) | Kredi / teminat değeri oranı |
| Origination | Kredinin verilmesi (açılış) |
| Outstanding balance | Kalan anapara bakiyesi |
| Annuity loan | Eşit taksitli kredi |
| Amortisation | Anaparanın geri ödenmesi (itfa) |
| Exposure | Risk tutarı |
| Stress test | Stres testi |
| Price shock | Fiyat şoku |
| Collateral shortfall | Teminat açığı |
| Haircut | Değer kesintisi |
| Negotiation discount | Pazarlık indirimi |
| LGD / PD | Temerrüt halinde kayıp / temerrüt olasılığı |

### Interview questions

- Q: What is LTV and why does the bank track it?
  A: Outstanding loan divided by the current value of the collateral. It measures how much of the loan the flat would cover if the borrower defaulted. Above 80% is treated as high risk; above 100% the loan is under-collateralised.
- Q: Your headline result?
  A: Today 30% of loans are above 80% LTV. A 15% fall in prices raises that to 66% and puts 936 of 5,000 loans above 100% LTV, with a collateral shortfall of 71 million PLN on a 3.0 billion book.
- Q: Why does the shortfall grow faster than the shock?
  A: It is the sum of max(0, balance − value). A deeper shock both adds new loans above 100% and enlarges the gap on those already there, so the function is convex.
- Q: Is the shortfall your expected loss?
  A: No. Expected loss = PD × LGD × exposure. The shortfall is the collateral gap; it becomes a loss only for borrowers who default. It is an input to LGD.
- Q: How did you deal with asking prices in the stress test?
  A: With a negotiation discount applied to every AVM value, 0% by default and 3–8% as sensitivity. A 5% discount is arithmetically the same as a 5% shock, and it applies in every scenario.
- Q: Which parts of the book are real and which are synthetic?
  A: The flats, their attributes and prices are real listings. Loan amounts, LTVs, rates and terms are simulated from stated assumptions. The results show the method, not the risk of a real bank.
- Q: Why did you pick collateral the model had not trained on?
  A: Otherwise the model would be valuing flats whose prices it has memorised, and the LTV distribution would look tighter than it would be in real use.

---

## Step 12 — Monitoring (drift and performance)

### English

**What we built**
- `sql/40_monitoring.sql`: model error per month (and per month × city) on months after training.
- `src/monitoring/drift.py`: PSI per key feature and month, the retrain rule, a chart → `docs/monitoring.md`, `docs/img/monitoring.png`, `data/processed/monitoring.json` (for the web app).
- `tests/test_monitoring.py`: PSI on known values, and the three cases of the rule.

**Two different questions**
1. *Has the input data changed?* → **PSI** (Population Stability Index). We do not need the true price for this, so it works the same day new data arrives.
2. *Is the model still accurate?* → PPE10 / MAPE / bias / interval coverage per month. This needs the true price, so in a real bank it arrives late (after the sale).

**How PSI works**
- Cut the training values of a feature into 10 bins holding 10% each (deciles). Count what share of the new month falls in each bin.
- `PSI = Σ (actual − expected) × ln(actual / expected)`. Both factors have the same sign, so every bin adds a positive number. 0 = identical.
- Rule of thumb used in banks: < 0.10 stable, 0.10–0.25 watch, > 0.25 significant shift.
- For text columns (city, building type) each category is a bin. Empty bins are floored at 0.0001 so `ln` is defined.

**The rule** (thresholds in `config/settings.yaml`): retrain recommended if any key feature has PSI > 0.25 in a month after training, **or** PPE10 fell by more than 5 points since the first month after training (2024-04).

**Results**
- Status: **no retrain needed**. Largest PSI after training is 0.022 (`city`). PPE10: 63.2% (2024-04) → 62.8% → 61.4% (2024-06), a fall of 1.8 points. Bias moves from +0.1% to −1.0%: the model slowly falls behind a rising market, which is the first thing to watch.
- Interval coverage stays at 79.5–80.2%, so the calibration holds.

**Two things the real data taught us**
- **PSI found a data problem.** `city` has PSI 0.51 in 2024-02 — a *training* month. Reason: Łódź has **zero** listings in the 2024-02 snapshot (500–750 in other months). The source file is incomplete for that month. The rule ignores it because it only looks at months after training, but in production this check would have caught a broken data feed.
- **`price_level_prev` must not be monitored with PSI.** Its PSI is 2–3 in every month, because it is the city price level and prices rise each month: a new month always lands in the top bins. This is a feature that moves *by design*; the relative target already handles it. A blind PSI rule would call for a retrain every single month. Lesson: choose monitored features by thinking, not by listing every column.

**Limits**
- Only three months after training, so "the trend" is three points.
- The reference for PPE10 is the first month after training, not a long history.
- 2024-06 has three times more listings (last snapshot: everything still on the market is valued there), so months are not perfectly comparable.

### Türkçe

**Ne yaptık**
- `sql/40_monitoring.sql`: eğitimden sonraki aylarda aylık (ve ay × şehir) model hatası.
- `src/monitoring/drift.py`: her ana özellik ve ay için PSI, yeniden eğitim kuralı, grafik → `docs/monitoring.md`, `monitoring.json` (web uygulaması için).
- `tests/test_monitoring.py`: bilinen değerlerle PSI ve kuralın üç durumu.

**İki ayrı soru**
1. *Girdi verisi değişti mi?* → **PSI**. Gerçek fiyat gerekmez; yeni veri geldiği gün hesaplanır.
2. *Model hâlâ doğru mu?* → Aylık PPE10 / MAPE / bias / aralık kapsaması. Gerçek fiyat gerekir; gerçek bankada geç gelir (satıştan sonra).

**PSI nasıl çalışır**
- Bir özelliğin eğitim değerlerini her biri %10 içeren 10 kutuya böl (desil). Yeni ayın her kutuya düşen payını say.
- `PSI = Σ (gerçek − beklenen) × ln(gerçek / beklenen)`. İki çarpanın işareti aynıdır, her kutu pozitif katkı verir. 0 = aynı dağılım.
- Bankalardaki pratik kural: < 0,10 stabil, 0,10–0,25 izle, > 0,25 anlamlı kayma.
- Metin sütunlarında (şehir, bina tipi) her kategori bir kutudur. Boş kutular 0,0001'e yükseltilir ki `ln` tanımlı olsun.

**Kural** (eşikler `config/settings.yaml` içinde): eğitimden sonraki bir ayda herhangi bir ana özelliğin PSI'ı > 0,25 ise **veya** PPE10 eğitimden sonraki ilk aya (2024-04) göre 5 puandan fazla düştüyse "yeniden eğitim önerilir".

**Sonuçlar**
- Durum: **yeniden eğitim gerekmiyor**. Eğitim sonrası en büyük PSI 0,022 (`city`). PPE10: %63,2 → %62,8 → %61,4, yani 1,8 puan düşüş. Bias +%0,1'den −%1,0'a kayıyor: model yükselen piyasanın yavaşça gerisinde kalıyor; ilk izlenecek şey bu.
- Aralık kapsaması %79,5–80,2 arasında; kalibrasyon tutuyor.

**Gerçek verinin öğrettiği iki şey**
- **PSI bir veri hatası buldu.** `city` için 2024-02'de PSI 0,51 — bu bir *eğitim* ayı. Sebep: 2024-02 dosyasında Łódź için **sıfır** ilan var (diğer aylarda 500–750). Kaynak dosya o ay eksik. Kural bunu yok sayıyor çünkü yalnızca eğitim sonrası aylara bakıyor; ama canlı sistemde bu kontrol bozuk bir veri akışını yakalardı.
- **`price_level_prev` PSI ile izlenmemeli.** Her ay PSI'ı 2–3 çıkıyor, çünkü bu şehir fiyat seviyesi ve fiyatlar her ay artıyor: yeni ay hep en üst kutulara düşüyor. Bu özellik *tasarım gereği* hareket eder; göreli hedef bunu zaten karşılıyor. Kör bir PSI kuralı her ay yeniden eğitim isterdi. Ders: izlenecek özellikleri düşünerek seç, bütün sütunları listeleme.

**Sınırlar**
- Eğitimden sonra yalnızca üç ay var; "trend" üç noktadan ibaret.
- PPE10 referansı uzun bir geçmiş değil, eğitim sonrası ilk ay.
- 2024-06'da üç kat fazla ilan var (son dosya: hâlâ piyasada olan her şey orada değerleniyor), aylar tam karşılaştırılabilir değil.

### Glossary (EN → TR)

| English | Türkçe | Short meaning |
|---|---|---|
| data drift | veri kayması | The input data distribution changes over time |
| concept drift | kavram kayması | The relation between inputs and price changes |
| PSI (Population Stability Index) | popülasyon kararlılık endeksi | One number for how much a distribution moved |
| decile | desil | One of 10 equal-sized groups of sorted values |
| reference period | referans dönem | The period new data is compared with |
| threshold | eşik | The level where a rule fires |
| retraining | yeniden eğitim | Fitting the model again on newer data |
| model monitoring | model izleme | Regular checks on a model in use |
| ground truth | gerçek değer | The true outcome, known later |
| alert | alarm | A signal that a check failed |

### Interview questions

1. **What is PSI and how do you read it?** — It compares a feature's distribution now with a reference period, bin by bin: Σ (actual − expected) × ln(actual/expected). Below 0.10 stable, 0.10–0.25 watch, above 0.25 a significant shift.
2. **What is the difference between data drift and concept drift?** — Data drift: the inputs change (other flats come to market). Concept drift: the relation changes (the same flat is now worth more). PSI sees the first; only error metrics on new true prices see the second.
3. **Why monitor drift if you can just measure the error?** — The true value arrives late (a sale takes months). Input drift is visible immediately, so it is an early warning.
4. **Your PSI for one feature is 2.3 every month. Do you retrain?** — Not before looking. Here it was the city price level, which rises every month by design. I removed it from the PSI list and monitor the model error and bias instead.
5. **Did monitoring find anything real?** — Yes: PSI 0.51 on `city` in February 2024, because Łódź is missing from that source file. A data-feed problem, not a model problem.
6. **How do you choose the retrain rule's thresholds?** — Start from the usual PSI levels and a business tolerance for accuracy (5 PPE10 points), then compare with normal month-to-month variation — here stable features stay below 0.02, so 0.25 is far outside noise.

---

## Step 13 — ONNX export and data for the web app

### English

**What we built**
- `src/models/export_onnx.py`: converts the three quantile models (q10, q50, q90) to ONNX files in `app/public/models/` and checks them against Python.
- `src/export/app_data.py`: writes the JSON files in `app/public/data/` that the web app reads.
- `tests/test_export.py`.

**Why ONNX**
- The app has no server (GitHub Pages only serves files). So the model itself must run in the browser. ONNX is a model file format that `onnxruntime-web` can run in JavaScript.
- The trees are copied exactly, so the result is the same: largest price difference on 25,099 test flats is **0.0001%** (limit: 0.5%). The tiny difference is float32 rounding.
- Sizes: q10 2.1 MB, q50 6.5 MB (1,500 trees), q90 2.1 MB; about 1.7 MB in total after gzip.

**The model is only half of a prediction**
The ONNX file expects 59 numbers. A user gives an address and a few facts. Everything between must be rebuilt in JavaScript, exactly as in Python:
1. latitude/longitude → H3 cell (h3-js) → parent cell.
2. Target encoding: `valuation.json` holds, per cell, the *sum* of training targets and the *count*. The browser applies the same smoothing formula as `apply_target_encoding`. An unknown cell falls back to its parent, then to the city — automatically, because count = 0.
3. Derived features: area per room, building age, floor ratio, top/lowest floor.
4. One-hot columns in the fixed order (`columns` in `valuation.json`).
5. Model output → `price = exp(target ± delta) × area × city price level`.

If one of these steps differs slightly, the app gives wrong values without any error message. This is called **training–serving skew**. Protection: `parity_flats.json` — 20 test flats with their raw inputs and Python's q10/q50/q90. A JavaScript test (step 14) must reproduce them within 0.5%.

**Decisions**
- *Which month does the app value in?* The model's rule is "price level of the previous month". The app values a flat "after June 2024", so it uses June's level per city (`market_month` in the file).
- *Inputs nobody knows by heart* (distance to the nearest school, number of points of interest...): the app fills them with the median of the listings in the same H3 cell, falling back to the city median. This is an approximation, and the app says so.
- *The loan book goes to the browser loan by loan* (5,000 × 4 numbers, 128 KB) so the stress slider can take any shock, not only the five precomputed ones. Python results for three scenarios are included so the JavaScript version can be tested.
- *ONNX and JSON files are committed to git.* The deploy workflow cannot retrain the model (no data in CI), so it needs these files in the repository. They are small and contain only aggregates and model trees.
- No SHAP in the browser: TreeSHAP is not part of ONNX. The app shows precomputed SHAP examples (`explain.json`) and, for the user's own flat, a simple what-if comparison (step 14).

### Türkçe

**Ne yaptık**
- `src/models/export_onnx.py`: üç kantil modelini (q10, q50, q90) `app/public/models/` altına ONNX dosyası olarak çevirir ve Python ile karşılaştırır.
- `src/export/app_data.py`: web uygulamasının okuduğu JSON dosyalarını `app/public/data/` altına yazar.
- `tests/test_export.py`.

**Neden ONNX**
- Uygulamanın sunucusu yok (GitHub Pages yalnızca dosya sunar). Bu yüzden model tarayıcıda çalışmalı. ONNX, `onnxruntime-web` ile JavaScript'te çalıştırılabilen bir model dosya formatıdır.
- Ağaçlar birebir kopyalanır, sonuç aynıdır: 25.099 test dairesinde en büyük fiyat farkı **%0,0001** (sınır: %0,5). Küçük fark float32 yuvarlamasından gelir.
- Boyutlar: q10 2,1 MB, q50 6,5 MB (1.500 ağaç), q90 2,1 MB; gzip sonrası toplam yaklaşık 1,7 MB.

**Model, tahminin yalnızca yarısıdır**
ONNX dosyası 59 sayı bekler. Kullanıcı ise bir adres ve birkaç bilgi verir. Aradaki her şey JavaScript'te, Python'dakiyle birebir aynı şekilde yeniden kurulmalı:
1. enlem/boylam → H3 hücresi (h3-js) → üst hücre.
2. Hedef kodlama: `valuation.json` her hücre için eğitim hedeflerinin *toplamını* ve *sayısını* tutar. Tarayıcı `apply_target_encoding` ile aynı yumuşatma formülünü uygular. Bilinmeyen hücre önce üst hücreye, sonra şehre düşer — sayı = 0 olduğu için kendiliğinden.
3. Türetilmiş özellikler: oda başına alan, bina yaşı, kat oranı, en üst/en alt kat.
4. Sabit sıradaki one-hot sütunlar (`valuation.json` içindeki `columns`).
5. Model çıktısı → `fiyat = exp(hedef ± delta) × alan × şehir fiyat seviyesi`.

Bu adımlardan biri azıcık farklı olursa uygulama hata vermeden yanlış değer üretir. Buna **training–serving skew** (eğitim–servis uyumsuzluğu) denir. Koruma: `parity_flats.json` — ham girdileri ve Python'un q10/q50/q90 değerleriyle 20 test dairesi. Adım 14'teki JavaScript testi bunları %0,5 içinde tekrar üretmek zorunda.

**Kararlar**
- *Uygulama hangi ayda değerliyor?* Modelin kuralı "bir önceki ayın fiyat seviyesi". Uygulama daireyi "Haziran 2024'ten sonra" değerlediği için her şehirde Haziran seviyesini kullanır.
- *Kimsenin ezbere bilmediği girdiler* (en yakın okula mesafe, çevredeki nokta sayısı...): uygulama bunları aynı H3 hücresindeki ilanların medyanıyla, yoksa şehir medyanıyla doldurur. Bu bir yaklaşımdır ve uygulama bunu söyler.
- *Kredi defteri tarayıcıya kredi kredi gider* (5.000 × 4 sayı, 128 KB); böylece stres kaydırıcısı yalnızca önceden hesaplanmış beş şoku değil, her şoku hesaplayabilir. JavaScript sürümü test edilebilsin diye üç senaryonun Python sonucu da dosyada.
- *ONNX ve JSON dosyaları git'e eklendi.* Deploy iş akışı modeli yeniden eğitemez (CI'da veri yok), bu dosyalara depoda ihtiyaç var. Küçükler ve yalnızca toplu değerler ile model ağaçlarını içerirler.
- Tarayıcıda SHAP yok: TreeSHAP ONNX'in parçası değil. Uygulama önceden hesaplanmış SHAP örneklerini (`explain.json`) ve kullanıcının kendi dairesi için basit bir "ne olurdu" karşılaştırmasını gösterir (adım 14).

### Glossary (EN → TR)

| English | Türkçe | Short meaning |
|---|---|---|
| ONNX | ONNX | Open file format for trained models |
| inference | çıkarım | Using a trained model to predict |
| runtime | çalışma ortamı | The program that executes the model |
| training–serving skew | eğitim–servis uyumsuzluğu | Features built differently in production than in training |
| parity test | eşdeğerlik testi | Test that two implementations give the same result |
| lookup table | arama tablosu | Precomputed values found by key |
| static site | statik site | A website made only of files, no server code |
| float32 | float32 | Number with about 7 significant digits |
| fallback | yedek değer | The value used when the preferred one is missing |
| serialization | serileştirme | Writing an object to a file |

### Interview questions

1. **Why did you export the model to ONNX?** — To run it in the browser with no server: free hosting, no latency, and the flat's data never leaves the user's computer.
2. **How do you know the ONNX model is the same model?** — I predict all 25,099 test flats with both and compare prices: the largest gap is 0.0001%. The script fails if it is above 0.5%.
3. **What is training–serving skew and how do you prevent it?** — The features at prediction time are built differently from training. I keep one fixed column order, export the encoding tables instead of re-deriving them, and test 20 flats end-to-end in JavaScript against Python.
4. **How is target encoding done in the browser for a location never seen in training?** — The table stores sum and count per cell. The same smoothing formula with count = 0 returns the parent cell's value, and for an unknown parent the city value.
5. **Why store sum and count, not the final encoded value?** — The smoothed value depends on the parent, and the district value depends on the city. Storing the raw parts lets the browser run the exact same formula as Python.
6. **What can the browser version not do?** — Exact SHAP, and it does not know real distances to schools or shops; it uses neighbourhood medians.

---

## Step 14 — The web app

### English

**What we built** (`app/`, React 18 + Vite)
- `src/lib/features.js`: builds the 59 model inputs from a flat's raw data — the JavaScript twin of `build_features.py` + `model_matrix`.
- `src/lib/model.js`: loads the three ONNX files with `onnxruntime-web` and values flats.
- `src/lib/stress.js`: the stress-test arithmetic — the twin of `run_scenario`.
- `src/lib/format.js`, `src/lib/data.js`: PLN formatting; loading the JSON files once.
- `src/pages/`: six screens — Value an apartment, Market map, Model performance, Portfolio stress test, Monitoring, About.
- `src/lib/model.test.js` (Vitest): 6 tests. The important one: for 20 test flats the browser code gives the same q10/q50/q90 as Python within 0.5%. Also: same H3 cell, same neighbourhood encoding, fallback for an unknown location, and the three Python stress scenarios.
- `.github/workflows/tests.yml`: a second job runs `npm test` and `npm run build`.

**How the app is organised**
- *Logic and screens are separated.* Everything that calculates lives in `src/lib/` as plain functions with no React inside. That is why the same code runs in the test (Node) and in the browser.
- *HashRouter:* the page is in the part of the address after `#` (`…/#/stress`). GitHub Pages only serves files; with normal paths a reload on `/stress` would give a 404.
- *`base: "./"`* in `vite.config.js`: all paths are relative, so the app works under any address (`user.github.io/repo/`).
- *State:* each page keeps its inputs in `useState`; `useEffect` re-values the flat when an input changes; `useMemo` recalculates the stress test only when a slider moves.

**"What moves this value" — why it is not SHAP**
TreeSHAP cannot run inside ONNX. Instead the app values the flat six times in one call: once as it is, and once per group (neighbourhood, size, building, floor, condition) with that group replaced by the city-typical value. The bar is the difference in value per m². It is honest about its limits: the bars do not add up, because inputs interact. Exact SHAP examples are shown on the Model performance page.

**Chart decisions**
- One colour job per chart: grey = context (baselines, today), blue = the thing to look at; blue/red only for up/down; green/amber/red only for status, always with a text label.
- No dual axes. Coverage and PPE10 share one % axis.
- Every chart has a tooltip and a table or direct labels nearby, so no number depends on colour alone.
- Map: one-hue scale for price (light = cheap, dark = expensive), two hues around grey for "below/above the city median".

**Things that surprised us**
- The parity test passed on the first run — because step 13 exported the raw sums and counts, and the JS code repeats the same formula rather than a "similar" one.
- Vite bundles the onnxruntime WebAssembly file by itself (15 MB raw, 3.9 MB gzipped). It is larger than all three models together.
- The typical Warsaw flat placed at the city-centre point is valued 17.5% above the city level: location dominates, as SHAP said.

### Türkçe

**Ne yaptık** (`app/`, React 18 + Vite)
- `src/lib/features.js`: dairenin ham verisinden 59 model girdisini kurar — `build_features.py` + `model_matrix`'in JavaScript ikizi.
- `src/lib/model.js`: üç ONNX dosyasını `onnxruntime-web` ile yükler ve daireleri değerler.
- `src/lib/stress.js`: stres testi hesabı — `run_scenario`'nun ikizi.
- `src/lib/format.js`, `src/lib/data.js`: PLN biçimlendirme; JSON dosyalarını bir kez yükleme.
- `src/pages/`: altı ekran — Daire değerle, Piyasa haritası, Model performansı, Portföy stres testi, İzleme, Hakkında.
- `src/lib/model.test.js` (Vitest): 6 test. En önemlisi: 20 test dairesi için tarayıcı kodu Python ile aynı q10/q50/q90 değerlerini %0,5 içinde veriyor. Ayrıca: aynı H3 hücresi, aynı mahalle kodlaması, bilinmeyen konum için yedek değer ve üç Python stres senaryosu.
- `.github/workflows/tests.yml`: ikinci bir iş `npm test` ve `npm run build` çalıştırır.

**Uygulama nasıl düzenlendi**
- *Mantık ve ekranlar ayrı.* Hesap yapan her şey `src/lib/` içinde, React içermeyen düz fonksiyonlar. Aynı kodun hem testte (Node) hem tarayıcıda çalışmasının sebebi bu.
- *HashRouter:* sayfa, adresin `#` sonrasındaki kısmında (`…/#/stress`). GitHub Pages yalnızca dosya sunar; normal yollarla `/stress` üzerinde yenileme 404 verirdi.
- `vite.config.js` içinde *`base: "./"`*: tüm yollar göreli, uygulama her adres altında çalışır.
- *Durum (state):* her sayfa girdilerini `useState` ile tutar; `useEffect` girdi değişince daireyi yeniden değerler; `useMemo` stres testini yalnızca kaydırıcı oynayınca yeniden hesaplar.

**"Bu değeri ne etkiliyor" — neden SHAP değil**
TreeSHAP ONNX içinde çalışmaz. Bunun yerine uygulama daireyi tek çağrıda altı kez değerler: bir kez olduğu gibi, bir kez de her grup (mahalle, büyüklük, bina, kat, durum) şehrin tipik değeriyle değiştirilmiş olarak. Çubuk, m² başına değerdeki farktır. Sınırını açıkça söyler: girdiler birbirini etkilediği için çubuklar toplanmaz. Kesin SHAP örnekleri Model performansı sayfasında.

**Grafik kararları**
- Her grafikte rengin tek işi var: gri = bağlam (temel modeller, bugün), mavi = bakılacak şey; mavi/kırmızı yalnızca artı/eksi; yeşil/sarı/kırmızı yalnızca durum için ve her zaman yazıyla birlikte.
- Çift eksen yok. Kapsama ve PPE10 aynı % eksenini paylaşır.
- Her grafiğin ipucu kutusu ve yanında tablo ya da doğrudan etiket var; hiçbir sayı yalnızca renge bağlı değil.
- Harita: fiyat için tek renk ölçeği (açık = ucuz, koyu = pahalı), "şehir medyanının altı/üstü" için gri etrafında iki renk.

**Bizi şaşırtanlar**
- Eşdeğerlik testi ilk çalıştırmada geçti — çünkü adım 13 ham toplamları ve sayıları dışa aktardı, JS kodu da "benzer" değil aynı formülü tekrarlıyor.
- Vite, onnxruntime WebAssembly dosyasını kendisi paketliyor (ham 15 MB, gzip ile 3,9 MB). Üç modelin toplamından büyük.
- Şehir merkezine konan tipik Varşova dairesi şehir seviyesinin %17,5 üstünde değerleniyor: SHAP'in dediği gibi konum baskın.

### Glossary (EN → TR)

| English | Türkçe | Short meaning |
|---|---|---|
| component | bileşen | A reusable piece of a React screen |
| state | durum | Values a component remembers between renders |
| hook | hook | A React function such as `useState`, `useEffect` |
| bundler | paketleyici | Tool (Vite) that turns source files into files for the browser |
| WebAssembly (wasm) | WebAssembly | Fast binary code that browsers can run |
| client-side | istemci tarafı | Runs in the user's browser, not on a server |
| hash routing | hash yönlendirme | Page chosen by the part of the address after `#` |
| unit test | birim testi | A test of one small piece of code |
| tooltip | ipucu kutusu | The small box shown when you hover over a mark |
| what-if analysis | "ne olurdu" analizi | Change one input and see how the result changes |

### Interview questions

1. **Why does the model run in the browser and not behind an API?** — A static site costs nothing, never sleeps and needs no maintenance; the flat's data stays with the user. The price: a 6 MB download and no exact SHAP.
2. **How do you know the app shows the same value as your Python model?** — A Vitest test values 20 held-out flats in JavaScript and compares with Python's stored predictions; it fails above 0.5%. It runs in GitHub Actions on every push.
3. **Why separate `lib/` from `pages/`?** — Pure functions are easy to test and to explain. The screens only collect inputs and draw results.
4. **Why is your in-app explanation not SHAP, and is that a problem?** — SHAP needs the tree structure and is not available in ONNX. The what-if comparison answers a simpler question ("versus the typical flat") and says so; exact SHAP is precomputed for examples.
5. **How does the stress slider react instantly for 5,000 loans?** — The loan book is 5,000 rows of four numbers; one pass through it is well under a millisecond, so it is simply recomputed on every move.
6. **What did you do for accessibility?** — Text labels beside every status colour, tables next to charts, keyboard-focus outlines, form labels, and a layout that works at phone width.

---

## Step 15 — Tests and deployment with GitHub Actions

### English

**What we built**
- `.github/workflows/tests.yml` (from step 1, extended in step 14): on every push, two jobs — `pytest` (Python 3.12) and `web-app` (Node 22: `npm ci`, `npm test`, `npm run build`).
- `.github/workflows/deploy.yml`: on every push to `main`, build the app and publish `app/dist` to GitHub Pages.

**How the deploy works**
1. `build` job: install, **test**, build. If the browser model stops matching Python, nothing is published.
2. `actions/upload-pages-artifact` packs `app/dist`.
3. `deploy` job: `actions/deploy-pages` publishes it. It needs the permissions `pages: write` and `id-token: write`; everything else is read-only (least privilege).
4. `concurrency: pages` — if two pushes come close together, only the newest is deployed.

**One manual step (cannot be done from code):** in the repository, *Settings → Pages → Source: GitHub Actions*. Until then the `deploy` job is skipped, not failed (`if: github.event.repository.has_pages`). Note: for a **private** repository GitHub Pages needs a paid plan; for a public repository it is free.

**Why the pipeline does not retrain the model in CI**
The data is not in git and training takes minutes and a download. CI only checks code (with small fake data) and ships the already exported model files. Retraining is a deliberate, manual act; its result (ONNX + JSON) is committed and reviewed like code.

**A lesson from this project:** from step 6 to step 10 the CI was red and nobody looked — a `.gitignore` rule (`models/`) silently excluded `src/models/`. Everything passed locally because the files existed on disk. Fix: the rule became `/models/`. Habit: after every push, look at the result; and test from a fresh clone before calling something done.

### Türkçe

**Ne yaptık**
- `.github/workflows/tests.yml` (adım 1'den, adım 14'te genişletildi): her push'ta iki iş — `pytest` (Python 3.12) ve `web-app` (Node 22: `npm ci`, `npm test`, `npm run build`).
- `.github/workflows/deploy.yml`: `main`'e her push'ta uygulamayı derler ve `app/dist` klasörünü GitHub Pages'e yayınlar.

**Yayın nasıl çalışır**
1. `build` işi: kur, **test et**, derle. Tarayıcı modeli Python ile uyuşmazsa hiçbir şey yayınlanmaz.
2. `actions/upload-pages-artifact`, `app/dist` klasörünü paketler.
3. `deploy` işi: `actions/deploy-pages` yayınlar. `pages: write` ve `id-token: write` izinlerine ihtiyaç duyar; geri kalan her şey salt okunur (en az yetki ilkesi).
4. `concurrency: pages` — iki push art arda gelirse yalnızca en yenisi yayınlanır.

**Elle yapılacak tek adım (koddan yapılamaz):** depoda *Settings → Pages → Source: GitHub Actions*. O zamana kadar `deploy` işi başarısız olmaz, atlanır. Not: **private** depoda GitHub Pages ücretli plan ister; public depoda ücretsizdir.

**CI neden modeli yeniden eğitmiyor**
Veri git'te değil; eğitim dakikalar sürer ve indirme gerektirir. CI yalnızca kodu (küçük sahte veriyle) kontrol eder ve önceden dışa aktarılmış model dosyalarını yayınlar. Yeniden eğitim bilinçli, elle yapılan bir iştir; sonucu (ONNX + JSON) kod gibi commit edilir ve incelenir.

**Bu projeden bir ders:** adım 6'dan 10'a kadar CI kırmızıydı ve kimse bakmadı — bir `.gitignore` kuralı (`models/`) `src/models/` klasörünü sessizce dışarıda bıraktı. Dosyalar diskte olduğu için yerelde her şey geçiyordu. Düzeltme: kural `/models/` oldu. Alışkanlık: her push'tan sonra sonuca bak; "bitti" demeden önce temiz bir klondan test et.

### Glossary (EN → TR)

| English | Türkçe | Short meaning |
|---|---|---|
| CI (continuous integration) | sürekli entegrasyon | Tests run automatically on every push |
| CD (continuous deployment) | sürekli dağıtım | The new version is published automatically |
| workflow | iş akışı | A YAML file that describes the automated steps |
| job / step | iş / adım | A workflow has jobs; a job has steps |
| artifact | çıktı paketi | Files a job hands over (here: the built site) |
| least privilege | en az yetki | Give only the permissions that are needed |
| build | derleme | Turning source code into files ready to serve |
| fresh clone | temiz klon | A new copy of the repository with only committed files |

### Interview questions

1. **What happens when you push to main?** — Two test jobs run (pytest, and Vitest + build). In parallel the deploy workflow tests and builds the app and, if that passes, publishes it to GitHub Pages.
2. **Why test again in the deploy workflow?** — So a failing parity test blocks the publish. A wrong valuation online is worse than an old version online.
3. **Why is the trained model in git and not built in CI?** — CI has no data and should be fast and repeatable. The exported files are small, and a model change shows up as a reviewed commit.
4. **Tell me about a bug your CI caught — or missed.** — A `.gitignore` rule hid a source folder; CI was red for five steps while local tests were green. I fixed the rule, verified with a fresh clone, and now check the run after each push.

---

## Step 16 — Documentation

### English

**What we built**
- `README.md`: the front page. Pitch, demo link, a GIF, three headline numbers, then the story in the order a reviewer asks questions: problem → data and limits → architecture → cleaning → features → validation → models → explainability → stress test → monitoring → how to run → structure → next steps.
- `docs/model_card.md`: one page about the model itself — intended use, data, metrics, weak spots, risks.
- `docs/architecture.md`: three Mermaid diagrams (data flow, one valuation in the browser, CI/CD) and a table of design decisions with their cost.
- `src/run_all.py`: runs the 16 pipeline modules in order, so "how to run" fits in six commands.
- `data/sample/`: 1,000 cleaned listings, to look at the data without running anything.
- The About page of the app got a small pipeline diagram and links.

**Why a model card**
A model is used by people who did not build it. A model card answers their questions in a fixed order: What is it for? What is it *not* for? What data? How good, and for whom is it worse? What can go wrong? Banks have a formal version of this called model documentation, reviewed by an independent validation team (model risk management).

**How the README was written**
- Numbers first, adjectives never: "61.7% within ±10%" instead of "accurate".
- Every claim links to the generated report it comes from, so it can be checked.
- The biggest weakness (asking prices) is near the top, not hidden. A reviewer trusts the rest more.
- "What I would do next" shows you know where the project ends.

**Honest notes about this step**
- The GIF was recorded without the map tile (the build machine could not download map images). The live app shows the map.
- The demo link works only after GitHub Pages is switched on in the repository settings.

### Türkçe

**Ne yaptık**
- `README.md`: vitrin sayfası. Tek cümlelik tanıtım, demo bağlantısı, GIF, üç ana sayı; sonra bir incelemecinin soracağı sırayla hikâye: problem → veri ve sınırlar → mimari → temizlik → özellikler → doğrulama → modeller → açıklanabilirlik → stres testi → izleme → nasıl çalıştırılır → yapı → sonraki adımlar.
- `docs/model_card.md`: modelin kendisi hakkında tek sayfa — kullanım amacı, veri, metrikler, zayıf noktalar, riskler.
- `docs/architecture.md`: üç Mermaid diyagramı (veri akışı, tarayıcıda bir değerleme, CI/CD) ve tasarım kararları ile bedellerinin tablosu.
- `src/run_all.py`: 16 pipeline modülünü sırayla çalıştırır; böylece "nasıl çalıştırılır" altı komuta sığar.
- `data/sample/`: hiçbir şey çalıştırmadan veriye bakmak için 1.000 temizlenmiş ilan.
- Uygulamanın Hakkında sayfasına küçük bir pipeline diyagramı ve bağlantılar eklendi.

**Neden model kartı**
Bir modeli, onu kurmamış insanlar kullanır. Model kartı onların sorularını sabit bir sırayla yanıtlar: Ne için? Ne için *değil*? Hangi veri? Ne kadar iyi, kimler için daha kötü? Ne ters gidebilir? Bankalarda bunun resmi hâline model dokümantasyonu denir ve bağımsız bir validasyon ekibi inceler (model risk yönetimi).

**README nasıl yazıldı**
- Önce sayı, sıfat yok: "doğru" yerine "%61,7'si ±%10 içinde".
- Her iddia, geldiği üretilmiş rapora bağlantı verir; kontrol edilebilir.
- En büyük zayıflık (ilan fiyatları) gizlenmedi, üstte duruyor. İncelemeci gerisine daha çok güvenir.
- "Sonra ne yapardım" bölümü projenin nerede bittiğini bildiğini gösterir.

**Bu adım hakkında dürüst notlar**
- GIF harita görseli olmadan kaydedildi (derleme makinesi harita resimlerini indiremedi). Canlı uygulamada harita görünür.
- Demo bağlantısı ancak depo ayarlarında GitHub Pages açıldıktan sonra çalışır.

### Glossary (EN → TR)

| English | Türkçe | Short meaning |
|---|---|---|
| model card | model kartı | Short standard description of a model and its limits |
| intended use | kullanım amacı | What the model is built for |
| model risk management | model risk yönetimi | A bank's process for controlling the risk of wrong models |
| model validation | model validasyonu | Independent review of a model before and during use |
| reproducibility | tekrarlanabilirlik | Someone else can rerun it and get the same numbers |
| limitation | sınırlama | Something the model or data cannot do |
| headline number | ana sayı | The one figure a reader should remember |
| future work | gelecek çalışma | What would be done next |

### Interview questions

1. **Explain your project in one minute.** — A bank must know what the flats behind its mortgages are worth. I built an AVM on 92,967 Polish listings: SQL deduplication, cleaning, location features, LightGBM with a calibrated 80% range, then a stress test on 5,000 loans and a web app where the model runs in the browser. 61.7% of valuations are within 10% on unseen months, against 53.9% for a hedonic regression.
2. **What is the biggest weakness?** — It learns asking prices, not sale prices. I say so everywhere, added a negotiation-discount parameter, and would retrain on transaction registers.
3. **What is in a model card and who reads it?** — Purpose, data, metrics by segment, limits, monitoring. Users, validators and auditors read it.
4. **What would you do with three more months?** — Transaction data, a longer history with a downturn, regional shocks with default probabilities, and scheduled retraining triggered by the monitoring rule.
5. **Which decision are you most proud of?** — The relative target. Prices rose up to 26% in 11 months; modelling the ratio to last month's city level kept the bias near zero on future months.
6. **What went wrong during the project?** — A `.gitignore` rule hid my model code from git and CI was red for five steps. I now check CI after each push and test from a fresh clone.

---

## After step 16 — UI redesign

### English

The first version of the app was navy and white with top tabs. It was replaced by a quieter look; no calculation changed and the parity test is untouched.

- **Layout:** a dark side rail with numbered pages instead of top tabs (it becomes a scrolling top bar on phones).
- **Type:** a serif for page titles and big numbers (the valuation, KPIs), a sans-serif for everything you read or type. Section titles are small uppercase labels.
- **Colour:** warm paper background, dark ink, **one** accent (green `#0f7a5a`). Rust `#b4532a` only means "lowers the value", ochre only marks a second line in a chart, warm grey is context. Status colours (green/amber/red dots) always come with words.
- **Checked, not guessed:** the green/ochre pair was run through a colour-blindness check before use; the map ramp is one hue from light to dark.
- **How it was done:** all colours live in CSS variables at the top of `app/src/styles.css`; chart colours in the page files were replaced one-for-one. The map tiles are greyed with a CSS filter so the hexagons carry the colour.
- Three tables lost a column ("Listings"/"Loans") so they fit their card without sideways scrolling.

### Türkçe

Uygulamanın ilk sürümü lacivert-beyazdı ve üstte sekmeler vardı. Daha sakin bir görünümle değiştirildi; hiçbir hesap değişmedi, eşdeğerlik testi aynı.

- **Yerleşim:** üst sekmeler yerine numaralı sayfalarıyla koyu bir yan menü (telefonda kaydırılabilir üst çubuğa dönüşür).
- **Yazı:** sayfa başlıkları ve büyük sayılar (değerleme, KPI'lar) için serif, okunan ve yazılan her şey için sans-serif. Bölüm başlıkları küçük, büyük harfli etiketler.
- **Renk:** sıcak kâğıt zemin, koyu mürekkep, **tek** vurgu rengi (yeşil `#0f7a5a`). Pas rengi yalnızca "değeri düşürür" demek, hardal yalnızca grafikteki ikinci çizgi, sıcak gri bağlam. Durum renkleri (yeşil/sarı/kırmızı nokta) her zaman yazıyla birlikte.
- **Tahmin değil, kontrol:** yeşil/hardal çifti kullanılmadan önce renk körlüğü kontrolünden geçirildi; harita ölçeği açıktan koyuya tek renk.
- **Nasıl yapıldı:** tüm renkler `app/src/styles.css` başındaki CSS değişkenlerinde; sayfa dosyalarındaki grafik renkleri bire bir değiştirildi. Harita altlığı CSS filtresiyle grileştirildi, rengi altıgenler taşıyor.
- Üç tablodan birer sütun ("Listings"/"Loans") çıkarıldı; böylece yana kaydırmadan kartına sığıyorlar.
