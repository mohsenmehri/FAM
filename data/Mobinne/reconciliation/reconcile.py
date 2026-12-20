from pathlib import Path
from collections import Counter, defaultdict
from copy import copy
import ipaddress,re,unicodedata
from openpyxl import load_workbook,Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from rapidfuzz import fuzz,process

P=Path(__file__).resolve().parent.parent
O=P/'reconciliation'
def norm(x):
 s=unicodedata.normalize('NFKC',str(x or '')).lower().translate(str.maketrans('يكىكۀة','یکیکهه'))
 s=re.sub(r'[\u200c-\u200f\u202a-\u202e\ufeff]','',s)
 s=re.sub(r'^\s*[acb]-\d{3}-\d+-','',s)
 s=re.sub(r'\b(?:moasese|mellal|melal|mobinnet)\b',' ',s)
 s=re.sub(r'(?:-|\s)\d{6,}$','',s)
 s=re.sub(r'\b(?:cashless|atm|branch|hq)\b',' ',s)
 return re.sub(r'[^a-z0-9\u0600-\u06ff]+','',s)
def ipnet(x):
 m=re.search(r'(?<!\d)(\d{1,3}(?:\.\d{1,3}){3})(?:/(\d{1,2}))?',str(x or ''))
 if not m:return None
 try:
  ip=ipaddress.ip_address(m.group(1)); prefix=int(m.group(2) or 32)
  return str(ipaddress.ip_network(f'{ip}/{prefix}',strict=False))
 except ValueError:return None
def cell(x):return str(x) if x is not None else ''
areas={1:['khorasan razavi','khorasan jonubi','khorasan shomali','golestan','sistan va baluchestan'],2:['tehran'],3:['khuzestan','ardabil','azarbaijan sharghi','azarbaijan gharbi','kermanshah','ilam','kurdistan','kurdestan','hamedan','markazi','lorestan','qom','qazvin','zanjan','alborz'],4:['esfahan','chaharmahal va bakhtiari','yazd','kerman','hormozgan','fars','bushehr','kohgiluyeh va buyer ahmad','kohgeluyeh va boyer-ahmad','semnan','mazandaran','gilan']}
provfa={'khorasan razavi':'خراسان رضوی','khorasan jonubi':'خراسان جنوبی','khorasan shomali':'خراسان شمالی','golestan':'گلستان','sistan va baluchestan':'سیستان و بلوچستان','tehran':'تهران','khuzestan':'خوزستان','ardabil':'اردبیل','azarbaijan sharghi':'آذربایجان شرقی','azarbaijan gharbi':'آذربایجان غربی','kermanshah':'کرمانشاه','ilam':'ایلام','kurdistan':'کردستان','hamedan':'همدان','markazi':'مرکزی','lorestan':'لرستان','qom':'قم','qazvin':'قزوین','zanjan':'زنجان','alborz':'البرز','esfahan':'اصفهان','chaharmahal va bakhtiari':'چهارمحال و بختیاری','yazd':'یزد','kerman':'کرمان','hormozgan':'هرمزگان','fars':'فارس','bushehr':'بوشهر','kohgiluyeh va buyer ahmad':'کهگیلویه و بویراحمد','semnan':'سمنان','mazandaran':'مازندران','gilan':'گیلان'}
source=load_workbook(P/'excel-file.xlsx',data_only=True).active
src=[]
for n,r in enumerate(list(source.values)[1:],2):
 province=cell(r[6]).split(' - ')[0].strip().lower(); area=next((a for a,v in areas.items() if province in v),None)
 src.append(dict(row=n,name=r[0],code=r[1],location=r[6],province=province,area=area,bw=r[7],ip=r[10],kind=r[16],persian=r[17],net=ipnet(r[10])))
# Build indices; never resolve collisions by guesswork.
netidx=defaultdict(list); nameidx=defaultdict(set); names={}
for i,s in enumerate(src):
 if s['net']:netidx[s['net']].append(i)
 for v in (s['name'],s['code'],s['persian']):
  k=norm(v)
  if len(k)>=5:nameidx[k].add(i);names[k]=k
