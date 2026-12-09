
import json
import struct

MAX_HEADER_SIZE = 64 * 1024


def send_packet(sock, data):
    """
    Convert a Python dictionary into JSON,
    add a 4-byte length prefix, and send it.
    """

    header = json.dumps(data).encode("utf-8")

    if len(header) > MAX_HEADER_SIZE:
        raise ValueError("Header is too large")

    header_length = struct.pack("!I", len(header))

    sock.sendall(header_length + header)


def recv_exact(sock, size):
    """
    Receive exactly the requested number of bytes.
    TCP may deliver data in multiple chunks.
    """

    data = bytearray()

    while len(data) < size:
        chunk = sock.recv(size - len(data))

        if not chunk:
            if not data:
                return None

            raise ConnectionError("Connection interrupted")

        data.extend(chunk)

    return bytes(data)


def receive_packet(sock):
    """
    Read the 4-byte header length,
    then read and decode the JSON header.
    """

    raw_length = recv_exact(sock, 4)

    if raw_length is None:
        return None

    header_length = struct.unpack("!I", raw_length)[0]

    if header_length == 0 or header_length > MAX_HEADER_SIZE:
        raise ValueError("Invalid header length")

    header_data = recv_exact(sock, header_length)

    if header_data is None:
        raise ConnectionError("Connection lost while receiving header")

    return json.loads(header_data.decode("utf-8"))
