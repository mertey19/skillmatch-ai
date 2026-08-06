/**
 * Bundled example job posting for the "Örnek ilan yükle" button.
 *
 * The text is entirely synthetic: the company, the product, the team size and
 * the benefits are invented for demonstration purposes and do not describe any
 * real organisation or vacancy. It exists so that a visitor can try the
 * analyser without pasting a real posting, and it is only ever sent to the
 * backend if the user submits the form themselves.
 *
 * It is deliberately written the way Turkish tech postings are written —
 * "Sorumluluklar" / "Aranan Nitelikler" / "Tercih Edilen Nitelikler" headings,
 * an explicit years-of-experience line and an education line — so the parser
 * receives a representative document rather than a toy string.
 */

export const SAMPLE_JOB_POSTING_TITLE = 'Backend Developer (Python)'

export const SAMPLE_JOB_POSTING = `Backend Developer (Python)
Kurum: Vektor Yazılım Teknolojileri A.Ş. (kurgusal örnek ilan)
Lokasyon: İstanbul, Türkiye — Hibrit (haftada 2 gün ofis)
Çalışma şekli: Tam zamanlı

Hakkımızda
Vektor Yazılım, lojistik firmaları için bulut tabanlı filo ve sevkiyat yönetimi
platformu geliştiren 60 kişilik bir ürün şirketidir. Backend ekibimiz, günde
ortalama 4 milyon konum kaydını işleyen servisleri geliştirir ve işletir.

Sorumluluklar
- Python ve FastAPI kullanarak REST API servisleri tasarlamak, geliştirmek ve dokümante etmek.
- PostgreSQL üzerinde veri modeli tasarlamak, sorgu performansını izlemek ve iyileştirmek.
- Servisler arası asenkron iletişim için Celery ve Redis tabanlı kuyruk yapıları kurmak.
- Geliştirdiğiniz kodun birim ve entegrasyon testlerini pytest ile yazmak.
- Docker ile paketlenen servislerin GitHub Actions üzerindeki CI/CD akışlarını sürdürmek.
- Kod incelemelerine katılmak ve ekip içi teknik kararların alınmasına katkı vermek.
- Ürün yöneticisi ve frontend ekibiyle birlikte teknik gereksinimleri netleştirmek.

Aranan Nitelikler
- Bilgisayar Mühendisliği, Yazılım Mühendisliği veya ilgili bölümlerden lisans mezunu olmak.
- En az 2 yıl Python ile backend geliştirme deneyimi.
- FastAPI, Django veya Flask çerçevelerinden en az biriyle üretim ortamında çalışmış olmak.
- İlişkisel veritabanlarında (tercihen PostgreSQL) SQL ve indeksleme konularında yetkinlik.
- REST API tasarım prensipleri ve HTTP protokolü hakkında sağlam bilgi.
- Git ile sürüm kontrolü ve kod inceleme kültürüne hâkim olmak.
- Docker ile uygulama paketleme deneyimi.
- Teknik dokümanları rahatlıkla takip edebilecek düzeyde İngilizce.

Tercih Edilen Nitelikler
- Celery, RabbitMQ veya Kafka gibi kuyruk ve mesajlaşma teknolojileriyle deneyim.
- AWS veya Google Cloud üzerinde servis işletme tecrübesi.
- Kubernetes ile dağıtım ve ölçekleme deneyimi.
- Prometheus ve Grafana ile gözlemlenebilirlik kurulumu.
- Test odaklı geliştirme (TDD) pratiği.
- Açık kaynak projelere katkı veya yayımlanmış kişisel proje portföyü.

Aradığımız Yaklaşım
- Karmaşık problemleri küçük parçalara bölerek çözebilmek.
- Yazılı ve sözlü iletişimde açıklık; dağıtık çalışan bir ekiple etkili işbirliği.
- Geri bildirime açık olmak ve ekip arkadaşlarına mentorluk yapmaya istekli olmak.

Sunduklarımız
- Yıllık eğitim ve konferans bütçesi.
- Özel sağlık sigortası ve yemek kartı.
- Esnek çalışma saatleri ve düzenli uzaktan çalışma imkânı.

Başvuru
Bu ilan, uygulamanın nasıl çalıştığını göstermek için hazırlanmış tamamen
kurgusal bir örnektir; gerçek bir şirkete veya açık pozisyona ait değildir.`
