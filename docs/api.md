# API

Base URL: `/api/v1` (configurable via `API_V1_PREFIX`).
Interactive documentation: `GET /docs` (Swagger UI) and `GET /redoc`.
Machine readable schema: `GET /openapi.json`, mirrored into `docs/openapi.json`
by `make openapi`.

## Hata zarfı

Her başarısız istek aynı gövdeyi döner:

```json
{
  "error": {
    "code": "CV_TEXT_EXTRACTION_FAILED",
    "message": "CV dosyasından okunabilir metin çıkarılamadı.",
    "details": null,
    "request_id": "5f2c1a9b7d3e4088"
  }
}
```

`request_id` aynı zamanda `X-Request-ID` yanıt başlığında döner.
Traceback hiçbir zaman istemciye gönderilmez.

### Hata kodları

| Kod | HTTP | Anlamı |
|---|---|---|
| `VALIDATION_ERROR` | 422 | İstek gövdesi/alanları geçersiz |
| `JOB_INPUT_REQUIRED` | 400 | `job_text` ve `job_file` birlikte eksik |
| `UNSUPPORTED_FILE_TYPE` | 415 | Uzantı desteklenmiyor |
| `FILE_TOO_LARGE` | 413 | Boyut sınırı aşıldı |
| `EMPTY_FILE` | 400 | Dosya boş |
| `FILE_SIGNATURE_MISMATCH` | 400 | İçerik uzantıyla uyuşmuyor |
| `UNSAFE_FILE_NAME` | 400 | Dosya adı güvenli değil |
| `CORRUPT_PDF` / `CORRUPT_DOCX` | 400 | Belge okunamadı |
| `SCANNED_PDF_UNSUPPORTED` | 400 | Görüntü tabanlı PDF; OCR desteklenmiyor |
| `CV_TEXT_EXTRACTION_FAILED` | 400 | CV'den metin çıkarılamadı |
| `JOB_TEXT_EXTRACTION_FAILED` | 400 | İlandan metin çıkarılamadı |
| `EMPTY_CV` / `EMPTY_JOB_DESCRIPTION` | 400 | İçerik analiz için yetersiz |
| `ANALYSIS_NOT_FOUND` | 404 | Kimlik yok veya TTL doldu |
| `ANALYSIS_NOT_READY` | 409 | Analiz henüz tamamlanmadı |
| `ANALYSIS_FAILED` | 422 | Pipeline hata verdi |
| `ANALYSIS_TIMEOUT` | 504 | Süre aşıldı |
| `DEMO_SCENARIO_NOT_FOUND` | 404 | Demo kimliği yok |
| `MODEL_LOAD_FAILED` | 503 | Embedding modeli yüklenemedi |
| `REPORT_GENERATION_FAILED` | 500 | Rapor üretilemedi |
| `INTERNAL_ERROR` | 500 | Beklenmeyen hata |

## Sistem

### `GET /api/v1/health`
Süreç ayakta mı. Model yüklenmemiş olsa bile `200` döner.

```json
{ "status": "ok", "app_name": "CV Job Matcher", "version": "1.0.0", "environment": "production" }
```

### `GET /api/v1/readiness`
Analiz alabilecek durumda mı; hangi embedding backend'i aktif.

```json
{
  "status": "ready",
  "embedding_backend": "sentence_transformers",
  "model_name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
  "model_loaded": true,
  "taxonomy_skills": 199,
  "active_analyses": 0,
  "detail": null
}
```

## Analiz

### `POST /api/v1/analyses`
`multipart/form-data`.

| Alan | Tip | Zorunlu | Not |
|---|---|---|---|
| `cv_file` | file | ✔ | PDF veya DOCX, ≤ 10 MB |
| `job_file` | file | — | PDF/DOCX/TXT, ≤ 5 MB |
| `job_text` | string | — | ≤ 40.000 karakter |
| `language_preference` | `auto`\|`tr`\|`en` | — | Varsayılan `auto` |
| `include_optional_skills` | bool | — | Varsayılan `true` |

`job_file` ve `job_text`'ten **en az biri** zorunludur. İkisi birlikte
gönderilirse **dosya kullanılır** ve sonuçtaki
`job.parse_warnings` içine `"Hem iş ilanı metni hem dosya gönderildi; dosya kullanıldı."`
eklenir.

`202 Accepted`:

```json
{
  "analysis_id": "9f1c…",
  "stage": "queued",
  "status_url": "/api/v1/analyses/9f1c…/status",
  "result_url": "/api/v1/analyses/9f1c…",
  "expires_at": "2026-08-06T12:34:56Z"
}
```

### `GET /api/v1/analyses/{analysis_id}/status`
Hafif durum sorgusu; istemci bunu ~1 sn aralıkla çeker.

```json
{
  "analysis_id": "9f1c…",
  "stage": "matching",
  "progress": 0.5714,
  "stage_label_tr": "Eşleştirme yapılıyor",
  "stage_label_en": "Matching",
  "started_at": "…", "updated_at": "…", "expires_at": "…",
  "error": null,
  "is_terminal": false
}
```

`progress` gerçek aşama sırasından türetilir (`docs/architecture.md` §2);
zamanlayıcıdan üretilen sahte bir ilerleme değildir.

Aşamalar: `queued → extracting_text → parsing_documents → extracting_features →
matching → generating_recommendations → generating_report → completed | failed`.

### `GET /api/v1/analyses/{analysis_id}`
Tamamlanmış `AnalysisResult`. Analiz devam ediyorsa `409 ANALYSIS_NOT_READY`.

Yanıt üst düzey alanları: `metadata`, `score`, `skills`, `semantic`,
`experience`, `education`, `keywords`, `projects`, `explanation`,
`recommendations`, `cv`, `job`, `overall_score`, `confidence_level`.
Ham CV/ilan metni **bulunmaz**.

### `DELETE /api/v1/analyses/{analysis_id}`
`204 No Content`. Kayıt bellekten hemen silinir.

## Demo

### `GET /api/v1/demo-scenarios`
Üç sentetik senaryonun metadata'sı.

### `POST /api/v1/demo-scenarios/{scenario_id}/analyses`
Senaryoyu **aynı pipeline'dan** geçirir; sonuç önceden hesaplanmış değildir.
Yanıt `POST /analyses` ile aynıdır.

## Raporlar

### `GET /api/v1/analyses/{analysis_id}/reports/json`
`application/json`, `Content-Disposition: attachment; filename="cv-uyum-raporu-<kısa-id>.json"`.

### `GET /api/v1/analyses/{analysis_id}/reports/pdf`
`application/pdf`, aynı adlandırma. Kişisel bilgiler varsayılan olarak
maskelenmiştir (`REDACT_PII_IN_REPORTS=true`).

## Güvenlik başlıkları

Her yanıtta: `X-Request-ID`, `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`,
ve API yanıtları için kısıtlayıcı bir `Content-Security-Policy`.
CORS yalnızca `CORS_ORIGINS` içinde açıkça listelenen kaynaklara açıktır;
wildcard yapılandırması uygulamayı başlatmaz.
