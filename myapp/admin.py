from django.contrib import admin
from .models import Profile, BankAccount, Transaction

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'full_name', 'phone', 'approval_status', 'created_at')
    list_filter = ('approval_status', 'created_at')
    search_fields = ('user__username', 'full_name', 'phone')

@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ('user', 'account_number', 'ifsc_code', 'balance')
    search_fields = ('user__username', 'account_number', 'ifsc_code')

@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('id', 'sender', 'receiver_account_number', 'amount', 'is_fraud', 'fraud_probability', 'status', 'timestamp')
    list_filter = ('is_fraud', 'status', 'timestamp')
    search_fields = ('sender__username', 'receiver_account_number', 'status')