keys=list(names)
def match(vals,ip=None):
 ns={norm(v) for v in vals if len(norm(v))>=5}; exact=set()
 for n in ns:exact.update(nameidx.get(n,()))
 net=ipnet(ip); ips=netidx.get(net,[]) if net else []
 # Name and IP conflicts are kept for manual investigation.
 if len(ips)==1:
  j=ips[0]
  if exact and j not in exact:return None,'تعارض نام و IP',[]
  return j,'شبکه IP یکتا',[]
 if len(exact)==1:return next(iter(exact)),'نام نرمال‌شده یکتا',[]
 candidates={}
 for n in ns:
  for k,score,_ in process.extract(n,keys,scorer=fuzz.ratio,score_cutoff=78,limit=5):
   for j in nameidx[k]:candidates[j]=max(score,candidates.get(j,0))
 for j in exact:candidates[j]=100
 for j in ips:candidates[j]=max(90,candidates.get(j,0))
 return None,'نیازمند بررسی' if candidates else 'بدون تطبیق',sorted(candidates.items(),key=lambda x:-x[1])[:5]
def desc(c):return ' | '.join(f"ردیف {src[j]['row']}، {src[j]['name']}، {src[j]['ip'] or 'بدون IP'}، امتیاز {score:.0f}" for j,score in c)
rep=Workbook();rep.remove(rep.active)
def sheet(name,headers):
 s=rep.create_sheet(name);s.append(headers);s.freeze_panes='A2';s.sheet_view.rightToLeft=True;return s
