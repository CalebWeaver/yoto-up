from loguru import logger


def get_pydantic_field_description(model: object, field_name: str) -> str:
    """Return the Pydantic `Field` description for `field_name` on `model`.

    `model` may be a Pydantic model class or instance. Returns empty string
    when no description is available.
    """
    try:
        cls = model if isinstance(model, type) else getattr(model, "__class__", None)
        if cls is None:
            return ""

        # Only support Pydantic v2: use model_fields
        mf = getattr(cls, "model_fields", None)
        if mf is None:
            return ""
        f = mf.get(field_name)
        if f is None:
            return ""
        # FieldInfo in v2 exposes .description directly or in .extra
        desc = getattr(f, "description", None)
        if desc:
            return desc
        extra = getattr(f, "extra", None) or {}
        return extra.get("description", "") or ""
    except Exception:
        logger.debug(f"get_pydantic_field_description: failed for {model}/{field_name}")
        return ""
