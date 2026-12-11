# Terimler sözlüğü

Projede geçen terimler ve kısaltmalar, alfabetik sırayla. Her tanımın kaynağı parantez içinde.
Kurulum ve çalıştırma için: [`GETTING_STARTED.md`](GETTING_STARTED.md).

Kaynak kısaltmaları: **CL** = `CLAUDE.md`, **RS** = `rl/results/RESULTS.md`,
**PR** = `rl/results/real_plan_study/PREREGISTRATION.md`, **KG** = `rl/cloud/README.md`,
**RP** = `replay/README.md`, **RM** = `README.md`.

---

**1x / 1.5x / 2x / 2.5x / 3x (yoğunluk)** — Trafik talebinin temel talebe göre çarpanı; 1x temel
talep, 3x üç katı. Talep sentetiktir, ölçülmüş sayım değildir; bu yüzden 3x senaryosu "3x demand
stress test" diye adlandırılır, "rush hour" denmez. (CL "Demand provenance")

**Actuated (algılayıcıya duyarlı sinyal)** — Yeşil süresini algılanan araç talebine göre uzatan ya
da kısaltan sinyal programı. Projede SUMO programları `y3` (3 s sarı) ve `y3s` / "y3+skip"
(talep yoksa "Tram + right turns" fazını atlayan) karşılaştırma kontrolcüsü olarak kullanılır.
(RS; `sumo/tls_actuated_y3_skip.add.xml` başlık yorumu)

**All-red (tüm kırmızı)** — Sarıdan sonra, sıradaki yeşilden önce bütün yönlerin kırmızı olduğu
güvenlik aralığı. Projenin son referans yapılandırmasında her sarıdan sonra 3 s all-red vardır.
(CL "Final reference configuration")

**Amendment (değişiklik eki)** — Önceden kaydedilmiş bir çalışma planına, ilgili koşulardan önce
eklenen ve tarihlenen resmi değişiklik. Gerçek plan çalışmasında Amendment 1–5 vardır; her biri neyi
değiştirdiğini ve neyi değiştirmediğini açıkça yazar. (PR "Amendment 1" … "Amendment 5")

**Arm: eps / faithful (kol)** — Phase B'deki iki eğitim kolu. `eps`: maskeli ε-greedy keşif
uygulanan birincil kol; `faithful`: son yapılandırmanın davranışını aynen koruyan ikincil kol.
(PR Amendment 2)

**Checkpoint (ara kayıt)** — Eğitim sırasında belirli adım aralıklarıyla kaydedilen model
dosyası. Gerçek plan çalışmasında her 10 000 adımda bir alınır. (PR §4a)

**CİMER** — Cumhurbaşkanlığı İletişim Merkezi; vatandaşın kamu kurumlarına başvuru kanalı.
Kavşağın gerçek sinyal planı bu kanaldan istenmiş ve Antalya Büyükşehir Belediyesi'nden 28.10.2026'da
cevap gelmiştir; trafik sayımları cevapta yoktur. (CL "Data provenance rule")

**Collapse / D10 collapse probe (çökme denetimi)** — Bir modelin hemen her durumda aynı eylemi
seçmesi. Denetim: sabit bir senaryoda maskesiz argmax kararlarının ≥ %95'i tek bir eylemse model
"collapsed" sayılır. (PR D10; CL "Stage 3b")

**Determinism gate (belirlilik kapısı)** — Kaggle'da eğitime başlamadan önce smoke komutunun iki kez
koşulup sonuçlarının birbirine ve referansa eşit olduğunun kontrolü. Tutmazsa oturum eğitim yapmadan
durur. (KG "Phase B on Kaggle")

**DQN (Deep Q-Network, derin Q-ağı)** — Her eylemin beklenen uzun vadeli ödülünü (Q değerini) bir
sinir ağıyla tahmin eden RL algoritması. Projede SB3'ün DQN'i, maske destekli `MaskedDQN`
(`rl/masked_dqn.py`) olarak kullanılır. (PR §4a)

**E3 (kavşak bölgesi araç gecikmesi)** — Arabaların kavşak çevresindeki 200 m'lik bölgede yaşadığı
gecikme. Kontrolcüleri karşılaştırmada birincil metrik E3 ve tramvay gecikmesidir; ağ geneli toplam
gecikme ikincildir. (CL "Metric policy"; RS "E3 — Robust 200 m zone delay")

**ε-greedy (epsilon-açgözlü)** — Keşif yöntemi: ε olasılıkla rastgele eylem, aksi halde en iyi bilinen
eylem seçilir. Projede ε, eğitimin ilk %10'unda 1.0'dan 0.05'e iner. (PR §4a, Amendment 2)

