"""Stage 27 §7: Multi-timeframe feature inventory — exact recorded columns vs
features requiring new data, plus actual Gann implementation audit."""
import os,sys,re
sys.path.insert(0,os.path.dirname(__file__))
import pandas as pd, numpy as np
from fam_common import *

def main():
    concat=concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip'))
    sz=SplitZip(concat)
    feat,_=sz.read_df('_Features.csv')
    gate,_=sz.read_df('Phase5_SignalGate_')
    gann,_=sz.read_df('GannSignal.csv',sep=';')
    cand,_=sz.read_df('DivergenceCandidates.csv',sep=';',usecols=['PatternType','PivotScale','LineClearPass','LegacyFiltersPass','LegacyZonePass','QualityScore','GannSignal.csv'] if False else None)
    sz.close()
    fcols=list(feat.columns)
    gcols=list(gate.columns)
    tfs=['M1','M5','M15','M30','H1','H4']

    req=[]
    def add(cat,name,status,source='',note='',tf='ALL'):
        req.append(dict(Category=cat,Feature=name,Timeframe=tf,Status=status,SourceColumn=source,Note=note))
    # RSI family
    for tf in tfs:
        p=tf+'_'
        add('RSI','RSI Level', 'RECORDED_PRE_ENTRY',p+'RSI','Latest completed bar (shift=1)',tf)
        add('RSI','RSI Slope','RECORDED_PRE_ENTRY',p+'RSISlope5','5-bar slope of RSI',tf)
        add('RSI','RSI Acceleration','DERIVABLE_FROM_RECORDED','TF.'+p+'RSI1','2nd difference across consecutive observer snapshots; not stored as a column',tf)
        add('RSI','RSI Recovery','DERIVABLE_FROM_RECORDED','TF.'+p+'RSI1','Rebound from local RSI trough in SNAP/TF series',tf)
        add('RSI','RSI Failure Swing','NOT_RECORDED_NEEDS_NEW_DATA','','Requires explicit swing-high/low state machine on RSI series',tf)
        add('RSI','RSI Divergence Persistence','NOT_RECORDED_NEEDS_NEW_DATA','','Requires post-entry pivot tracking and confirmation times',tf)
    add('RSI','RSI Multi-Timeframe Alignment','DERIVABLE_FROM_RECORDED','M1..H4_RSI','Count of TFs with RSI above 50 (direction-adjusted); not a stored column','M1..H4')
    add('RSI','RSIGatePassed (entry gate)','RECORDED_PRE_ENTRY','RSIGatePassed','Binary gate as configured for this run','ALL')
    # ADX / DI
    for tf in tfs:
        p=tf+'_'
        for n,c in [('ADX Level','ADX'),('ADX Slope','ADXSlope5'),('DI Spread','DIGap'),('DI Cross','DIStatus'),
                    ('DI Persistence','DI_WithCount / DI_AgainstCount'),('Directional Trend Strength','TrendRegime'),
                    ('Counter-Trend Acceleration','NOT_STORED')]:
            if c=='NOT_STORED':
                add('ADX/DI',n,'NOT_RECORDED_NEEDS_NEW_DATA','','Requires 2nd derivative of DI gap across bars',tf)
            else:
                add('ADX/DI',n,'RECORDED_PRE_ENTRY' if c in fcols else 'DERIVABLE_FROM_RECORDED',p+c,'',tf)
        add('ADX/DI','ADX Acceleration','DERIVABLE_FROM_RECORDED','TF.ADX1 / TF.ADX6','Slope difference over consecutive snapshots',tf)
    # EMA
    for tf in tfs:
        p=tf+'_'
        for n in ['EMA20','EMA50','EMA100','EMA200']:
            add('EMA',n,'RECORDED_PRE_ENTRY',p+n,'Latest completed bar',tf)
        for n,c in [('EMA Slope','EMA200Slope5ATR'),('EMA Compression','EMACompressionATR'),
                    ('EMA Expansion','EMAGap2050ATR / EMAGap50200ATR'),('EMA Stack Alignment','EMAOrder'),
                    ('ATR-Normalized EMA Distance','EMA200DistATR')]:
            add('EMA',n,'RECORDED_PRE_ENTRY',p+c,'Proxy as named' if n=='EMA Expansion' else '',tf)
    # Gann
    add('Gann','Gann Direction','RECORDED_PRE_ENTRY','GannDirection','1x1 fan slope direction (SMART TREND FIT), NOT classical Gann angle','ALL')
    add('Gann','Gann Alignment','RECORDED_PRE_ENTRY','GannAligned','Fan direction aligned with signal side','ALL')
    add('Gann','Gann Wave Duration','RECORDED_PRE_ENTRY','WaveBars (GannSignal.csv)','Anchor age in bars (0..1200), NOT a Gann wave count','ALL')
    add('Gann','Gann Reversal','NOT_RECORDED_NEEDS_NEW_DATA','','Requires fan-direction flip event series','ALL')
    add('Gann','Gann Persistence','NOT_RECORDED_NEEDS_NEW_DATA','','Requires consecutive-bar fan alignment history','ALL')
    add('Gann','Multi-Timeframe Gann Agreement','RECORDED_PRE_ENTRY','S7_Gann_HTF4_Aligned','M15/M30/H1/H4 fan alignment in Phase5_SignalGate','M15..H4')
    # Other indicators
    for tf in tfs:
        p=tf+'_'
        for n,c in [('ATR',p+'ATR'),('Bollinger Bands',p+'BB_Width_ATR / BB_Position'),('CCI',p+'CCI'),
                    ('MACD',p+'MACD_Hist'),('Stochastic',p+'Stoch_K / Stoch_D'),
                    ('Volatility Regime',p+'ATRRegime'),('Spread','SpreadEntry / SpreadPoints')]:
            src=c if c in fcols else (c.split(' / ')[0] if c.split(' / ')[0] in fcols else '')
            st='RECORDED_PRE_ENTRY' if src else 'NOT_RECORDED_NEEDS_NEW_DATA'
            add('Other',n,st,src,'Entry-time snapshot' if src else '',tf)
    add('Other','Market Structure','RECORDED_PRE_ENTRY','BreakOfStructureFlag / ChangeOfCharacterFlag / BarsSinceBOS / LastStructureEventType','Causal swing-based flags','ALL')
    add('Other','Spread (continuous intra-trade)','RECORDED_POST_ENTRY','SNAP.Ask - SNAP.Bid','Observer snapshots during active setups','M1')
    add('Other','Volatility (continuous intra-trade)','RECORDED_POST_ENTRY','TF.ATR1','Per-snapshot M1 ATR','M1')

    inv=pd.DataFrame(req)
    inv.to_csv(os.path.join(TAB,'stage27_mtf_feature_inventory.csv'),index=False)
    print(inv.groupby(['Category','Status']).size().to_string())

    # Gann implementation evidence table
    gsum=gann.groupby(['Timeframe','AnchorMode','Preset','DirectionMode']).agg(
        rows=('Valid','size'),valid=('Valid','sum'),
        min_wave=('WaveBars','min'),median_wave=('WaveBars','median'),max_wave=('WaveBars','max'),
        bull_fan=('PrimaryFanBullish','sum')).reset_index()
    gsum.to_csv(os.path.join(TAB,'stage27_gann_implementation.csv'),index=False)
    print('Gann presets',gsum[['AnchorMode','Preset','DirectionMode']].drop_duplicates().to_dict('records'))
    return inv

if __name__=='__main__': main()
