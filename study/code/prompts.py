"""The four evaluation arms.

adapter  the fine-tuned model; system message = the old INSTRUCTION only, no tool text at all
manual   the stock model with a `bash` tool declared through the renderer, and the five tools' `--help` texts
bare     the stock model with the same system message as the adapter: no tool declared, no manuals
native   the stock model with each of the five tools declared as its own function (name = the tool, description = its
         manual, one string parameter `args` for everything after the name); the harness runs `<name> <args>`

`answer_hint` (manual and native only) adds one line to the system message asking for a short final answer.
"""

from tinker_cookbook import renderers
from tinker_cookbook.recipes.trained_tools.prompts import FIXTURE, INSTRUCTION, SYSTEM  # noqa: F401

import tools

ARMS = ("adapter", "manual", "bare", "native")
DEFAULT_ARMS = ("adapter", "manual", "bare")  # what eval.py runs unless told otherwise (round-one behaviour)
HINT_ARMS = ("manual", "native")
ONE_CALL = "Call bash with one command per turn."
ONE_TOOL = "Call one tool per turn."
ANSWER_HINT = "Keep the final answer short: a few sentences, not a copy of the tool output."
ARGS_DESCRIPTION = "Everything after the tool name, as one string, written the way you would type it (quote any value that contains spaces)."

BASH_SPEC = renderers.ToolSpec(
    name="bash",
    description="Run one command line. It runs without a shell: no pipes, no redirects, one program per call.",
    parameters={
        "type": "object",
        "properties": {"command": {"type": "string", "description": "The command line to run."}},
        "required": ["command"],
    },
)


def hint_line(arm: str, answer_hint: bool) -> str:
    return f"\n{ANSWER_HINT}" if answer_hint and arm in HINT_ARMS else ""


def manual_system(answer_hint: bool = False) -> str:
    return f"{INSTRUCTION}\n{ONE_CALL}{hint_line('manual', answer_hint)}\n\n{tools.manuals()}"


def native_system(answer_hint: bool = False) -> str:
    return f"{INSTRUCTION}\n{ONE_TOOL}{hint_line('native', answer_hint)}"


def native_specs() -> list[renderers.ToolSpec]:
    """The five tools, each its own function: its name, its full manual as the description, one `args` string."""
    return [
        renderers.ToolSpec(
            name=tool,
            description=tools.manual_text(tool),
            parameters={
                "type": "object",
                "properties": {"args": {"type": "string", "description": ARGS_DESCRIPTION}},
                "required": ["args"],
            },
        )
        for tool in tools.TOOLS
    ]


def arm_messages(request: str, arm: str, renderer: renderers.Renderer, answer_hint: bool = False) -> list[renderers.Message]:
    """Prompt for one arm. ``manual`` declares ``bash`` and ``native`` the five tools, both through the renderer's own tool path."""
    user = renderers.Message(role="user", content=request)
    if arm == "manual":
        return [*renderer.create_conversation_prefix_with_tools([BASH_SPEC], manual_system(answer_hint)), user]
    if arm == "native":
        return [*renderer.create_conversation_prefix_with_tools(native_specs(), native_system(answer_hint)), user]
    if arm not in ("adapter", "bare"):
        raise ValueError(f"Unknown arm {arm!r}; expected one of {ARMS}")
    return [renderers.Message(role="system", content=INSTRUCTION), user]
