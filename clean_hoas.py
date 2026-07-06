import pandas as pd
from dotenv import load_dotenv
import os
import psycopg2

load_dotenv()

df = pd.read_csv('hoas_export.csv')
print("Rows loaded:", len(df))
print(df.head())

state_lookup = {
    "CA": "CA",
    "Calif.": "CA",
    "California": "CA",
    "ca": "CA"
}

df['state'] = df['state'].map(state_lookup)

def clean_money(value):
    if pd.isna(value):
        return None
    cleaned = str(value).replace('$', '').replace(',', '').strip()
    try:
        return float(cleaned)
    except:
        return None
    
df['monthly_dues'] = df['monthly_dues'].apply(clean_money)

for idx, row in df[df['monthly_dues'] == 0].iterrows():         # flags $0
    print(f"FLAG: {row['hoa_code']} has monthly_dues of $0. May be missing data")

month_lookup = {
    'January': 1, 'Feburary': 2, 'March': 3, 'April': 4,
    'May': 5, 'June': 6, 'July': 7, 'August': 8,
    'September': 9, 'October': 10, 'November': 11, 'December': 12
}

def clean_fiscal(value):
    if pd.isna(value):
        return None
    value_str = str(value).strip().capitalize()
    if value_str in month_lookup:
        return month_lookup[value_str]
    try:
        month = int(value_str)
        if 1 <= month <= 12:
            return month
        return None
    except:
        return None

df['fiscal_year_end'] = df['fiscal_year_end'].apply(clean_fiscal)

for idx, row in df[df['fiscal_year_end'].isna()].iterrows():    # flags missing values
    print(f"FLAG: {row['hoa_code']} has missing or unparseable fiscal_year_end")

def clean_reserve(value, hoa_code):
    if pd.isna(value):
        return None
    value_str = str(value).strip()
    if value_str.upper() == 'TBD':      # returns NULL for TBD/blank values
        print(f"FLAG: {hoa_code} reserve_balance is TBD — storing as NULL")
        return None
    cleaned = value_str.replace('$', '').replace(',', '')
    try:
        amount = float(cleaned)
        if amount == 0:               # flags $0
            print(f"FLAG: {hoa_code} reserve_balance is $0 — may be missing data")
        return amount
    except:
        print(f"FLAG: {hoa_code} reserve_balance could not be parsed: {value}")
        return None

df['reserve_balance'] = df.apply(                    # applies to whole col
    lambda row: clean_reserve(row['reserve_balance'], row['hoa_code']),
    axis=1
)

from datetime import datetime

def clean_last_reserve(value, hoa_code):
    if pd.isna(value):
        return None
    value_str = str(value).strip()
    
    try:         # checks YYYY-MM-DD
        return datetime.strptime(value_str, '%Y-%m-%d').date()
    except:
        pass
    
    try:         # checks MM/YYYY
        date = datetime.strptime(value_str, '%m/%Y').date()
        print(f"FLAG: {hoa_code} last_reserve_study '{value_str}' has no day — assumed 1st of month")
        return date
    except:
        pass
    
    try:          # checks Month Year
        date = datetime.strptime(value_str, '%B %Y').date()
        print(f"FLAG: {hoa_code} last_reserve_study '{value_str}' has no day — assumed 1st of month")
        return date
    except:
        pass
    
    print(f"FLAG: {hoa_code} last_reserve_study could not be parsed: {value_str}")
    return None

df['last_reserve_study'] = df.apply(
    lambda row: clean_last_reserve(row['last_reserve_study'], row['hoa_code']),
    axis=1
)

def clean_boolean(value):
    if pd.isna(value):
        return None
    return str(value).strip().lower() in ['yes', 'y', 'true', '1']

df['has_reserve_study'] = df['has_reserve_study'].apply(clean_boolean)

df = df.where(pd.notnull(df), None)
df['unit_count'] = df['unit_count'].apply(lambda x: int(x) if pd.notna(x) else None)

import numpy as np

def safe_value(val):
    if val is None:
        return None
    try:
        if np.isnan(val):
            return None
    except:
        pass
    return val

conn = psycopg2.connect(os.getenv("DATABASE_URL"))
cursor = conn.cursor()

for idx, row in df.iterrows():
    cursor.execute("""
    INSERT INTO associations (
        hoa_code, association_name, city, state,
        unit_count, monthly_dues, fiscal_year_end,
        reserve_balance, last_reserve_study,
        has_reserve_study, board_email
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
""", (
    safe_value(row['hoa_code']),
    safe_value(row['association_name']),
    safe_value(row['city']),
    safe_value(row['state']),
    safe_value(row['unit_count']),
    safe_value(row['monthly_dues']),
    safe_value(row['fiscal_year_end']),
    safe_value(row['reserve_balance']),
    safe_value(row['last_reserve_study']),
    safe_value(row['has_reserve_study']),
    safe_value(row['board_email'])
))
    print(f"Inserted: {row['hoa_code']}")

conn.commit()
cursor.close()
conn.close()
print("Done — all HOAs inserted.")