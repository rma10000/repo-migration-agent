# Pydantic v1 to v2 Migration Runbook

## Serialization & Model Dumping
- Replace `model.dict()` with `model.model_dump()`.
- When using `by_alias=True` with JSON-compatible types, pass `mode="json"`:
  `model.model_dump(by_alias=True, mode="json")`.

## Field Validators
- Replace `@validator("field_name")` with `@field_validator("field_name")` and add `@classmethod` below it.
