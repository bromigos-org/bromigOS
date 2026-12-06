import copy
import re
from typing import NotRequired, TypeAlias, TypedDict

Value: TypeAlias = str | int | bool | None | list["Value"] | dict[str, "Value"]
Issue: TypeAlias = tuple[tuple[str, ...], str]


class Writer(TypedDict):
    model: str
    merge: str
    fallback_models: NotRequired[list[str]]
    harness: NotRequired[str]
    claude_for: NotRequired[dict[str, list[str]]]
    context_tokens: NotRequired[int]
    layer: NotRequired[str]


class Lane(TypedDict):
    families: list[str]
    labels: NotRequired[list[str]]
    words: NotRequired[list[str]]
    paths: NotRequired[list[str]]
    share: NotRequired[bool]


class Writers(TypedDict, total=False):
    weights: dict[str, int]
    lanes: dict[str, Lane]
    second_try: str
    schedules_on_claude: bool
    account_five_hour_pct: int
    account_week_pct: int


class Models(TypedDict):
    gateway: str
    prefilter: str
    gate: list[str]
    author: list[str]
    second_reviewer: str
    agent_model: str
    second_models: NotRequired[list[str]]
    model_families: NotRequired[dict[str, str]]
    work_gpt: NotRequired[Writer]
    work_local: NotRequired[Writer]


class Company(TypedDict):
    models: NotRequired[Models]
    writers: NotRequired[Writers]


class Review(TypedDict, total=False):
    gateway_url: str
    prefilter_model: str
    gate_model: str
    gate_fallback_models: list[str]
    second_reviewer: str
    second_models: list[str]
    model_families: dict[str, str]


class Engine(TypedDict, total=False):
    review: Review
    agent_model: str
    work_gpt: Writer
    work_local: Writer
    writers: Writers


def problems(doc: Company) -> list[Issue]:
    models = doc.get("models") or {}
    if not models:
        return []
    out = []
    authors = models["author"]
    second = models["second_reviewer"]
    candidates = models.get("second_models", [])
    if (second == "gateway") != bool(candidates):
        out.append((("models", "second_models"), "gateway second review needs one to four candidates; other reviewer modes take none"))
    for key in ("gate", "second_models"):
        if any(name.lower().startswith("copilot-") for name in models.get(key, [])):
            out.append((("models", key), "Copilot models need the engine's copilot.on policy, which this manifest does not configure"))
    if not set(authors) & {"claude", "gpt"}:
        out.append((("models", "author"), "local-only general scheduling is unsupported by this engine; choose Claude or GPT alongside local"))
    for family, key in (("gpt", "work_gpt"), ("local", "work_local")):
        block = models.get(key)
        if family in authors and not (block and block["model"]):
            out.append((("models", key), f"needed when models.author includes {family}"))
        if block and block["merge"] == "after_review" and not second:
            out.append((("models", key, "merge"), "after_review needs models.second_reviewer"))
        if block and block["model"].lower().startswith("copilot-"):
            out.append((("models", key, "model"), "Copilot models cannot be primary writers"))
    gpt = models.get("work_gpt") or {}
    fallbacks = gpt.get("fallback_models", [])
    if fallbacks:
        names = [gpt["model"], *fallbacks]
        if (len(set(names)) != len(names) or gpt.get("harness", "codex") != "codex"
                or any(not re.match(r"^(?:openai/)?(?:gpt-|chatgpt-|codex|o[0-9])", name, re.IGNORECASE) for name in names)):
            out.append((("models", "work_gpt", "fallback_models"), "use distinct GPT-family models with a GPT primary and the codex harness"))
    writers = doc.get("writers") or {}
    weights = writers.get("weights", {family: int(family in authors) for family in ("claude", "gpt")})
    if not sum(weights.values()):
        out.append((("writers", "weights"), "give Claude or GPT a positive share; local uses explicit lanes or model:local"))
    for family, weight in weights.items():
        if weight and family not in authors:
            out.append((("writers", "weights", family), f"positive share needs {family} in models.author"))
    for name, lane in writers.get("lanes", {}).items():
        if not any(lane.get(key) for key in ("labels", "words", "paths")):
            out.append((("writers", "lanes", name), "needs explicit matching labels, words or paths"))
        for family in lane["families"]:
            author = "local" if family == "lab" else family
            if author not in authors:
                out.append((("writers", "lanes", name, "families"), f"{family} needs {author} in models.author"))
    return out


def render(doc: Company) -> Engine:
    models = doc["models"]
    out = {key: copy.deepcopy(models[key]) for key in ("work_gpt", "work_local") if key in models}
    authors = models["author"]
    writers = copy.deepcopy(doc.get("writers") or {})
    if writers or authors != ["claude"]:
        writers.setdefault("weights", {family: int(family in authors) for family in ("claude", "gpt")})
        if "claude" not in authors:
            writers.setdefault("schedules_on_claude", False)
            if "work_gpt" in out:
                out["work_gpt"].setdefault("claude_for", {"labels": [], "words": []})
        out["writers"] = writers
    return out


def adopt_models(business: Engine) -> Models:
    review = business.get("review") or {}
    models = {"gateway": review.get("gateway_url", ""), "prefilter": review.get("prefilter_model", ""),
              "gate": [review.get("gate_model", ""), *review.get("gate_fallback_models", [])],
              "second_reviewer": review.get("second_reviewer", ""),
              "agent_model": business.get("agent_model", "")}
    for key in ("second_models", "model_families"):
        if key in review:
            models[key] = copy.deepcopy(review[key])
    for key in ("work_gpt", "work_local"):
        if key in business:
            models[key] = copy.deepcopy(business[key])
            models[key].setdefault("merge", "after_claude")
    weights = (business.get("writers") or {}).get("weights", {"claude": 1, "gpt": 0})
    authors = {family for family, share in weights.items() if share}
    for lane in (business.get("writers") or {}).get("lanes", {}).values():
        authors.update("local" if family == "lab" else family for family in lane["families"])
    if (models.get("work_gpt") or {}).get("model"):
        authors.add("gpt")
    if (models.get("work_local") or {}).get("model"):
        authors.add("local")
    if models.get("work_gpt") and "claude" not in authors:
        models["work_gpt"].setdefault("claude_for", {"labels": ["lore", "canon", "art"], "words": ["lore", "canon", "art"]})
    models["author"] = [family for family in ("claude", "gpt", "local") if family in authors]
    return models


def adopt_writers(business: Engine) -> Writers:
    writers = copy.deepcopy(business.get("writers") or {})
    weights = writers.setdefault("weights", {})
    weights.setdefault("claude", 1)
    weights.setdefault("gpt", 0)
    writers.setdefault("schedules_on_claude", True)
    return writers
