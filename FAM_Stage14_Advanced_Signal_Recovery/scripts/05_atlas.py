import sys,io,pathlib as P
import pandas as pd
from PIL import Image,ImageDraw,ImageFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
W,O=map(P.Path,sys.argv[1:3]);R=O/'results'
f=pd.read_csv(R/'15_stop_forensics.csv');p=pd.read_csv(R/'13_stop_matched_wins.csv');im=pd.read_csv(R/'07_stop_image_index.csv');t=pd.read_csv(R/'17_stop_6tf_comparison.csv')
A='/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf'; B='/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf';L='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
c=canvas.Canvas(str(O/'FAM_Stage14_1_Stop_Atlas_FA.pdf'),pagesize=(842,1191),pageCompression=1);c.setTitle('FAM Stage 14.1 — 37 unique stops')
def font(sz,fa=False,b=False):return ImageFont.truetype(B if fa and b else A if fa else L,sz)
def panel(w,h):return Image.new('RGB',(w,h),'#f4f7fa')
def rtl(d,x,y,s,sz=28,b=False,color='#142b40'):d.text((x,y),s,font=font(sz,True,b),fill=color,anchor='ra',direction='rtl')
def ltr(d,x,y,s,sz=22,color='#142b40'):d.text((x,y),str(s),font=font(sz),fill=color)
def fmt(x):return 'NA' if pd.isna(x) else f'{x:.3g}'
def addimg(x,x0,y0,w,h,quality=92):
 buf=io.BytesIO();x.save(buf,format='JPEG',quality=quality,subsampling=0);buf.seek(0);c.drawImage(ImageReader(buf),x0,y0,w,h)
cover=panel(1580,2180);d=ImageDraw.Draw(cover)
rtl(d,1480,100,'اطلس فارنزیک استاپ‌های یکتا',69,True);ltr(d,100,240,'FAM  /  Stage 14.1',48)
rtl(d,1480,355,'۱۵ بک‌تست واقعی | ۳۷ استاپ یکتا | ۳۷۰ همتاسازی',44,True)
for j,s in enumerate(['هر صفحه: تصویر اصلی متاتریدر و مقایسه با ده معامله سودده ثبت‌شده.',
'همتاسازی بر اساس جهت، سشن، نزدیکی زمانی، نوسان و هندسه پیوت.',
'جدول سمت راست از داده‌های عددی سیگنال ساخته شده است.',
'تصاویر معاملات موفق موجود نیست؛ هیچ تصویری تولید نشده است.',
'استاپ ۳۰۰ دلاری پژوهشی است؛ مسیر R36 مجازی و مشروط است.',
'این گزارش شواهد توصیفی است؛ اثبات علیت یا آزمون آینده نیست.']):
 rtl(d,1480,500+j*93,s,33)
rtl(d,1480,1110,'فهرست شناسه‌ها و شماره صفحه',42,True)
for j,r in enumerate(f.itertuples()):
 col=j//13;row=j%13;ltr(d,100+480*col,1230+60*row,f'{j+2:02}  /  Signal {r.SignalID}',29)
