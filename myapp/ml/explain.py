import os
import pickle
import pandas as pd
import numpy as np
import shap

def generate_shap_explanation(step, txn_type, amount, oldbalanceOrg, newbalanceOrig, oldbalanceDest, newbalanceDest, is_fraud=False):
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    model_path = os.path.join(ml_dir, 'fraud_model.pkl')
    encoder_path = os.path.join(ml_dir, 'label_encoder.pkl')
    features_path = os.path.join(ml_dir, 'feature_columns.pkl')
    
    step = int(step)
    amount = float(amount)
    oldbalanceOrg = float(oldbalanceOrg)
    newbalanceOrig = float(newbalanceOrig)
    oldbalanceDest = float(oldbalanceDest)
    newbalanceDest = float(newbalanceDest)
    txn_type_str = str(txn_type).upper()
    
    # Pre-calculated domain rules fallback reasons
    reasons = []
    if is_fraud:
        if orig_drained := (oldbalanceOrg > 0 and newbalanceOrig == 0):
            reasons.append("Sender account balance was completely drained to 0 in a single transaction.")
        if amount_to_ratio := (amount / (oldbalanceOrg + 1.0)) >= 0.90:
            reasons.append("Transaction amount constitutes over 90% of total starting account balance.")
        if (oldbalanceDest == 0 and newbalanceDest == 0 and amount > 0):
            reasons.append("Destination account balance remained 0 despite receiving funds (PaySim destination anomaly).")
        if txn_type_str in ['TRANSFER', 'CASH_OUT']:
            reasons.append(f"High-risk transaction type '{txn_type_str}' matching historical fraud patterns.")
        if not reasons:
            reasons.append("Statistical anomaly detected by Random Forest model trained on PaySim fraud indicators.")
    else:
        if oldbalanceOrg > 0 and newbalanceOrig > 0:
            reasons.append("Sender account maintains a healthy post-transaction balance.")
        if abs(newbalanceDest - (oldbalanceDest + amount)) < 1.0:
            reasons.append("Destination account balance updated accurately according to standard transfer rules.")
        if txn_type_str not in ['TRANSFER', 'CASH_OUT']:
            reasons.append(f"Transaction type '{txn_type_str}' has 0% historical fraud rate in benchmark dataset.")
        if not reasons:
            reasons.append("Transaction characteristics align with standard legitimate banking operations.")

    if not os.path.exists(model_path) or not os.path.exists(encoder_path):
        return {
            'top_features': [],
            'explanation_text': " | ".join(reasons),
            'reasons': reasons
        }
        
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
        
    try:
        encoded_type = encoder.transform([txn_type_str])[0]
    except Exception:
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

    try:
        explainer = shap.TreeExplainer(model)
        shap_values = explainer.shap_values(input_data)
        
        if isinstance(shap_values, list):
            # Binary classification: index 1 represents Fraud class
            vals = shap_values[1][0]
        elif len(shap_values.shape) == 3:
            vals = shap_values[0, :, 1]
        else:
            vals = shap_values[0]
            
        feature_importance = list(zip(feature_columns, vals))
        sorted_importance = sorted(feature_importance, key=lambda x: abs(x[1]), reverse=True)
        
        feature_name_map = {
            'orig_drained': "Account Balance Drained (to 0)",
            'amount_to_balance_ratio': f"Amount-to-Balance Ratio ({amount_to_balance_ratio:.1%})",
            'errorBalanceOrig': "Sender Ledger Error",
            'errorBalanceDest': "Receiver Ledger Error",
            'dest_zero_anomaly': "Destination Zero Balance Anomaly",
            'amount': f"Transaction Amount (${amount:,.2f})",
            'oldbalanceOrg': f"Sender Starting Balance (${oldbalanceOrg:,.2f})",
            'newbalanceOrig': f"Sender Ending Balance (${newbalanceOrig:,.2f})",
            'oldbalanceDest': f"Receiver Starting Balance (${oldbalanceDest:,.2f})",
            'newbalanceDest': f"Receiver Ending Balance (${newbalanceDest:,.2f})",
            'type': f"Transaction Type ({txn_type_str})",
            'step': f"Time Step ({step})"
        }
        
        top_reasons = []
        for feat, val in sorted_importance[:5]:
            direction = "Increases Risk" if val > 0 else "Supports Legitimate Status"
            feat_name = feature_name_map.get(feat, feat)
                
            top_reasons.append({
                'feature': feat_name,
                'shap_value': round(float(val), 4),
                'impact': direction
            })

        return {
            'top_features': top_reasons,
            'explanation_text': " | ".join(reasons),
            'reasons': reasons
        }
    except Exception as e:
        return {
            'top_features': [],
            'explanation_text': " | ".join(reasons),
            'reasons': reasons
        }