**Exploratory / confirmatory (keşif / doğrulayıcı)** — Doğrulayıcı analiz önceden kaydedilmiş
hipotezi test eder. Keşif analizi sonuçlar görüldükten sonra tasarlanır ve sadece yeni hipotez
üretir; v3 bu yüzden "exploratory" olarak işaretlidir. (PR Amendment 5)

**Fixed-time (sabit süreli)** — Fazları sabit sırada ve sabit sürelerle çalıştıran sinyal
kontrolcüsü. Gerçek plan çalışmasında sadece alt sınır referansı olarak kullanılır. (PR §4d)

**Golden regression** — Kayıtlı tek bir senaryonun (actuated y3+skip, 1x, seed 42, 08:00–09:00,
tramvaylı) yeniden koşulup sonucun kayıtlı değerlerle karşılaştırılması. Kodda bir değişiklik eski
sonuçları bozmuş mu, bunu yakalar; kayıtlarda "821 / 20.65 / 8.73" diye geçer. (RS "L3"; PR §10)

**Green_only (karar zamanlaması)** — Kararların hiçbir zaman sarı veya all-red geçişinin içine
düşmediği karar modu; faz değişiminde geçişin tamamı koşulur ve ilk yeşil saniyede dönülür. Son
referans yapılandırmanın parçasıdır. (CL "All-red Study C", "Final reference configuration")

**Gridlock (kilitlenme)** — Trafiğin kavşakta tıkanıp boşalamaması. Projede bir bölüm, varan araç
sayısı o yoğunlukta planlanan araçların %90'ının altındaysa "gridlock episode" sayılır; 3x E3 her
zaman gridlock payıyla birlikte raporlanır. (CL "Metric policy")

**Headlink** — Max-Pressure'da kuyruğu faza atama yöntemi: her şeridin kuyruğu, o şeridin en öndeki
aracının bağlantısına hizmet eden faza bir kez yazılır. Eski "shared" sayım, ortak şeritlerin
kuyruğunu yanlış faza veriyordu. (RS, `rl/pressure.py` `compute_phase_pressure(mode="headlink")`)

**Kaggle** — Ücretsiz CPU/GPU defterleri sunan bulut platformu. Gerçek plan çalışmasının eğitim ve
değerlendirmesi Kaggle CPU defterlerinde, sonuçları `kaggle-runs` dalına iterek koşulur. (KG)

**Lane (Kaggle şeridi)** — Kaggle'da iş listesinin bölündüğü paralel parçalardan biri; her şerit
ayrı bir defter oturumunda çalışır. SUMO'daki yol şeridiyle karıştırılmamalı. (KG)

**Mask / action mask (eylem maskesi)** — RL ajanının o anda seçemeyeceği eylemleri kapatan kural
seti; örneğin minimum yeşil dolmadan faz değiştirmeyi ya da tramvay yokken PT'yi engeller. (PR D1)

**Max green / min green (en uzun / en kısa yeşil)** — Bir fazın yeşil kalabileceği en uzun ve en
kısa süre. Gerçek planda min green P1–P4 için 8 s; max green P1 55 / P2 45 / P3 30 / P4 30 s.
(PR §2 tablosu)

**Max-Pressure (MP)** — Her karar anında "baskısı" en yüksek fazı (giren kuyruk eksi çıkan kuyruk)
seçen klasik uyarlanabilir kontrol yöntemi. Projede `headlink` ve `full` (PressLight Tanım 5.3)
türleri vardır. (CL "Single-junction RL experiments CLOSED"; RS)

**Max-red (en uzun kırmızı garantisi)** — Gerçek plan çalışmasının v2 tasarımında RL'ye eklenen
hizmet garantisi: bir fazın kırmızıda kaldığı süre (r_p) sınırı (R_p) aşarsa ajan o fazı seçmek
zorunda kalır. Sadece RL'nin eylem kümesini kısıtlar, sinyale doğrudan yazmaz. (PR Amendment 4 B)

**MP-full** — Max-Pressure'ın PressLight Tanım 5.3'e göre tam biçimi. Düşük tramvay gecikmesi
vermiş, ama car E3'ü headlink MP'den yüksek çıkmıştır. (CL "Single-junction RL experiments CLOSED")

**Municipal replica (belediye kopyası)** — Belediyenin gerçek sinyal planını taklit eden tam
actuated kontrolcü: P1→P2→P3→P4 sabit sıra, boş faz atlama, gap-out ile uzatma ve proaktif
tramvay önceliği. (PR §4b)

**P1–P4 ve PT (fazlar)** — Gerçek sinyal planındaki araç fazları P1, P2, P3, P4 (her yaklaşım
kolunun kendi fazı) ve tramvay fazı PT. PT sadece tramvay algılandığında seçilebilir. (PR §2
tablosu, D1)

