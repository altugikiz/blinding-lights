# 2. Problem Tanımı ve Çalışma Alanı

## Meltem Bulvarı ve Baha Sürelsan Caddesi kavşağı

Çalışma alanı, Antalya’da Meltem Bulvarı ile Baha Sürelsan Caddesi’nin kesiştiği sinyalize kavşaktır. Meltem Bulvarı doğu–batı, Baha Sürelsan Caddesi kuzey–güney doğrultusunda kavşağa bağlanır. T3 tramvayı, Meltem Bulvarı’nın orta refüjündeki rayları kullanarak kavşaktan iki yönde geçer. Belediye çiziminde tramvay platformları kavşağın iki yanında gösterilmiştir. Faz seçimi, karayolu yaklaşımlarına hizmet verirken tramvay ve yaya hareketlerini de hesaba katmalıdır.

<!-- kaynak: README.md; sumo/tram_t3_timetable.yaml; sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md -->

## Belediye sinyal planı

Antalya Büyükşehir Belediyesi Trafik Şube Müdürlüğü, kavşağın sinyalizasyon planını 28 Ekim 2026 tarihli CİMER yanıtıyla paylaşmıştır. Plan, taşıt ve yaya sinyal gruplarını, tramvay grubunu ve bu grupların hangi fazlarda birlikte yeşil aldığını gösterir. Doğu ve batı Meltem yaklaşımlarında düz gidiş ile sol dönüş ayrı taşıt gruplarıyla gösterilir. Tramvayın iki yönü 13 numaralı grupta, yaya hareketleri ise 5–12 numaralı gruplardadır.

<!-- kaynak: sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg -->

Planın normal işletim için tanımladığı taşıt fazları yaklaşım bazında ayrılmıştır. Aşağıdaki tabloda her fazda yeşil verilen gruplar, fazın hizmet verdiği taşıt yaklaşımı ve planda belirtilen yeşil süre sınırları yer almaktadır.

| Faz | Hizmet verilen taşıt yaklaşımı veya tramvay hareketi | Yeşil sinyal grupları | En kısa yeşil (s) | En uzun yeşil (s) |
| --- | --- | --- | ---: | ---: |
| Faz 1 | Meltem batı yaklaşımı | 1, 7, 9, 11, 12, 14 | 8 | 55 |
| Faz 2 | Meltem doğu yaklaşımı | 2, 5, 7, 8, 11, 15 | 8 | 45 |
| Faz 3 | Baha Sürelsan güney yaklaşımı | 3, 5, 7, 9, 10 | 8 | 30 |
| Faz 4 | Baha Sürelsan kuzey yaklaşımı | 4, 5, 6, 9, 11 | 8 | 30 |
| Tramvay fazı | Tramvay ve Meltem’in iki yönündeki düz gidiş grupları | 1, 2, 13 | Belirtilmemiş | Belirtilmemiş |

<!-- kaynak: sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg -->

Belediye, kavşağın işletimini tam adaptif ve tramvay öncelikli olarak tanımlar. Tramvay yaklaşınca geçiş önceliği tanınır ve tramvay fazı talep üzerine devreye alınır. Tramvay bulunmadığında yola gömülü manyetik döngü dedektörleri araç yoğunluğuna bağlı olarak yeşil sürelerin tablodaki sınırlar içinde ayarlanmasını sağlar. Faz çağırma ve yeşil uzatma, dedektörlü sinyal kontrolünün temel işlemleridir [koonce2008timing]. Antalya’daki algılama noktaları ve yeşil uzatma kuralının ayrıntıları belediye belgesinde belirtilmemiştir.

<!-- kaynak: sumo/data/real_signal_plan/README.md -->

## Kontrol problemi ve modelin sınırları

Kontrol problemi, değişen araç talebi ve tramvay yaklaşımı altında izin verilen fazlardan hangisinin ne zaman uygulanacağının belirlenmesidir. Bir fazın yeşilini uzatma kararı o fazın hizmet verdiği kuyruğa daha fazla süre ayırırken bekleyen diğer yaklaşımların hizmetini öteleyebilir. Tramvay önceliğinin zamanlaması da aynı süre paylaşımının parçasıdır. Bu nedenle simülasyonda DQN, Max-Pressure ve aktüe kontrolün değerlendirilmesi, araç ve tramvay gecikmelerinin birlikte ele alınmasını gerektirir [varaiya2013maxpressure] [diakaki2015transitpriority] [wei2019presslight].

SUMO’da belediye planındaki sinyal grupları, ağdaki ilgili taşıt ve tramvay bağlantılarıyla eşleştirilir. Belediye planı sarı ve tüm-kırmızı geçiş sürelerini, tramvay fazının yeşil sınırlarını, dedektör konumlarını, saha araç sayımlarını ve yaklaşım şerit sayılarını vermemektedir. Yaya grupları çizimde yer alır. Hazırlık analizinde kullanılan SUMO ağında yaya geçişleri modellenmemiştir. Trafik talebi sentetik olarak üretilmiştir. Simülasyonun geçiş süreleri, algılama mantığı ve talep girdileri yöntem bölümünde model varsayımları olarak kaydedilecektir [alvarezlopez2018sumo].

<!-- kaynak: sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md -->
