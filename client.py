
import socket
import os

from protocol import send_packet

HOST = "127.0.0.1"
PORT = 5000

CHUNK_SIZE = 64 * 1024


def send_message(client, message):
    send_packet(client, {
        "type": "message",
        "text": message
    })


def send_file(client, filepath):

    # Check whether file exists
    if not os.path.isfile(filepath):
        print("File not found!")
        return

    # Get filename and size
    filename = os.path.basename(filepath)
    filesize = os.path.getsize(filepath)

    # Send file metadata
    send_packet(client, {
        "type": "file",
        "filename": filename,
        "filesize": filesize
    })

    # Send actual file content in chunks
    with open(filepath, "rb") as file:

        sent = 0

        while True:
            chunk = file.read(CHUNK_SIZE)

            if not chunk:
                break

            client.sendall(chunk)
            sent += len(chunk)

    print(f"File sent: {filename}")
    print(f"Total bytes sent: {sent}")


client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

client.connect((HOST, PORT))

print("Connected to server!")

try:
    while True:

        print("\n1. Send message")
        print("2. Send file")
        print("3. Exit")

        choice = input("Choose option: ")

        if choice == "1":

            message = input("Enter message: ")

            send_message(client, message)

        elif choice == "2":

            filepath = input("Enter file path: ")

            send_file(client, filepath)

        elif choice == "3":

            send_packet(client, {
                "type": "disconnect"
            })

            break

        else:
            print("Invalid option")

finally:
    client.close()
    print("Client disconnected")
