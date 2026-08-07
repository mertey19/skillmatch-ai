[English](README.md) | Türkçe

# SkillMatch AI

Açıklanabilir, çok dilli ve gizlilik öncelikli CV–iş ilanı eşleştirme platformu.

> Bir CV ile bir iş ilanını karşılaştırır; **neden** o puanı aldığını açıklayan
> yedi alt skor, eşleşen/eksik yetkinlik dökümü ve uygulanabilir CV geliştirme
> önerileri üretir. Anahtar kelime saymaz, tek bir kosinüs benzerliği göstermez.

<p align="left">
  <a href="https://github.com/mertey19/skillmatch-ai/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/mertey19/skillmatch-ai/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/mertey19/skillmatch-ai/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/mertey19/skillmatch-ai?display_name=tag"></a>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.7%20strict-3178C6?logo=typescript&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
</p>

> **Canlı demo yakında.** Uygulama şimdilik `docker compose up --build` ile
> yerel olarak çalıştırılabiliyor; aşağıdaki ekran görüntüleri o build’den
> alınmıştır.

---

## Problem

İş arayanlar bir ilana başvururken CV'lerinin o ilana ne kadar uyduğunu
göremez. Piyasadaki çoğu "ATS uyum" aracı ya bir anahtar kelime sayacıdır ya da
tek bir yapay zekâ puanı verip nedenini açıklamaz. İkisi de aynı iki sorunu
üretir: **hangi becerinin eksik olduğu belli değildir** ve **puanın nereden
geldiği doğrulanamaz**.

Bu proje şu soruya cevap verir: *"CV'm bu ilana neden %72 uyuyor, %100
uymuyor?"*

## Bu proje ne yapar

- CV'yi (PDF/DOCX) ve iş ilanını (metin, PDF, DOCX, TXT) ayrıştırır.
- Türkçe ve İngilizce belgeleri, **karışık dil çiftleri dahil** destekler
  (Türkçe CV ↔ İngilizce ilan).
- 199 kanonik beceriden oluşan bir taksonomi ve alias sözlüğü ile yetkinlik
  çıkarır (`Postgres → PostgreSQL`, `K8s → Kubernetes`, `makine öğrenmesi →
  Machine Learning`).
- Zorunlu ve tercih edilen beceri beklentilerini ilan metninden ayırır.
- Deneyim sürelerini örtüşen dönemleri tek kez sayarak hesaplar; stajı ayrı
  tutar.
- Eğitim uyumunu **yalnızca ilan gereksinimi** üzerinden değerlendirir
  (üniversite adı/prestij kullanılmaz).
- Yedi ayrı alt skoru ağırlıklandırarak 0–100 arası bir genel puan üretir.
- Her alt skoru, kanıtlarıyla birlikte açıklar.
- Yalan bilgi eklemeyi asla önermeyen CV geliştirme önerileri üretir.
- Sonucu JSON ve PDF olarak dışa aktarır.
- Kullanıcı belgelerini **kalıcı olarak saklamaz**.

## Bu proje ne yapmaz

- Bir adayı "uygun / uygun değil" olarak sınıflandırmaz; işe alım kararı aracı
  değildir.
- Taranmış (görüntü tabanlı) PDF'leri okumaz — OCR bu sürümde yoktur, ancak
  tespit edilip kullanıcıya açıkça bildirilir.
- İsim, yaş, cinsiyet, uyruk, fotoğraf gibi kişisel özellikleri puanlamaz.
- Sahip olmadığınız bir beceriyi CV'nize eklemenizi önermez.

---

## Demo

| | |
|---|---|
| ![Ana sayfa](docs/screenshots/01-home.png) | ![Yükleme ekranı](docs/screenshots/02-analysis-form.png) |
| **Ana sayfa** — problem, özellikler ve tek tıkla demo | **Analiz ekranı** — CV yükleme + ilan metni/dosyası |
| ![Sonuç](docs/screenshots/04-results.png) | ![Karşılaştırma](docs/screenshots/05-comparison.png) |
| **Sonuç** — genel skor, yedi alt skor, radar ve bar grafikleri | **Detaylı karşılaştırma** — eşleşen / kısmi / eksik yetkinlikler |
| ![Öneriler](docs/screenshots/06-recommendations.png) | ![Metodoloji](docs/screenshots/07-methodology.png) |
| **CV önerileri** — önceliklendirilmiş, gerekçeli | **Metodoloji** — ağırlıklar, kalibrasyon, gerçek metrikler |

