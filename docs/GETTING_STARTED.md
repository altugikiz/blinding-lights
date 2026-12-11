# Başlangıç rehberi

Bu rehber projeye yeni gelen biri (jüri, ekip arkadaşı) içindir. Terimler için:
[`GLOSSARY.md`](GLOSSARY.md).

**Kural:** buradaki her komut repodaki bir dosyada birebir geçer; kaynağı her komut bloğunun
altında yazılı. Repoda belgelenmeyen adımlar "Bu adım repoda belgelenmemiş — Altuğ'a sorun"
olarak işaretli. Bu rehber sonuç veya sayı üretmez; sonuçlar `rl/results/RESULTS.md` içindedir.

## 1. Proje ne

Antalya'daki gerçek bir kavşak (Baha Sürelsan Caddesi × Meltem Bulvarı) için pekiştirmeli
öğrenme (RL) tabanlı uyarlanabilir trafik sinyali kontrolü. Akdeniz Üniversitesi Bilgisayar
Mühendisliği bitirme projesi. Simülasyon SUMO 1.27.1 ile yapılır.
(Kaynak: `README.md`)

Önce okunacaklar:
- `CLAUDE.md` → veri kaynağı kuralları, metrik politikası ve projenin güncel durumu.
- `rl/results/RESULTS.md` → tüm deney geçmişi ve sonuçlar.
- `rl/results/real_plan_study/PREREGISTRATION.md` → gerçek sinyal planıyla yapılan çalışmanın
  önceden kayıtlı (pre-registered) tasarımı.

**Dikkat:** `README.md` kısmen eski. Örneğin "Current Status" tablosundaki
`rl/models/dqn_domain_random_s1.zip` artık o yolda yok; `rl/models/` altında yalnızca
`experiments/` ve `final/` var. Güncel durum için `CLAUDE.md` "Current state" bölümünü okuyun.

## 2. Repoyu klonlama

Bu adım repoda belgelenmemiş — Altuğ'a sorun.

Repodaki tek klonlama komutu Kaggle defter hücrelerinde geçiyor, `real-plan-study` dalını
`GITHUB_TOKEN` ile klonluyor ve Kaggle'a özel (`rl/cloud/README.md`). Repo adresi orada
`https://github.com/altugikiz/blinding-lights.git` olarak yazılı.

## 3. Python ortamı

### 3.1 Sürüm kaydı: `rl/requirements-lock.txt`

- Bu dosya referans Mac'teki `rl/venv` ortamının `pip freeze` çıktısıdır: Python 3.12.12,
  macOS arm64, 2026-12-06 tarihli, gerçek plan çalışması için yazılmış.
- SUMO burada bir pip paketi değildir. `traci` ve `sumolib` sürümü SUMO sürümüyle (1.27.1)
  aynı olmalıdır.
- Ana paketler: `gymnasium==1.3.0`, `stable_baselines3==2.9.0`, `sumo-rl==1.4.5`,
  `torch==2.14.0`, `traci==1.27.1`, `sumolib==1.27.1`.

(Kaynak: `rl/requirements-lock.txt`, ilk 3 satır ve paket listesi)

### 3.2 Yerel kurulum

`README.md` yerel kurulum için şu komutları veriyor (Python 3.10+):

```bash
# 1. Create and activate the virtual environment
python3 -m venv rl/venv
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate

# 2. Install dependencies
pip install -r rl/requirements.txt

# 3. Verify the environment
python rl/verify_env.py
```
(Kaynak: `README.md`, "Setup")

`README.md`'ye göre beklenen çıktının son satırı `All checks passed.` olmalı.

**Fark:** bu komutlar `rl/requirements.txt` dosyasını kuruyor, kilitli sürüm listesini
(`rl/requirements-lock.txt`) değil. Kilit dosyasından yerel kurulum komutu repoda
belgelenmemiş — Altuğ'a sorun.

### 3.3 Kilit dosyasıyla kurulum (sadece Kaggle'da belgeli)

Kilit dosyası sadece Kaggle'da, şu betikle kuruluyor:

```bash
bash rl/cloud/kaggle_bootstrap.sh
```
(Kaynak: `rl/cloud/kaggle_bootstrap.sh`, "Usage" satırı; `rl/cloud/README.md` defter hücreleri)

