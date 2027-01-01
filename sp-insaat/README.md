# SP Denetim

İnşaat alım satımı için proje (şantiye) bazlı finans takip ve denetim programı. Bir sunucuda çalışır, kullanıcılar tarayıcıdan bağlanır.

- Kurulum, uzaktan erişim, güncelleme, yedek: [KURULUM.md](KURULUM.md)
- Günlük kullanım (finans müdürü için): [KILAVUZ.md](KILAVUZ.md)

## Kurallar

| Kim | Ne yapabilir |
|---|---|
| Yönetici | Her şey. Onay, düzeltme, silme, ayarlar, ajanlar, güncelleme yalnızca ondadır. |
| Finans müdürü | Her şeyi girer, boş kalmış belge ve bağlantıları tamamlar. Değiştiremez, silemez; talep açar. |
| Diğer kullanıcılar | Sayfa sayfa verilen yetki kadar. |

Nakit ödeme ve kasadan her çıkış yönetici onayı olmadan hesaba geçmez. Ayarlar ekranındaki "Onay sınırı" ile havale, kart, çek ve gider de belirli tutardan sonra onaya bağlanabilir (başlangıçta kapalı).

## Kod

FastAPI + SQLite, arayüz derlemesiz düz JavaScript. `app/sema.py` sayfa ve sütunları tanımlar; veritabanı, doğrulama, tablo ve Excel çıktısı oradan türer. `app/muhasebe.py` yevmiye ve raporlar, `app/denetim.py` kurallar, `app/ajanlar.py` haftalık raporlar, `app/ekstre.py` ekstre okuma, `app/yapayzeka.py` Gemini bağlantısı, `kurulum/` Windows sunucu ve Mac kurulum dosyaları. Tutarlar kuruş cinsinden tam sayıdır.

```bash
pip install -r requirements.txt pytest && python -m pytest tests
```

Uydurma veriyle denemek için `araclar/ornek_veri.py` dosyasının başına bakın.

## Sınırlar

Bu bir yönetim muhasebesi ve denetim aracıdır, resmî defter yerine geçmez. Tevkifat, stopaj ve fatura sınırı gibi vergi değerlerini kullanmadan önce mali müşavire doğrulatın. Yıl sonu kur değerlemesi otomatik yapılmaz.
