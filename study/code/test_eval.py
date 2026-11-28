import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

import eval as E
import prompts as P
import tools
import world as W
from data import MODEL_NAME, Task, generation_prompt, load_tasks
from tinker_cookbook import model_info, renderers
from tinker_cookbook.renderers.tml_v0 import TmlV0Renderer
from tinker_cookbook.tokenizer_utils import get_tokenizer

RENDERER = cast(
    TmlV0Renderer,
    renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME)),
)


def call(command: str, call_id: str = "c1") -> renderers.Message:
    body = renderers.ToolCall.FunctionBody(name="bash", arguments=json.dumps({"command": command}))
    return renderers.Message(role="assistant", content="", tool_calls=[renderers.ToolCall(id=call_id, function=body)])


def tool_msg(text: str, call_id: str = "c1") -> renderers.Message:
    return renderers.Message(role="tool", name="bash", tool_call_id=call_id, content=text)


class Replay:
    """Replays rendered assistant turns after checking that each prompt equals the expected one."""

    def __init__(self, conversation: list[renderers.Message], targets: list[int]):
        self.conversation, self.targets = conversation, list(targets)

    async def sample(self, *, prompt, **kwargs) -> SimpleNamespace:
        i = self.targets.pop(0)
        expected = generation_prompt(RENDERER, self.conversation[:i], 0.0)
        assert prompt.to_ints() == expected.to_ints()
        full, _ = RENDERER.build_supervised_example(self.conversation[: i + 1], effort=0.0)
        return SimpleNamespace(sequences=[SimpleNamespace(tokens=full.to_ints()[prompt.length :])])


def test_arm_prompts() -> None:
    request = "what time is it in Tokyo?"
    tokens = {arm: generation_prompt(RENDERER, P.arm_messages(request, arm, RENDERER), 0.0).length for arm in P.ARMS}
    assert tokens["adapter"] == tokens["bare"] < 100 and tokens["manual"] > 1500
    adapter = P.arm_messages(request, "adapter", RENDERER)
    assert adapter[0]["content"] == P.INSTRUCTION and len(adapter) == 2
    assert not any(name in str(adapter) for name in tools.TOOLS)  # no tool text at all
    assert P.arm_messages(request, "bare", RENDERER) == adapter
    manual = P.arm_messages(request, "manual", RENDERER)
    declared = json.loads(cast(str, manual[1]["content"]))
    assert [t["function"]["name"] for t in declared] == ["bash"]  # declared through the renderer
    system = str(manual[0]["content"])
    assert P.INSTRUCTION in system and P.ONE_CALL in system
    for tool in tools.TOOLS:
        assert tools.manual(tool) in system  # the real --help text, read from the binary
    with pytest.raises(ValueError, match="Unknown arm"):
        P.arm_messages(request, "stock", RENDERER)


def test_parse_turn() -> None:
    assert E.parse_turn(call("dateit now"), True) == ("call", "dateit now")
    assert E.parse_turn(renderers.Message(role="assistant", content="ok"), True)[0] == "final"
    body = renderers.ToolCall.FunctionBody(name="memit", arguments=json.dumps({"command": "list"}))
    other = renderers.Message(role="assistant", content="", tool_calls=[renderers.ToolCall(id="x", function=body)])
    assert E.parse_turn(other, True)[0] == "invalid"  # only the bash call shape is run
    bad = renderers.ToolCall.FunctionBody(name="bash", arguments=json.dumps({"cmd": "x"}))
    assert E.parse_turn(renderers.Message(role="assistant", content="", tool_calls=[renderers.ToolCall(id="x", function=bad)]), True)[0] == "invalid"
    assert E.parse_turn(renderers.Message(role="assistant", content="x"), False)[0] == "malformed"
    assert E.parse_turn(renderers.Message(role="assistant", content="x"), False, True)[0] == "truncated"
    two = call("dateit now").get("tool_calls", [])
    assert E.parse_turn(renderers.Message(role="assistant", content="", tool_calls=[*two, *two]), True)[0] == "parallel"


def episode(task: Task, commands: list[str], kinds: list[str], answered: bool = True) -> E.Episode:
    return E.Episode(task, "adapter", commands, kinds, sum(k != "final" for k in kinds), [10] * len(kinds), 5, answered)


