# Başlangıç rehberi

Bu rehber projeye yeni gelen biri (jüri, ekip arkadaşı) içindir. Terimler için:
[`GLOSSARY.md`](GLOSSARY.md).

**Kural:** buradaki her komut repodaki bir dosyada birebir geçer; kaynağı her komut bloğunun
altında yazılı. Kurulumun tam ve test edilmiş hali [`SETUP.md`](../SETUP.md) içindedir; bu rehber
onun Türkçe özetidir. İkisi çelişirse SETUP.md geçerlidir. Bu rehber sonuç veya sayı üretmez;
sonuçlar `rl/results/RESULTS.md` içindedir.

## 1. Proje ne

Antalya'daki gerçek bir kavşak (Baha Sürelsan Caddesi × Meltem Bulvarı) için pekiştirmeli
öğrenme (RL) tabanlı uyarlanabilir trafik sinyali kontrolü. Akdeniz Üniversitesi Bilgisayar
Mühendisliği bitirme projesi. Simülasyon SUMO 1.27.1 ile yapılır.
(Kaynak: `README.md`)

Önce okunacaklar:
- `SETUP.md` → temiz bir makinede kurulum: klonlama, Python, SUMO, golden regression.
- `CLAUDE.md` → veri kaynağı kuralları, metrik politikası ve projenin güncel durumu.
- `rl/results/RESULTS.md` → tüm deney geçmişi ve sonuçlar.
- `rl/results/real_plan_study/PREREGISTRATION.md` → gerçek sinyal planıyla yapılan çalışmanın
  önceden kayıtlı (pre-registered) tasarımı.

## 2. Repoyu klonlama

Repo **private**. Erişim verilmiş bir GitHub hesabı ve HTTPS kimlik doğrulaması gerekir: Git
Credential Manager (Git for Windows ile gelir) ya da `gh auth login` sonrası GitHub CLI.

```bash
git clone https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
```
(Kaynak: `SETUP.md`, §1)

- Klon `main` dalını açar. İndirme yaklaşık 180 MB. (Kaynak: `SETUP.md`, §1)
- **Windows:** SUMO kurulumu Windows'un 260 karakterlik yol sınırına takılabilir (bkz. §4).
  Bunu önlemenin bir yolu repoyu kısa bir yola, örneğin `C:\bl`, klonlamaktır. (Kaynak:
  `SETUP.md`, §3 "Windows: long paths")
- **Windows satır sonları:** birçok dosya kayıtlı sha256 değerleriyle bayt bayt karşılaştırılır.
  Kökteki `.gitattributes` bu dosyaların satır sonlarını korur. Bu kayıtlar eklenmeden önce
  klonlanmış bir repoda `git pull` yetmez; SETUP.md §1'deki "re-create" komutları bir kez
  çalıştırılmalı ya da yeni klon yapılmalı. Bu komutlar o yollardaki takip edilmeyen dosyaları
  siler. (Kaynak: `SETUP.md`, §1 "Windows: line endings")

## 3. Python ortamı

Kurulum **`rl/requirements-lock.txt`** ile yapılır. Bu dosya referans Mac'teki ortamın tam
`pip freeze` çıktısıdır (37 paket, Python 3.12.12, macOS arm64). (Kaynak: `SETUP.md`, §2)

```bash
python3 -m venv rl/venv              # tested with Python 3.12.12
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate
pip install -r rl/requirements-lock.txt
```
(Kaynak: `SETUP.md`, §2)

- **`rl/requirements.txt` yeterli değil.** Sadece birkaç ana paketi listeler; bu dosyayla kurulan
  ortamda golden regression `ModuleNotFoundError: No module named 'yaml'` ile durur. Kullanmayın.
  (Kaynak: `SETUP.md`, §2; `README.md`, "Getting started")
- Kaggle'da aynı kilit dosyası `bash rl/cloud/kaggle_bootstrap.sh` ile kurulur (bkz. §7).

