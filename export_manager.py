"""
export_manager.py - Exports e-Samsara data into Tally-compliant XML, CSV, and SQLite DB
"""
import io
import csv
import sqlite3
import xml.sax.saxutils as saxutils
from datetime import datetime

DB_PATH = "esamsara.db"

def escape_xml(s):
    if not s:
        return ""
    return saxutils.escape(str(s))

def generate_tally_xml(db_path=DB_PATH, year=None, from_date=None, to_date=None, company_name="Srikanth(2023-26)", voucher_ids=None):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    columns = {row[1] for row in cur.execute("PRAGMA table_info(vouchers)")}
    local_id_field = "v.local_id" if "local_id" in columns else "NULL"
    sql = f"""
        SELECT v.id, v.voucher_number, v.voucher_type, v.date, v.narration, v.total_amount,
               v.remote_id, v.alter_id, pl.name as party_name, {local_id_field}
        FROM vouchers v
        LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
    """
    where_clauses = []
    params = []
    if voucher_ids:
        clean_ids = []
        seen = set()
        for raw in voucher_ids:
            try:
                vid = int(raw)
            except (TypeError, ValueError):
                continue
            if vid > 0 and vid not in seen:
                seen.add(vid)
                clean_ids.append(vid)
        if not clean_ids:
            conn.close()
            return ""
        placeholders = ",".join("?" for _ in clean_ids)
        where_clauses.append(f"v.id IN ({placeholders})")
        params.extend(clean_ids)
    else:
        if from_date:
            where_clauses.append("v.date >= ?")
            params.append(str(from_date))
        if to_date:
            where_clauses.append("v.date <= ?")
            params.append(str(to_date))
        if not from_date and not to_date and year:
            where_clauses.append("substr(v.date, 1, 4) = ?")
            params.append(str(year))

    if where_clauses:
        sql += " WHERE " + " AND ".join(where_clauses)
    sql += " ORDER BY v.date ASC, v.id ASC"

    cur.execute(sql, params)
    vouchers = cur.fetchall()

    v_ids = [v[0] for v in vouchers]
    entries_by_vid = {}
    if v_ids:
        placeholders = ",".join("?" for _ in v_ids)
        cur.execute(f"""
            SELECT ve.voucher_id, l.name as ledger_name, ve.amount, ve.entry_type
            FROM voucher_entries ve
            JOIN ledgers l ON ve.ledger_id = l.id
            WHERE ve.voucher_id IN ({placeholders})
            ORDER BY ve.id ASC
        """, v_ids)
        for erow in cur.fetchall():
            vid, lname, amt, etype = erow
            entries_by_vid.setdefault(vid, []).append((lname, amt, etype))

    conn.close()

    company_val = (company_name or "").strip() or "Srikanth(2023-26)"
    xml_lines = [
        '<ENVELOPE>',
        ' <HEADER>',
        '  <TALLYREQUEST>Import Data</TALLYREQUEST>',
        ' </HEADER>',
        ' <BODY>',
        '  <IMPORTDATA>',
        '   <REQUESTDESC>',
        '    <REPORTNAME>Vouchers</REPORTNAME>',
        '    <STATICVARIABLES>',
        f'     <SVCURRENTCOMPANY>{escape_xml(company_val)}</SVCURRENTCOMPANY>',
        '    </STATICVARIABLES>',
        '   </REQUESTDESC>',
        '   <REQUESTDATA>'
    ]

    for v in vouchers:
        vid, vnum, vtype, date_str, narr, total_amt, remote_id, alter_id, party_name, local_id = v
        # Format date as YYYYMMDD
        tally_date = (date_str or "").replace("-", "")
        guid = remote_id or (f"esamsara-{local_id}" if local_id else f"esamsara-{vid}-{tally_date}")
        aid = alter_id or 0
        party = party_name or "Cash"

        xml_lines.append('    <TALLYMESSAGE xmlns:UDF="TallyUDF">')
        xml_lines.append(f'     <VOUCHER REMOTEID={saxutils.quoteattr(guid)} VCHTYPE={saxutils.quoteattr(vtype)} ACTION="Create">')
        xml_lines.append(f'      <DATE>{tally_date}</DATE>')
        xml_lines.append(f'      <GUID>{escape_xml(guid)}</GUID>')
        xml_lines.append(f'      <NARRATION>{escape_xml(narr)}</NARRATION>')
        xml_lines.append(f'      <VOUCHERTYPENAME>{escape_xml(vtype)}</VOUCHERTYPENAME>')
        xml_lines.append(f'      <VOUCHERNUMBER>{escape_xml(vnum)}</VOUCHERNUMBER>')
        xml_lines.append(f'      <PARTYLEDGERNAME>{escape_xml(party)}</PARTYLEDGERNAME>')
        xml_lines.append('      <CSTFORMISSUETYPE/>')
        xml_lines.append('      <CSTFORMRECVTYPE/>')
        xml_lines.append('      <FBTPAYMENTTYPE>Default</FBTPAYMENTTYPE>')
        xml_lines.append('      <VCHGSTCLASS/>')
        xml_lines.append('      <DIFFACTUALQTY>No</DIFFACTUALQTY>')
        xml_lines.append('      <AUDITED>No</AUDITED>')
        xml_lines.append('      <FORJOBCOSTING>No</FORJOBCOSTING>')
        xml_lines.append('      <ISOPTIONAL>No</ISOPTIONAL>')
        xml_lines.append(f'      <EFFECTIVEDATE>{tally_date}</EFFECTIVEDATE>')
        xml_lines.append('      <USEFORINTEREST>No</USEFORINTEREST>')
        xml_lines.append('      <USEFORGAINLOSS>No</USEFORGAINLOSS>')
        xml_lines.append('      <USEFORGODOWNTRANSFER>No</USEFORGODOWNTRANSFER>')
        xml_lines.append('      <USEFORCOMPOUND>No</USEFORCOMPOUND>')
        xml_lines.append(f'      <ALTERID>{aid}</ALTERID>')
        xml_lines.append('      <EXCISEOPENING>No</EXCISEOPENING>')
        xml_lines.append('      <ISCANCELLED>No</ISCANCELLED>')
        xml_lines.append('      <HASCASHFLOW>Yes</HASCASHFLOW>')
        xml_lines.append('      <ISPOSTDATED>No</ISPOSTDATED>')
        xml_lines.append('      <USETRACKINGNUMBER>No</USETRACKINGNUMBER>')
        xml_lines.append('      <ISINVOICE>No</ISINVOICE>')
        xml_lines.append('      <MFGJOURNAL>No</MFGJOURNAL>')
        xml_lines.append('      <HASDISCOUNTS>No</HASDISCOUNTS>')
        xml_lines.append('      <ASPAYSLIP>No</ASPAYSLIP>')
        xml_lines.append('      <ISDELETED>No</ISDELETED>')
        xml_lines.append('      <ASORIGINAL>No</ASORIGINAL>')

        # Ledger entries
        v_entries = entries_by_vid.get(vid, [])
        for lname, amt, etype in v_entries:
            is_pos = "Yes" if etype == "Dr" else "No"
            # Tally convention: Credits are positive, Debits are negative in AMOUNT tag
            tally_amt_val = -amt if etype == "Dr" else amt
            is_party = "Yes" if lname == party else "No"

            xml_lines.append('      <ALLLEDGERENTRIES.LIST>')
            xml_lines.append(f'       <LEDGERNAME>{escape_xml(lname)}</LEDGERNAME>')
            xml_lines.append('       <GSTCLASS/>')
            xml_lines.append(f'       <ISDEEMEDPOSITIVE>{is_pos}</ISDEEMEDPOSITIVE>')
            xml_lines.append('       <LEDGERFROMITEM>No</LEDGERFROMITEM>')
            xml_lines.append('       <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>')
            xml_lines.append(f'       <ISPARTYLEDGER>{is_party}</ISPARTYLEDGER>')
            xml_lines.append(f'       <AMOUNT>{tally_amt_val:.2f}</AMOUNT>')
            xml_lines.append('      </ALLLEDGERENTRIES.LIST>')

        xml_lines.append('     </VOUCHER>')
        xml_lines.append('    </TALLYMESSAGE>')

    xml_lines.append('   </REQUESTDATA>')
    xml_lines.append('  </IMPORTDATA>')
    xml_lines.append(' </BODY>')
    xml_lines.append('</ENVELOPE>')

    return "\r\n".join(xml_lines) + "\r\n"

def generate_csv_vouchers(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("""
        SELECT v.voucher_number, v.voucher_type, v.date, pl.name as party_name,
               v.narration, v.total_amount, l.name as entry_ledger,
               ve.amount as entry_amount, ve.entry_type
        FROM vouchers v
        LEFT JOIN ledgers pl ON v.party_ledger_id = pl.id
        JOIN voucher_entries ve ON v.id = ve.voucher_id
        JOIN ledgers l ON ve.ledger_id = l.id
        ORDER BY v.date ASC, v.id ASC, ve.id ASC
    """)
    rows = cur.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Voucher No", "Voucher Type", "Date", "Party / Account",
        "Narration", "Total Voucher Amount", "Line Ledger",
        "Line Amount", "Debit/Credit"
    ])
    for r in rows:
        writer.writerow(r)

    return output.getvalue()

