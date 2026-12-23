# Market Square
A small marketplace for Ghana: accounts, listings with photos, categories, locations, filters, orders with tracking, and email/SMS alerts. Buyers pay sellers directly.

## Run locally
    pip install -r requirements.txt
    python app.py

## Settings (set on the host, never commit them)
- ADMIN_EMAIL: this account gets new-item alerts and can remove any item. Create it right after going live.
- RESEND_API_KEY, MAIL_FROM: email alerts (MAIL_FROM needs a verified domain)
- ARKESEL_API_KEY, SMS_SENDER: SMS alerts (register the sender ID with Arkesel)
- SMS_DAILY_LIMIT: most SMS per day (default 50)

## Not built yet
Password reset, email/phone verification, payments.
- ANTHROPIC_API_KEY (optional, paid): makes the shop helper use real AI. AI_DAILY_LIMIT caps requests (default 100).
