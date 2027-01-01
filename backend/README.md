# Backend structure and logging

## Source layout

- `app/core/`: configuration, authentication/security utilities, logging,
  exception handlers, and shared WebSocket support.
- `app/models/`: SQLAlchemy database models.
- `app/schemas/`: request and response validation schemas.
- `app/services/`: business logic and database workflows.
- `app/routers/`: FastAPI endpoints that validate requests, call services, and
  map known failures to HTTP responses.
- `test_*.py`: backend unit and integration tests.

Keep endpoint-specific HTTP handling in routers and reusable business logic in
services. Do not put credentials, tokens, message bodies, or passwords in log
messages.

## Logging

`app/core/logging_config.py` configures the application-wide console logger.
Each log record includes a UTC timestamp, severity, module, source line,
function, and the complete message. Python's logging formatter appends the
complete traceback when exception information is provided; it does not
truncate messages.

Use the module logger and include safe identifiers and operation context:

```python
logger = logging.getLogger(__name__)

try:
    perform_operation()
except SomeExpectedInfrastructureError:
    logger.exception(
        "Failed to perform operation. Conversation ID: %s, user ID: %s",
        conversation_id,
        user_id,
    )
    raise
```

`logger.exception(...)` is the standard shorthand for an error log with
`exc_info=True`. Use it inside an `except` block when a traceback is needed.
Do not log an exception's raw message if it could contain secrets or user
content. Expected validation or permission failures should be logged at
warning level only when operationally useful; successful routine operations
belong at info level.

Run backend tests from this directory:

```powershell
python -m unittest discover
```
