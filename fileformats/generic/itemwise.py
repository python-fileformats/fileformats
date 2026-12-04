import inspect
import typing as ty
from pathlib import Path

from fileformats.core import DataType, FileSet
from fileformats.core.converter_helpers import Converter, SubtypeVar
from fileformats.core.exceptions import FormatConversionError
from fileformats.core.typing import Self


class ItemwiseConvertible:
    """Mixin for generic collections classified by the format of their items (i.e.
    `SetOf` and `DirectoryOf`), which can be converted from other such collections by
    converting each of their items, e.g. `SetOf[X]` -> `DirectoryOf[Y]` with the
    `X` -> `Y` converter. Only collections with a single (non-optional) content type
    are converted this way."""

    content_types: ty.Tuple[ty.Type[FileSet], ...]
    is_classified: bool

    @classmethod
    def _get_mapped_converter(
        cls, source_format: ty.Type[DataType], allow_chains: bool = True
    ) -> ty.Optional[Converter]:
        if not (
            inspect.isclass(source_format)
            and issubclass(source_format, ItemwiseConvertible)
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
        """The content type of the collection if it has a single, non-optional,
        concrete one (i.e. not a wildcard)"""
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

    @classmethod
    def from_items(
        cls, items: ty.Sequence[FileSet], out_dir: ty.Optional[Path] = None
    ) -> Self:
        """Creates a collection from its items, e.g. the converted items of another
        collection

        Parameters
        ----------
        items : Sequence[FileSet]
            the items of the collection
        out_dir : Path, optional
            the directory to put the items in, for collections that are stored in a
            directory (a temporary directory by default)

        Returns
        -------
        Self
            the collection
        """
        raise NotImplementedError
