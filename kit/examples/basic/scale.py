"""Convert a percentage to a fraction in O(1)."""


def score(inputs: dict[str, float]) -> dict[str, float]:
    return {"fraction": inputs["percent"] / 100}


def check(inputs: dict[str, float], outputs: dict[str, float]) -> list[tuple[str, bool, float, float]]:
    fraction = outputs["fraction"]
    return [("unit interval", 0 <= fraction <= 1, fraction, 1)]
