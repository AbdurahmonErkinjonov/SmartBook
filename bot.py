import os
import sys
import uuid
import logging
import asyncio
import django
import ssl

# Comprehensive SSL disable for Windows (must be done before any imports)
os.environ['PYTHONHTTPSVERIFY'] = '0'
os.environ['SSL_CERT_FILE'] = ''
os.environ['REQUESTS_CA_BUNDLE'] = ''

# Patch SSL module at multiple levels
ssl._create_default_https_context = ssl._create_unverified_context
ssl._create_unverified_context = ssl._create_unverified_context

# Also patch the ssl module's create_default_context function
original_create_default_context = ssl.create_default_context
def patched_create_default_context(*args, **kwargs):
    # Remove cafile and capath if provided to force SSL verification disable
    kwargs.pop('cafile', None)
    kwargs.pop('capath', None)
    kwargs.pop('cadata', None)
    ctx = original_create_default_context(*args, **kwargs)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx
ssl.create_default_context = patched_create_default_context

# Setup Django environment
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings
from django.db import close_old_connections
from asgiref.sync import sync_to_async
from shop.models import Category, Product, TelegramUser, TelegramCartItem, Order, OrderItem, TelegramUserState, Banner, AdminAccessRequest

# Import Aiogram 3
from aiogram import Bot, Dispatcher, Router, F
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardRemove, FSInputFile
)

# Initialize Bot and Dispatcher
bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# State Definitions
class CheckoutStates(StatesGroup):
    waiting_qty = State()
    waiting_name = State()
    waiting_phone = State()
    waiting_payment = State()
    waiting_confirm = State()

class AdminStates(StatesGroup):
    waiting_login = State()
    waiting_password = State()
    add_cat_uz = State()
    add_cat_ru = State()
    add_prod_name_uz = State()
    add_prod_name_ru = State()
    add_prod_price = State()
    add_prod_desc_uz = State()
    add_prod_desc_ru = State()
    add_prod_image = State()
    add_banner_title = State()
    add_banner_image = State()

# Keyboard Helpers
def get_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Savatim"), KeyboardButton(text="Kategoriyalar"), KeyboardButton(text="Mahsulotlar")]
        ],
        resize_keyboard=True
    )

def get_admin_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Barcha buyurtmalar"), KeyboardButton(text="Qabul qilinmagan buyurtmalar")],
            [KeyboardButton(text="Rad etilgan buyurtmalar"), KeyboardButton(text="Qabul qilingan buyurtmalar")],
            [KeyboardButton(text="Kategoriya qo'shish"), KeyboardButton(text="Mahsulot qo'shish"), KeyboardButton(text="Banner qo'shish")],
            [KeyboardButton(text="Chiqish (Logout)")]
        ],
        resize_keyboard=True
    )

# Async Admin Order Notification Helper
async def notify_admins_of_order_async(order):
    items = await sync_to_async(list)(order.items.all().select_related('product'))
    items_str = ""
    for idx, item in enumerate(items, 1):
        prod_name = item.product.name_uz if item.product else "O'chirilgan mahsulot"
        items_str += f"{idx}. {prod_name} - {item.quantity} x {item.price} = {item.quantity*item.price} UZS\n"
        
    payment_txt = "Naqd" if order.payment_method == 'cash' else "Karta"
    
    admin_msg = (
        f"🛍 <b>YANGI BUYURTMA #{order.order_number}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Mijoz:</b> {order.full_name} (@{order.telegram_username})\n"
        f"📞 <b>Telefon:</b> {order.phone1}\n"
        f"💳 <b>To'lov:</b> {payment_txt}\n"
        f"📍 <b>Manzil:</b> {order.address_text}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Mahsulotlar:</b>\n{items_str}"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>Jami Summa:</b> {order.total_price} UZS"
    )
    
    reply_markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Qabul qilish", callback_data=f"admin_approve_order:{order.id}"),
            InlineKeyboardButton(text="Rad etish", callback_data=f"admin_reject_order:{order.id}")
        ]
    ])
    
    main_admin_id = getattr(settings, 'ADMIN_TELEGRAM_ID', '')
    if main_admin_id:
        try:
            await bot.send_message(chat_id=main_admin_id, text=admin_msg, reply_markup=reply_markup, parse_mode="HTML")
        except Exception as e:
            logging.error(f"Error notifying main admin: {e}")
            
    admins = await sync_to_async(list)(TelegramUserState.objects.filter(admin_logged_in=True))
    for admin in admins:
        if str(admin.chat_id) != str(main_admin_id):
            try:
                await bot.send_message(chat_id=admin.chat_id, text=admin_msg, reply_markup=reply_markup, parse_mode="HTML")
            except Exception:
                pass

# Middleware/Hook to close database connections
@dp.update.outer_middleware()
async def db_connection_middleware(handler, event, data):
    close_old_connections()
    try:
        return await handler(event, data)
    finally:
        close_old_connections()

