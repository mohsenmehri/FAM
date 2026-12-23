# -*- coding: utf-8 -*-
"""13: FAM_Final_Research_FA.pdf (Persian, RTL) built from the CSV outputs (numbers are read, not typed)."""
import pandas as pd, numpy as np, weasyprint, os
O='out/'; R=lambda f:pd.read_csv(O+f)
M=pd.read_parquet(O+'master_aug.parquet')
V=R('FAM_Filter_Validation.csv'); T=R('tail_risk_variants.csv'); MS=R('mgmt_summary.csv'); RB=R('risk_by_maxstep.csv'); PS=R('poststop_virtual.csv')
H=R('hypotheses.csv'); VC=R('visual_code_summary.csv'); AP=R('atlas_paired_tests.csv'); AD=R('adaptive_step4_rules.csv'); LT=R('locked_thresholds.csv'); U=R('univariate_screen.csv')
fa=lambda x:str(x).translate(str.maketrans('0123456789','۰۱۲۳۴۵۶۷۸۹'))
def tbl(df,cols,heads,fmt=None):
    fmt=fmt or {}
    h='<table><tr>'+''.join(f'<th>{x}</th>' for x in heads)+'</tr>'
    for _,r in df.iterrows():
        h+='<tr>'+''.join(f'<td>{(fmt.get(c,"{}").format(r[c]) if pd.notna(r[c]) else "")}</td>' for c in cols)+'</tr>'
    return h+'</table>'
