import os
import pickle
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix

def engineer_features(df):
    """
    Computes domain-specific engineered features based on PaySim fraud patterns.
    """
    df_feat = df.copy()
    
    # 1. Sender Balance Error: difference between actual new balance and expected new balance
    df_feat['errorBalanceOrig'] = df_feat['newbalanceOrig'] - (df_feat['oldbalanceOrg'] - df_feat['amount'])
    
    # 2. Receiver Balance Error: difference between actual new balance and expected new balance
    df_feat['errorBalanceDest'] = df_feat['newbalanceDest'] - (df_feat['oldbalanceDest'] + df_feat['amount'])
    
    # 3. Ratio of transfer amount to sender starting balance (ratio ~ 1.0 means emptying balance)
    df_feat['amount_to_balance_ratio'] = df_feat['amount'] / (df_feat['oldbalanceOrg'] + 1.0)
    
    # 4. Account Drained Flag: binary indicator if sender starting balance > 0 and ending balance == 0
    df_feat['orig_drained'] = ((df_feat['oldbalanceOrg'] > 0) & (df_feat['newbalanceOrig'] == 0)).astype(int)
    
    # 5. Destination Zero Anomaly: oldbalanceDest == 0 and newbalanceDest == 0 despite transfer amount > 0
    df_feat['dest_zero_anomaly'] = ((df_feat['oldbalanceDest'] == 0) & (df_feat['newbalanceDest'] == 0) & (df_feat['amount'] > 0)).astype(int)
    
    return df_feat

def train():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    
    csv_paths = [
        os.path.join(base_dir, "PS_20174392719_1491204439457_log (1).csv"),
        os.path.join(base_dir, "PS_20174392719_1491204439457_log.csv"),
    ]
    
    csv_path = None
    for path in csv_paths:
        if os.path.exists(path):
            csv_path = path
            break
            
    if not csv_path:
        raise FileNotFoundError(f"Could not find dataset CSV in {base_dir}")
        
    print(f"Loading dataset efficiently from: {csv_path}")
    
    fraud_list = []
    non_fraud_transfer_cashout = []
    non_fraud_other = []
    chunk_size = 250000
    
    for chunk in pd.read_csv(csv_path, chunksize=chunk_size):
        frauds = chunk[chunk['isFraud'] == 1]
        if not frauds.empty:
            fraud_list.append(frauds)
            
        non_frauds = chunk[chunk['isFraud'] == 0]
        if not non_frauds.empty:
            # Sample TRANSFER & CASH_OUT non-frauds (the primary non-fraud transfer cases)
            tc_non_frauds = non_frauds[non_frauds['type'].isin(['TRANSFER', 'CASH_OUT'])]
            if not tc_non_frauds.empty:
                s_size = min(600, len(tc_non_frauds))
                non_fraud_transfer_cashout.append(tc_non_frauds.sample(n=s_size, random_state=42))
                
            # Sample other transaction types (PAYMENT, CASH_IN, DEBIT)
            other_non_frauds = non_frauds[~non_frauds['type'].isin(['TRANSFER', 'CASH_OUT'])]
            if not other_non_frauds.empty:
                s_size_other = min(300, len(other_non_frauds))
                non_fraud_other.append(other_non_frauds.sample(n=s_size_other, random_state=42))
            
    fraud_df = pd.concat(fraud_list, ignore_index=True)
    non_fraud_tc_df = pd.concat(non_fraud_transfer_cashout, ignore_index=True)
    non_fraud_other_df = pd.concat(non_fraud_other, ignore_index=True)
    
    print(f"Extracted Total Fraud Cases: {len(fraud_df)}")
    print(f"Extracted Non-Fraud TRANSFER/CASH_OUT Cases: {len(non_fraud_tc_df)}")
    print(f"Extracted Non-Fraud Other Type Cases: {len(non_fraud_other_df)}")
    
    # Combine all samples
    full_df = pd.concat([fraud_df, non_fraud_tc_df, non_fraud_other_df]).sample(frac=1, random_state=42).reset_index(drop=True)
    print(f"Combined Training Sample Size: {full_df.shape}")
    
    # Fit LabelEncoder on 'type'
    le = LabelEncoder()
    # Ensure standard categories are known
    standard_types = ['CASH_IN', 'CASH_OUT', 'DEBIT', 'PAYMENT', 'TRANSFER']
    le.fit(standard_types)
    
    # Apply feature engineering
    df_engineered = engineer_features(full_df)
    df_engineered['type'] = le.transform(df_engineered['type'].astype(str))
    
    feature_columns = [
        'step', 'type', 'amount', 'oldbalanceOrg', 'newbalanceOrig',
        'oldbalanceDest', 'newbalanceDest', 'errorBalanceOrig',
        'errorBalanceDest', 'amount_to_balance_ratio', 'orig_drained',
        'dest_zero_anomaly'
    ]
    
    X = df_engineered[feature_columns].copy()
    y = df_engineered['isFraud']
    
    # Split into Train and Test sets (80/20 stratified)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, random_state=42, stratify=y)
    
    print("Training Tuned Random Forest Classifier...")
    model = RandomForestClassifier(
        n_estimators=100,
        max_depth=12,
        min_samples_split=5,
        min_samples_leaf=2,
        class_weight='balanced',
        random_state=42,
        n_jobs=-1
    )
    model.fit(X_train, y_train)
    
    # Evaluation
    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)[:, 1]
    
    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred)
    rec = recall_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    roc_auc = roc_auc_score(y_test, y_proba)
    cm = confusion_matrix(y_test, y_pred)
    
    print("\n" + "="*50)
    print("MODEL EVALUATION RESULTS")
    print("="*50)
    print(f"Accuracy:  {acc:.4f}")
    print(f"Precision: {prec:.4f}")
    print(f"Recall:    {rec:.4f}")
    print(f"F1-Score:  {f1:.4f}")
    print(f"ROC-AUC:   {roc_auc:.4f}")
    print("\nConfusion Matrix:")
    print(cm)
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=['Legitimate', 'Fraud']))
    print("="*50 + "\n")
    
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(ml_dir, exist_ok=True)
    
    model_path = os.path.join(ml_dir, 'fraud_model.pkl')
    encoder_path = os.path.join(ml_dir, 'label_encoder.pkl')
    features_path = os.path.join(ml_dir, 'feature_columns.pkl')
    
    with open(model_path, 'wb') as f:
        pickle.dump(model, f)
        
    with open(encoder_path, 'wb') as f:
        pickle.dump(le, f)
        
    with open(features_path, 'wb') as f:
        pickle.dump(feature_columns, f)
        
    print(f"Model saved to: {model_path}")
    print(f"Label encoder saved to: {encoder_path}")
    print(f"Feature columns saved to: {features_path}")
    print("Training Completed Successfully!")

if __name__ == "__main__":
    train()

