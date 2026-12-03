import tempfile
import typing as ty
from pathlib import Path

from pydra.compose import python

from fileformats.core import converter
from fileformats.extras.core import check_optional_dependency
from fileformats.image.raster import Bitmap, Gif, Jpeg, Png, RasterImage, Tiff
from fileformats.image.vector import Svg__Xml

try:
    import resvg_py
except ImportError:
    resvg_py = None  # type: ignore

# Raster formats that can't store transparency, so SVGs are drawn onto an opaque
# background when converted to them
OPAQUE_RASTER_FORMATS = (Jpeg, Bitmap)
DEFAULT_OPAQUE_BACKGROUND = "white"


@converter(target_format=Bitmap, output_format=Bitmap)  # type: ignore[untyped-decorator]
@converter(target_format=Gif, output_format=Gif)  # type: ignore[untyped-decorator]
@converter(target_format=Jpeg, output_format=Jpeg)  # type: ignore[untyped-decorator]
@converter(target_format=Png, output_format=Png)  # type: ignore[untyped-decorator]
@converter(target_format=Tiff, output_format=Tiff)  # type: ignore[untyped-decorator]
@python.define(outputs={"out_file": RasterImage})  # type: ignore[untyped-decorator]
def convert_image(
    in_file: RasterImage,
    output_format: ty.Type[RasterImage],
    out_dir: ty.Optional[Path] = None,
) -> RasterImage:
    data_array = in_file.load()
    if out_dir is None:
        out_dir = Path(tempfile.mkdtemp())
    output_path = out_dir / (
        in_file.fspath.stem + (output_format.ext if output_format.ext else "")
    )
    return output_format.new(output_path, data_array)


@converter(source_format=Svg__Xml, target_format=Bitmap, output_format=Bitmap)  # type: ignore[untyped-decorator]
@converter(source_format=Svg__Xml, target_format=Gif, output_format=Gif)  # type: ignore[untyped-decorator]
@converter(source_format=Svg__Xml, target_format=Jpeg, output_format=Jpeg)  # type: ignore[untyped-decorator]
@converter(source_format=Svg__Xml, target_format=Png, output_format=Png)  # type: ignore[untyped-decorator]
@converter(source_format=Svg__Xml, target_format=Tiff, output_format=Tiff)  # type: ignore[untyped-decorator]
@python.define(outputs={"out_file": RasterImage})  # type: ignore[untyped-decorator]
def rasterise_svg(
    in_file: Svg__Xml,
    output_format: ty.Type[RasterImage],
    out_dir: ty.Optional[Path] = None,
    width: ty.Optional[int] = None,
    height: ty.Optional[int] = None,
    zoom: ty.Optional[float] = None,
    dpi: float = 0.0,
    background: ty.Optional[str] = None,
) -> RasterImage:
    """Rasterises an SVG image with resvg (via the 'resvg-py' package, which needs no
    system libraries)

    Parameters
    ----------
    in_file : Svg__Xml
        the SVG image to rasterise
    output_format : type[RasterImage]
        the raster format to write
    out_dir : Path, optional
        the directory to write the output to, a temporary directory by default
    width : int, optional
        the width of the output in pixels. If only one of `width` and `height` is
        given, the other is scaled to keep the aspect ratio of the SVG
    height : int, optional
        the height of the output in pixels
    zoom : float, optional
        a scale factor applied to the size of the SVG, an alternative to `width` and
        `height`
    dpi : float
        the resolution used to convert physical units in the SVG (e.g. "mm") to
        pixels, 0 to use resvg's default (96)
    background : str, optional
        a CSS colour to fill the background with, e.g. "white" or "#000000". By
        default the background is transparent, except for formats that can't store
        transparency (JPEG and BMP), where it is white

    Returns
    -------
    RasterImage
        the rasterised image
    """
    check_optional_dependency(resvg_py)
    if background is None and issubclass(output_format, OPAQUE_RASTER_FORMATS):
        background = DEFAULT_OPAQUE_BACKGROUND
    png_bytes = resvg_py.svg_to_bytes(
        svg_path=str(in_file.fspath),
        width=width,
        height=height,
        zoom=zoom,
        dpi=dpi,
        background=background,
        # Resolve relative 'xlink:href' references against the SVG's own directory
        resources_dir=str(in_file.fspath.parent),
    )
    if out_dir is None:
        out_dir = Path(tempfile.mkdtemp())
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = in_file.fspath.stem
    if issubclass(output_format, Png):
        png_path = out_dir / (stem + Png.ext)
        png_path.write_bytes(png_bytes)
        return Png(png_path)
    # Other formats are converted from the rendered PNG
    tmp_png = Path(tempfile.mkdtemp()) / (stem + Png.ext)
    tmp_png.write_bytes(png_bytes)
    data_array = Png(tmp_png).load()
    if issubclass(output_format, OPAQUE_RASTER_FORMATS) and data_array.shape[-1] == 4:
        # The background is already opaque, so the alpha channel can be dropped
        data_array = data_array[..., :3]
    output_path = out_dir / (stem + (output_format.ext if output_format.ext else ""))
    return output_format.new(output_path, data_array)
