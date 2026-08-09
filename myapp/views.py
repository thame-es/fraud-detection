import random
import string
from decimal import Decimal
import io
import re

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.db import transaction, models
from django.http import HttpResponse, Http404
from django.core.paginator import Paginator
from django.core.validators import validate_email, ValidationError

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib import colors

from .models import Profile, BankAccount, Transaction

from .ml.predict import predict_fraud
from .ml.explain import generate_shap_explanation
from .ml.privacy import apply_adaptive_privacy

PHONE_REGEX = re.compile(r'^\d{10}$')
USERNAME_REGEX = re.compile(r'^[a-zA-Z0-9_]{3,30}$')
ACCOUNT_REGEX = re.compile(r'^\d{10,16}$')
IFSC_REGEX = re.compile(r'^[A-Z]{4}0[A-Z0-9]{6}$', re.IGNORECASE)


def setup_groups():
    for name in ['admin', 'fraud_analyst', 'user']:
        Group.objects.get_or_create(name=name)

def generate_account_number():
    while True:
        acc = '1001' + ''.join(random.choices(string.digits, k=8))
        if not BankAccount.objects.filter(account_number=acc).exists():
            return acc

def generate_ifsc_code():
    return 'FRAD000' + ''.join(random.choices(string.digits, k=4))

# ==========================================
# AUTHENTICATION VIEWS
# ==========================================

def redirect_by_role(user):
    if user.is_superuser or user.groups.filter(name='admin').exists():
        return redirect('admin_dashboard')
    elif user.groups.filter(name='fraud_analyst').exists():
        return redirect('analyst_dashboard')
    elif user.groups.filter(name='user').exists():
        return redirect('customer_dashboard')
    else:
        return redirect('customer_dashboard')

@never_cache
def login_view(request):
    setup_groups()
    if request.user.is_authenticated:
        return redirect_by_role(request.user)

    if request.method == 'POST':
        u_name = request.POST.get('username', '').strip()
        p_word = request.POST.get('password', '').strip()

        if not u_name or not p_word:
            messages.error(request, "Please enter both username and password.")
            return render(request, 'login.html')

        user_obj = User.objects.filter(username=u_name).first()

        if user_obj is not None and user_obj.check_password(p_word):
            # Superusers and Admins must always be active
            if user_obj.is_superuser or user_obj.groups.filter(name='admin').exists():
                if not user_obj.is_active:
                    user_obj.is_active = True
                    user_obj.save()

            if not user_obj.is_active:
                messages.error(request, "Your account is awaiting administrator approval.")
                return render(request, 'login.html')

            user = authenticate(request, username=u_name, password=p_word)
            if user is None:
                user = user_obj

            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect_by_role(user)
        else:
            messages.error(request, "Invalid username or password. Please try again.")

    return render(request, 'login.html')

@never_cache
def register_view(request):
    setup_groups()
    if request.user.is_authenticated:
        return redirect_by_role(request.user)

    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        confirm_password = request.POST.get('confirm_password', '').strip()

        # Validation Checks
        if not full_name or len(full_name) < 2:
            messages.error(request, "Please enter your valid Full Name (minimum 2 characters).")
            return render(request, 'register.html')

        if not email:
            messages.error(request, "Email address is required.")
            return render(request, 'register.html')

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Please enter a valid email address (e.g. user@domain.com).")
            return render(request, 'register.html')

        if not phone or not PHONE_REGEX.match(phone):
            messages.error(request, "Please enter a valid 10-digit numeric phone number.")
            return render(request, 'register.html')

        if not username or not USERNAME_REGEX.match(username):
            messages.error(request, "Username must be 3-30 characters containing only letters, numbers, or underscores.")
            return render(request, 'register.html')

        if not address or len(address) < 5:
            messages.error(request, "Please enter a valid complete residential address (minimum 5 characters).")
            return render(request, 'register.html')

        if not password or len(password) < 8:
            messages.error(request, "Password must be at least 8 characters long.")
            return render(request, 'register.html')

        if password != confirm_password:
            messages.error(request, "Passwords do not match!")
            return render(request, 'register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already exists! Please choose another.")
            return render(request, 'register.html')

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already registered with another account.")
            return render(request, 'register.html')

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                is_active=False
            )
            
            user_group, _ = Group.objects.get_or_create(name='user')
            user.groups.add(user_group)

            Profile.objects.create(
                user=user,
                full_name=full_name,
                phone=phone,
                address=address,
                approval_status='pending'
            )

        messages.success(request, "Registration successful! Your account is awaiting administrator approval.")
        return redirect('login')

    return render(request, 'register.html')


