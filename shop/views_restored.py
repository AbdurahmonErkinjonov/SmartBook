import json
import random
import requests
from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.conf import settings
from django.contrib import messages
from shop.models import Banner, Category, Product, TelegramUser, UserVerification, Order, OrderItem, TelegramUserState, TelegramCartItem, AdminAccessRequest

# ─── Google OAuth Admin Auth ──────────────────────────────────────────────────
# Allowed emails are defined in settings.ADMIN_ALLOWED_EMAILS


def admin_login_required(view_func):
    """Decorator: redirects to custom admin login if not authenticated."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.session.get('is_admin_logged_in'):
            return redirect('admin_login')
        return view_func(request, *args, **kwargs)
    return wrapper



def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def admin_login(request):
    """
    Admin login view.
    Faqat login/parol orqali kirish (Google OAuth o'rnatilmagan holat uchun).
    Kirishdan oldin Telegram bot adminidan ruxsat so'raladi.
    """
    ip = get_client_ip(request)
    
    # 30-minute block check
    thirty_minutes_ago = timezone.now() - timezone.timedelta(minutes=30)
    last_rejected = AdminAccessRequest.objects.filter(
        ip_address=ip,
        status=AdminAccessRequest.STATUS_REJECTED,
        updated_at__gte=thirty_minutes_ago
    ).order_by('-updated_at').first()
    
    if last_rejected:
        elapsed = timezone.now() - last_rejected.updated_at
        remaining = timezone.timedelta(minutes=30) - elapsed
        remaining_minutes = max(0, int(remaining.total_seconds() // 60) + 1)
        return render(request, 'admin/access_blocked.html', {'remaining_minutes': remaining_minutes})

    # Allaqachon kirgan bo'lsa, dashboard'ga yo'naltirish
    if request.session.get('is_admin_logged_in'):
        return redirect('admin_dashboard')

    # Telegram 2FA Approved Check
    if not request.session.get('admin_access_approved'):
        access_id = request.session.get('admin_access_id')
        if access_id:
            try:
                access_req = AdminAccessRequest.objects.get(id=access_id)
                if access_req.status == AdminAccessRequest.STATUS_APPROVED:
                    request.session['admin_access_approved'] = True
                    # continue to normal login page
                elif access_req.status == AdminAccessRequest.STATUS_REJECTED:
                    # Redirect/reload so block is detected
                    return redirect('admin_login')
                else:
                    # Pending
                    return render(request, 'admin/waiting.html')
            except (AdminAccessRequest.DoesNotExist, ValueError):
                if 'admin_access_id' in request.session:
                    del request.session['admin_access_id']
                return redirect('admin_login')
        else:
            # Create a new access request
            import uuid
            access_req = AdminAccessRequest.objects.create(
                ip_address=ip,
                session_key=request.session.session_key or '',
                status=AdminAccessRequest.STATUS_PENDING
            )
            request.session['admin_access_id'] = str(access_req.id)
            
            # Send notification to Telegram Bot Admin
            admin_msg = (
                f"🔒 <b>Admin Panelga kirish so'rovi!</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"🌐 <b>IP Address:</b> {ip}\n"
                f"📅 <b>Vaqt:</b> {timezone.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"Admin panelga kirishga ruxsat berasizmi?"
            )
            reply_markup = {
                "inline_keyboard": [
                    [
                        {"text": "Ruxsat berish", "callback_data": f"admin_allow_access:{access_req.id}"},
                        {"text": "Rad etish", "callback_data": f"admin_deny_access:{access_req.id}"}
                    ]
                ]
            }
            main_admin_id = getattr(settings, 'ADMIN_TELEGRAM_ID', '')
            if main_admin_id:
                send_telegram_msg(main_admin_id, admin_msg, reply_markup)
            
            return render(request, 'admin/waiting.html')

    # POST: Login va parolni tekshirish
    if request.method == "POST":
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()

        is_creds_ok = (
            username == 'smartbook.team' and password == 'smartbook.team'
        )

        if is_creds_ok:
            request.session['is_admin_logged_in'] = True
            request.session['admin_email'] = username
            request.session.set_expiry(86400)  # 1 kun
            return redirect('admin_dashboard')
        else:
            return render(request, 'admin/login.html', {'error': "Login yoki parol noto'g'ri!"})

    # GET: Login sahifasini ko'rsatish
    return render(request, 'admin/login.html')


def admin_check_access_status(request):
    """
    AJAX endpoint to poll the status of the admin access request.
    """
    access_id = request.session.get('admin_access_id')
    if not access_id:
        return JsonResponse({'status': 'none'})
    
    try:
        access_req = AdminAccessRequest.objects.get(id=access_id)
        status = access_req.status
        if status == AdminAccessRequest.STATUS_APPROVED:
            request.session['admin_access_approved'] = True
        return JsonResponse({'status': status})
    except (AdminAccessRequest.DoesNotExist, ValueError):
        return JsonResponse({'status': 'none'})


def google_auth_callback(request):
    """
    Google OAuth callback (hozircha yo'naltirish - Google OAuth sozlanmagan).
    """
    return redirect('admin_login')


def admin_logout(request):
    from django.contrib.auth import logout as auth_logout
    auth_logout(request)
    request.session.flush()
    return redirect('admin_login')


# Telegram Helper Functions
def send_telegram_msg(chat_id, text, reply_markup=None):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": str(chat_id),
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    if reply_markup:
        # Always serialize reply_markup as JSON string for Telegram API
        payload["reply_markup"] = json.dumps(reply_markup) if isinstance(reply_markup, dict) else reply_markup
    try:
        response = requests.post(url, data=payload, timeout=8)
        return response.status_code == 200
    except Exception:
        return False


def send_telegram_photo(chat_id, photo_path, caption, reply_markup=None):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return False
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    
    payload = {
        "chat_id": str(chat_id),
        "caption": caption,
        "parse_mode": "HTML"
    }
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup)
        
    import os
    if photo_path and os.path.exists(photo_path):
        try:
            with open(photo_path, 'rb') as f:
                files = {'photo': f}
                response = requests.post(url, data=payload, files=files, timeout=12)
                return response.status_code == 200
        except Exception:
            pass
            
    text_fallback = f"📷 <b>Rasm yuklanmadi</b>\n\n{caption}"
    return send_telegram_msg(chat_id, text_fallback, reply_markup)


def answer_callback_query(callback_query_id, text=None, show_alert=False):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return False
    url = f"https://api.telegram.org/bot{token}/answerCallbackQuery"
    payload = {
        "callback_query_id": str(callback_query_id)
    }
    if text:
        payload["text"] = text
        payload["show_alert"] = show_alert
    try:
        requests.post(url, json=payload, timeout=8)
        return True
    except Exception:
        return False


def edit_telegram_message(chat_id, message_id, text, reply_markup=None):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return False
    url = f"https://api.telegram.org/bot{token}/editMessageText"
    payload = {
        "chat_id": str(chat_id),
        "message_id": int(message_id),
        "text": text,
        "parse_mode": "HTML"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        response = requests.post(url, json=payload, timeout=8)
        return response.status_code == 200
    except Exception:
        return False


def edit_telegram_reply_markup(chat_id, message_id, reply_markup=None):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return False
    url = f"https://api.telegram.org/bot{token}/editMessageReplyMarkup"
    payload = {
        "chat_id": str(chat_id),
        "message_id": int(message_id)
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        response = requests.post(url, json=payload, timeout=8)
        return response.status_code == 200
    except Exception:
        return False


def download_telegram_file(file_id, save_relative_path):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return None
    url = f"https://api.telegram.org/bot{token}/getFile"
    try:
        response = requests.get(url, params={"file_id": file_id}, timeout=8)
        if response.status_code == 200:
            file_data = response.json()
            if file_data.get('ok'):
                file_path = file_data['result']['file_path']
                file_url = f"https://api.telegram.org/file/bot{token}/{file_path}"
                file_res = requests.get(file_url, timeout=20)
                if file_res.status_code == 200:
                    import os
                    from django.core.files.base import ContentFile
                    from django.core.files.storage import default_storage
                    
                    filename = os.path.basename(file_path)
                    name, ext = os.path.splitext(filename)
                    import uuid
                    unique_filename = f"{save_relative_path}/{uuid.uuid4().hex}{ext}"
                    
                    saved_path = default_storage.save(unique_filename, ContentFile(file_res.content))
                    return saved_path
    except Exception:
        pass
    return None


def notify_admins_of_order(order):
    admins = TelegramUserState.objects.filter(admin_logged_in=True)
    
    items_str = ""
    for idx, item in enumerate(order.items.all(), 1):
        prod_name = item.product.name_uz if item.product else "O'chirilgan mahsulot"
        items_str += f"{idx}. {prod_name} - {item.quantity} x {item.price} = {item.quantity*item.price} UZS\n"
        
    payment_txt = "Naqd" if order.payment_method == 'cash' else "Karta"
    
    loc_str = ""
    if order.location_lat and order.location_lon:
        maps_link = f"https://maps.google.com/?q={order.location_lat},{order.location_lon}"
        loc_str = f"📍 <b>Xarita:</b> <a href='{maps_link}'>Google Maps</a>\n"
        
    admin_msg = (
        f"🛍 <b>YANGI BUYURTMA #{order.order_number}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Mijoz:</b> {order.full_name} (@{order.telegram_username})\n"
        f"📞 <b>Telefon:</b> {order.phone1}\n"
        f"💳 <b>To'lov:</b> {payment_txt}\n"
        f"📍 <b>Manzil:</b> {order.address_text}\n"
        f"{loc_str}"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Mahsulotlar:</b>\n{items_str}"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>Jami Summa:</b> {order.total_price} UZS"
    )
    
    reply_markup = {
        "inline_keyboard": [
            [
                {"text": "Qabul qilish", "callback_data": f"admin_approve_order:{order.id}"},
                {"text": "Rad etish", "callback_data": f"admin_reject_order:{order.id}"}
            ]
        ]
    }
    
    main_admin_id = getattr(settings, 'ADMIN_TELEGRAM_ID', '')
    if main_admin_id:
        send_telegram_msg(main_admin_id, admin_msg, reply_markup)
        
    for admin in admins:
        if str(admin.chat_id) != str(main_admin_id):
            send_telegram_msg(admin.chat_id, admin_msg, reply_markup)

# User Views
def home(request):
    banners = Banner.objects.filter(is_active=True)
    # Get featured products (newest 6)
    products = Product.objects.all().order_by('-id')[:6]
    return render(request, 'home.html', {
        'banners': banners,
        'products': products,
    })

def products_view(request, cat_slug=None):
    categories = Category.objects.all()
    active_banners = Banner.objects.filter(is_active=True)
    
    # Filter products
    if cat_slug == 'aksiya':
        products = Product.objects.filter(is_sale=True)
        selected_category_name = "Aksiyadagilar"
    elif cat_slug:
        category = get_object_or_404(Category, slug=cat_slug)
        products = Product.objects.filter(category=category)
        selected_category_name = category.name_uz
    else:
        # Default displays all products
        products = Product.objects.all()
        selected_category_name = "Barcha Mahsulotlar"
        
    return render(request, 'products.html', {
        'categories': categories,
        'products': products,
        'selected_category_slug': cat_slug,
        'selected_category_name': selected_category_name,
        'active_banners': active_banners,
    })


def product_detail_api(request, pk):
    product = get_object_or_404(Product, pk=pk)
    data = {
        'id': product.id,
        'name_uz': product.name_uz,
        'name_ru': product.name_ru,
        'price': float(product.price),
        'image': product.image.url,
        'description_uz': product.description_uz,
        'description_ru': product.description_ru,
        'is_sale': product.is_sale,
    }
    return JsonResponse(data)

# Cart Operations
@csrf_exempt
def cart_add_ajax(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            product_id = str(data.get('product_id'))
            quantity = int(data.get('quantity', 1))
            if quantity < 1:
                return JsonResponse({'success': False, 'error': "Noto'g'ri miqdor"}, status=400)
            
            product = get_object_or_404(Product, id=product_id)
            cart = request.session.setdefault('cart', {})
            cart[product_id] = cart.get(product_id, 0) + quantity
            request.session.modified = True
            
            # Recalculate count
            total_count = sum(cart.values())
            return JsonResponse({'success': True, 'cart_count': total_count, 'message': "Savatga qo'shildi!"})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)
    return JsonResponse({'success': False, 'error': "Method not allowed"}, status=405)

@csrf_exempt
def cart_update_ajax(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            product_id = str(data.get('product_id'))
            action = data.get('action') # 'increase', 'decrease', 'remove'
            
            cart = request.session.get('cart', {})
            if product_id in cart:
                if action == 'increase':
                    cart[product_id] += 1
                elif action == 'decrease':
                    cart[product_id] -= 1
                    if cart[product_id] <= 0:
                        del cart[product_id]
                elif action == 'remove':
                    del cart[product_id]
                request.session.modified = True
            
            # Calculate new totals
            total_count = sum(cart.values())
            total_price = 0
            product_ids = [int(pid) for pid in cart.keys() if pid.isdigit()]
            items = []
            if product_ids:
                products = Product.objects.filter(id__in=product_ids)
                product_map = {p.id: p for p in products}
                for pid_str, qty in cart.items():
                    pid = int(pid_str)
                    if pid in product_map:
                        item_total = product_map[pid].price * qty
                        total_price += item_total
                        items.append({
                            'product_id': pid,
                            'quantity': qty,
                            'item_total': float(item_total)
                        })
            
            return JsonResponse({
                'success': True, 
                'cart_count': total_count, 
                'cart_total': float(total_price),
                'items': items
            })
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)
    return JsonResponse({'success': False, 'error': "Method not allowed"}, status=405)

def cart_view(request):
    cart = request.session.get('cart', {})
    cart_items = []
    total_price = 0
    product_ids = [int(pid) for pid in cart.keys() if pid.isdigit()]
    if product_ids:
        products = Product.objects.filter(id__in=product_ids)
        product_map = {p.id: p for p in products}
        for pid_str, qty in cart.items():
            pid = int(pid_str)
            if pid in product_map:
                item_total = product_map[pid].price * qty
                total_price += item_total
                cart_items.append({
                    'product': product_map[pid],
                    'quantity': qty,
                    'item_total': item_total,
                })
    return render(request, 'cart.html', {
        'cart_items': cart_items,
        'total_price': total_price,
    })

# Checkout flow: Verification
def verify_username(request):
    if request.method == "POST":
        name = request.POST.get('name', '').strip()
        username = request.POST.get('username', '').strip()
        
        if not name or not username:
            messages.error(request, "Iltimos, barcha maydonlarni to'ldiring.")
            return redirect('cart_view')
            
        # Normalize username
        clean_username = username.lower().replace('@', '').strip()
        
        # Check if username exists in TelegramUser (meaning they started our bot)
        tg_user = TelegramUser.objects.filter(username=clean_username).first()
        if not tg_user:
            bot_username = getattr(settings, 'TELEGRAM_BOT_USERNAME', 'SmartBookBot')
            messages.error(request, f"Telegram foydalanuvchisi topilmadi. Iltimos, birinchi navbatda @{bot_username} botiga kirib /start bosing!")
            return redirect('cart_view')
            
        # Check block status
        verification, created = UserVerification.objects.get_or_create(username=clean_username)
        if verification.is_blocked():
            remaining_time = verification.blocked_until - timezone.now()
            mins = int(remaining_time.total_seconds() // 60)
            messages.error(request, f"Bu username ko'p xato urinishlar tufayli bloklangan. Iltimos, {mins} daqiqadan so'ng urinib ko'ring.")
            return redirect('cart_view')
            
        # Generate code and send via Bot
        code = verification.generate_code()
        bot_msg = f"🔐 <b>SmartBook Shop Tasdiqlash Kodi:</b>\n\nSizning tasdiqlash kodingiz: <code>{code}</code>\n\nUshbu kodni saytga kiriting."
        sent = send_telegram_msg(tg_user.chat_id, bot_msg)
        
        if sent:
            request.session['checkout_name'] = name
            request.session['checkout_username'] = clean_username
            request.session['checkout_chat_id'] = tg_user.chat_id
            return redirect('verify_code')
        else:
            messages.error(request, "Tasdiqlash kodini yuborishda xatolik yuz berdi. Iltimos, bot faol ekanligini tekshiring.")
            return redirect('cart_view')
            
    return redirect('cart_view')

def verify_code(request):
    username = request.session.get('checkout_username')
    if not username:
        return redirect('cart_view')
        
    verification = get_object_or_404(UserVerification, username=username)
    if verification.is_blocked():
        messages.error(request, "Siz 10 daqiqaga bloklangansiz!")
        return redirect('cart_view')
        
    if request.method == "POST":
        entered_code = request.POST.get('code', '').strip()
        if verification.code == entered_code:
            # Code matches! Proceed to final checkout
            request.session['checkout_verified'] = True
            verification.attempts = 0
            verification.code = None
            verification.save()
            return redirect('checkout_details')
        else:
            # Code mismatches
            verification.attempts += 1
            if verification.attempts >= 20:
                verification.blocked_until = timezone.now() + timezone.timedelta(minutes=10)
                verification.save()
                messages.error(request, "20 ta xato urinish tufayli 10 daqiqaga bloklandingiz!")
                return redirect('cart_view')
            else:
                verification.save()
                left_attempts = 20 - verification.attempts
                messages.error(request, f"Tasdiqlash kodi noto'g'ri! Qolgan urinishlar soni: {left_attempts}")
                
    return render(request, 'verify_otp.html', {
        'username': username,
        'attempts_left': 20 - verification.attempts
    })

# Final Checkout Info entry
def checkout_details(request):
    if not request.session.get('checkout_verified'):
        return redirect('cart_view')
        
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('products_view')
        
    name = request.session.get('checkout_name')
    username = request.session.get('checkout_username')
    
    if request.method == "POST":
        phone1 = request.POST.get('phone1', '').strip()
        phone2 = request.POST.get('phone2', '').strip()
        lat = request.POST.get('latitude')
        lon = request.POST.get('longitude')
        address_text = request.POST.get('address_text', '').strip()
        payment_method = request.POST.get('payment_method', 'cash')
        
        if not phone1 or not lat or not lon or not address_text:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring va xaritadan manzilni belgilang.")
            return render(request, 'checkout_info.html', {'name': name})
            
        # Get cart products to calculate total and construct order
        product_ids = [int(pid) for pid in cart.keys() if pid.isdigit()]
        products = Product.objects.filter(id__in=product_ids)
        product_map = {p.id: p for p in products}
        
        total_price = 0
        order_items_data = []
        for pid_str, qty in cart.items():
            pid = int(pid_str)
            if pid in product_map:
                prod = product_map[pid]
                item_total = prod.price * qty
                total_price += item_total
                order_items_data.append((prod, qty, prod.price))
                
        # Create Order
        order = Order.objects.create(
            full_name=name,
            telegram_username=username,
            phone1=phone1,
            phone2=phone2,
            location_lat=float(lat),
            location_lon=float(lon),
            address_text=address_text,
            payment_method=payment_method,
            total_price=total_price
        )
        
        # Create Order Items
        for prod, qty, price in order_items_data:
            OrderItem.objects.create(
                order=order,
                product=prod,
                quantity=qty,
                price=price
            )
            
        # Send Notification to Admin
        notify_admins_of_order(order)
            
        # Send Confirmation to Customer
        customer_chat_id = request.session.get('checkout_chat_id')
        if customer_chat_id:
            cust_msg = f"✅ <b>Buyurtmangiz qabul qilindi!</b>\n\nBuyurtma raqami: <code>#{order.order_number}</code>\nJami summa: <b>{total_price} UZS</b>\n\nAdminlarimiz tez orada siz bilan bog'lanishadi."
            send_telegram_msg(customer_chat_id, cust_msg)
            
        # Clear Cart & Verification Sessions
        request.session['cart'] = {}
        request.session['checkout_verified'] = False
        if 'checkout_name' in request.session: del request.session['checkout_name']
        if 'checkout_username' in request.session: del request.session['checkout_username']
        if 'checkout_chat_id' in request.session: del request.session['checkout_chat_id']
        request.session.modified = True
        
        return render(request, 'success.html', {'order_number': order.order_number})
        
    return render(request, 'checkout_info.html', {'name': name})

# Telegram Webhook endpoint
@csrf_exempt
def telegram_webhook(request):
    if request.method != "POST":
        return HttpResponse("Forbidden", status=403)

    try:
        update = json.loads(request.body)

        # 1. Handle Callback Query
        if 'callback_query' in update:
            callback_query = update['callback_query']
            callback_id = str(callback_query['id'])
            chat_id = str(callback_query['message']['chat']['id'])
            message_id = int(callback_query['message']['message_id'])
            data = callback_query.get('data', '').strip()

            user_state, _ = TelegramUserState.objects.get_or_create(chat_id=chat_id)

            # Reset block if time has passed
            if user_state.blocked_until and user_state.blocked_until <= timezone.now():
                user_state.blocked_until = None
                user_state.failed_login_attempts = 0
                user_state.save()

            if user_state.is_blocked():
                remaining = user_state.blocked_until - timezone.now()
                mins = int(remaining.total_seconds() // 60) + 1
                answer_callback_query(callback_id, f"Siz bloklangansiz. Qolgan vaqt: {mins} daqiqa.", show_alert=True)
                return HttpResponse("OK")

            # View Product details
            if data.startswith('view_prod:'):
                prod_id = int(dat





















































































































































































            elif data.startswith('admin_approve_order:'):
                order_id = int(data.split(':')[1])
                try:
                    order = Order.objects.get(id=order_id)
                    if order.status == 'confirmed':
                        answer_callback_query(callback_id, "Allaqachon qabul qilingan!", show_alert=True)
                    elif order.status == 'rejected':
                        answer_callback_query(callback_id, "Allaqachon rad etilgan!", show_alert=True)
                    else:
                        order.status = 'confirmed'
                        order.save()

                        customer = TelegramUser.objects.filter(username=order.telegram_username.lower()).first()
                        if customer:
                            msg = f"🚀 <b>Buyurtmangiz tasdiqlandi! Raqami: #{order.order_number}</b>\nSmartBook do'konidan xarid qilganingiz uchun rahmat!"
                            send_telegram_msg(customer.chat_id, msg)

                        answer_callback_query(callback_id, "Buyurtma qabul qilindi!")
                        edit_telegram_reply_markup(chat_id, message_id, None)

                        orig_text = callback_query['message'].get('text', '')
                        if not orig_text and 'caption' in callback_query['message']:
                            orig_text = callback_query['message']['caption']

                        updated_text = orig_text + "\n\n✅ <b>QABUL QILINGAN</b>"
                        edit_telegram_message(chat_id, message_id, updated_text)
                except Order.DoesNotExist:
                    answer_callback_query(callback_id, "Buyurtma topilmadi!", show_alert=True)

            # Admin rejects order in bot
            elif data.startswith('admin_reject_order:'):
                order_id = int(data.split(':')[1])
                try:
                    order = Order.objects.get(id=order_id)
                    if order.status == 'confirmed':
                        answer_callback_query(callback_id, "Allaqachon qabul qilingan!", show_alert=True)
                    elif order.status == 'rejected':
                        answer_callback_query(callback_id, "Allaqachon rad etilgan!", show_alert=True)
                    else:
                        order.status = 'rejected'
                        order.save()

                        customer = TelegramUser.objects.filter(username=order.telegram_username.lower()).first()
                        if customer:
                            msg = f"⚠️ <b>Buyurtmangiz #{order.order_number} rad etildi.</b>"
                            send_telegram_msg(customer.chat_id, msg)

                        answer_callback_query(callback_id, "Buyurtma rad etildi!")
                        edit_telegram_reply_markup(chat_id, message_id, None)

                        orig_text = callback_query['message'].get('text', '')
































































































































































































































































































































































































































































































































































































































# Admin Panel Views
@admin_login_required
def admin_dashboard(request):
    banners_count = Banner.objects.count()
    categories_count = Category.objects.count()
    products_count = Product.objects.count()
    orders_count = Order.objects.count()
    pending_orders = Order.objects.filter(status=Order.STATUS_PENDING).count()
    
    return render(request, 'admin/dashboard.html', {
        'banners_count': banners_count,
        'categories_count': categories_count,
        'products_count': products_count,
        'orders_count': orders_count,
        'pending_orders': pending_orders,
    })

# Admin Banner management
@admin_login_required
def admin_banners(request):
    if request.method == "POST":
        title = request.POST.get('title', '').strip()
        image = request.FILES.get('image')
        is_active = request.POST.get('is_active') == 'on'
        
        if image:
            Banner.objects.create(title=title, image=image, is_active=is_active)
            messages.success(request, "Banner muvaffaqiyatli qo'shildi.")
        else:
            messages.error(request, "Iltimos, rasm yuklang.")
        return redirect('admin_banners')
        
    banners = Banner.objects.all()
    return render(request, 'admin/banners.html', {'banners': banners})

@admin_login_required
def delete_banner(request, pk):
    banner = get_object_or_404(Banner, pk=pk)
    banner.delete()
    messages.success(request, "Banner o'chirib tashlandi.")
    return redirect('admin_banners')

# Admin Category management
@admin_login_required
def admin_categories(request):
    if request.method == "POST":
        name_uz = request.POST.get('name_uz', '').strip()
        name_ru = request.POST.get('name_ru', '').strip()
        
        if name_uz and name_ru:
            Category.objects.create(name_uz=name_uz, name_ru=name_ru)
            messages.success(request, "Kategoriya muvaffaqiyatli qo'shildi.")
        else:
            messages.error(request, "Barcha maydonlarni to'ldiring.")
        return redirect('admin_categories')
        
    categories = Category.objects.all()
    return render(request, 'admin/categories.html', {'categories': categories})

@admin_login_required
def edit_category(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        name_uz = request.POST.get('name_uz', '').strip()
        name_ru = request.POST.get('name_ru', '').strip()
        if name_uz and name_ru:
            category.name_uz = name_uz
            category.name_ru = name_ru
            category.save()
            messages.success(request, "Kategoriya yangilandi.")
            return redirect('admin_categories')
        else:
            messages.error(request, "Barcha maydonlarni to'ldiring.")
    return render(request, 'admin/edit_category.html', {'category': category})

@admin_login_required
def delete_category(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.delete()
    messages.success(request, "Kategoriya o'chirib yuborildi.")
    return redirect('admin_categories')

# Admin Product management
@admin_login_required
def admin_products(request):
    if request.method == "POST":
        name_uz = request.POST.get('name_uz', '').strip()
        name_ru = request.POST.get('name_ru', '').strip()
        category_id = request.POST.get('category')
        price = request.POST.get('price')
        image = request.FILES.get('image')
        desc_uz = request.POST.get('description_uz', '').strip()
        desc_ru = request.POST.get('description_ru', '').strip()
        is_sale = request.POST.get('is_sale') == 'on'
        
        category = get_object_or_404(Category, id=category_id)
        if name_uz and name_ru and price and image:
            Product.objects.create(
                category=category,
                name_uz=name_uz,
                name_ru=name_ru,
                price=price,
                image=image,
                description_uz=desc_uz,
                description_ru=desc_ru,
                is_sale=is_sale
            )
            messages.success(request, "Mahsulot qo'shildi.")
        else:
            messages.error(request, "Barcha majburiy maydonlarni to'ldiring.")
        return redirect('admin_products')
        
    products = Product.objects.all().order_by('-id')
    categories = Category.objects.all()
    return render(request, 'admin/products.html', {
        'products': products,
        'categories': categories
    })

@admin_login_required
def edit_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        name_uz = request.POST.get('name_uz', '').strip()
        name_ru = request.POST.get('name_ru', '').strip()
        category_id = request.POST.get('category')
        price = request.POST.get('price')
        image = request.FILES.get('image')
        desc_uz = request.POST.get('description_uz', '').strip()
        desc_ru = request.POST.get('description_ru', '').strip()
        is_sale = request.POST.get('is_sale') == 'on'
        
        category = get_object_or_404(Category, id=category_id)
        if name_uz and name_ru and price:
            product.category = category
            product.name_uz = name_uz
            product.name_ru = name_ru
            product.price = price
            product.description_uz = desc_uz
            product.description_ru = desc_ru
            product.is_sale = is_sale
            if image:
                product.image = image
            product.save()
            messages.success(request, "Mahsulot tahrirlandi.")
            return redirect('admin_products')
        else:
            messages.error(request, "Majburiy maydonlar to'ldirilmagan.")
            
    categories = Category.objects.all()
    return render(request, 'admin/edit_product.html', {
        'product': product,
        'categories': categories
    })

@admin_login_required
def delete_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.delete()
    messages.success(request, "Mahsulot o'chirib yuborildi.")
    return redirect('admin_products')

# Admin Order management
@admin_login_required
def admin_orders(request):
    orders = Order.objects.all().prefetch_related('items__product').order_by('-id')
    return render(request, 'admin/orders.html', {'orders': orders})

@admin_login_required
def approve_order(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if order.status == Order.STATUS_CONFIRMED:
        messages.info(request, "Bu buyurtma allaqachon qabul qilingan!")
        return redirect('admin_orders')
    elif order.status == Order.STATUS_REJECTED:
        messages.info(request, "Bu buyurtma allaqachon rad etilgan!")
        return redirect('admin_orders')

    order.status = Order.STATUS_CONFIRMED
    order.save()
    
    # Send telegram message to user
    tg_user = TelegramUser.objects.filter(username=order.telegram_username.lower()).first()
    if tg_user:
        msg = "🚀 <b>Buyurtmangiz tasdiqlandi, tez orada sizga aloqaga chiqishadi.</b>\nSmartBook do'konidan xarid qilganingiz uchun rahmat!"
        send_telegram_msg(tg_user.chat_id, msg)
        messages.success(request, "Buyurtma tasdiqlandi va mijozga xabar yuborildi.")
    else:
        messages.warning(request, "Buyurtma tasdiqlandi, lekin foydalanuvchining chat_id topilmadi (Telegram xabar yuborilmadi).")
        
    return redirect('admin_orders')

@admin_login_required
def reject_order(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if order.status == Order.STATUS_CONFIRMED:
        messages.info(request, "Bu buyurtma allaqachon qabul qilingan!")
        return redirect('admin_orders')
    elif order.status == Order.STATUS_REJECTED:
        messages.info(request, "Bu buyurtma allaqachon rad etilgan!")
        return redirect('admin_orders')

    order.status = Order.STATUS_REJECTED
    order.save()
    
    # Send telegram message to user
    tg_user = TelegramUser.objects.filter(username=order.telegram_username.lower()).first()
    if tg_user:
        msg = "⚠️ <b>Buyurtmangiz ma'lum sabablarga ko'ra rad etildi.</b>"
        send_telegram_msg(tg_user.chat_id, msg)
        messages.success(request, "Buyurtma rad etildi va mijozga xabar yuborildi.")
    else:
        messages.warning(request, "Buyurtma rad etildi, lekin foydalanuvchining chat_id topilmadi (Telegram xabar yuborilmadi).")
        
    return redirect('admin_orders')

@admin_login_required
def delete_order(request, pk):
    order = get_object_or_404(Order, pk=pk)
    order.delete()
    messages.success(request, "Buyurtma o'chirib tashlandi.")
    return redirect('admin_orders')