summary=sheet('راهنما',['موضوع','شرح'])
for r in [
('مبنای مقایسه','excel-file.xlsx؛ ۱۱۴۳ ردیف همگی فعال. تاریخ به‌روزبودن فایل از طرف کاربر اعلام شده است.'),
('روش','تطبیق خودکار فقط نام نرمال‌شده یکتا یا شبکه IP یکتا؛ موارد مشابه، تکراری و متعارض نیازمند بررسی انسانی هستند. شباهت صرف مدرک هویت نیست.'),
('محدودیت IP','ستون افزوده‌شده NOC برابر WAN IP مبین‌نت است؛ ممکن است آدرس شبکه باشد نه IP میزبان قابل مانیتور. هیچ IP از نام میزبان ساخته نشده است.'),
('حذف','هیچ ردیفی خودکار حذف نشده است؛ عدم تطبیق به تنهایی به معنای جمع‌آوری نیست. پیشنهادهای حذف باید با شواهد بررسی شوند.'),
('Office','Office جداگانه حفظ شده و نوع آن به دسته دیگر تبدیل نشده است.'),
('فرمت','ساختار فایل‌های اصلی و شیت‌های آنها حفظ شده؛ برای NOC ستون WAN IP اضافه شده است. این خروجی مقدماتی است و موارد بدون تطبیق، تا تأیید انسانی اضافه یا حذف نشده‌اند.'),
('بخش جمع‌آوری','سوابق حذف یا تغییر داده نشده‌اند؛ تطبیق با مبین‌نت در گزارش جداگانه درج شده است. تطبیق IP به‌تنهایی ممکن است ناشی از تخصیص مجدد باشد.'),
('نواقص داده','نام‌های فارسی و لاتین لزوماً قابل تطبیق ماشینی نیستند؛ فهرست کاندیداها جامع نیست. نقاط نیازمند بررسی را اضافه یا حذف قطعی فرض نکنید.'),
('محدوده','بخش اینترنت و دورکاری هم بررسی شده‌اند؛ فهرست مبین‌نت ممکن است شامل همه سرویس‌های مستقل در فایل ملل نباشد.'),
('مناطق','یاسوج در استان کهگیلویه و بویراحمد و منطقه ۴ در نظر گرفته شد؛ استان از موقعیت مبین‌نت اخذ شده و شهر کنترل نشده است.'),
('کتابخانه','openpyxl ممکن است بعضی ویژگی‌های تخصصی Excel را حفظ نکند؛ خروجی پیش از استفاده عملیاتی در Excel کنترل شود.')]:summary.append(r)
changes=sheet('گزارش ملل',['اقدام','شیت','ردیف اصلی','روش','ردیف مبین‌نت','نام فعلی','نام مبین‌نت','IP فعلی','WAN مبین‌نت','جزئیات یا گزینه‌ها'])
arch=sheet('جمع آوری',['ردیف اصلی','نام','IP','نتیجه','ردیف مبین‌نت','نام مبین‌نت','IP مبین‌نت','گزینه‌ها'])
nsheet=sheet('گزارش NOC',['اقدام','منطقه قدیم','ردیف اصلی','Host','روش','ردیف مبین‌نت','نام مبین‌نت','WAN مبین‌نت','منطقه مبین‌نت','گزینه‌ها یا توضیح'])
coverage=sheet('پوشش مبین نت',['ردیف مبین‌نت','نام نقطه','کد','نام فارسی','نوع','استان و شهر','منطقه','WAN IP','وضعیت ملل','وضعیت NOC'])
mel=load_workbook(P/'mobinnet-melal.xlsx');m=mel.worksheets[1]
usedmel=defaultdict(list); pendingmel=set()
for row in list(range(3,18))+list(range(20,923))+list(range(925,978))+list(range(980,990)):
 if not isinstance(m.cell(row,1).value,(int,float)):continue
 vals=[m.cell(row,5).value,m.cell(row,13).value];oldip=m.cell(row,9).value
 j,why,cand=match(vals,oldip)
 if j is None:
  pendingmel.update(x for x,_ in cand)
  changes.append(['بررسی؛ حذف خودکار نشده',m.title,row,why,None,cell(vals[0]),None,cell(oldip),None,desc(cand)])
  continue
 s=src[j];usedmel[j].append(row); details=[]
 # Only modify the common ATM/Cashless table. Other sections have different semantics and remain untouched.
 if 20<=row<923:
  updates={7:s['bw'],12:s['kind'],13:s['persian']}
  # Preserve point-specific WAN host when it is in the same network.
  if not oldip and s['ip']:updates[9]=s['ip']
  for col,val in updates.items():
   old=m.cell(row,col).value
   if val is not None and cell(old).strip()!=cell(val).strip():
    details.append(f'{m.cell(19,col).value}: {cell(old)} ← {cell(val)}');m.cell(row,col).value=val
  if oldip and s['ip'] and ipnet(oldip)!=s['net']:details.append('تعارض IP؛ تغییر داده نشد')
 else:details.append('بخش خاص؛ مقایسه دستی ستون‌ها لازم است')
 changes.append(['ویرایش شد' if details and 20<=row<923 and not all('تعارض' in x for x in details) else 'بررسی / بدون تغییر',m.title,row,why,s['row'],cell(vals[0]),cell(s['name']),cell(oldip),cell(s['ip']),'؛ '.join(details)])
# Historical sheet has three layouts.
a=mel.worksheets[0]
for row in range(4,a.max_row+1):
 if not isinstance(a.cell(row,1).value,(int,float)):continue
 if row<=314: vals=[a.cell(row,2).value,a.cell(row,8).value];ip=a.cell(row,6).value
 elif row==317:vals=[a.cell(row,5).value];ip=a.cell(row,9).value
 elif row in (318,319):vals=[a.cell(row,2).value,a.cell(row,5).value];ip=None
 elif row<=322:vals=[a.cell(row,3).value,a.cell(row,11).value];ip=a.cell(row,7).value
 elif row==362:vals=[a.cell(row,3).value];ip=a.cell(row,7).value
 else:vals=[a.cell(row,5).value,a.cell(row,13).value];ip=a.cell(row,9).value
 j,why,cand=match(vals,ip); s=src[j] if j is not None else None
 arch.append([row,cell(vals[0]),cell(ip),why,s['row'] if s else None,cell(s['name']) if s else '',cell(s['ip']) if s else '',desc(cand)])
