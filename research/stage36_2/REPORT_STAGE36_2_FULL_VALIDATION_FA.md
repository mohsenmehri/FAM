# Stage 36.2 — اعتبارسنجی کامل داده v1.3

ورودی ثابت main@f988c30a27ae0ffadc827af8d272c7955e737346:FAM_HIST_EXPORT_V13_FULL. چهار قطعه از Git blob خوانده شد. SHA-256 در SOURCE_ARCHIVE_SHA256.txt و هش ۱۸ فایل استخراج شده در EXTRACTED_SHA256.txt. آزمون unzip -t بدون خطا؛ استخراج کامل. داده خام در شاخه پژوهشی تکرار نشده است.
مرجع منجمد: 22326a89707cc77498973a1d858f2148b9ce8bdb:research/tables/stage28_stage18_candidates_enriched.csv (SHA256 0ff4bf279b9831da88f860639ab3a2672da347dd6e95d8d38bf332e0e1ac7fe3).
بازبین منجمد verify_historical_export_v1_3.py از همان کامیت، بدون تغییر، خروجی 0 و PASS. کنترل تمام بارها و RMA/RSI/ATR، schema، ترتیب/یگانگی زمان، OHLC، زمان و epoch، مرزها، سال/ماه، gap ledger و شمارش انجام شد.
- ۴۱۳۲۹۹۸ کل، ۱۴۳۹ پیش از 2014.01.03، ۴۱۳۱۵۵۹ مرجع؛ آغاز 2014.01.01 23:00 و آخرین کندل 2026.08.20 23:59.
- ۱۵۲ بلوک ماهانه، ۱۳ فایل سالانه، وضعیت COMPLETE، zero invalid OHLC/duplicate/nonmonotonic در گزارش صادرکننده و بازبین PASS.
- ۱۶۵۳۱۹۴۹ مقدار اندیکاتور دارای مقدار پس از بذر (۴×۴۱۳۲۹۹۸ منهای ۴۳ مقادیر اولیه نامعتبر)؛ هیچ اختلاف در tolerance=1.1e-6 بازبین. 43 مقدار بذر نیز طبق ضرورت خالی هستند.
- 9147 فاصله بین کندل‌ها؛ 191 weekend و 478 holiday suspected و 8478 unknown طبق طبقه‌بندی غیرمرجع صادرکننده. این اعداد تعداد فقدان واقعی کندل در بازار باز نیستند.
- تطبیق مستقل تمام ۸۰۵۶ کاندید (۷۶۳۷ Rank1+۴۱۹ رقیب) از PTime و RTime و جهت؛ BUY low / SELL high. ۴۱۲۱۵/۴۱۲۱۵ زمان، ۲۴۱۶۸/۲۴۱۶۸ قیمت دقیق (max=0)، ۲۴۱۶۸/۲۴۱۶۸ RSI با تلورانس 1e-6 (max=4.999990039777913e-7). هر ۸۰۵۶ سه پیوت در هر دو ویژگی منطبق. خروجی مقایسه سطری محلی تولید شد؛ خلاصه ماشین‌خوان و اسکریپت بازتولید در این پوشه.
- حکم: GO برای بازسازی آفلاین A0 و ممیزی مستقل موتور. تطبیق نقاط ثبت شده اثبات بازتولید خودکار تولید سیگنال نیست. شمارش برابر و تطبیق نقاط منتخب نیز اثبات بایت‌به‌بایت کل تاریخچه تستر نیست. هیچ بازده یا نتیجه معاملاتی به رقیب‌ها منتسب نشده است.
- مرجع سورس: main:f988c30a27ae0ffadc827af8d272c7955e737346:Div/stage26/FAM_Stage24_CoreRisk_Research.zip (SHA256 b372c823002a3c407fb666d8fcb5f17284d5813a31df27c39787bfb488fffce7)، فایل mq5 داخلی SHA256 c55a91018089f8858c655d1af4d914f3f88dbf52ee732db577648ccafdcb13a5.
- گام بعد: port دقیق دستورات ReferenceCompare, ReferenceIsPivot, ReferenceAddPair, ReferenceFindPattern, ReferenceProcessClosedBar و warmup/active_end/first match از سورس؛ ثبت مستقل همه خروجی‌ها و تطبیق کلید دقیق با Stage18، تحلیل اختلاف قبل از A1. هیچ آستانه بهینه‌سازی نشده؛ EA و SET و main بدون تغییر.
- بازتولید: python verify_historical_export_v1_3.py --dir EXPORT_DIR؛ python compare_full_pivots.py EXPORT_DIR stage28_stage18_candidates_enriched.csv OUT_DIR. فایل خروجی PIVOT_RECONCILIATION.csv عمداً در شاخه تکرار نشده؛ برنامه آن را می‌سازد.
