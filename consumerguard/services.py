import ipaddress
import re
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

from flask import request
from werkzeug.utils import secure_filename


def field(name, limit=120):
    value = request.form.get(name, "").strip()
    if not value or len(value) > limit:
        raise ValueError(f"{name.replace('_', ' ').capitalize()} must contain 1–{limit} characters.")
    return value


def choice(name, options):
    value = field(name)
    if value not in options:
        raise ValueError(f"Choose a valid {name}.")
    return value


def day(name):
    try:
        return date.fromisoformat(request.form.get(name, ""))
    except ValueError:
        raise ValueError(f"Enter a valid {name.replace('_', ' ')} date.") from None


def money():
    try:
        value = Decimal(field("amount", 20))
        if value.is_finite() and 0 < value <= 100_000_000 and value == value.quantize(Decimal(".01")):
            return int(value * 100)
    except InvalidOperation:
        pass
    raise ValueError("Enter an amount from ₹0.01 to ₹100,000,000 with up to two decimals.")


def attachment():
    upload = request.files.get("document")
    if not upload or not upload.filename:
        return {}
    name = secure_filename(upload.filename)
    data = upload.stream.read(5 * 1024 * 1024 + 1)
    signatures = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff",
                  ".jpeg": b"\xff\xd8\xff"}
    signature = signatures.get(Path(name).suffix.lower())
    if not signature or not data.startswith(signature) or len(data) > 5 * 1024 * 1024:
        raise ValueError("Upload a PDF, PNG or JPEG document up to 5 MB.")
    return {"filename": name[-200:], "document": data}


def score_url(raw):
    if re.search(r"[\s\\\x00-\x1f\x7f]", raw):
        raise ValueError("Enter a URL without spaces or backslashes.")
    candidate = raw if "://" in raw else f"https://{raw}"
    try:
        parts = urlsplit(candidate)
        host = (parts.hostname or "").encode("idna").decode("ascii").rstrip(".")
        port = parts.port
    except ValueError:
        raise ValueError("Enter a valid shopping website URL.") from None
    if parts.scheme not in ("http", "https") or not host:
        raise ValueError("Enter a valid HTTP or HTTPS URL.")
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False
        labels = host.split(".")
        if len(host) > 253 or len(labels) < 2 or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
        ) or labels[-1].isdigit():
            raise ValueError("Enter a valid website domain.")
    rules = [
        (parts.scheme == "http", 35, "HTTP is specified instead of HTTPS."),
        (is_ip, 35, "The URL uses a numeric IP address instead of a domain."),
        (parts.username is not None, 40, "User information before the host can obscure the destination."),
        (port is not None and port != (443 if parts.scheme == "https" else 80), 15,
         "The URL specifies a nonstandard web port."),
        ("xn--" in host, 20, "The internationalized domain may resemble another domain."),
        (host.count(".") >= 4, 15, "The host has several subdomains. Verify the registered domain."),
        (len(host) >= 45, 15, "The unusually long hostname warrants a closer look."),
        (bool(re.search(r"(verify|clearance|free-gift|flash-sale)", host)), 15,
         "The hostname contains promotional or verification wording."),
    ]
    indicators = [{"points": points, "text": message} for matched, points, message in rules if matched]
    display_host = f"[{host}]" if ":" in host else host
    origin = f"{parts.scheme}://{display_host}" + (f":{port}" if port is not None else "")
    return origin, min(100, sum(item["points"] for item in indicators)), indicators


def chart_data(purchases, warranties, refunds, scans):
    months, categories = Counter(), Counter()
    for purchase in sorted(purchases, key=lambda item: item.bought):
        value = purchase.amount / 100
        months[purchase.bought.strftime("%Y-%m")] += value
        categories[purchase.category] += value
    scan_dates = {}
    for scan in sorted(scans, key=lambda item: item.created):
        month = scan.created.strftime("%Y-%m")
        scan_dates.setdefault(month, Counter())[scan.level] += 1
    return [
        ["Monthly spending (INR)", "line", dict(months)],
        ["Spending by category (INR)", "doughnut", dict(categories)],
        ["Refunds by status", "bar", dict(Counter(item.status for item in refunds))],
        ["Warranty coverage", "doughnut", dict(Counter(item.status for item in warranties))],
        ["Website risk by month", "stacked", list(scan_dates),
         {level: [counts[level] for counts in scan_dates.values()] for level in ("Low", "Moderate", "High")}],
    ]
