import csv
import io
import re
from datetime import datetime, time

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .models import AlertRead, Complaint, Purchase, Refund, RefundEvent, Scan, User, Warranty, db, today
from .services import attachment, chart_data, choice, day, field, money, score_url

main = Blueprint("main", __name__)
CATEGORIES = ("Electronics", "Home", "Fashion", "Groceries", "Health", "Travel", "Services", "Other")
PAYMENTS = ("UPI", "Credit card", "Debit card", "Cash", "Bank transfer", "Wallet", "Other")
STATUSES = ("Pending", "Processing", "Completed", "Rejected")
COMPLAINTS = ("Defective product", "Non-delivery", "Delayed refund", "Billing issue", "Misleading listing", "Other")
MODULES = {
    "purchases": (Purchase, "Purchases", "purchase", "package", "Keep orders and receipts together."),
    "warranties": (Warranty, "Warranties", "warranty", "shield-check", "See what is covered and when coverage ends."),
    "refunds": (Refund, "Refunds", "refund", "rotate-ccw", "Record retailer updates here as you receive them."),
    "scans": (Scan, "Website checker", "scan", "scan-search", "Check shopping links for visible warning signs."),
    "complaints": (Complaint, "Complaints", "complaint", "file-pen-line", "Prepare and save letters for sellers."),
}


def owned(model):
    return db.select(model).where(model.user_id == current_user.id)


def records(model):
    return db.session.scalars(owned(model).order_by(model.id.desc())).all()


def one(model, item_id):
    result = db.session.scalar(owned(model).where(model.id == item_id))
    if result is None:
        abort(404)
    return result


@main.before_request
def check_session_version():
    if current_user.is_authenticated and session.get("version") != current_user.session_version:
        logout_user()


@main.get("/")
def landing():
    return render_template("landing.html")

@main.get("/google52a54f3614b740ae.html")
def google_verification():
    return Response("google-site-verification: google52a54f3614b740ae.html", mimetype="text/plain")


def email_field():
    email = field("email", 254).lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid email address.")
    return email


def new_password():
    password = request.form.get("new_password", "")
    if not 12 <= len(password) <= 128:
        raise ValueError("Use a password with 12–128 characters.")
    if password != request.form.get("confirm_password"):
        raise ValueError("The passwords must match.")
    return generate_password_hash(password)


def start_session(user):
    session.clear()
    login_user(user)
    session.permanent = True
    session["version"] = user.session_version
    return redirect(url_for("main.dashboard"))


@main.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        try:
            user = User(name=field("name", 100), email=email_field(), password_hash=new_password())
            db.session.add(user)
            db.session.commit()
            return start_session(user)
        except ValueError as exc:
            flash(str(exc), "error")
        except IntegrityError:
            db.session.rollback()
            flash("That email is already registered.", "error")
    return render_template("auth.html", title="Create your account")


@main.route("/login", methods=["GET", "POST"])
def sign_in():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db.session.scalar(db.select(User).where(User.email == email))
        if user and len(password) <= 128 and check_password_hash(user.password_hash, password):
            return start_session(user)
        flash("The email or password is incorrect.", "error")
    return render_template("auth.html", title="Welcome back")


@main.post("/logout")
@login_required
def sign_out():
    logout_user()
    session.clear()
    return redirect(url_for("main.landing"))


@main.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        try:
            if request.form.get("action") == "password":
                password = request.form.get("password", "")
                if len(password) > 128 or not check_password_hash(current_user.password_hash, password):
                    raise ValueError("The current password is incorrect.")
                current_user.password_hash = new_password()
                current_user.session_version += 1
                db.session.commit()
                flash("Password updated.", "success")
                session["version"] = current_user.session_version
                return redirect(url_for("main.settings"))
            name, email = field("name", 100), email_field()
            theme = choice("theme", ("light", "dark"))
            current_user.name, current_user.email, current_user.theme = name, email, theme
            db.session.commit()
            flash("Settings saved.", "success")
            return redirect(url_for("main.settings"))
        except ValueError as exc:
            flash(str(exc), "error")
        except IntegrityError:
            db.session.rollback()
            flash("That email is already registered.", "error")
    return render_template("settings.html", title="Settings")


def purchase_query():
    statement = owned(Purchase)
    search = request.args.get("q", "").strip()[:120]
    category = request.args.get("category")
    if search:
        statement = statement.where(or_(*(column.icontains(search, autoescape=True) for column in
                                         (Purchase.product, Purchase.seller, Purchase.order_id))))
    if category in CATEGORIES:
        statement = statement.where(Purchase.category == category)
    options = {"oldest": Purchase.bought.asc(), "highest": Purchase.amount.desc(),
               "lowest": Purchase.amount.asc()}
    return statement.order_by(options.get(request.args.get("sort"), Purchase.bought.desc()), Purchase.id.desc())


def module_info(module):
    if module not in MODULES:
        abort(404)
    return MODULES[module]


