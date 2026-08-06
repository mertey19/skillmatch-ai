# Mimari

## 1. Katmanlar

```
┌──────────────────────────────────────────────────────────┐
│  React 19 + TypeScript (Vite)                            │
│  pages → features/analysis → lib/api-client              │
│  TanStack Query cache · React Hook Form + Zod · Recharts │
└───────────────────────────┬──────────────────────────────┘
                            │ HTTP (JSON + multipart)
┌───────────────────────────▼──────────────────────────────┐
│  FastAPI — API katmanı (app/api)                         │
│  routing · doğrulama · hata zarfı · request id           │
│  İş mantığı YOK                                          │
└───────────────────────────┬──────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────┐
│  Servis katmanı (app/domain/services)                    │
│  AnalysisService: pipeline orkestrasyonu, aşama yönetimi │
└───────────────────────────┬──────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────┐
│  Domain katmanı                                          │
│  parsers · privacy · nlp · matching · recommendations    │
│  Saf Python; FastAPI'ye hiçbir bağımlılığı yok           │
└──────────────────────────────────────────────────────────┘
```

**Kural:** `app/api/routes/*.py` içinde NLP, skorlama veya dosya ayrıştırma
kodu bulunmaz. Route'lar yalnızca `AnalysisService` çağırır. Domain katmanı
`fastapi` import etmez — bu, `pytest` ile HTTP olmadan test edilebilmesini
sağlar ve CI'da bir import-linter kuralıyla değil, testle doğrulanır.

## 2. Analiz boru hattı

```mermaid
flowchart TD
    U[Upload: cv_file + job_text/job_file] --> V[FileValidator]
    V -->|imza + boyut + MIME| T[TempFileManager]
    T --> X[PDF/DOCX/TXT text extraction]
    X --> S[ScannedPdfDetector]
    X --> P[PIIFilter]
    P --> LD[LanguageDetector]
    LD --> SD[SectionDetector]
    SD --> CVP[CVParser]
    SD --> JP[JobParser]
    CVP --> SE[SkillExtractor]
    CVP --> EE[ExperienceExtractor]
    CVP --> EDU[EducationExtractor]
    JP --> REQ[Requirement extraction]
    JP --> KW[KeywordExtractor]
    SE --> SM[SkillMatcher]
    REQ --> SM
    EE --> EM[ExperienceMatcher]
    EDU --> EDM[EducationMatcher]
    CVP --> SEM[SemanticMatcher]
    JP --> SEM
    CVP --> PM[ProjectMatcher]
    KW --> KM[KeywordMatcher]
    SM --> SC[ScoreCalculator]
    EM --> SC
    EDM --> SC
    SEM --> SC
    PM --> SC
    KM --> SC
    SC --> EX[ExplanationGenerator]
    EX --> RE[RecommendationEngine]
    RE --> R[AnalysisResult]
    R --> J[JSON report]
    R --> D[PDF report]
```

Her ok gerçek bir modül sınırıdır; `AnalysisService` bu adımları sırayla
çalıştırır ve her adım başlarken repository'deki aşamayı günceller. Frontend'in
gördüğü ilerleme çubuğu bu aşamalardan türetilir (`progress_ratio`), bir
zamanlayıcıdan değil.

## 3. Eşzamanlılık modeli

MVP'de Redis/Celery yoktur. Bunun yerine:

- `POST /analyses` isteği dosyaları **senkron** olarak okur ve doğrular
  (böylece geçersiz dosya anında 4xx döner, kuyruğa hiç girmez).
- Doğrulanan baytlar `asyncio.to_thread` üzerinden bir worker thread'e
  aktarılır; CPU-yoğun NLP işi event loop'u bloklamaz.
- `InMemoryAnalysisRepository` aşama, sonuç ve TTL'i tutar.
- `asyncio.Semaphore(MAX_CONCURRENT_ANALYSES)` eşzamanlı analiz sayısını
  sınırlar.
- Süresi dolan kayıtlar hem periyodik bir arka plan görevi hem de her okuma
  sırasında tembel olarak silinir.

Arayüz (`AnalysisRepository` protokolü) Redis destekli bir uygulamayla
değiştirilebilecek şekilde tanımlanmıştır; servis katmanı somut sınıfa değil
protokole bağlıdır.

## 4. Embedding katmanı ve kademeli düşüş

`ModelManager` üç backend'i tek bir `EmbeddingBackend` protokolü arkasında
sunar ve **süreç başına bir kez** yükler:

| Öncelik | Backend | Koşul |
|---|---|---|
| 1 | `sentence_transformers` | paket kurulu ve model indirilebiliyor |
| 2 | `transformers_mean_pooling` | `transformers` + `torch` var, `sentence-transformers` yok |
| 3 | `lexical_tfidf` | model yok/indirilemiyor veya `ENABLE_TRANSFORMER_EMBEDDINGS=false` |

3. seçenek karakter n-gram + kelime TF-IDF üzerine kurulu, tamamen
deterministik ve çevrimdışıdır. Kullanıldığında sonuçtaki
`model_info.is_degraded = true` olur ve arayüzde açıkça gösterilir — sessizce
düşük kaliteli sonuç üretilmez.

## 5. Gizlilik sınırı

Ham belge metni yalnızca iki yerde bulunur: (a) worker thread'in yerel
değişkenleri, (b) geçici dosya (işlem biter bitmez silinir). `ParsedCV` ve
`AnalysisResult` şemalarında ham metin alanı **yoktur**; yalnızca PII'dan
arındırılmış kısa kanıt alıntıları taşınır. Loglama katmanı
`FORBIDDEN_LOG_FIELDS` ile korunur ve bu bir unit test ile zorlanır.

## 6. Dizin sorumlulukları

| Dizin | Sorumluluk |
|---|---|
| `app/core` | config, logging, exceptions, security header'ları |
| `app/schemas` | Pydantic sözleşmeleri (API + domain) |
| `app/domain/enums` | tüm enum'lar, tek kaynak |
| `app/domain/services` | orkestrasyon (AnalysisService, DemoService) |
| `app/parsers` | bayt → metin → yapısal belge |
| `app/privacy` | dosya doğrulama, PII filtresi, temp dosya yaşam döngüsü |
| `app/nlp` | dil, bölüm, beceri, deneyim, eğitim, anahtar kelime çıkarımı |
| `app/matching` | 6 eşleştirici + skor hesaplayıcı + açıklama üretici |
| `app/recommendations` | öneri motoru |
| `app/reports` | JSON ve PDF dışa aktarım |
| `app/repositories` | analiz durum deposu |
