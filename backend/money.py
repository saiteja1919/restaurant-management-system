from typing import Annotated

from pydantic import AfterValidator, StringConstraints


def _normalize_rupees(value: str) -> str:
    rupees, _, paise = value.partition(".")
    return f"{rupees.lstrip('0') or '0'}.{paise.ljust(2, '0')}"


RupeeAmount = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^[0-9]+(?:\.[0-9]{1,2})?$"),
    AfterValidator(_normalize_rupees),
]


def rupees_to_paise(amount: str) -> int:
    return int(amount.replace(".", ""))


def format_rupees(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    rupees, remainder = divmod(abs(paise), 100)
    return f"{sign}{rupees}.{remainder:02d}"
