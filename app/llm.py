import json
from pathlib import Path
from openai import OpenAI
from .config import settings
from .prompt import build_prompt, scrub
from .tools import TOOLS, run_tool
from .context import RESUME as resume, CAPABILITIES as capabilities, LINKEDIN as linkedin

client = OpenAI(api_key=settings.openai_api_key)
RESUME = (Path(__file__).parent / "prompts" / "resume.md").read_text(encoding="utf-8")
company_name = "Tathwamayi Solutions"
MAX_TOOL_ROUNDS = 3

# Built once at startup. The founder's name and private contacts are scrubbed out of the sources here.
SYSTEM_PROMPT = build_prompt(
    company_name=settings.company_name,
    linkedin=linkedin,
    resume=resume,
    capabilities=capabilities,
)

def ask(message: str, history: list[dict], sid: str) -> str:
    message = message[: settings.max_message_chars]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *history[-settings.max_history:],
        {"role": "user", "content": message},
    ]

    for _ in range(MAX_TOOL_ROUNDS + 1):
        resp = client.chat.completions.create(
            model=settings.openai_model,
            messages=messages,
            tools=TOOLS,
            reasoning_effort="none",  # remove this line if you switch to a non-reasoning model
            max_completion_tokens=settings.max_output_tokens,
        )
        msg = resp.choices[0].message
        if not msg.tool_calls:
            # last line of defence: no founder name or private contact ever leaves the backend
            return scrub(msg.content or "")

        messages.append(msg.model_dump(exclude_none=True))
        for call in msg.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = run_tool(call.function.name, args, sid)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    return "Sorry, I couldn't finish that. Could you ask again?"