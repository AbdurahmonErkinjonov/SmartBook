// SmartBook Interactive Scripts

document.addEventListener('DOMContentLoaded', () => {
    initLanguage();
    init3DTilt();
    initDetailModal();
    initCartAddModal();
    initAlertAutoDismiss();
    initCartCount();
});

// 1. Language System
function initLanguage() {
    const langBtn = document.getElementById('lang-toggle-btn');
    if (!langBtn) return;

    // Load saved language or default to 'uz'
    let currentLang = localStorage.getItem('lang') || 'uz';
    applyLanguage(currentLang);

    langBtn.addEventListener('click', () => {
        currentLang = currentLang === 'uz' ? 'ru' : 'uz';
        localStorage.setItem('lang', currentLang);
        applyLanguage(currentLang);
    });
}

function applyLanguage(lang) {
    const langBtn = document.getElementById('lang-toggle-btn');
    if (lang === 'uz') {
        document.body.classList.remove('lang-ru');
        document.body.classList.add('lang-uz');
        if (langBtn) langBtn.innerText = 'RU';
    } else {
        document.body.classList.remove('lang-uz');
        document.body.classList.add('lang-ru');
        if (langBtn) langBtn.innerText = 'UZ';
    }
    // Fire a custom event in case templates need to react
    document.dispatchEvent(new CustomEvent('langChanged', { detail: lang }));
}

// 2. 3D Tilt Hover Effect for Product Cards
function init3DTilt() {
    const cards = document.querySelectorAll('.product-card');
    
    cards.forEach(card => {
        card.addEventListener('mousemove', (e) => {
            const rect = card.getBoundingClientRect();
            const x = e.clientX - rect.left; //x position within the element.
            const y = e.clientY - rect.top;  //y position within the element.
            
            const centerX = rect.width / 2;
            const centerY = rect.height / 2;
            
            // Calculate rotation angles (max 12 degrees)
            const rotateX = ((centerY - y) / centerY) * 12;
            const rotateY = ((x - centerX) / centerX) * 12;
            
            card.style.transform = `perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateY(-5px)`;
        });
        
        card.addEventListener('mouseleave', () => {
            card.style.transform = 'perspective(1000px) rotateX(0deg) rotateY(0deg) translateY(0px)';
        });
    });
}

// 3. Product Detail Modal (Batafsil)
function initDetailModal() {
    const detailBtns = document.querySelectorAll('.btn-detail-trigger');
    const modal = document.getElementById('product-detail-modal');
    const closeBtn = document.getElementById('close-detail-modal');
    
    if (!modal) return;
    
    detailBtns.forEach(btn => {
        btn.addEventListener('click', async (e) => {
            e.preventDefault();
            const productId = btn.getAttribute('data-id');
            
            try {
                const response = await fetch(`/products/${productId}/detail/`);
                if (response.ok) {
                    const product = await response.json();
                    
                    // Populate Modal Elements
                    document.getElementById('modal-img').src = product.image;
                    
                    // Titles
                    document.getElementById('modal-title-uz').innerText = product.name_uz;
                    document.getElementById('modal-title-ru').innerText = product.name_ru;
                    
                    // Descriptions
                    document.getElementById('modal-desc-uz').innerText = product.description_uz;
                    document.getElementById('modal-desc-ru').innerText = product.description_ru;
                    
                    // Price
                    document.getElementById('modal-price').innerText = formatPrice(product.price) + " UZS";
                    
                    // Set product ID on the Cart button in the details modal
                    const modalCartBtn = document.getElementById('modal-add-to-cart-btn');
                    if (modalCartBtn) {
                        modalCartBtn.setAttribute('data-id', product.id);
                    }
                    
                    // Show Modal
                    modal.classList.add('active');
                }
            } catch (error) {
                console.error("Xatolik:", error);
            }
        });
    });
    
    if (closeBtn) {
        closeBtn.addEventListener('click', () => {
            modal.classList.remove('active');
        });
    }
    
    // Close on background click
    modal.addEventListener('click', (e) => {
        if (e.target === modal) {
            modal.classList.remove('active');
        }
    });
}

// 4. Cart Add Operations (Ask quantity via modal)
function initCartAddModal() {
    const addBtns = document.querySelectorAll('.btn-add-cart-trigger');
    const modal = document.getElementById('cart-qty-modal');
    const closeBtn = document.getElementById('close-qty-modal');
    const confirmBtn = document.getElementById('confirm-qty-btn');
    const qtyInput = document.getElementById('cart-qty-input');
    
    let activeProductId = null;
    
    if (!modal) return;
    
    const openQtyModal = (productId) => {
        activeProductId = productId;
        qtyInput.value = 1;
        modal.classList.add('active');
    };
    
    addBtns.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            const productId = btn.getAttribute('data-id');
            openQtyModal(productId);
        });
    });
    
    // Support details modal's add-to-cart button
    const modalAddBtn = document.getElementById('modal-add-to-cart-btn');
    if (modalAddBtn) {
        modalAddBtn.addEventListener('click', (e) => {
            e.preventDefault();
            // Close details modal first
            document.getElementById('product-detail-modal').classList.remove('active');
            const productId = modalAddBtn.getAttribute('data-id');
            openQtyModal(productId);
        });
    }
    
    if (closeBtn) {
        closeBtn.addEventListener('click', () => {
            modal.classList.remove('active');
        });
    }
    
    if (confirmBtn) {
        confirmBtn.addEventListener('click', async () => {
            const qty = parseInt(qtyInput.value) || 1;
            if (qty < 1) return;
            
            try {
                const response = await fetch('/cart/add/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': getCookie('csrftoken')
                    },
                    body: JSON.stringify({
                        product_id: activeProductId,
                        quantity: qty
                    })
                });
                
                const data = await response.json();
                if (data.success) {
                    // Update navbar badge
                    const badge = document.getElementById('navbar-cart-count');
                    if (badge) {
                        badge.innerText = data.cart_count;
                        badge.style.display = 'inline-block';
                    }
                    modal.classList.remove('active');
                    showToast("Savatga qo'shildi!");
                } else {
                    showToast(data.error || "Xatolik yuz berdi", "error");
                }
            } catch (error) {
                console.error("Cart error:", error);
            }
        });
    }
}

// Helper: Format Price
function formatPrice(price) {
    return parseFloat(price).toLocaleString('uz-UZ').replace(/,/g, ' ');
}

// Helper: Toast Notifications
function showToast(message, type = 'success') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    
    const toast = document.createElement('div');
    toast.className = `alert alert-${type}`;
    toast.innerHTML = `<i class="fa-solid ${type === 'success' ? 'fa-circle-check' : 'fa-circle-xmark'}"></i> <span>${message}</span>`;
    
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.animation = 'slideIn 0.3s cubic-bezier(0.16, 1, 0.3, 1) reverse';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

// Helper: Get CSRF Cookie
function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

// Auto dismiss messages
function initAlertAutoDismiss() {
    const alerts = document.querySelectorAll('.django-messages .alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            alert.style.animation = 'slideIn 0.3s cubic-bezier(0.16, 1, 0.3, 1) reverse';
            setTimeout(() => alert.remove(), 300);
        }, 4000);
    });
}

// Initialize cart count from Django template variable
function initCartCount() {
    const badge = document.getElementById('navbar-cart-count');
    if (badge) {
        // Get the initial cart count from Django template
        const initialCount = parseInt(badge.innerText) || 0;
        if (initialCount > 0) {
            badge.style.display = 'inline-block';
        } else {
            badge.style.display = 'none';
        }
    }
}