Ayrıca: [analiz ilerleme ekranı](docs/screenshots/03-progress.png),
[mobil ana sayfa](docs/screenshots/08-mobile-home.png),
[mobil sonuç ekranı](docs/screenshots/09-mobile-results.png).

> Ekran görüntüleri, çalışan yığına karşı Playwright ile otomatik olarak
> alınmıştır; hiçbiri mockup değildir. Aşağıdaki sayılar da bu depodaki üç
> sentetik demo senaryosunun **gerçek** çalıştırma çıktısıdır.

Üç senaryo da kullanıcı yüklemesiyle **aynı boru hattından** geçer; hiçbir
sonuç önceden hesaplanmış değildir.

| Senaryo | Rol | Genel skor | Bant | Güven |
|---|---|---|---|---|
| `strong-python-backend` | Junior Python Backend Developer | **78.5** | Güçlü uyum | 0.94 |
| `moderate-ml-engineer` | Machine Learning Engineer | **51.5** | Geliştirilebilir | 0.89 |
| `weak-devops-frontend` | Senior DevOps Engineer | **15.6** | Düşük uyum | 0.80 |

Alt skor kırılımı (aynı çalıştırma, `sentence-transformers` backend'i):

| Alt skor | strong | moderate | weak |
|---|---|---|---|
| Semantik uyum | 71.5 | 50.5 | 28.6 |
| Zorunlu yetkinlikler | 98.5 | 48.4 | 2.3 |
| Tercih edilen yetkinlikler | 61.9 | 0.0 | 0.0 |
| Deneyim | 100.0 | 98.4 | 34.4 |
| Eğitim | 100.0 | 75.0 | 0.0 |
| Anahtar kelime kapsamı | 32.1 | 48.1 | 3.6 |
| Proje uygunluğu | 45.4 | 26.2 | 11.9 |

Aynı üç senaryo sözlüksel yedek backend ile (model indirilmeden) çalıştırıldığında
sırasıyla **59.5 / 35.7 / 4.9** üretir. Sıralama korunur ama semantik bileşen
çöker — bu yüzden yedek backend kullanıldığında sonuç `is_degraded` işaretiyle
döner ve arayüzde uyarı gösterilir.

---

## Mimari

```mermaid
flowchart LR
    U[User] --> F[React Frontend]
    F --> A[FastAPI REST API]
    A --> V[File Validation]
    V --> P[PDF and DOCX Parsers]
    P --> N[NLP Pipeline]
    N --> S[Skill Extraction]
    N --> E[Experience Extraction]
    N --> D[Education Extraction]
    S --> M[Matching Engine]
    E --> M
    D --> M
    M --> C[Score Calculator]
    C --> R[Recommendation Engine]
    R --> O[Analysis Result]
    O --> F
    O --> J[JSON Report]
    O --> PDF[PDF Report]
```

Katman kuralı: `app/api/routes/*` içinde **hiçbir** NLP, ayrıştırma veya
skorlama kodu bulunmaz; route'lar yalnızca `AnalysisService`'i çağırır. Domain
katmanı FastAPI'yi import etmez, bu yüzden HTTP olmadan test edilebilir.
Ayrıntı: [`docs/architecture.md`](docs/architecture.md).

### Analiz aşamaları

```
queued → extracting_text → parsing_documents → extracting_features
       → matching → generating_recommendations → generating_report → completed
```

Arayüzdeki ilerleme çubuğu bu aşama sırasından türetilir
(`progress_ratio`), bir zamanlayıcıdan değil. Sahte ilerleme animasyonu yoktur.

---

## Teknoloji yığını

**Frontend** — React 19, TypeScript (strict), Vite 6, Tailwind CSS 3.4,
Radix UI primitifleri (shadcn/ui deseni), React Router 7, TanStack Query 5,
React Hook Form + Zod, Axios, Recharts, lucide-react, Framer Motion.

**Backend** — Python 3.12+, FastAPI, Uvicorn, Pydantic v2, pydantic-settings,
PyMuPDF (+ pypdf yedeği), python-docx, RapidFuzz, scikit-learn, NumPy,
sentence-transformers / Hugging Face Transformers / PyTorch (opsiyonel),
ReportLab, tenacity.

**Kalite** — pytest + pytest-cov + httpx, Ruff, mypy (strict), Vitest +
React Testing Library, Playwright, ESLint, Prettier.

**DevOps** — Docker multi-stage build, Docker Compose, Nginx, GitHub Actions,
healthcheck, non-root container kullanıcıları.

---

## NLP yaklaşımı

### Embedding katmanı — üç kademeli

`ModelManager` süreç başına **bir kez** en iyi mevcut backend'i seçer:

| Öncelik | Backend | Koşul | Sonuç |
|---|---|---|---|
| 1 | `sentence_transformers` | paket kurulu, model erişilebilir | tam kalite |
| 2 | `transformers_mean_pooling` | `transformers` + `torch` var | tam kalite |
| 3 | `lexical_tfidf` | model yok veya kapalı | `is_degraded = true` |

Üçüncü seçenek hash'lenmiş karakter n-gram + kelime n-gram vektörleri üretir;
tamamen deterministik ve çevrimdışıdır. CI bu backend'le çalışır (470 MB model
indirmez), ancak bir kullanıcıya asla sessizce düşük kaliteli sonuç
gösterilmez — arayüz ve rapor bunu açıkça belirtir.

