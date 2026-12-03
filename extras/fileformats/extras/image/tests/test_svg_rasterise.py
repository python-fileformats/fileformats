import pytest

from fileformats.image import Bitmap, Gif, Jpeg, Png, Svg__Xml, Tiff

pytest.importorskip("resvg_py")

# A 100x50 SVG with a red square on the left half and nothing (transparent) on the
# right half
SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">
  <rect x="0" y="0" width="50" height="50" fill="#ff0000"/>
</svg>
"""


@pytest.fixture
def svg(tmp_path):
    fspath = tmp_path / "drawing.svg"
    fspath.write_text(SVG)
    return Svg__Xml(fspath)


def test_svg_to_png(svg, tmp_path):
    png = Png.convert(svg)
    assert isinstance(png, Png)
    assert png.fspath.name == "drawing.png"
    data = png.load()
    assert data.shape == (50, 100, 4)
    assert tuple(data[25, 10]) == (255, 0, 0, 255)  # red, opaque
    assert data[25, 90][3] == 0  # transparent background


def test_svg_to_png_width(svg):
    data = Png.convert(svg, width=200).load()
    # Height scaled to keep the aspect ratio
    assert data.shape[:2] == (100, 200)


def test_svg_to_png_zoom(svg):
    assert Png.convert(svg, zoom=0.5).load().shape[:2] == (25, 50)


def test_svg_to_png_background(svg):
    data = Png.convert(svg, background="#0000ff").load()
    assert tuple(data[25, 90]) == (0, 0, 255, 255)


@pytest.mark.parametrize("raster_format", [Jpeg, Bitmap])
def test_svg_to_opaque_format(svg, raster_format):
    """Formats that can't store transparency get a white background by default"""
    image = raster_format.convert(svg)
    assert isinstance(image, raster_format)
    data = image.load()
    assert data.shape == (50, 100, 3)
    # Allow for JPEG compression artefacts
    assert all(v > 240 for v in data[25, 90])
    red = data[25, 10]
    assert red[0] > 240 and red[1] < 15 and red[2] < 15


@pytest.mark.parametrize("raster_format", [Gif, Tiff])
def test_svg_to_other_formats(svg, raster_format):
    image = raster_format.convert(svg)
    assert isinstance(image, raster_format)
    assert image.load().shape[:2] == (50, 100)
