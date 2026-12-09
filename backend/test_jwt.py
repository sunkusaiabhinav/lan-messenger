
from app.core.jwt import (
    create_access_token,
    verify_access_token
)

# Generate token for user ID 1
token = create_access_token(user_id=1)

print("Generated JWT successfully.")

# Verify valid token
user_id = verify_access_token(token)

print("\nValid token user ID:", user_id)

# Verify invalid token
invalid_user = verify_access_token("invalid.token.value")

print("Invalid token result:", invalid_user)

# Verify modified token
modified_token = token[:-5] + "xxxxx"

modified_user = verify_access_token(modified_token)

print("Modified token result:", modified_user)
