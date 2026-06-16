from django.urls import path
from shop import views

urlpatterns = [
    # User Portal Views
    path('', views.home, name='home'),
    path('products/', views.products_view, name='products_view'),
    path('products/category/<slug:cat_slug>/', views.products_view, name='products_category'),
    path('products/<int:pk>/detail/', views.product_detail_api, name='product_detail_api'),

    # Cart Views
    path('cart/', views.cart_view, name='cart_view'),
    path('cart/add/', views.cart_add_ajax, name='cart_add_ajax'),
    path('cart/update/', views.cart_update_ajax, name='cart_update_ajax'),

    # Checkout Verification Views
    path('checkout/verify-username/', views.verify_username, name='verify_username'),
    path('checkout/verify-code/', views.verify_code, name='verify_code'),
    path('checkout/details/', views.checkout_details, name='checkout_details'),

    # Telegram Bot Webhook
    path('telegram-webhook/', views.telegram_webhook, name='telegram_webhook'),

    # ─── Custom Admin Auth ───────────────────────────────────────────────────
    path('smart723BOOK1616/', views.admin_login, name='admin_login'),
    path('smart723BOOK1616/check-status/', views.admin_check_access_status, name='admin_check_access_status'),
    path('smart723BOOK1616/send-request/', views.send_access_request, name='send_access_request'),
    path('smart723BOOK1616/reset-request/', views.reset_access_request, name='reset_access_request'),
    path('smart723BOOK1616/logout/', views.admin_logout, name='admin_logout'),
    path('smart723BOOK1616/google-callback/', views.google_auth_callback, name='google_auth_callback'),

    # Admin Panel Views (all under /smartbookadmin/)
    path('smart723BOOK1616/dashboard/', views.admin_dashboard, name='admin_dashboard'),

    # Banners Management
    path('smart723BOOK1616/banners/', views.admin_banners, name='admin_banners'),
    path('smart723BOOK1616/banners/delete/<int:pk>/', views.delete_banner, name='delete_banner'),

    # Categories Management
    path('smart723BOOK1616/categories/', views.admin_categories, name='admin_categories'),
    path('smart723BOOK1616/categories/edit/<int:pk>/', views.edit_category, name='edit_category'),
    path('smart723BOOK1616/categories/delete/<int:pk>/', views.delete_category, name='delete_category'),

    # Products Management
    path('smart723BOOK1616/products/', views.admin_products, name='admin_products'),
    path('smart723BOOK1616/products/edit/<int:pk>/', views.edit_product, name='edit_product'),
    path('smart723BOOK1616/products/delete/<int:pk>/', views.delete_product, name='delete_product'),

    # Orders Management & Actions
    path('smart723BOOK1616/orders/', views.admin_orders, name='admin_orders'),
    path('smart723BOOK1616/orders/approve/<int:pk>/', views.approve_order, name='approve_order'),
    path('smart723BOOK1616/orders/reject/<int:pk>/', views.reject_order, name='reject_order'),
    path('smart723BOOK1616/orders/delete/<int:pk>/', views.delete_order, name='delete_order'),

    # Statistika
    path('smart723BOOK1616/statistics/', views.admin_statistics, name='admin_statistics'),
    path('smart723BOOK1616/statistics/<int:year>/<int:month>/', views.admin_statistics_month, name='admin_statistics_month'),
]
