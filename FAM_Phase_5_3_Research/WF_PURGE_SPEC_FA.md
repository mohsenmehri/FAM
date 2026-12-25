# مشخصات Purged Nested Walk-Forward فاز ۵.۳

## تعریف پنجره‌ها
برای Outer Test Year برابر Y:
- Inner Train: سیگنال‌های SignalDT در سال‌های ۲۰۱۴ تا Y-3.
- Inner Validation: سیگنال‌های SignalDT در سال‌های Y-2 تا Y-1.
- Outer Test: سیگنال‌های SignalDT در سال Y.

## قانون purge
برای انتخاب مدل، نتیجه معامله فقط وقتی قابل استفاده است که معامله قبل از مرز زمانی مربوطه بسته شده باشد:
- Train: CloseDT < شروع Inner Validation.
- Validation: CloseDT < شروع Outer Test.
- هر معامله‌ای که در مرز باز باشد، از محاسبه امتیاز آن پنجره حذف و به‌عنوان CENSORED_AT_BOUNDARY شمارش می‌شود.
- سیگنال‌های خارج از پنجره SignalDT نباید وارد آن پنجره شوند.
- Embargo پس از هر مرز باید حداقل برابر حداکثر افق نگهداری معتبر باشد؛ این افق از توزیع واقعی SignalDT تا CloseDT و قواعد سانسور استخراج و قبل از دیدن نتیجه Fold منجمد شود.

## نکته کلیدی
صرفاً فیلترکردن CloseDT کافی نیست؛ باید اطمینان حاصل شود که تمام فیچرها در SignalDT قابل دسترس بوده‌اند و هیچ ستونی با اطلاعات پس از SignalDT در انتخاب فیلتر استفاده نشده است. شناسه‌های تکراری، معامله‌های چندپله‌ای و معاملات هم‌پوشان باید بر اساس SetupID/SignalID و lifecycle واقعی حسابرسی شوند.

## خروجی لازم برای هر Fold
OuterYear, TrainSignalN, TrainCompletedN, TrainPurgedN, TrainCensoredN, ValSignalN, ValCompletedN, ValPurgedN, ValCensoredN, EmbargoDays, SelectedRule, FallbackToT01, OOSSignalN, OOSCompletedN, OOSCensoredN, OOSStops, OOSStep4Plus, OOSStep5, OOSNet, OOSGrossWin, OOSGrossLoss, OOSPF.

## ممنوعیت‌ها
- استفاده از سود معامله‌ای که بعد از مرز بسته شده در Train/Validation ممنوع.
- انتخاب Embargo پس از مشاهده نتایج OOS ممنوع.
- تغییر پارامترها در ۲۰۲۶ ممنوع.
- تعمیم نتایج static subset simulation به نتایج واقعی MT5 ممنوع.
- تأیید Live ممنوع.