@main.get("/records/<module>")
@login_required
def listing(module):
    model, title, singular, icon, description = module_info(module)
    items = db.session.scalars(purchase_query()).all() if model is Purchase else records(model)
    return render_template("records.html", module=module, title=title, singular=singular,
                           icon=icon, description=description, items=items, categories=CATEGORIES)


def record_values(model, item):
    if model is Purchase:
        bought = day("bought")
        if bought > today():
            raise ValueError("Purchase date cannot be in the future.")
        amount = money()
        if item:
            highest_refund = db.session.scalar(db.select(db.func.max(Refund.amount))
                                               .where(Refund.purchase_id == item.id))
            if highest_refund and amount < highest_refund:
                raise ValueError("The purchase amount must cover each linked refund.")
        return dict(product=field("product"), seller=field("seller"), bought=bought,
                    category=choice("category", CATEGORIES), amount=amount, order_id=field("order_id", 100),
                    payment=choice("payment", PAYMENTS), **attachment())
    if model in (Warranty, Refund):
        purchase_id = request.form.get("purchase_id", type=int)
        purchase = db.session.scalar(owned(Purchase).where(Purchase.id == purchase_id))
        if not purchase:
            raise ValueError("Choose one of your purchases.")
        if model is Warranty:
            start, expiry = day("start"), day("expiry")
            if expiry < start:
                raise ValueError("Expiry must be on or after the warranty start.")
            return dict(purchase_id=purchase.id, start=start, expiry=expiry, **attachment())
        requested, expected = day("requested"), day("expected")
        if expected < requested or requested > today():
            raise ValueError("Use a request date through today and an expected date on or after it.")
        amount = money()
        if amount > purchase.amount:
            raise ValueError("The refund amount cannot exceed the purchase amount.")
        return dict(purchase_id=purchase.id, amount=amount, reason=field("reason", 2000),
                    requested=requested, expected=expected, status=choice("status", STATUSES))
    if model is Scan:
        url, score, indicators = score_url(field("url", 2048))
        return dict(url=url, score=score, indicators=indicators)
    if item:
        return dict(letter=field("letter", 10000))
    details = {name: field(name, limit) for name, limit in {
        "customer": 120, "contact": 255, "seller": 120, "seller_contact": 255,
        "product": 120, "order_id": 100, "problem": 3000, "resolution": 1500,
    }.items()}
    details["category"] = choice("category", COMPLAINTS)
    letter = (
        f"{details['customer']}\n{details['contact']}\n{today():%d %B %Y}\n\n"
        f"To the Customer Service Team\n{details['seller']}\n{details['seller_contact']}\n\n"
        f"Subject: {details['category']} regarding {details['product']} (Order {details['order_id']})\n\n"
        f"Dear Customer Service Team,\n\nI am writing about my purchase of {details['product']} "
        f"under order {details['order_id']}.\n\n{details['problem']}\n\n"
        f"I request the following resolution: {details['resolution']}\n\n"
        "Please acknowledge this letter and let me know the next steps and expected response date. "
        f"I can provide the order receipt and related documentation on request.\n\n"
        f"Sincerely,\n{details['customer']}"
    )
    return dict(product=details["product"], details=details, letter=letter)


