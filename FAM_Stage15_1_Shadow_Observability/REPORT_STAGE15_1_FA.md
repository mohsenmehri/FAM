# Stage 15.1 — مشاهده‌گر پژوهشی پس از ورود

**STATIC PASS / NOT COMPILED / NOT BACKTESTED / NO LIVE AUTHORIZATION**

این بسته ادامه Stage 15 است؛ هیچ مدل یا فیلتر پس از ورود وارد تصمیم معاملاتی نشده است. مرجع سورس Stage13.1: aef9706ad4425ad3901092b23d9e786cc7317290. حذف ماژول مستقل و بازگرداندن پنج hook سورس پایه را بایت‌به‌بایت بازمی‌سازد. هیچ تغییری در main، واگرایی، گان، فاصله پله‌ها، لات، TP یا استاپ پژوهشی ۳۰۰ دلار ایجاد نشده است.

## قرارداد داده
- SNAP (۵۳ ستون): پس از منطق OnTick، نخستین تیک کندل M1 یا پس از دسته رویداد معامله، برای هر ستاپ فعال. زمان مشاهده و تیک، bid/ask، D، پله و registry، اکوئیتی و مارجین حساب، وضعیت اسکن.
- TF (۲۳ ستون): شش TF، RSI/ADX شیفت ۱ و ۶، DI، ATR، چهار EMA، BB، close کندل بسته. ValidMask چهارده بیتی؛ نامعتبر خالی نه صفر. Gann جدید محاسبه نشده؛ داده قدیمی حفظ شده است.
- ORD (۲۰) و POS (۱۷): سفارش و پوزیشن واقعاً موجود، ticket، شناسه، price/volume/SL/TP/time. پله سفارش فقط بر اساس ticket دقیق registry، پله پوزیشن با R35C آفلاین تطبیق داده می‌شود. اگر selection اولیه قابل بازیابی نباشد اسکن UNKNOWN است، نه صفر. تلاش بازیابی selection و ثبت failure؛ failure مشاهده‌گر را متوقف می‌کند.
- TX (۳۴): callback خام، بعد از منطق اصلی؛ زمان quote زمان واقعی fill نیست. شماره event ترتیب مشاهده است نه ترتیب قطعی اجرا. request/result فقط در REQUEST پر می‌شود. snapshot فوری در لحظه fill تضمین نمی‌شود؛ ممکن است ستاپ پیش از تیک بعد بسته شده باشد. R34B/R35C/Limits اصلی لازم‌اند. عدم افت رویداد و تیک فقط در اجرای واقعی سنجیدنی است.
- SUM (۲۳): شمارنده ردیف، error، cap، restore، Warmup و TX باقی‌مانده.
- SignalID از join SetupID در Phase5_SignalGate همان اجرا. کلید RunID/SetupID/SnapshotID. شش CSV جدید در Agent-local؛ prefix موجود بازنویسی نمی‌شود. فایل‌های قدیمی EA همچنان FILE_COMMON هستند.
- سقف پیش‌فرض ۶ میلیون ردیف یا ۲۰۴۸ MiB (کنترل هر ۱۰۲۴ ردیف با overshoot محدود)؛ flush هر ۸۱۹۲ و پایان. توقف مشاهده‌گر نباید معامله را متوقف کند. هزینه زمانی و اثر روی selection/صف/تیک باید در MT5 آزموده شود.
- Margin حساب و سود سبد جدا؛ ResearchHeadroom صرفاً استاپ دلاری حساب است نه مارجین کال.

