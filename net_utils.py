import struct, socket

def send_frame(sock, data: bytes):
    sock.sendall(struct.pack('!I', len(data)) + data)

def recv_frame(sock) -> bytes | None:
    hdr = _recv_exact(sock, 4)
    if not hdr:
        return None
    n = struct.unpack('!I', hdr)[0]
    return _recv_exact(sock, n)

def _recv_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf