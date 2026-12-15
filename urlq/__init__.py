"""urlq — inspect URLs and do query-string surgery from the command line."""

from .core import (
    ParsedURL,
    URLError,
    check_url,
    clean_url,
    decode_text,
    encode_text,
    get_param,
    is_tracking_key,
    normalize_url,
    parse_url,
    remove_params,
    set_params,
)

__version__ = "1.0.0"
__all__ = [
    "ParsedURL",
    "URLError",
    "check_url",
    "clean_url",
    "decode_text",
    "encode_text",
    "get_param",
    "is_tracking_key",
    "normalize_url",
    "parse_url",
    "remove_params",
    "set_params",
]
