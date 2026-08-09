from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view, name='login'),
    path('login/', views.login_view, name='login_direct'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    
    # Admin URLs
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-approve/<int:user_id>/', views.approve_customer, name='approve_customer'),
    path('admin-reject/<int:user_id>/', views.reject_customer, name='reject_customer'),
    path('admin-deactivate/<int:user_id>/', views.deactivate_customer, name='deactivate_customer'),
    path('admin-delete/<int:user_id>/', views.delete_customer, name='delete_customer'),
    path('admin-analysts/', views.admin_analysts, name='admin_analysts'),
    path('admin-transactions/', views.admin_transactions, name='admin_transactions'),
    
    # Customer URLs
    path('customer-dashboard/', views.customer_dashboard, name='customer_dashboard'),
    path('deposit-money/', views.deposit_money, name='deposit_money'),
    path('transfer-money/', views.transfer_money, name='transfer_money'),
    path('transaction-history/', views.transaction_history, name='transaction_history'),
    path('view-balance/', views.view_balance, name='view_balance'),
    
    # Analyst URLs
    path('analyst-dashboard/', views.analyst_dashboard, name='analyst_dashboard'),
    path('investigate/<int:transaction_id>/', views.investigate_transaction, name='investigate_transaction'),
    path('export-pdf/<int:transaction_id>/', views.export_pdf_report, name='export_pdf_report'),
]