Model: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
(384 boyut, çok dilli). Türkçe CV ↔ İngilizce ilan karşılaştırması bu modelin
çok dilli hizalaması sayesinde çalışır.

### Yetkinlik eşleştirme — altı teknikli kademe

Yalnızca tam metin eşleşmesi kullanılmaz. Her ilan gereksinimi için sırayla:

1. **exact** — kanonik ad eşitliği (tavan güven 1.00)
2. **normalized** — noktalama/boşluk normalize edilmiş eşleşme (0.99)
3. **alias** — taksonomi eş anlamlısı, `Postgres → PostgreSQL` (0.98)
4. **token** — kelime kapsaması (0.92)
5. **fuzzy** — RapidFuzz `token_set_ratio` (0.88)
6. **semantic** — embedding kosinüsü (0.82)

Bir eşleşmenin güveni onu üreten tekniğin tavanını **aşamaz**. Eşik altındaki
adaylar `matched` sayılmaz; `PARTIAL_MATCH_THRESHOLD` ile eşik arası `partial`
olur.

Bağlam duyarlılığı: `CV`, `R`, `C`, `Go`, `AI`, `ML` gibi kısa/çok anlamlı
tokenlar yalnızca `skill_aliases.json` içindeki bağlam koşulu sağlandığında
kabul edilir. `"CV'mi ekte gönderiyorum"` cümlesi *Computer Vision* üretmez.
`"Kubernetes bilgisi aranmamaktadır"` bir gereksinim üretmez.

---

## Skor hesaplama

```
overall = Σ ( sub_score_i × effective_weight_i )
```

| Bileşen | Ağırlık |
|---|---|
| `semantic_similarity` | 0.25 |
| `required_skills` | 0.25 |
| `preferred_skills` | 0.10 |
| `experience` | 0.15 |
| `education` | 0.08 |
| `keyword_coverage` | 0.07 |
| `project_relevance` | 0.10 |

Ağırlıklar `MATCHING_WEIGHTS` ortam değişkeninden değiştirilebilir. **Toplam
1.0 değilse uygulama başlangıçta hata verip durur** — bu bir unit test ile de
doğrulanır.

### Eksik veri politikası

İlan eğitim gereksinimi belirtmiyorsa "eğitim uyumu 0" verilmez: bileşen
`data_available=false` işaretlenir ve ağırlığı kalan bileşenlere oranlarınca
dağıtılır. Dağıtılmış ağırlıklar `weights_used` alanında raporlanır.

### Semantik kalibrasyon

Ham kosinüs doğrudan yüzdeye çevrilmez. Çok dilli MiniLM'de ilgisiz iki teknik
metin bile ~0.15–0.30 bandında kosinüs üretir:

```
calibrated = clamp( (raw − 0.15) / (0.78 − 0.15), 0, 1 )
```

Bu depoda ölçülen gerçek değerler (`paraphrase-multilingual-MiniLM-L12-v2`):

| Metin çifti | Ham kosinüs | Kalibre skor |
|---|---|---|
| Alakasız (TR blog ↔ EN DevOps ilanı) | −0.035 | 0.0 |
| Alakasız (restoran müdürü ↔ DevOps) | 0.283 | 21.1 |
| Zayıf (frontend CV ↔ DevOps ilanı) | 0.242 | 14.6 |
| Orta (ML CV ↔ ML ilanı, eksik araçlar) | 0.564 | 65.7 |
| Güçlü (TR backend CV ↔ EN backend ilanı) | 0.640 | 77.7 |
| Çok güçlü (EN backend CV ↔ EN backend ilanı) | 0.730 | 92.1 |

