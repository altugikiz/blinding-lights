# 1. Giriş

## Kentsel trafik ve tramvaylı kavşaklar

Sinyalize bir kavşakta bir yaklaşıma ayrılan yeşil süre, diğer yaklaşımların ne kadar bekleyeceğini de belirler. Araç gelişleri günün saatine ve yaklaşım yönüne göre değiştiğinde sabit süreler, bir kolda kuyruk birikirken başka bir kolda ayrılmış yeşilin kullanılmadan geçmesine yol açabilir. Dedektörlü kontrol, araç algılamalarına bağlı olarak bir fazı çağırabilir veya yeşili belirli sınırlar içinde uzatabilir. Böylece sinyal süreleri değişen talebe uyarlanabilir [koonce2008timing] [wang2018actuated].

Tramvaylı kavşaklarda bu süre paylaşımına toplu taşımanın düzenliliği de eklenir. Tramvayın bir sinyalde beklemesi sefer süresini etkileyebilir. Tramvaya yeşil sağlamak üzere mevcut fazın uzatılması, bir sonraki fazın erkene alınması veya bir öncelik fazının eklenmesi ise diğer akımlar için ayrılan süreyi değiştirebilir. Bu nedenle tramvay önceliği, tramvayın gecikmesiyle birlikte diğer araçların gecikmesi ve kuyrukları da dikkate alınarak değerlendirilmelidir [diakaki2015transitpriority] [zhou2019trampriority].

Aktif sinyal önceliği, aracın yaklaşması üzerine bir öncelik isteğine yanıt verir. Proaktif uygulamalarda istek daha erken alınır ve tahmini varışa göre faz zamanlaması önceden ayarlanır. Algılama noktası ile kavşak arasında bir durak bulunduğunda durakta kalma süresi de bu tahmini etkiler. Öncelik stratejileri arasındaki fark, kontrolcünün hangi anda hangi bilgiyle karar verdiğini açıkça tanımlamayı gerektirir [diakaki2015transitpriority] [wadjas2003advanced].

## Adaptif kontrol ve pekiştirmeli öğrenme

Dedektörlü aktüe kontrol, araç çağrıları ve yeşil uzatma kuralları üzerinden karar verir. Max-Pressure ise giriş ve çıkış tarafındaki kuyruk bilgilerini kullanarak hareketlere bir basınç değeri atar ve izin verilen fazları bu değerlere göre karşılaştırır. Bu iki yaklaşım, öğrenen bir kontrolcüyü değerlendirirken farklı karşılaştırma noktaları sağlar [koonce2008timing] [varaiya2013maxpressure] [wongpiromsarn2012backpressure].

Pekiştirmeli öğrenmede (RL) kontrolcü, gözlediği trafik durumuna göre bir eylem seçer ve bu eylemi izleyen ödül üzerinden politikasını geliştirir. Derin Q-ağı (DQN), örneğin mevcut yeşili sürdürmek veya izin verilen başka bir faza geçmek gibi ayrık eylemlerin beklenen getirisini tahmin eder. Bu yaklaşımın vaadi, değişik kuyruk ve tramvay yaklaşımı durumlarında hangi eylemin seçileceğini simülasyon deneyiminden öğrenmesidir. Öğrenilen davranış, kontrolcüye sunulan gözlemlere, ödüle ve eğitimde karşılaştığı senaryolara bağlıdır [wei2018intellilight] [wei2019presslight] [henderson2018reproducibility].

## Araştırma sorusu ve kapsam

Çalışma Antalya’daki Meltem Bulvarı ile Baha Sürelsan Caddesi’nin kesiştiği tramvaylı kavşağa odaklanmaktadır. Kavşak SUMO mikrosimülasyonunda ele alınır. Belediyeden CİMER aracılığıyla alınan sinyal planı, fazların ve yeşil sınırlarının tanımlanmasına dayanak sağlar. Karşılaştırmanın kapsamı bu kavşağın simülasyon modelidir [alvarezlopez2018sumo].

<!-- kaynak: README.md; sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md -->

Tezin araştırma sorusu şudur. **DQN tabanlı pekiştirmeli öğrenme, tramvaylı Meltem kavşağında karşılaştırılabilir trafik ve sinyal koşulları altında Max-Pressure ve aktüe kontrolcülerden daha iyi performans gösterebilir mi?** Bu soru, karayolu araçlarının ve tramvayın gecikmesini birlikte değerlendirmeyi gerektirir. Kuyruk ve hizmet alan araç sayısı, ortalama gecikmenin tek başına açıklayamayacağı hizmet farklarını incelemek için kullanılır. Karşılaştırmada hangi senaryoların, rastgelelik tohumlarının ve ölçütlerin kullanılacağını önceden belirtmek, kontrolcüler arasındaki farkların yorumlanmasını ve deneyin tekrarlanmasını kolaylaştırır [henderson2018reproducibility] [nosek2018preregistration].

## Tezin yapısı

Bu bölüm araştırmanın gerekçesini ve sorusunu tanımlar. İzleyen bölümde kavşağın fiziksel düzeni, tramvay geçişi ve belediye sinyal planı açıklanır. Literatür bölümünde öğrenen ve kural tabanlı kontrolcüler, toplu taşıma önceliği ve mikrosimülasyonda deney tasarımı ele alınır. Yöntem bölümünde SUMO modeli, kontrolcülerin karar kuralları, trafik senaryoları ve değerlendirme ölçütleri tanımlanır. Deney sonuçları ve bunların çalışmanın sınırları içindeki yorumu sonraki bölümlerde sunulur.
