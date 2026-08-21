# Stripe Payment Django

Django application for processing payments through Stripe API.

## Requirements

- Python 3.8+
- Django 4.2+
- Stripe account (test mode)

## Installation

1. Create and activate virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate  # Windows
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Create .env file from example:
```bash
cp .env.example .env
```

4. Configure .env with your Stripe keys:
```
STRIPE_PUBLISHABLE_KEY=pk_test_...
STRIPE_SECRET_KEY=sk_test_...
```

5. Apply migrations:
```bash
python manage.py migrate
```

6. Create superuser:
```bash
python manage.py createsuperuser
```

7. Run development server:
```bash
python manage.py runserver
```

## Usage

- Admin panel: http://localhost:8000/admin/
- Products: http://localhost:8000/
- Shopping cart: http://localhost:8000/cart/

## Stripe Test Cards

- Success: 4242 4242 4242 4242
- 3D Secure: 4000 0025 0000 3155
- Decline: 4000 0000 0000 0002

## Docker

Build and run with Docker Compose:
```bash
docker-compose up -d
```
