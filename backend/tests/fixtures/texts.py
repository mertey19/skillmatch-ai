"""Realistic but fully synthetic CV and job-posting texts.

Every name is ``Aday A``/``Candidate B``, every address is invented and every
e-mail address uses a reserved example domain, so the suite never carries real
personal data. The contact blocks deliberately *do* contain a fake e-mail,
telephone number, LinkedIn URL, identity number, birth date and gender line —
the privacy tests need something to redact.
"""

from __future__ import annotations

__all__ = [
    "ENGLISH_CV_TEXT",
    "ENGLISH_JOB_TEXT",
    "NO_HEADING_CV_TEXT",
    "TURKISH_CV_TEXT",
    "TURKISH_JOB_TEXT",
]

TURKISH_CV_TEXT = """Aday A
Kıdemli Backend Yazılım Mühendisi
E-posta: aday.a@ornek-mail.com | Telefon: 0532 111 22 33
LinkedIn: linkedin.com/in/aday-a-ornek
Adres: Yıldız Mah. Çınar Sok. No: 12 Daire: 4, 34381 İstanbul
Doğum Tarihi: 12.04.1993
Cinsiyet: Kadın
TC Kimlik No: 12345678901

ÖZET
Yedi yıldır ölçeklenebilir servisler geliştiren bir backend mühendisiyim.
Python ve FastAPI ile yazılan API'leri PostgreSQL ve Redis üzerinde çalıştırıp
Docker ve Kubernetes ile dağıtıyorum. Ölçüm odaklı çalışır, teknik borcu
görünür kılmayı ve ekip içi kod incelemesini önemserim.

DENEYİM
Kıdemli Backend Geliştirici, Örnek Teknoloji A.Ş., İstanbul
03/2021 - Halen
- Günlük 4 milyon istek alan sipariş servisini FastAPI ile yeniden yazdım ve
p95 gecikmeyi 780 ms seviyesinden 210 ms seviyesine indirdim.
- PostgreSQL sorgularını indeksleyerek rapor ekranlarının yüklenme süresini
%62 oranında azalttım.
- Altı kişilik ekibe teknik liderlik yaptım ve kod inceleme sürecini kurdum.

Backend Geliştirici, Deneme Yazılım Ltd., Ankara
07/2018 - 02/2021
- Django ve Celery kullanarak fatura mutabakat altyapısını geliştirdim.
- Docker Compose tabanlı yerel geliştirme ortamını hazırladım ve kurulum
süresini iki günden iki saate düşürdüm.
- GitLab CI üzerinde otomatik test ve dağıtım hattını kurdum.

Yazılım Stajyeri, Örnek Teknoloji A.Ş., İstanbul
06/2017 - 09/2017
- Dahili raporlama aracına REST API uç noktaları ekledim.

EĞİTİM
Hacettepe Üniversitesi, Bilgisayar Mühendisliği, Lisans
09/2013 - 06/2017, Not Ortalaması: 3.42/4.00

BECERİLER
Python, FastAPI, Django, PostgreSQL, Redis, Docker, Kubernetes, Git, REST API,
RabbitMQ, Elasticsearch, pytest, Linux, CI/CD

PROJELER
Nöbet Planlayıcı: Hastane nöbet çizelgelerini optimize eden açık kaynaklı bir
araç. Python ve OR-Tools ile yazıldı, 1200 üzerinde indirme aldı.
Log Analiz Aracı: Elasticsearch üzerinde çalışan, saniyede 8000 satır işleyen
bir günlük ayrıştırıcısı.

SERTİFİKALAR
AWS Certified Developer - Associate, 2022
"""

ENGLISH_CV_TEXT = """Candidate B
Data Scientist
Email: candidate.b@example-mail.com | Phone: +90 533 444 55 66
LinkedIn: linkedin.com/in/candidate-b-example
Date of Birth: 1994-08-21
Gender: Male

SUMMARY
Data scientist with six years of experience turning messy operational data into
production models. Comfortable owning a problem end to end: framing the metric,
building the dataset, shipping the service and monitoring the drift afterwards.

EXPERIENCE
Senior Data Scientist, Example Analytics Inc., Remote
January 2022 - Present
- Built a churn model in scikit-learn that lifted retention campaign precision
from 0.31 to 0.58 and saved an estimated 240 hours of manual review per month.
- Deployed three models behind a FastAPI service running on Kubernetes with
automated retraining triggered by data drift alerts.
- Mentored two junior analysts and introduced peer review for notebooks.

Data Analyst, Sample Retail Group, Istanbul
March 2019 - December 2021
- Designed the SQL data mart that powers the weekly demand report used by 40
category managers.
- Automated a spreadsheet process with Python and Airflow, cutting the reporting
cycle from three days to four hours.
- Ran A/B tests on pricing rules and documented the statistical methodology.

EDUCATION
Middle East Technical University, Statistics, MSc
September 2017 - June 2019, GPA: 3.61/4.00
Ege University, Mathematics, BSc
September 2013 - June 2017

SKILLS
Python, SQL, PostgreSQL, scikit-learn, pandas, NumPy, Airflow, FastAPI, Docker,
Kubernetes, Git, Tableau, A/B Testing, Machine Learning, Statistics

PROJECTS
Demand Forecasting Toolkit: An open source library for hierarchical time series
forecasting; reduced forecast error by 18% on the internal benchmark.
Text Classification Service: A multilingual intent classifier serving 15000
requests per day with 120 ms median latency.

CERTIFICATIONS
Google Professional Data Engineer, 2021
"""

