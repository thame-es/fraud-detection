import os
import pandas as pd
from pathlib import Path
os.chdir(r'd:\Riss2026-2027\IRELAND\AI FRAUD DETECTION\fraudproject')
path = Path('PS_20174392719_1491204439457_log (1).csv')
df = pd.read_csv(path)
print('exists', path.exists())
print('columns', df.columns.tolist())
print('isFraud counts', df['isFraud'].value_counts().to_dict())
print('type counts', df['type'].value_counts().to_dict())
fraud = df[df['isFraud']==1]
print('fraud types', fraud['type'].value_counts().to_dict())
print('fraud ratios', fraud['type'].value_counts(normalize=True).to_dict())
print('step range', fraud['step'].min(), fraud['step'].max())
print('zero newbalanceOrig', (fraud['newbalanceOrig']==0).sum(), 'of', len(fraud))
print('zero newbalanceDest', (fraud['newbalanceDest']==0).sum(), 'of', len(fraud))
print('orig drained', ((fraud['oldbalanceOrg']>0)&(fraud['newbalanceOrig']==0)).sum())
print('dest changed by amount', ((fraud['newbalanceDest']-fraud['oldbalanceDest'])==fraud['amount']).sum(), 'of', len(fraud))
print('orig changed by amount', ((fraud['oldbalanceOrg']-fraud['newbalanceOrig'])==fraud['amount']).sum(), 'of', len(fraud))
print('transfer/cash_out fraud sample:')
print(fraud[fraud['type'].isin(['TRANSFER','CASH_OUT'])][['step','type','amount','oldbalanceOrg','newbalanceOrig','oldbalanceDest','newbalanceDest']].head(50).to_string(index=False))
print('sample suspicious frauds with zero balances:')
print(fraud[((fraud['type'].isin(['TRANSFER','CASH_OUT'])) & ((fraud['newbalanceOrig']==0)|(fraud['newbalanceDest']==0)))][['step','type','amount','oldbalanceOrg','newbalanceOrig','oldbalanceDest','newbalanceDest']].head(50).to_string(index=False))
