from pydantic import ValidationError
from app.schemas.user import UserCreate

# Valid registration
try:
    user = UserCreate(
        first_name="Abhinav",
        last_name="User",
        username="Abhinav",
        email="abhinav@gmail.com",
        password="SecurePass123!",
        security_question="first_pet",
        security_answer="Milo",
    )

    print("Valid registration data!")
    print(user.model_dump(exclude={"password", "security_answer"}))

except ValidationError as error:
    print(error)


# Invalid registration
try:
    user = UserCreate(
        username="AB",
        email="invalid-email",
        password="weak",
        first_name="",
        last_name="",
        security_question="first_pet",
        security_answer="Milo",
    )

except ValidationError as error:
    print("\nValidation errors:")
    print(error)