# --- HANDLERS ---

# Start Command
@dp.message(F.text.startswith("/start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    chat_id = str(message.chat.id)
    username = message.from_user.username
    first_name = message.from_user.first_name or "Mijoz"
    
    if username:
        clean_username = username.lower().strip()
        await sync_to_async(TelegramUser.objects.update_or_create)(
            username=clean_username,
            defaults={'chat_id': chat_id}
        )
        
    await sync_to_async(TelegramUserState.objects.update_or_create)(
        chat_id=chat_id,
        defaults={'state': 'start'}
    )
    
    reply = (
        f"👋 <b>Assalomu alaykum, {first_name}!</b>\n\n"
        f"SmartBook do'konimiz botiga xush kelibsiz.\n"
        f"Quyidagi tugmalardan birini tanlang:"
    )
    await message.answer(reply, reply_markup=get_main_keyboard(), parse_mode="HTML")

# Admin Login Start Command 
@dp.message(F.text == "/smart723BOOK1616")
async def cmd_admin(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    user_state, _ = await sync_to_async(TelegramUserState.objects.get_or_create)(chat_id=chat_id)
    
    from django.utils import timezone
    if user_state.blocked_until and user_state.blocked_until > timezone.now():
        remaining = user_state.blocked_until - timezone.now()
        mins = int(remaining.total_seconds() // 60) + 1
        await message.answer(f"🔒 Ko'p marotaba xato kiritish tufayli bloklangansiz. Iltimos, {mins} daqiqadan so'ng urinib ko'ring.")
        return
        
    if user_state.admin_logged_in:
        await message.answer("Siz allaqachon admin panelsiz.", reply_markup=get_admin_keyboard())
    else:
        await state.set_state(AdminStates.waiting_login)
        await message.answer("Kirish uchun loginni kiriting:", reply_markup=ReplyKeyboardRemove())

# Admin Login - Username input
@dp.message(AdminStates.waiting_login)
async def admin_login_process(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    login = message.text.strip()
    user_state, _ = await sync_to_async(TelegramUserState.objects.get_or_create)(chat_id=chat_id)
    
    if login == 'smartbook.team':
        await state.set_state(AdminStates.waiting_password)
        await message.answer("Parolni kiriting:")
    else:
        user_state.failed_login_attempts += 1
        if user_state.failed_login_attempts >= 15:
            from django.utils import timezone
            user_state.blocked_until = timezone.now() + timezone.timedelta(minutes=15)
            await sync_to_async(user_state.save)()
            await state.clear()
            await message.answer("Ko'p marotaba xato kiritildi. Siz 15 daqiqaga bloklandingiz.", reply_markup=get_main_keyboard())
        else:
            await sync_to_async(user_state.save)()
            left = 15 - user_state.failed_login_attempts
            await message.answer(f"Login noto'g'ri. Qolgan urinishlar soni: {left}. Loginni qaytadan kiriting:")

# Admin Login - Password input
@dp.message(AdminStates.waiting_password)
async def admin_password_process(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    password = message.text.strip()
    user_state, _ = await sync_to_async(TelegramUserState.objects.get_or_create)(chat_id=chat_id)
    
    if password == 'smartbook.team':
        user_state.admin_logged_in = True
        user_state.failed_login_attempts = 0
        user_state.state = 'admin_dashboard'
        await sync_to_async(user_state.save)()
        await state.clear()
        await message.answer("🎉 Admin panelga xush kelibsiz!", reply_markup=get_admin_keyboard())
    else:
        user_state.failed_login_attempts += 1
        if user_state.failed_login_attempts >= 15:
            from django.utils import timezone
            user_state.blocked_until = timezone.now() + timezone.timedelta(minutes=15)
            await sync_to_async(user_state.save)()
            await state.clear()
            await message.answer("Ko'p marotaba xato kiritildi. Siz 15 daqiqaga bloklandingiz.", reply_markup=get_main_keyboard())
        else:
            await sync_to_async(user_state.save)()
            left = 15 - user_state.failed_login_attempts
            await message.answer(f"Parol noto'g'ri. Qolgan urinishlar soni: {left}. Parolni qaytadan kiriting:")

# --- USER NAVIGATION & SHOPPING ---

# Cart Button
@dp.message(F.text == "Savatim")
async def view_cart(message: Message):
    chat_id = str(message.chat.id)
    cart_items = await sync_to_async(list)(
        TelegramCartItem.objects.filter(chat_id=chat_id).select_related('product')
    )
    if not cart_items:
        await message.answer("Savatingiz bo'sh. Savatga mahsulot qo'shish uchun 'Mahsulotlar' bo'limiga kiring.", reply_markup=get_main_keyboard())
        return
        
    lines = []
    total_price = 0
    for idx, item in enumerate(cart_items, 1):
        item_total = item.product.price * item.quantity
        total_price += item_total
        lines.append(f"{idx}. {item.product.name_uz} - {item.quantity} x {item.product.price} = {item_total} UZS")
        
    cart_txt = "🛒 <b>Savatchadagi mahsulotlar:</b>\n\n"
    cart_txt += "\n".join(lines)
    cart_txt += f"\n\n💰 <b>Jami summa:</b> {total_price} UZS"
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🛍 Buyurtma berish", callback_data="cart_order"),
            InlineKeyboardButton(text="❌ Mahsulot o'chirish", callback_data="cart_remove_select")
        ]
    ])
    await message.answer(cart_txt, reply_markup=kb, parse_mode="HTML")

# Categories Button
@dp.message(F.text == "Kategoriyalar")
async def view_categories(message: Message):
    categories = await sync_to_async(list)(Category.objects.all())
    if not categories:
        await message.answer("Kategoriyalar mavjud emas.", reply_markup=get_main_keyboard())
        return
        
    buttons = []
    row = []
    for cat in categories:
        row.append(KeyboardButton(text=cat.name_uz))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([KeyboardButton(text="🏠 Asosiy menyu")])
    
    kb = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    await message.answer("Kategoriyalardan birini tanlang:", reply_markup=kb)

# Products Button
@dp.message(F.text == "Mahsulotlar")
async def view_products(message: Message):
    products = await sync_to_async(list)(Product.objects.all())
    if not products:
        await message.answer("Mahsulotlar mavjud emas.", reply_markup=get_main_keyboard())
        return
        
    buttons = []
    for prod in products:
        buttons.append([InlineKeyboardButton(text=prod.name_uz, callback_data=f"view_prod:{prod.id}")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer("Mavjud mahsulotlar:", reply_markup=kb)

# Asosiy Menyu Button
@dp.message(F.text == "🏠 Asosiy menyu")
async def go_home(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Asosiy menyu:", reply_markup=get_main_keyboard())

# --- USER CALLBACKS ---

# Product Details
@dp.callback_query(F.data.startswith("view_prod:"))
async def cb_view_prod(callback: CallbackQuery):
    prod_id = int(callback.data.split(":")[1])
    product = await sync_to_async(Product.objects.filter(id=prod_id).first)()
    if not product:
        await callback.answer("Mahsulot topilmadi!", show_alert=True)
        return
        
    caption = (
        f"📚 <b>{product.name_uz}</b>\n\n"
        f"💵 <b>Narxi:</b> {product.price} UZS\n"
        f"📝 <b>Tavsif:</b> {product.description_uz}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🛒 Savatga qo'shish", callback_data=f"add_to_cart:{product.id}"),
            InlineKeyboardButton(text="⚡ Hozir buyurtma qilish", callback_data=f"buy_now:{product.id}")
        ]
    ])
    
    if product.image and os.path.exists(product.image.path):
        photo = FSInputFile(product.image.path)
        await callback.message.answer_photo(photo, caption=caption, reply_markup=kb, parse_mode="HTML")
    else:
        await callback.message.answer(caption, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

# Add to Cart
@dp.callback_query(F.data.startswith("add_to_cart:"))
async def cb_add_to_cart(callback: CallbackQuery):
    chat_id = str(callback.message.chat.id)
    prod_id = int(callback.data.split(":")[1])
    product = await sync_to_async(Product.objects.filter(id=prod_id).first)()
    if not product:
        await callback.answer("Mahsulot topilmadi!", show_alert=True)
        return
        
    cart_item, created = await sync_to_async(TelegramCartItem.objects.get_or_create)(chat_id=chat_id, product=product)
    if not created:
        cart_item.quantity += 1
        await sync_to_async(cart_item.save)()
        
    await callback.answer("Savatga qo'shildi!")

# Buy Now (Single Product)
@dp.callback_query(F.data.startswith("buy_now:"))
async def cb_buy_now(callback: CallbackQuery, state: FSMContext):
    prod_id = int(callback.data.split(":")[1])
    product = await sync_to_async(Product.objects.filter(id=prod_id).first)()
    if not product:
        await callback.answer("Mahsulot topilmadi!", show_alert=True)
        return
        
    await state.set_state(CheckoutStates.waiting_qty)
    await state.update_data(checkout_product_id=product.id)
    await callback.message.answer("Nechta xarid qilmoqchisiz? Sonini kiriting:", reply_markup=ReplyKeyboardRemove())
    await callback.answer()

# Checkout Cart
@dp.callback_query(F.data == "cart_order")
async def cb_cart_order(callback: CallbackQuery, state: FSMContext):
    chat_id = str(callback.message.chat.id)
    cart_items = await sync_to_async(list)(TelegramCartItem.objects.filter(chat_id=chat_id))
    if not cart_items:
        await callback.answer("Savatingiz bo'sh!", show_alert=True)
        return
        
    await state.set_state(CheckoutStates.waiting_name)
    await state.update_data(checkout_product_id=None)
    await callback.message.answer("Iltimos, ismingizni kiriting:", reply_markup=ReplyKeyboardRemove())
    await callback.answer()

# Cart Product Remove Select List
@dp.callback_query(F.data == "cart_remove_select")
async def cb_cart_remove_select(callback: CallbackQuery):
    chat_id = str(callback.message.chat.id)
    cart_items = await sync_to_async(list)(
        TelegramCartItem.objects.filter(chat_id=chat_id).select_related('product')
    )
    if not cart_items:
        await callback.answer("Savatingiz bo'sh!", show_alert=True)
        return
        
    buttons = []
    for item in cart_items:
        buttons.append([InlineKeyboardButton(text=f"❌ {item.product.name_uz}", callback_data=f"remove_cart_prod:{item.product.id}")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback.message.answer("Qaysi mahsulotni ochirmoqchisiz savatchadan?", reply_markup=kb)
    await callback.answer()

# Remove specific product
@dp.callback_query(F.data.startswith("remove_cart_prod:"))
async def cb_remove_cart_prod(callback: CallbackQuery):
    chat_id = str(callback.message.chat.id)
    prod_id = int(callback.data.split(":")[1])
    await sync_to_async(TelegramCartItem.objects.filter(chat_id=chat_id, product_id=prod_id).delete)()
    await callback.message.edit_text("Mahsulot ochirildi")
    await callback.answer("Mahsulot ochirildi")

# Set Payment Method in Checkout
@dp.callback_query(F.data.startswith("pay_method:"))
async def cb_pay_method(callback: CallbackQuery, state: FSMContext):
    method = callback.data.split(":")[1]
    await state.update_data(checkout_payment=method)
    data = await state.get_data()
    chat_id = str(callback.message.chat.id)
    
    confirm_txt = "<b>Buyurtma tafsilotlari:</b>\n\n"
    total_sum = 0
    
    prod_id = data.get("checkout_product_id")
    if prod_id:
        product = await sync_to_async(Product.objects.get)(id=prod_id)
        qty = data.get("checkout_qty", 1)
        total_sum = product.price * qty
        confirm_txt += f"📦 <b>Mahsulot:</b> {product.name_uz}\n"
        confirm_txt += f"🔢 <b>Soni:</b> {qty} ta\n"
    else:
        cart_items = await sync_to_async(list)(
            TelegramCartItem.objects.filter(chat_id=chat_id).select_related('product')
        )
        confirm_txt += "📦 <b>Mahsulotlar:</b>\n"
        for item in cart_items:
            item_total = item.product.price * item.quantity
            total_sum += item_total
            confirm_txt += f"- {item.product.name_uz} ({item.quantity} ta) - {item_total} UZS\n"
            
    payment_name = "Naqd" if method == "cash" else "Karta"
    confirm_txt += (
        f"💳 <b>To'lov turi:</b> {payment_name}\n"
        f"👤 <b>Ismingiz:</b> {data.get('checkout_name')}\n"
        f"📞 <b>Telefoningiz:</b> {data.get('checkout_phone')}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>Jami Summa:</b> {total_sum} UZS"
    )
    
    confirm_kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Tasdiqlash"), KeyboardButton(text="Bekor qilish")]
        ],
        resize_keyboard=True
    )
    await state.set_state(CheckoutStates.waiting_confirm)
    await callback.message.answer(confirm_txt, reply_markup=confirm_kb, parse_mode="HTML")
    await callback.answer()

# --- CHECKOUT STATE MACHINE ---

# Waiting for Quantity
@dp.message(CheckoutStates.waiting_qty)
async def checkout_qty_process(message: Message, state: FSMContext):
    try:
        qty = int(message.text.strip())
        if qty < 1: raise ValueError
        await state.update_data(checkout_qty=qty)
        await state.set_state(CheckoutStates.waiting_name)
        await message.answer("Iltimos, ismingizni kiriting:")
    except ValueError:
        await message.answer("❌ Noto'g'ri miqdor. Iltimos, musbat butun son kiriting (masalan, 2):")

# Waiting for Name
@dp.message(CheckoutStates.waiting_name)
async def checkout_name_process(message: Message, state: FSMContext):
    name = message.text.strip()
    await state.update_data(checkout_name=name)
    await state.set_state(CheckoutStates.waiting_phone)
    await message.answer("Iltimos, telefon raqamingizni kiriting (masalan: +998901234567):")

# Waiting for Phone
@dp.message(CheckoutStates.waiting_phone)
async def checkout_phone_process(message: Message, state: FSMContext):
    phone = message.text.strip()
    await state.update_data(checkout_phone=phone)
    await state.set_state(CheckoutStates.waiting_payment)
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💵 Naqd pul", callback_data="pay_method:cash"),
            InlineKeyboardButton(text="💳 Karta orqali", callback_data="pay_method:card")
        ]
    ])
    await message.answer("To'lov usulini tanlang:", reply_markup=kb)

# Waiting for Confirm
@dp.message(CheckoutStates.waiting_confirm)
async def checkout_confirm_process(message: Message, state: FSMContext):
    text = message.text.strip()
    chat_id = str(message.chat.id)
    username = message.from_user.username
    
    if text == "Tasdiqlash":
        data = await state.get_data()
        total_price = 0
        order_items_data = []
        
        prod_id = data.get("checkout_product_id")
        if prod_id:
            prod = await sync_to_async(Product.objects.get)(id=prod_id)
            qty = data.get("checkout_qty", 1)
            total_price = prod.price * qty
            order_items_data.append((prod, qty, prod.price))
        else:
            cart_items = await sync_to_async(list)(
                TelegramCartItem.objects.filter(chat_id=chat_id).select_related('product')
            )
            for item in cart_items:
                item_total = item.product.price * item.quantity
                total_price += item_total
                order_items_data.append((item.product, item.quantity, item.product.price))
                
        # Create order in Django
        order = await sync_to_async(Order.objects.create)(
            full_name=data.get("checkout_name"),
            telegram_username=username or f"chat_{chat_id}",
            phone1=data.get("checkout_phone"),
            address_text="Telegram orqali buyurtma qilingan",
            payment_method=data.get("checkout_payment", "cash"),
            total_price=total_price
        )
        
        for prod, qty, price in order_items_data:
            await sync_to_async(OrderItem.objects.create)(
                order=order,
                product=prod,
                quantity=qty,
                price=price
            )
            
        if not prod_id:
            await sync_to_async(TelegramCartItem.objects.filter(chat_id=chat_id).delete)()
            
        await state.clear()
        await message.answer("Buyurtmangiz qabul qilindi, birozdan keyin adminlar sizga aloqaga chiqishadi", reply_markup=get_main_keyboard())
        
        await notify_admins_of_order_async(order)
        
    elif text == "Bekor qilish":
        await state.clear()
        await message.answer("Buyurtma bekor qilindi.", reply_markup=get_main_keyboard())
    else:
        await message.answer("Iltimos, pastdagi tugmalardan foydalaning (Tasdiqlash yoki Bekor qilish):")

# --- ADMIN PANEL AND COMMANDS ---

# CALLBACKS FOR ADMIN ACCESS REQUEST
@dp.callback_query(F.data.startswith("admin_allow_access:"))
async def cb_admin_allow_access(callback: CallbackQuery):
    req_id = callback.data.split(":")[1]
    try:
        access_req = await sync_to_async(AdminAccessRequest.objects.get)(id=req_id)
        access_req.status = AdminAccessRequest.STATUS_APPROVED
        await sync_to_async(access_req.save)()
        
        await callback.answer("Ruxsat berildi!")
        
        orig_text = callback.message.text or ""
        updated_text = orig_text + "\n\n✅ <b>RUXSAT BERILDI</b>"
        await callback.message.edit_text(updated_text, reply_markup=None, parse_mode="HTML")
    except Exception:
        await callback.answer("Xatolik: So'rov topilmadi!", show_alert=True)

@dp.callback_query(F.data.startswith("admin_deny_access:"))
async def cb_admin_deny_access(callback: CallbackQuery):
    req_id = callback.data.split(":")[1]
    try:
        access_req = await sync_to_async(AdminAccessRequest.objects.get)(id=req_id)
        access_req.status = AdminAccessRequest.STATUS_REJECTED
        await sync_to_async(access_req.save)()
        
        await callback.answer("Rad etildi!")
        
        orig_text = callback.message.text or ""
        updated_text = orig_text + "\n\n❌ <b>RAD ETILDI (30 daqiqa blok)</b>"
        await callback.message.edit_text(updated_text, reply_markup=None, parse_mode="HTML")
    except Exception:
        await callback.answer("Xatolik: So'rov topilmadi!", show_alert=True)

# Admin Orders Callback Queries
@dp.callback_query(F.data.startswith("admin_view_order:"))
async def cb_admin_view_order(callback: CallbackQuery):
    chat_id = str(callback.message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        await callback.answer("Admin huquqi yo'q!", show_alert=True)
        return
        
    order_id = int(callback.data.split(":")[1])
    try:
        order = await sync_to_async(Order.objects.get)(id=order_id)
        items = await sync_to_async(list)(order.items.all().select_related('product'))
        items_str = ""
        for idx, item in enumerate(items, 1):
            prod_name = item.product.name_uz if item.product else "O'chirilgan mahsulot"
            items_str += f"{idx}. {prod_name} - {item.quantity} x {item.price} = {item.quantity*item.price} UZS\n"
            
        payment_txt = "Naqd" if order.payment_method == 'cash' else "Karta"
        status_emoji = "⏳"
        if order.status == 'confirmed': status_emoji = "✅"
        elif order.status == 'rejected': status_emoji = "❌"
        
        status_text = order.get_status_display()
        
        details = (
            f"🛍 <b>Buyurtma #{order.order_number}</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Mijoz:</b> {order.full_name} (@{order.telegram_username})\n"
            f"📞 <b>Telefon:</b> {order.phone1}\n"
            f"💳 <b>To'lov:</b> {payment_txt}\n"
            f"📍 <b>Manzil:</b> {order.address_text}\n"
            f"Holati: {status_emoji} {status_text}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📦 <b>Mahsulotlar:</b>\n{items_str}"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"💰 <b>Jami Summa:</b> {order.total_price} UZS"
        )
        
        kb = None
        if order.status == 'pending':
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="Qabul qilish", callback_data=f"admin_approve_order:{order.id}"),
                    InlineKeyboardButton(text="Rad etish", callback_data=f"admin_reject_order:{order.id}")
                ]
            ])
        await callback.message.answer(details, reply_markup=kb, parse_mode="HTML")
        await callback.answer()
    except Exception:
        await callback.answer("Buyurtma topilmadi!", show_alert=True)

