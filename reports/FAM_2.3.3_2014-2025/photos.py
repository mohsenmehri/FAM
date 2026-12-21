from common import *
from PIL import Image,ImageDraw,ImageStat
import io,math
pics=sorted(root.rglob('*.png'))
Path('thumb').mkdir(exist_ok=True)
allp=[]
for j,f in enumerate(pics):
 raw=f.read_bytes()
 Image.open(io.BytesIO(raw)).verify()
 im=Image.open(io.BytesIO(raw));im.load()
 w,h=im.size
 sid=re.search(r'_S(\d+)_',f.name)[1];a=ri[sid];d=si[sid]; kind=f.name.split('_')[0]
 sign='BUY' if '_BUY_' in f.name else 'SELL'
 thumb=im.convert('RGB');thumb.thumbnail((220,480));thumb.save(f'thumb/{j}.jpg',quality=88)
 dev=round(sum(ImageStat.Stat(thumb).stddev)/3,2)
 dt=re.search('SIG(\\d{8}_\\d{6})',f.name)[1].replace('_','')
 status=sign==d['Side'] and (kind=='STOP')==(a['FinalEvent']=='STOP')
 allp.append([j+1,sid,kind,sign,a['Step1FillTime'],a['MaxStep'],a['FinalEvent'],money(a)/100,w,h,dev,status,dt,re.sub('[^0-9]','',d['ConfirmationTime']),f.name,hashlib.sha256(raw).hexdigest()])
json.dump(allp,open('pics.json','w'))
print(len(pics),C(x[2] for x in allp),C(x[11] for x in allp),C(x[12]==x[13] for x in allp),len(set(x[-1] for x in allp)),C((x[8],x[9]) for x in allp))
print('missing',set(x['SetupID'] for x in r if x['FinalEvent']=='STOP')-set(x[1] for x in allp))
for start in range(0,len(pics),36):
 sheet=Image.new('RGB',(1200,math.ceil(min(36,len(pics)-start)/9)*315),'#eeeeee')
 for i,x in enumerate(allp[start:start+36]):
  a=Image.open(f'thumb/{start+i}.jpg');a.thumbnail((132,292))
  l=i%9*133;t=i//9*315
  sheet.paste(a,(l,t+18));ImageDraw.Draw(sheet).text((l+3,t+1),str(x[0])+'  S'+x[1]+' '+x[3],fill='black')
 sheet.save(f'grid{start//36}.jpg',quality=88)