## 4. SUMO 1.27.1

Kod **`SUMO_HOME`** ortam değişkenine ihtiyaç duyar. Tanımsızsa `rl/evaluation.py` ve diğer
betikler `KeyError: 'SUMO_HOME'` ile durur. Hangi SUMO'nun çalışacağını da `SUMO_HOME` belirler.
(Kaynak: `SETUP.md`, §3)

**Seçenek A: pip** (venv aktifken). İki paketin de sürümü sabitlenmeli; `sumo-data`
sabitlenmezse daha yeni bir sürüm gelir ve `sumo` macOS'ta çalışmaz. (Kaynak: `SETUP.md`, §3)

```bash
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"   # inside the activated venv
sumo --version                                                         # Eclipse SUMO sumo 1.27.1
```
(Kaynak: `SETUP.md`, §3 "Option A")

Windows PowerShell:

```powershell
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
$env:SUMO_HOME = python -c "import sumo; print(sumo.SUMO_HOME)"
```
(Kaynak: `SETUP.md`, §3 "Option A")

- `export` / `$env:` satırları sadece o terminal için geçerlidir; her yeni terminalde tekrar
  çalıştırılmalı ya da kabuk profiline eklenmeli. (Kaynak: `SETUP.md`, §3)
- **Windows uzun yol sınırı:** varsayılan ayarlarla `pip install eclipse-sumo` 260 karakter
  sınırına takılıp yarım kalabilir. Çözüm: ya Windows'ta uzun yol desteği açılır (yönetici izni
  gerekir; komut SETUP.md'de), ya da repo kısa bir yola (`C:\bl`) klonlanır. (Kaynak: `SETUP.md`,
  §3 "Windows: long paths")
- **Seçenek B: macOS framework kurulumu.** Referans Mac'in kurulumu budur; ayrıntı SETUP.md §3
  "Option B"de. pip ve framework SUMO, golden bölümünde aynı sonucu verir. (Kaynak: `SETUP.md`, §3)

