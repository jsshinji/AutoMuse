"""Group and field descriptions derived from ``RecommenderCoreSettings``.

Nothing here is hand-maintained: labels, widgets and bounds come from the
``ui`` metadata on each field (``settings_meta``), env names from the
field's ``AliasChoices`` and hard bounds from its ``ge``/``le``/``gt``/``lt``.
"""

from __future__ import annotations

import types
from dataclasses import dataclass, replace
from typing import Any, Literal, Union, get_args, get_origin

import annotated_types
from pydantic.fields import FieldInfo

from tan_recommender.infrastructure.settings import RecommenderCoreSettings
from tan_recommender.infrastructure.settings_meta import GROUPS, UI_META_KEY


Kind = Literal["bool", "int", "float", "str"]


@dataclass(frozen=True, slots=True)
class FieldSpec:
    name: str
    kind: Kind
    optional: bool
    env_names: tuple[str, ...]
    group: str
    label: str
    widget: str
    help: str
    default: Any
    options: tuple[str, ...] | None
    examples: tuple[tuple[Any, str], ...]
    """Common values, each with a note on when to use it."""
    minimum: float | None
    maximum: float | None
    step: float | None
    secret: bool
    risk: str
    advanced: bool
    depends_on: str | None
    fallback: str | None

    @property
    def env_name(self) -> str:
        """Canonical env name: the first alias choice."""
        return self.env_names[0]

    @property
    def alias_env_names(self) -> tuple[str, ...]:
        """Other accepted names; some are what tool/lyric_vdb_builder calls the same setting."""
        return self.env_names[1:]


@dataclass(frozen=True, slots=True)
class GroupSpec:
    key: str
    label: str
    description: str
    fields: tuple[FieldSpec, ...]


def _hard_bounds(info: FieldInfo) -> tuple[float | None, float | None]:
    lower: float | None = None
    upper: float | None = None
    for constraint in info.metadata:
        if isinstance(constraint, annotated_types.Ge):
            lower = constraint.ge
        elif isinstance(constraint, annotated_types.Gt):
            lower = constraint.gt
        elif isinstance(constraint, annotated_types.Le):
            upper = constraint.le
        elif isinstance(constraint, annotated_types.Lt):
            upper = constraint.lt
    return lower, upper


def _kind(annotation: Any) -> tuple[Kind, bool]:
    """Scalar kind of a field, and whether ``None`` is allowed."""
    args = get_args(annotation)
    optional = False
    if get_origin(annotation) in (Union, types.UnionType):
        optional = type(None) in args
        (annotation,) = [arg for arg in args if arg is not type(None)]
    for kind, python_type in (("bool", bool), ("int", int), ("float", float), ("str", str)):
        if annotation is python_type:
            return kind, optional
    raise ValueError(f"unsupported settings annotation: {annotation!r}")


def _field_spec(name: str, info: FieldInfo) -> FieldSpec:
    extra = info.json_schema_extra
    if not isinstance(extra, dict) or UI_META_KEY not in extra:
        raise ValueError(f"settings field {name} has no UI metadata")
    meta: dict[str, Any] = extra[UI_META_KEY]
    lower, upper = _hard_bounds(info)
    options = meta.get("options")
    kind, optional = _kind(info.annotation)
    return FieldSpec(
        name=name,
        kind=kind,
        optional=optional,
        env_names=tuple(info.validation_alias.choices),
        group=meta["group"],
        label=meta["label"],
        widget=meta["widget"],
        help=meta.get("help", ""),
        default=info.default,
        options=tuple(options) if options is not None else None,
        examples=tuple((value, note) for value, note in meta.get("examples") or ()),
        # Display bounds from the metadata win; the hard bound fills the gap.
        minimum=meta.get("min", lower),
        maximum=meta.get("max", upper),
        step=meta.get("step"),
        secret=meta.get("secret", False),
        risk=meta.get("risk", "low"),
        advanced=meta.get("advanced", False),
        depends_on=meta.get("depends_on"),
        fallback=meta.get("fallback"),
    )


def build_schema(
    model: type[RecommenderCoreSettings] = RecommenderCoreSettings,
) -> tuple[GroupSpec, ...]:
    specs = [_field_spec(name, info) for name, info in model.model_fields.items()]
    return tuple(
        GroupSpec(
            key=group.key,
            label=group.label,
            description=group.description,
            fields=tuple(spec for spec in specs if spec.group == group.key),
        )
        for group in GROUPS
    )


def fields_by_name(groups: tuple[GroupSpec, ...]) -> dict[str, FieldSpec]:
    return {spec.name: spec for group in groups for spec in group.fields}


def localize(groups: tuple[GroupSpec, ...], lang: str) -> tuple[GroupSpec, ...]:
    """``groups`` with labels, help and example notes in ``lang``.

    Chinese is what ``settings.py`` holds; other languages come from
    ``field_text``. Everything else about a field stays as it is.
    """
    if lang == "zh":
        return groups
    from field_text import FIELDS, GROUPS

    def field(spec: FieldSpec) -> FieldSpec:
        label, help_, notes = FIELDS[spec.name][lang]
        examples = tuple((value, note) for (value, _), note in zip(spec.examples, notes))
        return replace(spec, label=label, help=help_, examples=examples)

    return tuple(
        replace(
            group,
            label=GROUPS[group.key][lang][0],
            description=GROUPS[group.key][lang][1],
            fields=tuple(field(spec) for spec in group.fields),
        )
        for group in groups
    )
