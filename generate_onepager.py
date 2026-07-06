import psycopg2
import os
from dotenv import load_dotenv

load_dotenv()

def get_hoa_data(hoa_code):
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    cursor = conn.cursor()

    # get association
    cursor.execute("""
        SELECT hoa_code, association_name, city, state,
               unit_count, monthly_dues, fiscal_year_end,
               reserve_balance, last_reserve_study,
               has_reserve_study, board_email
        FROM associations
        WHERE hoa_code = %s
    """, (hoa_code,))
    row = cursor.fetchone()
    if not row:
        print(f"HOA {hoa_code} not found")
        return None

    hoa = {
        "hoa_code": row[0],
        "name": row[1],
        "city": row[2],
        "state": row[3],
        "unit_count": row[4],
        "monthly_dues": row[5],
        "fiscal_year_end": row[6],
        "reserve_balance": row[7],
        "last_reserve_study": row[8],
        "has_reserve_study": row[9],
        "board_email": row[10]
    }

    # get board members
    cursor.execute("""
        SELECT full_name, role, email, term_start, term_end
        FROM board_members
        WHERE hoa_id = (SELECT id FROM associations WHERE hoa_code = %s)
        ORDER BY role
    """, (hoa_code,))
    hoa["board"] = [
        {"name": r[0], "role": r[1], "email": r[2],
         "term_start": r[3], "term_end": r[4]}
        for r in cursor.fetchall()
    ]

    # get vendors
    cursor.execute("""
        SELECT v.vendor_name, v.trade, v.phone, v.email, v.coi_on_file
        FROM vendors v
        JOIN association_vendors av ON v.id = av.vendor_id
        JOIN associations a ON a.id = av.association_id
        WHERE a.hoa_code = %s
        ORDER BY v.trade
    """, (hoa_code,))
    hoa["vendors"] = [
        {"name": r[0], "trade": r[1], "phone": r[2],
         "email": r[3], "coi_on_file": r[4]}
        for r in cursor.fetchall()
    ]

    cursor.close()
    conn.close()
    return hoa

import anthropic