**Windows'ta denenen (2026-12-11, PR #16 incelemesi):** Windows 11, Türkçe yerel ayar, Python
3.12.10, repo `C:\bl` kısa yolunda. pip ile SUMO kurulumu tamamlandı ve `sumo --version`
`Eclipse SUMO sumo 1.27.1` verdi. (Kaynak: PR #16 yorumları)

## 5. Golden regression testi

**Ne:** kayıtlı tek bir senaryonun yeniden koşulup sonuçlarının kayıtlı değerlerle
karşılaştırılması. Senaryo: actuated(y3+skip) kontrolcü, 1x yoğunluk, seed 42, 08:00–09:00,
tramvaylı. Kontrol edilen değerler: varan araç sayısı, ortalama tramvay gecikmesi, ortalama E3
(kavşak bölgesi araç gecikmesi). (Kaynak: `SETUP.md`, §4; `rl/results/RESULTS.md`, "L3 —
Consolidated module")

**Ne zaman çalışır:** `golden_check()` her değerlendirme giriş noktasının başında kendiliğinden
çalışır. (Kaynak: `rl/results/RESULTS.md`, "L3")

**Elle çalıştırma** (venv aktif, `SUMO_HOME` ayarlı). Repo kökünden ya da `rl/` içinden çalışır:

```bash
python rl/evaluation.py          # from the repo root
# or: cd rl && python evaluation.py
```
(Kaynak: `SETUP.md`, §4)

**Beklenen çıktının sonu:**

```
── GOLDEN regression: actuated(y3+skip), 1x, seed 42, 08:00-09:00, w/ trams ──
  metric                   got    golden    tol   status
  arrived                  821       821      0   PASS
  tram_delay_mean        20.65     20.65   0.05   PASS
  e3_mean                 8.73      8.73   0.05   PASS
  GOLDEN: PASS
```
(Kaynak: `SETUP.md`, §4)

- Kontrol edilen değerler (`rl/evaluation.py`, `GOLDEN`): `arrived` = 821 (tam), `tram_delay_mean`
  = 20.65 s ± 0.05, `e3_mean` = 8.73 s ± 0.05. Uyuşmazlıkta `AssertionError: GOLDEN regression
  FAILED` verir. (Kaynak: `SETUP.md`, §4)
- Geçen bir koşuda SUMO'nun `Step #…` satırları, `Retrying in 1 seconds` ve bir tane
  `Error: Answered with error to command 0xa4: Vehicle 'veh555' is not known.` satırı da
  görünür. Bunlar normaldir. (Kaynak: `SETUP.md`, §4)
- Projedeki kayıtlarda golden sonucu kısaca "821 / 20.65 / 8.73" diye geçer. Başka bir platformda
  koşu yapmadan önce golden regression'ın orada da tutması gerekir. (Kaynak:
  `rl/results/real_plan_study/PREREGISTRATION.md`, §10)
- **Windows, Türkçe yerel ayar:** kod artık dosyaları UTF-8 ile okuyup yazıyor. Yine de bir
  kodlama hatası çıkarsa (`UnicodeDecodeError`, `'charmap' codec`, SUMO'nun `invalid byte`
  hatası) terminalde şunu çalıştırıp tekrar deneyin (Kaynak: `SETUP.md`, §4):

  ```powershell
  $env:PYTHONUTF8 = "1"
  ```

  Windows 11'de (Türkçe yerel ayar, `C:\bl` klonu) bu ayar **olmadan** golden PASS verdi
  (821 / 20.65 / 8.73). (Kaynak: PR #16 yorumları)

**İsteğe bağlı kontroller:**

```bash
python rl/verify_env.py                                   # ends with "All checks passed."
python -m pytest -q rl/real_plan_study rl/test_h.py       # 69 passed, 1 skipped
```
(Kaynak: `SETUP.md`, §4)

- Düz `pytest rl` çalıştırmayın: bazı `rl/analysis/test_*.py` dosyaları bağımsız betiktir ve
  pytest'i durdurur. (Kaynak: `SETUP.md`, §4)
- **Windows'ta beklenen pytest sonucu farklı:** `64 passed, 1 skipped, 5 xfailed`. `rl/test_h.py`
  içindeki 5 eski test Windows'ta `sumo.exe` çöktüğü için `xfail` olarak işaretli. (Kaynak:
  `SETUP.md`, §4 "Known issue (Windows)")

## 6. Klasör yapısı

| Klasör / dosya | Bir satırda |
|---|---|
| `sumo/` | SUMO ağı, rota (trafik talebi) dosyaları ve sinyal programları; `v2/`, `v2s/` kavşak odaklı ağlar, `data/` gerçek sinyal planı ve kaynak verileri |
| `rl/` | RL ortamı, eğitim ve değerlendirme betikleri, kontrolcüler, modeller (`models/`), sonuçlar (`results/`), Kaggle koşucuları (`cloud/`) |
| `replay/` | Simülasyonun Unity'de oynatılması için kayıt katmanı: veri sözleşmesi, ağ dışa aktarımı, demo replay'ler |
| `unity/` | Replay'leri oynatan Unity projesi (iskelet) |
| `field_checks/` | Kavşağın şerit sayısı ve U dönüşü için çevrim içi görüntü incelemeleri (ikisi de doğrulanamadı) |
| `thesis/` | Tez bölüm taslakları ve literatür tablosu |
| `docs/` | Bu rehber ve terimler sözlüğü |
| `README.md` | Projenin kısa tanıtımı, güncel durum, klasör yapısı |
| `SETUP.md` | Temiz makinede kurulum adımları ve beklenen çıktılar |
| `CLAUDE.md` | Veri kaynağı kuralları, metrik politikası, projenin güncel durumu |

(Kaynaklar: `README.md` "Project Structure", `replay/README.md`, `field_checks/*/REPORT.md`,
klasörlerin içeriği)

## 7. Kaggle'da koşular nasıl yürüyor (özet)

Kaynak: `rl/cloud/README.md`. Ayrıntılar ve hücrelerin tam metni orada.

**Neden Kaggle:** gerçek plan çalışmasının eğitim ve değerlendirmesi referans Mac yerine Kaggle
CPU defterlerinde koşuluyor. Önce bir platform kontrolü Kaggle'ın Mac sonuçlarını tekrar edip
etmediğine bakıyor.

**Bir defter oturumu ne yapar:**
1. `GITHUB_TOKEN` gizli anahtarı Kaggle "Secrets" bölümünden okunur. Token sadece çalışma
   anında bir git kimlik yardımcısıyla kullanılır; URL'ye, dosyaya veya loga yazılmaz.
2. Repo (`real-plan-study` dalı) `/kaggle/temp` altına klonlanır.
3. `bash rl/cloud/kaggle_bootstrap.sh` ortamı kurar: `uv` ile tam olarak CPython 3.12.12,
   `rl/requirements-lock.txt` sürümleri (`torch==2.14.0` PyTorch CPU indeksinden) ve
   `eclipse-sumo==1.27.1`. Kurulan bir sürüm kilit dosyasından farklıysa betik hata verir.
4. İlgili koşucu çalışır.

**Koşucular ve aşamalar:**

| Betik | Ne |
|---|---|
| `platform_check.py` | Kaggle'ın Mac referansını tekrar edip etmediği: golden, doğrulama bölümleri, seçim, smoke eğitimi, zamanlama. Sonuç: IDENTICAL / NUMERIC_DRIFT / DIFFERENT |
| `phase_b_kaggle.py` | Phase B eğitimleri: 2 kol (eps, faithful) × 16 seed, her biri 200 000 adım; `--design v2` ile v2 tasarımı |
| `phase_c_kaggle.py` | Phase C değerlendirmesi: önce `select` aşaması, sonra 3 `eval` şeridi |
| `v3_kaggle.py` | v3 keşif (exploratory) çalışması: `v3train`, `v3eval`, `verify-only` |

**Ortak kurallar:**
- İşler "şeritlere" (lane) bölünür; README örnekleri 3 şerit, yani 3 ayrı defter kullanır.
- Her oturum 12 saat sınırına göre planlar. Bitmeyen işler sonraki oturumda kaldığı yerden
  devam eder; tamamlanan işler sha256 ile doğrulanıp atlanır.
- v2 ve sonrasında oturum önce CPU modelini kontrol eder (`Intel(R) Xeon(R) CPU @ 2.20GHz`);
  farklıysa eğitim yapmadan çıkar.
- Eğitimden önce bir **belirlilik kapısı** (determinism gate) çalışır: smoke komutu iki kez
  koşulur, sonuçlar birbirine ve referansa eşit olmalı.
- Sonuçlar `kaggle-runs` dalına itilir, `real-plan-study` dalına değil.

İlerlemeyi yerelden görmek için (Phase B):

```bash
git fetch origin kaggle-runs && git ls-tree --name-only origin/kaggle-runs rl/results/real_plan_study/phase_b/
```
(Kaynak: `rl/cloud/README.md`, "Progress")

## 8. Bu rehberde belgelenmemiş kalanlar

- **Linux kurulumu** test edilmedi. Linux'ta varsayılan PyPI'dan gelen `torch==2.14.0` bir CUDA
  sürümü olabilir. Repodaki tek Linux yolu Kaggle betiğidir. (Kaynak: `SETUP.md`, §2)
- **Windows'ta uzun yol desteğini açma** yöntemi denenmedi; denenen yol kısa klon yoludur
  (`C:\bl`). (Kaynak: `SETUP.md`, §3; PR #16 yorumları)
