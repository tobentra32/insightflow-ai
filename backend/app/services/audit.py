
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_audit_changes(
    db: Session,
    *,
    user_id: int,
    entity_type: str,
    entity_id: int,
    action: str,
    record_id: int | None = None,
    changes: dict[str, tuple[Any | None, Any | None]],
) -> None:
    """
    Add one audit-log row for each supplied field.

    Creation events retain all supplied fields, including fields
    whose initial value is None.

    Update events skip fields whose values have not changed.

    ``record_id`` optionally populates the existing record foreign key
    alongside the generic entity identity, keeping DatasetRecord.audit_logs
    relationships usable for record-level audit entries.

    Does not commit. The calling operation controls the transaction.
    """

    if not entity_type or len(entity_type) > 50:
        raise ValueError("Invalid audit entity type.")

    if not action or len(action) > 50:
        raise ValueError("Invalid audit action.")

    if entity_id <= 0:
        raise ValueError("Invalid audit entity ID.")

    if record_id is not None and record_id <= 0:
        raise ValueError("Invalid audit record ID.")

    for field_name, (old_value, new_value) in changes.items():
        if not field_name or len(field_name) > 255:
            raise ValueError("Invalid audit field name.")

        # Creation records the complete initial state, including None.
        # Other actions only record actual changes.
        if (
            action != "created"
            and type(old_value) is type(new_value)
            and old_value == new_value
        ):
            continue

        db.add(
            AuditLog(
                user_id=user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                record_id=record_id,
                field_name=field_name,
                old_value=old_value,
                new_value=new_value,
            )
        )
