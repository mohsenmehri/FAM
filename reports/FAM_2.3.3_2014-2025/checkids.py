from common import *
keys=['P1Time','P2Time','P3Time','Side','ConfirmationTime','PivotScale']
ids={x['CandidateID'] or x['NearestCandidateID'] for x in s}
a={x['CandidateID']:x for x in rows('*DivergenceCandidates*',';') if x['CandidateID'] in ids}
print(C((x['MatchType'],tuple(k for k in keys if x[k]!=a[x['CandidateID'] or x['NearestCandidateID']][k])) for x in s if (x['CandidateID'] or x['NearestCandidateID']) in a))
print('data',len(s),len(a),len(ids),C(x['Side'] for x in s))
print([(x['SetupID'],x['FinalEvent'],x['FinalProfit'],x['MaxStep']) for x in r[-5:]])
for y in ['2014','2015','2016','2017','2018','2019','2020','2021','2022','2023','2024','2025']:
 z=[x for x in r if x['Step1FillTime'][:4]==y]
 print(y,len(z),sum(money(x) for x in z)/100,sum(x['FinalEvent']=='STOP' for x in z))
print('recon',10000+sum(money(x) for x in r)/100)
