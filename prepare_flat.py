import csv, sqlite3

CSV_PATH = 'orders_flat.csv'
FLAT_DB  = 'flat.db'

def build():
    conn = sqlite3.connect(FLAT_DB)
    cur  = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS flat_orders")
    cur.execute("""
        CREATE TABLE flat_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT, phone TEXT, shipping_address TEXT,
            category TEXT, product_name TEXT,
            unit_price REAL, quantity INTEGER
        )""")
    with open(CSV_PATH, newline='', encoding='utf-8') as f:
        rows = [
            (r['CustomerName'], r['Phone'], r['ShippingAddress'],
             r['Category'], r['ProductName'],
             float(r['UnitPrice']), int(r['Quantity']))
            for r in csv.DictReader(f)
        ]
        cur.executemany("""
            INSERT INTO flat_orders
              (customer_name, phone, shipping_address, category,
               product_name, unit_price, quantity)
            VALUES (?,?,?,?,?,?,?)""", rows)
    conn.commit(); conn.close()
    print(f'[ok] {FLAT_DB} готово, строк: {len(rows)}')

if __name__ == '__main__':
    build()