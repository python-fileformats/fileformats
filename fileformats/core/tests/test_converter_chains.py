import tempfile
import typing as ty
from pathlib import Path

import pytest
from pydra.compose import python

from fileformats.core import (
    ConvertibleTo,
    converter,
    get_converter,
    get_converters,
    union_members,
)
from fileformats.core.converter_chain import ConverterChain
from fileformats.core.exceptions import FormatConversionError
from fileformats.generic import DirectoryOf, SetOf
from fileformats.testing import (
    AmbiguousDst,
    AmbiguousMid1,
    AmbiguousMid2,
    AmbiguousSrc,
    ChainDst,
    ChainMid,
    ChainSrc,
    CycleA,
    CycleB,
    CycleC,
)
from fileformats.text import Plain


def _append_step(in_file: Plain, step: str, ext: str) -> Path:
    out_file = Path(tempfile.mkdtemp()) / (in_file.stem + ext)
    out_file.write_text(in_file.read_text() + f"|{step}")
    return out_file


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def src2mid(in_file: ChainSrc, tag: str = "mid") -> ChainMid:
    return ChainMid(_append_step(in_file, tag, ".chmid"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def mid2dst(in_file: ChainMid, tag: str = "dst", upper: bool = False) -> ChainDst:
    out_file = ChainDst(_append_step(in_file, tag, ".chdst"))
    if upper:
        out_file.write_text(out_file.read_text().upper())
    return out_file


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def a2b(in_file: CycleA) -> CycleB:
    return CycleB(_append_step(in_file, "b", ".cycb"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def b2a(in_file: CycleB) -> CycleA:
    return CycleA(_append_step(in_file, "a", ".cyca"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def b2c(in_file: CycleB) -> CycleC:
    return CycleC(_append_step(in_file, "c", ".cycc"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def amb_src2mid1(in_file: AmbiguousSrc) -> AmbiguousMid1:
    return AmbiguousMid1(_append_step(in_file, "mid1", ".ambmid1"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def amb_src2mid2(in_file: AmbiguousSrc) -> AmbiguousMid2:
    return AmbiguousMid2(_append_step(in_file, "mid2", ".ambmid2"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def amb_mid12dst(in_file: AmbiguousMid1) -> AmbiguousDst:
    return AmbiguousDst(_append_step(in_file, "dst", ".ambdst"))


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def amb_mid22dst(in_file: AmbiguousMid2) -> AmbiguousDst:
    return AmbiguousDst(_append_step(in_file, "dst", ".ambdst"))


def test_direct_converter_not_chained():
    conv = ChainMid.get_converter(ChainSrc)
    assert isinstance(conv.task, src2mid)


def test_chained_converter(tmp_path: Path):
    src_path = tmp_path / "file.chsrc"
    src_path.write_text("src")

    dst = ChainDst.convert(ChainSrc(src_path))

    assert isinstance(dst, ChainDst)
    assert dst.read_text() == "src|mid|dst"


def test_chained_converter_with_cycle(tmp_path: Path):
    src_path = tmp_path / "file.cyca"
    src_path.write_text("a")

    c = CycleC.convert(CycleA(src_path))

    assert c.read_text() == "a|b|c"


def test_chained_converter_not_found_with_cycle():
    with pytest.raises(FormatConversionError, match="Could not find converter"):
        CycleC.get_converter(ChainSrc)


def test_chained_converter_cached():
    conv = ChainDst.get_converter(ChainSrc)

    assert isinstance(conv.task, ConverterChain)
    assert [type(c.task) for c in conv.task.chain] == [src2mid, mid2dst]
    assert ChainDst.get_converter(ChainSrc) is conv


def test_chained_converter_disallowed():
    # Ensure chain is cached so that it is checked that cached chains aren't returned
    ChainDst.get_converter(ChainSrc)
    with pytest.raises(FormatConversionError, match="Could not find converter"):
        ChainDst.get_converter(ChainSrc, allow_chains=False)
    assert ChainMid.get_converter(ChainSrc, allow_chains=False) is not None


def test_chained_converter_ambiguous_picks_alphabetical(tmp_path: Path):
    src_path = tmp_path / "file.ambsrc"
    src_path.write_text("src")

    conv = AmbiguousDst.get_converter(AmbiguousSrc)
    dst = AmbiguousDst.convert(AmbiguousSrc(src_path))

    assert [type(c.task) for c in conv.task.chain] == [amb_src2mid1, amb_mid12dst]
    assert dst.read_text() == "src|mid1|dst"


def test_chained_converter_kwargs_applied_to_all_matching(tmp_path: Path):
    src_path = tmp_path / "file.chsrc"
    src_path.write_text("src")

    dst = ChainDst.convert(ChainSrc(src_path), tag="x", upper=True)

    assert dst.read_text() == "SRC|X|X"


def test_chained_converter_kwargs_for_named_step(tmp_path: Path):
    src_path = tmp_path / "file.chsrc"
    src_path.write_text("src")

    dst = ChainDst.convert(ChainSrc(src_path), **{"src2mid.tag": "x"})

    assert dst.read_text() == "src|x|dst"


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"unknown": 1}, "doesn't match an input"),
        ({"mid2dst.unknown": 1}, "doesn't match an input"),
        ({"unknown_step.tag": "x"}, "No converter step named 'unknown_step'"),
    ],
)
def test_chained_converter_kwargs_fail(tmp_path: Path, kwargs, match):
    src_path = tmp_path / "file.chsrc"
    src_path.write_text("src")

    with pytest.raises(FormatConversionError, match=match):
        ChainDst.convert(ChainSrc(src_path), **kwargs)


def test_union_members():
    assert union_members(ChainSrc) == (ChainSrc,)
    assert union_members(ty.Optional[ChainSrc]) == (ChainSrc,)
    assert union_members(ChainSrc | ChainMid | None) == (ChainSrc, ChainMid)
    assert union_members(ty.Union[ChainSrc, ty.Union[ChainMid, ChainSrc]]) == (
        ChainSrc,
        ChainMid,
    )
    assert union_members(None) == ()
    assert set(union_members(ConvertibleTo[ChainDst])) >= {ChainSrc, ChainDst}


def test_get_converter_single_target():
    assert get_converter(ChainMid, ChainSrc) is ChainMid.get_converter(ChainSrc)
    assert get_converter(ChainSrc, ChainSrc) is None


def test_get_converter_union_target():
    # Picks the first member of the target union that can be converted into
    conv = get_converter(CycleC | ChainMid | ChainDst, ChainSrc)
    assert conv is ChainMid.get_converter(ChainSrc)
    # Optional targets and sources
    conv = get_converter(ty.Optional[ChainMid], ty.Optional[ChainSrc])
    assert conv is ChainMid.get_converter(ChainSrc)


def test_get_converter_union_target_no_conversion_preferred():
    # The source is a member of the union, so no conversion is required even though
    # an earlier member can be converted into
    assert get_converter(ChainMid | ChainSrc, ChainSrc) is None


def test_get_converter_union_target_chains():
    assert get_converter(CycleC | ChainDst, ChainSrc).is_chain
    with pytest.raises(FormatConversionError):
        get_converter(CycleC | ChainDst, ChainSrc, allow_chains=False)


def test_get_converter_union_target_not_found():
    with pytest.raises(FormatConversionError, match="any of"):
        get_converter(CycleC | AmbiguousDst, ChainSrc)


def test_get_converter_union_source_error():
    with pytest.raises(TypeError, match="get_converters"):
        get_converter(ChainDst, ChainSrc | ChainMid)


def test_get_converters():
    convs = get_converters(ChainDst | ChainMid, ChainSrc | ChainMid | None)
    assert list(convs) == [ChainSrc, ChainMid]
    # The first member of the target union is converted into, even if via a chain
    assert convs[ChainSrc] is ChainDst.get_converter(ChainSrc)
    assert convs[ChainSrc].is_chain
    assert convs[ChainMid] is None


def test_get_converters_not_found():
    with pytest.raises(FormatConversionError):
        get_converters(ChainMid, ChainSrc | CycleA)


def _src_set(tmp_path: Path, names: ty.Sequence[str] = ("a", "b")) -> "SetOf[ChainSrc]":
    fspaths = []
    for name in names:
        fspath = tmp_path / f"{name}.chsrc"
        fspath.write_text(name)
        fspaths.append(fspath)
    return SetOf[ChainSrc](fspaths)


def test_mapped_converter(tmp_path: Path):
    mids = SetOf[ChainMid].convert(_src_set(tmp_path))

    assert isinstance(mids, SetOf[ChainMid])
    assert sorted(m.read_text() for m in mids.contents) == ["a|mid", "b|mid"]


def test_mapped_converter_kwargs(tmp_path: Path):
    mids = SetOf[ChainMid].convert(_src_set(tmp_path), tag="x")

    assert sorted(m.read_text() for m in mids.contents) == ["a|x", "b|x"]


def test_mapped_converter_kwargs_fail(tmp_path: Path):
    with pytest.raises(FormatConversionError, match="doesn't match an input"):
        SetOf[ChainMid].convert(_src_set(tmp_path), unknown=1)


def test_mapped_chained_converter(tmp_path: Path):
    """Items are converted via intermediate formats, and kwargs passed to the steps"""
    conv = SetOf[ChainDst].get_converter(SetOf[ChainSrc])
    assert conv.is_mapped
    assert conv.task.converter.is_chain

    dsts = SetOf[ChainDst].convert(_src_set(tmp_path), **{"src2mid.tag": "x"})

    assert sorted(d.read_text() for d in dsts.contents) == ["a|x|dst", "b|x|dst"]


def test_mapped_chained_converter_disallowed():
    with pytest.raises(FormatConversionError, match="Could not find converter"):
        SetOf[ChainDst].get_converter(SetOf[ChainSrc], allow_chains=False)
    assert SetOf[ChainMid].get_converter(SetOf[ChainSrc], allow_chains=False)


def test_mapped_converter_not_found():
    with pytest.raises(FormatConversionError, match="Could not find converter"):
        SetOf[CycleC].get_converter(SetOf[ChainSrc])


def test_mapped_converter_not_needed_for_subtype():
    assert SetOf[Plain].get_converter(SetOf[ChainSrc]) is None


def _src_dir(
    tmp_path: Path, names: ty.Sequence[str] = ("a", "b")
) -> "DirectoryOf[ChainSrc]":
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    for name in names:
        (src_dir / f"{name}.chsrc").write_text(name)
    return DirectoryOf[ChainSrc](src_dir)


def test_mapped_converter_dir_to_dir(tmp_path: Path):
    src_dir = _src_dir(tmp_path)
    mids = DirectoryOf[ChainMid].convert(src_dir, tag="x")

    assert isinstance(mids, DirectoryOf[ChainMid])
    assert mids.fspath != src_dir.fspath
    assert sorted(p.name for p in mids.fspath.iterdir()) == ["a.chmid", "b.chmid"]
    assert sorted(m.read_text() for m in mids.contents) == ["a|x", "b|x"]


def test_mapped_converter_set_to_dir(tmp_path: Path):
    dsts = DirectoryOf[ChainDst].convert(_src_set(tmp_path))

    assert isinstance(dsts, DirectoryOf[ChainDst])
    assert sorted(d.read_text() for d in dsts.contents) == ["a|mid|dst", "b|mid|dst"]


def test_mapped_converter_dir_to_set(tmp_path: Path):
    mids = SetOf[ChainMid].convert(_src_dir(tmp_path))

    assert isinstance(mids, SetOf[ChainMid])
    assert sorted(m.read_text() for m in mids.contents) == ["a|mid", "b|mid"]


def test_mapped_converter_not_used_for_same_item_format(tmp_path: Path):
    """The generic SetOf[T] <-> DirectoryOf[T] converters are used when the items don't
    need converting"""
    conv = DirectoryOf[ChainSrc].get_converter(SetOf[ChainSrc])
    assert not conv.is_mapped


def test_mapped_converter_only_converts_classified_items(tmp_path: Path):
    """Only the items matching the classifier of the source collection are converted,
    other files in the directory are ignored"""
    src_dir = _src_dir(tmp_path)
    (src_dir.fspath / "notes.txt").write_text("not a chsrc file")
    (src_dir.fspath / "c.chmid").write_text("already converted")

    mids = DirectoryOf[ChainMid].convert(src_dir)

    assert sorted(p.name for p in mids.fspath.iterdir()) == ["a.chmid", "b.chmid"]
    assert sorted(m.read_text() for m in mids.contents) == ["a|mid", "b|mid"]


class LineBundle(Plain):
    """A text file with one item per line, which is split into a set of files"""

    ext = ".lines"


@converter
@python.define(outputs=["out_file"])  # type: ignore[untyped-decorator]
def split_lines(in_file: LineBundle, prefix: str = "") -> SetOf[ChainSrc]:
    out_dir = Path(tempfile.mkdtemp())
    fspaths = []
    for line in in_file.read_text().splitlines():
        fspath = out_dir / f"{line}.chsrc"
        fspath.write_text(prefix + line)
        fspaths.append(fspath)
    return SetOf[ChainSrc](fspaths)


def test_chain_through_mapped_converter(tmp_path: Path):
    """A chain can include a step that converts each item of a set, e.g.
    LineBundle -> SetOf[ChainSrc] -> SetOf[ChainMid]"""
    bundle_path = tmp_path / "bundle.lines"
    bundle_path.write_text("a\nb\n")

    conv = SetOf[ChainMid].get_converter(LineBundle)
    assert conv.is_chain
    assert [type(c.task).__name__ for c in conv.task.chain] == [
        "split_lines",
        "MappedConverter",
    ]

    mids = SetOf[ChainMid].convert(LineBundle(bundle_path))

    assert isinstance(mids, SetOf[ChainMid])
    assert sorted(m.read_text() for m in mids.contents) == ["a|mid", "b|mid"]


def test_chain_through_mapped_converter_kwargs(tmp_path: Path):
    """Kwargs are passed on to the converter mapped over the items"""
    bundle_path = tmp_path / "bundle.lines"
    bundle_path.write_text("a\nb\n")

    mids = SetOf[ChainMid].convert(LineBundle(bundle_path), prefix="p", tag="x")

    assert sorted(m.read_text() for m in mids.contents) == ["pa|x", "pb|x"]


def test_chain_through_mapped_converter_kwargs_fail(tmp_path: Path):
    bundle_path = tmp_path / "bundle.lines"
    bundle_path.write_text("a\n")

    with pytest.raises(FormatConversionError, match="doesn't match an input"):
        SetOf[ChainMid].convert(LineBundle(bundle_path), unknown=1)
