import configparser, json, socket, time, sys
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
import pika

from models import Base, Category, Customer, Product, Order, OrderItem
from crypto_utils import generate_rsa_keypair, decrypt_aes_key, decrypt_message
from net_utils import send_frame, recv_frame

cfg = configparser.ConfigParser()
cfg.read('config.ini')

# ---------- нормализация одной строки ----------
class Normalizer:
    def __init__(self, session: Session):
        self.s = session
        self.cats, self.custs, self.prods, self.orders = {}, {}, {}, {}

    def process(self, row: dict):
        s = self.s
        # категория
        if row['category'] not in self.cats:
            c = Category(name=row['category'], description='')
            s.add(c); s.flush()
            self.cats[row['category']] = c.id
        cat_id = self.cats[row['category']]

        # клиент
        if row['phone'] not in self.custs:
            c = Customer(name=row['customer_name'], phone=row['phone'])
            s.add(c); s.flush()
            self.custs[row['phone']] = c.id
        cust_id = self.custs[row['phone']]

        # товар
        pk = (row['product_name'], cat_id)
        if pk not in self.prods:
            p = Product(name=row['product_name'], category_id=cat_id,
                        price=Decimal(str(row['unit_price'])),
                        stock_qty=0, is_active=True)
            s.add(p); s.flush()
            self.prods[pk] = p.id
        prod_id = self.prods[pk]

        # заказ
        ok = (cust_id, row['shipping_address'])
        if ok not in self.orders:
            o = Order(customer_id=cust_id,
                      shipping_address=row['shipping_address'],
                      total_amount=Decimal('0'))
            s.add(o); s.flush()
            self.orders[ok] = o
        order = self.orders[ok]

        # позиция
        up  = Decimal(str(row['unit_price']))
        qty = int(row['quantity'])
        ex = s.query(OrderItem).filter_by(order_id=order.id, product_id=prod_id).first()
        if ex:
            ex.quantity += qty
        else:
            s.add(OrderItem(order_id=order.id, product_id=prod_id,
                            unit_price=up, quantity=qty))
        order.total_amount = (order.total_amount or Decimal('0')) + up * qty


# ---------- режим socket ----------
def run_socket(private_pem, public_pem, session):
    host = cfg['socket']['host']
    port = int(cfg['socket']['port'])
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(1)
    print(f'[importer/socket] слушаю {host}:{port}')

    conn, addr = srv.accept()
    print(f'[importer/socket] exporter подключился: {addr}')
    try:
        # 1. отправляем публичный ключ RSA
        send_frame(conn, public_pem)

        # 2. получаем зашифрованный AES-ключ
        enc = recv_frame(conn)
        aes_key = decrypt_aes_key(private_pem, enc)
        print('[importer/socket] AES-ключ получен')

        # 3. читаем заголовок с количеством строк
        header = json.loads(decrypt_message(aes_key, recv_frame(conn)))
        total = header['count']
        print(f'[importer/socket] ожидаю {total} строк')

        # 4. строки
        norm = Normalizer(session)
        for i in range(total):
            row_json = decrypt_message(aes_key, recv_frame(conn))
            norm.process(json.loads(row_json))
            if (i + 1) % 100 == 0:
                print(f'  ...{i+1}/{total}')

        session.commit()
        print('[importer/socket] все данные загружены')
    finally:
        conn.close(); srv.close()


# ---------- режим rabbitmq ----------
def run_rabbitmq(private_pem, public_pem, session):
    q = cfg['rabbitmq']['queue']
    creds = pika.PlainCredentials(cfg['rabbitmq']['user'], cfg['rabbitmq']['password'])
    params = pika.ConnectionParameters(
        host=cfg['rabbitmq']['host'], port=int(cfg['rabbitmq']['port']),
        credentials=creds)
    rconn = pika.BlockingConnection(params)
    ch = rconn.channel()

    ch.queue_declare(queue=q + '_keyreq')
    ch.queue_declare(queue=q + '_keyresp')
    ch.queue_declare(queue=q + '_data')

    # 1. публикуем публичный ключ
    ch.basic_publish(exchange='', routing_key=q + '_keyreq', body=public_pem)
    print('[importer/rabbitmq] публичный ключ отправлен')

    # 2. ждём зашифрованный AES-ключ
    aes_key = None
    while aes_key is None:
        method, props, body = ch.basic_get(q + '_keyresp', auto_ack=True)
        if body:
            aes_key = decrypt_aes_key(private_pem, body)
        else:
            time.sleep(0.5)
    print('[importer/rabbitmq] AES-ключ получен')

    # 3. читаем поток данных
    norm = Normalizer(session)
    total = None
    got = 0
    for method, props, body in ch.consume(q + '_data', auto_ack=True):
        payload = decrypt_message(aes_key, body)
        msg = json.loads(payload)
        if total is None:
            total = msg['count']
            print(f'[importer/rabbitmq] ожидаю {total} строк')
        else:
            norm.process(msg)
            got += 1
            if got >= total:
                break
    session.commit()
    print(f'[importer/rabbitmq] загружено {got} строк')
    ch.close(); rconn.close()


def main():
    # 1. RSA-ключи генерирует ИМПОРТЁР
    private_pem, public_pem = generate_rsa_keypair()

    # 2. готовим PostgreSQL
    engine = create_engine(cfg['postgres']['url'])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = Session(bind=engine)

    try:
        if cfg['common']['mode'] == 'socket':
            run_socket(private_pem, public_pem, session)
        else:
            run_rabbitmq(private_pem, public_pem, session)
    finally:
        session.close()


if __name__ == '__main__':
    main()