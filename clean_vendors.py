import pandas as pd
from dotenv import load_dotenv
import os
import psycopg2
import re

load_dotenv()

df = pd.read_csv('vendors_intake.csv')
print("Rows loaded:", len(df))

# normalize phone numbers
def clean_phone(value):
    if pd.isna(value):
        return None
    return re.sub(r'\D', '', str(value))

df['phone'] = df['phone'].apply(clean_phone)

# normalize coi
def clean_boolean(value):
    if pd.isna(value):
        return False
    return str(value).strip().lower() in ['yes', 'y', 'true', '1']

df['coi_on_file'] = df['coi_on_file'].apply(clean_boolean)

# clean service_area
df['service_area'] = df['service_area'].apply(
    lambda x: None if pd.isna(x) else str(x).strip()
)

# deduplicate rows
df['email'] = df['email'].str.strip().str.lower()

deduped = {}
for idx, row in df.iterrows():
    email = row['email']
    if email not in deduped:
        deduped[email] = row
    else:
        existing_name = deduped[email]['vendor_name']
        new_name = row['vendor_name']
        # keep longer name
        if len(new_name) > len(existing_name):
            # keep new name but merge serves_hoa_codes
            merged_codes = str(deduped[email]['serves_hoa_codes']) + '; ' + str(row['serves_hoa_codes'])
            deduped[email] = row
            deduped[email] = deduped[email].copy()
            deduped[email]['serves_hoa_codes'] = merged_codes
        else:
            # keep existing name but merge serves_hoa_codes
            existing = deduped[email].copy()
            existing_codes = str(existing['serves_hoa_codes'])
            new_codes = str(row['serves_hoa_codes'])
            existing['serves_hoa_codes'] = existing_codes + '; ' + new_codes
            deduped[email] = existing
        print(f"FLAG: Merged duplicate vendor '{row['vendor_name']}' into '{deduped[email]['vendor_name']}'")

df_clean = pd.DataFrame(deduped.values()).reset_index(drop=True)
print(f"Vendors after deduplication: {len(df_clean)}")

conn = psycopg2.connect(os.getenv("DATABASE_URL"))
cursor = conn.cursor()

cursor.execute("SELECT hoa_code, id FROM associations")
hoa_lookup = {row[0]: row[1] for row in cursor.fetchall()}

for idx, row in df_clean.iterrows():
    cursor.execute("""
        INSERT INTO vendors (vendor_name, trade, phone, email, coi_on_file, service_area)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        row['vendor_name'],
        None if pd.isna(row['trade']) else row['trade'],
        row['phone'],
        row['email'],
        row['coi_on_file'],
        row['service_area']
    ))
    vendor_id = cursor.fetchone()[0]
    print(f"Inserted vendor: {row['vendor_name']}")

    # parse serves_hoa_codes and insert join rows
    codes_raw = str(row['serves_hoa_codes'])
    if codes_raw.lower() == 'nan':
        print(f"  → Prospect, no HOA relationships")
        continue

    codes = [c.strip() for c in codes_raw.split(';') if c.strip().lower() != 'nan']
    for code in codes:
        hoa_id = hoa_lookup.get(code)
        if hoa_id is None:
            print(f"  FLAG: HOA code '{code}' not found in database — skipping")
            continue
        cursor.execute("""
            INSERT INTO association_vendors (association_id, vendor_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
        """, (hoa_id, vendor_id))
        print(f"  → Linked to {code}")

conn.commit()
cursor.close()
conn.close()
print("Done.")