@never_cache
def logout_view(request):
    logout(request)
    request.session.flush()
    messages.info(request, "You have been successfully logged out.")
    response = redirect('login')
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0, private'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response



# ==========================================
# ADMIN MODULE
# ==========================================

@login_required
@never_cache
def admin_dashboard(request):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        messages.error(request, "Access denied. Admin privileges required.")
        return redirect('login')

    pending_profiles = Profile.objects.filter(approval_status='pending').select_related('user')
    approved_profiles = Profile.objects.filter(approval_status='approved').select_related('user', 'user__account')
    all_profiles = Profile.objects.all().select_related('user', 'user__account')
    
    analysts_group = Group.objects.filter(name='fraud_analyst').first()
    analysts_count = analysts_group.user_set.count() if analysts_group else 0
    
    total_customers = Profile.objects.filter(user__groups__name='user').count()
    total_txns = Transaction.objects.count()
    fraud_txns = Transaction.objects.filter(is_fraud=True).count()
    held_txns = Transaction.objects.filter(status='HELD').count()

    recent_transactions = Transaction.objects.all().order_by('-timestamp')[:10]

    context = {
        'pending_profiles': pending_profiles,
        'approved_profiles': approved_profiles,
        'all_profiles': all_profiles,
        'total_customers': total_customers,
        'analysts_count': analysts_count,
        'total_txns': total_txns,
        'fraud_txns': fraud_txns,
        'held_txns': held_txns,
        'recent_transactions': recent_transactions,
    }
    return render(request, 'admin_dashboard.html', context)

@login_required
@never_cache
def approve_customer(request, user_id):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        messages.error(request, "Access denied.")
        return redirect('login')

    target_user = get_object_or_404(User, id=user_id)
    profile = target_user.profile

    with transaction.atomic():
        account_number = generate_account_number()
        ifsc = generate_ifsc_code()
        
        BankAccount.objects.update_or_create(
            user=target_user,
            defaults={
                'account_number': account_number,
                'ifsc_code': ifsc,
                'balance': Decimal('10000.00')
            }
        )
        
        target_user.is_active = True
        target_user.save()

        profile.approval_status = 'approved'
        profile.save()

    messages.success(request, f"Customer {profile.full_name} approved! Account #{account_number} created with ₹10,000 opening balance.")
    return redirect('admin_dashboard')

@login_required
@never_cache
def reject_customer(request, user_id):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        return redirect('login')

    target_user = get_object_or_404(User, id=user_id)
    profile = target_user.profile
    profile.approval_status = 'rejected'
    profile.save()
    
    target_user.is_active = False
    target_user.save()

    messages.info(request, f"Customer {profile.full_name} registration rejected.")
    return redirect('admin_dashboard')

@login_required
@never_cache
def deactivate_customer(request, user_id):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        return redirect('login')

    target_user = get_object_or_404(User, id=user_id)
    target_user.is_active = not target_user.is_active
    target_user.save()

    status_str = "activated" if target_user.is_active else "deactivated"
    messages.success(request, f"User {target_user.username} has been {status_str}.")
    return redirect('admin_dashboard')

@login_required
@never_cache
def delete_customer(request, user_id):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        return redirect('login')

    target_user = get_object_or_404(User, id=user_id)
    target_user.delete()
    messages.warning(request, "Customer and associated records deleted.")
    return redirect('admin_dashboard')

