"""Read the legacy Tally 9 XML interface on this computer."""

import csv
import io
import re
import subprocess
import threading
import xml.etree.ElementTree as ET

from voucher_data import valid_voucher_date

_EXPORT_LOCK = threading.Lock()


class TallyConnectionError(Exception):
    pass


def tally_port(value):
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]{1,5}", text) or not 1 <= int(text) <= 65535:
        raise ValueError("Enter a Tally port from 1 to 65535.")
    return int(text)


def export_report(port, report, company=None, day=None, accounts=None, format_name="XML",
                  from_date=None, to_date=None, max_filesize=2097152):
    envelope = ET.Element("ENVELOPE")
    ET.SubElement(ET.SubElement(envelope, "HEADER"), "TALLYREQUEST").text = "Export Data"
    payload = ET.SubElement(ET.SubElement(envelope, "BODY"), "EXPORTDATA")
    description = ET.SubElement(payload, "REQUESTDESC")
    ET.SubElement(description, "REPORTNAME").text = report
    variables = ET.SubElement(description, "STATICVARIABLES")
    ET.SubElement(variables, "SVEXPORTFORMAT").text = f"$$SysName:{format_name}"
    if company:
        ET.SubElement(variables, "SVCURRENTCOMPANY").text = company
    if accounts:
        ET.SubElement(variables, "ACCOUNTTYPE").text = accounts
    if from_date and to_date:
        ET.SubElement(variables, "SVFROMDATE").text = from_date.replace("-", "")
        ET.SubElement(variables, "SVTODATE").text = to_date.replace("-", "")
    elif day:
        for name in ("SVCURRENTDATE", "SVFROMDATE", "SVTODATE"):
            ET.SubElement(variables, name).text = day.replace("-", "")
    address = f"http://127.0.0.1:{port}/"
    try:
        with _EXPORT_LOCK:
            result = subprocess.run([
                "curl.exe", "--noproxy", "*", "--http1.0", "--http0.9", "--silent", "--show-error",
                "--connect-timeout", "2", "--max-time", "12", "--max-filesize", str(max_filesize),
                "-H", "Content-Type: text/xml", "-H", "Connection: close", "--data-binary", "@-", address,
            ], input=ET.tostring(envelope, encoding="us-ascii", xml_declaration=False), capture_output=True, timeout=15)
    except FileNotFoundError as error:
        raise TallyConnectionError("Windows curl.exe is required for a live Tally connection.") from error
    except subprocess.TimeoutExpired as error:
        raise TallyConnectionError("Tally did not finish sending the report. You can import its Day Book XML.") from error
    if result.returncode:
        if result.stdout:
            raise TallyConnectionError("Tally sent an incomplete report. Try again or import its Day Book XML.")
        raise TallyConnectionError(f"Could not read Tally on port {port}. Open Tally and check its server port.")
    return result.stdout


def parse_tally_report(raw):
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)\b", raw.replace(b"\x00", b""), re.IGNORECASE):
        raise TallyConnectionError("Tally returned an unsupported XML document.")
    try:
        try:
            response = ET.fromstring(raw)
        except ET.ParseError:
            # Tally 9 may include ASCII control references in other export fields.
            response = ET.fromstring(re.sub(rb"&#(?:[0-8]|11|12|1[4-9]|2[0-9]|3[01]);", b"", raw))
    except (ET.ParseError, LookupError, ValueError) as error:
        raise TallyConnectionError("Tally did not return a readable XML report. You can import an exported XML file.") from error
    message = response.findtext(".//LINEERROR")
    if message:
        raise TallyConnectionError(message.strip())
    if response.tag != "ENVELOPE":
        raise TallyConnectionError("The selected port did not return a Tally report.")
    return response


def export_xml(port, report, company=None, day=None, accounts=None):
    return parse_tally_report(export_report(port, report, company, day, accounts))


def open_companies(port):
    response = export_xml(port, "List of Companies")
    return sorted({node.text.strip() for node in response.iter("COMPANYNAME") if node.text and node.text.strip()}, key=str.casefold)


def confirm_company(response, company):
    if response.findtext(".//SVCURRENTCOMPANY", "").strip() != company:
        raise TallyConnectionError("Tally did not confirm the selected company for this report.")


def read_day_book(port, company, day):
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Select a Tally company.")
    if not isinstance(day, str) or not valid_voucher_date(day):
        raise ValueError("Choose a valid voucher date.")
    response = export_xml(port, "Day Book", company, day)
    confirm_company(response, company)
    native_date = day.replace("-", "")
    return [voucher for voucher in response.iter("VOUCHER") if voucher.findtext("DATE", "").strip() in (native_date, day)]


def day_book(port, company, day):
    included = ET.Element("ENVELOPE")
    skipped = 0
    ledgers = set()
    for voucher in read_day_book(port, company, day):
        if any(voucher.findtext(tag, "").strip().lower() == "yes" for tag in ("ISOPTIONAL", "ISCANCELLED", "ISDELETED")):
            skipped += 1
            continue
        included.append(voucher)
        party = voucher.findtext("PARTYLEDGERNAME", "").strip()
        if party:
            ledgers.add(party)
        lines = voucher.findall(".//ALLLEDGERENTRIES.LIST") or voucher.findall(".//LEDGERENTRIES.LIST")
        ledgers.update(name for line in lines if (name := line.findtext("LEDGERNAME", "").strip()))
    return {"xml": ET.tostring(included, encoding="utf-8"), "company": company, "date": day,
            "vouchers": len(included), "excluded": skipped, "ledgers": sorted(ledgers, key=str.casefold)}