addimg(cover,26,26,790,1090);c.showPage()
features=[('ATR M1','ATR_M1'),('D (bps)','S4_PreEntry_D_bps'),('RSI slope M5','RSI_M5_Slope5'),('DI against','DI_AgainstCount'),('EMA opposition /24','S7_EMAs_Ag24'),('HTF EMA200 /4','S7_HTF_PriceAgEMA200'),('Gann aligned /4','S7_Gann_HTF4_Aligned'),('M15 ADX against','S4_M15_ADX_AgainstOnly'),('M30 ADX slope','S4_M30_ADXSlope5'),('M5 EMA200 / ATR','S11_M5_AgEMA200_ATR'),('Pivot span (min)','pivot_span'),('Pivot gap ratio','pivot_gap_ratio'),('Pivot price / ATR','pivot_price_ATR'),('Pivot RSI dir','pivot_rsi_dir')]
for i,r in f.iterrows():
 sid=int(r.SignalID);z=im[(im.Build==r.Build)&(im.SignalID==sid)].iloc[0];pic=Image.open(W/r.Build/z.Image).convert('RGB');assert pic.size==(1600,3690)
 c.setFillColorRGB(.06,.14,.22);c.rect(0,1142,842,49,fill=1,stroke=0);c.setFillColorRGB(1,1,1);c.setFont('Helvetica-Bold',17);c.drawString(22,1160,f'FAM  /  STOP {sid}   |   {r.Direction}   |   {r.SignalTime}');c.setFont('Helvetica',10);c.drawRightString(820,1161,f'{i+2:02} / 38')
 # original image at native resolution embedded (no labels invented)
 c.drawImage(ImageReader(pic),18,38,470,1083.94)
 pan=panel(650,2168);d=ImageDraw.Draw(pan);rtl(d,624,20,'پرونده استاپ و همتاهای موفق',34,True);ltr(d,20,100,r.Build,21);ltr(d,20,137,f'Setup {int(r.SetupID)} | MaxStep {int(r.MaxStep)} | PnL ${r.FinalProfit:.2f}',22)
 ltr(d,20,174,f'R36 proxy worst: ${r.R36Worst:,.2f}',22);rtl(d,624,217,'ویژگی سیگنال: استاپ در برابر میانه ۱۰ برد',26,True)
 ltr(d,20,280,'Feature',24);ltr(d,410,280,'STOP',24);ltr(d,530,280,'Peers',24)
 for j,(name,key) in enumerate(features):
  y=324+j*50
  if j%2==0:d.rectangle((12,y-4,638,y+42),fill='#e2eaf1')
  ltr(d,20,y,name,22);ltr(d,410,y,fmt(r['Stop_'+key]),22);ltr(d,530,y,fmt(r['PeerMedian_'+key]),22)
 rtl(d,624,1040,'شش تایم‌فریم: استاپ / میانه همتاها',29,True)
 ltr(d,20,1105,'TF      ADX             DI dir           EMA200/ATR',21)
 for j,rr in enumerate(t[t.SignalID.eq(sid)].itertuples()):
  y=1147+j*49;ltr(d,20,y,rr.TF,22);ltr(d,115,y,f'{fmt(rr.ADX)}/{fmt(rr.PeerMedian_ADX)}',21);ltr(d,290,y,f'{fmt(rr.DI_dir)}/{fmt(rr.PeerMedian_DI_dir)}',21);ltr(d,466,y,f'{fmt(rr.EMA200_dist_dir_ATR)}/{fmt(rr.PeerMedian_EMA200_dist_dir_ATR)}',20)
 rtl(d,624,1470,'پرچم‌های توصیفی (غیرانحصاری)',29,True)
 ltr(d,20,1530,f'FullStack={int(r.StrictFullStack)}  Broad={int(r.BroadOpposition)}',23)
 ltr(d,20,1572,f'ToxicCore={int(r.ToxicCore)}  Freed={int(r.Freed)}',23)
 ltr(d,20,1614,f'CON={r.InCON}  BAL={r.InBAL}  REC={r.InREC}',23)
 rtl(d,624,1660,'شناسه ده همتای موفق مشاهده‌شده',29,True)
 ids=p[p.StopSignalID.eq(sid)].sort_values('Rank').WinSignalID.tolist()
 for j in range(2):ltr(d,20,1720+j*43,'    '.join(str(v) for v in ids[j*5:j*5+5]),25)
 rtl(d,624,1830,'توضیح: اختلاف‌ها صرفاً توصیفی‌اند.',28)
 rtl(d,624,1890,'تصویر سمت چپ از بک‌تست واقعی است.',25)
 rtl(d,624,1950,'همتاها از داده‌های عددی انتخاب شده‌اند.',25)
 rtl(d,624,2010,'مسیر مجازی R36 معادل زیان واقعی نیست.',25)
 ltr(d,20,2090,'Source: 07_stop_image_index.csv',19)
 addimg(pan,501,38,325,1084);c.showPage()
c.save()