Tam formüller, deneyim/eğitim tabloları ve güven hesabı:
[`docs/scoring.md`](docs/scoring.md).

### Skor bantları

| Aralık | Bant |
|---|---|
| 0–39 | Düşük uyum |
| 40–59 | Geliştirilebilir |
| 60–74 | Orta uyum |
| 75–89 | Güçlü uyum |
| 90–100 | Çok güçlü uyum |

---

## Gizlilik

- Yüklenen belgeler geçici dosyada işlenir ve `finally` bloğunda silinir.
- `ParsedCV` / `AnalysisResult` şemalarında **ham metin alanı yoktur** — bu bir
  politika değil, tip düzeyinde bir kısıttır.
- PII (e-posta, telefon, adres, T.C. kimlik, doğum tarihi, cinsiyet/medeni
  durum/uyruk/din) ayrıştırmadan **önce** maskelenir ve hiçbir alt skora girmez.
- Analiz sonucu bellekte, varsayılan 30 dakika TTL ile tutulur; süre dolunca
  otomatik silinir. `DELETE /api/v1/analyses/{id}` ile anında silinebilir.
- Loglarda belge metni, isim, e-posta, telefon veya kanıt alıntısı bulunmaz;
  bu kural `assert_no_document_text()` ile test edilir.
- Tarayıcıda CV içeriği `localStorage`'a yazılmaz; üçüncü taraf analitik yoktur.

Ayrıntı: [`docs/privacy.md`](docs/privacy.md).

### Dosya güvenliği

Uzantıya tek başına güvenilmez: PDF için `%PDF-` imzası, DOCX için geçerli ZIP
+ `word/document.xml` varlığı doğrulanır. Zip-slip ve zip-bomb kontrolü,
dosya adı temizliği (path traversal koruması), boyut limitleri (CV 10 MB,
ilan 5 MB) uygulanır.

---

## Kurulum

### Docker (önerilen)

```bash
docker compose up --build
```

- Arayüz: <http://localhost:8080>
- API dokümantasyonu: <http://localhost:8000/docs>

İlk çalıştırmada backend konteyneri embedding modelini (~470 MB) indirir; bu
indirme `model-cache` adlı bir Docker volume'unda saklandığı için sonraki
kalkışlar hızlıdır. Modelsiz, küçük bir imaj istiyorsanız
`docker-compose.yml` içindeki `INSTALL_ML` argümanını `"false"` yapın — sistem
sözlüksel yedek backend'le çalışır ve sonuçları `is_degraded` olarak işaretler.

Üretim TLS, hız sınırlama, hazırlık kontrolleri ve tek işlem kısıtı için
[`docs/deployment.md`](docs/deployment.md) bölümüne bakın.

### Yerel kurulum

Gereksinimler: Python 3.12+, Node.js 20+.

```bash
make install        # backend + frontend bağımlılıkları
make install-ml     # opsiyonel: torch + sentence-transformers
```

```bash
make backend        # http://127.0.0.1:8000
```

```bash
make frontend       # http://127.0.0.1:5173  (/api isteklerini backend'e proxy'ler)
```

Modeli önceden indirmek için:

```bash
cd backend && python scripts/download_models.py
```

---

## Komutlar

| Komut | Ne yapar |
|---|---|
| `make install` | Tüm bağımlılıkları kurar |
| `make backend` / `make frontend` | Geliştirme sunucularını çalıştırır |
| `make test` | Backend + frontend testlerini çalıştırır |
| `make lint` | Ruff + ESLint |
| `make typecheck` | mypy (strict) + tsc |
| `make format` | Ruff format + Prettier |
| `make e2e` | Playwright uçtan uca testleri |
| `make evaluate` | Değerlendirme script'ini çalıştırır |
| `make openapi` | OpenAPI şemasını `docs/openapi.json` dosyasına yazar |
| `make docker-up` / `make docker-down` | Docker Compose yığını |

---

## API

Tam referans: [`docs/api.md`](docs/api.md). Etkileşimli doküman: `/docs`.

