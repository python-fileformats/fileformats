"""Generic Pydra tasks used to convert between formats when no direct converter is
available, either by chaining converters together to convert via intermediate formats
or by mapping a converter over the items of a collection. Kept separate from
converter_helpers so that Pydra is only imported when they are required"""

import typing as ty
from collections import Counter

import attrs
from pydra.compose import python, workflow

from .converter_helpers import Converter
from .exceptions import FormatConversionError
from .fileset import FileSet


def step_names(chain: ty.Sequence[Converter]) -> list[str]:
    """Names of the nodes for each converter in the chain, i.e. the name of the converter
    task class, suffixed with a counter if the same converter appears more than once

    Parameters
    ----------
    chain : Sequence[Converter]
        the converters in the chain

    Returns
    -------
    list[str]
        names of the nodes for each converter in the chain
    """
    counts: Counter[str] = Counter()
    names = []
    for conv in chain:
        name = type(conv.task).__name__
        counts[name] += 1
        names.append(name if counts[name] == 1 else f"{name}_{counts[name]}")
    return names


def assign_kwargs(
    chain: ty.Sequence[Converter], kwargs: ty.Dict[str, ty.Any]
) -> list[dict[str, ty.Any]]:
    """Assigns keyword arguments to the converters in the chain. Plain keys are applied
    to every converter that has an input of that name, while keys of the form
    "<step-name>.<input>" are only applied to the named step (see `step_names`)

    Parameters
    ----------
    chain : Sequence[Converter]
        the converters in the chain
    kwargs : dict[str, Any]
        the keyword arguments to assign

    Returns
    -------
    list[dict[str, Any]]
        the keyword arguments to apply to each converter in the chain

    Raises
    ------
    FormatConversionError
        if a keyword argument doesn't match an input of any (or the named) converter
    """
    names = step_names(chain)
    assigned: list[dict[str, ty.Any]] = [{} for _ in chain]
    for key, value in kwargs.items():
        if "." in key:
            step_name, field_name = key.split(".", 1)
            if step_name not in names:
                raise FormatConversionError(
                    f"No converter step named {step_name!r} in chain, {names}, to "
                    f"apply {key!r} to"
                )
            indices = [names.index(step_name)]
        else:
            field_name = key
            indices = list(range(len(chain)))
        matched = False
        for i in indices:
            if _accepts(chain[i], field_name):
                assigned[i][field_name] = value
                matched = True
        if not matched:
            raise FormatConversionError(
                f"{key!r} doesn't match an input of any of the converters in the chain, "
                f"{names}"
            )
    return assigned


def _accepts(conv: Converter, field_name: str) -> bool:
    """Whether a converter accepts a keyword argument, either as an input of its task
    or, for converters that wrap others (see `Converter.wrapped`), as an input of any
    of the converters it wraps"""
    wrapped = conv.wrapped
    if wrapped is not None:
        return any(_accepts(w, field_name) for w in wrapped)
    return field_name != conv.in_file and field_name in attrs.fields_dict(
        type(conv.task)
    )


@workflow.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def ConverterChain(
    in_file: FileSet,
    chain: list[Converter],
    converter_kwargs: ty.Optional[dict[str, ty.Any]] = None,
) -> FileSet:
    """Applies a chain of converters in sequence

    Parameters
    ----------
    in_file : FileSet
        the file-set to convert
    chain : list[Converter]
        the converters to apply, in order
    converter_kwargs : dict[str, Any], optional
        keyword arguments to pass to the converters, see `assign_kwargs`

    Returns
    -------
    out_file : FileSet
        the converted file-set
    """
    out_file = in_file
    for conv, name, kwargs in zip(
        chain, step_names(chain), assign_kwargs(chain, converter_kwargs or {})
    ):
        if kwargs and conv.wrapped is not None:
            # Converters that wrap others pass the kwargs on to them
            kwargs = {"converter_kwargs": kwargs}
        node_outputs = workflow.add(
            attrs.evolve(conv.task, **{conv.in_file: out_file}, **kwargs), name=name
        )
        out_file = getattr(node_outputs, conv.out_file)
    return out_file


# Pydra creates the task class dynamically, so set the module so that it can be
# identified (see Converter.is_chain) and pickled by reference
ConverterChain.__module__ = __name__


@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def MappedConverter(
    in_file: FileSet,
    converter: Converter,
    item_format: type,
    collection_format: type,
    converter_kwargs: ty.Optional[dict[str, ty.Any]] = None,
) -> FileSet:
    """Converts each item of a collection (e.g. `SetOf[X]` -> `DirectoryOf[Y]`) with a
    converter between the item formats

    Parameters
    ----------
    in_file : FileSet
        the collection to convert (e.g. `SetOf[X]`)
    converter : Converter
        the converter to apply to each item (e.g. `X` -> `Y`)
    item_format : type
        the format each item is converted to (e.g. `Y`)
    collection_format : type
        the format of the converted collection (e.g. `DirectoryOf[Y]`), which creates
        it from the converted items with its `from_items` method
    converter_kwargs : dict[str, Any], optional
        keyword arguments to pass to the item converter, see `Converter.run`

    Returns
    -------
    out_file : FileSet
        the collection of converted items
    """
    items = []
    for item in in_file.contents:
        out_item = converter.run(item, **(converter_kwargs or {}))
        if not isinstance(out_item, item_format):
            out_item = item_format(out_item)
        items.append(out_item)
    return collection_format.from_items(items)  # type: ignore[attr-defined,no-any-return]


MappedConverter.__module__ = __name__