# An unmatched record may still be the same site written differently. Do not append it as a fact.
for j,s in enumerate(src):
 if j in usedmel or j in pendingmel:continue
 changes.append(['پیشنهاد افزودن؛ نیازمند بررسی',m.title,None,'بدون تطبیق ماشینی',s['row'],'',cell(s['name']),'',cell(s['ip']),'به علت احتمال اختلاف نام هنوز اضافه نشده است'])
mel.save(O/'mobinnet-melal-reviewed.xlsx')
# NOC area sheets map Sheet1..4, all original host values retained and new IP column only.
noc=load_workbook(P/'mobinnet-noc.xlsx');usednoc=defaultdict(list);pendingnoc=set()
hostcounts=Counter(norm(sh.cell(r,1).value) for sh in noc.worksheets for r in range(1,sh.max_row+1) if sh.cell(r,1).value and str(sh.cell(r,1).value).strip().lower()!='host')
for area,sh in enumerate(noc.worksheets,1):
 inserted = str(sh.cell(1,1).value or '').strip().lower() != 'host'
 if inserted: sh.insert_rows(1); sh.cell(1,1).value='Host'
 sh.cell(1,2).value='WAN IP (Mobinnet)'
 for row in range(1,sh.max_row+1):
  host=sh.cell(row,1).value
  if not host or str(host).strip().lower()=='host':continue
  j,why,cand=match([host])
  if hostcounts[norm(host)]>1 and j is not None:
   pendingnoc.add(j); nsheet.append(['بررسی نام تکراری؛ IP درج نشد',area,row-(1 if inserted else 0),host,'نام تکراری در NOC',src[j]['row'],cell(src[j]['name']),cell(src[j]['ip']),src[j]['area'],'ممکن است نقاط متفاوت یا ردیف تکراری باشند']); continue
  if j is None:
   pendingnoc.update(x for x,_ in cand)
   nsheet.append(['بررسی؛ حذف خودکار نشده',area,row-(1 if inserted else 0),host,why,None,None,None,None,desc(cand)])
   continue
  s=src[j];usednoc[j].append((area,row));sh.cell(row,2).value=s['ip']
  note='منطقه مغایر؛ جابه‌جایی خودکار نشد' if s['area'] and area!=s['area'] else ('IP در منبع خالی است' if not s['ip'] else '')
  nsheet.append(['IP درج شد' if s['ip'] else 'بررسی',area,row-(1 if inserted else 0),host,why,s['row'],cell(s['name']),cell(s['ip']),s['area'],note])
for j,s in enumerate(src):
 if j in usednoc or j in pendingnoc:continue
 nsheet.append(['پیشنهاد افزودن؛ نیازمند بررسی',s['area'],None,cell(s['name']),'بدون تطبیق ماشینی',s['row'],cell(s['name']),cell(s['ip']),s['area'],'به علت احتمال اختلاف نام هنوز اضافه نشده است'])
noc.save(O/'mobinnet-noc-reviewed.xlsx')
for j,s in enumerate(src):
 coverage.append([s['row'],cell(s['name']),cell(s['code']),cell(s['persian']),cell(s['kind']),cell(s['location']),s['area'],cell(s['ip']),str(usedmel[j]) if j in usedmel else ('نیازمند بررسی' if j in pendingmel else 'پیشنهاد افزودن؛ نیازمند بررسی'),str(usednoc[j]) if j in usednoc else ('نیازمند بررسی' if j in pendingnoc else 'پیشنهاد افزودن؛ نیازمند بررسی')])
for sh in rep:
 sh.auto_filter.ref=sh.dimensions;sh.row_dimensions[1].height=32
 for c in sh[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='285078');c.alignment=Alignment(wrap_text=True)
 for col in sh.columns:
  letter=col[0].column_letter;sh.column_dimensions[letter].width=min(55,max(15,max(len(str(c.value or '')) for c in list(col)[:200])+2))
rep.save(O/'reconciliation-report.xlsx')
print('counts source',len(src),'unknown areas',Counter(s['province'] for s in src if not s['area']))
print('mel actions',Counter(r[0] for r in list(changes.values)[1:]))
print('noc actions',Counter(r[0] for r in list(nsheet.values)[1:]))
print('archive',arch.max_row-1)