@main.route("/records/<module>/new", methods=["GET", "POST"])
@main.route("/records/<module>/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit(module, item_id=None):
    model, _, singular, _, _ = module_info(module)
    item = one(model, item_id) if item_id is not None else None
    if item is not None and model is Scan:
        abort(404)
    if request.method == "POST":
        try:
            values = record_values(model, item)
        except ValueError as exc:
            flash(str(exc), "error")
        else:
            previous_status = item.status if model is Refund and item else None
            if item is None:
                item = model(user_id=current_user.id)
                db.session.add(item)
            for key, value in values.items():
                setattr(item, key, value)
            if model is Refund and item.status != previous_status:
                db.session.flush()
                db.session.add(RefundEvent(refund_id=item.id, status=item.status))
            db.session.commit()
            flash("Assessment saved." if model is Scan else "Record saved.", "success")
            return redirect(url_for("main.detail", module=module, item_id=item.id))
    return render_template("edit.html", title=("Edit " if item else "New ") + singular, item=item,
                           module=module, categories=CATEGORIES, payments=PAYMENTS, statuses=STATUSES,
                           complaint_types=COMPLAINTS, purchases=records(Purchase) if model in (Warranty, Refund) else [])


@main.get("/records/<module>/<int:item_id>")
@login_required
def detail(module, item_id):
    model, _, singular, icon, _ = module_info(module)
    item = one(model, item_id)
    timeline = db.session.scalars(db.select(RefundEvent).where(RefundEvent.refund_id == item.id)
                                  .order_by(RefundEvent.id)).all() if model is Refund else []
    return render_template("detail.html", module=module, item=item, title=singular.capitalize(),
                           icon=icon, timeline=timeline)


@main.post("/records/<module>/<int:item_id>/delete")
@login_required
def delete(module, item_id):
    model, *_ = module_info(module)
    db.session.delete(one(model, item_id))
    db.session.commit()
    flash("Record deleted.", "success")
    return redirect(url_for("main.listing", module=module))


@main.get("/records/<module>/<int:item_id>/download")
@login_required
def download(module, item_id):
    model, *_ = module_info(module)
    item = one(model, item_id)
    if model is Complaint:
        return send_file(io.BytesIO(item.letter.encode("utf-8")), mimetype="text/plain",
                         as_attachment=True, download_name="consumer-complaint.txt")
    if model not in (Purchase, Warranty) or not item.filename:
        abort(404)
    return send_file(io.BytesIO(item.document), mimetype="application/octet-stream",
                     as_attachment=True, download_name=item.filename)


@main.get("/purchases/export")
@login_required
def export():
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Product", "Seller", "Purchase date", "Category", "Amount INR", "Order ID", "Payment"])
    for item in db.session.scalars(purchase_query()):
        fields = [item.product, item.seller, str(item.bought), item.category,
                  f"{item.amount // 100}.{item.amount % 100:02d}", item.order_id, item.payment]
        writer.writerow(["'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
                         for value in fields])
    return Response("\ufeff" + stream.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="purchases.csv"'})


def get_alerts(warranties, refunds):
    read = set(db.session.scalars(db.select(AlertRead.key).where(AlertRead.user_id == current_user.id)))
    alerts = []
    for module, items in (
        ("warranties", [(w, w.expiry, "Warranty expires") for w in warranties if w.status == "Expiring soon"]),
        ("refunds", [(r, r.expected, "Refund overdue since") for r in refunds if r.overdue]),
    ):
        for item, deadline, message in items:
            key = f"{module}:{item.id}:{deadline}"
            alerts.append(dict(key=key, read=key in read, title=item.purchase.product,
                               message=message, deadline=deadline, module=module, id=item.id))
    return sorted(alerts, key=lambda alert: alert["deadline"])


@main.route("/notifications", methods=["GET", "POST"])
@login_required
def notifications():
    alerts = get_alerts(records(Warranty), records(Refund))
    if request.method == "POST":
        key = request.form.get("key")
        if not any(alert["key"] == key for alert in alerts):
            abort(404)
        if request.form.get("state") == "read":
            statement = insert(AlertRead).values(user_id=current_user.id, key=key).on_conflict_do_nothing()
        elif request.form.get("state") == "unread":
            statement = db.delete(AlertRead).where(AlertRead.user_id == current_user.id, AlertRead.key == key)
        else:
            abort(400)
        db.session.execute(statement)
        db.session.commit()
        return redirect(url_for("main.notifications"))
    return render_template("notifications.html", title="Notifications", alerts=alerts)


@main.get("/dashboard")
@login_required
def dashboard():
    purchases, warranties, refunds, scans, complaints = map(records, (Purchase, Warranty, Refund, Scan, Complaint))
    activity = [(item.created, name, item.id, label(item)) for items, name, label in (
        (purchases, "purchases", lambda item: item.product),
        (warranties, "warranties", lambda item: item.purchase.product),
        (refunds, "refunds", lambda item: item.purchase.product),
        (scans, "scans", lambda item: item.url),
        (complaints, "complaints", lambda item: item.product),
    ) for item in items]
    activity.sort(reverse=True)
    alerts = get_alerts(warranties, refunds)
    return render_template("dashboard.html", title="Dashboard",
                           totals=(len(purchases), sum(p.amount for p in purchases),
                                   sum(w.status in ("Active", "Expiring soon") for w in warranties),
                                   sum(r.status in ("Pending", "Processing") for r in refunds)),
                           charts=chart_data(purchases, warranties, refunds, scans)[:2],
                           alerts=alerts, activity=activity[:6])


@main.get("/analytics")
@login_required
def analytics():
    start = end = None
    try:
        from datetime import date
        start = date.fromisoformat(request.args["from"]) if request.args.get("from") else None
        end = date.fromisoformat(request.args["to"]) if request.args.get("to") else None
        if start and end and start > end:
            raise ValueError
    except ValueError:
        flash("Enter a valid date range.", "error")
        start = end = None
    def filtered(model, column):
        statement = owned(model)
        bounds = (start, end)
        if model is Scan:
            bounds = (datetime.combine(start, time.min) if start else None,
                      datetime.combine(end, time.max) if end else None)
        lower, upper = bounds
        if lower:
            statement = statement.where(column >= lower)
        if upper:
            statement = statement.where(column <= upper)
        return db.session.scalars(statement).all()
    charts = chart_data(filtered(Purchase, Purchase.bought), filtered(Warranty, Warranty.start),
                        filtered(Refund, Refund.requested), filtered(Scan, Scan.created))
    return render_template("analytics.html", title="Analytics", charts=charts)
