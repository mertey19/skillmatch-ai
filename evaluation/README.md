# Değerlendirme

Bu dizin, eşleştirme motorunun ne kadar iyi çalıştığını **ölçülebilir** hâle
getirir. `results/` altındaki hiçbir sayı elle yazılmamıştır: hepsi
`backend/scripts/evaluate_matcher.py` tarafından, gerçek boru hattının gerçek
çıktısından hesaplanır. Dizini tamamen silip betiği yeniden çalıştırın; aynı
kod, aynı veri seti ve aynı backend ile dosyalar birebir aynı hâlde geri gelir.

```
evaluation/
├── datasets/synthetic_pairs.json   32 etiketli CV / ilan çifti
├── results/                        transformer çalıştırması (ürünün varsayılanı)
│   ├── latest.json                 metrikler + çift bazında tahminler
│   ├── summary.md                  aynı çalıştırma, okunabilir hâli
│   ├── score_distribution.png
│   ├── confusion_matrix.png
│   └── lexical/                    aynı dört dosya, sözlüksel yedek backend için
└── README.md                       bu dosya
```

## Çalıştırma

```bash
make evaluate            # transformer backend  -> evaluation/results/
make evaluate-lexical    # sözlüksel yedek      -> evaluation/results/lexical/
```

veya doğrudan `backend/` içinden:

```bash
python scripts/evaluate_matcher.py --transformer   # gerçek MiniLM modeli
python scripts/evaluate_matcher.py                 # deterministik sözlüksel yedek
```

| Bayrak | Etki |
|---|---|
| _(yok)_ | Deterministik sözlüksel yedek backend ile çalışır (hızlı, model indirmez) |
| `--transformer` | Gerçek `sentence-transformers` modelini kullanır |
| `--dataset PATH` | Başka bir veri seti dosyası kullanır |
| `--output-dir PATH` | Çıktı dizinini değiştirir |
| `--timestamp ISO8601` | Sonuçlara yazılacak zaman damgasını sabitler (CI için) |
| `--limit N` | Yalnızca ilk N çifti işler (duman testi) |
| `--no-figures` | PNG üretimini atlar |

**Çıktı dizini backend'e göre seçilir**, bayrağa göre değil: transformer
çalıştırması `results/`, sözlüksel çalıştırma `results/lexical/` altına yazar.
Böylece bayraksız bir çalıştırma, yayımlanan transformer sonuçlarının üzerine
sessizce yazamaz.

Çıkış kodları: `0` başarılı · `2` veri seti bozuk · `3` en az bir çift analiz
edilemedi · `4` `--transformer` istendi ama model yüklenemedi ve motor sessizce
sözlüksel yedeğe düştü (bu sonuçlar transformer sonucu olarak yayımlanmamalıdır).

### Bağımlılıklar

Betik `matplotlib` (grafikler), `scipy` (Spearman) ve `scikit-learn`
(sınıflandırma metrikleri) kullanır. Son ikisi zaten backend'in çalışma zamanı
bağımlılıklarıdır; `matplotlib` `backend/requirements-dev.txt` içinde listelenir.

## Veri seti

`datasets/synthetic_pairs.json` — sürüm `1.0.0`, **32 etiketli CV/ilan çifti**.

| Dağılım | |
|---|---|
| Etiket | 11 `high` · 11 `medium` · 10 `low` |
| Dil | 15 Türkçe · 11 İngilizce · 6 karışık (TR CV ↔ EN ilan veya tersi) |
| Roller | backend, frontend, full-stack, veri bilimi, ML, DevOps, mobil, QA, gömülü, veri mühendisliği |
| Uzunluk | her CV ve her ilan 150–350 kelime (yükleyici bunu doğrular) |
| Altın etiket | 32 ilanda toplam 291 zorunlu beceri etiketi |

Her çift şunları taşır:

| Alan | Anlamı |
|---|---|
| `id` | `pair-01` … `pair-32` |
| `role`, `domain` | ilanın açtığı pozisyon ve geniş alanı |
| `cv_language`, `job_language`, `language` | `tr` / `en`; ikisi farklıysa `language` = `mixed` |
| `expected_label` | insan tarafından atanan bant: `low` / `medium` / `high` |
| `expected_score_range` | insan değerlendiricinin o çift için doğru saydığı 0–100 aralığı |
| `rationale` | etiketin **neden** verildiğini anlatan tek cümle |
| `cv_text`, `job_text` | tamamen sentetik iki belge |
| `required_skills_truth` | ilanın gerçekten **zorunlu** tuttuğu teknolojiler |