```http
GET    /api/v1/health
GET    /api/v1/readiness
POST   /api/v1/analyses                                  # multipart/form-data
GET    /api/v1/analyses/{id}/status                      # hafif durum sorgusu
GET    /api/v1/analyses/{id}                             # tamamlanmış sonuç
DELETE /api/v1/analyses/{id}
GET    /api/v1/demo-scenarios
POST   /api/v1/demo-scenarios/{scenario_id}/analyses
GET    /api/v1/analyses/{id}/reports/json
GET    /api/v1/analyses/{id}/reports/pdf
```

`POST /analyses` alanları: `cv_file` (zorunlu), `job_file`, `job_text`,
`language_preference`, `include_optional_skills`. `job_file` ve `job_text`'ten
en az biri zorunludur; ikisi birlikte gönderilirse **dosya kullanılır** ve
sonuçtaki `job.parse_warnings` içine bir uyarı eklenir.

Her hata aynı zarfı döner:

```json
{ "error": { "code": "SCANNED_PDF_UNSUPPORTED", "message": "…", "details": null, "request_id": "…" } }
```

---

## Proje yapısı

```
skillmatch-ai/
├── backend/
│   ├── app/
│   │   ├── api/            # route'lar, bağımlılıklar, hata zarfı (iş mantığı yok)
│   │   ├── core/           # config, logging, exceptions, security
│   │   ├── domain/         # enum'lar + AnalysisService / DemoService
│   │   ├── schemas/        # Pydantic sözleşmeleri
│   │   ├── parsers/        # PDF / DOCX / TXT → ParsedCV, ParsedJobDescription
│   │   ├── nlp/            # dil, bölüm, beceri, deneyim, eğitim, anahtar kelime
│   │   ├── matching/       # 6 eşleştirici + skor hesaplayıcı + açıklama üretici
│   │   ├── recommendations/
│   │   ├── reports/        # JSON + PDF dışa aktarım
│   │   ├── privacy/        # dosya doğrulama, PII filtresi, temp dosya yönetimi
│   │   ├── repositories/   # TTL'li bellek içi analiz deposu
│   │   └── data/           # taksonomi, alias, bölüm başlıkları, demo senaryoları
│   ├── tests/              # unit / api / integration
│   └── scripts/            # model indirme, OpenAPI dışa aktarma, değerlendirme
├── frontend/
│   ├── src/
│   │   ├── app/            # App, providers, router
│   │   ├── pages/          # 8 sayfa (route bazlı code splitting)
│   │   ├── components/     # layout, upload, analysis, charts, skills, recommendations, ui
│   │   ├── features/       # analiz API'si, hook'lar, Zod şemaları
│   │   ├── lib/            # api-client, query-client, formatters, constants
│   │   └── styles/         # tasarım token'ları
│   └── tests/e2e/          # Playwright
├── evaluation/             # sentetik veri seti + gerçek metrikler
├── docs/                   # mimari, API, skorlama, gizlilik
└── docker-compose.yml
```

---

## Değerlendirme

`evaluation/datasets/synthetic_pairs.json` içinde **32 etiketli sentetik
CV–ilan çifti** bulunur (11 `high`, 11 `medium`, 10 `low`; 15 TR, 11 EN, 6
karışık dil). `make evaluate` bu çiftleri **gerçek boru hattından** geçirir ve
metrikleri hesaplar. Aşağıdaki tablo `evaluation/results/latest.json`
dosyasından alınmıştır; hiçbiri elle yazılmamıştır.

**Backend: `sentence_transformers` — 32/32 çift, 2026-08-06**

| Metrik | Değer |
|---|---|
| MAE (beklenen aralığın orta noktasına göre) | **8.50** |
| RMSE | 9.70 |
| Beklenen aralığa düşen tahmin | 18/32 (%56.2) |
| Spearman ρ (skor ↔ etiket sırası) | **0.9344** |
| Bant doğruluğu | **%81.2** |
| Macro-F1 | **0.8130** |
| Zorunlu beceri çıkarımı P / R / F1 | 0.972 / 0.949 / **0.960** |

Skor dağılımı gerçekçi bir yayılım gösteriyor — `low` ortalama 29.9, `medium`
55.1, `high` 74.4; hiçbir skor 80–100 aralığına yapay olarak sıkıştırılmadı.

