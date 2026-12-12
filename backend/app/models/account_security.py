from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AccountSecurity(Base):
    __tablename__ = "account_security"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    security_question: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    security_answer_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
