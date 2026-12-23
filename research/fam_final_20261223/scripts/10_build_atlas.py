"""10: build FAM_Stop_Atlas: one page per stop = screenshot (signal + MTF panels) + visual code + 5 matched winners table
+ the stop's own key features vs matched-winner medians. Output out/atlas/pages/*.jpg, out/atlas/FAM_Stop_Atlas.pdf"""
import pandas as pd, numpy as np, glob, re
from PIL import Image, ImageDraw, ImageFont
F=ImageFont.truetype('fonts/Vazirmatn-Regular.ttf',22); FB=ImageFont.truetype('fonts/Vazirmatn-Bold.ttf',28); FS=ImageFont.truetype('fonts/Vazirmatn-Regular.ttf',19)
M=pd.read_parquet('out/master_aug.parquet').set_index('SetupID')
A=pd.read_csv('out/atlas_matches.csv'); V=pd.read_csv('out/visual_coding.csv').set_index('SetupID'); PS=pd.read_csv('out/poststop_virtual.csv').set_index('SetupID')
SIM=pd.read_csv('out/mgmt_simulations.csv').set_index('SetupID')
shots={int(re.search(r'_S(\d+)_',f).group(1)):f for f in glob.glob('raw/Files/StopScreenshots/*/*.png')}
KF=[('D $','D','{:.2f}'),('D/price bps','D_over_price','{:.1f}'),('M1 EMA200 dist dir','M1_EMA200DistATR_dir','{:.1f}'),('H1 EMA200 dist dir','H1_EMA200DistATR_dir','{:.1f}'),
    ('M15 RSI dir','M15_RSI_dir','{:.1f}'),('H1 DI aligned','H1_DI_Aligned','{:.1f}'),('M30 DI aligned','M30_DI_Aligned','{:.1f}'),('H1 ADX','H1_ADX','{:.1f}'),
    ('RSI div strength','RSIDivStrength','{:.3f}'),('DivSpan bars','DivSpan','{:.0f}'),('Gap23/Gap12','DivGapRatio','{:.2f}'),('Gann H1 dist dir','GANN_H1_SignedDistDir','{:.2f}')]
pages=[]
for k,(sid,g) in enumerate(A.groupby('StopSetupID',sort=False)):
    s=M.loc[sid]; im=Image.open(shots[sid]).convert('RGB').crop((0,0,1600,1250)).resize((1400,1094))
    P=Image.new('RGB',(1500,2120),'white'); d=ImageDraw.Draw(P)
    d.text((40,25),f"FAM Stop Atlas  |  Setup #{sid}  {s.Direction}  signal {s.SignalTime}  |  MaxStep {int(s.MaxStep)}  PnL {s.FinalProfit:.2f}$",font=FB,fill='black')
    v=V.loc[sid]; ps=PS.loc[sid]
    d.text((40,68),f"Visual code: {v.codes}  —  {v.note}",font=F,fill='#8b0000')
    d.text((40,100),f"Post-stop virtual path: {ps.R36B_Status}; worst floating {ps.R36B_MinGross:,.0f}$ ; virtual MAE {SIM.loc[sid,'vMAE_D']:.1f}·D ; 75D={75*s.D:.0f}$",font=F,fill='black')
    P.paste(im,(50,140))
    y=1250; d.text((40,y),"5 nearest successful setups (same side, MaxStep≤3, TP) matched on D/price, D/ATR, M1&H1 EMA200 distance, ATR regime, H1 ADX, hour, year",font=FS,fill='black'); y+=34
    hdr=['rank','setup','time','maxstep','profit$','dist']; xs=[50,140,280,620,760,900]
    for x,h in zip(xs,hdr): d.text((x,y),h,font=F,fill='#333')
    y+=30
    for _,r in g.iterrows():
        for x,val in zip(xs,[r['rank'],int(r.WinSetupID),r.WinTime,int(r.WinMaxStep),f"{r.WinProfit:.2f}",f"{r.distance:.2f}"]): d.text((x,y),str(val),font=FS,fill='black')
        y+=28
    y+=14; d.text((40,y),"Feature at entry — stop vs median of its 5 matched winners",font=FS,fill='black'); y+=32
    W=M.loc[g.WinSetupID]
    col=0
    for i,(lab,f,fmt) in enumerate(KF):
        xx=50+(i%2)*720; yy=y+(i//2)*30
        sv=s[f]; wv=W[f].median()
        d.text((xx,yy),f"{lab}: stop {fmt.format(sv)}  |  winners {fmt.format(wv)}",font=FS,fill='black')
    y+=6*30+20
    d.text((40,y),"Labels: A counter-impulse/breakout, B entrenched counter-trend, C flat/shallow RSI divergence,",font=FS,fill='#555'); d.text((40,y+28),"D news/spike bar, E no clear visual flaw, F stopped before S5 because 75·D > $300",font=FS,fill='#555')
    fn=f'out/atlas/pages/{k+1:03d}_S{sid}.jpg'; P.save(fn,quality=72,optimize=True); pages.append(P)
pages[0].save('out/atlas/FAM_Stop_Atlas.pdf',save_all=True,append_images=pages[1:],resolution=150,quality=70)
print(len(pages))
