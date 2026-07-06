import pandas as pd
from dotenv import load_dotenv
import os
import psycopg2
from datetime import datetime

load_dotenv()

df = pd.read_csv('board_members.csv')
print("Rows loaded:", len(df))

before = len(df)
df = df.drop_duplicates()          # removes duplicate rows
after = len(df)
print(f"Duplicates removed: {before - after}")

from datetime import datetime

def clean_date(value):
    if pd.isna(value):
        return None
    value_str = str(value).strip()
    
    try:         # checks YYYY-MM-DD
        return datetime.strptime(value_str, '%Y-%m-%d').date()
    except:
        pass
    
    try:         # checks MM/DD/YYYY
        return datetime.strptime(value_str, '%m/%d/%Y').date()
    except:
        pass
    print(f"FLAG: could not parse date '{value_str}'")
    return None

df['term_start'] = df['term_start'].apply(clean_date)
df['term_end'] = df['term_end'].apply(clean_date)

# conver NaN to NULL for emails
df['email'] = df['email'].apply(lambda x: None if pd.isna(x) else str(x).strip())

# convert NaN to NULL
df = df.where(pd.notnull(df), None)

# look up hoa_id for hoa_code
conn = psycopg2.connect(os.getenv("DATABASE_URL"))
cursor = conn.cursor()

cursor.execute("SELECT hoa_code, id FROM associations")
hoa_lookup = {row[0]: row[1] for row in cursor.fetchall()}
print("HOAs found in database:", list(hoa_lookup.keys()))

skipped = 0
for idx, row in df.iterrows():
    hoa_id = hoa_lookup.get(row['hoa_code'])
    if hoa_id is None:
        print(f"FLAG: hoa_code '{row['hoa_code']}' not found in database — skipping")
        skipped += 1
        continue

    cursor.execute("""
        INSERT INTO board_members (
            hoa_id, full_name, role,
            email, term_start, term_end
        ) VALUES (%s, %s, %s, %s, %s, %s)
    """, (
        hoa_id,
        row['full_name'],
        row['role'],
        row['email'],
        row['term_start'],
        row['term_end']
    ))
    print(f"Inserted: {row['full_name']} ({row['hoa_code']})")

conn.commit()
cursor.close()
conn.close()
print(f"Done — inserted {len(df) - skipped} board members, skipped {skipped}")

