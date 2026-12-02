"""Optional, per-draft PDF settings. An empty object follows the selected template."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Typography:
    body_pt: float | None = None
    margin_mm: float | None = None
    line_height: float | None = None
    balance: bool = True

    @classmethod
    def parse(cls, data=None):
        if data is None:
            return cls()
        ranges = {"body_pt": (9, 12), "margin_mm": (8, 24), "line_height": (1.15, 1.5)}
        if not isinstance(data, dict) or data.keys() - {*ranges, "balance"}:
            raise ValueError("Invalid PDF typography settings.")
        for key, (low, high) in ranges.items():
            if key in data and (type(data[key]) not in (int, float) or not low <= data[key] <= high):
                raise ValueError(f"{key} must be a number from {low} to {high}.")
        if "balance" in data and not isinstance(data["balance"], bool):
            raise ValueError("balance must be true or false.")
        return cls(**data)

    def options(self):
        defaults = Typography()
        return {k: v for k, v in vars(self).items() if v != getattr(defaults, k)}
