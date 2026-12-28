"""
sync_tally_masters.py - Syncs Groups and Ledgers from Master.xml into esamsara.db
"""
import os
import shutil
import sqlite3
import xml.etree.ElementTree as ET

from db_manager import validate_group_hierarchy

DB_PATH = "esamsara.db"
XML_PATH = "Master.xml"

BASE_NATURE = {
    'Branch / Divisions': 'Liabilities',
    'Capital Account': 'Liabilities',
    'Current Assets': 'Assets',
    'Current Liabilities': 'Liabilities',
    'Fixed Assets': 'Assets',
    'Indirect Expenses': 'Expenses',
    'Direct Expenses': 'Expenses',
    'Indirect Incomes': 'Income',
    'Direct Incomes': 'Income',
    'Investments': 'Assets',
    'Loans (Liability)': 'Liabilities',
    'Misc. Expenses (ASSET)': 'Assets',
    'Purchase Accounts': 'Expenses',
    'Sales Accounts': 'Income',
    'Suspense A/c': 'Liabilities',
}

def sync_masters(xml_path=XML_PATH, db_path=DB_PATH):
    if not os.path.exists(xml_path):
        raise FileNotFoundError(f"{xml_path} not found.")

    # 1. Safe Backup of Database
    if os.path.exists(db_path):
        shutil.copy2(db_path, db_path + ".bak")
        print(f"Backed up database to {db_path}.bak")

    # 2. Parse Master.xml
    with open(xml_path, 'r', encoding='utf-16') as f:
        tree = ET.parse(f)
    root = tree.getroot()

    raw_groups = {}
    for msg in root.iter('TALLYMESSAGE'):
        g = msg.find('GROUP')
        if g is not None:
            name = g.attrib.get('NAME') or (g.find('NAME').text if g.find('NAME') is not None else '')
            name = name.strip()
            parent = g.find('PARENT').text if g.find('PARENT') is not None else None
            parent = parent.strip() if parent else None
            is_rev = g.find('ISREVENUE').text if g.find('ISREVENUE') is not None else 'No'
            is_pos = g.find('ISDEEMEDPOSITIVE').text if g.find('ISDEEMEDPOSITIVE') is not None else 'No'
            raw_groups[name] = {
                'parent': parent,
                'is_revenue': (is_rev or '').strip().lower() == 'yes',
                'is_deemed_positive': (is_pos or '').strip().lower() == 'yes'
            }

    raw_ledgers = []
    for msg in root.iter('TALLYMESSAGE'):
        l = msg.find('LEDGER')
        if l is not None:
            name = l.attrib.get('NAME') or (l.find('NAME').text if l.find('NAME') is not None else '')
            name = name.strip()
            parent = l.find('PARENT').text if l.find('PARENT') is not None else None
            parent = parent.strip() if parent else None
            opbal = l.find('OPENINGBALANCE').text if l.find('OPENINGBALANCE') is not None else '0'
            raw_ledgers.append({
                'name': name,
                'parent': parent,
                'opening_balance': opbal or '0'
            })

    print(f"Found {len(raw_groups)} groups and {len(raw_ledgers)} ledgers in {xml_path}")

    # Helper: resolve nature recursively
    def get_nature(gname):
        curr = gname
        visited = set()
        while curr:
            if curr in visited: break
            visited.add(curr)
            if curr in BASE_NATURE:
                return BASE_NATURE[curr]
            info = raw_groups.get(curr)
            if not info or not info['parent']:
                if info and info['is_revenue']:
                    return 'Expenses' if info['is_deemed_positive'] else 'Income'
                else:
                    return 'Assets' if (info and info['is_deemed_positive']) else 'Liabilities'
            curr = info['parent']
        return 'Expenses'

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # 3. Insert or update all groups
    # To satisfy foreign key (parent_id), we sort topologically
    resolved_groups = {} # name -> id
    
    # Read existing groups from DB
    cur.execute("SELECT id, name FROM groups")
    for gid, gname in cur.fetchall():
        resolved_groups[gname] = gid

    # Keep iterating until all groups are inserted
    remaining = list(raw_groups.keys())
    max_loops = 100
    while remaining and max_loops > 0:
        max_loops -= 1
        progress = False
        for gname in list(remaining):
            parent_name = raw_groups[gname]['parent']
            # If parent is None or parent already resolved:
            if not parent_name or parent_name in resolved_groups:
                nature = get_nature(gname)
                parent_id = resolved_groups[parent_name] if parent_name else None
                
                if gname in resolved_groups:
                    # Update nature and parent
                    cur.execute("UPDATE groups SET nature = ?, parent_id = ? WHERE id = ?", (nature, parent_id, resolved_groups[gname]))
                else:
                    cur.execute("INSERT INTO groups (name, nature, parent_id) VALUES (?, ?, ?)", (gname, nature, parent_id))
                    resolved_groups[gname] = cur.lastrowid
                
                remaining.remove(gname)
                progress = True
        if not progress:
            # Handle circular or unresolvable parent by inserting remaining as top-level
            for gname in remaining:
                nature = get_nature(gname)
                cur.execute("INSERT OR IGNORE INTO groups (name, nature, parent_id) VALUES (?, ?, NULL)", (gname, nature))
                if gname not in resolved_groups:
                    cur.execute("SELECT id FROM groups WHERE name = ?", (gname,))
                    resolved_groups[gname] = cur.fetchone()[0]
            break

    print(f"Total groups in DB after sync: {len(resolved_groups)}")

    # 4. Sync Ledgers
    cur.execute("SELECT id, name FROM ledgers")
    db_ledgers = {row[1].strip().lower(): row[0] for row in cur.fetchall()}

    updated_count = 0
    created_count = 0

    for linfo in raw_ledgers:
        lname = linfo['name']
        if not lname: continue
        parent_name = linfo['parent']
        group_id = resolved_groups.get(parent_name)
        if not group_id:
            # Fallback group if parent not found
            group_id = resolved_groups.get("Indirect Expenses", 1)

        # Parse opening balance
        raw_bal = linfo['opening_balance'].replace(",", "").strip()
        bal_val = 0.0
        bal_type = "Dr"
        try:
            if raw_bal:
                bal_float = float(raw_bal)
                if bal_float < 0:
                    bal_val = abs(bal_float)
                    bal_type = "Cr"
                else:
                    bal_val = bal_float
                    bal_type = "Dr"
        except ValueError:
            bal_val = 0.0

        key = lname.strip().lower()
        if key in db_ledgers:
            # Update existing ledger's group_id
            lid = db_ledgers[key]
            cur.execute("UPDATE ledgers SET group_id = ? WHERE id = ?", (group_id, lid))
            updated_count += 1
        else:
            # Create missing ledger
            cur.execute("""
                INSERT INTO ledgers (name, group_id, opening_balance, opening_balance_type)
                VALUES (?, ?, ?, ?)
            """, (lname, group_id, bal_val, bal_type))
            db_ledgers[key] = cur.lastrowid
            created_count += 1

    try:
        validate_group_hierarchy(conn)
        conn.commit()
    finally:
        conn.close()

    print(f"Successfully updated {updated_count} existing ledgers with their authentic Tally Groups!")
    print(f"Successfully added {created_count} missing ledgers from Master.xml!")
    return {
        "groups_synced": len(resolved_groups),
        "ledgers_updated": updated_count,
        "ledgers_added": created_count
    }

if __name__ == "__main__":
    sync_masters()