def read_voucher_register(port, company, from_date, to_date, max_filesize=5242880):
    """Read vouchers for a date range via Tally 7.2's Voucher Register report."""
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Select a Tally company.")
    if not (valid_voucher_date(from_date) and valid_voucher_date(to_date)):
        raise ValueError("Choose valid From and To dates.")
    if from_date > to_date:
        raise ValueError("From date must be on or before To date.")
    raw = export_report(port, "Voucher Register", company,
                        from_date=from_date, to_date=to_date, max_filesize=max_filesize)
    response = parse_tally_report(raw)
    confirm_company(response, company)
    return list(response.iter("VOUCHER"))


def account_rows(root, tag, *, group_details=False, opening_balance=False):
    records = {}
    for entry in root.iter(tag):
        name = (entry.get("NAME") or entry.findtext("NAME", "")).strip()
        if name:
            record = {"name": name, "parent": entry.findtext("PARENT", "").strip()}
            if group_details:
                record["revenue"] = entry.findtext("ISREVENUE", "").strip().casefold()
                record["deemed_positive"] = entry.findtext("ISDEEMEDPOSITIVE", "").strip().casefold()
            if opening_balance:
                record["opening_balance"] = entry.findtext("OPENINGBALANCE", "").strip()
            records[name.casefold()] = record
    return sorted(records.values(), key=lambda item: item["name"].casefold())


def account_names(port, company, groups):
    payload = export_report(port, "List of Accounts", company, accounts="Ledgers", format_name="ASCII")
    if payload.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
        parse_tally_report(payload)
        raise TallyConnectionError("Tally did not return an ASCII chart of accounts.")
    try:
        text = payload.decode("utf-16" if payload.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeDecodeError:
        text = payload.decode("cp1252", errors="replace")
    group_names = {item["name"].casefold() for item in groups}
    names = {row[0].strip() for row in csv.reader(io.StringIO(text)) if len(row) >= 2 and row[0].strip()}
    if payload and not names:
        raise TallyConnectionError("Tally did not return a readable list of ledger names.")
    return sorted((name for name in names if name.casefold() not in group_names), key=str.casefold)


def live_chart(port, company, snapshot=None, *, group_details=False, opening_balance=False):
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Select a Tally company.")
    groups_xml = export_xml(port, "List of Accounts", company, accounts="Groups")
    confirm_company(groups_xml, company)
    groups = account_rows(groups_xml, "GROUP", group_details=group_details)
    if snapshot is None:
        try:
            ledger_xml = export_xml(port, "List of Accounts", company, accounts="Ledgers")
            confirm_company(ledger_xml, company)
            return {"company": company, "groups": groups,
                    "ledgers": account_rows(ledger_xml, "LEDGER", opening_balance=opening_balance),
                    "group_source": "Live Tally"}
        except TallyConnectionError:
            pass
    parents = {row["name"].casefold(): row["parent"] for row in snapshot["ledgers"]} if snapshot else {}
    ledgers = [{"name": name, "parent": parents.get(name.casefold(), "")} for name in account_names(port, company, groups)]
    group_source = f"Master.xml ({snapshot['date']})" if snapshot else ""
    return {"company": company, "groups": groups, "ledgers": ledgers, "group_source": group_source}


def view_vouchers(entries):
    result = []
    for entry in entries:
        lines = entry.findall("ALLLEDGERENTRIES.LIST") or entry.findall("LEDGERENTRIES.LIST")
        postings = []
        for line in lines:
            text = line.findtext("AMOUNT", "").strip()
            is_debit = line.findtext("ISDEEMEDPOSITIVE", "").strip().casefold()
            side = "Dr" if is_debit == "yes" or (not is_debit and text.startswith("-")) else "Cr"
            amount = text.lstrip("+-") if re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", text) else ""
            postings.append({"ledger": line.findtext("LEDGERNAME", "").strip(), "side": side, "amount": amount})
        flags = {tag for tag in ("ISOPTIONAL", "ISCANCELLED", "ISDELETED")
                 if entry.findtext(tag, "").strip().casefold() == "yes"}
        raw_date = entry.findtext("DATE", "").strip()
        day = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}" if len(raw_date) == 8 else raw_date
        result.append({"date": day, "id": entry.findtext("GUID") or entry.get("REMOTEID", ""),
                       "type": entry.findtext("VOUCHERTYPENAME") or entry.get("VCHTYPE", ""),
                       "number": entry.findtext("VOUCHERNUMBER", ""), "narration": entry.findtext("NARRATION", ""),
                       "optional": "ISOPTIONAL" in flags, "cancelled": bool(flags & {"ISCANCELLED", "ISDELETED"}),
                       "postings": postings})
    return result
