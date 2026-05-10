# CropCast

A prototype implementation for CropCast: Linear Regression-Driven Crop Price Forecasting for smallholder farmers in Kirinyaga County.

## Project structure
- `app.py` - Flask application entry point
- `models/pipeline.py` - model training and prediction utilities
- `templates/` - HTML templates for the web UI
- `static/` - CSS and static assets
- `data/` - sample price data and dataset files

## Setup
1. Create and activate a Python virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the app:
   ```bash
   python app.py
   ```

### Available pages
- `/` : home page with login/logout
- `/register` : user registration
- `/login` : user login
- `/dashboard` : prediction dashboard (authenticated)
- `/profile` : view logged-in user profile
- `/price-entry` : add price records and retrain models (extension officers and admins only)
- `/ranking?weeks=<n>` : view crop ranking for custom weeks-ahead (authenticated)
- `/metrics` : view model performance metrics (admin only)
- `/price-history` : view historical price records (authenticated)
- `/chart/prices` : interactive price trends chart (authenticated)
- `/chart/ranking` : interactive ranking chart (authenticated)
- `/analytics` : view analytics dashboard and trending crop insights (authenticated)
- `/analytics?weeks=<n>` : view analytics for a custom weeks-ahead forecast window (authenticated)
- `/export/history` : download price history CSV (authenticated)
- `/export/ranking` : download crop ranking CSV (authenticated)
- `/export/analytics` : download analytics summary CSV (authenticated)
- `/export/metrics` : download model metrics CSV (admin only)
- `/admin/users` : view registered users and manage roles/passwords (admin only)
- `/admin/users/reset/<user_id>` : dedicated admin password reset page (admin only)
- `/admin/audit-logs` : view recent admin audit logs (admin only)
- `/change-password` : user self-service password change

## Implementation path
1. ✅ Expand sample data for all six crops (maize, tomatoes, kale, potatoes, beans, sweet_potatoes)
2. ✅ Add user authentication and roles (farmer, extension_officer, admin)
3. ✅ Add model performance metrics page (R², RMSE)
4. ✅ Conduct usability testing (simulated with documentation)
5. ✅ Document Chapter 4 results (evaluation and findings)
6. ✅ Add analytics dashboard with configurable weeks-ahead forecasting
7. ✅ Add interactive charts (price trends, ranking profitability, analytics)

## Current status
- Database: SQLite with users and price_records tables
- Models: Linear regression for all crops (data expanded)
- UI: Responsive mobile-friendly pages with authentication
- Features: Prediction, alerts, ranking, data entry, metrics, auth
- Prediction now uses recent crop records for lagging, rolling average, and supply volume features
- Metrics: Tomatoes R² = 0.983, RMSE = 7.07; Maize R² = -248.236 (needs more data)
- Auth: Flask-Login with role-based access, default admin user (admin/admin123)
