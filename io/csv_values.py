r"""CSV: \N = NULL, пустое поле = пустая строка.

Обратная косая черта в начале текста удваивается при экспорте.
"""


def encode_csv_value(value):
    if value is None:
        return r"\N"
    if isinstance(value, str) and value.startswith("\\"):
        return "\\" + value
    return value


def decode_csv_value(value: str, legacy_empty_null: bool = False):
    if legacy_empty_null:
        return None if value == "" else value
    if value == r"\N":
        return None
    if value.startswith("\\\\"):
        return value[1:]
    return value