Aynı veri seti sözlüksel yedek backend ile çalıştırıldığında MAE 18.34,
macro-F1 0.38 ve `high` recall 0.000 üretir (`evaluation/results/lexical/`).
Sıralama korunur (ρ = 0.94) ama mutlak kalibrasyon çöker — sonucun
`is_degraded` ile işaretlenmesinin nedeni budur.

Dürüst sınırlamalar ve sınıf bazında kırılım:
[`evaluation/README.md`](evaluation/README.md).

---

## Doğrulama

Bu README'deki her iddia, her push'ta CI'da çalışan bir kontrol tarafından
üretiliyor ([workflow](.github/workflows/ci.yml)). Yukarıdaki rozet `main`
dalını gösterir.

| Kontrol | Sonuç |
|---|---|
| Backend testleri | 912 geçiyor, %95 kapsam (`--cov-fail-under=80` zorunlu) |
| Backend lint / format | Ruff temiz |
| Backend tipleri | `mypy --strict`, 79 dosya, temiz |
| Frontend testleri | 58 geçiyor (Vitest + React Testing Library) |
| Frontend lint / tipler | ESLint temiz, `tsc -b` temiz |
| Frontend build | Vite üretim build'i başarılı |
| Docker | İki imaj da build oluyor; backend imajı konteyner healthcheck duman testini geçiyor |
| Uçtan uca | Tam Docker yığınına karşı 14 Playwright senaryosu (7 masaüstü + 7 mobil) |
| Değerlendirme | 32 etiketli çift gerçek boru hattından — [değerlendirme](#değerlendirme) |

---

## Bilinen sınırlamalar

- **OCR yok.** Taranmış PDF tespit edilir ve kullanıcıya bildirilir, ancak
  okunamaz.
- **Sadece TR ve EN.** Dil tespiti bu ikisi arasında ikili bir karardır.
- **Sentetik değerlendirme.** Veri seti elle yazılmış sentetik çiftlerden
  oluşur; gerçek dünya CV dağılımını temsil etmez.
- **Düzeni bozuk CV'ler.** Başlıksız bir CV'de beceri ve anahtar kelime çıkarımı
  çalışır, ancak deneyim/eğitim/proje listeleri boş kalır — sistem etiketsiz
  metinden iş geçmişi *tahmin etmez* ve bunu `parse_warnings` ile bildirir.
- **Bellek içi depolama.** Analizler süreç belleğinde tutulur; birden fazla
  worker ile yatay ölçekleme için depo katmanının Redis'e taşınması gerekir
  (arayüz bunun için protokol olarak tanımlanmıştır).
- **Sözlüksel yedek backend zayıftır.** Diller arası ve yeniden ifade edilmiş
  eşleşmeleri yakalayamaz; bu yüzden kullanıldığında sonuç açıkça
  `is_degraded` olarak işaretlenir.
- **Yumuşak beceriler** ilanlardan çıkarılır ancak zorunlu/tercih edilen beceri
  listelerine dahil edilmez; ayrı bir alanda raporlanır.

## Gelecek geliştirmeler

- Taranmış PDF'ler için OCR (Tesseract) desteği
- Redis + Celery tabanlı kuyruk ve çok worker'lı dağıtım
- Beceri taksonomisinin ESCO/O*NET ile eşlenmesi
- Birden fazla ilanı aynı CV ile karşılaştıran toplu mod
- Gerçek (anonimleştirilmiş, izinli) veriyle kalibrasyon doğrulaması
- Arayüzde İngilizce dil seçeneği

---

## Katkı

Katkılar memnuniyetle karşılanır. Geliştirme kurulumu, kodlama standartları ve
bir PR'ın geçmesi gereken kontroller için [`CONTRIBUTING.md`](CONTRIBUTING.md)
dosyasına bakın. Güvenlik açıkları: [`SECURITY.md`](SECURITY.md). Topluluk
kuralları: [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

Skorlama davranışını değiştiren her PR, `docs/scoring.md` dosyasını ve ilgili
testleri de güncellemeli, `make evaluate` çıktısını yeniden üretmelidir.

## Şeffaflık

Bu proje bir yapay zekâ kodlama asistanıyla (Claude) eşli programlama akışında
geliştirildi; commit trailer'ları bunu kaydediyor. Mimari kararlar, skorlama
tasarımı, kalibrasyon çapaları ve değerlendirme metodolojisi `docs/` altında
belgelendi — mühendisliği satır sayısıyla değil, o belgelerle değerlendirin.

## Lisans

[MIT](LICENSE) © Mert Erdoğan Yıldırım
