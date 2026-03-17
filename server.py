from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
import json
import os
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'  # Required for session management

# Simple user storage with persistence
USERS_FILE = 'users.json'
USER_ID_COUNTER = 1
USERS = {}

# Load users from file if it exists
def load_users():
    global USERS, USER_ID_COUNTER
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r') as f:
            try:
                users_data = json.load(f)
                USERS = users_data.get('users', {})
                # Convert string keys to integers
                USERS = {int(k): v for k, v in USERS.items()}
                USER_ID_COUNTER = users_data.get('next_id', 1)
            except json.JSONDecodeError:
                # If the file is corrupted, start with empty users
                USERS = {}
                USER_ID_COUNTER = 1

# Save users to file
def save_users():
    with open(USERS_FILE, 'w') as f:
        json.dump({
            'users': USERS,
            'next_id': USER_ID_COUNTER
        }, f, indent=4)

# Load products from JSON file
def load_products():
    if os.path.exists('products.json'):
        with open('products.json', 'r') as f:
            try:
                data = json.load(f)
                return data.get('products', [])
            except json.JSONDecodeError:
                return []
    return []

# Load users and products at startup
load_users()
PRODUCTS = load_products()

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def home():
    return render_template('index.html', products=PRODUCTS)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Find user by username
        user = next((u for u in USERS.values() if u['username'] == username), None)
        
        if user and user['password'] == password:
            session['user_id'] = user['id']
            session['username'] = user['username']
            next_page = request.args.get('next')
            return redirect(next_page or url_for('home'))
        else:
            flash('Invalid username or password')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Validate input
        if not all([username, email, password, confirm_password]):
            flash('All fields are required')
            return render_template('register.html')
        
        if password != confirm_password:
            flash('Passwords do not match')
            return render_template('register.html')
        
        # Check if username or email already exists
        if any(u['username'] == username for u in USERS.values()):
            flash('Username already exists')
            return render_template('register.html')
        
        if any(u['email'] == email for u in USERS.values()):
            flash('Email already exists')
            return render_template('register.html')
        
        # Create new user
        global USER_ID_COUNTER
        user = {
            'id': USER_ID_COUNTER,
            'username': username,
            'email': email,
            'password': password  # Store plain text password
        }
        USERS[USER_ID_COUNTER] = user
        USER_ID_COUNTER += 1
        
        # Save users to file
        save_users()
        
        session['user_id'] = user['id']
        session['username'] = user['username']
        return redirect(url_for('home'))
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/cart')
@login_required
def cart():
    cart_items = session.get('cart', {})
    items = []
    total = 0
    
    for product_id, quantity in cart_items.items():
        product = next((p for p in PRODUCTS if p['id'] == int(product_id)), None)
        if product:
            items.append({
                'product': product,
                'quantity': quantity,
                'subtotal': product['price'] * quantity
            })
            total += product['price'] * quantity
    
    return render_template('cart.html', items=items, total=total)

@app.route('/cart/add-item')
@login_required
def add_to_cart():
    product_id = request.args.get('id')
    if not product_id:
        return jsonify({'error': 'No product ID provided'}), 400
    
    cart = session.get('cart', {})
    cart[product_id] = cart.get(product_id, 0) + 1
    session['cart'] = cart
    
    return redirect(url_for('cart'))

@app.route('/cart/remove-item')
@login_required
def remove_from_cart():
    product_id = request.args.get('id')
    if not product_id:
        return jsonify({'error': 'No product ID provided'}), 400
    
    cart = session.get('cart', {})
    if product_id in cart:
        del cart[product_id]
        session['cart'] = cart
    
    return redirect(url_for('cart'))

@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    global ORDER_ID_COUNTER  # Ensure this is declared before usage
    if request.method == 'POST':
        # Get user info
        user_id = session['user_id']
        user = USERS.get(user_id)
        
        if not user:
            flash('User information not found')
            return redirect(url_for('home'))
            
        # Get form data
        order_data = {
            'id': ORDER_ID_COUNTER,
            'user_id': user_id,
            'username': user['username'],
            'email': user['email'],
            'full_name': request.form.get('full_name'),
            'phone': request.form.get('phone'),
            'address': request.form.get('address'),
            'payment_method': request.form.get('payment_method'),
            'cart_items': session.get('cart', {}),
            'order_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # Save order to ORDERS dictionary and file
        ORDERS[ORDER_ID_COUNTER] = order_data
        ORDER_ID_COUNTER += 1
        save_orders()
        
        # Clear cart
        session.pop('cart', None)
        
        return render_template('order_success.html')
    
    # GET request - show checkout form
    cart_items = session.get('cart', {})
    items = []
    total = 0
    
    for product_id, quantity in cart_items.items():
        product = next((p for p in PRODUCTS if p['id'] == int(product_id)), None)
        if product:
            items.append({
                'product': product,
                'quantity': quantity,
                'subtotal': product['price'] * quantity
            })
            total += product['price'] * quantity
    
    return render_template('checkout.html', items=items, total=total)

@app.route('/contact')
def contact():
    return render_template('contact.html')

@app.route('/products')
def products():
    return render_template('products.html', products=PRODUCTS)

@app.route('/product/<product_id>')
def product_detail(product_id):
    product = next((p for p in PRODUCTS if str(p['id']) == product_id), None)
    if product is None:
        flash('Product not found')
        return redirect(url_for('products'))
    return render_template('product_detail.html', product=product)

@app.context_processor
def cart_quantity():
    cart = session.get('cart', {})
    total_quantity = sum(cart.values())
    return dict(total_quantity=total_quantity)

ORDERS_FILE = 'orders.json'
ORDER_ID_COUNTER = 1
ORDERS = {}

# Load orders from file if it exists
def load_orders():
    if os.path.exists(ORDERS_FILE):
        with open(ORDERS_FILE, 'r') as f:
            try:
                orders_data = json.load(f)
                ORDERS = orders_data.get('orders', {})
                ORDERS = {int(k): v for k, v in ORDERS.items()}
                ORDER_ID_COUNTER = orders_data.get('next_id', 1)
            except json.JSONDecodeError:
                ORDERS = {}
                ORDER_ID_COUNTER = 1

# Save orders to file
def save_orders():
    with open(ORDERS_FILE, 'w') as f:
        json.dump({
            'orders': ORDERS,
            'next_id': ORDER_ID_COUNTER
        }, f, indent=4)

# Load orders at startup
load_orders()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True) 