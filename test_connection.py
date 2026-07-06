from dotenv import load_dotenv
import os
import psycopg2

load_dotenv()

print("DATABASE_URL:", os.getenv("DATABASE_URL"))

conn = psycopg2.connect(os.getenv("DATABASE_URL"))
print("Connected successfully!")
conn.close()