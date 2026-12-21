from common import *
import openpyxl as xl
from openpyxl.styles import PatternFill,Font,Alignment
from openpyxl.utils import get_column_letter
from PIL import Image
from openpyxl.drawing.image import Image as XI
wb=xl.Workbook();wb.remove(wb.active)
def sheet(title,h,data,w=None,pic=False):
 ws=wb.create_sheet(title);ws.sheet_view.rightToLeft=True;ws.freeze_panes='B2';ws.sheet_view.showGridLines=False
 ws.append(h)
 for y,row in enumerate(data,2):
  ws.append(row)
  if pic:
   ws.row_dimensions[y].height=182
   im=XI(f'thumb/{row[0]-1}.jpg');im.width=100;im.height=233;ws.add_image(im,'A'+str(y))
 ws.auto_filter.ref=ws.dimensions
 ws.row_dimensions[1].height=35
 for col in ws.columns:
  j=col[0].column
  ws.column_dimensions[get_column_letter(j)].width=w[j-1] if w and j<=len(w) else min(53,max(15,max(len(str(i.value)) for i in col)+3))
  for t in col:
   head=t.row==1
   t.fill=PatternFill('solid',fgColor='153453' if head else ('EBF4F6' if t.row%2==0 else 'FFFFFF'))
   t.font=Font(name='Tahoma',size=10,bold=head,color='FFFFFF' if head else ('B83236' if type(t.value) in (int,float) and t.value<0 else '143950'))
   t.alignment=Alignment(horizontal='center',vertical='center',wrap_text=head or title=='راهنما')
   if type(t.value)==float:t.number_format='#,##0.00#'
 if title=='راهنما':
  for j in range(2,ws.max_row+1):ws.row_dimensions[j].height=52
sheet('راهنما',['موضوع','توضیح'],[
['منبع','mohsenmehri/FAM • main @ 316d0ac • File2 • XAUUSD M1 • '+m['contract_phase']],
['پایان واقعی','از ۲۰۱۴/۰۱/۰۳ تا توقف اجباری ۲۰۲۵/۱۰/۲۷ ساعت ۱۱:۳۶. داده‌ای برای پایان ۲۰۲۵ یا ۲۰۲۶ در این اجرا وجود ندارد.'],
['مبنای محاسبه','مبالغ دلار هستند. گروه سال و ماه بر اساس ورود است. نتیجه ستاپ باز ۵۷۴۲ در سود و زیان بسته‌شده منظور نشده. سال ۲۰۲۵ ناقص است.'],
['موجودی نهایی','طبق لاگ ۱۳٫۹۲ دلار. خروج اجباری آخر در ردیف EOT_OPEN به صورت سود صفر ذخیره شده است.'],
['تفسیر','نوع خروج TP لزوماً سود نیست. ضریب سود برابر مجموع سودهای مثبت تقسیم بر قدر مطلق مجموع زیان‌هاست. حداکثر پله پس از ورود معلوم می‌شود.'],
['تصاویر','تصاویر پیروزی نمونه‌گیری شده‌اند. بندانگشتی‌ها برای تطبیق شماره با تصویر اصلی هستند. در ستون اول شماره زیر تصویر است.'],
['منشأ','RunID '+m['run_id']],['هش‌ها','SHA256 فایل استخراج‌شده برای بازبینی آینده ثبت شده است.']
],[23,103])
hdr=['گروه','ستاپ','بسته','سودده','زیان‌ده','STOP','TP زیان‌ده','سود مثبت','زیان منفی','خالص USD','ضریب سود']
sheet('سال',hdr,[['کل']+stats(r)]+group(lambda x:x['Step1FillTime'][:4]))
sheet('ماه',hdr,group(lambda x:x['Step1FillTime'][:7]))
for title,key in [('بیشترین پله','MaxStep'),('نوع تارگت','BrokerTPExecutionTargetType'),('خروج','FinalEvent'),('تطابق','MatchType')]:sheet(title,hdr,group(lambda x:x[key]))
sheet('جهت',hdr,group(lambda x:si[x['SetupID']]['Side']))
def item(x):
 i=x['SetupID'];d=si[i]
 return [int(i),x['Step1FillTime'],x['CloseTime'],d['Side'],int(x['MaxStep']),x['FinalEvent'],money(x)/100 if x['IsCensored']=='0' else None,x['BrokerTPExecutionTargetType'],x['MatchType'],d['PivotScale'],d['P1Time'],d['P2Time'],d['P3Time'],x['EventPath']]
h=['ستاپ','ورود','خروج','جهت','پله','نتیجه','خالص USD','نوع تارگت','تطابق','مقیاس','P1','P2','P3','مسیر']
sheet('زیان‌ها و توقف',h,[item(x) for x in r if money(x)<0 or x['IsCensored']=='1'])
sheet('تمام ستاپ‌ها',h,[item(x) for x in r])
pics=json.load(open('pics.json'))
sheet('بازبینی تصاویر',['عکس','ستاپ','نوع','جهت','ورود','پله','نتیجه','USD','عرض','ارتفاع','پراکندگی رنگ','تطابق جهت و خروج','زمان عکس سیگنال','زمان تایید','فایل','SHA256'],pics,[17],True)
sheet('ورودی‌ها',['پارامتر','مقدار'],list(m['inputs'].items()),[62,56])
files=[]
for f in sorted(root.rglob('*')):
 if not f.is_file():continue
 with f.open('rb') as fh: digest=hashlib.file_digest(fh,'sha256').hexdigest()
 v=next((x for x in m['files'] if x['filename']==f.name),{})
 files.append([f.name,f.stat().st_size,v.get('dataset_id'),v.get('data_rows'),v.get('file_size_bytes'),digest])
