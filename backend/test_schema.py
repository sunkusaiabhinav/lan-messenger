from pydantic import ValidationError
from app.schemas.user import UserCreate

# Valid registration
try:
    user = UserCreate(
        username="Abhinav",
        email="abhinav@gmail.com",
        password="SecurePass123"
    )

    print("Valid registration data!")
    print(user.model_dump(exclude={"password"}))

except ValidationError as error:
    print(error)


# Invalid registration
try:
    user = UserCreate(
        username="AB",
        email="invalid-email",
        password="123"
    )

except ValidationError as error:
    print("\nValidation errors:")
    print(error)