# اصلاحیه Stage 12.2.1 — تصحیح نگاشت ستون‌ها، جهت RSI و همتاسازی پیش از ورود

- **کامیت مبنا:** `c073faa9ed438bb966d3c6039f206df6b3a1bce0`
- **شاخه فعال:** `arena/53546dc1-fam`

## ۱. اصلاحات اعمال‌شده در `scripts/07_stage12_2_1_and_12_3.py`
1. **نگاشت واقعی ستون‌ها با حالت Fail-Closed (`results/17_corrected_feature_schema.csv`):**
   - `S4_M15_ADX_AgainstOnly`
   - `S4_M30_ADXSlope5`
   - `S4_PreEntry_D_bps`
   - `S7_EMAs_Ag24`
   - `S7_HTF_PriceAgEMA200`
   - `S7_Gann_HTF4_Aligned`
   - و سایر ستون‌های واقعی `Phase5_SignalGate` (۱۲۰ ستون) تأیید و در صورت نبود هر ستون الزامی، اجرا متوقف (Fail-Closed) می‌شود.
2. **حذف وارونه‌سازی مضاعف `RSI_M5_Slope5`:** این ستون در `SignalGate` قبلاً جهت‌دار شده است؛ بنابراین برای `SELL` دوباره علامت آن تغییر داده نشد.
   - `T01`: `RSI_M5_Slope5 <= -1.3185`
   - `Soft Band`: `-1.3185 < RSI_M5_Slope5 <= -0.80`
   - `SignalID 7472` (`SELL`, `RSI_M5_Slope5 = -1.825710`) دیگر در `Soft_Band_Momentum_Failure` قرار نمی‌گیرد.
3. **بازتولید صحیح خانواده‌های شکست ۳۷ استاپ (`results/18_corrected_stop_failure_families.csv`):**

| خانواده شکست (اصلاح‌شده) | تعداد | سهم از ۳۷ استاپ |
|---|---:|---:|
| **`Full_Stack_Steamroller`** | **21** | **56.76%** |
| **`Exhausted_Yet_Persistent_Trend`** | **7** | **18.92%** |
| `Soft_Band_Momentum_Failure` | 2 | 5.41% |
| `Accelerating_Counter_Trend` | 2 | 5.41% |
| `Freed_Slot_Exposure` | 2 | 5.41% |
| `Divergence_Failure_With_HTF_Alignment` | 2 | 5.41% |
| `Mixed_Or_Other` | 1 | 2.70% |

4. **همتاسازی توسعه‌یافته پیش از ورود (`results/19_enhanced_matched_wins.csv`):** با استفاده از جهت یکسان `BUY/SELL`، نزدیکی زمانی، شباهت `ATR_M1`، شباهت `S4_PreEntry_D_bps`، سشن معاملاتی و طول بازه پیوت‌ها (`PivotSpan_Min`) بدون استفاده از هیچ متغیر پس از ورود انجام شد.
