def mask_name(name, level='heavy'):
    if not name:
        return ""
    parts = name.strip().split()
    masked_parts = []
    for p in parts:
        if level == 'heavy':
            masked_parts.append(p[0] + "*" * max(1, len(p) - 1))
        elif level == 'medium':
            if len(p) <= 2:
                masked_parts.append(p[0] + "*")
            else:
                masked_parts.append(p[:2] + "*" * (len(p) - 2))
        else:
            masked_parts.append(p)
    return " ".join(masked_parts)

def mask_phone(phone, level='heavy'):
    if not phone:
        return ""
    clean = str(phone).strip()
    if len(clean) < 6:
        return "XXXXXX"
    if level == 'heavy':
        # 98XXXXXX21
        return clean[:2] + "X" * (len(clean) - 4) + clean[-2:]
    elif level == 'medium':
        # 9876XXXX21
        return clean[:4] + "X" * (len(clean) - 6) + clean[-2:]
    return clean

def mask_account(account_number, level='heavy'):
    if not account_number:
        return ""
    clean = str(account_number).strip()
    if len(clean) < 8:
        return "XXXX" + clean[-2:]
    if level == 'heavy':
        # 1234XXXX9012
        return clean[:4] + "X" * (len(clean) - 8) + clean[-4:]
    elif level == 'medium':
        # 123456XX9012
        return clean[:6] + "X" * (len(clean) - 10) + clean[-4:]
    return clean

def apply_adaptive_privacy(name, phone, account_number, fraud_score, is_analyst_or_admin=False):
    """
    Applies adaptive data masking based on fraud score (0-100) and role.
    - 0-30: Heavy Masking
    - 31-70: Medium Masking
    - 71-100: Fraud Analyst/Admin can view complete information.
    - Customers always see masked data.
    """
    fraud_score = int(fraud_score)
    
    # Customer rule: Customers ALWAYS see masked data
    if not is_analyst_or_admin:
        if fraud_score <= 30:
            level = 'heavy'
        else:
            level = 'medium'
        return {
            'name': mask_name(name, level),
            'phone': mask_phone(phone, level),
            'account_number': mask_account(account_number, level),
            'mask_level': level.capitalize() + " Masking"
        }

    # Analyst/Admin rule:
    if fraud_score >= 71:
        # Full unmasked data for high risk investigations
        return {
            'name': name,
            'phone': phone,
            'account_number': account_number,
            'mask_level': 'Unmasked (Full Access)'
        }
    elif 31 <= fraud_score <= 70:
        return {
            'name': mask_name(name, 'medium'),
            'phone': mask_phone(phone, 'medium'),
            'account_number': mask_account(account_number, 'medium'),
            'mask_level': 'Medium Masking'
        }
    else: # 0-30
        return {
            'name': mask_name(name, 'heavy'),
            'phone': mask_phone(phone, 'heavy'),
            'account_number': mask_account(account_number, 'heavy'),
            'mask_level': 'Heavy Masking'
        }
