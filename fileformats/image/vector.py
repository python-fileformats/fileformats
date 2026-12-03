from fileformats.application import InformalSchema, Xml
from fileformats.generic import UnicodeFile

from .base import Image


class VectorImage(Image, UnicodeFile):
    pass


class Svg(InformalSchema):
    pass


class Svg__Xml(VectorImage, Xml):
    """SVG is used by Web browsers, often in conjunction with HTML; by mobile phones and
    digital cameras, as a format for interchange of graphical assets in desk top publishing,
    for industrial process visualization, display signage, and many other applications
    which require scalable static or interactive graphical capability.

    TODO: Note that the extension ".svgz" is used as an alias for ".svg.gz" [rfc1952]
    i.e. octet streams of type image/svg+xml subsequently compressed with gzip.
    """

    ext = ".svg"
    iana_mime = "image/svg+xml"
    schema = Svg  # Set Xml schema attribute
    classifiers_attr_name = None  # disable classifiers inherited from Xml
