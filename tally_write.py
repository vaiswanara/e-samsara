"""Create, alter, and delete Groups and Ledgers in live Tally 7.2 via XML."""

import re
import subprocess
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

import tally_live


class TallyWriteError(tally_live.TallyConnectionError):
    """Raised when Tally 7.2 rejects or fails a master write request."""


def _validate_name(value, label="name"):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Enter a valid {label}.")
    return value.strip()


def _format_opening_balance(amount, bal_type="Dr"):
    """Format opening balance using Tally 7.2 XML sign convention (negative=Dr, positive=Cr)."""
    try:
        dec = Decimal(str(amount if amount not in (None, "") else 0))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Enter a valid opening balance.") from exc
    if dec == 0:
        return "0.00"
    mag = abs(dec).quantize(Decimal("0.01"))
    side = (bal_type or "Dr").strip().casefold()
    if side == "dr":
        return f"-{mag}"
    if side == "cr":
        return f"{mag}"
    raise ValueError("Opening balance type must be Dr or Cr.")


def _send_import(port, company, message_elements):
    port = tally_live.tally_port(port)
    company = _validate_name(company, "Tally company")

    envelope = ET.Element("ENVELOPE")
    ET.SubElement(ET.SubElement(envelope, "HEADER"), "TALLYREQUEST").text = "Import Data"
    import_data = ET.SubElement(ET.SubElement(envelope, "BODY"), "IMPORTDATA")
    desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(desc, "REPORTNAME").text = "All Masters"
    sv = ET.SubElement(desc, "STATICVARIABLES")
    ET.SubElement(sv, "SVCURRENTCOMPANY").text = company
    req_data = ET.SubElement(import_data, "REQUESTDATA")
    msg = ET.SubElement(req_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
    for elem in message_elements:
        msg.append(elem)

    payload = ET.tostring(envelope, encoding="us-ascii", xml_declaration=False)
    address = f"http://127.0.0.1:{port}/"
    try:
        with tally_live._EXPORT_LOCK:
            result = subprocess.run(
                [
                    "curl.exe", "--noproxy", "*", "--http1.0", "--http0.9", "--silent", "--show-error",
                    "--connect-timeout", "2", "--max-time", "12", "--max-filesize", "1048576",
                    "-H", "Content-Type: text/xml", "-H", "Connection: close",
                    "--data-binary", "@-", address,
                ],
                input=payload,
                capture_output=True,
                timeout=15,
            )
    except FileNotFoundError as exc:
        raise TallyWriteError("Windows curl.exe is required for a live Tally connection.") from exc
    except subprocess.TimeoutExpired as exc:
        raise TallyWriteError("Tally did not finish processing the request.") from exc
    if result.returncode:
        raise TallyWriteError(f"Could not write to Tally on port {port}. Open Tally and check its server port.")
    return _parse_response(result.stdout)


def _int_tag(root, tag):
    text = (root.findtext(f".//{tag}") or "0").strip()
    match = re.search(r"-?\d+", text)
    return int(match.group(0)) if match else 0


def _parse_response(raw):
    if not raw:
        raise TallyWriteError("Tally returned an empty response.")
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)\b", raw.replace(b"\x00", b""), re.IGNORECASE):
        raise TallyWriteError("Tally returned an unsupported XML response.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        cleaned = re.sub(rb"&#(?:[0-8]|11|12|1[4-9]|2[0-9]|3[01]);", b"", raw)
        try:
            root = ET.fromstring(cleaned)
        except ET.ParseError:
            raise TallyWriteError("Tally returned an unreadable response.") from exc

    line_error = (root.findtext(".//LINEERROR") or "").strip()
    if line_error:
        raise TallyWriteError(line_error)

    summary = {
        "created": _int_tag(root, "CREATED"),
        "altered": _int_tag(root, "ALTERED"),
        "deleted": _int_tag(root, "DELETED"),
        "ignored": _int_tag(root, "IGNORED"),
        "errors": _int_tag(root, "ERRORS"),
    }
    if summary["errors"] > 0:
        raise TallyWriteError(f"Tally rejected the master update ({summary['errors']} error(s)).")
    return summary


def _set_name(elem, name):
    ET.SubElement(elem, "NAME").text = name


def _master_exists(port, company, kind, name):
    chart = tally_live.live_chart(port, company)
    target = name.casefold()
    return any(row["name"].casefold() == target for row in chart[kind])


def create_group(port, company, name, parent, *, check_exists=True):
    name = _validate_name(name, "group name")
    parent = _validate_name(parent, "parent group")
    if check_exists and _master_exists(port, company, "groups", name):
        raise TallyWriteError(f"Group '{name}' already exists in Tally.")
    elem = ET.Element("GROUP", {"NAME": name, "ACTION": "Create"})
    _set_name(elem, name)
    ET.SubElement(elem, "PARENT").text = "" if parent.casefold() == "primary" else parent
    res = _send_import(port, company, [elem])
    if res["created"] < 1 and res["altered"] < 1:
        raise TallyWriteError(f"Tally did not create group '{name}'. Check that the parent group exists.")
    return res


def alter_group(port, company, old_name, *, new_name=None, parent=None, check_exists=True):
    old_name = _validate_name(old_name, "existing group name")
    if check_exists and not _master_exists(port, company, "groups", old_name):
        raise TallyWriteError(f"Group '{old_name}' was not found in Tally.")
    elem = ET.Element("GROUP", {"NAME": old_name, "ACTION": "Alter"})
    target_name = new_name.strip() if new_name is not None and new_name.strip() else old_name
    _set_name(elem, target_name)
    if parent is not None:
        clean_parent = parent.strip()
        ET.SubElement(elem, "PARENT").text = "" if clean_parent.casefold() == "primary" else clean_parent
    res = _send_import(port, company, [elem])
    if res["altered"] < 1:
        raise TallyWriteError(f"Tally did not alter group '{old_name}'.")
    return res


def delete_group(port, company, name):
    name = _validate_name(name, "group name")
    raise TallyWriteError(
        f"Direct HTTP Delete is disabled for Tally 7.2 to prevent a Tally crash (c0000005). "
        f"Delete group '{name}' inside Tally 7.2 (Alt + D), then sync to update e-Samsara."
    )


def create_ledger(port, company, name, parent, opening_balance=0.0, opening_balance_type="Dr", *, check_exists=True):
    name = _validate_name(name, "ledger name")
    parent = _validate_name(parent, "parent group")
    if check_exists and _master_exists(port, company, "ledgers", name):
        raise TallyWriteError(f"Ledger '{name}' already exists in Tally.")
    elem = ET.Element("LEDGER", {"NAME": name, "ACTION": "Create"})
    _set_name(elem, name)
    ET.SubElement(elem, "PARENT").text = parent
    ET.SubElement(elem, "OPENINGBALANCE").text = _format_opening_balance(opening_balance, opening_balance_type)
    res = _send_import(port, company, [elem])
    if res["created"] < 1 and res["altered"] < 1:
        raise TallyWriteError(f"Tally did not create ledger '{name}'. Check that the parent group exists.")
    return res


def alter_ledger(port, company, old_name, *, new_name=None, parent=None, opening_balance=None, opening_balance_type=None, narration=None, check_exists=True):
    old_name = _validate_name(old_name, "existing ledger name")
    if check_exists and not _master_exists(port, company, "ledgers", old_name):
        raise TallyWriteError(f"Ledger '{old_name}' was not found in Tally.")
    elem = ET.Element("LEDGER", {"NAME": old_name, "ACTION": "Alter"})
    target_name = new_name.strip() if new_name is not None and new_name.strip() else old_name
    _set_name(elem, target_name)
    if parent is not None and parent.strip():
        ET.SubElement(elem, "PARENT").text = parent.strip()
    if opening_balance is not None:
        ET.SubElement(elem, "OPENINGBALANCE").text = _format_opening_balance(
            opening_balance, opening_balance_type or "Dr"
        )
    if narration is not None:
        ET.SubElement(elem, "NARRATION").text = narration.strip()
    res = _send_import(port, company, [elem])
    if res["altered"] < 1:
        raise TallyWriteError(f"Tally did not alter ledger '{old_name}'.")
    return res


def set_ledger_note(port, company, ledger_name, note_text):
    """Write a short reference note (e.g. e-Samsara Investment ID) into a Tally ledger's Notes/NARRATION."""
    return alter_ledger(port, company, ledger_name, narration=note_text, check_exists=True)


def delete_ledger(port, company, name):
    name = _validate_name(name, "ledger name")
    raise TallyWriteError(
        f"Direct HTTP Delete is disabled for Tally 7.2 to prevent a Tally crash (c0000005). "
        f"Delete ledger '{name}' inside Tally 7.2 (Alt + D), then sync to update e-Samsara."
    )


def _send_voucher_import(port, company, voucher_element):
    port = tally_live.tally_port(port)
    company = _validate_name(company, "Tally company")

    envelope = ET.Element("ENVELOPE")
    ET.SubElement(ET.SubElement(envelope, "HEADER"), "TALLYREQUEST").text = "Import Data"
    import_data = ET.SubElement(ET.SubElement(envelope, "BODY"), "IMPORTDATA")
    desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(desc, "REPORTNAME").text = "Vouchers"
    sv = ET.SubElement(desc, "STATICVARIABLES")
    ET.SubElement(sv, "SVCURRENTCOMPANY").text = company
    req_data = ET.SubElement(import_data, "REQUESTDATA")
    msg = ET.SubElement(req_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
    msg.append(voucher_element)

    payload = ET.tostring(envelope, encoding="us-ascii", xml_declaration=False)
    address = f"http://127.0.0.1:{port}/"
    try:
        with tally_live._EXPORT_LOCK:
            result = subprocess.run(
                [
                    "curl.exe", "--noproxy", "*", "--http1.0", "--http0.9", "--silent", "--show-error",
                    "--connect-timeout", "2", "--max-time", "12", "--max-filesize", "1048576",
                    "-H", "Content-Type: text/xml", "-H", "Connection: close",
                    "--data-binary", "@-", address,
                ],
                input=payload,
                capture_output=True,
                timeout=15,
            )
    except FileNotFoundError as exc:
        raise TallyWriteError("Windows curl.exe is required for a live Tally connection.") from exc
    except subprocess.TimeoutExpired as exc:
        raise TallyWriteError("Tally did not finish processing the voucher.") from exc
    if result.returncode:
        raise TallyWriteError(f"Could not write voucher to Tally on port {port}. Open Tally and check its server port.")
    return _parse_response(result.stdout)


def push_voucher(port, company, voucher, *, action="Create"):
    """Create or alter a single balanced voucher in Tally 7.2 via HTTP XML.

    `voucher` expects:
      date (YYYY-MM-DD), voucher_type, voucher_number (optional), narration (optional),
      party_ledger (optional), remote_id (optional),
      entries: list of dicts with ledger_name, amount (positive), entry_type ('Dr' or 'Cr').
    """
    action = (action or "Create").strip().capitalize()
    if action not in ("Create", "Alter"):
        raise TallyWriteError(
            "Direct HTTP Delete is disabled for Tally 7.2 to prevent a Tally crash (c0000005). "
            "Delete vouchers inside Tally 7.2 (Alt + D), then sync to update e-Samsara."
        )
    vdate = (voucher.get("date") or "").strip().replace("-", "")
    if not re.fullmatch(r"\d{8}", vdate):
        raise ValueError("Voucher date must be valid (YYYY-MM-DD).")
    vtype = _validate_name(voucher.get("voucher_type") or "Journal", "voucher type")
    entries = voucher.get("entries") or []
    if len(entries) < 2:
        raise ValueError("Voucher must have at least two balanced entries.")

    remote_id = (voucher.get("remote_id") or "").strip()
    attrs = {"VCHTYPE": vtype, "ACTION": action}
    if remote_id:
        attrs["REMOTEID"] = remote_id
    elem = ET.Element("VOUCHER", attrs)
    ET.SubElement(elem, "DATE").text = vdate
    ET.SubElement(elem, "EFFECTIVEDATE").text = vdate
    if remote_id:
        ET.SubElement(elem, "GUID").text = remote_id
    ET.SubElement(elem, "VOUCHERTYPENAME").text = vtype
    number = (voucher.get("voucher_number") or "").strip()
    if number:
        ET.SubElement(elem, "VOUCHERNUMBER").text = number
    narration = (voucher.get("narration") or "").strip()
    if narration:
        ET.SubElement(elem, "NARRATION").text = narration
    party = (voucher.get("party_ledger") or "").strip()
    if party:
        ET.SubElement(elem, "PARTYLEDGERNAME").text = party

    dr_total = Decimal("0")
    cr_total = Decimal("0")
    for entry in entries:
        lname = _validate_name(entry.get("ledger_name"), "entry ledger")
        side = (entry.get("entry_type") or "").strip().casefold()
        if side not in ("dr", "cr"):
            raise ValueError(f"Invalid entry side for '{lname}'.")
        amt = abs(Decimal(str(entry.get("amount", 0)))).quantize(Decimal("0.01"))
        if amt <= 0:
            raise ValueError(f"Entry amount for '{lname}' must be greater than zero.")
        if side == "dr":
            dr_total += amt
            is_deemed_pos = "Yes"
            signed_amt = f"-{amt}"
        else:
            cr_total += amt
            is_deemed_pos = "No"
            signed_amt = f"{amt}"
        line = ET.SubElement(elem, "ALLLEDGERENTRIES.LIST")
        ET.SubElement(line, "LEDGERNAME").text = lname
        ET.SubElement(line, "ISDEEMEDPOSITIVE").text = is_deemed_pos
        ET.SubElement(line, "AMOUNT").text = signed_amt

    if dr_total != cr_total:
        raise ValueError(f"Voucher is not balanced (Dr {dr_total} != Cr {cr_total}).")

    res = _send_voucher_import(port, company, elem)
    if action == "Alter" and res["altered"] < 1 and res["created"] < 1:
        # Tally 9 may briefly ignore a voucher alter sent immediately after a master alter.
        import time
        time.sleep(0.35)
        res = _send_voucher_import(port, company, elem)
    if action == "Create" and res["created"] < 1 and res["altered"] < 1:
        raise TallyWriteError(f"Tally did not accept the voucher ({res}). Ensure all ledgers exist in Tally.")
    if action == "Alter" and res["altered"] < 1 and res["created"] < 1:
        raise TallyWriteError(f"Tally did not alter the voucher ({res}).")
    return res
