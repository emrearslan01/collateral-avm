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
