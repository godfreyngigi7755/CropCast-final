import re
import csv
import io
from flask import Flask, render_template, request, redirect, url_for, flash, make_response
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from flask_mail import Mail, Message
from itsdangerous import URLSafeTimedSerializer
from models.pipeline import PredictionPipeline
from models.db import AuditLog, Notification, User, PriceRecord, SessionLocal, seed_default_admin, CROP_UNITS
from werkzeug.security import check_password_hash, generate_password_hash
import re

def validate_password(password):
    """
    Returns a list of error strings. Empty list means password is valid.
    Rules: 8+ chars, uppercase, lowercase, digit, special character.
    """
    errors = []
    if len(password) < 8:
        errors.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        errors.append("at least one uppercase letter (A–Z)")
    if not re.search(r"[a-z]", password):
        errors.append("at least one lowercase letter (a–z)")
    if not re.search(r"\d", password):
        errors.append("at least one number (0–9)")
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>\-_=+\[\]\\;'/`~]", password):
        errors.append("at least one special character (!@#$%^&* etc.)")
    return errors
from functools import wraps

app = Flask(__name__)
app.secret_key = "change-this-secret"

# Mail configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'  # Example, change as needed
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'your-email@gmail.com'  # Change
app.config['MAIL_PASSWORD'] = 'your-password'  # Change
app.config['MAIL_DEFAULT_SENDER'] = 'your-email@gmail.com'

mail = Mail(app)
serializer = URLSafeTimedSerializer(app.secret_key)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def is_valid_email(email):
    return EMAIL_PATTERN.match(email) is not None

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

pipeline = PredictionPipeline()

def record_audit(action_type, performed_by, target_user=None, details=None):
    with SessionLocal() as session:
        entry = AuditLog(
            action_type=action_type,
            performed_by=performed_by,
            target_user=target_user,
            details=details,
        )
        session.add(entry)
        session.commit()


def create_notification(user_id, category, title, body, crop=None):
    """Persist a notification for a specific user."""
    with SessionLocal() as session:
        notif = Notification(
            user_id=user_id,
            category=category,
            crop=crop,
            title=title,
            body=body,
        )
        session.add(notif)
        session.commit()


def notify_all_farmers(category, title, body, crop=None):
    """Send a notification to every farmer and extension officer."""
    with SessionLocal() as session:
        users = session.query(User).filter(User.role.in_(["farmer", "extension_officer"])).all()
        for u in users:
            notif = Notification(
                user_id=u.id,
                category=category,
                crop=crop,
                title=title,
                body=body,
            )
            session.add(notif)
        session.commit()


def get_unread_count(user_id):
    with SessionLocal() as session:
        return session.query(Notification).filter_by(user_id=user_id, is_read=0).count()


def fire_breakeven_alerts(crop, predicted_price):
    """
    After a new prediction or price entry, broadcast a breakeven alert or
    profit opportunity to all farmers depending on the predicted price.
    """
    BREAKEVEN_COSTS = {
        "maize": 1800, "tomatoes": 800, "kale": 15,
        "potatoes": 1200, "beans": 4500, "sweet_potatoes": 700,
    }
    cost = BREAKEVEN_COSTS.get(crop, 1000)
    crop_label = crop.replace("_", " ").title()
    margin = abs(predicted_price - cost)

    if predicted_price < cost:
        notify_all_farmers(
            category="breakeven_alert",
            crop=crop,
            title=f"⚠ Breakeven Alert: {crop_label}",
            body=(
                f"The predicted price for {crop_label} is KES {predicted_price:.2f}, "
                f"which is KES {margin:.2f} below the breakeven cost of KES {cost:.2f}. "
                f"Consider delaying sale or switching crops."
            ),
        )
    elif predicted_price > cost:
        notify_all_farmers(
            category="profit_opportunity",
            crop=crop,
            title=f"✅ Profit Opportunity: {crop_label}",
            body=(
                f"The predicted price for {crop_label} is KES {predicted_price:.2f}, "
                f"which is KES {margin:.2f} above the breakeven cost of KES {cost:.2f}. "
                f"This is a good window to sell."
            ),
        )

