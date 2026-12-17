import configparser, json, sqlite3, socket, time, sys
import pika

from crypto_utils import new_aes_key, encrypt_aes_key, encrypt_message
from net_utils import send_frame, recv_frame

cfg = configparser.ConfigParser()
cfg.read('config.ini')


def load_rows():
    db = cfg['flat_db']['path']
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT customer_name, phone, shipping_address,"
                                          "category, product_name, unit_price, quantity "
                                          "FROM flat_orders")]
    conn.close()
    # убираем id — он не нужен получателю
    return rows


# ---------- режим socket ----------
def run_socket():
    rows = load_rows()
    print(f'[exporter/socket] прочитано строк: {len(rows)}')

    aes_key = new_aes_key()             # генерирует ЭКСПОРТЁР
    conn = socket.socket()
    conn.connect((cfg['socket']['host'], int(cfg['socket']['port'])))
    try:
        # 1. получаем публичный ключ RSA
        public_pem = recv_frame(conn)
        print('[exporter/socket] публичный ключ получен')

        # 2. шифруем и отправляем AES-ключ
        send_frame(conn, encrypt_aes_key(public_pem, aes_key))

        # 3. заголовок с количеством
        header = json.dumps({'count': len(rows)}).encode()
        send_frame(conn, encrypt_message(aes_key, header))

        # 4. строки
        for i, row in enumerate(rows, 1):
            payload = json.dumps(row).encode()
            send_frame(conn, encrypt_message(aes_key, payload))
            if i % 100 == 0:
                print(f'  ...отправлено {i}/{len(rows)}')
        print('[exporter/socket] все строки отправлены')
    finally:
        conn.close()


# ---------- режим rabbitmq ----------
def run_rabbitmq():
    rows = load_rows()
    print(f'[exporter/rabbitmq] прочитано строк: {len(rows)}')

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

    # 1. ждём публичный ключ
    public_pem = None
    while public_pem is None:
        method, props, body = ch.basic_get(q + '_keyreq', auto_ack=True)
        if body:
            public_pem = body
        else:
            time.sleep(0.5)
    print('[exporter/rabbitmq] публичный ключ получен')

    # 2. AES-ключ + отправка зашифрованным RSA
    aes_key = new_aes_key()
    ch.basic_publish(exchange='', routing_key=q + '_keyresp',
                     body=encrypt_aes_key(public_pem, aes_key))

    # 3. заголовок
    header = json.dumps({'count': len(rows)}).encode()
    ch.basic_publish(exchange='', routing_key=q + '_data',
                     body=encrypt_message(aes_key, header),
                     properties=pika.BasicProperties(delivery_mode=2))

    # 4. строки
    for i, row in enumerate(rows, 1):
        payload = json.dumps(row).encode()
        ch.basic_publish(exchange='', routing_key=q + '_data',
                         body=encrypt_message(aes_key, payload),
                         properties=pika.BasicProperties(delivery_mode=2))
        if i % 100 == 0:
            print(f'  ...отправлено {i}/{len(rows)}')

    print('[exporter/rabbitmq] все строки отправлены')
    ch.close(); rconn.close()


def main():
    if cfg['common']['mode'] == 'socket':
        run_socket()
    else:
        run_rabbitmq()


if __name__ == '__main__':
    main()