
from app.core.security import hash_password, verify_password

# Original password
password = "SecurePass123"

# Generate password hash
hashed_password = hash_password(password)

print("Generated hash:")
print(hashed_password)

# Verify correct password
correct = verify_password(
    "SecurePass123",
    hashed_password
)

print("\nCorrect password:", correct)

# Verify incorrect password
incorrect = verify_password(
    "WrongPassword123",
    hashed_password
)

print("Incorrect password:", incorrect)

# Generate another hash for the same password
second_hash = hash_password(password)

print("\nAre both hashes identical?:", hashed_password == second_hash)

# Verify the second hash
print(
    "Second hash verification:",
    verify_password(password, second_hash)
)