@dp.callback_query(F.data.startswith("admin_approve_order:"))
async def cb_admin_approve_order(callback: CallbackQuery):
    chat_id = str(callback.message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        await callback.answer("Admin huquqi yo'q!", show_alert=True)
        return
        
    order_id = int(callback.data.split(":")[1])
    try:
        order = await sync_to_async(Order.objects.get)(id=order_id)
        if order.status == 'confirmed':
            await callback.answer("Allaqachon qabul qilingan!", show_alert=True)
            return
        elif order.status == 'rejected':
            await callback.answer("Allaqachon rad etilgan!", show_alert=True)
            return
            
        order.status = 'confirmed'
        await sync_to_async(order.save)()
        
        customer = await sync_to_async(TelegramUser.objects.filter(username=order.telegram_username.lower()).first)()
        if customer:
            try:
                msg = f"🚀 <b>Buyurtmangiz tasdiqlandi! Raqami: #{order.order_number}</b>\nSmartBook do'konidan xarid qilganingiz uchun rahmat!"
                await bot.send_message(chat_id=customer.chat_id, text=msg, parse_mode="HTML")
            except Exception:
                pass
                
        await callback.answer("Buyurtma qabul qilindi!")
        
        orig_text = callback.message.text or ""
        updated_text = orig_text + "\n\n✅ <b>QABUL QILINGAN</b>"
        await callback.message.edit_text(updated_text, reply_markup=None, parse_mode="HTML")
    except Exception:
        await callback.answer("Buyurtma topilmadi!", show_alert=True)

@dp.callback_query(F.data.startswith("admin_reject_order:"))
async def cb_admin_reject_order(callback: CallbackQuery):
    chat_id = str(callback.message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        await callback.answer("Admin huquqi yo'q!", show_alert=True)
        return
        
    order_id = int(callback.data.split(":")[1])
    try:
        order = await sync_to_async(Order.objects.get)(id=order_id)
        if order.status == 'confirmed':
            await callback.answer("Allaqachon qabul qilingan!", show_alert=True)
            return
        elif order.status == 'rejected':
            await callback.answer("Allaqachon rad etilgan!", show_alert=True)
            return
            
        order.status = 'rejected'
        await sync_to_async(order.save)()
        
        customer = await sync_to_async(TelegramUser.objects.filter(username=order.telegram_username.lower()).first)()
        if customer:
            try:
                msg = f"⚠️ <b>Buyurtmangiz #{order.order_number} rad etildi.</b>"
                await bot.send_message(chat_id=customer.chat_id, text=msg, parse_mode="HTML")
            except Exception:
                pass
                
        await callback.answer("Buyurtma rad etildi!")
        
        orig_text = callback.message.text or ""
        updated_text = orig_text + "\n\n❌ <b>RAD ETILGAN</b>"
        await callback.message.edit_text(updated_text, reply_markup=None, parse_mode="HTML")
    except Exception:
        await callback.answer("Buyurtma topilmadi!", show_alert=True)

# Admin panel lists
@dp.message(F.text == "Barcha buyurtmalar")
async def admin_all_orders(message: Message):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    orders = await sync_to_async(list)(Order.objects.all().order_by('-id')[:10])
    if not orders:
        await message.answer("Buyurtmalar topilmadi.", reply_markup=get_admin_keyboard())
    else:
        buttons = []
        for order in orders:
            buttons.append([InlineKeyboardButton(text=f"Order #{order.order_number} ({order.full_name})", callback_data=f"admin_view_order:{order.id}")])
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
        await message.answer("So'nggi 10 ta buyurtma:", reply_markup=kb)

@dp.message(F.text == "Qabul qilinmagan buyurtmalar")
async def admin_pending_orders(message: Message):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    orders = await sync_to_async(list)(Order.objects.filter(status='pending').order_by('-id')[:15])
    if not orders:
        await message.answer("Kutilayotgan buyurtmalar yo'q.", reply_markup=get_admin_keyboard())
    else:
        buttons = []
        for order in orders:
            buttons.append([InlineKeyboardButton(text=f"Order #{order.order_number} ({order.full_name})", callback_data=f"admin_view_order:{order.id}")])
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
        await message.answer("Qabul qilinmagan (pending) buyurtmalar:", reply_markup=kb)

@dp.message(F.text == "Rad etilgan buyurtmalar")
async def admin_rejected_orders(message: Message):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    orders = await sync_to_async(list)(Order.objects.filter(status='rejected').order_by('-id')[:15])
    if not orders:
        await message.answer("Rad etilgan buyurtmalar yo'q.", reply_markup=get_admin_keyboard())
    else:
        buttons = []
        for order in orders:
            buttons.append([InlineKeyboardButton(text=f"Order #{order.order_number} ({order.full_name})", callback_data=f"admin_view_order:{order.id}")])
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
        await message.answer("Rad etilgan buyurtmalar:", reply_markup=kb)

@dp.message(F.text == "Qabul qilingan buyurtmalar")
async def admin_confirmed_orders(message: Message):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    orders = await sync_to_async(list)(Order.objects.filter(status='confirmed').order_by('-id')[:15])
    if not orders:
        await message.answer("Qabul qilingan buyurtmalar yo'q.", reply_markup=get_admin_keyboard())
    else:
        buttons = []
        for order in orders:
            buttons.append([InlineKeyboardButton(text=f"Order #{order.order_number} ({order.full_name})", callback_data=f"admin_view_order:{order.id}")])
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
        await message.answer("Qabul qilingan buyurtmalar:", reply_markup=kb)

# Admin Logout
@dp.message(F.text == "Chiqish (Logout)")
async def admin_logout(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if user_state:
        user_state.admin_logged_in = False
        user_state.state = 'start'
        await sync_to_async(user_state.save)()
    await state.clear()
    await message.answer("Admin paneldan chiqdingiz.", reply_markup=get_main_keyboard())

# --- ADMIN ADDITION FLOWS ---

# Add Category
@dp.message(F.text == "Kategoriya qo'shish")
async def admin_add_category_start(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    await state.set_state(AdminStates.add_cat_uz)
    await message.answer("Kategoriya nomini o'zbek tilida kiriting:", reply_markup=ReplyKeyboardRemove())

@dp.message(AdminStates.add_cat_uz)
async def admin_add_cat_uz(message: Message, state: FSMContext):
    name_uz = message.text.strip()
    await state.update_data(cat_name_uz=name_uz)
    await state.set_state(AdminStates.add_cat_ru)
    await message.answer("Kategoriya nomini rus tilida kiriting:")

@dp.message(AdminStates.add_cat_ru)
async def admin_add_cat_ru(message: Message, state: FSMContext):
    name_ru = message.text.strip()
    data = await state.get_data()
    name_uz = data.get('cat_name_uz')
    
    await sync_to_async(Category.objects.create)(name_uz=name_uz, name_ru=name_ru)
    await state.clear()
    await message.answer("Kategoriya qo'shildi!", reply_markup=get_admin_keyboard())

# Add Product
@dp.message(F.text == "Mahsulot qo'shish")
async def admin_add_product_start(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    categories = await sync_to_async(list)(Category.objects.all())
    if not categories:
        await message.answer("Avval kategoriya qo'shing!", reply_markup=get_admin_keyboard())
        return
        
    await state.set_state(AdminStates.add_prod_name_uz)
    await message.answer("Mahsulot nomini o'zbek tilida kiriting:", reply_markup=ReplyKeyboardRemove())

@dp.message(AdminStates.add_prod_name_uz)
async def admin_add_prod_name_uz(message: Message, state: FSMContext):
    name_uz = message.text.strip()
    await state.update_data(prod_name_uz=name_uz)
    await state.set_state(AdminStates.add_prod_name_ru)
    await message.answer("Mahsulot nomini rus tilida kiriting:")

@dp.message(AdminStates.add_prod_name_ru)
async def admin_add_prod_name_ru(message: Message, state: FSMContext):
    name_ru = message.text.strip()
    await state.update_data(prod_name_ru=name_ru)
    await state.set_state(AdminStates.add_prod_price)
    await message.answer("Mahsulot narxini kiriting (son ko'rinishida):")

@dp.message(AdminStates.add_prod_price)
async def admin_add_prod_price(message: Message, state: FSMContext):
    try:
        price = int(message.text.strip())
        await state.update_data(prod_price=price)
        await state.set_state(AdminStates.add_prod_desc_uz)
        await message.answer("Mahsulot tavsifini o'zbek tilida kiriting:")
    except ValueError:
        await message.answer("❌ Noto'g'ri narx. Iltimos, son kiriting:")

@dp.message(AdminStates.add_prod_desc_uz)
async def admin_add_prod_desc_uz(message: Message, state: FSMContext):
    desc_uz = message.text.strip()
    await state.update_data(prod_desc_uz=desc_uz)
    await state.set_state(AdminStates.add_prod_desc_ru)
    await message.answer("Mahsulot tavsifini rus tilida kiriting:")

@dp.message(AdminStates.add_prod_desc_ru)
async def admin_add_prod_desc_ru(message: Message, state: FSMContext):
    desc_ru = message.text.strip()
    await state.update_data(prod_desc_ru=desc_ru)
    await state.set_state(AdminStates.add_prod_image)
    await message.answer("Mahsulot rasmini yuboring (rasm yuborish uchun 'O'tkazib yuborish' tugmasini bosing):")

@dp.message(AdminStates.add_prod_image)
async def admin_add_prod_image(message: Message, state: FSMContext):
    if not message.photo:
        await message.answer("❌ Iltimos, rasm yuboring:")
        return
        
    photo = message.photo[-1]
    data = await state.get_data()
    
    # Download photo
    file = await bot.get_file(photo.file_id)
    file_path = file.file_path
    downloaded_file = await bot.download_file(file_path)
    
    # Save photo
    from django.core.files import File
    from io import BytesIO
    image_file = File(BytesIO(downloaded_file.getvalue()), name=f"{uuid.uuid4()}.jpg")
    
    categories = await sync_to_async(list)(Category.objects.all())
    if categories:
        category = categories[0]
    else:
        await state.clear()
        await message.answer("Kategoriya topilmadi!", reply_markup=get_admin_keyboard())
        return
    
    await sync_to_async(Product.objects.create)(
        name_uz=data.get('prod_name_uz'),
        name_ru=data.get('prod_name_ru'),
        price=data.get('prod_price'),
        description_uz=data.get('prod_desc_uz'),
        description_ru=data.get('prod_desc_ru'),
        category=category,
        image=image_file
    )
    
    await state.clear()
    await message.answer("Mahsulot qo'shildi!", reply_markup=get_admin_keyboard())

# Add Banner
@dp.message(F.text == "Banner qo'shish")
async def admin_add_banner_start(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    user_state = await sync_to_async(TelegramUserState.objects.filter(chat_id=chat_id).first)()
    if not user_state or not user_state.admin_logged_in:
        return
        
    await state.set_state(AdminStates.add_banner_title)
    await message.answer("Banner sarlavhasini kiriting:", reply_markup=ReplyKeyboardRemove())

@dp.message(AdminStates.add_banner_title)
async def admin_add_banner_title(message: Message, state: FSMContext):
    title = message.text.strip()
    await state.update_data(banner_title=title)
    await state.set_state(AdminStates.add_banner_image)
    await message.answer("Banner rasmini yuboring:")

@dp.message(AdminStates.add_banner_image)
async def admin_add_banner_image(message: Message, state: FSMContext):
    if not message.photo:
        await message.answer("❌ Iltimos, rasm yuboring:")
        return
        
    photo = message.photo[-1]
    data = await state.get_data()
    
    # Download photo
    file = await bot.get_file(photo.file_id)
    file_path = file.file_path
    downloaded_file = await bot.download_file(file_path)
    
    # Save photo
    from django.core.files import File
    from io import BytesIO
    image_file = File(BytesIO(downloaded_file.getvalue()), name=f"banner_{uuid.uuid4()}.jpg")
    
    await sync_to_async(Banner.objects.create)(
        title=data.get('banner_title'),
        image=image_file
    )
    
    await state.clear()
    await message.answer("Banner qo'shildi!", reply_markup=get_admin_keyboard())

# --- CATEGORY SELECTION HANDLERS ---

@dp.message()
async def handle_category_selection(message: Message):
    chat_id = str(message.chat.id)
    text = message.text.strip()
    
    # Check if it's a category name
    category = await sync_to_async(Category.objects.filter(name_uz=text).first)()
    if category:
        products = await sync_to_async(list)(category.products.all())
        if not products:
            await message.answer(f"'{category.name_uz}' kategoriyasida mahsulotlar yo'q.", reply_markup=get_main_keyboard())
            return
            
        buttons = []
        for prod in products:
            buttons.append([InlineKeyboardButton(text=prod.name_uz, callback_data=f"view_prod:{prod.id}")])
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
        await message.answer(f"'{category.name_uz}' kategoriyasi mahsulotlari:", reply_markup=kb)
        return
    
    # If not a category, show help message
    await message.answer("Tushunarsiz buyruq. Iltimos menyudagi tugmalardan foydalaning.", reply_markup=get_main_keyboard())

# --- MAIN EXECUTION ---
async def main():
    logging.basicConfig(level=logging.INFO)
    print("Deleting webhook...")
    try:
        # Delete webhook and drop any pending updates to switch to long polling
        await bot.delete_webhook(drop_pending_updates=True)
        print("Webhook deleted successfully!")
    except Exception as e:
        print("Error deleting webhook:", e)
        
    print("Starting aiogram 3 Bot polling...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
