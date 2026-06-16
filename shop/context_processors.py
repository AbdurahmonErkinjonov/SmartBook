from shop.models import Product

def cart_info(request):
    cart = request.session.get('cart', {})
    # cart is stored as {product_id_str: quantity_int}
    count = 0
    total = 0
    product_ids = [int(pid) for pid in cart.keys() if pid.isdigit()]
    if product_ids:
        products = Product.objects.filter(id__in=product_ids)
        product_map = {p.id: p for p in products}
        for pid_str, qty in cart.items():
            pid = int(pid_str)
            if pid in product_map:
                count += qty
                total += product_map[pid].price * qty
    
    return {
        'cart_count': count,
        'cart_total': total,
        'cart_raw': cart
    }