**Phase A / B / C (çalışma aşamaları)** — Gerçek plan çalışmasının aşamaları: A doğrulama, ayar ve
smoke eğitimi; B Kaggle'da eğitimler; C değerlendirme seed'leriyle değerlendirme. (PR; KG)

**Pre-registration (ön kayıt)** — Hipotezlerin, metriklerin ve karar kurallarının herhangi bir koşudan
önce yazılıp tek başına commit edilmesi. Amaç sonuçları gördükten sonra kuralları değiştirmeyi
engellemektir. (PR başlık)

**PROVISIONAL (geçici)** — Doğrulanmamış veya nominal bir değere dayanan sonuçlara basılan
etiket; bu sonuçlar performans değerlendirmesinde kullanılamaz. Projedeki talep ve ağ geometrisi
şu an PROVISIONAL'dır. (CL "Data provenance rule", "Demand provenance", "Network provenance")

**pTSP (proactive TSP, proaktif TSP)** — Tramvay daha yaklaşırken (belirli bir D mesafesinde) öncelik
isteyen TSP türü. MP+pTSP, Max-Pressure'a RL'nin gördüğü tramvay mesafesi bilgisini ve proaktif
önceliği verir. (CL "Proactive-TSP experiment")

**Replay (Unity kaydı)** — Tek bir deterministik simülasyon bölümünün Unity'de oynatılmak için
dosyaya yazılmış hali. İstatistiksel sonuç değildir, sadece görselleştirme içindir. (RP)

**Replay buffer (deneyim belleği)** — DQN'in geçmiş deneyimleri (durum, eylem, ödül, sonraki durum)
sakladığı ve eğitimde rastgele örneklediği bellek. Projede boyutu 50 000'dir. Unity "replay"i ile
ilgisi yoktur. (PR §4a, Amendment 4)

**Reward scale σ (ödül ölçeği)** — Eğitim ödülünün bölündüğü sabit: bir referans politika altında
adım başına ham ödülün standart sapması. Ödülü ölçeklemek eğitimi kararlı yapmak içindir.
(PR D5; CL "Stage 3b")

**RL (Reinforcement Learning, pekiştirmeli öğrenme)** — Ajanın ortamla etkileşip aldığı ödüle göre
karar vermeyi öğrendiği makine öğrenmesi yöntemi. Projede ajan, kavşağın sıradaki fazını seçer.
(RM; PR D1)

**SB3 (Stable-Baselines3)** — PyTorch tabanlı hazır RL algoritmaları kütüphanesi; projede DQN
uygulaması buradan gelir (`stable_baselines3==2.9.0`). (RM "Key Dependencies";
`rl/requirements-lock.txt`)

**Seed (tohum)** — Rastgele sayı üretecinin başlangıç değeri; aynı seed aynı sonucu verir. Projede
eğitim, doğrulama (101/102) ve değerlendirme seed'leri ayrı tutulur; değerlendirme seed'leri
seçimden önce kullanılmaz. (PR D8, "Validation set"; KG)

**SUMO (Simulation of Urban MObility)** — Açık kaynak mikroskobik trafik simülatörü. Projede sürüm
1.27.1 kullanılır. (RM)

**Teleport** — SUMO'nun bir aracı ağdan kaldırıp yolda ileri taşıması; projede örneği bir çarpışmayı çözmek
için yapılan teleporttur. Sonuçlarda çarpışma ve teleport sayıları ayrıca raporlanır. (CL "Collision/teleport
diagnosis")

**TLS (Traffic Light System, trafik ışığı sistemi)** — SUMO'da bir kavşağın sinyal denetleyicisi.
Hedef kavşağın TLS'i 21 bağlantıyı (link) kontrol eder. (RM "Target Intersection")

**TraCI (Traffic Control Interface)** — Python gibi dış programların çalışan bir SUMO simülasyonunu
adım adım okuyup yönetmesini sağlayan arayüz. Sürümü SUMO sürümüyle aynı olmalıdır (1.27.1).
(RM; `rl/requirements-lock.txt`)

**Tram weight w (tramvay ağırlığı)** — RL ödülünde tramvaya verilen ağırlık; etkin ağırlık w − 1'dir.
w = 1'de tramvaylar ödüle hiç katkı vermiyordu; son yapılandırma w = 30 kullanır.
(CL "Study D", "Errata"; PR §4a)

**TSP (Transit Signal Priority, toplu taşıma sinyal önceliği)** — Tramvay gibi toplu taşıma
araçlarına sinyalde öncelik veren kural. Projede reaktif TSP, tramvay durma çizgisinde 60 s
bekleyince tramvay fazını zorlar. (CL "TSP control experiment")
