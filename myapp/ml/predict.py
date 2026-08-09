import os
import pickle
import pandas as pd
import numpy as np

def load_ml_assets():
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    model_path = os.path.join(ml_dir, 'fraud_model.pkl')
    encoder_path = os.path.join(ml_dir, 'label_encoder.pkl')
    features_path = os.path.join(ml_dir, 'feature_columns.pkl')
    
    if not os.path.exists(model_path) or not os.path.exists(encoder_path):
        raise FileNotFoundError("ML model or label encoder not found. Please run train_model.py first.")
        
    with open(model_path, 'rb') as f:
        model = pickle.load(f)
        
    with open(encoder_path, 'rb') as f:
        encoder = pickle.load(f)
        
    if os.path.exists(features_path):
        with open(features_path, 'rb') as f:
            feature_columns = pickle.load(f)
    else:
        feature_columns = [
            'step', 'type', 'amount', 'oldbalanceOrg', 'newbalanceOrig',
            'oldbalanceDest', 'newbalanceDest', 'errorBalanceOrig',
            'errorBalanceDest', 'amount_to_balance_ratio', 'orig_drained',
            'dest_zero_anomaly'
        ]
        
    return model, encoder, feature_columns

def predict_fraud(step, txn_type, amount, oldbalanceOrg, newbalanceOrig, oldbalanceDest, newbalanceDest):
    model, encoder, feature_columns = load_ml_assets()
    
    step = int(step)
    amount = float(amount)
    oldbalanceOrg = float(oldbalanceOrg)
    newbalanceOrig = float(newbalanceOrig)
    oldbalanceDest = float(oldbalanceDest)
    newbalanceDest = float(newbalanceDest)
    
    # Preprocess transaction type using label encoder
    txn_type_str = str(txn_type).upper()
    try:
        encoded_type = encoder.transform([txn_type_str])[0]
    except Exception:
        # Fallback mapping if type is un-encoded
        type_mapping = {'CASH_IN': 0, 'CASH_OUT': 1, 'DEBIT': 2, 'PAYMENT': 3, 'TRANSFER': 4}
        encoded_type = type_mapping.get(txn_type_str, 4)
        
    # Feature Engineering (matching train_model.py)
    errorBalanceOrig = newbalanceOrig - (oldbalanceOrg - amount)
    errorBalanceDest = newbalanceDest - (oldbalanceDest + amount)
    amount_to_balance_ratio = amount / (oldbalanceOrg + 1.0)
    orig_drained = 1 if (oldbalanceOrg > 0 and newbalanceOrig == 0) else 0
    dest_zero_anomaly = 1 if (oldbalanceDest == 0 and newbalanceDest == 0 and amount > 0) else 0
    
    input_dict = {
        'step': step,
        'type': encoded_type,
        'amount': amount,
        'oldbalanceOrg': oldbalanceOrg,
        'newbalanceOrig': newbalanceOrig,
        'oldbalanceDest': oldbalanceDest,
        'newbalanceDest': newbalanceDest,
        'errorBalanceOrig': errorBalanceOrig,
        'errorBalanceDest': errorBalanceDest,
        'amount_to_balance_ratio': amount_to_balance_ratio,
        'orig_drained': orig_drained,
        'dest_zero_anomaly': dest_zero_anomaly
    }
    
    input_data = pd.DataFrame([input_dict])[feature_columns]
    
    # Predict probability of fraud (class 1)
    probabilities = model.predict_proba(input_data)[0]
    fraud_prob = float(probabilities[1]) if len(probabilities) > 1 else float(probabilities[0])
    fraud_score = int(round(fraud_prob * 100))
    
    # Optimal detection decision threshold
    is_fraud = fraud_prob >= 0.40
    
    return {
        'is_fraud': is_fraud,
        'fraud_probability': round(fraud_prob, 4),
        'fraud_score': fraud_score,
        'prediction': 'Fraud' if is_fraud else 'Legitimate',
        'confidence': f"{round(max(probabilities) * 100, 2)}%"
    }

