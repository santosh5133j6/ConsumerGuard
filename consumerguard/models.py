from datetime import datetime, timedelta, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.orm import declared_attr
from sqlalchemy.engine import Engine

db = SQLAlchemy()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today():
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()


@event.listens_for(Engine, "connect")
def enable_foreign_keys(connection, _):
    connection.execute("PRAGMA foreign_keys=ON")


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)
    theme = db.Column(db.String(10), default="light", nullable=False)
    session_version = db.Column(db.Integer, default=0, nullable=False)


class Owned:
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    created = db.Column(db.DateTime, default=now, nullable=False)


class Attachment:
    filename = db.Column(db.String(255))
    @declared_attr
    def document(cls):
        return db.deferred(db.Column(db.LargeBinary))


class Purchase(Owned, Attachment, db.Model):
    product = db.Column(db.String(120), nullable=False)
    seller = db.Column(db.String(120), nullable=False)
    bought = db.Column(db.Date, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    order_id = db.Column(db.String(100), nullable=False)
    payment = db.Column(db.String(50), nullable=False)


class LinkedPurchase:
    purchase_id = db.Column(db.ForeignKey("purchase.id", ondelete="CASCADE"), nullable=False, index=True)

    @declared_attr
    def purchase(cls):
        return db.relationship(Purchase)


class Warranty(Owned, LinkedPurchase, Attachment, db.Model):
    __table_args__ = {"sqlite_autoincrement": True}

    start = db.Column(db.Date, nullable=False)
    expiry = db.Column(db.Date, nullable=False)

    @property
    def days(self):
        return (self.expiry - today()).days

    @property
    def status(self):
        if self.days < 0:
            return "Expired"
        if self.start > today():
            return "Scheduled"
        return "Expiring soon" if self.days <= 30 else "Active"


class Refund(Owned, LinkedPurchase, db.Model):
    __table_args__ = {"sqlite_autoincrement": True}

    amount = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.Text, nullable=False)
    requested = db.Column(db.Date, nullable=False)
    expected = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False)

    @property
    def overdue(self):
        return self.status in ("Pending", "Processing") and self.expected < today()


class RefundEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    refund_id = db.Column(db.ForeignKey("refund.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False)
    created = db.Column(db.DateTime, default=now, nullable=False)


class Scan(Owned, db.Model):
    url = db.Column(db.Text, nullable=False)
    score = db.Column(db.Integer, nullable=False)
    indicators = db.Column(db.JSON, nullable=False)

    @property
    def level(self):
        return "High" if self.score >= 60 else "Moderate" if self.score >= 30 else "Low"


class Complaint(Owned, db.Model):
    product = db.Column(db.String(120), nullable=False)
    details = db.Column(db.JSON, nullable=False)
    letter = db.Column(db.Text, nullable=False)


class AlertRead(db.Model):
    user_id = db.Column(db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    key = db.Column(db.String(100), primary_key=True)
