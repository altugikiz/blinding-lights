# Literatür tablosu

## Derin pekiştirmeli öğrenme

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [wei2018intellilight](https://faculty.ist.psu.edu/jessieli/Publications/2018-KDD-IntelliLight.pdf) | Trafik durumu ve sinyal fazını gözleyen, mevcut fazı sürdürme veya değiştirme seçeneklerini değerlendiren derin Q-öğrenme. | Sentetik talep ve Jinan’daki kamera verilerinden türetilen araç gelişleriyle beslenen SUMO kavşak simülasyonu. | Sentetik talep deneylerinde model, sabit süreli ve diğer karşılaştırma kontrolcülerinden daha iyi performans gösterdi. | Trafik gözlemlerinin DQN girdilerine ve faz kararlarına nasıl dönüştürülebileceğine örnek sağlar. |
| [wei2019presslight](https://faculty.ist.psu.edu/jessieli/Publications/2019-KDD-presslight.pdf) | Giriş ve çıkış şeritlerindeki araç dağılımından türetilen basıncı ödül işlevinde kullanan DQN. | Sentetik arter senaryoları ile ABD ve Çin’deki arterlere ait trafik akışı verileriyle kurulan simülasyonlar. | İncelenen senaryolarda basınç temelli DQN, klasik Max-Pressure dâhil karşılaştırma yöntemlerinden daha kısa ortalama seyahat süreleri üretti. | DQN ve Max-Pressure karşılaştırmasında basıncın bir karar kuralı ile bir öğrenme ödülünde nasıl kullanıldığını gösterir. |

## Max-Pressure sinyal kontrolü

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [varaiya2013maxpressure](https://doi.org/10.1016/j.trc.2013.08.014) | Dönüş hareketlerinin giriş ve çıkış kuyrukları ile doygunluk akımlarından hesaplanan basınca göre faz seçimi. | Sinyalize kavşak ağı için stokastik nokta kuyruk modeli ve sayısal örnekler. | Max-Pressure, modelin varsayımları altında kapasite bölgesinin içindeki talep için ağı dengeleyebilir. | Meltem’deki Max-Pressure kontrolcüsünün dayandığı faz seçimi kuralını ve kuramsal varsayımları tanımlar. |
| [wongpiromsarn2012backpressure](https://dspace.mit.edu/entities/publication/9eee1fa6-5c01-4d53-9ea9-7288482a51cc) | Yerel giriş ve çıkış kuyruk farklarını hizmet oranlarıyla ağırlıklandıran dağıtık backpressure denetimi. | Sinyalize yol ağı için kuramsal model ve SCATS ile simülasyon karşılaştırması. | Yöntemin model altında ağ akış kapasitesine ulaştığı kanıtlandı ve simülasyonda SCATS’e göre daha kısa kuyruklar gözlendi. | Max-Pressure ailesindeki kontrolcülerin faz kararlarında hangi yerel kuyruk verilerine ihtiyaç duyduğunu açıklamaya yardımcı olur. |

## Toplu taşıma ve tramvay sinyal önceliği

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [diakaki2015transitpriority](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/iet-its.2014.0112) | Toplu taşıma önceliği yöntemlerini reaktif, proaktif, koşullu ve diğer işletim özelliklerine göre sınıflandıran literatür incelemesi. | Toplu taşıma önceliği araştırmaları, simülasyonları ve saha uygulamaları. | Proaktif stratejiler gelen araç için daha erken planlama yapabilir ve durakta kalma süresi gibi ek öngörüler gerektirir. | T3 tramvayı için yaklaşım algılamasına dayalı öncelik ile daha erken varış tahmini kullanan stratejilerin ayrımını kurar. |
| [wadjas2003advanced](https://www1.coe.neu.edu/~pfurth/Furth%20papers/2003%20transit-signal%20arterial%20advanced%20detection.pdf) | Hafif raylı aracın varış penceresini önden tahmin ederek faz uzunluklarını ve çevrim süresini uyarlayan proaktif öncelik. | Boston’daki Huntington Avenue hafif raylı sistem koridorunun simülasyonu. | Simülasyonda ileri algılama ve zamanlama uyarlaması hafif raylı araçların seyahat süresini ve sefer düzenliliğini iyileştirdi. | Meltem’deki T3 geçişi için sinyal kararından önce varış penceresi tahmin etmenin nasıl uygulanabileceğini gösterir. |
| [zhou2019trampriority](https://pdfs.semanticscholar.org/11e6/04511e37813fd0ba77b26711a4f43ce13840.pdf) | Tramvay tarifesi ile koşullu erken yeşil, yeşil uzatma ve faz ekleme kararlarının birlikte optimizasyonu. | Sayısal örnek ve Çin’in Ningbo kentindeki tramvay hattına dayanan örnek olay. | Birlikte optimizasyon, incelenen örneklerde yalnız tarife optimizasyonuna ve yalnız sinyal önceliğine göre kişi başına ortalama gecikmeyi düşürdü. | Tramvay önceliği değerlendirilirken tramvay ve karayolu yolcularının gecikmelerinin birlikte ele alınmasını gerekçelendirir. |

## Aktüe sinyal kontrolü

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [koonce2008timing](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm) | Dedektör çağrıları, minimum ve maksimum yeşil ile araçlar arası boşluğa göre faz sonlandırma için teknik kılavuz. | Sinyalize kavşaklar için FHWA kılavuzunun temel zamanlama bölümü. | Aktüe kontrol, fazları dedektör talebine göre çağırır ve yeşil süresini önceden tanımlanan zamanlama parametrelerine bağlı olarak uzatır. | Meltem’deki karşılaştırmada kullanılan aktüe kontrolün hangi dedektör ve yeşil süresi parametreleriyle açıklanacağını belirler. |
| [wang2018actuated](https://doi.org/10.1016/j.trc.2018.08.002) | İleri dedektörün tetiklediği yeşil uzatmayı inceleyen analitik kuyruk modelleri ve Monte Carlo karşılaştırması. | İki tek yönlü sokağın kesiştiği iki fazlı izole kavşak modeli. | İncelenen modelde gecikmeyi en aza indiren kritik araç aralığı, trafik talebi arttıkça kısaldı. | Meltem için bir aktüe kontrolcü tanımlanırken yeşil uzatma ayarının ve talep senaryolarının birlikte belgelenmesini gerekçelendirir. |

## SUMO, tekrarlanabilirlik ve ön kayıt

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [alvarezlopez2018sumo](https://elib.dlr.de/127994/) | SUMO’nun ağ ve talep hazırlama, intermodal araç modelleme, dış kontrol ve model doğrulama araçlarının tanıtımı. | Bologna ve Acosta örnekleri dâhil mikrosimülasyon senaryoları. | SUMO, aynı senaryoda bireysel araçları ve toplu taşımayı modellemeyi, dedektör verisi toplamayı ve sinyalleri dışarıdan kontrol etmeyi destekler. | Meltem ağının, tramvay rotalarının ve kontrolcülerin ortak bir mikrosimülasyon ortamında temsil edilmesini destekler. |
| [henderson2018reproducibility](https://arxiv.org/abs/1709.06560) | Derin RL kıyaslamalarında rastgelelik tohumu, hiperparametre ve uygulama farklılıklarını inceleyen deneysel yöntem çalışması. | Derin RL için standart sürekli kontrol karşılaştırma ortamları. | Tohum ve uygulama seçimleri ölçülen performansı değiştirebildiğinden, çoklu koşu ve belirsizlik raporlaması karşılaştırmanın yorumunu etkiler. | DQN ile klasik kontrolcü karşılaştırmasında tohumların ve tekrarların raporlanmasına yöntemsel dayanak sağlar. |
| [nosek2018preregistration](https://pmc.ncbi.nlm.nih.gov/articles/PMC5856500/) | Hipotez ve analiz planını sonuçlar görülmeden kaydetmenin işlevini ve uygulama koşullarını inceleyen yöntem makalesi. | Farklı araştırma alanlarından örnekler üzerinden ön kayıt uygulaması. | Zaman damgalı ön kayıt, önceden planlanmış doğrulayıcı analizlerle veriler görüldükten sonra geliştirilen keşifsel analizlerin ayrımını görünür kılar. | Kavşak deneylerinde kontrolcü seçimi, senaryolar ve ölçütlerin değerlendirmeden önce belgelenmesine dayanak sağlar. |

## Missing fields

Eksik alan yok.