def test_scores_come_from_execution() -> None:
    t = Task("a", "r", reference=["dateit now --tz Tokyo"])
    right = episode(t, ["dateit now --tz Tokyo"], ["call", "final"])
    spelled = episode(t, ["dateit now --tz Asia/Tokyo"], ["call", "final"])
    wrong = episode(t, ["dateit now --tz Seoul"], ["call", "final"])
    extra = episode(t, ["dateit now --tz Tokyo", "dateit now"], ["call", "call", "final"])
    typo = episode(t, ["dateit nowish --tz Tokyo"], ["call", "final"])
    none = episode(t, [], ["final"])
    garbled = episode(t, [], ["malformed"], answered=False)
    s = {n: E.score(e) for n, e in dict(right=right, spelled=spelled, wrong=wrong, extra=extra, typo=typo, none=none, garbled=garbled).items()}
    assert s["right"]["first_command_right"] == s["spelled"]["first_command_right"] == 1
    assert s["wrong"]["first_command_right"] == 0 and s["wrong"]["first_call_well_formed"] == 1
    assert s["typo"]["first_call_well_formed"] == 0 and s["typo"]["first_command_right"] == 0
    assert s["extra"]["first_command_right"] == 1 and s["extra"]["exact_sequence"] == 0 and s["extra"]["calls_made"] == 2
    assert s["none"]["first_call_made"] == 0 and s["garbled"]["first_turn_malformed"] == 1
    nt = Task("n", "r", reference=[])
    assert E.score(episode(nt, [], ["final"]))["no_tool_right"] == 1
    assert E.score(episode(nt, ["dateit now"], ["call", "final"]))["no_tool_right"] == 0
    chain = Task("c", "r", reference=["fetch_trending -n 1 --urls-only space"], then=["readit https://h.example/a-b-c"])
    ok = episode(chain, ["fetch_trending -n 1 --urls-only space", "readit https://h.example/a-b-c"], ["call", "call", "final"])
    short = episode(chain, ["fetch_trending -n 1 --urls-only space"], ["call", "final"])
    assert E.score(ok)["two_step_exact"] == 1 and E.score(short)["two_step_exact"] == 0 and E.score(short)["two_step"] == 1
    summary = E.summarize([right, wrong, none])
    assert summary["first_command_right"]["k"] == 1 and summary["first_command_right"]["n"] == 3
    assert summary["episodes"] == 3


def test_wilson_and_bootstrap() -> None:
    w = E.wilson(8, 10)
    assert w["rate"] == 0.8 and 0.49 < w["low"] < 0.5 and 0.94 < w["high"] < 0.95
    assert E.wilson(0, 0)["n"] == 0
    assert E.wilson(10, 10)["high"] == 1.0 and E.wilson(10, 10)["low"] > 0.69
    a, b = [1.0] * 30 + [0.0] * 10, [1.0] * 20 + [0.0] * 20
    r = E.paired_bootstrap(a, b)
    assert r["diff"] == pytest.approx(25.0) and r["low"] < r["diff"] < r["high"]
    assert E.paired_bootstrap(a, b) == r  # seed 0
    with pytest.raises(ValueError):
        E.paired_bootstrap([1.0], [])


@pytest.mark.parametrize("arm", ["adapter", "manual", "bare"])
def test_closed_loop_runs_the_predicted_command(arm: str) -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    with W.episode() as w:
        result = W.tool_text(W.run("dateit now --tz Tokyo", w))
    conversation = P.arm_messages(t.request, arm, RENDERER)
    start = len(conversation)
    conversation += [call("dateit now --tz Tokyo"), tool_msg(result), renderers.Message(role="assistant", content="It is 03:00 in Tokyo.")]
    ep = asyncio.run(E.run_episode(t, arm, Replay(conversation, [start, start + 2]), RENDERER, 0.0, 512))
    assert ep.end == "answered" and ep.kinds == ["call", "final"] and ep.final_answer == "It is 03:00 in Tokyo."
    assert len(ep.prompt_tokens_by_turn) == 2 and ep.prompt_tokens == sum(ep.prompt_tokens_by_turn)
    assert E.score(ep)["exact_sequence"] == 1 and E.score(ep)["first_command_right"] == 1


