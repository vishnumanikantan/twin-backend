from pathlib import Path

PROMPTS = Path(__file__).parent / "prompts"

def load(name: str) -> str:
    path = PROMPTS / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Missing context file: {path}")
    return path.read_text(encoding="utf-8")

LINKEDIN = load("linkedin")
RESUME = load("resume")
CAPABILITIES = load("capabilities")