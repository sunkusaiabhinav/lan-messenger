
import socket
import os

from protocol import receive_packet

# Server configuration
HOST = "127.0.0.1"
PORT = 5000

CHUNK_SIZE = 64 * 1024

# Create received_files relative to this Python file
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_DIR = os.path.join(BASE_DIR, "received_files")

os.makedirs(SAVE_DIR, exist_ok=True)


def receive_file(conn, header):

    # Extract file metadata
    filename = header.get("filename")
    filesize = header.get("filesize")

    # Validate filename
    if not isinstance(filename, str) or not filename:
        raise ValueError("Invalid filename")

    # Remove directory components from filename
    filename = os.path.basename(filename)

    if filename in (".", ".."):
        raise ValueError("Invalid filename")

    # Validate file size
    if (
        not isinstance(filesize, int)
        or isinstance(filesize, bool)
        or filesize < 0
    ):
        raise ValueError("Invalid file size")

    # Create destination path
    filepath = os.path.join(SAVE_DIR, filename)

    print("\nReceiving file:", filename)
    print("File size:", filesize, "bytes")

    received = 0

    # Receive file in chunks
    with open(filepath, "wb") as file:

        while received < filesize:

            remaining = filesize - received

            chunk = conn.recv(min(CHUNK_SIZE, remaining))

            if not chunk:
                raise ConnectionError("File transfer interrupted")

            file.write(chunk)

            received += len(chunk)

            percentage = (received / filesize) * 100

            print(
                f"\rProgress: {percentage:.2f}%",
                end="",
                flush=True
            )

    print("\nFile received successfully!")
    print("Saved at:", filepath)


# Create TCP socket
server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

# Allow quick server restart
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

# Bind and listen
server.bind((HOST, PORT))
server.listen(5)

print(f"Server listening on {HOST}:{PORT}")
print("Save directory:", SAVE_DIR)

try:

    while True:

        conn, addr = server.accept()

        print("\nConnected by:", addr)

        try:

            while True:

                # Receive JSON packet
                packet = receive_packet(conn)

                if packet is None:
                    print("Client disconnected")
                    break

                packet_type = packet.get("type")

                # Process text message
                if packet_type == "message":

                    print("Client:", packet.get("text", ""))

                # Process file attachment
                elif packet_type == "file":

                    receive_file(conn, packet)

                # Process disconnection
                elif packet_type == "disconnect":

                    print("Client requested disconnection")
                    break

                else:

                    print("Unknown packet type:", packet_type)

        except (
            ConnectionError,
            OSError,
            ValueError,
            KeyError,
            TypeError
        ) as error:

            print("\nError:", error)

        finally:

            conn.close()
            print("Connection closed")

finally:

    server.close()
    print("Server stopped")