Belgelerin tamamı uydurmadır. Adaylar `Aday A`…`Aday Z` ve
`Candidate B`…`Candidate Z` olarak geçer; dosyada gerçek bir kişi, **hiçbir
e-posta adresi, telefon numarası veya bağlantı** ve gerçek bir şirket çalışanı
yoktur. İşveren adları da uydurmadır.

### Etiketler nasıl verildi

`expected_label` ve `expected_score_range` **çifti** tanımlar, motoru değil.
İkisi de `docs/scoring.md` §5'teki bant tanımlarına bakılarak, değerlendirme
betiği ilk kez çalıştırılmadan **önce** yazıldı ve o günden beri
değiştirilmedi. Aşağıdaki metriklerden biri kötü görünüyorsa, veri setine
dokunulmamış ve metrik olduğu gibi raporlanmıştır.

`required_skills_truth` yalnızca ilanın "aranan nitelikler" bloğunun zorunlu
tuttuklarını listeler — sorumluluklar bölümünde geçenleri veya tercih
sebeplerini değil. Teknoloji, taksonomide varsa taksonominin kanonik yazımıyla,
yoksa ilanın kendi yazımıyla kaydedilir. 291 altın etiketin 11'i (`Selenium`,
`Playwright`, `SwiftUI`, `UIKit`, `Embedded Linux`, `Yocto`, `Buildroot`)
taksonomide bulunmayan teknolojileri adlandırır; motor bunları tanımı gereği
çıkaramaz. Bu etiketler bilerek veri setinde bırakıldı — çıkarmak recall'ü
yapay olarak yükseltirdi — ve betik beceri metriğini iki kez raporlar: bir kez
tüm altın etiketlere, bir kez de taksonominin ifade edebildiği alt kümeye karşı.

## Metrikler

### Skordan banda geçiş

`docs/scoring.md` §5 beş bant tanımlar; veri seti üç etiket kullanır. Betik
bunları tek bir yerde şu şekilde birleştirir:

| Tahmin edilen skor | Motor bandı | Veri seti etiketi |
|---|---|---|
| 0 – 39 | `low` | **low** |
| 40 – 59 | `improvable` | **medium** |
| 60 – 74 | `moderate` | **medium** |
| 75 – 89 | `strong` | **high** |
| 90 – 100 | `excellent` | **high** |

### Her metrik ne ölçüyor

| Metrik | Ne ölçer |
|---|---|
| **MAE** | Tahmin edilen skorun `expected_score_range` orta noktasından ortalama mutlak sapması. Bir *kalibrasyon* ölçüsüdür: "motor 72 dediğinde insan da 72 der miydi?" sorusunu yanıtlar. Doğru banda düşen ama bandın yanlış yerine oturan bir skoru da cezalandırdığı için buradaki en sert sayıdır. |
| **RMSE / medyan / maksimum mutlak hata** | Aynı hatanın tek bir kötü çifte daha duyarlı (RMSE) ve daha duyarsız (medyan) okunuşları. |
| **Beklenen aralığa düşme oranı** | Tahminin insan aralığının içinde kalma sıklığı — "yakın" değil, "içinde". |
| **Spearman ρ** | Tahmin edilen skor ile beklenen etiket sırası (`low`=0, `medium`=1, `high`=2) arasındaki sıra korelasyonu. Bir *ayırt etme* ölçüsüdür: bir işe alım aracının asıl kullanıldığı şey olan sıralamayı ölçer. Sabit bir kaymadan etkilenmez, bu yüzden MAE kötüyken bile yüksek olabilir — bu bileşim tam olarak "iyi sıralayan ama kötü kalibre edilmiş" bir skorlayıcının imzasıdır. |
| **Accuracy** | Tahmin edilen bandın insan etiketiyle birebir örtüştüğü çiftlerin oranı. |
| **Macro-F1** | Sınıf bazındaki F1'lerin, destek sayısına göre ağırlıklandırılmadan ortalaması. Hiç `high` tahmin etmeyen bir model, tahmin ettiği iki sınıfın arkasına saklanamaz; üç sınıflı bir problemde accuracy'den daha dürüst olan metrik budur. |
| **Karışıklık matrisi** | Satır = insan etiketi, sütun = tahmin edilen bant. `high → medium` hücresindeki kütle düşük puanlamayı, `low → medium` hücresindeki kütle zayıf uyumlara fazla cömert davranmayı gösterir. |
| **Skor dağılımı** | Min / çeyrekler / medyan / ortalama / maks / standart sapma ve etiket bazında dağılım. Skorların yapay biçimde 80–100 aralığına sıkışmadığının ve üç etiket grubunun birbirinden ayrıldığının kanıtı. |
| **Beceri çıkarımı P/R/F1** | `job.required_skills` içindeki kanonik adların `required_skills_truth` ile karşılaştırması, tüm çiftler üzerinde havuzlanarak (micro). Ayrıştırıcı bir tercih sebebini veya bir sorumluluk cümlesini zorunlu gereksinime yükselttiğinde precision, bir gereksinimi kaçırdığında recall düşer. Hem tüm altın etiketlere hem de taksonomide karşılığı olan alt kümeye karşı, ayrıca çift bazında macro-F1 olarak raporlanır. |

