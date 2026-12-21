# ممیزی FAM 2.3.3

[گزارش اکسل با ۲۱ شیت و ۱۷۸ تصویر](FAM_Audit.xlsx) · [آرشیو ورودی](https://github.com/mohsenmehri/FAM/tree/316d0ac06399011216a893c2e2973144bb134bc5/File2)

تست XAUUSD M1 از ۳ ژانویه ۲۰۱۴ تا توقف اجباری ۲۷ اکتبر ۲۰۲۵ اجرا شد. موجودی نهایی MT5 برابر ۱۳٫۹۲ دلار بود. ستاپ ۵۷۴۲ در RX به‌صورت EOT_OPEN ذخیره شده و زیان تسویه اجباری ۲۴۲٫۵۷ دلاری در جمع ستاپ‌های بسته‌شده نیست.

## بازسازی گزارش همین اجرا

در پوشه کاری جداگانه، هر شش فایل آرشیو را کنار هم بگذارید و Files.zip را با ابزار سازگار با ZIP چندبخشی در out استخراج کنید تا out/Files/20261221.log و out/Files/FAM_Runs موجود باشند. دستورهای زیر را از همان پوشه با مسیر مناسب اسکریپت‌ها اجرا کنید. به Python 3.11 یا جدیدتر، Pillow و openpyxl نیاز است.

```sh
python inspectrun.py
python checkids.py
python photos.py
python book.py
```

گزارش بازسازی‌شده با نام FAM_Audit_rebuilt.xlsx ذخیره می‌شود. متن‌های توضیحی و تاریخ‌های این اسکریپت‌ها مخصوص همین اجرا هستند.

نتیجه validation.txt از نسخه محلی اعتبارسنج کامیت 4bf0b86 به دست آمد. در کپی محلی چهار مقدار زیر به VALID_MATCH_TYPES_V3_3 اضافه شدند. این تغییر در کد اصلی مخزن اعمال نشده است.

- SAME_P3_SAME_SCALE_DIFF_P1P2
- SAME_P3_DIFF_SCALE_DIFF_P1P2
- SAME_BAR_SAME_SCALE_DIFF_P3
- SAME_BAR_OTHER

SHA256 (FAM_Audit.xlsx) `1ec85f793bc484bde2211f59c8bce6ff3b816269e40ad657ceb36dc9c54a632e`