Betik şunları yapar (`rl/cloud/README.md` tablosu ve betiğin başlık yorumu):
- `uv` ve tam olarak CPython 3.12.12 kurar; sanal ortamı `/kaggle/temp/venv` altında açar.
- `rl/requirements-lock.txt` içindeki sürümleri `--no-deps` ile kurar; `torch==2.14.0`'ı
  PyTorch CPU indeksinden alır.
- `eclipse-sumo==1.27.1` kurar (SUMO ikili dosyaları).
- Kurulan bir sürüm kilit dosyasından farklıysa sıfır olmayan kodla çıkar.

Varsayılan yollar Kaggle'a göre (`/kaggle/temp/...`). Betiğin başka bir makinede
kullanılması repoda belgelenmemiş — Altuğ'a sorun.

## 4. SUMO 1.27.1

- Gereksinim: SUMO 1.27.1; `SUMO_HOME` ve `PATH` ayarlı olmalı. (Kaynak: `README.md`, "Setup")
- Referans Mac'te SUMO, Eclipse SUMO 1.27.1 "framework" kurulumu olarak kurulu.
  (Kaynak: `rl/requirements-lock.txt`, 2. satır)
- Kaggle'da SUMO pip paketi olarak kuruluyor (`eclipse-sumo==1.27.1`, bkz. 3.3).
- `rl/evaluation.py` SUMO'nun Python araçlarını `SUMO_HOME/tools` yolundan yüklüyor; bu yüzden
  `SUMO_HOME` tanımsızsa değerlendirme çalışmaz. (Kaynak: `rl/evaluation.py`, 50. satır)

Windows veya Linux için SUMO kurulum komutu: bu adım repoda belgelenmemiş — Altuğ'a sorun.

## 5. Golden regression testi

**Ne:** kayıtlı tek bir senaryonun yeniden koşulup sonuçlarının kayıtlı değerlerle
karşılaştırılması. Senaryo: actuated(y3+skip) kontrolcü, 1x yoğunluk, seed 42, 08:00–09:00,
tramvaylı. Kontrol edilen değerler: varan araç sayısı, ortalama tramvay gecikmesi, ortalama E3
(kavşak bölgesi araç gecikmesi). (Kaynak: `rl/results/RESULTS.md`, "L3 — Consolidated module")

**Ne zaman çalışır:** `golden_check()` her değerlendirme giriş noktasının başında kendiliğinden
çalışır. (Kaynak: `rl/results/RESULTS.md`, "L3")

**Elle çalıştırma:** `rl/cloud/README.md` platform kontrolünün ilk adımını şöyle tanımlıyor:

```bash
python evaluation.py
```
(Kaynak: `rl/cloud/README.md`, "What the check runs", madde 1: "golden — `python evaluation.py`
(golden_check force)")

`rl/evaluation.py` doğrudan çalıştırılınca `golden_check(verbose=True, force=True)` çağırır
(`rl/evaluation.py`, `if __name__ == "__main__":`). Komutun hangi klasörden çalıştırılacağı
yazılmamış; dosya `rl/` altında. Bu ayrıntı repoda belgelenmemiş — Altuğ'a sorun.

**Beklenen çıktı** (`rl/results/RESULTS.md`, "L3"):

```
  metric                   got    golden    tol   status
  arrived                  821       821      5   PASS
  tram_delay_mean        20.65     20.65    3.0   PASS
  e3_mean                 8.73      8.75    2.0   PASS
  GOLDEN: PASS
```

Projedeki kayıtlarda golden sonucu kısaca "821 / 20.65 / 8.73" diye geçer
(`rl/results/real_plan_study/PREREGISTRATION.md`, 6. satır ve §10). Başka bir platformda koşu
yapmadan önce golden regression'ın orada da tutması gerekir (PREREGISTRATION §10).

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
| `README.md` | Projenin kısa tanıtımı ve kurulum adımları (kısmen eski, bkz. §1) |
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
3. `bash rl/cloud/kaggle_bootstrap.sh` ortamı kurar (bkz. §3.3).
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

## 8. Bu rehberde belgelenmemiş kalanlar (Altuğ'a sorulacak)

1. Repoyu yerelde klonlama komutu (§2).
2. `rl/requirements-lock.txt` ile yerel kurulum komutu (§3.2).
3. Windows / Linux için SUMO 1.27.1 kurulumu (§4).
4. `python evaluation.py` komutunun hangi klasörden çalıştırılacağı (§5).