sheet('فهرست فایل‌ها',['نام','بایت','کد','تعداد رکورد','حجم اعلامی','SHA256'],files,[77,19,13,17,19,72])
sheet('عملیات ناموفق',['تاریخ','پیام متاتریدر'],[[x.split('\t')[-1][:19],x.split('\t')[-1][22:].strip()] for x in (root/'Files/20261221.log').open(encoding='utf-16') if 'not enough money for order' in x or 'position stop out triggered' in x],[25,105])
def auditpics():
 logs={}
 for l in (root/'Files/20261221.log').open(encoding='utf-16'):
  if '_SCREENSHOT_SAVED|' in l:
   d=dict(i.split('=',1) for i in l.strip().split('|') if '=' in i)
   logs[d['File'].split('\\')[-1]]=d
 for p in pics:
  q=logs.get(p[14],{})
  yield [p[0],p[1],p[14] in logs,q.get('Setup')==p[1],q.get('Side')==p[3],q.get('Step')==p[5],q.get('PnL'),p[7],p[12]==p[13],p[14]]
sheet('تطبیق لاگ عکس',['ردیف','ستاپ','نام در لاگ','شماره','جهت','پله','سود لاگ','سود RX','زمان سیگنال','فایل'],list(auditpics()))
print(C(tuple(x[2:6]+[x[8]]) for x in auditpics()),flush=True)
sheet('سیگنال‌ها',['ستاپ','جهت','زمان تصمیم','اجرا','دلیل','تطابق','پیوت اول','پیوت دوم','پیوت سوم','شناسه پترن'],[[x[k] for k in ['SetupID','Side','SignalTimestamp','WasExecuted','RejectionReason','MatchType','P1Time','P2Time','P3Time','TradingPatternID']] for x in s])

gs=collections.defaultdict(dict)
for x in rows('*GannSignal.csv',';'):
 if x['SetupID'] in ri:gs[x['SetupID']][x['Timeframe']]=x
tf=['M1','M5','M15','M30','H1','H4']
print(C(tuple(z.keys()) for z in gs.values()))
def fan(i,t):
 x=gs[i].get(t)
 if not x or x['Valid']!='1':return 'نامعتبر'
 return 'همسو' if (x['Side']=='BUY')==(x['PrimaryFanBullish']=='1') else 'خلاف'
def score(x):return -1 if any(fan(x['SetupID'],t)=='نامعتبر' for t in tf) else sum(fan(x['SetupID'],t)=='همسو' for t in tf)
print(group(score))
sheet('گن در هر ورود',['ستاپ','جهت','ورود','پله','خالص','خروج','همسو']+tf+['فاصله ATR '+t for t in tf],[[int(i),si[i]['Side'],x['Step1FillTime'],x['MaxStep'],money(x)/100 if x['IsCensored']=='0' else None,x['FinalEvent'],score(x)]+[fan(i,t) for t in tf]+[gs[i].get(t,{}).get('SignedDistance1x1ATR') for t in tf] for i,x in ri.items()])
sheet('تعداد فن همسو',hdr,group(score))
sheet('عملکرد گن',hdr,[a for t in tf for a in group(lambda x:t+' '+fan(x['SetupID'],t))])
ws=wb['راهنما']
for x,y in [('گن','همسو یعنی جهت PrimaryFanBullish و معامله یکسان است. عدد منفی یک یعنی حداقل یک تایم‌فریم نامعتبر بوده است. گروه‌بندی توصیفی است و سیگنال معاملاتی نیست.'),('عکس ۴۴، ستاپ ۵۷۱۵','گزارش عکس پله ۳ و حداکثر پله ۴ است. درخواست خروج، ثبت پله ۴ و پایان خروج در یک ثانیه ثبت شده‌اند.'),('ریسک','۱۰۰ خروج TP زیان‌ده‌اند. ۷۴ رد سفارش به علت کمبود وجه ثبت شده است. ۹۵ استاپ اکسپرت از توقف اجباری نهایی جدا هستند.'),('تطبیق حساب','جمع سود و زیان برچسب‌های بسته‌شده منفی ۹۷۴۳٫۵۱ دلار است. ۲۴۲٫۵۷ دلار اختلاف تا مانده MT5 به صورت مستقل در RX تسویه نشده است.')]:
 ws.append([x,y]);ws.row_dimensions[ws.max_row].height=50
 for i in [1,2]:ws.cell(ws.max_row,i)._style=ws.cell(3,i)._style
ws.auto_filter.ref=ws.dimensions
sheet('گن تصاویر',['ردیف','ستاپ','جهت','نوع','تایم‌فریم','اعتبار','فن صعودی','قیمت بالای ۱×۱','فاصله ATR','ناحیه','قیمت سیگنال','خط ۱×۱','زمان لنگر اول','زمان لنگر دوم'],[[p[0],p[1],p[3],p[2],t]+[gs[p[1]][t][k] for k in ['Valid','PrimaryFanBullish','Above1x1','SignedDistance1x1ATR','Zone','SignalClose','Main1x1','Anchor1Time','Anchor2Time']] for p in pics for t in tf])
sheet('پایان اضطراری',['زمان','رخداد تستر'],[[x.split('\t')[-1][:19],x.split('\t')[-1][22:].strip()] for x in (root/'Files/20261221.log').open(encoding='utf-16') if '2025.10.27 11:36:00' in x and any(k in x for k in ['stop out triggered','deal #','stop-out','EOT_CENSOR'])],[26,118])

wb.save('FAM_Audit_rebuilt.xlsx')