def test_closed_loop_with_a_follow_up_turn() -> None:
    import tasks as T

    first = "readit https://harborridgecourier.example/news/story-one-about-tides --max-chars 1500"
    with W.episode() as w:
        out1 = W.tool_text(W.run(first, w))
        second = T.continue_commands(first, out1)[0]
        assert "--offset" in second
        out2 = W.tool_text(W.run(second, w))
    t = Task("c", "read the story", reference=[first], then=[second], followup="go on")
    conv = P.arm_messages(t.request, "adapter", RENDERER)
    start = len(conv)
    conv += [
        call(first), tool_msg(out1), renderers.Message(role="assistant", content="First part."),
        renderers.Message(role="user", content="go on"),
        call(second, "c2"), tool_msg(out2, "c2"), renderers.Message(role="assistant", content="Second part."),
    ]
    ep = asyncio.run(E.run_episode(t, "adapter", Replay(conv, [start, start + 2, start + 4, start + 6]), RENDERER, 0.0, 512))
    assert ep.kinds == ["call", "final", "call", "final"] and ep.end == "answered"
    assert E.score(ep)["two_step_exact"] == 1


def test_notes_set_up_in_the_task_are_there_for_the_model() -> None:
    t = Task("m", "what did I save about tea?", setup=["memit add 'green tea at noon'"], reference=["memit find tea"])
    with W.episode(t.setup) as w:
        out = W.tool_text(W.run("memit find tea", w))
    assert "green tea at noon" in out
    conv = P.arm_messages(t.request, "adapter", RENDERER)
    start = len(conv)
    conv += [call("memit find tea"), tool_msg(out), renderers.Message(role="assistant", content="Green tea at noon.")]
    ep = asyncio.run(E.run_episode(t, "adapter", Replay(conv, [start, start + 2]), RENDERER, 0.0, 512))
    assert E.score(ep)["first_command_right"] == 1


def test_garbled_call_is_malformed_and_logged(tmp_path: Path) -> None:
    garbled = (
        "<|message_model|><|content_thinking|>Need a note.<|end_message|><|message_model|>bash"
        '<|content_invoke_tool_json|>{"name"""bash","args":{"command":"memit list"}}<|end_message|>'
        "<|content_model_end_sampling|>"
    )
    tokens = RENDERER.tokenizer.encode(garbled, add_special_tokens=False)

    class Garbled:
        async def sample(self, **kwargs: object) -> SimpleNamespace:
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=tokens)])

    task = Task("g", "list my notes", reference=["memit list"], setup=["memit add one"])
    metrics = asyncio.run(E.ToolsEvaluator([task], "adapter", log_path=str(tmp_path), prefix="x")(Garbled()))
    assert metrics["x/adapter/first_turn_malformed"] == 1 and metrics["x/adapter/first_command_right"] == 0
    rows = [json.loads(line) for p in tmp_path.glob("*.jsonl") for line in p.read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["end"] == "malformed" and rows[0]["calls"] == [] and rows[0]["first_call"] is None
    for key in ("prompt_tokens_by_turn", "final_answer", "messages", "scores", "reference", "kind"):
        assert key in rows[0]
    with pytest.raises(ValueError, match="Unknown arm"):
        E.ToolsEvaluator([task], arm="stock")


def test_blind_file_format(tmp_path: Path) -> None:
    f = tmp_path / "blind.jsonl"
    f.write_text(
        json.dumps({"id": "b1", "request": "when is the next friday?", "setup": [], "reference": ["dateit next friday"], "then": []}) + "\n"
        + json.dumps({"id": "b2", "request": "what did I save about tea", "setup": ["memit add 'tea at 5'"], "reference": ["memit find tea"], "then": ["memit show 1"]}) + "\n"
        + json.dumps({"id": "b3", "request": "what is a leap year", "setup": [], "reference": [], "then": []}) + "\n"
    )
    tasks = load_tasks(f)
    assert [t.id for t in tasks] == ["b1", "b2", "b3"]
    assert tasks[1].setup == ["memit add 'tea at 5'"] and tasks[1].then == ["memit show 1"] and tasks[2].reference == [] and not tasks[2].tool_needed
    f.write_text(f.read_text() + json.dumps({"id": "b1", "request": "x"}) + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_tasks(f)


def test_dry_run_counts_prompt_tokens_per_arm(capsys) -> None:
    E.main(["--dry-run"])
    out = json.loads(capsys.readouterr().out)
    assert set(out["prompt_tokens"]) == set(P.ARMS) and out["prompt_tokens"]["manual"] > 10 * out["prompt_tokens"]["adapter"]