## Son çalıştırma sonuçları

Aşağıdaki tablolar `results/summary.md` ve `results/lexical/summary.md`
dosyalarından kopyalanmıştır; yetkili kaynak bu README değil, o dosyalardır.
Veri seti `v1.0.0`, sha256 `3a1fbfa2dff20a67…`, taksonomi `1.0.0`, skorlama
sözleşmesi `1.0`, 32/32 çift analiz edildi.

**Backend: `sentence_transformers` (`paraphrase-multilingual-MiniLM-L12-v2`, 384 boyut)**

| Metrik | Değer |
|---|---|
| MAE | **8.50** |
| RMSE | 9.70 |
| Medyan mutlak hata | 7.74 |
| Maksimum mutlak hata | 21.69 |
| Beklenen aralığa düşen | 18/32 (%56.2) |
| Spearman ρ | **0.9344** (p = 5.5e-15) |
| Bant doğruluğu | **%81.2** |
| Macro-F1 | **0.8130** |

Sınıf bazında:

| Etiket | Precision | Recall | F1 | n |
|---|---|---|---|---|
| low | 1.000 | 0.900 | 0.947 | 10 |
| medium | 0.647 | 1.000 | 0.786 | 11 |
| high | 1.000 | 0.545 | 0.706 | 11 |

Karışıklık matrisi (satır = beklenen, sütun = tahmin):

| | low | medium | high |
|---|---|---|---|
| **low** | 9 | 1 | 0 |
| **medium** | 0 | 11 | 0 |
| **high** | 0 | 5 | 6 |

Skor dağılımı: min 17.8 · medyan 53.8 · ortalama 53.9 · maks 79.3 · sd 19.0

| Beklenen etiket | n | min | ortalama | maks |
|---|---|---|---|---|
| low | 10 | 17.8 | 29.9 | 41.7 |
| medium | 11 | 43.3 | 55.1 | 70.8 |
| high | 11 | 67.2 | 74.4 | 79.3 |

Zorunlu beceri çıkarımı (291 altın etiket, backend'den bağımsız):

| | Precision | Recall | F1 |
|---|---|---|---|
| Tüm etiketler | 0.972 | 0.949 | 0.960 |
| Yalnızca taksonomideki etiketler | 0.972 | 0.986 | 0.979 |

Taksonomide karşılığı olmayan 11 etiket: `Playwright` (3), `Selenium` (3),
`Yocto`, `Buildroot`, `Embedded Linux`, `SwiftUI`, `UIKit`. Bunlar taksonomiye
eklenmesi gereken gerçek boşluklardır.

### Aynı veri seti, sözlüksel yedek backend

`results/lexical/summary.md`:

| Metrik | transformer | sözlüksel yedek |
|---|---|---|
| MAE | **8.50** | 18.34 |
| RMSE | **9.70** | 21.23 |
| Beklenen aralığa düşen | **18/32** | 11/32 |
| Spearman ρ | 0.9344 | **0.9438** |
| Bant doğruluğu | **%81.2** | %46.9 |
| Macro-F1 | **0.8130** | 0.3799 |
| `high` recall | 0.545 | 0.000 |
| Skor aralığı | 17.8 – 79.3 | 14.7 – 58.4 |

Sözlüksel backend sıralamayı neredeyse aynı isabetle koruyor (ρ = 0.94) ancak
mutlak skorları sistematik olarak aşağı çekiyor: hiçbir çifti `high` bandına
çıkaramıyor, en yüksek skoru 58.4'te kalıyor. Bunun nedeni sınıflandırıcı değil,
bu backend'in kendi kalibrasyon çıpaları (`model_manager.py` içinde taban 0.30,
tavan 0.82) ile skorlama sözleşmesinin sözlüksel backend'e uyguladığı 0.45
güven tavanıdır. Yedek backend bir *sıralama* aracı olarak okunmalıdır; API
zaten bunu `model_info.is_degraded = true` ile bildirir.

## Dürüst yorum

- **Sıralama güçlü, mutlak kalibrasyon iyi ama mükemmel değil.** ρ = 0.93 aynı
  ilana gönderilen CV'leri güvenilir biçimde sıralayabildiğimizi gösteriyor.
  MAE 8.5 ise "72 mi 80 mi" sorusunda ±8 puanlık bir belirsizlik demektir.
