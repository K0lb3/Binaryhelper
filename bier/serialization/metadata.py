"""
Used for assigning metadata to a specific type node.
Can be added multiple times to a given TypeNode to add multiple metadata entries.
"""


def is_metadata_annotation(annotation: object) -> bool:
    return isinstance(annotation, dict)


# this is done so you can prepend a space to your metadata values
# to make ruff emit a F722 error, which can be globally suppressed
# instead of the F841 error which might actually be useful
def _process_metadata_value(value: object):
    if isinstance(value, str):
        return value.lstrip(" ")

    return value


def parse_metadata_annotation(annotation) -> dict[str, object]:
    return {
        _process_metadata_value(x): _process_metadata_value(y)
        for x, y in annotation.items()
    }


__all__ = (
    "is_metadata_annotation",
    "parse_metadata_annotation",
)
