import inspect
import itertools
import typing as ty
from pathlib import Path

from fileformats.core import DataType, FileSet
from fileformats.core.collection import TypedCollection
from fileformats.core.converter_helpers import Converter, SubtypeVar
from fileformats.core.exceptions import FormatConversionError
from fileformats.core.mixin import WithClassifiers


class TypedSet(TypedCollection):
    """List of specific file types (similar to the contents of a directory but not
    enclosed in one)"""

    MAX_REPR_PATHS = 3

    @property
    def content_fspaths(self) -> ty.Iterable[Path]:
        return self.fspaths

    def __repr__(self) -> str:
        paths_repr = (
            "'"
            + "', '".join(str(p) for p in sorted(self.fspaths)[: self.MAX_REPR_PATHS])
            + "'"
        )
        if len(self.fspaths) > self.MAX_REPR_PATHS:
            paths_repr += ", ..."
        return f"{self.type_name}({paths_repr})"

    def required_paths(self) -> ty.FrozenSet[Path]:
        # Use the unsorted (and uncached) contents, as sub-classes may sort them in ways
        # that are expensive to compute (e.g. DicomSeries reads the header of every file
        # to sort by SOPInstanceUID), and the order doesn't matter here
        contents = TypedCollection.contents.func(self)
        return frozenset(itertools.chain(*(c.required_paths() for c in contents)))


class SetOf(WithClassifiers, TypedSet):  # type: ignore[misc]
    # WithClassifiers-required class attrs
    classifiers_attr_name = "content_types"
    allowed_classifiers = (FileSet,)
    allow_optional_classifiers = True
    generically_classifiable = True

    @classmethod
    def _get_mapped_converter(
        cls, source_format: ty.Type[DataType], allow_chains: bool = True
    ) -> ty.Optional[Converter]:
        """Converts from a set of another format, `SetOf[X]` -> `SetOf[Y]`, by
        converting each item in the set with the `X` -> `Y` converter, when both sets
        have a single (non-optional) content type"""
        if not (
            inspect.isclass(source_format)
            and issubclass(source_format, SetOf)
            and source_format.is_classified
            and cls.is_classified
        ):
            return None
        item_format = cls._single_content_type()
        source_item_format = source_format._single_content_type()
        if item_format is None or source_item_format is None:
            return None
        try:
            item_converter = item_format.get_converter(
                source_item_format, allow_chains=allow_chains
            )
        except FormatConversionError:
            return None
        if item_converter is None:
            return None
        from fileformats.core.converter_chain import MappedConverter

        return Converter(
            MappedConverter(
                converter=item_converter,
                item_format=item_format,
                collection_format=cls,
            )
        )

    @classmethod
    def _single_content_type(cls) -> ty.Optional[ty.Type[FileSet]]:
        """The content type of the set if it has a single, non-optional, concrete one
        (i.e. not a wildcard)"""
        if len(cls.content_types) != 1:
            return None
        content_type = cls.content_types[0]
        if (
            not inspect.isclass(content_type)
            or not issubclass(content_type, FileSet)
            or issubclass(content_type, SubtypeVar)
        ):
            return None
        return content_type