## دستور اجرا
۱. فایل src/FAM_Stage15_1_Shadow_Observability.mq5 را با همین نام در MQL5/Experts بگذار و فقط F7 (Release). هر خطای کامپایل: توقف و ارسال Compile Log. EX5 را ثابت نگه دار.
۲. Machine B (i5-11400، LiteFinance-MT5-Demo 6410)، XAUUSD/M1، Every tick based on real ticks، 2014.01.01 تا 2026.08.21، Forward=No، Deposit=100000 USD، Leverage=1:100، Zero latency، Optimization Disabled، Visual off. INI صرفاً کمکی، GUI کنترل شود.
۳. ابتدا S151_BAL_OFF.set سپس S151_BAL_ON.set؛ هر دو همان ۲۵۸ ورودی S13_BAL_B2_BOTH، فقط پرچم observer متفاوت. Agent محلی، یک اجرا. هیچ فایل قبلی را پاک نکن؛ محیط مستقل و Common Data و Tester Journal تمیز. انتخاب Agent متفاوت به تنهایی FILE_COMMON را جدا نمی‌کند.
۴. قبل از اجرای بعدی کل فایل‌های قدیمی همان run از Common/Files، شش S151 از Agent واقعی در ON، ژورنال خام کامل مدیر Tester (فقط یک run و thread finished) و HTML/XML رسمی را مستقل آرشیو کن. در OFF هیچ S151 نباشد. پوشه Provenance شامل FAM_Stage15_1_Shadow_Observability.ex5 و .mq5، SET همان اجرا، Compile_Log.txt، MT5_Report.html، MT5_Report.xml و نمودارهای PNG و PRE_TEST_SHA256.txt و POST_TEST_SHA256.txt؛ هر فایل هش دقیقاً سه خط «64_hex  filename» برای MQ5/EX5/SET. قبل و بعد از تست از فایل‌های واقعی هش بگیر.
۵. Python 3.11:
    python validation/validate_stage15_1.py --off /path/BAL_OFF --on /path/BAL_ON --historical /path/extracted_S13_BAL_B2_BOTH
مرجع خام: main@245836287f0590816dbdf2f253f8e6997e01f371. مرجع گزارش قبلی: ۷۶۳۷ سیگنال، ۱۷۴۸ باز، ۱۷۴۷ تکمیل، ۱ EOT، ۱۷۰۵ برد، ۵ استاپ، سود تکمیل ۴۶۵۳٫۶۸ دلار و با EOT ۴۵۰۲٫۲۷. تطابق ده CSV معاملاتی ردیف‌به‌ردیف (فقط RunID مستثنا)، نه اجبار تعداد. اختلاف قالب یا شناسه نیازمند ممیزی واقعی و بدون تغییر داده است.
۶. Validator شامل ۲۶۱ ورودی، مدل/تاریخ/تیک/کندل/ژورنال/هش، گروه شش TF، ماسک/زمان بسته، SetupID، عدم یتیم، شمارنده، حداقل ۹۹٪ اسکن معتبر و TF معتبر پس از Warmup است. cached symbol اندازه metadata را ثابت نمی‌کند. وجود HTML/XML را کنترل می‌کند ولی Official EqDD/Delay نیازمند بررسی انسانی است. بررسی مقطعی TX در برابر deal history، پوشش بین تیک‌ها، profiling و تأیید انتخاب صحیح order/position نیز لازم است. setup coverage ناقص باید بررسی شود؛ معامله کوتاه ممکن است snapshot نداشته باشد.
۷. پس از پذیرش واقعی BAL OFF/ON و بررسی انسانی، CON_ON و REC_ON اجرا شوند؛ برای ادعای عدم اثر در هر بازو A/B جدا لازم است. Stage15.2 پس از دریافت داده واقعی به time-to-next-step / STOP / TP / EOT علّی می‌پردازد. هیچ مجوز تغییر عملیاتی سفارش‌ها صادر نشده است.

## شواهد
validation/static_audit.json: ممیزی ایستا، نه کامپایل. validation/synthetic_tests.txt: ۴ گروه تست ساختگی شامل شش نقص خصمانه، نه تست MT5. MetaEditor در محیط لینوکس در دسترس نیست؛ هیچ بک‌تست جدیدی اجرا نشده است.