@login_required
@never_cache
def admin_analysts(request):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        return redirect('login')

    analysts_group, _ = Group.objects.get_or_create(name='fraud_analyst')

    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        phone = request.POST.get('phone', '').strip()

        # Validation Checks
        if not full_name or len(full_name) < 2:
            messages.error(request, "Please enter full name for analyst (minimum 2 characters).")
        elif not email:
            messages.error(request, "Analyst email address is required.")
        elif not phone or not PHONE_REGEX.match(phone):
            messages.error(request, "Please enter a valid 10-digit phone number.")
        elif not username or not USERNAME_REGEX.match(username):
            messages.error(request, "Username must be 3-30 characters (letters, numbers, underscores).")
        elif not password or len(password) < 8:
            messages.error(request, "Password must be at least 8 characters long.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, f"Username '@{username}' already exists!")
        elif User.objects.filter(email=email).exists():
            messages.error(request, f"Email '{email}' is already registered!")
        else:
            try:
                validate_email(email)
                with transaction.atomic():
                    analyst_user = User.objects.create_user(
                        username=username,
                        email=email,
                        password=password,
                        is_active=True
                    )
                    analyst_user.groups.add(analysts_group)
                    Profile.objects.create(
                        user=analyst_user,
                        full_name=full_name,
                        phone=phone,
                        address="Fraud Investigation Dept",
                        approval_status='approved'
                    )
                messages.success(request, f"Fraud Analyst '{full_name}' created successfully!")
                return redirect('admin_analysts')
            except ValidationError:
                messages.error(request, "Invalid analyst email address format.")

    analysts = analysts_group.user_set.select_related('profile').all()
    return render(request, 'admin_analysts.html', {'analysts': analysts})


@login_required
@never_cache
def admin_transactions(request):
    if not (request.user.is_superuser or request.user.groups.filter(name='admin').exists()):
        return redirect('login')

    query = request.GET.get('q', '').strip()
    txns = Transaction.objects.all().order_by('-timestamp')

    if query:
        txns = txns.filter(
            sender__username__icontains=query
        ) | txns.filter(
            receiver_account_number__icontains=query
        ) | txns.filter(
            status__icontains=query
        )

    paginator = Paginator(txns, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'admin_transactions.html', {'page_obj': page_obj, 'query': query})


# ==========================================
# CUSTOMER MODULE
# ==========================================

@login_required
@never_cache
def customer_dashboard(request):
    if not request.user.groups.filter(name='user').exists():
        if request.user.is_superuser:
            return redirect('admin_dashboard')

    account = getattr(request.user, 'account', None)
    profile = getattr(request.user, 'profile', None)

    recent_txns = Transaction.objects.filter(sender=request.user).order_by('-timestamp')[:5]

    masked_demo = apply_adaptive_privacy(
        name=profile.full_name if profile else request.user.username,
        phone=profile.phone if profile else "9876543210",
        account_number=account.account_number if account else "100199998888",
        fraud_score=15,
        is_analyst_or_admin=False
    )

    context = {
        'account': account,
        'profile': profile,
        'recent_txns': recent_txns,
        'masked_demo': masked_demo
    }
    return render(request, 'customer_dashboard.html', context)

@login_required
@never_cache
def deposit_money(request):
    account = getattr(request.user, 'account', None)
    if not account:
        messages.error(request, "Bank account not found or not approved yet.")
        return redirect('customer_dashboard')

    deposit_result = None

    if request.method == 'POST':
        deposit_type = request.POST.get('deposit_type', 'Cash').strip()
        amount_str = request.POST.get('amount', '0').strip()

        if deposit_type not in ['Cash', 'Cheque', 'Online Transfer']:
            messages.error(request, "Please select a valid deposit type.")
            return render(request, 'deposit_money.html', {'account': account})

        try:
            amount = Decimal(amount_str)
        except Exception:
            messages.error(request, "Invalid deposit amount format.")
            return render(request, 'deposit_money.html', {'account': account})

        if amount <= 0:
            messages.error(request, "Deposit amount must be greater than zero.")
            return render(request, 'deposit_money.html', {'account': account})

        if amount > Decimal('10000000.00'):
            messages.error(request, "Single deposit limit exceeded (Maximum ₹10,000,000 per transaction).")
            return render(request, 'deposit_money.html', {'account': account})

        old_balance = account.balance

        with transaction.atomic():
            account.balance += amount
            account.save()

            txn = Transaction.objects.create(
                sender=request.user,
                receiver_account_number=account.account_number,
                receiver_ifsc_code=account.ifsc_code,
                type='DEPOSIT',
                amount=amount,
                remarks=f"Self Deposit via {deposit_type}",
                fraud_probability=0.0,
                is_fraud=False,
                status='Completed',
                shap_explanation="Self Account Deposit Transaction"
            )

        messages.success(request, f"Deposit of ₹{amount:,.2f} successful!")
        deposit_result = {
            'old_balance': old_balance,
            'deposit_amount': amount,
            'new_balance': account.balance,
            'deposit_type': deposit_type,
            'transaction': txn
        }

    return render(request, 'deposit_money.html', {'account': account, 'deposit_result': deposit_result})

@login_required
@never_cache
def transfer_money(request):
    account = getattr(request.user, 'account', None)
    if not account:
        messages.error(request, "Bank account not found or not approved yet.")
        return redirect('customer_dashboard')

    result_data = None

    if request.method == 'POST':
        receiver_acc_num = request.POST.get('receiver_account_number', '').strip()
        receiver_ifsc = request.POST.get('receiver_ifsc', '').strip()
        txn_type = request.POST.get('transaction_type', 'TRANSFER').strip().upper()
        amount_str = request.POST.get('amount', '0').strip()
        remarks = request.POST.get('remarks', '').strip()

        if not receiver_acc_num or not ACCOUNT_REGEX.match(receiver_acc_num):
            messages.error(request, "Please enter a valid receiver account number (10-16 numeric digits).")
            return render(request, 'customer_transfer.html', {'account': account})

        if not receiver_ifsc or not IFSC_REGEX.match(receiver_ifsc):
            messages.error(request, "Please enter a valid 11-character IFSC Code (e.g. FRAD0001024).")
            return render(request, 'customer_transfer.html', {'account': account})

        try:
            amount = Decimal(amount_str)
        except Exception:
            messages.error(request, "Invalid transfer amount format.")
            return render(request, 'customer_transfer.html', {'account': account})

        if amount <= 0:
            messages.error(request, "Transfer amount must be greater than zero.")
            return render(request, 'customer_transfer.html', {'account': account})

        if amount > Decimal('10000000.00'):
            messages.error(request, "Single transfer limit exceeded (Maximum ₹10,000,000 per transaction).")
            return render(request, 'customer_transfer.html', {'account': account})

        if account.balance < amount:
            messages.error(request, f"Insufficient account balance! Current Balance: ₹{account.balance:,.2f}")
            return render(request, 'customer_transfer.html', {'account': account})

        receiver_account = BankAccount.objects.filter(account_number=receiver_acc_num, ifsc_code=receiver_ifsc).first()
        if not receiver_account:
            messages.error(request, "Receiver Account Number or IFSC Code not found/invalid in system records.")
            return render(request, 'customer_transfer.html', {'account': account})

        if receiver_account.account_number == account.account_number:
            messages.error(request, "Cannot transfer funds to your own account.")
            return render(request, 'customer_transfer.html', {'account': account})


        step = 1
        oldbalanceOrg = float(account.balance)
        newbalanceOrig = float(account.balance - amount)
        oldbalanceDest = float(receiver_account.balance)
        newbalanceDest = float(receiver_account.balance + amount)

        pred = predict_fraud(
            step=step,
            txn_type=txn_type,
            amount=float(amount),
            oldbalanceOrg=oldbalanceOrg,
            newbalanceOrig=newbalanceOrig,
            oldbalanceDest=oldbalanceDest,
            newbalanceDest=newbalanceDest
        )

        is_fraud = pred['is_fraud']
        fraud_prob = pred['fraud_probability']
        fraud_score = pred['fraud_score']

        shap_res = generate_shap_explanation(
            step=step,
            txn_type=txn_type,
            amount=float(amount),
            oldbalanceOrg=oldbalanceOrg,
            newbalanceOrig=newbalanceOrig,
            oldbalanceDest=oldbalanceDest,
            newbalanceDest=newbalanceDest,
            is_fraud=is_fraud
        )

        with transaction.atomic():
            if not is_fraud:
                account.balance -= amount
                account.save()

                receiver_account.balance += amount
                receiver_account.save()

                status = 'SUCCESS'
            else:
                status = 'HELD'

            txn = Transaction.objects.create(
                sender=request.user,
                receiver_account_number=receiver_acc_num,
                receiver_ifsc_code=receiver_ifsc,
                type=txn_type,
                amount=amount,
                remarks=remarks,
                fraud_probability=fraud_prob,
                is_fraud=is_fraud,
                status=status,
                shap_explanation=shap_res['explanation_text']
            )

        result_data = {
            'transaction': txn,
            'prediction': pred,
            'shap': shap_res,
            'fraud_score': fraud_score,
            'is_fraud': is_fraud
        }

    return render(request, 'customer_transfer.html', {'account': account, 'result': result_data})

@login_required
@never_cache
def transaction_history(request):
    account = getattr(request.user, 'account', None)
    acc_num = account.account_number if account else ""

    # Fetch ALL transaction types: Deposits, Outgoing Transfers Sent, and Incoming Transfers Received
    txns = Transaction.objects.filter(
        models.Q(sender=request.user) | models.Q(receiver_account_number=acc_num)
    ).select_related('sender', 'sender__profile').order_by('-timestamp')

    # Enhance items with metadata for clear presentation
    transaction_list = []
    for t in txns:
        is_deposit = (t.type == 'DEPOSIT')
        is_sent = (t.sender == request.user and not is_deposit)
        is_received = (t.receiver_account_number == acc_num and t.sender != request.user)

        # Get receiver profile name if available
        receiver_acc_obj = BankAccount.objects.filter(account_number=t.receiver_account_number).select_related('user', 'user__profile').first()
        receiver_name = receiver_acc_obj.user.profile.full_name if (receiver_acc_obj and hasattr(receiver_acc_obj.user, 'profile')) else t.receiver_account_number
        sender_name = t.sender.profile.full_name if hasattr(t.sender, 'profile') else t.sender.username

        transaction_list.append({
            'obj': t,
            'is_deposit': is_deposit,
            'is_sent': is_sent,
            'is_received': is_received,
            'sender_name': sender_name,
            'receiver_name': receiver_name,
            'sender_account': getattr(getattr(t.sender, 'account', None), 'account_number', 'N/A'),
            'fraud_score': int(round(t.fraud_probability * 100))
        })

    paginator = Paginator(transaction_list, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'transaction_history.html', {'page_obj': page_obj, 'account': account})

@login_required
@never_cache
def view_balance(request):
    account = getattr(request.user, 'account', None)
    return render(request, 'view_balance.html', {'account': account})


# ==========================================
# FRAUD ANALYST MODULE
# ==========================================

@login_required
@never_cache
def analyst_dashboard(request):
    if not (request.user.is_superuser or request.user.groups.filter(name='fraud_analyst').exists()):
        messages.error(request, "Access denied. Fraud Analyst privileges required.")
        return redirect('login')

    pending_cases = Transaction.objects.filter(status='HELD').select_related('sender', 'sender__profile').order_by('-timestamp')
    
    high_risk_cases = Transaction.objects.filter(fraud_probability__gte=0.71).order_by('-timestamp')
    med_risk_cases = Transaction.objects.filter(fraud_probability__gte=0.31, fraud_probability__lt=0.71).order_by('-timestamp')
    low_risk_cases = Transaction.objects.filter(fraud_probability__lt=0.31).order_by('-timestamp')

    context = {
        'pending_cases': pending_cases,
        'high_risk_count': high_risk_cases.count(),
        'med_risk_count': med_risk_cases.count(),
        'low_risk_count': low_risk_cases.count(),
        'total_pending': pending_cases.count(),
        'high_risk_cases': high_risk_cases[:10],
    }
    return render(request, 'analyst_dashboard.html', context)

@login_required
@never_cache
def investigate_transaction(request, transaction_id):
    if not (request.user.is_superuser or request.user.groups.filter(name='fraud_analyst').exists()):
        return redirect('login')

    txn = get_object_or_404(Transaction, id=transaction_id)
    sender_profile = getattr(txn.sender, 'profile', None)
    sender_account = getattr(txn.sender, 'account', None)

    fraud_score = int(round(txn.fraud_probability * 100))

    sender_masked = apply_adaptive_privacy(
        name=sender_profile.full_name if sender_profile else txn.sender.username,
        phone=sender_profile.phone if sender_profile else "N/A",
        account_number=sender_account.account_number if sender_account else "N/A",
        fraud_score=fraud_score,
        is_analyst_or_admin=True
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        notes = request.POST.get('investigation_notes', '').strip()

        with transaction.atomic():
            if notes:
                txn.investigation_notes = notes
            txn.assigned_analyst = request.user

            if action == 'approve':
                if txn.status in ['HELD', 'REJECTED']:
                    if sender_account and sender_account.balance >= txn.amount:
                        receiver_acc = BankAccount.objects.filter(account_number=txn.receiver_account_number).first()
                        sender_account.balance -= txn.amount
                        sender_account.save()
                        if receiver_acc:
                            receiver_acc.balance += txn.amount
                            receiver_acc.save()

                        txn.status = 'APPROVED'
                        messages.success(request, f"Transaction #{txn.id} APPROVED and funds released.")
                    else:
                        messages.error(request, "Sender account has insufficient balance for approval!")
            elif action == 'reject':
                txn.status = 'REJECTED'
                messages.warning(request, f"Transaction #{txn.id} REJECTED.")
            elif action == 'freeze':
                txn.sender.is_active = False
                txn.sender.save()
                messages.error(request, f"Sender account '{txn.sender.username}' has been FROZEN.")
            elif action == 'false_positive':
                if txn.status == 'HELD':
                    receiver_acc = BankAccount.objects.filter(account_number=txn.receiver_account_number).first()
                    if sender_account and sender_account.balance >= txn.amount:
                        sender_account.balance -= txn.amount
                        sender_account.save()
                        if receiver_acc:
                            receiver_acc.balance += txn.amount
                            receiver_acc.save()
                txn.status = 'FALSE_POSITIVE'
                messages.info(request, f"Transaction #{txn.id} flagged as False Positive and released.")

            txn.save()
            return redirect('investigate_transaction', transaction_id=txn.id)

    context = {
        'txn': txn,
        'fraud_score': fraud_score,
        'sender_masked': sender_masked,
        'sender_profile': sender_profile,
        'sender_account': sender_account
    }
    return render(request, 'investigation_detail.html', context)

@login_required
@never_cache
def export_pdf_report(request, transaction_id):
    if not (request.user.is_superuser or request.user.groups.filter(name='fraud_analyst').exists() or request.user.groups.filter(name='admin').exists()):
        return redirect('login')

    txn = get_object_or_404(Transaction, id=transaction_id)
    sender_profile = getattr(txn.sender, 'profile', None)

    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    p.setFillColor(colors.HexColor("#0f172a"))
    p.rect(0, height - 80, width, 80, fill=1, stroke=0)
    
    p.setFillColor(colors.white)
    p.setFont("Helvetica-Bold", 18)
    p.drawString(40, height - 45, "FRAUD INVESTIGATION REPORT")
    p.setFont("Helvetica", 10)
    p.drawString(40, height - 65, "Explainable AI-Powered Adaptive Privacy & Fraud Platform")

    y = height - 120
    p.setFillColor(colors.black)
    p.setFont("Helvetica-Bold", 12)
    p.drawString(40, y, f"Transaction Case Reference: #{txn.id}")
    y -= 25

    p.setFont("Helvetica", 10)
    p.drawString(40, y, f"Timestamp: {txn.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    p.drawString(300, y, f"Status: {txn.status}")
    y -= 20

    p.drawString(40, y, f"Sender Username: {txn.sender.username}")
    p.drawString(300, y, f"Sender Name: {sender_profile.full_name if sender_profile else 'N/A'}")
    y -= 20

    p.drawString(40, y, f"Receiver Account: {txn.receiver_account_number}")
    p.drawString(300, y, f"Receiver IFSC: {txn.receiver_ifsc_code}")
    y -= 20

    p.drawString(40, y, f"Transaction Amount: INR {txn.amount:,.2f}")
    p.drawString(300, y, f"Transaction Type: {txn.type}")
    y -= 30

    fraud_score = int(round(txn.fraud_probability * 100))
    p.setStrokeColor(colors.HexColor("#dc2626") if txn.is_fraud else colors.HexColor("#16a34a"))
    p.setFillColor(colors.HexColor("#fef2f2") if txn.is_fraud else colors.HexColor("#f0fdf4"))
    p.roundRect(40, y - 60, width - 80, 60, 6, fill=1, stroke=1)

    p.setFillColor(colors.HexColor("#991b1b") if txn.is_fraud else colors.HexColor("#166534"))
    p.setFont("Helvetica-Bold", 14)
    p.drawString(55, y - 25, f"Fraud Risk Score: {fraud_score} / 100")
    p.setFont("Helvetica", 11)
    p.drawString(55, y - 45, f"ML Fraud Prediction: {'HIGH RISK FRAUD' if txn.is_fraud else 'LEGITIMATE TRANSACTION'}")
    y -= 90

    p.setFillColor(colors.black)
    p.setFont("Helvetica-Bold", 12)
    p.drawString(40, y, "Explainable AI (SHAP) Feature Attribution:")
    y -= 20

    p.setFont("Helvetica-Oblique", 10)
    explanation_text = txn.shap_explanation or "No explanation generated."
    for line in [explanation_text[i:i+80] for i in range(0, len(explanation_text), 80)]:
        p.drawString(50, y, line)
        y -= 15

    y -= 20
    p.setFont("Helvetica-Bold", 12)
    p.drawString(40, y, "Analyst Investigation Notes:")
    y -= 20
    p.setFont("Helvetica", 10)
    notes = txn.investigation_notes or "No notes recorded yet."
    p.drawString(50, y, notes)

    p.setFont("Helvetica", 8)
    p.setFillColor(colors.gray)
    p.drawString(40, 30, f"Report Generated on {request.user.username} authorization. Confidential Banking System Artifact.")

    p.showPage()
    p.save()

    pdf_value = buffer.getvalue()
    buffer.close()

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Fraud_Report_Txn_{txn.id}.pdf"'
    response.write(pdf_value)
    return response
