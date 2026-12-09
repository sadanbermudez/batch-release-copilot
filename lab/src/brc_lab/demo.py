"""Hidden ground truth for the simulated samples (never exposed to the agent)."""
import random


def demo_samples(n: int = 12, seed: int = 7) -> dict[str, float]:
    rng = random.Random(seed)
    return {f"S{i:02d}": round(rng.uniform(150, 1800), 1) for i in range(1, n + 1)}
