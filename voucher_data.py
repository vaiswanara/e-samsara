from datetime import date
from decimal import Decimal, InvalidOperation


def valid_voucher_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def voucher_amount(value):
    try:
        amount = Decimal(str(value))
        if amount.is_finite() and amount >= 0 and amount == amount.quantize(Decimal("0.01")):
            return amount
    except InvalidOperation:
        pass
    raise ValueError("Enter non-negative voucher amounts with at most two decimal places.")


def balanced_total(amounts_and_sides):
    totals = {"Dr": Decimal(0), "Cr": Decimal(0)}
    for value, side in amounts_and_sides:
        if side not in totals:
            raise ValueError("Voucher entries must be Debit or Credit.")
        totals[side] += voucher_amount(value)
    if totals["Dr"] <= 0 or totals["Dr"] != totals["Cr"]:
        raise ValueError(f"Voucher debits ({totals['Dr']}) and credits ({totals['Cr']}) must balance.")
    return float(totals["Dr"])


def next_voucher_number(conn, kind, voucher_date):
    return str(conn.execute("""
        SELECT COALESCE(MAX(CAST(voucher_number AS INTEGER)), 0) + 1
        FROM vouchers
        WHERE voucher_type = ? AND strftime('%Y', date) = strftime('%Y', ?)
    """, (kind, voucher_date)).fetchone()[0])
