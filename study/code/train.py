"""LoRA SFT that teaches a model five real command-line tools without tool text in its prompt.

python prepare.py --output ~/tinker-runs/trained_tools_real/data
python train.py data_path=~/tinker-runs/trained_tools_real/data dry_run=True      # cost estimate, no key
python train.py data_path=~/tinker-runs/trained_tools_real/data wandb_name=mini-r32

Round two trains on round one plus the coverage supplement (prepare.py --supplement):
python train.py data_path=DATA extra_train=DATA/train2.jsonl extra_valid=DATA/valid2.jsonl dry_run=True
"""

import asyncio
import json
import math
import re
from datetime import datetime
from pathlib import Path

import chz

from tinker_cookbook import cli_utils, hyperparam_utils, model_info
from tinker_cookbook.renderers import get_renderer
from tinker_cookbook.supervised import train as sup_train
from tinker_cookbook.tokenizer_utils import get_tokenizer
from tinker_cookbook.utils.cost_estimation import TokenUsage, fetch_model_pricing

from data import MODEL_NAME, ToolsDataset, ToolsDatasetBuilder, load_base, load_extra, render_sample, split_files
from eval import ToolsEvaluatorBuilder


@chz.chz
class CombinedDatasetBuilder(ToolsDatasetBuilder):
    """Round one plus the supplement: train on both train files, validate on both valid files."""

    extra_train: str = ""  # comma-separated files
    extra_valid: str = ""
    base_train: str = ""  # replaces data_path/train.jsonl (the repaired copy)
    base_valid: str = ""

    def __call__(self):
        renderer = get_renderer(self.renderer_name, get_tokenizer(self.model_name))
        splits = load_base(self.data_path, self.base_train, self.base_valid)
        extra = load_extra(self.extra_train, self.extra_valid, splits) if self.extra_train else {}
        rows = {s: [*splits[s], *extra.get(s, [])] for s in ("train", "valid")}
        train, valid = (
            ToolsDataset([render_sample(r, renderer, self.max_length, self.effort) for r in rows[s]], self.batch_size, self.seed)
            for s in ("train", "valid")
        )
        return train, valid


@chz.chz
class CLIConfig:
    data_path: str
    model_name: str = MODEL_NAME
    learning_rate: float | None = None  # default: hyperparam_utils.get_lr(model_name)
    batch_size: int = 32
    num_epochs: int = 1
    lora_rank: int = 32
    effort: float = 0.0  # Inkling thinking effort for training and evaluation
    max_length: int = 4096
    max_tokens: int = 512
    seed: int = 0
    eval_every: int = 50
    save_every: int = 0  # 0 saves only the final checkpoint; each save uses account storage
    log_path: str | None = None
    wandb_project: str | None = None
    wandb_name: str | None = None
    base_url: str | None = None
    extra_train: str = ""  # supplements' train files, comma-separated (prepare.py --supplement/--supplement3), trained on with the base train
    extra_valid: str = ""  # their valid files, comma-separated, validated on with the base valid
    base_train: str = ""  # replaces data_path/train.jsonl, e.g. the repaired train.r3.jsonl (prepare.py --repair-answers)
    base_valid: str = ""  # replaces data_path/valid.jsonl
    dry_run: bool = False
    budget_usd: float | None = None  # refuse to start if training plus validation is higher
    behavior_if_log_dir_exists: cli_utils.LogdirBehavior = "ask"


def manifest_name(file: str) -> str:
    """train2.jsonl -> manifest2.json, train3.jsonl -> manifest3.json, train.r3.jsonl -> manifest.r3.json, train.jsonl -> manifest.json."""
    m = re.fullmatch(r"(?:train|valid|test)(\d*)(\.r3)?\.jsonl", Path(file).name)
    return f"manifest{m.group(1)}{m.group(2) or ''}.json" if m else "manifest.json"


def refuse_placeholders(data_path: str, *extra_files: str) -> None:
    folders = [(Path(data_path), "manifest.json")] + [(Path(f).parent, manifest_name(f)) for f in extra_files if f]
    for folder, name in folders:
        manifest = folder / name
        if manifest.exists() and json.loads(manifest.read_text()).get("placeholder_answers"):
            raise ValueError(f"{folder} was written with placeholder answers (prepare --placeholders): not for training")


