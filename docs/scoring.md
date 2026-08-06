# Skor Hesaplama

## 1. Formül

```
overall = Σ ( sub_score_i × weight_i )     ,  Σ weight_i = 1.0
```

| Bileşen | Ağırlık | Kaynak modül |
|---|---|---|
| `semantic_similarity` | 0.25 | `matching/semantic_matcher.py` |
| `required_skills` | 0.25 | `matching/skill_matcher.py` |
| `preferred_skills` | 0.10 | `matching/skill_matcher.py` |
| `experience` | 0.15 | `matching/experience_matcher.py` |
| `education` | 0.08 | `matching/education_matcher.py` |
| `keyword_coverage` | 0.07 | `matching/keyword_matcher.py` |
| `project_relevance` | 0.10 | `matching/project_matcher.py` |

Ağırlıklar `Settings.matching_weights` içinden gelir ve `MATCHING_WEIGHTS`
ortam değişkeniyle (JSON) değiştirilebilir. Toplam 1.0 değilse uygulama
**başlangıçta hata verip durur** (`Settings._validate_weight_sum`).

## 2. Alt skorların tanımı

### 2.1 Zorunlu yetkinlik uyumu (`required_skills`)

```
score = 100 × ( Σ w(match) ) / ( Σ w(requirement) )
w(requirement) = 1.0
w(match)       = confidence × status_factor
status_factor  = 1.0 (matched) | 0.5 (partial) | 0.0 (missing)
```

İlanda zorunlu beceri tespit edilemediyse bileşen `data_available=false`
işaretlenir ve **ağırlığı diğer bileşenlere yeniden dağıtılır** — eksik veri
0 puan olarak sayılmaz.

### 2.2 Tercih edilen yetkinlik uyumu (`preferred_skills`)

Aynı formül, tercih edilen beceriler üzerinden. Tercih edilen beceri yoksa
bileşen veri dışıdır.

### 2.3 Semantik uyum (`semantic_similarity`)

Tek bir "tüm CV ↔ tüm ilan" kosinüsü **kullanılmaz**. Dört ayrı karşılaştırma
yapılır ve ağırlıklı ortalaması alınır:

| Karşılaştırma | Ağırlık |
|---|---|
| CV özeti ↔ ilan görev tanımı | 0.25 |
| Deneyim maddeleri ↔ sorumluluklar (en iyi eşleşmelerin ortalaması) | 0.35 |
| Proje açıklamaları ↔ sorumluluklar | 0.25 |
| Beceri bağlamı ↔ ilan teknik gövdesi | 0.15 |

Elde edilen ham kosinüs `raw` şu şekilde kalibre edilir:

```
calibrated = clamp( (raw − SEMANTIC_FLOOR) / (SEMANTIC_CEILING − SEMANTIC_FLOOR), 0, 1 )
score      = 100 × calibrated
```

`SEMANTIC_FLOOR=0.15`, `SEMANTIC_CEILING=0.78`. Gerekçe: çok dilli MiniLM
modelinde ilgisiz iki teknik metin bile ~0.15–0.30 bandında kosinüs üretir;
ham değeri doğrudan yüzdeye çevirmek her CV'ye yapay bir taban puan verirdi.
Tavan 0.78'dir çünkü aynı rol için yazılmış farklı iki metin pratikte
0.75–0.85 aralığında doyuma ulaşır.

Sözlüksel yedek backend kullanıldığında aynı kalibrasyon uygulanır ancak
bileşen güveni 0.45 ile sınırlanır.

### 2.4 Deneyim uyumu (`experience`)

```
ratio = detected_years / required_years
score = 100                       , ratio ≥ 1.0
      = 55 + 45 × (ratio − 0.5)/0.5 , 0.5 ≤ ratio < 1.0
      = 110 × ratio                 , ratio < 0.5
```

- İlan süre belirtmiyorsa: `NOT_REQUIRED`, bileşen veri dışı.
- CV'den güvenilir süre çıkarılamazsa: `UNDETERMINED`, bileşen veri dışı.
  **"0 yıl" varsayılmaz.**
