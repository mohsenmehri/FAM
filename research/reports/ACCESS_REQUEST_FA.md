# درخواست دسترسی — بسته‌های Stage 24/25/26

## وضعیت فعلی

پوشه `https://drive.google.com/drive/folders/1L8GcRLq9BIYYw653VxZAK__gnjtrKnIP` برای من قابل خواندن نیست. هر دو فرم لینک (`?usp=drive_link` و `?usp=sharing`) به صفحه ورود Google هدایت می‌شوند. حساب Google در این محیط متصل نیست و من نمی‌توانم و نباید رمز یا کد ورود بگیرم.

Dropbox متصل است، اما در پنج مسیر زیر هیچ‌کدام از چهار بسته وجود ندارد:

- `/`
- `/FAM_Backtest_New_Export`
- `/FAM_Research_4_0_Fix1_Results_Common`
- `/FAM_Research_4_0_Fix1_Results_Common/Per_Mode_Zips`
- `/FAM_Research_4_0_Fix1_Results_Common/R40_Fix1_CSVs`

مخزن git هم فقط تا `Div/stage20` را دارد.

## یکی از این سه راه کافی است

### گزینه ۱ (سریع‌ترین) — عمومی‌کردن لینک Drive

در Drive روی پوشه → Share → General access → **Anyone with the link** → Viewer. سپس همان لینک را بفرستید. بعد از آن من فایل‌ها را دانلود، SHA256 و CRC32 می‌گیرم و کار را ادامه می‌دهم.

### گزینه ۲ — آپلود در Dropbox

در حساب Dropbox متصل، پوشه‌ای به نام `/FAM_Stage24_26_Packages` بسازید و چهار فایل را همان‌جا بگذارید:

- `FAM_Stage24_CoreRisk_Research.zip`
- `FAM_Stage24_Final_Audit.zip`
- `FAM_Stage25_Ladder_Risk_Research.zip`
- `FAM_Stage26_Adaptive_Ladder_Risk_Research.zip`

من به Dropbox دسترسی خواندن دارم و بلافاصله شروع می‌کنم.

### گزینه ۳ — پیوست در همین گفتگو

فایل‌ها را مستقیماً به پیام پیوست کنید. محدودیت آپلود در محیط کاری حدود ۱۰۰ مگابایت برای هر فایل است؛ اگر بسته‌ای بزرگ‌تر است، تقسیمش کنید.

## آنچه بعد از دسترسی انجام می‌شود

1. SHA256 و CRC32 هر چهار فایل ثبت و با مقدار اعلامی شما مقایسه می‌شود.
2. ساختار داخلی استخراج و فهرست کامل فایل‌ها با اندازه و هش ثبت می‌شود.
3. بازتولید ده شاخص Stage 24 از فایل خام (Opened 2073، Completed 2072، Profitable 2023، Stops 5، Step4+ 190، Step5 56، Net 5778.45، Completed profit 5929.86، PF 4.275، DD 661.24).
4. بازتولید ۹ عدد Stage 25 و ۵ عدد Stage 26.
5. تمرکز ویژه روی تنها ناسازگاری آماری یافت‌شده: ۴۹ ستاپ غیرسودده تکمیل‌شده در Stage 24 در برابر ۱۱ مورد در ران محلی (p = 5e-6). توزیع `FinalEvent` این ۴۹ مورد تفکیک می‌شود.
6. سپس مقایسه هم‌سنگ فیلترها با Stage 24 و تصمیم GO / CONDITIONAL GO / NO-GO بر پایه شواهد.

## نکته مهم

بسته‌های پژوهشی جای آرشیوهای خام بک‌تست را نمی‌گیرند. هر جا شاخص فقط در آرشیو خام قابل بازتولید باشد (مثل منحنی Equity و Drawdown)، همان‌جا صریحاً BLOCKED اعلام می‌شود.