def preflight(cfg: CLIConfig) -> dict[str, object]:
    """Render every row locally and report sizes, overlap checks and the training estimate."""
    if not math.isfinite(cfg.effort) or not 0 <= cfg.effort < 1:
        raise ValueError("effort must be finite and in [0, 1)")
    if cfg.extra_valid and not cfg.extra_train:
        raise ValueError("extra_valid needs extra_train")
    files = [*split_files(cfg.extra_train), *split_files(cfg.extra_valid)]
    refuse_placeholders(cfg.data_path, *files, cfg.base_train, cfg.base_valid)
    splits = load_base(cfg.data_path, cfg.base_train, cfg.base_valid)  # raises if a request appears in two splits
    renderer = get_renderer(model_info.get_recommended_renderer_name(cfg.model_name), get_tokenizer(cfg.model_name))

    def measure(rows) -> int:
        return sum(render_sample(r, renderer, cfg.max_length, cfg.effort).model_input.length for r in rows)

    tokens = {split: measure(rows) for split, rows in splits.items()}
    extra_tokens: dict[str, int] = {}
    per_file: dict[str, dict[str, int]] = {}
    rows_n = {split: len(rows) for split, rows in splits.items()}
    if cfg.extra_train:
        extra = load_extra(cfg.extra_train, cfg.extra_valid, splits)
        extra_tokens = {s: measure(rows) for s, rows in extra.items()}
        for s in extra:
            tokens[s] += extra_tokens[s]
            rows_n[s] += len(extra[s])
        for f in files:
            from data import load_samples

            rows = load_samples(Path(f))
            per_file[Path(f).name] = {"rows": len(rows), "tokens": measure(rows)}
    steps = math.ceil(rows_n["train"] / cfg.batch_size) * cfg.num_epochs
    usage = TokenUsage(trained=tokens["train"] * cfg.num_epochs)
    # Each validation re-sends the growing conversation (about twice the tokens) and samples the assistant
    # turns once; the validation split's token count stands in for both.
    evals = math.ceil(steps / cfg.eval_every) if cfg.eval_every > 0 else 0
    validation = TokenUsage(prefill_uncached=2 * tokens["valid"] * evals, sampled=tokens["valid"] * evals)
    rates = fetch_model_pricing(cfg.model_name)
    usd = None if rates is None else rates.estimate_usd(usage)
    validation_usd = None if rates is None else rates.estimate_usd(validation)
    if usd is not None and validation_usd is not None:
        total = usd + validation_usd
        if cfg.budget_usd is not None and total > cfg.budget_usd:
            raise ValueError(f"Training ${usd:.2f} plus validation ${validation_usd:.2f} exceeds budget_usd={cfg.budget_usd}")
    return {
        "rows": rows_n,
        "tokens_per_split": tokens,
        "supplement_tokens": extra_tokens,  # included in tokens_per_split (train and valid) when extra_train is given
        "files": per_file,
        "base_files": {"train": cfg.base_train or "train.jsonl", "valid": cfg.base_valid or "valid.jsonl"},
        "steps": steps,
        "trained_tokens": usage.trained,
        "training_estimate_usd": usd,
        "validation_estimate_usd": validation_usd,
        "learning_rate": cfg.learning_rate or hyperparam_utils.get_lr(cfg.model_name),
    }


def build_config(cfg: CLIConfig, log_path: str) -> sup_train.Config:
    renderer_name = model_info.get_recommended_renderer_name(cfg.model_name)
    return sup_train.Config(
        log_path=log_path,
        model_name=cfg.model_name,
        recipe_name="recipe_trained_tools_real",
        renderer_name=renderer_name,
        dataset_builder=(CombinedDatasetBuilder if cfg.extra_train or cfg.base_train or cfg.base_valid else ToolsDatasetBuilder)(
            data_path=cfg.data_path,
            model_name=cfg.model_name,
            renderer_name=renderer_name,
            batch_size=cfg.batch_size,
            max_length=cfg.max_length,
            effort=cfg.effort,
            seed=cfg.seed,
            **({"extra_train": cfg.extra_train, "extra_valid": cfg.extra_valid, "base_train": cfg.base_train, "base_valid": cfg.base_valid}
               if cfg.extra_train or cfg.base_train or cfg.base_valid else {}),
        ),
        learning_rate=cfg.learning_rate or hyperparam_utils.get_lr(cfg.model_name),
        lr_schedule="linear",
        num_epochs=cfg.num_epochs,
        lora_rank=cfg.lora_rank,
        evaluator_builders=[
            ToolsEvaluatorBuilder(
                data_file=str(Path(cfg.data_path) / "valid.tasks.jsonl"),
                model_name=cfg.model_name,
                effort=cfg.effort,
                max_tokens=cfg.max_tokens,
                log_path=log_path,
            ),
            *(
                ToolsEvaluatorBuilder(
                    data_file=f,
                    model_name=cfg.model_name,
                    effort=cfg.effort,
                    max_tokens=cfg.max_tokens,
                    log_path=log_path,
                    prefix=f"{Path(f).stem}/tools",
                )
                for f in split_files(cfg.extra_valid)
            ),
        ],
        eval_every=cfg.eval_every,
        save_every=cfg.save_every,
        wandb_project=cfg.wandb_project,
        wandb_name=cfg.wandb_name,
        base_url=cfg.base_url,
        # Finish each update before validating so evaluation matches the saved weights.
        submit_ahead=0,
    )


async def cli_main(cfg: CLIConfig) -> None:
    report = preflight(cfg)
    print(json.dumps(report, indent=2))
    if cfg.dry_run:
        return
    run_name = cfg.wandb_name or f"{cfg.model_name.split('/')[-1]}-{datetime.now():%Y-%m-%d-%H-%M}"
    log_path = cfg.log_path or cli_utils.runs_path("trained_tools_real", run_name)
    cli_utils.check_log_dir(log_path, behavior_if_exists=cfg.behavior_if_log_dir_exists)
    await sup_train.main(build_config(cfg, log_path))


if __name__ == "__main__":
    asyncio.run(cli_main(chz.entrypoint(CLIConfig)))