def generate_summary(hoa):
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    prompt = f"""
You are an HOA management analyst. Given the following data about a homeowners association, 
write a 3-5 sentence professional summary flagging any operational concerns.

Look for things like:
- Missing reserve study or one that is outdated (older than 3 years)
- Low reserve balance relative to unit count
- Missing board member emails
- No vendors on file
- Missing financial data

HOA Data:
- Name: {hoa['name']}
- Location: {hoa['city']}, {hoa['state']}
- Units: {hoa['unit_count']}
- Monthly Dues: ${hoa['monthly_dues']}
- Reserve Balance: ${hoa['reserve_balance']}
- Has Reserve Study: {hoa['has_reserve_study']}
- Last Reserve Study: {hoa['last_reserve_study']}
- Board Members: {len(hoa['board'])}
- Vendors: {len(hoa['vendors'])}
- Missing board emails: {sum(1 for m in hoa['board'] if not m['email'])}

Write the summary in plain professional English. No bullet points.
"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}]
    )
    return message.content[0].text

def generate_html(hoa, summary):
    # helper to show NULL values
    def display(value, prefix="", suffix="", fallback="Not on file"):
        if value is None:
            return f'<span class="missing">{fallback}</span>'
        return f"{prefix}{value}{suffix}"

    # build board table rows
    board_rows = ""
    for member in hoa["board"]:
        email = member["email"] or "—"
        term_end = str(member["term_end"]) if member["term_end"] else "Active"
        board_rows += f"""
        <tr>
            <td>{member['name']}</td>
            <td>{member['role'] or '—'}</td>
            <td>{email}</td>
            <td>{term_end}</td>
        </tr>"""

    # build vendor table rows
    vendor_rows = ""
    for vendor in hoa["vendors"]:
        coi = "✓" if vendor["coi_on_file"] else "✗"
        vendor_rows += f"""
        <tr>
            <td>{vendor['name']}</td>
            <td>{vendor['trade'] or '—'}</td>
            <td>{vendor['phone'] or '—'}</td>
            <td>{coi}</td>
        </tr>"""

    if not vendor_rows:
        vendor_rows = '<tr><td colspan="4" class="missing">No vendors on file</td></tr>'

    # month number to name
    month_names = {
        1:"January", 2:"February", 3:"March", 4:"April",
        5:"May", 6:"June", 7:"July", 8:"August",
        9:"September", 10:"October", 11:"November", 12:"December"
    }
    fiscal_year = month_names.get(hoa["fiscal_year_end"], "Not on file")

    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{hoa['name']} — One-Pager</title>
    <style>
        body {{ font-family: Arial, sans-serif; max-width: 900px; margin: 40px auto; color: #333; }}
        h1 {{ color: #1a1a2e; border-bottom: 3px solid #1a1a2e; padding-bottom: 8px; }}
        h2 {{ color: #16213e; margin-top: 30px; font-size: 1.1em; text-transform: uppercase;
              letter-spacing: 1px; border-bottom: 1px solid #ddd; padding-bottom: 4px; }}
        .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px 40px; margin: 12px 0; }}
        .grid div {{ font-size: 0.95em; }}
        .label {{ font-weight: bold; color: #555; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 0.9em; }}
        th {{ background: #1a1a2e; color: white; padding: 8px; text-align: left; }}
        td {{ padding: 7px 8px; border-bottom: 1px solid #eee; }}
        tr:hover td {{ background: #f9f9f9; }}
        .missing {{ color: #999; font-style: italic; }}
        .summary {{ background: #f0f4ff; border-left: 4px solid #1a1a2e;
                    padding: 14px 18px; margin-top: 10px; font-size: 0.95em; line-height: 1.6; }}
        .badge {{ display: inline-block; padding: 2px 10px; border-radius: 12px;
                  font-size: 0.8em; font-weight: bold; }}
        .badge-yes {{ background: #d4edda; color: #155724; }}
        .badge-no {{ background: #f8d7da; color: #721c24; }}
    </style>
</head>
<body>
    <h1>{hoa['name']}</h1>
    <p style="color:#666">{hoa['hoa_code']} &nbsp;|&nbsp; {hoa['city']}, {hoa['state']}</p>

    <h2>Identity</h2>
    <div class="grid">
        <div><span class="label">Units:</span> {display(hoa['unit_count'])}</div>
        <div><span class="label">Board Email:</span> {display(hoa['board_email'])}</div>
    </div>

    <h2>Financial Snapshot</h2>
    <div class="grid">
        <div><span class="label">Monthly Dues:</span> {display(hoa['monthly_dues'], prefix='$')}</div>
        <div><span class="label">Reserve Balance:</span> {display(hoa['reserve_balance'], prefix='$')}</div>
        <div><span class="label">Fiscal Year End:</span> {fiscal_year}</div>
        <div><span class="label">Reserve Study:</span>
            <span class="badge {'badge-yes' if hoa['has_reserve_study'] else 'badge-no'}">
                {'On file' if hoa['has_reserve_study'] else 'Not on file'}
            </span>
        </div>
        <div><span class="label">Last Reserve Study:</span> {display(hoa['last_reserve_study'])}</div>
    </div>

    <h2>Board of Directors</h2>
    <table>
        <tr><th>Name</th><th>Role</th><th>Email</th><th>Term End</th></tr>
        {board_rows}
    </table>

    <h2>Vendors ({len(hoa['vendors'])} on file)</h2>
    <table>
        <tr><th>Company</th><th>Trade</th><th>Phone</th><th>COI</th></tr>
        {vendor_rows}
    </table>

    <h2>Summary & Areas to Watch</h2>
    <div class="summary">{summary}</div>
</body>
</html>"""
    return html

if __name__ == "__main__":
    hoa_code = input("Enter HOA code (e.g. SR-01): ").strip().upper()

    print(f"Fetching data for {hoa_code}...")
    hoa = get_hoa_data(hoa_code)
    if not hoa:
        exit()

    print("Generating AI summary...")
    summary = generate_summary(hoa)

    print("Building HTML...")
    html = generate_html(hoa, summary)

    filename = f"{hoa_code}_onepager.html"
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"Done! Open {filename} in your browser.")