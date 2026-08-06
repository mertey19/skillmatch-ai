# Gizlilik Yaklaşımı

## 1. Temel ilke

Bu sistem bir işe alım karar aracı değildir. Bir CV'nin belirli bir ilana teknik
uyumunu ölçer ve **kişisel özellikleri puanlamanın dışında tutar**.

## 2. Puanlamaya dahil edilmeyen alanlar

Aşağıdaki bilgiler CV'den tespit edilirse maskelenir ve hiçbir alt skora girmez:

| Alan | Maskeleme |
|---|---|
| E-posta | `[e-posta]` |
| Telefon | `[telefon]` |
| URL / LinkedIn / GitHub profili | `[bağlantı]` |
| Adres, posta kodu | `[adres]` |
| T.C. kimlik numarası | `[kimlik-no]` |
| Doğum tarihi, yaş | `[doğum-tarihi]` |
| Cinsiyet, medeni durum, uyruk, din, askerlik, engellilik | `[kişisel-bilgi]` |
| Fotoğraf | Hiçbir zaman çıkarılmaz (yalnızca metin katmanı okunur) |
| İsim | Skorlamada kullanılmaz; ad-soyad tespiti yapılmaz |

Maskeleme `app/privacy/pii_filter.py` içinde, **ayrıştırmadan önce** uygulanır.
Sonuç modeli (`AnalysisResult`) yalnızca maskelenmiş kısa alıntılar taşır.

Üniversite adı ve prestij sıralaması da bilinçli olarak puanlamaya dahil
edilmez (`docs/scoring.md` §2.5).

## 3. Veri yaşam döngüsü

```
Yükleme  →  bellek içi bayt dizisi
         →  geçici dosya (rastgele ad, 0600)
         →  metin çıkarma
         →  PII maskeleme
         →  ayrıştırma / skorlama
         →  geçici dosya SİLİNİR (finally bloğu)
         →  AnalysisResult bellekte, TTL kadar
         →  TTL dolunca otomatik silinir
```

- Varsayılan TTL: **30 dakika** (`ANALYSIS_TTL_MINUTES`).
- Kullanıcı `DELETE /api/v1/analyses/{id}` ile hemen silebilir.
- Disk üzerinde kalıcı depolama, veritabanı veya nesne deposu **yoktur**.
- Ham CV metni `AnalysisResult` şemasında bir alan olarak **bulunmaz**; bu bir
  politika değil, tip düzeyinde bir kısıttır.

## 4. Loglama

`app/core/logging.py` içindeki `FORBIDDEN_LOG_FIELDS` kümesi, belge metni ve
kişisel veri taşıyan alan adlarını listeler. `assert_no_document_text()` yardımcı
fonksiyonu bu kuralı unit test ile zorlar.

Loglanan: request id, endpoint, HTTP durumu, süre, hata kodu, dosya boyutu,
sayfa sayısı, tespit edilen dil, aşama adı.
Loglanmayan: dosya adı içeriği, CV metni, ilan metni, isim, e-posta, telefon,
adres, herhangi bir kanıt alıntısı.

Hata mesajlarında traceback kullanıcıya gönderilmez; sunucu tarafında
`exc_info` ile loglanır, istemciye yalnızca `ErrorCode` ve Türkçe bir açıklama
döner.

## 5. Tarayıcı tarafı

- CV içeriği `localStorage` veya `sessionStorage`'a **yazılmaz**.
- URL'de yalnızca analiz kimliği (rastgele üretilmiş) bulunur.
- Üçüncü taraf analitik, izleyici veya CDN çağrısı yoktur; nginx CSP'si
  `default-src 'self'` ile bunu zorlar.
- İş ilanı metni React içinde düz metin olarak render edilir;
  `dangerouslySetInnerHTML` kullanılmaz.

## 6. Dosya güvenliği

`app/privacy/file_validator.py`:

- İzin verilen uzantılar: CV için `.pdf`, `.docx`; ilan için ek olarak `.txt`.
- Boyut sınırı: CV 10 MB, ilan 5 MB (yapılandırılabilir).
- **Dosya imzası doğrulaması**: PDF `%PDF-`, DOCX geçerli bir ZIP ve içinde
  `word/document.xml` bulunmalı. Uzantıya tek başına güvenilmez.
- Zip-slip (arşiv dışına çıkan yol) ve zip-bomb (aşırı sıkıştırma oranı)
  kontrolü.
- Dosya adı temizliği: yol ayırıcı, `..`, NUL ve kontrol karakterleri reddedilir.
- Geçici dosya adları `secrets.token_hex` ile üretilir; path traversal mümkün
  değildir.

## 7. Ağ güvenliği

- Wildcard CORS **yapılandırma seviyesinde reddedilir** (`Settings` doğrulaması
  uygulamayı başlatmaz).
- `TrustedHostMiddleware`, güvenlik başlıkları (`X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, API yanıtları için
  kısıtlayıcı `Content-Security-Policy`).
- Her isteğe bir `X-Request-ID` atanır ve hata zarfında geri döner.

## 8. Etik sınırlar

- Sistem bir adayı "uygun" veya "uygun değil" olarak sınıflandırmaz.
- Öneri motoru, adayın sahip olmadığı bir beceriyi CV'ye eklemesini **asla**
  önermez; eksik beceriler için öğrenme ve gerçek projeyle kanıtlama önerir.
- Skorlar model sınırlılıkları nedeniyle hatalı olabilir; her sonuç bir güven
  seviyesiyle birlikte sunulur ve düşük güvenli alanlar açıkça listelenir.
- Sözlüksel yedek backend devredeyse sonuç `is_degraded` işaretiyle döner ve
  arayüzde uyarı gösterilir.
