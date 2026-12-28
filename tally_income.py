"""Build income and expenditure from posted Tally voucher lines."""

from datetime import date, timedelta
from decimal import Decimal

import tally_live
from sync_tally_masters import BASE_NATURE
from voucher_data import valid_voucher_date


BASE_GROUPS = {name.casefold(): nature for name, nature in BASE_NATURE.items()}
REPORT_NATURES = {"Income", "Expenses"}
MAX_PERIOD_DAYS = 366


def report_period(start, end):
    if not (valid_voucher_date(start) and valid_voucher_date(end)):
        raise ValueError("Choose valid From and To dates.")
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    days = (last - first).days + 1
    if not 1 <= days <= MAX_PERIOD_DAYS:
        raise ValueError("Choose a date range of 1 to 366 days, from earliest to latest.")
    return first, days


def group_hierarchy(group_name, groups):
    parents = []
    visited = set()
    while group_name:
        key = group_name.casefold()
        if key in visited:
            break
        visited.add(key)
        group = groups.get(key)
        parents.append(group["name"] if group else group_name)
        if key in BASE_GROUPS:
            return BASE_GROUPS[key], parents
        if not group:
            break
        group_name = group["parent"]
        if not group_name or group_name.casefold() == "primary":
            if group.get("revenue") == "yes":
                kind = "Expenses" if group.get("deemed_positive") == "yes" else "Income"
                return kind, parents
            if group.get("revenue") == "no":
                return "Balance sheet", parents
    return None, parents


def live_income_report(port, company, first, days, chart):
    groups = {group["name"].casefold(): group for group in chart["groups"]}
    accounts = {}
    for ledger in chart["ledgers"]:
        nature, parents = group_hierarchy(ledger["parent"], groups)
        accounts[ledger["name"].casefold()] = {"name": ledger["name"], "parents": parents, "nature": nature}

    vouchers = []
    unclassified = set()
    invalid_amounts = 0
    for offset in range(days):
        day = (first + timedelta(days=offset)).isoformat()
        try:
            entries = tally_live.read_day_book(port, company, day)
        except tally_live.TallyConnectionError as error:
            raise tally_live.TallyConnectionError(f"The report stopped at {day}. {error}") from error
        for voucher in tally_live.view_vouchers(entries):
            if voucher["optional"] or voucher["cancelled"]:
                continue
            postings = []
            for line in voucher["postings"]:
                account = accounts.get(line["ledger"].casefold())
                if not account or not account["nature"]:
                    unclassified.add(line["ledger"] or "Unnamed ledger")
                    continue
                nature = account["nature"]
                if nature not in REPORT_NATURES:
                    continue
                minor_units = Decimal(line["amount"]) * 100 if line["amount"] else None
                if minor_units is None or minor_units != minor_units.to_integral_value():
                    invalid_amounts += 1
                    continue
                positive_side = "Cr" if nature == "Income" else "Dr"
                amount = int(minor_units) if line["side"] == positive_side else -int(minor_units)
                postings.append({"ledger": account["name"], "side": line["side"], "minor_units": amount})
            if postings:
                vouchers.append({**voucher, "postings": postings})

    return {"company": company, "from_date": first.isoformat(),
            "to_date": (first + timedelta(days=days - 1)).isoformat(),
            "group_source": chart["group_source"], "vouchers": vouchers,
            "ledgers": [account for account in accounts.values() if account["nature"] in REPORT_NATURES],
            "unclassified": sorted(unclassified, key=str.casefold), "invalid_amounts": invalid_amounts}