- **Üst bantta muhafazakârız.** 11 `high` çiftin 5'i `medium` olarak
  sınıflandırıldı (67.2–74.8, yani 75 eşiğinin hemen altı); buna karşılık
  hiçbir `low` veya `medium` çift yanlışlıkla `high` bandına çıkmadı
  (precision 1.000). Bir işe alım aracı için yanılmanın güvenli yönü budur,
  ancak iyileştirme aranacaksa bakılacak yer bant sınırı ile semantik tavandır.
- **Beceri çıkarımı en güçlü bileşen.** F1 = 0.96, taksonomi kapsamı
  düzeltildiğinde 0.98. Kalan hataların çoğu taksonomi boşluğu, algoritma
  hatası değil.
- **Sentetik veri bir üst sınır değildir.** Aşağıdaki kısıtlar okunmadan bu
  sayıların hiçbiri alıntılanmamalıdır.

## Bilinen kısıtlar

1. **Veri sentetiktir ve tamamını tek bir kişi yazmıştır.** Gerçek CV'ler daha
   dağınıktır: tutarsız başlıklar, iki sütunlu PDF düzenleri, tek cümlede
   karışan diller, kısaltmalar, boşluklar, altı farklı biçimde yazılmış
   tarihler. Bu 32 belge bunlardan temizdir; dolayısıyla buradaki her sayı saha
   performansının **iyimser** bir tahminidir.
2. **Etiketler tek bir kişinin yargısıdır.** İkinci bir etiketleyici yoktur, bu
   yüzden raporlanabilecek bir etiketleyiciler arası uyum ölçüsü de yoktur.
   Başka bir değerlendirici birkaç çifti `medium` ile `high` arasında
   kaydırabilirdi.
3. **`expected_score_range` bir ölçek hakkında yargıdır, mutlak gerçek
   değildir.** Hiç kimse bir çiftin "nesnel olarak 82" olduğunu söyleyemez. Bu
   orta noktalara göre hesaplanan MAE, `docs/scoring.md` bant tanımlarıyla
   uyumu ölçer; daha fazlasını değil. İki başlık metrikten savunulabilirliği
   yüksek olanı Spearman ρ'dur.
4. **32 çift azdır.** Sınıf başına 10–11 çiftle tek bir çift doğruluğu yaklaşık
   3 puan oynatır. Bu metriklerin güven aralıkları geniştir ve betik bunları
   hesaplamaz; ~5 puandan küçük farkları gürültü sayın.
5. **Veri seti ile motor aynı sözlüğü paylaşıyor.** İlanları yazan kişi
   taksonomiyi okumuştu. Gerçek ilanlar taksonominin hiç görmediği adlar
   kullanır; taksonomi dışı kalan 11 altın etiket, bu boşluğun sahadaki
   büyüklüğüne dair yalnızca bir ipucudur.
6. **Demografik veya adillik değerlendirmesi yapılmamıştır.** Motor üniversite
   adını bilerek yok sayar ve PII filtresi yaş, cinsiyet ve kimlik numarasını
   ayrıştırmadan önce siler; ancak bu veri seti *skorların* aday grupları
   arasında eşit davranıp davranmadığını sınamaz. Bu iş yapılmadı.
7. **Çiftler bağımsız tekil karşılaştırmalardır.** Buradaki hiçbir şey, tek bir
   ilana başvuran gerçek bir aday havuzu içindeki sıralama kalitesini ölçmez —
   oysa araç ölçekte tam olarak böyle kullanılırdı.

## Demo verisinin yeniden üretilmesi

`backend/app/data/demo_scenarios.json` içindeki üç tek tıklamalık demo senaryosu
aynı sentetik üslupla yazılmıştır ve kardeş bir betikle yeniden üretilir:

```bash
cd backend
python scripts/create_demo_data.py           # scripts/demo_source/ içinden yeniden üret
python scripts/create_demo_data.py --check   # CI: dosya bayatsa hata ver
```

Betik her senaryoyu `DemoScenario` şemasına karşı doğrular, iki belgenin
üzerinden üretimdeki PII filtresini geçirir (böylece depoya işlenmiş bir demo
asla kişisel veri taşıyamaz) ve son olarak yazdığı dosyayı uygulamanın kendi
`load_demo_scenarios()` fonksiyonuyla geri okur — yani `0` ile biten bir
çalıştırma, uygulamanın bu veriyle açılabildiğini kanıtlar. Demo senaryolarının
taşıdığı `expected_band` alanı çiftin *tasarım amacını* belirtir; demoda
görünen skor her zaman, bir kullanıcı yüklemesinin geçtiği boru hattı
tarafından canlı olarak hesaplanır.