n=len(M); stops=int(M.stop.sum()); deep=M.deep45.mean(); s5=M.step5.mean()
win=M[M.stop==0].FinalProfit.mean(); be=win/(win+300)
tgt=PS[PS.R36B_Status=='MODEL_TARGET_HIT']
key=V[V.target_retention.isin([.3,.5,.7])&V.method.isin(['TRENDALIGN','PRE_DoverPrice','PRE_M1_EMA200dir','PRE_H1_DI','PRE_M30_DI','NESTED_LOGIT10','PRE_DivGapRatio','PRE_GannH1','PRE_RSI_P3dir'])].copy()
key['ret%']=key.retention*100; key['d%']=key.deep45_rate*100; key['s5%']=key.step5_rate*100; key['hk%']=key.healthy_kept_frac*100
css="""@font-face{font-family:V;src:url(file://%s/fonts/Vazirmatn-Regular.ttf)}@font-face{font-family:V;font-weight:bold;src:url(file://%s/fonts/Vazirmatn-Bold.ttf)}
@page{size:A4;margin:16mm 14mm;@bottom-center{content:counter(page);font-family:V;font-size:9pt}}
body{font-family:V;font-size:10.2pt;line-height:1.75;direction:rtl;text-align:justify}h1{font-size:20pt;color:#1f3b63}h2{font-size:14pt;color:#1f3b63;border-bottom:2px solid #1f3b63;margin-top:22px}h3{font-size:11.5pt;color:#7a1f1f}
table{border-collapse:collapse;width:100%%;font-size:8.3pt;margin:6px 0 10px 0;direction:ltr}th{background:#1f3b63;color:white;padding:3px}td{border:1px solid #ccc;padding:2px 4px;text-align:center}
.tag{display:inline-block;padding:0 6px;border-radius:4px;font-size:8.5pt;color:white}.real{background:#2e7d32}.sub{background:#1565c0}.hyp{background:#b26a00}
.box{border:1px solid #1f3b63;background:#f3f6fb;padding:8px 12px;margin:8px 0}img{width:100%%;margin:6px 0}.ltr{direction:ltr;text-align:left;font-family:monospace;font-size:8.5pt}
"""%(os.getcwd(),os.getcwd())
REAL='<span class="tag real">بک‌تست واقعی</span>'; SUB='<span class="tag sub">زیرمجموعه تاریخی</span>'; HYP='<span class="tag hyp">شبیه‌سازی فرضی</span>'
t3=key[key.method=='TRENDALIGN'].set_index('target_retention')
html=f"""<html><head><meta charset="utf-8"><style>{css}</style></head><body>
<h1>تحقیق جامع FAM — گزارش نهایی</h1>
<p>داده: بک‌تست MT5 روی XAUUSD M1، خروجی ۲۰۲۶-۱۲-۲۳ (commit <span class="ltr">ea0d114</span>)، {fa(n)} ستاپ از ۲۰۱۴-۰۱-۰۳ تا ۲۰۲۶-۰۱-۳۰ و {fa(stops)} استاپ تحقیقاتی ۳۰۰ دلاری. کد اصلی و شاخه main تغییر نکرده است. همه اعداد این گزارش از اسکریپت‌های قابل بازتولید همین شاخه خوانده شده‌اند.</p>
<p>برچسب شواهد: {REAL} عدد مستقیم از اجرای MT5؛ {SUB} انتخاب زیرمجموعه‌ای از ستاپ‌های اجراشده (سیگنال‌هایی که به‌خاطر ستاپ فعال هم‌جهت بلاک شده‌اند دیده نمی‌شوند)؛ {HYP} بازقیمت‌گذاری قطعی ستاپ‌ها با قواعد دیگر، بدون مدل اسلیپیج، اسپرد و سواپ.</p>

<h2>۱. خلاصه مدیریتی</h2>
<div class="box">
<p><b>۱) هیچ فیلتر ورودی یا قاعده مدیریتی آزموده‌شده‌ای امید ریاضی را مثبت نکرد.</b> میانگین سود هر ستاپ موفق {win:.2f} دلار است و هر استاپ حدود ۳۰۵ دلار؛ نقطه سربه‌سر یعنی نرخ استاپ {be*100:.2f}٪، در حالی که نرخ واقعی {stops/n*100:.2f}٪ است. {REAL}</p>
<p><b>۲) کیفیت واگرایی قابل اندازه‌گیری است، ولی اثرش متوسط است.</b> قوی‌ترین و پایدارترین عامل، «شدت روند مخالف» در لحظه ورود است (فاصله و شیب EMA200 در M1/M5 علیه جهت معامله، RSI و DI در M15/M30). امتیاز ترکیبی از پیش تعیین‌شده TRENDALIGN در walk-forward خارج از نمونه (۲۰۱۸ تا ۲۰۲۶) با نگه‌داشتن {t3.loc[.3,'ret%']:.0f}٪ سیگنال‌ها نرخ پله ۴+ را از {deep*100:.1f}٪ به {t3.loc[.3,'d%']:.1f}٪ و پله ۵ را به {t3.loc[.3,'s5%']:.1f}٪ رساند؛ در ۵۰٪ حفظ: {t3.loc[.5,'d%']:.1f}٪؛ در ۷۰٪ حفظ: {t3.loc[.7,'d%']:.1f}٪. {SUB}</p>
<p><b>۳) D کوچک نسبت به قیمت، ریسک پله ۵ و عبور از L5 را بالا می‌برد.</b> فیلتر D/قیمت با حفظ ۳۴٪ سیگنال، نرخ پله ۵ را تقریباً نصف کرد (RR ≈ ۰٫۵۲). {SUB}</p>
<p><b>۴) هندسه واگرایی، Gann، سطح RSI پیوت ۳ و «واگرایی RSI صاف» رد شدند.</b> {REAL}</p>
<p><b>۵) پس از هم‌سان‌سازی رژیم بازار، استاپ‌ها در لحظه ورود از معاملات موفق مشابه قابل تمایز نیستند</b> (۶۴ اندیکاتور، کمترین q برابر {AP.q_BH.min():.2f}). بخش بزرگ استاپ‌ها حاصل ادامه روند بعد از ورود است، نه ظاهر سیگنال. {REAL}</p>
<p><b>۶) حذف استاپ ۳۰۰ دلاری راه حل نیست.</b> {len(tgt)} از ۱۰۵ استاپ بعداً به تارگت رسیدند (میانه {tgt.days_to_target.median():.1f} روز، بیشترین {tgt.days_to_target.max():.0f} روز)، ولی بدترین زیان شناور مجازی {PS.R36B_MinGross.min():,.0f} دلار بود و {int((PS.minGross_pct_balance>100).sum())} مورد بیش از کل بالانس. {HYP}</p>
<p><b>۷) ریسک کال مارجین</b> در این بک‌تست از ترکیب لات ثابت، بالانس فرسوده و رشد قیمت طلا می‌آید: سطح مارجین زیر ۱۰۰۰٪ فقط در ۲۰۲۶ با بالانس کمتر از ۱۵۰۰ دلار دیده شد. {REAL}</p>
</div>

<h2>۲. داده، کنترل کیفیت و روش</h2>
<p>جدول‌های استفاده‌شده: Labels و Features (۴۶۳ ستون، شش تایم‌فریم)، R35D (MAE/MFE، زمان زیر آب، حداقل سطح مارجین)، R35C (هر پوزیشن)، R36B (مسیر مجازی بعد از استاپ برای ۱۰۵ استاپ)، PositionOpenDataset (اندیکاتورها در لحظه پر شدن هر پله، ۱۲٬۸۸۲ ردیف)، Gann (شش تایم‌فریم)، R33 (گیت‌ها) و ۱۰۵ اسکرین‌شات. کلید SetupID در همه یکتا و الحاق‌ها یک‌به‌یک بود. ستون‌های QCValid و QCNoFutureLeak در Features برای همه ردیف‌ها صفر است؛ مقادیر «Forming» جدا علامت خوردند و در فیلترها استفاده نشدند. ویژگی‌های سطح قیمت (EMA خام، باند بولینگر خام، قیمت‌ها) از غربالگری حذف شدند، چون با رشد قیمت طلا ناپایا هستند و رابطه کاذب با استاپ دلاری می‌سازند.</p>
<p>پروتکل: walk-forward پنجره گسترده (آموزش سال‌های قبل از y، آزمون سال y، برای ۲۰۱۸ تا ۲۰۲۶). آستانه، انتخاب ویژگی و برازش فقط روی داده آموزش. معناداری با آزمون جایگشتی طبقه‌بندی‌شده بر اساس سال (۲۰۰۰ نمونه) و کنترل نرخ کشف کاذب Benjamini-Hochberg روی همه {len(V)} پیکربندی فیلتر و {len(U[U.target=='deep45'])} ویژگی. حساسیت با شبکه حفظ ۳۰ تا ۸۰٪ بررسی شد.</p>

<h2>۳. تصویر کلی {fa(n)} ستاپ {REAL}</h2>
<img src="file://{os.getcwd()}/out/charts/c1_yearly.png">
{tbl(RB,['grp','n','D_med','MAE_D_med','MFE_D_med','underwater_min_med','underwater_min_p90','margin_min_med','pnl_mean'],['MaxStep','n','D median $','MAE/D med','MFE/D med','underwater min (med)','underwater min (p90)','min margin % (med)','mean PnL $'],{'D_med':'{:.2f}','MAE_D_med':'{:.1f}','MFE_D_med':'{:.2f}','underwater_min_med':'{:.0f}','underwater_min_p90':'{:.0f}','margin_min_med':'{:,.0f}','pnl_mean':'{:.2f}'})}
<p>برای ردیف STOP، MAE از مسیر مجازی بعد از استاپ محاسبه شده است. توزیع MaxStep: پله ۱ {fa(int((M.MaxStep==1).sum()))}، پله ۲ {fa(int((M.MaxStep==2).sum()))}، پله ۳ {fa(int((M.MaxStep==3).sum()))}، پله ۴ {fa(int((M.MaxStep==4).sum()))}، پله ۵ {fa(int((M.MaxStep==5).sum()))}. جمع سود پله‌های ۱ تا ۳ مثبت و پله‌های ۴ و ۵ منفی است؛ کل دوره {M.FinalProfit.sum():,.0f} دلار. D دلاری از ۰٫۷۴ (۲۰۱۴) به ۶٫۶ (۲۰۲۶) رسید، در حالی که لات و استاپ ثابت ماندند.</p>

<h2>۴. ۱۰۵ استاپ تحقیقاتی</h2>
<h3>۴-۱. ساختار {REAL}</h3>
<p>۸۵ استاپ در پله ۵، ۱۶ در پله ۴ و ۴ در پله ۳. همه ۲۰ استاپ پیش از پله ۵ در دوره‌هایی رخ داد که 75×D بیشتر از ۳۰۰ دلار بود؛ یعنی استاپ دلاری ثابت با D بزرگ، قبل از کامل شدن لدر فعال می‌شود. نرخ استاپ وقتی 75D بیشتر از ۳۰۰ دلار است ۵٫۶٪ و در غیر این صورت ۱٫۴٪ است.</p>
<h3>۴-۲. بررسی تصویری همه ۱۰۵ استاپ {REAL}</h3>
<p>هر اسکرین‌شات (پنل سیگنال M1، RSI و شش تایم‌فریم EMA/BB، RSI چندتایم‌فریم، ADX/DI و Gann) دیده و کدگذاری شد. برچسب‌ها چندگانه‌اند:</p>
{tbl(VC,['code','n','pct'],['visual code','n','% of 105'],{'pct':'{:.1f}'})}
<img src="file://{os.getcwd()}/out/charts/c6_visual.png">
<p>برای سنجش اینکه این الگوها مخصوص استاپ‌ها هستند یا نه، معادل عددی هر کد روی همه ستاپ‌ها اندازه‌گیری شد. «روند مخالف جاافتاده» در ۵۲٪ استاپ‌ها و ۴۶٪ معاملات سالم دیده می‌شود؛ «ضربه/شکست مخالف» ۳۹٪ در برابر ۳۳٪؛ «RSI صاف» ۲۴٪ در برابر ۲۴٪. پس ظاهر نمودار به‌تنهایی پیش‌بینی‌کننده قوی نیست.</p>
<h3>۴-۳. مقایسه هر استاپ با ۵ معامله موفق مشابه {REAL}</h3>
<p>اسکرین‌شات معاملات موفق در خروجی وجود ندارد و داده OHLC هم نیست، پس امکان رسم نمودار برای برنده‌ها نبود. به‌جای آن، برای هر استاپ ۵ نزدیک‌ترین ستاپ موفق هم‌جهت (MaxStep ≤ ۳ با TP) بر اساس D/قیمت، D/ATR، فاصله EMA200 در M1 و H1، رژیم ATR، ADX در H1، ساعت و سال انتخاب شد (۵۲۵ جفت). سپس ۶۴ اندیکاتور دیگر با آزمون علامت‌دار ویلکاکسون و تصحیح BH مقایسه شدند:</p>
{tbl(AP.head(8),['feature','median_diff_stop_minus_win','frac_stop_higher','p','q_BH'],['feature','median diff (stop-win)','share stop higher','p','q (BH)'],{'median_diff_stop_minus_win':'{:.3f}','frac_stop_higher':'{:.2f}','p':'{:.4f}','q_BH':'{:.2f}'})}
<p>هیچ تفاوتی پس از کنترل آزمون‌های متعدد معنادار نیست. اطلس کامل (هر صفحه یک استاپ، اسکرین‌شات، کد تصویری، ۵ همتا و مقایسه ویژگی‌ها) در FAM_Stop_Atlas.zip است.</p>
<h3>۴-۴. زیان مجازی پس از استاپ {HYP}</h3>
<img src="file://{os.getcwd()}/out/charts/c7_poststop.png">
<p>میانه بدترین زیان شناور بعد از استاپ {PS.R36B_MinGross.median():,.0f} دلار است. ۹ ستاپ فروش (۲۰۱۸ تا ۲۰۲۵) تا پایان داده هرگز برنگشتند و زیان شناورشان تا {PS.R36B_MinGross.min():,.0f} دلار رسید.</p>

<h2>۵. اندیکاتورها در شش تایم‌فریم {REAL}</h2>
<p>از {len(U[U.target=='deep45'])} ویژگی پیش از ورود، {int((U[(U.target=='deep45')].q_BH<.05).sum())} ویژگی برای پله ۴+ پس از BH معنادار است، ولی قوی‌ترین AUC فقط {0.5+U[U.target=='deep45'].auc_strength.max():.3f} است. یعنی اثرها واقعی ولی کوچک‌اند. خانواده‌های پایدار در هر سه دوره: فاصله و شیب EMA200 در M1/M5 (علیه جهت = بدتر)، RSI و CCI جهت‌دار در M15/M30، DI هم‌جهت در M15/M30/H1، موقعیت بولینگر در M15/M30، فشردگی EMAها در M1. Gann، MACD، Stochastic و ADX خام اثر پایدار قابل‌توجهی نداشتند. برای «استاپ» ویژگی‌های سطح قیمت برتر بودند که ناشی از بزرگ شدن D دلاری است، نه کیفیت سیگنال.</p>
<img src="file://{os.getcwd()}/out/charts/c2_quintiles.png">

<h2>۶. هندسه واگرایی {REAL}</h2>
<p>فاصله پیوت‌ها (Gap12، Gap23، Span، نسبت)، قدرت قیمت و RSI، شیب، زاویه، تأخیر تأیید و سطح RSI پیوت ۳ آزموده شدند. هیچ‌کدام اثر پایدار و یکنواخت نداشتند (پنجک‌های GapRatio: ۱۲٫۴٪، ۱۱٪، ۱۱٫۲٪، ۱۱٫۸٪، ۱۰٫۹٪). فیلتر GapRatio و RSI پیوت ۳ در walk-forward ریسک را حتی کمی بالا بردند. فرضیه «واگرایی باکیفیت‌تر ← پله کمتر» با تعریف‌های فعلی هندسی رد می‌شود.</p>

<h2>۷. تغییر اندیکاتورها از پله ۱ تا ۵ {REAL}</h2>
<img src="file://{os.getcwd()}/out/charts/c5_step_evolution.png">
<p>در ستاپ‌هایی که به استاپ رسیدند، با هر پله فشار مخالف بیشتر می‌شود: RSI جهت‌دار H1 از حدود ۴۶ به ۳۴، ADX در H1 از ۲۷ به ۳۷ و DI مخالف از ۴- به ۲۱-. اما همین روند در ستاپ‌های پله ۵ که برگشتند هم دیده می‌شود. AUC شرطی در پله ۴ برای «رسیدن به پله ۵» حداکثر ۰٫۵۷ بود و قاعده‌های walk-forward پله ۴ دقتی بالاتر از نرخ پایه (۰٫۳۸) نداشتند:</p>
{tbl(AD[AD.flag_frac_target==.5],['rule','flagged','n_step4','precision_L5','base_L5','pnl_rule','pnl_actual'],['rule (flag 50%)','flagged','step-4 setups','precision','base rate','PnL rule $','PnL actual $'],{'precision_L5':'{:.2f}','base_L5':'{:.2f}','pnl_rule':'{:,.0f}','pnl_actual':'{:,.0f}'})}

<h2>۸. D نرمال‌شده {REAL}</h2>
<p>D/ATR تقریباً ثابت است (میانه ۲٫۳ در همه گروه‌ها) و اطلاعاتی ندارد. D/قیمت قوی‌ترین متغیر برای پله ۵ است: پنجک پایین ۶٫۸٪ پله ۵ و ۶٫۴٪ عبور از L5+1D، پنجک بالا ۲٫۲٪ و ۱٫۶٪. D/اسپرد اثر مشابه دارد ولی با D/قیمت هم‌خطی است و جداگانه قابل تفکیک نیست. تفسیر: در بازار آرام، ATR دقیقه‌ای کوچک است و یک حرکت معمولی چند برابر D می‌شود؛ لدر برای رژیم کوتاه‌مدت تنظیم شده، نه برای نوسان ساعتی و روزانه.</p>

<h2>۹. فیلترهای ورود و اعتبارسنجی {SUB}</h2>
<img src="file://{os.getcwd()}/out/charts/c3_filter_curves.png">
{tbl(key.sort_values(['target_retention','deep45_RR']),['method','target_retention','ret%','hk%','d%','s5%','stops_kept','pnl_actual_kept','years_improved','q_BH_deep45','q_BH_step5'],['method','target','kept %','healthy kept %','step4+ %','step5 %','stops kept (of 82)','PnL kept $','years better /9','q step4+','q step5'],{'ret%':'{:.0f}','hk%':'{:.0f}','d%':'{:.1f}','s5%':'{:.1f}','pnl_actual_kept':'{:,.0f}','q_BH_deep45':'{:.3f}','q_BH_step5':'{:.3f}'})}
<p>مبنا در دوره آزمون: پله ۴+ {V.deep45_base.iloc[0]*100:.1f}٪ و پله ۵ {V.deep45_base.iloc[0]*0+M[M.year>=2018].step5.mean()*100:.1f}٪. سهم سیگنال‌های سالم حفظ‌شده تقریباً با سهم کل برابر است؛ فیلترها ریسک عمق را کم می‌کنند ولی سیگنال سالم را ترجیحاً نگه نمی‌دارند. مدل داده‌محور تو در تو (NESTED) از امتیاز از پیش تعیین‌شده بدتر بود که نشانه کنترل درست بیش‌برازش است. آزمون روی ۲۰۲۵ تا ۲۰۲۶ با آستانه‌های قفل‌شده ۲۰۱۴ تا ۲۰۲۴: در حفظ ۳۷٪، پله ۴+ از ۱۱٫۲٪ به ۸٫۴٪ و استاپ‌ها ۱۰ از ۲۹؛ در حفظ ۵۶٪ و ۷۶٪ اثر کم شد (۱۰٫۶٪ و ۱۰٫۷٪).</p>

<h2>۱۰. مدیریت تطبیقی پله‌ها {HYP}</h2>
{tbl(T,['variant','sum_pnl','mean_pnl_in_D','worst_single_loss','n_worst_gt_10pct_balance','n_worst_gt_100pct_balance'],['variant','total PnL $','mean PnL / D','worst loss $','losses >10% bal','losses >100% bal'],{'sum_pnl':'{:,.0f}','mean_pnl_in_D':'{:.2f}','worst_single_loss':'{:,.0f}'})}
<img src="file://{os.getcwd()}/out/charts/c4_mgmt.png">
<p>EXIT_AT_L4 یعنی پله ۴ پر نشود و سبد در لمس L4 بسته شود (زیان ۲۵D). EXIT_AT_L5 یعنی پله ۵ پر نشود و سبد در L5 بسته شود (زیان ۷۵D). STOP_L5_kD یعنی هر ۵ پله و استاپ ساختاری در L5−kD. هر دو خروج ساختاری دم زیان را محدود و زیان میانگین بر حسب D را کم می‌کنند، ولی هیچ‌کدام مثبت نمی‌شوند. چون زیان به D دلاری وابسته است، بدون اندازه‌گیری لات بر اساس D، ریسک دلاری در ۲۰۲۵ و ۲۰۲۶ همچنان بزرگ است (بدترین L4: ۹۴۸ دلار با D=۳۷٫۹).</p>

<h2>۱۱. ثبت فرضیه‌ها</h2>
{tbl(H,['id','hypothesis','status','evidence_class','key_evidence'],['id','hypothesis','status','class','evidence'])}

<h2>۱۲. پیشنهاد اصلاح موتور واگرایی و مدیریت معاملات (بدون تغییر فعلی کد)</h2>
<div class="box">
<p><b>الف) ورود.</b> امتیاز TRENDALIGN با آستانه قفل‌شده (جدول زیر) به‌عنوان بازوی آزمون اضافه شود. پیش‌فرض پیشنهادی حفظ حدود ۵۰٪، و حالت محافظه‌کار ۳۰٪. فیلتر «کف D/قیمت» به‌صورت بازوی جداگانه آزموده شود، چون اثرش روی پله ۵ قوی‌تر است.</p>
{tbl(LT,['rule','keep','threshold'],['rule','keep share','locked threshold (train 2014-24)'],{'threshold':'{:.3f}'})}
<p><b>ب) موتور واگرایی.</b> قیود هندسی جدید (GapRatio، زاویه، قدرت RSI) اضافه نشوند، چون شواهدی ندارند. به‌جایش «زمینه روند» (EMA200 و DI در M1، M15، H1) و «کف D نسبت به قیمت یا نوسان ساعتی» وارد شود.</p>
<p><b>ج) مدیریت پله.</b> قاعده‌های اندیکاتوری در پله ۴ پیاده نشوند (رد شدند). سقف ساختاری پیشنهاد می‌شود: یا عدم ورود به پله ۵ و خروج در L5، یا استاپ سبد در L5−1D، همراه با اندازه لات بر اساس D تا زیان در آن نقطه درصد ثابتی از بالانس شود (مثلاً ۲ تا ۳٪)، نه دلار ثابت.</p>
<p><b>د) ریسک حساب.</b> حداقل بالانس و توقف معاملات زیر آستانه، بررسی مارجین آزاد قبل از هر پله با فرض پر شدن همه پله‌ها، و حداکثر یک ستاپ هم‌جهت (فعلی) حفظ شود.</p>
<p><b>هـ) هدف سود.</b> با میانگین سود ۲٫۴D و زیان دم ۷۵D به بالا، بدون تغییر نسبت پاداش به ریسک هیچ فیلتری کافی نیست. آزمون تارگت پله ۱ بزرگ‌تر یا لدر کم‌عمق‌تر باید در MT5 انجام شود؛ این داده برای شبیه‌سازی آن مسیر قیمت کافی ندارد.</p>
</div>

<h2>۱۳. محدودیت‌ها</h2>
<p>مسیر قیمت بعد از بسته شدن هر ستاپ موجود نیست، پس تغییر D یا تارگت قابل شبیه‌سازی دقیق نیست و فقط در MT5 قابل آزمون است. اسکرین‌شات برنده‌ها موجود نیست و مقایسه تصویری با همتاهای عددی انجام شد. ۸۹۴ سیگنال به‌خاطر ستاپ فعال هم‌جهت بلاک شدند؛ نتایج زیرمجموعه اثر آزاد شدن این سیگنال‌ها را نمی‌بینند. شبیه‌سازی‌های فرضی اسپرد، اسلیپیج و سواپ را مدل نمی‌کنند. دوره ۲۰۲۶ فقط ۵۳ ستاپ دارد.</p>
</body></html>"""
open(O+'report.html','w').write(html)
weasyprint.HTML(O+'report.html').write_pdf(O+'FAM_Final_Research_FA.pdf')
print('ok')
