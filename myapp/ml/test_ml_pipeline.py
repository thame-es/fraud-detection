import sys
import os

# Ensure myapp directory is in python path
base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, base_dir)

from myapp.ml.predict import predict_fraud
from myapp.ml.explain import generate_shap_explanation

fraud_test_cases = [
    # (step, type, amount, oldbalanceOrg, newbalanceOrig, oldbalanceDest, newbalanceDest, description)
    (1, 'TRANSFER', 181.00, 181.00, 0.00, 0.00, 0.00, "PaySim Case 1: Account Drained TRANSFER with zero dest"),
    (1, 'CASH_OUT', 181.00, 181.00, 0.00, 21182.00, 0.00, "PaySim Case 2: Account Drained CASH_OUT"),
    (1, 'TRANSFER', 2806.00, 2806.00, 0.00, 0.00, 0.00, "PaySim Case 3: Complete Account Draining"),
    (1, 'CASH_OUT', 20128.00, 20128.00, 0.00, 6268.00, 12145.85, "PaySim Case 4: High amount CASH_OUT after transfer"),
    (1, 'TRANSFER', 1277212.77, 1277212.77, 0.00, 0.00, 0.00, "PaySim Case 5: Large $1.2M Transfer Drained"),
    (2, 'TRANSFER', 1096187.24, 1096187.24, 0.00, 0.00, 0.00, "PaySim Case 6: $1.09M Transfer Drained"),
    (4, 'TRANSFER', 10000000.00, 12930418.44, 2930418.44, 0.00, 0.00, "PaySim Case 7: Max $10M Capped Fraud Transfer"),
    (4, 'CASH_OUT', 10000000.00, 10000000.00, 0.00, 0.00, 9941904.21, "PaySim Case 8: Max $10M Capped Fraud Cashout"),
    (3, 'TRANSFER', 10539.37, 10539.37, 0.00, 0.00, 0.00, "PaySim Case 9: $10.5K Drained Transfer"),
    (5, 'CASH_OUT', 120074.73, 120074.73, 0.00, 0.00, 120074.73, "PaySim Case 10: $120K Drained Cashout"),
]

legit_test_cases = [
    (1, 'PAYMENT', 9839.64, 170136.00, 160296.36, 0.00, 0.00, "PaySim Legit 1: Small Payment"),
    (1, 'PAYMENT', 1864.28, 21249.00, 19384.72, 0.00, 0.00, "PaySim Legit 2: Small Merchant Payment"),
    (1, 'TRANSFER', 215310.30, 705.00, 0.00, 22425.00, 237735.30, "PaySim Legit 3: Business Transfer with valid dest update"),
    (1, 'CASH_IN', 157271.74, 521976.00, 679247.74, 0.00, 0.00, "PaySim Legit 4: Cash In Deposit"),
    (1, 'DEBIT', 4500.00, 50000.00, 45500.00, 0.00, 0.00, "PaySim Legit 5: Debit Transaction"),
    (1, 'TRANSFER', 500.00, 10000.00, 9500.00, 5000.00, 5500.00, "Django Web Transfer: Regular $500 transfer"),
]

def run_tests():
    print("="*60)
    print("TESTING FRAUD CASES")
    print("="*60)
    fraud_passed = 0
    for step, ttype, amt, oldO, newO, oldD, newD, desc in fraud_test_cases:
        res = predict_fraud(step, ttype, amt, oldO, newO, oldD, newD)
        explanation = generate_shap_explanation(step, ttype, amt, oldO, newO, oldD, newD, res['is_fraud'])
        passed = res['is_fraud']
        if passed:
            fraud_passed += 1
        status = "PASSED (Fraud Detected)" if passed else "FAILED (Falsely Legitimate)"
        print(f"[{status}] {desc}")
        print(f"  -> Prob: {res['fraud_probability']}, Score: {res['fraud_score']}, Pred: {res['prediction']}")
        print(f"  -> Top SHAP Reason: {explanation['reasons'][0] if explanation['reasons'] else 'N/A'}\n")
        
    print("="*60)
    print("TESTING LEGITIMATE CASES")
    print("="*60)
    legit_passed = 0
    for step, ttype, amt, oldO, newO, oldD, newD, desc in legit_test_cases:
        res = predict_fraud(step, ttype, amt, oldO, newO, oldD, newD)
        passed = not res['is_fraud']
        if passed:
            legit_passed += 1
        status = "PASSED (Legitimate Detected)" if passed else "FAILED (Falsely Fraud)"
        print(f"[{status}] {desc}")
        print(f"  -> Prob: {res['fraud_probability']}, Score: {res['fraud_score']}, Pred: {res['prediction']}\n")

    print("="*60)
    print(f"SUMMARY: Fraud Accuracy: {fraud_passed}/{len(fraud_test_cases)}, Legit Accuracy: {legit_passed}/{len(legit_test_cases)}")
    print("="*60)

if __name__ == '__main__':
    run_tests()