def role_required(allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(*args, **kwargs):
            if current_user.role not in allowed_roles:
                flash("You do not have permission to access this page.")
                return redirect(url_for("index"))
            return view_func(*args, **kwargs)
        return wrapped_view
    return decorator

@login_manager.unauthorized_handler
def unauthorized():
    flash("Please log in to access this page.")
    return redirect(url_for("login"))

@login_manager.user_loader
def load_user(user_id):
    with SessionLocal() as session:
        return session.get(User, int(user_id))

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        # Remove role from form, default to farmer
        role = "farmer"

        if not username or not email or not password:
            flash("All fields are required.")
            return render_template("register.html", username=username, email=email)
        if not is_valid_email(email):
            flash("Please enter a valid email address.")
            return render_template("register.html", username=username, email=email)
        if len(password) < 6:
            pw_errors = validate_password(password)
            flash("Password must include: " + ", ".join(pw_errors) + ".")
            return render_template("register.html", username=username, email=email)

        with SessionLocal() as session:
            existing = session.query(User).filter((User.username == username) | (User.email == email)).first()
            if existing:
                flash("Username or email already exists.")
                return render_template("register.html", username=username, email=email)

            from werkzeug.security import generate_password_hash
            user = User(
                username=username,
                email=email,
                password_hash=generate_password_hash(password),
                role=role
            )
            session.add(user)
            session.commit()
            flash("Registration successful. Please log in.")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Username and password are required.")
            return render_template("login.html", username=username)

        with SessionLocal() as session:
            user = session.query(User).filter_by(username=username).first()
            if user and check_password_hash(user.password_hash, password):
                login_user(user)
                return redirect(url_for("dashboard"))
            flash("Invalid username or password.")
    return render_template("login.html")

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        if not email or not is_valid_email(email):
            flash("Please enter a valid email address.")
            return render_template("forgot_password.html", email=email)

        with SessionLocal() as session:
            user = session.query(User).filter_by(email=email).first()
            if user:
                token = serializer.dumps(email, salt='password-reset')
                reset_url = url_for('reset_password', token=token, _external=True)
                msg = Message('Password Reset Request', recipients=[email])
                msg.body = f'Click the link to reset your password: {reset_url}'
                mail.send(msg)
                flash("Password reset email sent. Check your inbox.")
                return redirect(url_for("login"))
            else:
                flash("No account found with that email.")
    return render_template("forgot_password.html")

@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        email = serializer.loads(token, salt='password-reset', max_age=3600)
    except:
        flash("Invalid or expired token.")
        return redirect(url_for("login"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        if not password or len(password) < 6:
            pw_errors = validate_password(password)
            flash("Password must include: " + ", ".join(pw_errors) + ".")
            return render_template("reset_password.html", token=token)
        if password != confirm:
            flash("Passwords do not match.")
            return render_template("reset_password.html", token=token)

        with SessionLocal() as session:
            user = session.query(User).filter_by(email=email).first()
            if user:
                user.password_hash = generate_password_hash(password)
                session.commit()
                flash("Password updated successfully. Please log in.")
                return redirect(url_for("login"))
    return render_template("reset_password.html", token=token)

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("index"))

@app.route("/profile")
@login_required
def profile():
    return render_template("profile.html")

@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    prediction = None
    summary = {}
    with SessionLocal() as session:
        summary["total_records"] = session.query(PriceRecord).count()
        summary["total_crops"] = session.query(PriceRecord.crop).distinct().count()
        summary["recent_record"] = session.query(PriceRecord).order_by(PriceRecord.date.desc()).first()
        if current_user.role == "admin":
            summary["total_users"] = session.query(User).count()
        else:
            summary["total_users"] = None

    summary["analytics"] = pipeline.get_analytics_summary(weeks_ahead=4)

    if request.method == "POST":
        crop = request.form.get("crop")
        try:
            weeks = int(request.form.get("weeks", 1))
            if weeks < 1 or weeks > 52:
                raise ValueError
        except ValueError:
            flash("Weeks ahead must be a whole number between 1 and 52.")
            return render_template("dashboard.html", prediction=prediction, summary=summary)

        try:
            breakeven = float(request.form.get("breakeven", 0))
            if breakeven < 0:
                raise ValueError
        except ValueError:
            flash("Breakeven price must be a valid non-negative number.")
            return render_template("dashboard.html", prediction=prediction, summary=summary)

        prediction = pipeline.predict_price(crop, weeks)
        alert = None
        crop_label = crop.replace('_', ' ').title()
        if prediction is not None:
            if prediction < breakeven:
                margin = breakeven - prediction
                alert = f"⚠ Predicted price {prediction:.2f} KES is KES {margin:.2f} below your breakeven. Consider delaying sale."
                create_notification(
                    user_id=current_user.id,
                    category="breakeven_alert",
                    crop=crop,
                    title=f"⚠ Breakeven Alert: {crop_label}",
                    body=(
                        f"Your predicted price of KES {prediction:.2f} for "
                        f"{crop_label} ({weeks} weeks ahead) is "
                        f"KES {margin:.2f} below your breakeven of KES {breakeven:.2f}. "
                        f"Consider delaying sale or switching crops."
                    ),
                )
            elif prediction > breakeven:
                margin = prediction - breakeven
                alert = f"✅ Predicted price {prediction:.2f} KES is KES {margin:.2f} above your breakeven. Good time to sell!"
                create_notification(
                    user_id=current_user.id,
                    category="profit_opportunity",
                    crop=crop,
                    title=f"✅ Profit Opportunity: {crop_label}",
                    body=(
                        f"Your predicted price of KES {prediction:.2f} for "
                        f"{crop_label} ({weeks} weeks ahead) is "
                        f"KES {margin:.2f} above your breakeven of KES {breakeven:.2f}. "
                        f"This is a good window to sell."
                    ),
                )
        return render_template("dashboard.html", prediction=prediction, crop=crop, weeks=weeks, breakeven=breakeven, alert=alert, summary=summary)
    return render_template("dashboard.html", prediction=prediction, summary=summary)

@app.route("/price-entry", methods=["GET", "POST"])
@login_required
@role_required(["extension_officer", "admin"])
def price_entry():
    # Per-crop plausible price and supply_volume bounds (3-sigma from historical data)
    CROP_BOUNDS = {
        "maize":          {"price": (1000,  3500),  "supply": (200, 800)},
        "tomatoes":       {"price": (400,   1400),  "supply": (100, 500)},
        "kale":           {"price": (3,     30),    "supply": (80,  380)},
        "potatoes":       {"price": (600,   1800),  "supply": (150, 700)},
        "beans":          {"price": (2500,  6500),  "supply": (300, 950)},
        "sweet_potatoes": {"price": (300,   1300),  "supply": (150, 600)},
    }
    VALID_CROPS = list(CROP_BOUNDS.keys())
    from datetime import date as date_type, timedelta
    today_str = date_type.today().isoformat()

    message = None
    form_data = {}

    if request.method == "POST":
        crop          = request.form.get("crop", "").strip()
        date          = request.form.get("date", "").strip()
        price_raw     = request.form.get("price", "").strip()
        supply_raw    = request.form.get("supply_volume", "").strip()
        force_save    = request.form.get("force_save") == "1"
        form_data     = {"crop": crop, "date": date, "price": price_raw, "supply_volume": supply_raw}
        errors        = []
        warnings      = []

        # --- Crop validation ---
        if not crop or crop not in VALID_CROPS:
            errors.append("Please select a valid crop.")

        # --- Date validation ---
        if not date:
            errors.append("Date is required.")
        else:
            try:
                parsed_date = pd.to_datetime(date).date()
                today = date_type.today()
                if parsed_date > today:
                    errors.append("Date cannot be in the future.")
                elif parsed_date < (today - timedelta(days=365 * 5)):
                    warnings.append("Date is more than 5 years ago — please confirm this is correct.")
            except Exception:
                errors.append("Date is not a valid date.")

        # --- Price validation ---
        try:
            price = float(price_raw)
            if price <= 0:
                errors.append("Price must be greater than zero.")
            elif crop in CROP_BOUNDS:
                p_min, p_max = CROP_BOUNDS[crop]["price"]
                if price < p_min or price > p_max:
                    warnings.append(
                        f"Price {price:.2f} KES is outside the expected range for "
                        f"{crop.replace('_',' ').title()} ({p_min}–{p_max} KES). "
                        f"Please verify before saving."
                    )
        except ValueError:
            price = None
            errors.append("Price must be a valid number.")

        # --- Supply volume validation ---
        try:
            supply_volume = float(supply_raw)
            if supply_volume <= 0:
                errors.append("Supply volume must be greater than zero.")
            elif crop in CROP_BOUNDS:
                s_min, s_max = CROP_BOUNDS[crop]["supply"]
                if supply_volume < s_min or supply_volume > s_max:
                    warnings.append(
                        f"Supply volume {supply_volume:.0f} is outside the expected range for "
                        f"{crop.replace('_',' ').title()} ({s_min}–{s_max}). "
                        f"Please verify before saving."
                    )
        except ValueError:
            supply_volume = None
            errors.append("Supply volume must be a valid number.")

        # --- Duplicate check ---
        if not errors and crop and date:
            with SessionLocal() as session:
                existing = session.query(PriceRecord).filter(
                    PriceRecord.crop == crop,
                    PriceRecord.date == parsed_date,
                ).first()
                if existing:
                    errors.append(
                        f"A price record for {crop.replace('_',' ').title()} on {date} already exists "
                        f"(KES {existing.price:.2f}). Edit the existing record or choose a different date."
                    )

        # --- Stop on hard errors ---
        if errors:
            return render_template("price_entry.html", errors=errors, warnings=[], form_data=form_data, today=today_str)

        # --- Soft warnings: show confirmation unless force_save ---
        if warnings and not force_save:
            return render_template("price_entry.html", errors=[], warnings=warnings, form_data=form_data, today=today_str)

        # --- All good: save and retrain ---
        pipeline.add_price_record(crop, date, price, supply_volume)
        pipeline.train_models()
        crop_label = crop.replace("_", " ").title()
        message = f"✓ Record saved — {crop_label} on {date} at KES {price:.2f}. Models retrained."

        # Notify all farmers that new price data is available
        notify_all_farmers(
            category="price_update",
            crop=crop,
            title=f"📊 New Price Data: {crop_label}",
            body=f"A new market price of KES {price:.2f} for {crop_label} was recorded on {date}. Forecasts have been updated.",
        )
        # Fire breakeven alerts based on updated 4-week forecast
        updated_prediction = pipeline.predict_price(crop, 4)
        if updated_prediction is not None:
            fire_breakeven_alerts(crop, updated_prediction)

        form_data = {}

    return render_template("price_entry.html", message=message, errors=[], warnings=[], form_data=form_data, today=today_str)

@app.route("/admin/users")
@login_required
@role_required(["admin"])
def manage_users():
    with SessionLocal() as session:
        users = session.query(User).all()
    return render_template("users.html", users=users)

@app.route("/admin/users/edit/<int:user_id>", methods=["POST"])
@login_required
@role_required(["admin"])
def edit_user(user_id):
    new_role = request.form.get("role")
    if new_role not in ["farmer", "extension_officer", "admin"]:
        flash("Invalid role selected.")
        return redirect(url_for("manage_users"))

    with SessionLocal() as session:
        user = session.get(User, user_id)
        if not user:
            flash("User not found.")
            return redirect(url_for("manage_users"))
        if user.id == current_user.id and new_role != user.role:
            flash("You cannot change your own role while logged in.")
            return redirect(url_for("manage_users"))
        old_role = user.role
        user.role = new_role
        session.add(user)
        session.commit()
        flash(f"Updated role for {user.username}.")
        record_audit(
            action_type="role_change",
            performed_by=current_user.username,
            target_user=user.username,
            details=f"{old_role} -> {new_role}"
        )
    return redirect(url_for("manage_users"))

@app.route("/admin/users/delete/<int:user_id>", methods=["POST"])
@login_required
@role_required(["admin"])
def delete_user(user_id):
    with SessionLocal() as session:
        user = session.get(User, user_id)
        if not user:
            flash("User not found.")
            return redirect(url_for("manage_users"))
        if user.id == current_user.id:
            flash("You cannot delete your own account while logged in.")
            return redirect(url_for("manage_users"))
        username = user.username
        session.delete(user)
        session.commit()
        flash(f"Deleted user {username}.")
        record_audit(
            action_type="delete_user",
            performed_by=current_user.username,
            target_user=username,
            details="User account deleted"
        )
    return redirect(url_for("manage_users"))

@app.route("/admin/users/reset/<int:user_id>", methods=["GET", "POST"])
@login_required
@role_required(["admin"])
def reset_user_password_page(user_id):
    with SessionLocal() as session:
        user = session.get(User, user_id)
        if not user:
            flash("User not found.")
            return redirect(url_for("manage_users"))

        if request.method == "POST":
            new_password = request.form.get("password", "").strip()
            if not new_password or len(new_password) < 6:
                pw_errors = validate_password(new_password)
                flash("Password must include: " + ", ".join(pw_errors) + ".")
                return render_template("reset_password.html", user=user)
            user.password_hash = generate_password_hash(new_password)
            session.add(user)
            session.commit()
            record_audit(
                action_type="reset_password",
                performed_by=current_user.username,
                target_user=user.username,
                details="Admin reset password"
            )
            flash(f"Password updated for {user.username}.")
            return redirect(url_for("manage_users"))

    return render_template("reset_password.html", user=user)

@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()

        if not current_password or not new_password or not confirm_password:
            flash("All fields are required.")
            return render_template("change_password.html")
        if new_password != confirm_password:
            flash("New password and confirmation do not match.")
            return render_template("change_password.html")
        if len(new_password) < 6:
            pw_errors = validate_password(new_password)
            flash("Password must include: " + ", ".join(pw_errors) + ".")
            return render_template("change_password.html")
        if not check_password_hash(current_user.password_hash, current_password):
            flash("Current password is incorrect.")
            return render_template("change_password.html")

        with SessionLocal() as session:
            user = session.get(User, current_user.id)
            user.password_hash = generate_password_hash(new_password)
            session.add(user)
            session.commit()
            record_audit(
                action_type="self_password_change",
                performed_by=current_user.username,
                target_user=current_user.username,
                details="User changed own password"
            )
            flash("Password updated successfully.")
            return redirect(url_for("profile"))
    return render_template("change_password.html")

@app.route("/admin/audit-logs")
@login_required
@role_required(["admin"])
def audit_logs():
    with SessionLocal() as session:
        logs = session.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()
    return render_template("audit_logs.html", logs=logs)

@app.route("/ranking")
@login_required
def ranking():
    weeks = request.args.get("weeks", "4")
    try:
        weeks = int(weeks)
        if weeks < 1 or weeks > 52:
            weeks = 4
    except ValueError:
        weeks = 4
    rankings = pipeline.get_crop_ranking(weeks)
    return render_template("ranking.html", rankings=rankings, weeks=weeks)

@app.route("/analytics")
@login_required
def analytics():
    weeks = request.args.get("weeks", "4")
    try:
        weeks = int(weeks)
        if weeks < 1 or weeks > 52:
            weeks = 4
    except ValueError:
        weeks = 4
    analytics_data = pipeline.get_analytics_summary(weeks_ahead=weeks)
    return render_template("analytics.html", analytics=analytics_data, weeks=weeks)

@app.route("/export/ranking")
@login_required
def export_ranking():
    weeks = request.args.get("weeks", "4")
    try:
        weeks = int(weeks)
        if weeks < 1:
            weeks = 4
    except ValueError:
        weeks = 4
    rankings = pipeline.get_crop_ranking(weeks)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Rank", "Crop", "Predicted Price (KES)", "Breakeven Cost (KES)", "Profit Margin (KES)"])
    for index, ranking in enumerate(rankings, start=1):
        writer.writerow([
            index,
            ranking["crop"].replace("_", " ").title(),
            round(ranking["predicted_price"], 2),
            round(ranking["breakeven_cost"], 2),
            round(ranking["profit_margin"], 2),
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = f"attachment; filename=ranking_{weeks}w.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

@app.route("/export/metrics")
@login_required
@role_required(["admin"])
def export_metrics():
    metrics_data = pipeline.get_model_metrics()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Crop", "R2 Score", "RMSE (KES)"])
    for crop, values in metrics_data.items():
        writer.writerow([
            crop.replace("_", " ").title(),
            values["r2"] if values["r2"] is not None else "N/A",
            values["rmse"] if values["rmse"] is not None else "N/A",
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=model_metrics.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

@app.route("/export/analytics")
@login_required
def export_analytics():
    weeks = request.args.get("weeks", "4")
    try:
        weeks = int(weeks)
        if weeks < 1 or weeks > 52:
            weeks = 4
    except ValueError:
        weeks = 4
    analytics_data = pipeline.get_analytics_summary(weeks_ahead=weeks)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Metric", "Value"])
    writer.writerow(["Model count", analytics_data["model_count"]])
    writer.writerow(["Average historical price", analytics_data["average_historical_price"]])
    writer.writerow([])
    writer.writerow(["Top crops"])
    writer.writerow(["Rank", "Crop", "Predicted Price (KES)", "Average Price (KES)", "Price Change (KES)", "Profit Margin (KES)"])
    for index, item in enumerate(analytics_data["top_crops"], start=1):
        writer.writerow([
            index,
            item["crop"].replace("_", " ").title(),
            item["predicted_price"],
            item["average_price"],
            item["price_change"],
            item["profit_margin"],
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = f"attachment; filename=analytics_summary_{weeks}w.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

@app.route("/price-history")
@login_required
def price_history():
    with SessionLocal() as session:
        records = session.query(PriceRecord).order_by(PriceRecord.date.desc()).all()
    return render_template("price_history.html", records=records)

@app.route("/export/history")
@login_required
def export_history():
    with SessionLocal() as session:
        records = session.query(PriceRecord).order_by(PriceRecord.date.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Crop", "Price", "Price Unit", "Supply Volume", "Supply Unit"])
    for record in records:
        writer.writerow([
            record.date.strftime("%Y-%m-%d"),
            record.crop.replace("_", " ").title(),
            round(record.price, 2),
            record.price_unit or "",
            round(record.supply_volume, 2) if record.supply_volume is not None else "",
            record.supply_unit or "",
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=price_history.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=price_history.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

@app.route("/metrics")
@login_required
@role_required(["admin"])
def metrics():
    metrics_data = pipeline.get_model_metrics()
    return render_template("metrics.html", metrics=metrics_data)

@app.route("/api/price-chart-data")
@login_required
def api_price_chart_data():
    import json
    with SessionLocal() as session:
        records = session.query(PriceRecord).order_by(PriceRecord.date).all()
    
    if not records:
        return json.dumps({"datasets": [], "labels": []})
    
    # Group by crop and collect dates and prices
    crop_data = {}
    for record in records:
        if record.crop not in crop_data:
            crop_data[record.crop] = {"dates": [], "prices": []}
        crop_data[record.crop]["dates"].append(record.date.strftime("%Y-%m-%d"))
        crop_data[record.crop]["prices"].append(round(float(record.price), 2))
    
    # Convert to Chart.js format
    colors = ["#2563eb", "#dc2626", "#16a34a", "#ca8a04", "#9333ea", "#0891b2"]
    datasets = []
    for idx, (crop, data) in enumerate(crop_data.items()):
        datasets.append({
            "label": crop.replace("_", " ").title(),
            "data": data["prices"],
            "borderColor": colors[idx % len(colors)],
            "backgroundColor": colors[idx % len(colors)] + "1a",
            "tension": 0.3,
        })
    
    labels = records[0:max(1, len(records) // 10)]  # Sample labels to avoid crowding
    label_dates = [r.date.strftime("%Y-%m-%d") for r in labels]
    
    return {"datasets": datasets, "labels": [r.date.strftime("%Y-%m-%d") for r in records]}

@app.route("/api/ranking-chart-data")
@login_required
def api_ranking_chart_data():
    import json
    weeks = request.args.get("weeks", "4")
    try:
        weeks = int(weeks)
        if weeks < 1 or weeks > 52:
            weeks = 4
    except ValueError:
        weeks = 4
    
    rankings = pipeline.get_crop_ranking(weeks)
    if not rankings:
        return json.dumps({"labels": [], "datasets": []})
    
    labels = [item["crop"].replace("_", " ").title() for item in rankings]
    profit_margins = [round(item["profit_margin"], 2) for item in rankings]
    predicted_prices = [round(item["predicted_price"], 2) for item in rankings]
    
    return {
        "labels": labels,
        "datasets": [
            {
                "label": "Profit Margin (KES)",
                "data": profit_margins,
                "backgroundColor": "#2563eb",
            },
            {
                "label": "Predicted Price (KES)",
                "data": predicted_prices,
                "backgroundColor": "#16a34a",
            }
        ]
    }

@app.route("/chart/prices")
@login_required
def chart_prices():
    return render_template("chart_prices.html")

@app.route("/chart/ranking")
@login_required
def chart_ranking():
    weeks = request.args.get("weeks", "4")
    try:
        weeks = int(weeks)
        if weeks < 1 or weeks > 52:
            weeks = 4
    except ValueError:
        weeks = 4
    return render_template("chart_ranking.html", weeks=weeks)


# ── Notifications ──────────────────────────────────────────────────────────────

@app.context_processor
def inject_unread_count():
    """Make unread notification count available in every template."""
    if current_user.is_authenticated:
        count = get_unread_count(current_user.id)
        return {"unread_notifications": count}
    return {"unread_notifications": 0}


@app.route("/notifications")
@login_required
def notifications():
    with SessionLocal() as session:
        notifs = (
            session.query(Notification)
            .filter_by(user_id=current_user.id)
            .order_by(Notification.created_at.desc())
            .limit(100)
            .all()
        )
        # Mark all as read on page open
        for n in notifs:
            n.is_read = 1
        session.commit()
        # Detach for template rendering
        notif_list = [
            {
                "id": n.id,
                "category": n.category,
                "crop": n.crop,
                "title": n.title,
                "body": n.body,
                "is_read": n.is_read,
                "created_at": n.created_at,
            }
            for n in notifs
        ]
    return render_template("notifications.html", notifications=notif_list)


@app.route("/notifications/mark-read/<int:notif_id>", methods=["POST"])
@login_required
def mark_notification_read(notif_id):
    with SessionLocal() as session:
        n = session.query(Notification).filter_by(id=notif_id, user_id=current_user.id).first()
        if n:
            n.is_read = 1
            session.commit()
    return redirect(url_for("notifications"))


@app.route("/notifications/clear", methods=["POST"])
@login_required
def clear_notifications():
    with SessionLocal() as session:
        session.query(Notification).filter_by(user_id=current_user.id).delete()
        session.commit()
    flash("All notifications cleared.")
    return redirect(url_for("notifications"))


if __name__ == "__main__":
    seed_default_admin()
    app.run(debug=True, port=5000)
