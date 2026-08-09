from django.db import models
from django.contrib.auth.models import User

class Profile(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('deactivated', 'Deactivated'),
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=20)
    address = models.TextField()
    approval_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.full_name} ({self.user.username}) - {self.approval_status}"

class BankAccount(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='account')
    account_number = models.CharField(max_length=20, unique=True)
    ifsc_code = models.CharField(max_length=20, default='FRAD0001024')
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=10000.00)

    def __str__(self):
        return f"{self.user.username} - Acct: {self.account_number} (Bal: {self.balance})"

class Transaction(models.Model):
    STATUS_CHOICES = (
        ('SUCCESS', 'Transaction Successful'),
        ('HELD', 'Transaction Held (Pending Investigation)'),
        ('APPROVED', 'Approved by Analyst'),
        ('REJECTED', 'Rejected by Analyst'),
        ('FALSE_POSITIVE', 'Marked False Positive'),
    )
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_transactions')
    receiver_account_number = models.CharField(max_length=20, default='100100000000')
    receiver_ifsc_code = models.CharField(max_length=20, default='FRAD0001024')
    type = models.CharField(max_length=20, default='TRANSFER')
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    remarks = models.TextField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    
    # ML & Explainability fields
    fraud_probability = models.FloatField(default=0.0)
    is_fraud = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SUCCESS')
    shap_explanation = models.TextField(blank=True, null=True)
    investigation_notes = models.TextField(blank=True, null=True)
    assigned_analyst = models.ForeignKey(User, on_delete=models.SET_NULL, related_name='assigned_cases', null=True, blank=True)

    def __str__(self):
        return f"Txn #{self.id}: {self.sender.username} -> {self.receiver_account_number} ({self.amount}) - {self.status}"