- Örtüşen dönemler birleştirilir (interval merge), staj süresi ayrı tutulur ve
  profesyonel deneyimin %50'si ağırlığıyla sayılır.
- Ayrıca deneyim metinleri ile ilan sorumlulukları arasındaki semantik benzerlik
  ±10 puanlık bir alan uyumu düzeltmesi uygular.

### 2.5 Eğitim uyumu (`education`)

Yalnızca ilan gereksinimi üzerinden puanlanır. Üniversite adı, prestij veya
sıralama **hiçbir şekilde** kullanılmaz.

| Durum | Puan |
|---|---|
| Derece seviyesi ≥ istenen ve alan eşleşiyor | 100 |
| Derece seviyesi ≥ istenen, alan eşleşmiyor | 75 |
| Devam ediyor ve ilan öğrenci/yeni mezun kabul ediyor | 85 |
| Devam ediyor, ilan tamamlanmış derece istiyor | 55 |
| Derece seviyesi bir kademe altında | 45 |
| İki+ kademe altında | 20 |
| İlan eğitim istemiyor | veri dışı |
| CV'de eğitim tespit edilemedi | veri dışı (düşük güven notu) |

### 2.6 Anahtar kelime kapsamı (`keyword_coverage`)

İlandan çıkarılan role özgü terimler (beceri olmayan; ör. "ölçeklenebilirlik",
"mikroservis mimarisi", "A/B testi") CV'de doğal biçimde geçiyor mu.
`score = 100 × covered / total`. Terim sayısı 3'ten azsa bileşen veri dışıdır.

### 2.7 Proje uygunluğu (`project_relevance`)

```
score = 100 × ( 0.6 × calibrated_best_similarity + 0.4 × technology_overlap )
```

CV'de proje bölümü yoksa bileşen veri dışıdır (0 puan verilmez).

## 3. Eksik veri politikası

`data_available=false` olan bileşenlerin ağırlığı, kalan bileşenlere
ağırlıkları oranında dağıtılır:

```
effective_weight_i = weight_i / Σ_{j ∈ available} weight_j
```

Bu sayede "ilan eğitim istemiyor" durumu skoru aşağı çekmez. Dağıtılan ağırlık
`MatchScoreBreakdown.weights_used` içinde raporlanır; `components_without_data`
alanı hangi bileşenlerin dışarıda kaldığını listeler.

## 4. Güven (confidence)

Her alt skorun kendi güveni vardır. Genel güven:

```
overall_confidence = Σ ( confidence_i × effective_weight_i )
```

Güven düşüren etkenler: sözlüksel yedek backend, tespit edilemeyen bölümler,
tarih ayrıştırmasında belirsizlik, az sayıda zorunlu beceri, kısa CV.

## 5. Skor bantları

| Aralık | Bant | TR |
|---|---|---|
| 0–39 | `low` | Düşük uyum |
| 40–59 | `improvable` | Geliştirilebilir |
| 60–74 | `moderate` | Orta uyum |
| 75–89 | `strong` | Güçlü uyum |
| 90–100 | `excellent` | Çok güçlü uyum |

## 6. Eşleşme güven tavanları

Bir eşleşmenin güveni, onu üreten tekniğin tavanını aşamaz:

| Teknik | Tavan |
|---|---|
| exact | 1.00 |
| normalized | 0.99 |
| alias | 0.98 |
| token | 0.92 |
| fuzzy | 0.88 |
| semantic | 0.82 |

`SKILL_MATCH_THRESHOLD` (0.72) altındaki adaylar `matched` sayılmaz;
`PARTIAL_MATCH_THRESHOLD` (0.55) ile eşik arasındakiler `partial` olur.

## 7. Doğrulanabilirlik

`backend/tests/unit/test_score_calculator.py` şunları doğrular: ağırlık
toplamı, yeniden dağıtım matematiği, her alt skorun sınır davranışı, eksik veri
senaryoları ve `overall_score` ile `sub_scores` arasındaki tutarlılık.
`evaluation/` altındaki script sentetik veri setiyle MAE/Spearman/Macro-F1
üretir; sonuçlar `evaluation/results/` içine yazılır.