TURKISH_JOB_TEXT = """Kıdemli Backend Geliştirici (Python)
Örnek Bulut Teknolojileri - İstanbul, Hibrit, Tam Zamanlı

ŞİRKET HAKKINDA
Örnek Bulut Teknolojileri, lojistik sektörüne bulut tabanlı planlama yazılımı
geliştiren 120 kişilik bir teknoloji şirketidir. Ürünlerimiz her gün 30 binden
fazla sevkiyatın planlanmasında kullanılıyor.

SORUMLULUKLAR
- Sipariş ve sevkiyat servislerinin REST API uç noktalarını tasarlamak ve
geliştirmek.
- PostgreSQL veritabanı şemasını ve sorgu performansını iyileştirmek.
- Docker ve Kubernetes üzerinde çalışan servislerin dağıtım hattını sürdürmek.
- Kod incelemesi yapmak, birim ve entegrasyon testleri yazmak.
- Üretim ortamındaki olayları araştırmak ve kök neden analizi raporlamak.
- Ürün ekibiyle birlikte teknik gereksinimleri netleştirmek ve tahmin vermek.
- Servis seviyesi hedeflerini izlemek, gecikme ve hata bütçelerini raporlamak.

ARANAN NİTELİKLER
- Bilgisayar Mühendisliği veya ilgili bir bölümden lisans mezunu olmak.
- Python ile en az 3 yıl profesyonel backend geliştirme deneyimi.
- FastAPI veya Django ile üretim ortamına çıkmış API deneyimi.
- PostgreSQL ve ilişkisel veritabanı tasarımı bilgisi.
- Docker konteynerleri ile çalışma tecrübesi.
- Git ile sürüm kontrolü ve kod inceleme süreçlerine hakimiyet.
- REST API tasarım ilkelerine hakim olmak.

TERCİH SEBEBİ
- Kubernetes ile üretim ortamı yönetimi deneyimi.
- Redis veya RabbitMQ gibi mesaj kuyruğu teknolojileri bilgisi.
- Elasticsearch ile log ve arama altyapısı kurmuş olmak.
- Açık kaynak projelere katkı vermiş olmak.

YAN HAKLAR
Özel sağlık sigortası, yıllık eğitim bütçesi, uzaktan çalışma desteği ve
esnek çalışma saatleri sunuyoruz. Ekip üyelerimiz her yıl bir konferansa
katılıyor ve kişisel gelişim için ayrılan bütçeyi diledikleri gibi kullanıyor.
Ofisimizde haftada iki gün birlikte çalışıyor, kalan günlerde uzaktan devam
ediyoruz. İşe alım süreci bir teknik görüşme, bir uygulama oturumu ve bir
takım görüşmesinden oluşuyor; süreç ortalama iki hafta sürüyor ve her adayda
geri bildirim veriyoruz. Başvuruların değerlendirilmesinde yalnızca teknik
yetkinlik ve deneyim dikkate alınır.
"""

ENGLISH_JOB_TEXT = """Machine Learning Engineer
Example Data Labs - Amsterdam, Remote friendly, Full time

ABOUT THE COMPANY
Example Data Labs builds forecasting products for European grocery retailers.
Our platform produces about two million predictions every night and the team
that owns it is small, senior and pragmatic.

RESPONSIBILITIES
- Design, train and evaluate machine learning models for demand forecasting.
- Ship models as production services and own their monitoring and retraining.
- Build reproducible data pipelines with Airflow and dbt.
- Work with product managers to translate business questions into metrics.
- Review the code of your peers and keep the model documentation honest.
- Investigate forecast regressions and write an honest post mortem for each.
- Present model results to non technical stakeholders once every sprint.

REQUIREMENTS
- BSc or MSc in Computer Science, Statistics, Mathematics or a related field.
- At least 3 years of professional experience in machine learning or data
science roles.
- Strong Python skills and solid knowledge of scikit-learn and pandas.
- Experience writing SQL against a large relational database such as
PostgreSQL.
- Hands on experience with Docker and a CI/CD pipeline.
- Comfortable with Git based collaboration and code review.

NICE TO HAVE
- Experience with Kubernetes in production.
- Familiarity with PyTorch or TensorFlow for deep learning models.
- Exposure to Airflow, Spark or another distributed processing framework.
- Publications or open source contributions in the forecasting space.

WHAT WE OFFER
A learning budget, a hybrid working policy, 30 vacation days and a yearly
conference trip of your choice. We keep meetings few and written proposals
many, and every engineer owns at least one production service end to end.
The interview process is one technical conversation, one practical session and
one team conversation; it takes about two weeks and every candidate receives
written feedback. We assess applications on demonstrated skill and experience
only, and we are happy to sponsor a relocation for the right person.
"""

#: A CV with no headings whatsoever; the section detector must still return a
#: single parseable block for it.
NO_HEADING_CV_TEXT = """Aday C on yıldır mobil uygulama geliştiriyor ve şu anda
bir fintek şirketinde çalışıyor. Kotlin ve Swift ile yazdığı uygulamalar toplam
900 bin kez indirildi. 2015 yılında Boğaziçi Üniversitesi Elektrik Elektronik
Mühendisliği bölümünden mezun oldu. Ödeme akışlarını yeniden tasarlayarak
hata oranını yüzde 40 azalttı ve ekibe iki kişi kazandırdı. Firebase, REST API
ve GraphQL ile çalışıyor, birim testlerini kendisi yazıyor. Boş zamanlarında
açık kaynak kütüphanelere katkı veriyor ve yerel bir topluluk için aylık
teknik sunumlar hazırlıyor.
"""
