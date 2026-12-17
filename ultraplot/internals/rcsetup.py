#!/usr/bin/env python3
"""
Utilities for global configuration.
"""

import functools
import re
import sys
from collections.abc import MutableMapping
from numbers import Integral, Real
from typing import Any, Callable

import matplotlib as mpl
import matplotlib.rcsetup as msetup
import numpy as np
from cycler import Cycler
from matplotlib import RcParams
from matplotlib import rcParamsDefault as _rc_matplotlib_native
from matplotlib.colors import Colormap
from matplotlib.font_manager import font_scalings

if hasattr(mpl, "_fontconfig_pattern"):
    from matplotlib._fontconfig_pattern import parse_fontconfig_pattern
else:
    from matplotlib.fontconfig_pattern import parse_fontconfig_pattern

from . import (
    ic,  # noqa: F401
    warnings,
)
from .versions import _version_mpl

# Regex for "probable" unregistered named colors. Try to retain warning message for
# colors that were most likely a failed literal string evaluation during startup.
REGEX_NAMED_COLOR = re.compile(r"\A[a-zA-Z0-9:_ -]*\Z")

# Configurable validation settings
# NOTE: These are set to True inside __init__.py
# NOTE: We really cannot delay creation of 'rc' until after registration because
# colormap creation depends on rc['cmap.lut'] and rc['cmap.listedthresh'].
# And anyway to revoke that dependence would require other uglier kludges.
VALIDATE_REGISTERED_CMAPS = False
VALIDATE_REGISTERED_COLORS = False

# Initial synced properties
# NOTE: Important that LINEWIDTH is less than matplotlib default of 0.8.
# In general want axes lines to look about as thick as text.
# NOTE: Important that default values are equivalent to the *validated* values
# used in the RcParams dictionaries. Otherwise _user_settings() detects changes.
# NOTE: We *could* just leave some settings empty and leave it up to Configurator
# to sync them when ultraplot is imported... but also sync them here so that we can
# simply compare any Configurator state to these dictionaries and use save() to
# save only the settings changed by the user.
BLACK = "black"
CYCLE = "colorblind"
CMAPCYC = "twilight"
CMAPDIV = "BuRd"
CMAPSEQ = "Fire"
CMAPCAT = "colorblind10"
DIVERGING = "div"
FRAMEALPHA = 0.8  # legend and colorbar
FONTNAME = "sans-serif"
FONTSIZE = 9.0
GRIDALPHA = 0.1
GRIDBELOW = "line"
GRIDPAD = 3.0
GRIDRATIO = 0.5  # differentiated from major by half size reduction
GRIDSTYLE = "-"
LABELPAD = 4.0  # default is 4.0, previously was 3.0
LARGESIZE = "med-large"
LINEWIDTH = 0.6
MARGIN = 0.05
MATHTEXT = False
SMALLSIZE = "medium"
TICKDIR = "out"
TICKLEN = 4.0
TICKLENRATIO = 0.5  # very noticeable length reduction
TICKMINOR = True
TICKPAD = 2.0
TICKWIDTHRATIO = 0.8  # very slight width reduction
TITLEPAD = 5.0  # default is 6.0, previously was 3.0
WHITE = "white"
ZLINES = 2  # default zorder for lines
ZPATCHES = 1

# Preset legend locations and aliases
LEGEND_LOCS = {
    "fill": "fill",
    "inset": "best",
    "i": "best",
    0: "best",
    1: "upper right",
    2: "upper left",
    3: "lower left",
    4: "lower right",
    5: "center left",
    6: "center right",
    7: "lower center",
    8: "upper center",
    9: "center",
    "l": "left",
    "r": "right",
    "b": "bottom",
    "t": "top",
    "c": "center",
    "ur": "upper right",
    "ul": "upper left",
    "ll": "lower left",
    "lr": "lower right",
    "cr": "center right",
    "cl": "center left",
    "uc": "upper center",
    "lc": "lower center",
    "ol": "outer left",
    "or": "outer right",
}
for _loc in tuple(LEGEND_LOCS.values()):
    if _loc not in LEGEND_LOCS:
        LEGEND_LOCS[_loc] = _loc  # identity assignments
TEXT_LOCS = {
    key: val
    for key, val in LEGEND_LOCS.items()
    if val
    in (
        "left",
        "center",
        "right",
        "upper left",
        "upper center",
        "upper right",
        "lower left",
        "lower center",
        "lower right",
        "outer left",
        "outer right",
    )
}
COLORBAR_LOCS = {
    key: val
    for key, val in LEGEND_LOCS.items()
    if val
    in (
        "fill",
        "best",
        "left",
        "right",
        "top",
        "bottom",
        "upper left",
        "upper right",
        "lower left",
        "lower right",
    )
}
PANEL_LOCS = {
    key: val
    for key, val in LEGEND_LOCS.items()
    if val in ("left", "right", "top", "bottom")
}
ALIGN_LOCS = {
    key: val
    for key, val in LEGEND_LOCS.items()
    if isinstance(key, str)
    and val
    in (
        "left",
        "right",
        "top",
        "bottom",
        "center",
    )
}

# Matplotlib setting categories
EM_KEYS = (  # em-width units
    "legend.borderpad",
    "legend.labelspacing",
    "legend.handlelength",
    "legend.handleheight",
    "legend.handletextpad",
    "legend.borderaxespad",
    "legend.columnspacing",
)
PT_KEYS = (
    "font.size",  # special case
    "xtick.major.size",
    "xtick.minor.size",
    "ytick.major.size",
    "ytick.minor.size",
    "xtick.major.pad",
    "xtick.minor.pad",
    "ytick.major.pad",
    "ytick.minor.pad",
    "xtick.major.width",
    "xtick.minor.width",
    "ytick.major.width",
    "ytick.minor.width",
    "axes.labelpad",
    "axes.titlepad",
    "axes.linewidth",
    "grid.linewidth",
    "patch.linewidth",
    "hatch.linewidth",
    "lines.linewidth",
    "contour.linewidth",
)
FONT_KEYS = set()  # dynamically add to this below


def _get_default_param(key):
    """
    Get the default parameter from one of three places. This is used for
    the :rc: role when compiling docs and when saving ultraplotrc files.
    """
    sentinel = object()
    for dict_ in (
        _rc_ultraplot_default,
        _rc_matplotlib_default,  # imposed defaults
        _rc_matplotlib_native,  # native defaults
    ):
        value = dict_.get(key, sentinel)
        if value is not sentinel:
            return value
    raise KeyError(f"Invalid key {key!r}.")


def _validate_abc(value):
    """
    Validate a-b-c setting.
    """
    try:
        if np.iterable(value):
            return all(map(_validate_bool, value))
        else:
            return _validate_bool(value)
    except ValueError:
        pass
    if isinstance(value, str):
        if "a" in value.lower():
            return value
    else:
        if all(isinstance(_, str) for _ in value):
            return tuple(value)
    raise ValueError(
        "A-b-c setting must be string containing 'a' or 'A' or sequence of strings."
    )


def _validate_belongs(*options):
    """
    Return a validator ensuring the item belongs in the list.
    """

    def _validate_belongs(value):  # noqa: E306
        for opt in options:
            if isinstance(value, str) and isinstance(opt, str):
                if value.lower() == opt.lower():  # noqa: E501
                    return opt
            elif value is True or value is False or value is None:
                if value is opt:
                    return opt
            elif value == opt:
                return opt
        raise ValueError(
            f"Invalid value {value!r}. Options are: "
            + ", ".join(map(repr, options))
            + "."
        )

    return _validate_belongs


_CFTIME_RESOLUTIONS = (
    "SECONDLY",
    "MINUTELY",
    "HOURLY",
    "DAILY",
    "MONTHLY",
    "YEARLY",
)


def _validate_cftime_resolution_format(units: dict) -> dict:
    if not isinstance(units, dict):
        raise ValueError("Cftime units expects a dict")

    for resolution, format_ in units.items():
        unit = _validate_cftime_resolution(resolution)

    # Delegate format parsing to cftime
    _rc_ultraplot_default["cftime.time_resolution_format"].update(units)
    return _rc_ultraplot_default["cftime.time_resolution_format"]


def _validate_cftime_resolution(unit: str) -> str:
    if not isinstance(unit, str):
        raise TypeError("Time unit cftime is expecting str")
    if unit in _CFTIME_RESOLUTIONS:
        return unit
    msg = f"Unit not understood. Got {unit} expected one of: {_CFTIME_RESOLUTIONS}"
    raise ValueError(msg)


def _validate_cmap(subtype, cycle=False):
    """
    Validate the colormap or cycle. Possibly skip name registration check
    and assign the colormap name rather than a colormap instance.
    """

    def _validate_cmap(value):

        name = value
        if isinstance(value, str):
            if VALIDATE_REGISTERED_CMAPS:
                from ..colors import _get_cmap_subtype

                _get_cmap_subtype(name, subtype)  # may trigger useful error message
            return name
        elif isinstance(value, Colormap):
            name = getattr(value, "name", None)
            if isinstance(name, str):
                from ..colors import _cmap_database  # avoid circular imports

                _cmap_database.register(value, name=name)
                return name
        elif cycle:
            from ..constructor import Cycle

            if isinstance(value, Cycler):
                return Cycle(value)
            elif np.iterable(value):
                return Cycle(value)
        raise ValueError(f"Invalid colormap or color cycle name {name!r}.")

    return _validate_cmap


def _validate_color(value, alternative=None):
    """
    Validate the color. Possibly skip name registration check.
    """
    if alternative and isinstance(value, str) and value.lower() == alternative:
        return value
    try:
        return msetup.validate_color(value)
    except ValueError:
        if (
            VALIDATE_REGISTERED_COLORS
            or not isinstance(value, str)
            or not REGEX_NAMED_COLOR.match(value)
        ):
            raise ValueError(f"{value!r} is not a valid color arg.") from None
        return value
    except Exception as error:
        raise error


def _validate_bool_or_iterable(value):
    if isinstance(value, bool):
        return _validate_bool(value)
    elif np.iterable(value):
        return value
    raise ValueError(f"{value!r} is not a valid bool or iterable of node labels.")


def _validate_bool_or_string(value):
    if isinstance(value, bool):
        return _validate_bool(value)
    if isinstance(value, str):
        return _validate_string(value)
    raise ValueError(f"{value!r} is not a valid bool or string.")


def _validate_fontprops(s):
    """
    Parse font property with support for ``'regular'`` placeholder.
    """
    b = s.startswith("regular")
    if b:
        s = s.replace("regular", "sans", 1)
    parse_fontconfig_pattern(s)
    if b:
        s = s.replace("sans", "regular", 1)
    return s


def _validate_fontsize(value):
    """
    Validate font size with new scalings and permitting other units.
    """
    if value is None and None in font_scalings:  # has it always been this way?
        return
    if isinstance(value, str):
        value = value.lower()
        if value in font_scalings:
            return value
    try:
        return _validate_pt(value)  # note None is also a valid font size!
    except ValueError:
        pass
    raise ValueError(
        f"Invalid font size {value!r}. Can be points or one of the "
        "preset scalings: " + ", ".join(map(repr, font_scalings)) + "."
    )


def _validate_labels(labels, lon=True):
    """
    Convert labels argument to length-4 boolean array.
    """
    if labels is None:
        return [None] * 4
    which = "lon" if lon else "lat"
    if isinstance(labels, str):
        labels = (labels,)
    array = np.atleast_1d(labels).tolist()
    if all(isinstance(_, str) for _ in array):
        bool_ = [False] * 4
        opts = ("left", "right", "bottom", "top")
        for string in array:
            if string in opts:
                string = string[0]
            elif set(string) - set("lrbt"):
                raise ValueError(
                    f"Invalid {which}label string {string!r}. Must be one of "
                    + ", ".join(map(repr, opts))
                    + " or a string of single-letter characters like 'lr'."
                )
            for char in string:
                bool_["lrbt".index(char)] = True
        array = bool_
    if len(array) == 1:
        array.append(False)  # default is to label bottom or left
    if len(array) == 2:
        if lon:
            array = [False, False, *array]
        else:
            array = [*array, False, False]
    if len(array) != 4 or any(isinstance(_, str) for _ in array):
        raise ValueError(f"Invalid {which}label spec: {labels}.")
    return array


def _validate_or_none(validator):
    """
    Allow none otherwise pass to the input validator.
    """

    @functools.wraps(validator)
    def _validate_or_none(value):
        if value is None:
            return
        if isinstance(value, str) and value.lower() == "none":
            return
        return validator(value)

    _validate_or_none.__name__ = validator.__name__ + "_or_none"
    return _validate_or_none


def _validate_float_or_iterable(value):
    try:
        return _validate_float(value)
    except Exception:
        if np.iterable(value) and not isinstance(value, (str, bytes)):
            return tuple(_validate_float(item) for item in value)
    raise ValueError(f"{value!r} is not a valid float or iterable of floats.")


def _validate_string_or_iterable(value):
    if isinstance(value, str):
        return _validate_string(value)
    if np.iterable(value) and not isinstance(value, (str, bytes)):
        values = tuple(value)
        if all(isinstance(item, str) for item in values):
            return values
    raise ValueError(f"{value!r} is not a valid string or iterable of strings.")


def _validate_rotation(value):
    """
    Valid rotation arguments.
    """
    if isinstance(value, str) and value.lower() in ("horizontal", "vertical"):
        return value
    return _validate_float(value)


def _validate_units(dest):
    """
    Validate the input using the units function.
    """

    def _validate_units(value):
        if isinstance(value, str):
            from ..utils import units  # avoid circular imports

            value = units(value, dest)  # validation happens here
        return _validate_float(value)

    return _validate_units


def _validate_float_or_auto(value):
    if value == "auto":
        return value
    try:
        return float(value)
    except (ValueError, TypeError):
        raise ValueError(f"Value must be a float or 'auto', got {value!r}")


def _validate_tuple_int_2(value):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return tuple(_validate_int(item) for item in value)
    raise ValueError(f"Value must be a tuple/list of 2 ints, got {value!r}")


def _validate_tuple_float_2(value):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return tuple(_validate_float(item) for item in value)
    raise ValueError(f"Value must be a tuple/list of 2 floats, got {value!r}")


def _validate_treemap_rect(value: Any) -> tuple[float, float, float, float]:
    """Validate treemap bounds from Python values or a comma-separated rc entry."""
    if isinstance(value, str):
        value = value.strip("()[]").split(",")
    array = np.asarray(value, dtype=float)
    if array.shape != (4,) or not np.all(np.isfinite(array)) or np.any(array[2:] <= 0):
        raise ValueError(
            "treemap.rect must be (x, y, width, height) with positive dimensions."
        )
    x, y, width, height = map(float, array)
    right, top = x + width, y + height
    if not (x < right < float("inf") and y < top < float("inf")):
        raise ValueError("treemap.rect endpoints must be finite and distinct.")
    return x, y, width, height


def _validate_treemap_format(value: Any) -> str | Callable[[float], str]:
    """Permit format strings in rc files and formatting callables in contexts."""
    if isinstance(value, str) or callable(value):
        return value
    raise ValueError("treemap.value_format must be a format string or callable.")


def _validate_nonnegative_float(value: Any) -> float:
    value = _validate_float(value)
    if not np.isfinite(value) or value < 0:
        raise ValueError("Value must be finite and nonnegative.")
    return value


def _validate_treemap_alpha(value: Any) -> float:
    value = _validate_nonnegative_float(value)
    if value > 1:
        raise ValueError("Opacity must be between zero and one.")
    return value


def _rst_table():
    """
    Return the setting names and descriptions in an RST-style table.
    """
    # Initial stuff
    colspace = 2  # spaces between each column
    descrips = tuple(descrip for (_, _, descrip) in _rc_ultraplot_table.values())
    keylen = len(max((*_rc_ultraplot_table, "Key"), key=len)) + 4  # literal backticks
    vallen = len(max((*descrips, "Description"), key=len))
    divider = "=" * keylen + " " * colspace + "=" * vallen + "\n"
    header = "Key" + " " * (keylen - 3 + colspace) + "Description\n"

    # Build table
    string = divider + header + divider
    for key, (_, _, descrip) in _rc_ultraplot_table.items():
        spaces = " " * (keylen - (len(key) + 4) + colspace)
        string += f"``{key}``{spaces}{descrip}\n"

    string = string + divider
    return ".. rst-class:: ultraplot-rctable\n\n" + string.strip()


def _to_string(value):
    """
    Translate setting to a string suitable for saving.
    """
    # NOTE: Never safe hex strings with leading '#'. In both matplotlibrc
    # and ultraplotrc this will be read as comment character.
    if value is None or isinstance(value, (str, bool, Integral)):
        value = str(value)
        if value[:1] == "#":  # i.e. a HEX string
            value = value[1:]
    elif isinstance(value, Real):
        value = str(round(value, 6))  # truncate decimals
    elif isinstance(value, Cycler):
        value = repr(value)  # special case!
    elif isinstance(value, (list, tuple, np.ndarray)):
        value = ", ".join(map(_to_string, value))  # sexy recursion
    elif isinstance(value, dict):
        # Convert dict to YAML-style inline format: {key1: val1, key2: val2}
        items = ", ".join(f"{k}: {_to_string(v)}" for k, v in value.items())
        value = "{" + items + "}"
    else:
        value = None
    return value


def _yaml_table(rcdict, comment=True, description=False):
    """
    Return the settings as a nicely tabulated YAML-style table.
    """
    prefix = "# " if comment else ""
    data = []
    for key, args in rcdict.items():
        # Optionally append description
        includes_descrip = isinstance(args, tuple) and len(args) == 3
        if not description:
            descrip = ""
            value = args[0] if includes_descrip else args
        elif includes_descrip:
            value, validator, descrip = args
            descrip = "# " + descrip  # skip the validator
        else:
            raise ValueError(f"Unexpected input {key}={args!r}.")

        # Translate object to string
        value = _to_string(value)
        if value is not None:
            data.append((key, value, descrip))
        else:
            warnings._warn_ultraplot(
                f"Failed to write rc setting {key} = {value!r}. Must be None, bool, "
                "string, int, float, a list or tuple thereof, or a property cycler."
            )

    # Generate string
    string = ""
    if not data:
        return string
    keylen = len(max(rcdict, key=len))
    vallen = len(max((tup[1] for tup in data), key=len))
    for key, value, descrip in data:
        space1 = " " * (keylen - len(key) + 1)
        space2 = " " * (vallen - len(value) + 2) if descrip else ""
        string += f"{prefix}{key}:{space1}{value}{space2}{descrip}\n"

    return string.strip()


class _RcParams(MutableMapping, dict):
    """
    A simple dictionary with locked inputs and validated assignments.
    """

    # NOTE: By omitting __delitem__ in MutableMapping we effectively
    # disable mutability. Also disables deleting items with pop().
    def __init__(self, source, validate):
        self._validate = validate
        for key, value in source.items():
            self.__setitem__(key, value)  # trigger validation

    def __repr__(self):
        return RcParams.__repr__(self)

    def __str__(self):
        return RcParams.__repr__(self)

    def __len__(self):
        return dict.__len__(self)

    def __iter__(self):
        # NOTE: ultraplot doesn't add deprecated args to dictionary so
        # we don't have to suppress warning messages here.
        yield from sorted(dict.__iter__(self))

    def __getitem__(self, key):
        key, _ = self._check_key(key)
        return dict.__getitem__(self, key)

    def __setitem__(self, key, value):
        key, value = self._check_key(key, value)
        if key not in self._validate:
            raise KeyError(f"Invalid rc key {key!r}.")
        try:
            value = self._validate[key](value)
        except (ValueError, TypeError) as error:
            raise ValueError(f"Key {key}: {error}") from None
        if key is not None:
            # NOTE: Matplotlib's math text parse cache does not key on this
            # ultraplot setting, so stale results must be dropped on change.
            if key == "mathtext.cm_symbols" and dict.get(self, key) != value:
                fonts = sys.modules.get("ultraplot.internals.fonts")
                if fonts is not None:
                    fonts._clear_math_parse_cache()
            dict.__setitem__(self, key, value)

    @staticmethod
    def _check_key(key, value=None):
        # NOTE: If we assigned from the Configurator then the deprecated key will
        # still propagate to the same 'children' as the new key.
        # NOTE: This also translates values for special cases of renamed keys.
        # Currently the special cases are 'basemap' and 'cartopy.autoextent'.
        if key in _rc_renamed:
            key_new, version = _rc_renamed[key]
            warnings._warn_ultraplot(
                f"The rc setting {key!r} was deprecated in version {version} and may be "  # noqa: E501
                f"removed in {warnings.next_release()}. Please use {key_new!r} instead."  # noqa: E501
            )
            if key == "basemap":  # special case
                value = ("cartopy", "basemap")[int(bool(value))]
            if key == "cartopy.autoextent":
                value = ("globe", "auto")[int(bool(value))]
            key = key_new
        if key in _rc_removed:
            info, version = _rc_removed[key]
            raise KeyError(
                f"The rc setting {key!r} was removed in version {version}."
                + (info and " " + info)
            )
        return key, value

    def copy(self):
        source = {key: dict.__getitem__(self, key) for key in self}
        return _RcParams(source, self._validate)


# Borrow validators from matplotlib and construct some new ones
# WARNING: Instead of validate_fontweight matplotlib used validate_string
# until version 3.1.2. So use that as backup here.
# WARNING: We create custom 'or none' validators since their
# availability seems less consistent across matplotlib versions.
_validate_pt = _validate_units("pt")


def _validate_nonnegative_pt(value):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(
            f"Line width must be a non-negative number or unit string, got {value!r}."
        )
    value = _validate_pt(value)
    if not np.isfinite(value) or value < 0:
        raise ValueError(f"Line width must be finite and non-negative, got {value!r}.")
    return value


_validate_legend_linewidth = _validate_or_none(_validate_nonnegative_pt)
_validate_em = _validate_units("em")
_validate_in = _validate_units("in")
_validate_bool = msetup.validate_bool
_validate_int = msetup.validate_int
_validate_float = msetup.validate_float
_validate_string = msetup.validate_string
_validate_fontname = msetup.validate_stringlist  # same as 'font.family'
_validate_fontweight = getattr(msetup, "validate_fontweight", _validate_string)

# Special style validators
# See: https://matplotlib.org/stable/api/_as_gen/matplotlib.patches.FancyBboxPatch.html
_validate_boxstyle = _validate_belongs(
    "square",
    "circle",
    "round",
    "round4",
    "sawtooth",
    "roundtooth",
)
_validate_joinstyle = _validate_belongs("miter", "round", "bevel")
if hasattr(msetup, "_validate_linestyle"):  # fancy validation including dashes
    _validate_linestyle = msetup._validate_linestyle
else:  # no dashes allowed then but no big deal
    _validate_linestyle = _validate_belongs(
        "-",
        ":",
        "--",
        "-.",
        "solid",
        "dashed",
        "dashdot",
        "dotted",
        "none",
        " ",
        "",
    )

# Patch existing matplotlib validators.
# NOTE: validate_fontsizelist is unused in recent matplotlib versions and
# validate_colorlist is only used with prop cycle eval (which we don't care about)
font_scalings["med"] = 1.0  # consistent shorthand
font_scalings["med-small"] = 0.9  # add scaling
font_scalings["med-large"] = 1.1  # add scaling
if not hasattr(RcParams, "validate"):  # not mission critical so skip
    warnings._warn_ultraplot("Failed to update matplotlib rcParams validators.")
else:

    def _validator_accepts(validator, value):
        try:
            validator(value)
            return True
        except Exception:
            return False

    _validate = RcParams.validate
    _validate["image.cmap"] = _validate_cmap("continuous")
    _validate["legend.loc"] = _validate_belongs(*LEGEND_LOCS)
    for _key, _validator in _validate.items():
        if _validator is getattr(msetup, "validate_fontsize", None):  # should exist
            FONT_KEYS.add(_key)
            _validate[_key] = _validate_fontsize
        if _validator is getattr(msetup, "validate_fontsize_None", None):
            FONT_KEYS.add(_key)
            _validate[_key] = _validate_or_none(_validate_fontsize)
        if _validator is getattr(msetup, "validate_font_properties", None):
            _validate[_key] = _validate_fontprops
        if _validator is getattr(msetup, "validate_color", None):  # should exist
            _validate[_key] = _validate_color
        if _validator is getattr(msetup, "validate_color_or_auto", None):
            _validate[_key] = functools.partial(_validate_color, alternative="auto")
        if _validator is getattr(msetup, "validate_color_or_inherit", None):
            _validate[_key] = functools.partial(_validate_color, alternative="inherit")
        # Matplotlib may wrap fontsize validators in callable objects instead of
        # exposing validate_fontsize directly. Detect these by behavior so custom
        # shorthands like "med-large" remain valid regardless of import order.
        if (
            _key.endswith("size")
            and _key not in FONT_KEYS
            and _validator_accepts(_validator, "large")
            and not _validator_accepts(_validator, "med-large")
        ):
            FONT_KEYS.add(_key)
            if _validator_accepts(_validator, None):
                _validate[_key] = _validate_or_none(_validate_fontsize)
            else:
                _validate[_key] = _validate_fontsize
    for _keys, _validator_replace in ((EM_KEYS, _validate_em), (PT_KEYS, _validate_pt)):
        for _key in _keys:
            _validator = _validate.get(_key, None)
            if _validator is None:
                continue
            if _validator is msetup.validate_float:
                _validate[_key] = _validator_replace
            if _validator is getattr(msetup, "validate_float_or_None"):
                _validate[_key] = _validate_or_none(_validator_replace)
    # The native key also accepts None and UltraPlot unit strings.
    if "legend.linewidth" in _validate:
        _validate["legend.linewidth"] = _validate_legend_linewidth


# ultraplot overrides of matplotlib default style
# WARNING: Critical to include every parameter here that can be changed by a
# "meta" setting so that _get_default_param returns the value imposed by *ultraplot*
# and so that "changed" settings detected by Configurator.save are correct.
_rc_matplotlib_default = {
    "axes.axisbelow": GRIDBELOW,
    "axes.formatter.use_mathtext": MATHTEXT,
    "axes.grid": True,  # enable lightweight transparent grid by default
    "axes.grid.which": "major",
    "axes.edgecolor": BLACK,
    "axes.labelcolor": BLACK,
    "axes.labelpad": LABELPAD,  # more compact
    "axes.labelsize": SMALLSIZE,
    "axes.labelweight": "normal",
    "axes.linewidth": LINEWIDTH,
    "axes.titlepad": TITLEPAD,  # more compact
    "axes.titlesize": LARGESIZE,
    "axes.titleweight": "normal",
    "axes.xmargin": MARGIN,
    "axes.ymargin": MARGIN,
    "errorbar.capsize": 3.0,
    "figure.autolayout": False,
    "figure.figsize": (4.0, 4.0),  # for interactife backends
    "figure.dpi": 100,
    "figure.facecolor": "#f4f4f4",  # similar to MATLAB interface
    "figure.titlesize": LARGESIZE,
    "figure.titleweight": "bold",  # differentiate from axes titles
    "font.serif": [
        "TeX Gyre Schola",  # Century lookalike
        "TeX Gyre Bonum",  # Bookman lookalike
        "TeX Gyre Termes",  # Times New Roman lookalike
        "TeX Gyre Pagella",  # Palatino lookalike
        "DejaVu Serif",
        "Bitstream Vera Serif",
        "Computer Modern Roman",
        "Bookman",
        "Century Schoolbook L",
        "Charter",
        "ITC Bookman",
        "New Century Schoolbook",
        "Nimbus Roman No9 L",
        "Noto Serif",
        "Palatino",
        "Source Serif Pro",
        "Times New Roman",
        "Times",
        "Utopia",
        "serif",
    ],
    "font.sans-serif": [
        "TeX Gyre Heros",  # Helvetica lookalike
        "DejaVu Sans",
        "Bitstream Vera Sans",
        "Computer Modern Sans Serif",
        "Arial",
        "Avenir",
        "Fira Math",
        "Fira Sans",
        "Frutiger",
        "Geneva",
        "Gill Sans",
        "Helvetica",
        "Lucid",
        "Lucida Grande",
        "Myriad Pro",
        "Noto Sans",
        "Roboto",
        "Source Sans Pro",
        "Tahoma",
        "Trebuchet MS",
        "Ubuntu",
        "Univers",
        "Verdana",
        "sans-serif",
    ],
    "font.cursive": [
        "TeX Gyre Chorus",  # Chancery lookalike
        "Apple Chancery",
        "Felipa",
        "Sand",
        "Script MT",
        "Textile",
        "Zapf Chancery",
        "cursive",
    ],
    "font.fantasy": [
        "TeX Gyre Adventor",  # Avant Garde lookalike
        "Avant Garde",
        "Charcoal",
        "Chicago",
        "Comic Sans MS",
        "Futura",
        "Humor Sans",
        "Impact",
        "Optima",
        "Western",
        "xkcd",
        "fantasy",
    ],
    "font.monospace": [
        "TeX Gyre Cursor",  # Courier lookalike
        "DejaVu Sans Mono",
        "Bitstream Vera Sans Mono",
        "Computer Modern Typewriter",
        "Andale Mono",
        "Courier New",
        "Courier",
        "Fixed",
        "Nimbus Mono L",
        "Terminal",
        "monospace",
    ],
    "font.family": FONTNAME,
    "font.size": FONTSIZE,
    "grid.alpha": GRIDALPHA,  # lightweight unobtrusive gridlines
    "grid.color": BLACK,  # lightweight unobtrusive gridlines
    "grid.linestyle": GRIDSTYLE,
    "grid.linewidth": LINEWIDTH,
    "hatch.color": BLACK,
    "hatch.linewidth": LINEWIDTH,
    "image.cmap": CMAPSEQ,
    "image.interpolation": "none",
    "lines.linestyle": "-",
    "lines.linewidth": 1.5,
    "lines.markersize": 6.0,
    "legend.borderaxespad": 0,  # i.e. flush against edge
    "legend.borderpad": 0.5,  # a bit more roomy
    "legend.columnspacing": 1.5,  # a bit more compact (see handletextpad)
    "legend.edgecolor": BLACK,
    "legend.facecolor": WHITE,
    "legend.fancybox": False,  # i.e. BboxStyle 'square' not 'round'
    "legend.fontsize": SMALLSIZE,
    "legend.framealpha": FRAMEALPHA,
    "legend.handleheight": 1.0,  # default is 0.7
    "legend.handlelength": 2.0,  # default is 2.0
    "legend.handletextpad": 0.5,  # a bit more compact (see columnspacing)
    "mathtext.default": "it",
    "mathtext.fontset": "custom",
    "mathtext.bf": "regular:bold",  # custom settings implemented above
    "mathtext.cal": "cursive",
    "mathtext.it": "regular:italic",
    "mathtext.rm": "regular",
    "mathtext.sf": "regular",
    "mathtext.tt": "monospace",
    "patch.linewidth": LINEWIDTH,
    "savefig.bbox": None,  # do not use 'tight'
    "savefig.directory": "",  # use the working directory
    "savefig.dpi": 1000,  # use academic journal recommendation
    "savefig.facecolor": WHITE,  # use white instead of 'auto'
    "savefig.format": "pdf",  # use vector graphics
    "savefig.transparent": False,
    "xtick.color": BLACK,
    "xtick.direction": TICKDIR,
    "xtick.labelsize": SMALLSIZE,
    "xtick.major.pad": TICKPAD,
    "xtick.major.size": TICKLEN,
    "xtick.major.width": LINEWIDTH,
    "xtick.minor.pad": TICKPAD,
    "xtick.minor.size": TICKLEN * TICKLENRATIO,
    "xtick.minor.width": LINEWIDTH * TICKWIDTHRATIO,
    "xtick.minor.visible": TICKMINOR,
    "ytick.color": BLACK,
    "ytick.direction": TICKDIR,
    "ytick.labelsize": SMALLSIZE,
    "ytick.major.pad": TICKPAD,
    "ytick.major.size": TICKLEN,
    "ytick.major.width": LINEWIDTH,
    "ytick.minor.pad": TICKPAD,
    "ytick.minor.size": TICKLEN * TICKLENRATIO,
    "ytick.minor.width": LINEWIDTH * TICKWIDTHRATIO,
    "ytick.minor.visible": TICKMINOR,
}
if "mathtext.fallback" in _rc_matplotlib_native:
    _rc_matplotlib_default["mathtext.fallback"] = "stixsans"

# ultraplot pseudo-setting defaults, validators, and descriptions
# NOTE: Cannot have different a-b-c and title paddings because they are both controlled
# by matplotlib's _title_offset_trans transform and want to keep them aligned anyway.
_addendum_rotation = " Must be 'vertical', 'horizontal', or a float indicating degrees."
_addendum_em = " Interpreted by `~ultraplot.utils.units`. Numeric units are em-widths."
_addendum_in = " Interpreted by `~ultraplot.utils.units`. Numeric units are inches."
_addendum_pt = " Interpreted by `~ultraplot.utils.units`. Numeric units are points."
_addendum_font = (
    " Must be a :ref:`relative font size <font_table>` or unit string "
    "interpreted by `~ultraplot.utils.units`. Numeric units are points."
)
_rc_ultraplot_table = {
    # Interactive navigation settings
    "navigation.preview": (
        True,
        _validate_bool,
        "Whether to simplify dense artists and ticks while interactively panning "
        "or rotating. Disable for exact rendering during navigation.",
    ),
    # Curved quiver settings
    "curved_quiver.arrowsize": (
        1.0,
        _validate_float,
        "Default size scaling for arrows in curved quiver plots.",
    ),
    "curved_quiver.arrowstyle": (
        "-|>",
        _validate_string,
        "Default arrow style for curved quiver plots.",
    ),
    "curved_quiver.scale": (
        1.0,
        _validate_float,
        "Default scale factor for curved quiver plots.",
    ),
    "curved_quiver.grains": (
        15,
        _validate_int,
        "Default number of grains (segments) for curved quiver arrows.",
    ),
    "curved_quiver.density": (
        10,
        _validate_int,
        "Default density of arrows for curved quiver plots.",
    ),
    "curved_quiver.arrows_at_end": (
        True,
        _validate_bool,
        "Whether to draw arrows at the end of curved quiver lines by default.",
    ),
    "external.shrink": (
        0.9,
        _validate_float,
        "Default shrink factor for external axes containers.",
    ),
    # Sankey settings
    "sankey.nodepad": (
        0.02,
        _validate_float,
        "Vertical padding between nodes in layered sankey diagrams.",
    ),
    "sankey.nodewidth": (
        0.03,
        _validate_float,
        "Node width for layered sankey diagrams (axes-relative units).",
    ),
    "sankey.margin": (
        0.05,
        _validate_float,
        "Margin around layered sankey diagrams (axes-relative units).",
    ),
    "sankey.flow.alpha": (
        0.75,
        _validate_float,
        "Flow transparency for layered sankey diagrams.",
    ),
    "sankey.flow.curvature": (
        0.5,
        _validate_float,
        "Flow curvature for layered sankey diagrams.",
    ),
    "sankey.node.facecolor": (
        "0.75",
        _validate_color,
        "Default node facecolor for layered sankey diagrams.",
    ),
    # Ribbon settings
    "ribbon.xmargin": (
        0.12,
        _validate_float,
        "Horizontal margin around ribbon diagrams (axes-relative units).",
    ),
    "ribbon.ymargin": (
        0.08,
        _validate_float,
        "Vertical margin around ribbon diagrams (axes-relative units).",
    ),
    "ribbon.rowheightratio": (
        2.2,
        _validate_float,
        "Height scale factor controlling ribbon row occupancy.",
    ),
    "ribbon.nodewidth": (
        0.018,
        _validate_float,
        "Node width for ribbon diagrams (axes-relative units).",
    ),
    "ribbon.flow.curvature": (
        0.45,
        _validate_float,
        "Flow curvature for ribbon diagrams.",
    ),
    "ribbon.flow.alpha": (
        0.58,
        _validate_float,
        "Flow transparency for ribbon diagrams.",
    ),
    "ribbon.topic_labels": (
        True,
        _validate_bool,
        "Whether to draw topic labels on the right side of ribbon diagrams.",
    ),
    "ribbon.topic_label_offset": (
        0.028,
        _validate_float,
        "Offset for right-side ribbon topic labels.",
    ),
    "ribbon.topic_label_size": (
        7.4,
        _validate_float,
        "Font size for ribbon topic labels.",
    ),
    "ribbon.topic_label_box": (
        True,
        _validate_bool,
        "Whether to draw backing boxes behind ribbon topic labels.",
    ),
    # Stylesheet
    "style": (
        None,
        _validate_or_none(_validate_string),
        "The default matplotlib `stylesheet "
        "<https://matplotlib.org/stable/gallery/style_sheets/style_sheets_reference.html>`__ "  # noqa: E501
        "name. If ``None``, a custom ultraplot style is used. "
        "If ``'default'``, the default matplotlib style is used.",
    ),
    # A-b-c labels
    "abc": (
        False,
        _validate_abc,
        "If ``False`` then a-b-c labels are disabled. If ``True`` the default label "
        "style `a` is used. If string this indicates the style and must contain the "
        "character `a` or ``A``, for example ``'a.'`` or ``'(A)'``.",
    ),
    "abc.border": (
        True,
        _validate_bool,
        "Whether to draw a white border around a-b-c labels "
        "when :rcraw:`abc.loc` is inside the axes.",
    ),
    "abc.borderwidth": (
        1.5,
        _validate_pt,
        "Width of the white border around a-b-c labels.",
    ),
    "text.borderstyle": (
        "bevel",
        _validate_joinstyle,
        "Join style for text border strokes. Must be one of "
        "``'miter'``, ``'round'``, or ``'bevel'``.",
    ),
    "text.align": (
        False,
        _validate_bool,
        "Whether text and annotations avoid overlapping each other and the data "
        "by default. Set to ``True`` to opt every label into the solver used by "
        "`~ultraplot.axes.Axes.auto_align_text`.",
    ),
    "text.align.pad": (
        2.0,
        _validate_pt,
        "Padding in points kept around auto-aligned text.",
    ),
    "text.align.maxiter": (
        60,
        _validate_int,
        "Maximum number of relaxation iterations used to auto-align text.",
    ),
    "text.align.arrows": (
        False,
        _validate_bool,
        "Whether auto-aligned text draws a connector back to the point it labels.",
    ),
    "text.curved.upright": (
        True,
        _validate_bool,
        "Whether curved text is flipped to remain upright by default.",
    ),
    "text.curved.ellipsis": (
        False,
        _validate_bool,
        "Whether to show ellipses when curved text exceeds path length.",
    ),
    "text.curved.avoid_overlap": (
        True,
        _validate_bool,
        "Whether curved text hides overlapping glyphs by default.",
    ),
    "text.curved.overlap_tol": (
        0.1,
        _validate_float,
        "Overlap threshold used when hiding curved-text glyphs.",
    ),
    "text.curved.curvature_pad": (
        2.0,
        _validate_float,
        "Extra curved-text glyph spacing per radian of local curvature.",
    ),
    "text.curved.min_advance": (
        1.0,
        _validate_float,
        "Minimum extra curved-text glyph spacing in pixels.",
    ),
    "abc.bbox": (
        False,
        _validate_bool,
        "Whether to draw semi-transparent bounding boxes around a-b-c labels "
        "when :rcraw:`abc.loc` is inside the axes.",
    ),
    "abc.bboxcolor": (WHITE, _validate_color, "a-b-c label bounding box color."),
    "abc.bboxstyle": ("square", _validate_boxstyle, "a-b-c label bounding box style."),
    "abc.bboxalpha": (0.5, _validate_float, "a-b-c label bounding box opacity."),
    "abc.bboxpad": (
        None,
        _validate_or_none(_validate_pt),
        "Padding for the a-b-c label bounding box. By default this is scaled "
        "to make the box flush against the subplot edge." + _addendum_pt,
    ),
    "abc.color": (BLACK, _validate_color, "a-b-c label color."),
    "abc.loc": (
        "left",  # left side above the axes
        _validate_belongs(*TEXT_LOCS),
        "a-b-c label position. "
        "For options see the :ref:`location table <title_table>`.",
    ),
    "abc.size": (
        LARGESIZE,
        _validate_fontsize,
        "a-b-c label font size." + _addendum_font,
    ),
    "abc.titlepad": (
        LABELPAD,
        _validate_pt,
        "Padding separating the title and a-b-c label when in the same location."
        + _addendum_pt,
    ),
    "abc.weight": ("bold", _validate_fontweight, "a-b-c label font weight."),
    # Autoformatting
    "autoformat": (
        True,
        _validate_bool,
        "Whether to automatically apply labels from `pandas.Series`, "
        "`pandas.DataFrame`, and `xarray.DataArray` objects passed to "
        "plotting functions. See also :rcraw:`unitformat`.",
    ),
    # Axes additions
    "axes.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity of the background axes patch.",
    ),
    "axes.inbounds": (
        True,
        _validate_bool,
        "Whether to exclude out-of-bounds data when determining the default *y* (*x*) "
        "axis limits and the *x* (*y*) axis limits have been locked.",
    ),
    "axes.margin": (
        MARGIN,
        _validate_float,
        "The fractional *x* and *y* axis margins when limits are unset.",
    ),
    "axes.sticky_edges": (
        True,
        _validate_bool,
        "Whether artists added by plotting commands like `plot`, `plotx`, "
        "`vlines`, `hlines`, `fill_between`, and `fill_betweenx` are given "
        '"sticky" edges, i.e. whether the default axis limits are the artist '
        "bounds with no padding. See also `Axes.use_sticky_edges`.",
    ),
    "bar.bar_labels": (
        False,
        _validate_bool,
        "Add value of the bars to the bar labels",
    ),
    # Country borders
    "borders": (False, _validate_bool, "Toggles country border lines on and off."),
    "borders.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for country border lines.",
    ),
    "borders.color": (BLACK, _validate_color, "Line color for country border lines."),
    "borders.linewidth": (
        LINEWIDTH,
        _validate_pt,
        "Line width for country border lines.",
    ),
    "borders.zorder": (ZLINES, _validate_float, "Z-order for country border lines."),
    "borders.rasterized": (
        False,
        _validate_bool,
        "Toggles rasterization on or off for border feature in GeoAxes.",
    ),
    # Bottom subplot labels
    "bottomlabel.color": (
        BLACK,
        _validate_color,
        "Font color for column labels on the bottom of the figure.",
    ),
    "bottomlabel.pad": (
        TITLEPAD,
        _validate_pt,
        "Padding between axes content and column labels on the bottom of the figure."
        + _addendum_pt,
    ),
    "bottomlabel.sharedpad": (
        2 * TITLEPAD,
        _validate_pt,
        "Padding between column labels and a shared x label on the bottom of the figure."
        + _addendum_pt,
    ),
    "bottomlabel.rotation": (
        "horizontal",
        _validate_rotation,
        "Rotation for column labels at the bottom of the figure." + _addendum_rotation,
    ),
    "bottomlabel.size": (
        LARGESIZE,
        _validate_fontsize,
        "Font size for column labels on the bottom of the figure." + _addendum_font,
    ),
    "bottomlabel.weight": (
        "bold",
        _validate_fontweight,
        "Font weight for column labels on the bottom of the figure.",
    ),
    "cftime.time_unit": (
        "days since 2000-01-01",
        _validate_string,
        "Time unit for non-Gregorian calendars.",
    ),
    "cftime.resolution": (
        "DAILY",
        _validate_cftime_resolution,
        "Default time resolution for non-Gregorian calendars.",
    ),
    "cftime.time_resolution_format": (
        {
            "SECONDLY": "%S",
            "MINUTELY": "%M",
            "HOURLY": "%H",
            "DAILY": "%d",
            "MONTHLY": "%m",
            "YEARLY": "%Y",
        },
        _validate_cftime_resolution_format,
        "Dict used for formatting non-Gregorian calendars.",
    ),
    "cftime.max_display_ticks": (
        7,
        _validate_int,
        "Number of ticks to display for cftime units.",
    ),
    # Coastlines
    "coast": (False, _validate_bool, "Toggles coastline lines on and off."),
    "coast.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for coast lines",
    ),
    "coast.color": (BLACK, _validate_color, "Line color for coast lines."),
    "coast.linewidth": (LINEWIDTH, _validate_pt, "Line width for coast lines."),
    "coast.zorder": (ZLINES, _validate_float, "Z-order for coast lines."),
    "coast.rasterized": (
        False,
        _validate_bool,
        "Toggles the rasterization of the coastlines feature for GeoAxes.",
    ),
    # Colorbars
    "colorbar.center_levels": (
        False,
        _validate_bool,
        "Center the ticks in the center of each segment.",
    ),
    "colorbar.edgecolor": (
        BLACK,
        _validate_color,
        "Color for the inset colorbar frame edge.",
    ),
    "colorbar.extend": (
        1.3,
        _validate_em,
        'Length of rectangular or triangular "extensions" for panel colorbars.'
        + _addendum_em,
    ),
    "colorbar.outline": (
        True,
        _validate_bool,
        "Whether to draw a frame around the colorbar.",
    ),
    "colorbar.labelrotation": (
        "auto",
        _validate_float_or_auto,
        "Rotation of colorbar labels.",
    ),
    "colorbar.fancybox": (
        False,
        _validate_bool,
        'Whether to use a "fancy" round bounding box for inset colorbar frames.',
    ),
    "colorbar.framealpha": (
        FRAMEALPHA,
        _validate_float,
        "Opacity for inset colorbar frames.",
    ),
    "colorbar.facecolor": (
        WHITE,
        _validate_color,
        "Color for the inset colorbar frame.",
    ),
    "colorbar.frameon": (
        True,
        _validate_bool,
        "Whether to draw a frame behind inset colorbars.",
    ),
    "colorbar.grid": (
        False,
        _validate_bool,
        "Whether to draw borders between each level of the colorbar.",
    ),
    "colorbar.insetextend": (
        0.9,
        _validate_em,
        'Length of rectangular or triangular "extensions" for inset colorbars.'
        + _addendum_em,
    ),
    "colorbar.insetlength": (
        8,
        _validate_em,
        "Length of inset colorbars." + _addendum_em,
    ),
    "colorbar.insetpad": (
        0.7,
        _validate_em,
        "Padding between axes edge and inset colorbars." + _addendum_em,
    ),
    "colorbar.insetwidth": (
        1.2,
        _validate_em,
        "Width of inset colorbars." + _addendum_em,
    ),
    "colorbar.length": (1, _validate_em, "Length of outer colorbars."),
    "colorbar.loc": (
        "right",
        _validate_belongs(*COLORBAR_LOCS),
        "Inset colorbar location. "
        "For options see the :ref:`location table <colorbar_table>`.",
    ),
    "colorbar.width": (0.2, _validate_in, "Width of outer colorbars." + _addendum_in),
    "colorbar.rasterized": (
        False,
        _validate_bool,
        "Whether to use rasterization for colorbar solids.",
    ),
    "colorbar.shadow": (
        False,
        _validate_bool,
        "Whether to add a shadow underneath inset colorbar frames.",
    ),
    # Semantic legend helper defaults
    "legend.cat.line": (
        False,
        _validate_bool,
        "Default line/marker mode for `Axes.catlegend`.",
    ),
    "legend.cat.marker": (
        "o",
        _validate_string,
        "Default marker for `Axes.catlegend` entries.",
    ),
    "legend.cat.linestyle": (
        "-",
        _validate_linestyle,
        "Default line style for `Axes.catlegend` entries.",
    ),
    "legend.cat.linewidth": (
        2.0,
        _validate_float,
        "Default line width for `Axes.catlegend` entries.",
    ),
    "legend.cat.markersize": (
        6.0,
        _validate_float,
        "Default marker size for `Axes.catlegend` entries.",
    ),
    "legend.cat.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Default alpha for `Axes.catlegend` entries.",
    ),
    "legend.cat.markeredgecolor": (
        None,
        _validate_or_none(_validate_color),
        "Default marker edge color for `Axes.catlegend` entries.",
    ),
    "legend.cat.markeredgewidth": (
        None,
        _validate_or_none(_validate_float),
        "Default marker edge width for `Axes.catlegend` entries.",
    ),
    "legend.size.color": (
        "0.35",
        _validate_color,
        "Default marker color for `Axes.sizelegend` entries.",
    ),
    "legend.size.marker": (
        "o",
        _validate_string,
        "Default marker for `Axes.sizelegend` entries.",
    ),
    "legend.size.area": (
        True,
        _validate_bool,
        "Whether `Axes.sizelegend` interprets levels as marker area by default.",
    ),
    "legend.size.scale": (
        1.0,
        _validate_float,
        "Default marker size scale factor for `Axes.sizelegend` entries.",
    ),
    "legend.size.minsize": (
        3.0,
        _validate_float,
        "Default minimum marker size for `Axes.sizelegend` entries.",
    ),
    "legend.size.format": (
        None,
        _validate_or_none(_validate_string),
        "Default label format string for `Axes.sizelegend` entries.",
    ),
    "legend.size.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Default alpha for `Axes.sizelegend` entries.",
    ),
    "legend.size.markeredgecolor": (
        None,
        _validate_or_none(_validate_color),
        "Default marker edge color for `Axes.sizelegend` entries.",
    ),
    "legend.size.markeredgewidth": (
        None,
        _validate_or_none(_validate_float),
        "Default marker edge width for `Axes.sizelegend` entries.",
    ),
    "legend.num.n": (
        5,
        _validate_int,
        "Default number of sampled levels for `Axes.numlegend`.",
    ),
    "legend.num.cmap": (
        "viridis",
        _validate_cmap("continuous"),
        "Default colormap for `Axes.numlegend` entries.",
    ),
    "legend.num.edgecolor": (
        "none",
        _validate_or_none(_validate_color),
        "Default edge color for `Axes.numlegend` patch entries.",
    ),
    "legend.num.linewidth": (
        0.0,
        _validate_float,
        "Default edge width for `Axes.numlegend` patch entries.",
    ),
    "legend.num.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Default alpha for `Axes.numlegend` entries.",
    ),
    "legend.num.format": (
        None,
        _validate_or_none(_validate_string),
        "Default label format string for `Axes.numlegend` entries.",
    ),
    "legend.geo.facecolor": (
        "none",
        _validate_or_none(_validate_color),
        "Default face color for `Axes.geolegend` entries.",
    ),
    "legend.geo.edgecolor": (
        "0.25",
        _validate_or_none(_validate_color),
        "Default edge color for `Axes.geolegend` entries.",
    ),
    "legend.geo.linewidth": (
        1.0,
        _validate_float,
        "Default edge width for `Axes.geolegend` entries.",
    ),
    "legend.geo.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Default alpha for `Axes.geolegend` entries.",
    ),
    "legend.geo.fill": (
        None,
        _validate_or_none(_validate_bool),
        "Default fill mode for `Axes.geolegend` entries.",
    ),
    "legend.geo.country_reso": (
        "110m",
        _validate_belongs("10m", "50m", "110m"),
        "Default Natural Earth resolution used for country shorthand geometry "
        "entries in `Axes.geolegend`.",
    ),
    "legend.geo.country_territories": (
        False,
        _validate_bool,
        "Whether country shorthand entries in `Axes.geolegend` include far-away "
        "territories instead of pruning to the local footprint.",
    ),
    "legend.geo.country_proj": (
        None,
        _validate_or_none(_validate_string),
        "Optional projection name for country shorthand entries in `Axes.geolegend`. "
        "Can be overridden per call with a cartopy CRS or callable.",
    ),
    "legend.geo.handlesize": (
        1.0,
        _validate_float,
        "Scale factor applied to both legend handle length and height for "
        "`Axes.geolegend` when explicit handle dimensions are not provided.",
    ),
    # Color cycle additions
    "cycle": (
        CYCLE,
        _validate_cmap("discrete", cycle=True),
        "Name of the color cycle assigned to :rcraw:`axes.prop_cycle`.",
    ),
    # Colormap additions
    "cmap": (
        CMAPSEQ,
        _validate_cmap("continuous"),
        "Alias for :rcraw:`cmap.sequential` and :rcraw:`image.cmap`.",
    ),
    "cmap.autodiverging": (
        True,
        _validate_bool,
        "Whether to automatically apply a diverging colormap and "
        "normalizer based on the data.",
    ),
    "cmap.qualitative": (
        CMAPCAT,
        _validate_cmap("discrete"),
        "Default colormap for qualitative datasets.",
    ),
    "cmap.cyclic": (
        CMAPCYC,
        _validate_cmap("continuous"),
        "Default colormap for cyclic datasets.",
    ),
    "cmap.discrete": (
        None,
        _validate_or_none(_validate_bool),
        "If ``True``, `~ultraplot.colors.DiscreteNorm` is used for every colormap plot. "
        "If ``False``, it is never used. If ``None``, it is used for all plot types "
        "except `imshow`, `matshow`, `spy`, `hexbin`, and `hist2d`.",
    ),
    "cmap.diverging": (
        CMAPDIV,
        _validate_cmap("continuous"),
        "Default colormap for diverging datasets.",
    ),
    "cmap.inbounds": (
        True,
        _validate_bool,
        "If ``True`` and the *x* and *y* axis limits are fixed, only in-bounds data "
        "is considered when determining the default colormap `vmin` and `vmax`.",
    ),
    "cmap.levels": (
        11,
        _validate_int,
        "Default number of `~ultraplot.colors.DiscreteNorm` levels for plotting "
        "commands that use colormaps.",
    ),
    "cmap.listedthresh": (
        64,
        _validate_int,
        "Native `~matplotlib.colors.ListedColormap`\\ s with more colors than "
        "this are converted to :class:`~ultraplot.colors.ContinuousColormap` rather than "
        ":class:`~ultraplot.colors.DiscreteColormap`. This helps translate continuous "
        "colormaps from external projects.",
    ),
    "cmap.lut": (
        256,
        _validate_int,
        "Number of colors in the colormap lookup table. "
        "Alias for :rcraw:`image.lut`.",
    ),
    "cmap.robust": (
        False,
        _validate_bool,
        "If ``True``, the default colormap `vmin` and `vmax` are chosen using the "
        "2nd to 98th percentiles rather than the minimum and maximum.",
    ),
    "cmap.sequential": (
        CMAPSEQ,
        _validate_cmap("continuous"),
        "Default colormap for sequential datasets. Alias for :rcraw:`image.cmap`.",
    ),
    # Special setting
    "edgefix": (
        True,
        _validate_bool,
        'Whether to fix issues with "white lines" appearing between patches '
        "in saved vector graphics and with vector graphic backends. Applies "
        "to colorbar levels and bar, area, pcolor, and contour plots.",
    ),
    # Font settings
    "font.name": (FONTNAME, _validate_fontname, "Alias for :rcraw:`font.family`."),
    "font.small": (SMALLSIZE, _validate_fontsize, "Alias for :rcraw:`font.smallsize`."),
    "font.smallsize": (
        SMALLSIZE,
        _validate_fontsize,
        "Meta setting that changes the label-like sizes ``axes.labelsize``, "
        "``legend.fontsize``, ``tick.labelsize``, and ``grid.labelsize``. Default is "
        "``'medium'`` (equivalent to :rcraw:`font.size`)." + _addendum_font,
    ),
    "font.large": (LARGESIZE, _validate_fontsize, "Alias for :rcraw:`font.largesize`."),
    "font.largesize": (
        LARGESIZE,
        _validate_fontsize,
        "Meta setting that changes the title-like sizes ``abc.size``, ``title.size``, "
        "``suptitle.size``, ``leftlabel.size``, ``rightlabel.size``, etc. Default is "
        "``'med-large'`` (i.e. 1.1 times :rcraw:`font.size`)." + _addendum_font,
    ),
    # Formatter settings
    "formatter.timerotation": (
        "vertical",
        _validate_rotation,
        "Rotation for *x* axis datetime tick labels." + _addendum_rotation,
    ),
    "formatter.zerotrim": (
        True,
        _validate_bool,
        "Whether to trim trailing decimal zeros on tick labels.",
    ),
    "formatter.log": (
        False,
        _validate_bool,
        "Whether to use log formatting (e.g., $10^{4}$) for "
        "logarithmically scaled axis tick labels.",
    ),
    "formatter.limits": (
        [-5, 6],  # must be list or else validated
        _validate["axes.formatter.limits"],
        "Alias for :rcraw:`axes.formatter.limits`.",
    ),
    "formatter.min_exponent": (
        0,
        _validate["axes.formatter.min_exponent"],
        "Alias for :rcraw:`axes.formatter.min_exponent`.",
    ),
    "formatter.offset_threshold": (
        4,
        _validate["axes.formatter.offset_threshold"],
        "Alias for :rcraw:`axes.formatter.offset_threshold`.",
    ),
    "formatter.use_locale": (
        False,
        _validate_bool,
        "Alias for :rcraw:`axes.formatter.use_locale`.",
    ),
    "formatter.use_mathtext": (
        MATHTEXT,
        _validate_bool,
        "Alias for :rcraw:`axes.formatter.use_mathtext`.",
    ),
    "formatter.use_offset": (
        True,
        _validate_bool,
        "Alias for :rcraw:`axes.formatter.useOffset`.",
    ),
    # Math text settings
    "mathtext.cm_symbols": (
        False,
        _validate_bool,
        "Whether to render ``\\mathcal`` and big operator symbols "
        "(``\\sum``, ``\\int``, ``\\bigcup``, etc.) with Computer Modern "
        "while preserving the active font for ordinary letters and numbers. "
        "Unlike ``mathtext.fontset: cm`` this does not affect the rest "
        "of the math text.",
    ),
    # Geographic axes settings
    "geo.backend": (
        "cartopy",
        _validate_belongs("cartopy", "basemap"),
        "The backend used for `~ultraplot.axes.GeoAxes`. Must be "
        "either 'cartopy' or 'basemap'. "
        ".. deprecated:: 3.0.0 The 'basemap' backend is deprecated and may be "
        "removed in a future release. Please use 'cartopy' instead.",
    ),
    "geo.extent": (
        "globe",
        _validate_belongs("globe", "auto"),
        "If ``'globe'``, the extent of cartopy `~ultraplot.axes.GeoAxes` is always "
        "global. If ``'auto'``, the extent is automatically adjusted based on "
        "plotted content. Default is ``'globe'``.",
    ),
    "geo.round": (
        True,
        _validate_bool,
        "If ``True`` (the default), polar `~ultraplot.axes.GeoAxes` like ``'npstere'`` "
        "and ``'spstere'`` are bounded with circles rather than squares.",
    ),
    "geo.choropleth.country_reso": (
        "110m",
        _validate_belongs("10m", "50m", "110m"),
        "Default Natural Earth resolution used by `GeoAxes.choropleth` when "
        "country identifiers are resolved to polygons.",
    ),
    "geo.choropleth.country_territories": (
        False,
        _validate_bool,
        "Whether `GeoAxes.choropleth` keeps distant territories when resolving "
        "country identifiers into Natural Earth geometries.",
    ),
    "geo.choropleth.zorder": (
        None,
        _validate_or_none(_validate_float),
        "Default z-order for `GeoAxes.choropleth`. When ``None``, the choropleth "
        "is drawn just above the land feature.",
    ),
    # Graphs
    "graph.draw_nodes": (
        True,
        _validate_bool_or_iterable,
        "If ``True`` draws the nodes for all the nodes, otherwise only the nodes that are in the iterable.",
    ),
    "graph.draw_edges": (
        True,
        _validate_bool_or_iterable,
        "If ``True`` draws the edges for all the edges, otherwise only the edges that are in the iterable.",
    ),
    "graph.draw_labels": (
        False,
        _validate_bool_or_iterable,
        "If ``True`` draws the labels for all the nodes, otherwise only the nodes that are in the iterable.",
    ),
    "graph.draw_grid": (
        False,
        _validate_bool,
        "If ``True`` draws the grid for all the edges, otherwise only the edges that are in the iterable.",
    ),
    "graph.aspect": (
        "equal",
        _validate_belongs("equal", "auto"),
        "The aspect ratio of the graph.",
    ),
    "graph.facecolor": ("none", _validate_color, "The facecolor of the graph."),
    "graph.draw_spines": (
        False,
        _validate_bool_or_iterable,
        "If ``True`` draws the spines for all the edges, otherwise only the edges that are in the iterable.",
    ),
    "graph.rescale": (
        True,
        _validate_bool,
        "If ``True`` rescales the graph to fit the data.",
    ),
    # Gridlines
    # NOTE: Here 'grid' and 'gridminor' or *not* aliases for native 'axes.grid' and
    # invented 'axes.gridminor' because native 'axes.grid' controls both major *and*
    # minor gridlines. Must handle it independently from these settings.
    "grid": (True, _validate_bool, "Toggle major gridlines on and off."),
    "grid.below": (
        GRIDBELOW,  # like axes.axisbelow
        _validate_belongs(False, "line", True),
        "Alias for :rcraw:`axes.axisbelow`. If ``True``, draw gridlines below "
        "everything. If ``True``, draw them above everything. If ``'line'``, "
        "draw them above patches but below lines and markers.",
    ),
    "grid.checkoverlap": (
        True,
        _validate_bool,
        "Whether to have cartopy automatically check for and remove overlapping "
        "`~ultraplot.axes.GeoAxes` gridline labels.",
    ),
    "grid.dmslabels": (
        True,
        _validate_bool,
        "Whether to use degrees-minutes-seconds rather than decimals for "
        "cartopy `~ultraplot.axes.GeoAxes` gridlines.",
    ),
    "grid.geolabels": (
        True,
        _validate_bool,
        "Whether to include the ``'geo'`` spine in cartopy >= 0.20 when otherwise "
        "toggling left, right, bottom, or top `~ultraplot.axes.GeoAxes` gridline labels.",
    ),
    "grid.inlinelabels": (
        False,
        _validate_bool,
        "Whether to add inline labels for cartopy `~ultraplot.axes.GeoAxes` gridlines.",
    ),
    "grid.labels": (
        False,
        _validate_bool,
        "Whether to add outer labels for `~ultraplot.axes.GeoAxes` gridlines.",
    ),
    "grid.labelcolor": (
        BLACK,
        _validate_color,
        "Font color for `~ultraplot.axes.GeoAxes` gridline labels.",
    ),
    "grid.labelpad": (
        GRIDPAD,
        _validate_pt,
        "Padding between the map boundary and cartopy `~ultraplot.axes.GeoAxes` "
        "gridline labels." + _addendum_pt,
    ),
    "grid.labelsize": (
        SMALLSIZE,
        _validate_fontsize,
        "Font size for `~ultraplot.axes.GeoAxes` gridline labels." + _addendum_font,
    ),
    "grid.labelweight": (
        "normal",
        _validate_fontweight,
        "Font weight for `~ultraplot.axes.GeoAxes` gridline labels.",
    ),
    "grid.nsteps": (
        250,
        _validate_int,
        "Number of points used to draw cartopy `~ultraplot.axes.GeoAxes` gridlines.",
    ),
    "grid.pad": (GRIDPAD, _validate_pt, "Alias for :rcraw:`grid.labelpad`."),
    "grid.rotatelabels": (
        False,  # False limits projections where labels are available
        _validate_bool,
        "Whether to rotate cartopy `~ultraplot.axes.GeoAxes` gridline labels.",
    ),
    "grid.style": (
        "-",
        _validate_linestyle,
        "Major gridline style. Alias for :rcraw:`grid.linestyle`.",
    ),
    "grid.width": (
        LINEWIDTH,
        _validate_pt,
        "Major gridline width. Alias for :rcraw:`grid.linewidth`.",
    ),
    "grid.widthratio": (
        GRIDRATIO,
        _validate_float,
        "Ratio of minor gridline width to major gridline width.",
    ),
    # Minor gridlines
    "gridminor": (False, _validate_bool, "Toggle minor gridlines on and off."),
    "gridminor.alpha": (GRIDALPHA, _validate_float, "Minor gridline opacity."),
    "gridminor.color": (BLACK, _validate_color, "Minor gridline color."),
    "gridminor.linestyle": (GRIDSTYLE, _validate_linestyle, "Minor gridline style."),
    "gridminor.linewidth": (
        GRIDRATIO * LINEWIDTH,
        _validate_pt,
        "Minor gridline width.",
    ),
    "gridminor.style": (
        GRIDSTYLE,
        _validate_linestyle,
        "Minor gridline style. Alias for :rcraw:`gridminor.linestyle`.",
    ),
    "gridminor.width": (
        GRIDRATIO * LINEWIDTH,
        _validate_pt,
        "Minor gridline width. Alias for :rcraw:`gridminor.linewidth`.",
    ),
    # Backend stuff
    "inlineformat": (
        "retina",
        _validate_belongs("svg", "pdf", "retina", "png", "jpeg"),
        "The inline backend figure format. Valid formats include "
        "``'svg'``, ``'pdf'``, ``'retina'``, ``'png'``, and ``jpeg``.",
    ),
    # Inner borders
    "innerborders": (
        False,
        _validate_bool,
        "Toggles internal political border lines (e.g. states and provinces) "
        "on and off.",
    ),
    "innerborders.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for internal political border lines",
    ),
    "innerborders.color": (
        BLACK,
        _validate_color,
        "Line color for internal political border lines.",
    ),
    "innerborders.linewidth": (
        LINEWIDTH,
        _validate_pt,
        "Line width for internal political border lines.",
    ),
    "innerborders.zorder": (
        ZLINES,
        _validate_float,
        "Z-order for internal political border lines.",
    ),
    # Treemap settings
    "treemap.rect": (
        (0.0, 0.0, 1.0, 1.0),
        _validate_treemap_rect,
        "Treemap bounds as (x, y, width, height).",
    ),
    "treemap.pad": (
        0.008,
        _validate_nonnegative_float,
        "Gap between treemap leaves, in data coordinates.",
    ),
    "treemap.group_pad": (
        0.018,
        _validate_nonnegative_float,
        "Padding around treemap groups, in data coordinates.",
    ),
    "treemap.group_labels": (
        True,
        _validate_bool,
        "Whether treemap groups have labeled headers.",
    ),
    "treemap.show_values": (
        False,
        _validate_bool,
        "Whether treemap leaves display their numeric size.",
    ),
    "treemap.value_format": (
        "{:g}",
        _validate_treemap_format,
        "Format string or callable for treemap values.",
    ),
    "treemap.patch.edgecolor": ("white", _validate_color, "Treemap leaf edge color."),
    "treemap.patch.linewidth": (
        0.6,
        _validate_pt,
        "Treemap leaf edge width." + _addendum_pt,
    ),
    "treemap.group.edgecolor": ("white", _validate_color, "Treemap group edge color."),
    "treemap.group.linewidth": (
        1.2,
        _validate_pt,
        "Treemap group edge width." + _addendum_pt,
    ),
    "treemap.group.alpha": (
        0.12,
        _validate_treemap_alpha,
        "Treemap group background opacity.",
    ),
    "treemap.text.size": (
        9.0,
        _validate_fontsize,
        "Treemap leaf label font size." + _addendum_pt,
    ),
    "treemap.text.color": (
        "auto",
        functools.partial(_validate_color, alternative="auto"),
        "Treemap leaf label color; auto selects dark or white text for contrast.",
    ),
    "treemap.group.text.color": (
        "auto",
        functools.partial(_validate_color, alternative="auto"),
        "Treemap group label color. Auto selects dark or white text for contrast.",
    ),
    "treemap.group.text.size": (
        10.0,
        _validate_fontsize,
        "Treemap group label font size." + _addendum_pt,
    ),
    "treemap.group.text.weight": (
        "bold",
        _validate_fontweight,
        "Treemap group label font weight.",
    ),
    # Raincloud plot settings
    "raincloud.orientation": (
        "vertical",
        _validate_belongs("vertical", "horizontal"),
        "Direction of raincloud observations; categories lie on the other axis.",
    ),
    "raincloud.side": (
        "high",
        _validate_belongs("low", "high"),
        "Side of each group centre occupied by the raincloud density.",
    ),
    "raincloud.jitter": (
        0.08,
        _validate_float,
        "Half-width of raincloud point jitter in categorical-axis data units.",
    ),
    "raincloud.offset": (
        0.15,
        _validate_float,
        "Offset of clouds and points from group centres in categorical-axis data units.",
    ),
    "raincloud.cloud": (
        True,
        _validate_bool,
        "Whether to draw raincloud half violins.",
    ),
    "raincloud.rain": (True, _validate_bool, "Whether to draw raincloud observations."),
    "raincloud.box": (True, _validate_bool, "Whether to draw raincloud boxplots."),
    "raincloud.seed": (
        0,
        _validate_or_none(_validate_int),
        "Random seed for raincloud jitter. None uses fresh random entropy.",
    ),
    "raincloud.cloud.width": (
        0.6,
        _validate_float,
        "Full violin width before halving, in categorical-axis data units.",
    ),
    "raincloud.cloud.alpha": (0.4, _validate_float, "Raincloud density opacity."),
    "raincloud.rain.markersize": (
        12.0,
        _validate_float,
        "Raincloud observation marker area in points squared, as for scatter's s.",
    ),
    "raincloud.rain.linewidth": (
        0.0,
        _validate_pt,
        "Raincloud observation marker edge width." + _addendum_pt,
    ),
    "raincloud.rain.alpha": (0.5, _validate_float, "Raincloud observation opacity."),
    "raincloud.box.width": (
        0.12,
        _validate_float,
        "Raincloud box width in categorical-axis data units.",
    ),
    "raincloud.box.fill": (True, _validate_bool, "Whether to fill raincloud boxes."),
    "raincloud.box.showfliers": (
        False,
        _validate_bool,
        "Whether raincloud boxplots show outlier markers as well as the rain.",
    ),
    "raincloud.box.zorder": (3.0, _validate_float, "Raincloud boxplot drawing order."),
    # Kernel density settings
    "kde.points": (
        200,
        _validate_int,
        "Number of evenly spaced coordinates used to evaluate kernel density "
        "estimates. Larger values give smoother curves at the cost of speed.",
    ),
    # Axis label settings
    "label.color": (BLACK, _validate_color, "Alias for :rcraw:`axes.labelcolor`."),
    "label.pad": (
        LABELPAD,
        _validate_pt,
        "Alias for :rcraw:`axes.labelpad`." + _addendum_pt,
    ),
    "label.size": (
        SMALLSIZE,
        _validate_fontsize,
        "Alias for :rcraw:`axes.labelsize`." + _addendum_font,
    ),
    "label.weight": (
        "normal",
        _validate_fontweight,
        "Alias for :rcraw:`axes.labelweight`.",
    ),
    # Lake patches
    "lakes": (False, _validate_bool, "Toggles lake patches on and off."),
    "lakes.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for lake patches",
    ),
    "lakes.color": (WHITE, _validate_color, "Face color for lake patches."),
    "lakes.zorder": (ZPATCHES, _validate_float, "Z-order for lake patches."),
    "lakes.rasterized": (
        False,
        _validate_bool,
        "Toggles rasterization on or off for lake feature",
    ),
    # Land patches
    "land": (False, _validate_bool, "Toggles land patches on and off."),
    "land.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for land patches",
    ),
    "land.color": (BLACK, _validate_color, "Face color for land patches."),
    "land.zorder": (ZPATCHES, _validate_float, "Z-order for land patches."),
    "land.rasterized": (
        False,
        _validate_bool,
        "Toggles the rasterization of the land feature.",
    ),
    # Left subplot labels
    "leftlabel.color": (
        BLACK,
        _validate_color,
        "Font color for row labels on the left-hand side.",
    ),
    "leftlabel.pad": (
        TITLEPAD,
        _validate_pt,
        "Padding between axes content and row labels on the left-hand side."
        + _addendum_pt,
    ),
    "leftlabel.sharedpad": (
        2 * TITLEPAD,
        _validate_pt,
        "Padding between row labels and a shared y label on the left-hand side."
        + _addendum_pt,
    ),
    "leftlabel.rotation": (
        "vertical",
        _validate_rotation,
        "Rotation for row labels on the left-hand side." + _addendum_rotation,
    ),
    "leftlabel.size": (
        LARGESIZE,
        _validate_fontsize,
        "Font size for row labels on the left-hand side." + _addendum_font,
    ),
    "lollipop.markersize": (
        36,
        _validate_float,
        "Size of lollipops in the lollipop plot.",
    ),
    "lollipop.stemcolor": (
        BLACK,
        _validate_color,
        "Color of lollipop lines.",
    ),
    "lollipop.stemwidth": (
        LINEWIDTH,
        _validate_pt,
        "Width of the stem",
    ),
    "lollipop.stemlinestyle": (
        "-",
        _validate_linestyle,
        "Line style of lollipop lines.",
    ),
    "leftlabel.weight": (
        "bold",
        _validate_fontweight,
        "Font weight for row labels on the left-hand side.",
    ),
    # Meta settings
    "margin": (
        MARGIN,
        _validate_float,
        "The fractional *x* and *y* axis data margins when limits are unset. "
        "Alias for :rcraw:`axes.margin`.",
    ),
    "meta.edgecolor": (
        BLACK,
        _validate_color,
        "Color of axis spines, tick marks, tick labels, and labels.",
    ),
    "meta.color": (
        BLACK,
        _validate_color,
        "Color of axis spines, tick marks, tick labels, and labels. "
        "Alias for :rcraw:`meta.edgecolor`.",
    ),
    "meta.linewidth": (
        LINEWIDTH,
        _validate_pt,
        "Thickness of axis spines and major tick lines.",
    ),
    "meta.width": (
        LINEWIDTH,
        _validate_pt,
        "Thickness of axis spines and major tick lines. "
        "Alias for :rcraw:`meta.linewidth`.",
    ),
    # For negative positive patches
    "negcolor": (
        "blue7",
        _validate_color,
        "Color for negative bars and shaded areas when using ``negpos=True``. "
        "See also :rcraw:`poscolor`.",
    ),
    "poscolor": (
        "red7",
        _validate_color,
        "Color for positive bars and shaded areas when using ``negpos=True``. "
        "See also :rcraw:`negcolor`.",
    ),
    # Ocean patches
    "ocean": (False, _validate_bool, "Toggles ocean patches on and off."),
    "ocean.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for ocean patches",
    ),
    "ocean.color": (WHITE, _validate_color, "Face color for ocean patches."),
    "ocean.zorder": (ZPATCHES, _validate_float, "Z-order for ocean patches."),
    "ocean.rasterized": (
        False,
        _validate_bool,
        "Turns rasterization on or off for the oceans feature for GeoAxes.",
    ),
    # Geographic resolution
    "reso": (
        "lo",
        _validate_belongs("lo", "med", "hi", "x-hi", "xx-hi"),
        "Resolution for `~ultraplot.axes.GeoAxes` geographic features. "
        "Must be one of ``'lo'``, ``'med'``, ``'hi'``, ``'x-hi'``, or ``'xx-hi'``.",
    ),
    # Right subplot labels
    "rightlabel.color": (
        BLACK,
        _validate_color,
        "Font color for row labels on the right-hand side.",
    ),
    "rightlabel.pad": (
        TITLEPAD,
        _validate_pt,
        "Padding between axes content and row labels on the right-hand side."
        + _addendum_pt,
    ),
    "rightlabel.sharedpad": (
        2 * TITLEPAD,
        _validate_pt,
        "Padding between row labels and a shared y label on the right-hand side."
        + _addendum_pt,
    ),
    "rightlabel.rotation": (
        "vertical",
        _validate_rotation,
        "Rotation for row labels on the right-hand side." + _addendum_rotation,
    ),
    "rightlabel.size": (
        LARGESIZE,
        _validate_fontsize,
        "Font size for row labels on the right-hand side." + _addendum_font,
    ),
    "rightlabel.weight": (
        "bold",
        _validate_fontweight,
        "Font weight for row labels on the right-hand side.",
    ),
    # River lines
    "rivers": (False, _validate_bool, "Toggles river lines on and off."),
    "rivers.alpha": (
        None,
        _validate_or_none(_validate_float),
        "Opacity for river lines.",
    ),
    "rivers.color": (BLACK, _validate_color, "Line color for river lines."),
    "rivers.linewidth": (LINEWIDTH, _validate_pt, "Line width for river lines."),
    "rivers.zorder": (ZLINES, _validate_float, "Z-order for river lines."),
    "rivers.rasterized": (
        False,
        _validate_bool,
        "Toggles rasterization on or off for rivers feature for GeoAxes.",
    ),
    # Circlize settings
    "chord.start": (
        0.0,
        _validate_float,
        "Start angle for chord diagrams.",
    ),
    "chord.end": (
        360.0,
        _validate_float,
        "End angle for chord diagrams.",
    ),
    "chord.space": (
        0.0,
        _validate_float_or_iterable,
        "Inter-sector spacing for chord diagrams.",
    ),
    "chord.endspace": (
        True,
        _validate_bool,
        "Whether to add an ending space gap for chord diagrams.",
    ),
    "chord.r_lim": (
        (97.0, 100.0),
        _validate_tuple_float_2,
        "Radial limits for chord diagrams.",
    ),
    "chord.ticks_interval": (
        None,
        _validate_or_none(_validate_int),
        "Tick interval for chord diagrams.",
    ),
    "chord.order": (
        None,
        _validate_or_none(_validate_string_or_iterable),
        "Ordering of sectors for chord diagrams.",
    ),
    "radar.r_lim": (
        (0.0, 100.0),
        _validate_tuple_float_2,
        "Radial limits for radar charts.",
    ),
    "radar.vmin": (
        0.0,
        _validate_float,
        "Minimum value for radar charts.",
    ),
    "radar.vmax": (
        100.0,
        _validate_float,
        "Maximum value for radar charts.",
    ),
    "radar.fill": (
        True,
        _validate_bool,
        "Whether to fill radar chart polygons.",
    ),
    "radar.marker_size": (
        0,
        _validate_int,
        "Marker size for radar charts.",
    ),
    "radar.bg_color": (
        "#eeeeee80",
        _validate_or_none(_validate_color),
        "Background color for radar charts.",
    ),
    "radar.circular": (
        False,
        _validate_bool,
        "Whether to use circular radar charts.",
    ),
    "radar.show_grid_label": (
        True,
        _validate_bool,
        "Whether to show grid labels on radar charts.",
    ),
    "radar.grid_interval_ratio": (
        0.2,
        _validate_or_none(_validate_float),
        "Grid interval ratio for radar charts.",
    ),
    "phylogeny.start": (
        0.0,
        _validate_float,
        "Start angle for phylogeny plots.",
    ),
    "phylogeny.end": (
        360.0,
        _validate_float,
        "End angle for phylogeny plots.",
    ),
    "phylogeny.r_lim": (
        (50.0, 100.0),
        _validate_tuple_float_2,
        "Radial limits for phylogeny plots.",
    ),
    "phylogeny.format": (
        "newick",
        _validate_string,
        "Input format for phylogeny plots.",
    ),
    "phylogeny.outer": (
        True,
        _validate_bool,
        "Whether to place phylogeny leaves on the outer edge.",
    ),
    "phylogeny.align_leaf_label": (
        True,
        _validate_bool,
        "Whether to align phylogeny leaf labels.",
    ),
    "phylogeny.ignore_branch_length": (
        False,
        _validate_bool,
        "Whether to ignore branch lengths in phylogeny plots.",
    ),
    "phylogeny.leaf_label_size": (
        None,
        _validate_or_none(_validate_float),
        "Leaf label font size for phylogeny plots.",
    ),
    "phylogeny.leaf_label_rmargin": (
        2.0,
        _validate_float,
        "Radial margin for phylogeny leaf labels.",
    ),
    "phylogeny.reverse": (
        False,
        _validate_bool,
        "Whether to reverse phylogeny orientation.",
    ),
    "phylogeny.ladderize": (
        False,
        _validate_bool,
        "Whether to ladderize phylogeny branches.",
    ),
    # Sankey diagrams
    "sankey.align": (
        "center",
        _validate_belongs("center", "left", "right", "justify"),
        "Horizontal alignment of nodes.",
    ),
    "sankey.connect": (
        (0, 0),
        _validate_tuple_int_2,
        "Connection path for Sankey diagram.",
    ),
    "sankey.flow_labels": (
        False,
        _validate_bool,
        "Whether to draw flow labels.",
    ),
    "sankey.flow_label_pos": (
        0.5,
        _validate_float,
        "Position of flow labels along the flow.",
    ),
    "sankey.flow_sort": (
        True,
        _validate_bool,
        "Whether to sort flows.",
    ),
    "sankey.node_labels": (
        True,
        _validate_bool,
        "Whether to draw node labels.",
    ),
    "sankey.node_label_offset": (
        0.01,
        _validate_float,
        "Offset for node labels.",
    ),
    "sankey.node_label_outside": (
        "auto",
        _validate_bool_or_string,
        "Position of node labels relative to the node.",
    ),
    "sankey.other_label": (
        "Other",
        _validate_string,
        "Label for 'other' category in Sankey diagram.",
    ),
    "sankey.pathlabel": (
        "",
        _validate_string,
        "Label for the patch.",
    ),
    "sankey.pathlengths": (
        0.25,
        _validate_float,
        "Path lengths for Sankey diagram.",
    ),
    "sankey.rotation": (
        0.0,
        _validate_float,
        "Rotation of the Sankey diagram.",
    ),
    "sankey.trunklength": (
        1.0,
        _validate_float,
        "Trunk length for Sankey diagram.",
    ),
    # Subplots settings
    "subplots.align": (
        False,
        _validate_bool,
        "Whether to align axis labels during draw. See `aligning labels "
        "<https://matplotlib.org/stable/gallery/subplots_axes_and_figures/align_labels_demo.html>`__.",  # noqa: E501
    ),
    "subplots.equalspace": (
        False,
        _validate_bool,
        "Whether to make the tight layout algorithm assign the same space for "
        "every row and the same space for every column.",
    ),
    "subplots.groupspace": (
        True,
        _validate_bool,
        "Whether to make the tight layout algorithm consider space between only "
        'adjacent subplot "groups" rather than every subplot in the row or column.',
    ),
    "subplots.innerpad": (
        1,
        _validate_em,
        "Padding between adjacent subplots." + _addendum_em,
    ),
    "subplots.outerpad": (
        0.5,
        _validate_em,
        "Padding around figure edge." + _addendum_em,
    ),
    "subplots.panelpad": (
        0.5,
        _validate_em,
        "Padding between subplots and panels, and between stacked panels."
        + _addendum_em,
    ),
    "subplots.panelwidth": (0.5, _validate_in, "Width of side panels." + _addendum_in),
    "subplots.refwidth": (
        2.5,
        _validate_in,
        "Default width of the reference subplot." + _addendum_in,
    ),
    "subplots.share": (
        "auto",
        _validate_belongs(
            0, 1, 2, 3, 4, False, "labels", "limits", True, "all", "auto"
        ),
        "The axis sharing level, one of ``0``, ``1``, ``2``, or ``3``, or the "
        "more intuitive aliases ``False``, ``'labels'``, ``'limits'``, ``True``, "
        "or ``'auto'``. See `~ultraplot.figure.Figure` for details.",
    ),
    "subplots.span": (
        True,
        _validate_bool,
        "Toggles spanning axis labels. See `~ultraplot.ui.subplots` for details.",
    ),
    "subplots.tight": (
        True,
        _validate_bool,
        "Whether to auto-adjust the subplot spaces and figure margins.",
    ),
    "subplots.pixelsnap": (
        False,
        _validate_bool,
        "Whether to snap subplot bounds to the renderer pixel grid during draw.",
    ),
    # Super title settings
    "suptitle.color": (BLACK, _validate_color, "Figure title color."),
    "suptitle.pad": (
        TITLEPAD,
        _validate_pt,
        "Padding between axes content and the figure super title." + _addendum_pt,
    ),
    "suptitle.size": (
        LARGESIZE,
        _validate_fontsize,
        "Figure title font size." + _addendum_font,
    ),
    "suptitle.weight": ("bold", _validate_fontweight, "Figure title font weight."),
    # Tick settings
    "tick.color": (BLACK, _validate_color, "Major and minor tick color."),
    "tick.dir": (
        TICKDIR,
        _validate_belongs("in", "out", "inout"),
        "Major and minor tick direction. Must be one of "
        "``'out'``, ``'in'``, or ``'inout'``.",
    ),
    "tick.labelcolor": (BLACK, _validate_color, "Axis tick label color."),
    "tick.labelpad": (
        TICKPAD,
        _validate_pt,
        "Padding between ticks and tick labels." + _addendum_pt,
    ),
    "tick.labelsize": (
        SMALLSIZE,
        _validate_fontsize,
        "Axis tick label font size." + _addendum_font,
    ),
    "tick.labelweight": (
        "normal",
        _validate_fontweight,
        "Axis tick label font weight.",
    ),
    "tick.len": (TICKLEN, _validate_pt, "Length of major ticks in points."),
    "tick.lenratio": (
        TICKLENRATIO,
        _validate_float,
        "Ratio of minor tickline length to major tickline length.",
    ),
    "tick.linewidth": (LINEWIDTH, _validate_pt, "Major tickline width."),
    "tick.minor": (
        TICKMINOR,
        _validate_bool,
        "Toggles minor ticks on and off.",
    ),
    "tick.pad": (TICKPAD, _validate_pt, "Alias for :rcraw:`tick.labelpad`."),
    "tick.width": (
        LINEWIDTH,
        _validate_pt,
        "Major tickline width. Alias for :rcraw:`tick.linewidth`.",
    ),
    "tick.widthratio": (
        TICKWIDTHRATIO,
        _validate_float,
        "Ratio of minor tickline width to major tickline width.",
    ),
    # Title settings
    "title.above": (
        True,
        _validate_belongs(False, True, "panels"),
        "Whether to move outer titles and a-b-c labels above panels, colorbars, or "
        "legends that are above the axes. If the string 'panels' then text is only "
        "redirected above axes panels. Otherwise should be boolean.",
    ),
    "title.border": (
        True,
        _validate_bool,
        "Whether to draw a white border around titles "
        "when :rcraw:`title.loc` is inside the axes.",
    ),
    "title.borderwidth": (1.5, _validate_pt, "Width of the border around titles."),
    "title.bbox": (
        False,
        _validate_bool,
        "Whether to draw semi-transparent bounding boxes around titles "
        "when :rcraw:`title.loc` is inside the axes.",
    ),
    "title.bboxcolor": (WHITE, _validate_color, "Axes title bounding box color."),
    "title.bboxstyle": ("square", _validate_boxstyle, "Axes title bounding box style."),
    "title.bboxalpha": (0.5, _validate_float, "Axes title bounding box opacity."),
    "title.bboxpad": (
        None,
        _validate_or_none(_validate_pt),
        "Padding for the title bounding box. By default this is scaled "
        "to make the box flush against the axes edge." + _addendum_pt,
    ),
    "title.color": (
        BLACK,
        _validate_color,
        "Axes title color. Alias for :rcraw:`axes.titlecolor`.",
    ),
    "title.loc": (
        "center",
        _validate_belongs(*TEXT_LOCS),
        "Title position. For options see the :ref:`location table <title_table>`.",
    ),
    "title.pad": (
        TITLEPAD,
        _validate_pt,
        "Padding between the axes edge and the inner and outer titles and "
        "a-b-c labels. Alias for :rcraw:`axes.titlepad`." + _addendum_pt,
    ),
    "title.size": (
        LARGESIZE,
        _validate_fontsize,
        "Axes title font size. Alias for :rcraw:`axes.titlesize`." + _addendum_font,
    ),
    "title.weight": (
        "normal",
        _validate_fontweight,
        "Axes title font weight. Alias for :rcraw:`axes.titleweight`.",
    ),
    # Top subplot label settings
    "toplabel.color": (
        BLACK,
        _validate_color,
        "Font color for column labels on the top of the figure.",
    ),
    "toplabel.pad": (
        TITLEPAD,
        _validate_pt,
        "Padding between axes content and column labels on the top of the figure."
        + _addendum_pt,
    ),
    "toplabel.sharedpad": (
        2 * TITLEPAD,
        _validate_pt,
        "Padding between column labels and a shared x label on the top of the figure."
        + _addendum_pt,
    ),
    "toplabel.rotation": (
        "horizontal",
        _validate_rotation,
        "Rotation for column labels at the top of the figure." + _addendum_rotation,
    ),
    "toplabel.size": (
        LARGESIZE,
        _validate_fontsize,
        "Font size for column labels on the top of the figure." + _addendum_font,
    ),
    "toplabel.weight": (
        "bold",
        _validate_fontweight,
        "Font weight for column labels on the top of the figure.",
    ),
    # Unit formatting
    "unitformat": (
        "L",
        _validate_string,
        "The format string used to format `pint.Quantity` default unit labels "
        "using ``format(units, unitformat)``. See also :rcraw:`autoformat`.",
    ),
    "ultraplot.check_for_latest_version": (
        False,
        _validate_bool,
        "Whether to check for the latest version of UltraPlot on PyPI when importing",
    ),
    "ultraplot.eager_import": (
        False,
        _validate_bool,
        "Whether to import the full public API during setup instead of lazily.",
    ),
}

# Register our own key only when Matplotlib lacks the native setting.
if "legend.linewidth" not in _rc_matplotlib_native:
    _rc_ultraplot_table["legend.linewidth"] = (
        None,
        _validate_legend_linewidth,
        "Line width for legend frames. If ``None``, inherits :rcraw:`axes.linewidth`."
        + _addendum_pt,
    )

# Child settings. Changing the parent changes all the children, but
# changing any of the children does not change the parent.
_rc_children = {
    "font.smallsize": (  # the 'small' fonts
        "tick.labelsize",
        "xtick.labelsize",
        "ytick.labelsize",
        "axes.labelsize",
        "legend.fontsize",
        "grid.labelsize",
    ),
    "font.largesize": (  # the 'large' fonts
        "abc.size",
        "figure.titlesize",
        "suptitle.size",
        "axes.titlesize",
        "title.size",
        "leftlabel.size",
        "toplabel.size",
        "rightlabel.size",
        "bottomlabel.size",
    ),
    "meta.color": (  # change the 'color' of an axes
        "axes.edgecolor",
        "axes.labelcolor",
        "legend.edgecolor",
        "colorbar.edgecolor",
        "tick.labelcolor",
        "hatch.color",
        "xtick.color",
        "ytick.color",
    ),
    "meta.width": (  # change the tick and frame line width
        "axes.linewidth",
        "tick.width",
        "tick.linewidth",
        "xtick.major.width",
        "ytick.major.width",
        "grid.width",
        "grid.linewidth",
    ),
    "axes.margin": ("axes.xmargin", "axes.ymargin"),
    "grid.color": ("gridminor.color", "grid.labelcolor"),
    "grid.alpha": ("gridminor.alpha",),
    "grid.linewidth": ("gridminor.linewidth",),
    "grid.linestyle": ("gridminor.linestyle",),
    "tick.color": ("xtick.color", "ytick.color"),
    "tick.dir": ("xtick.direction", "ytick.direction"),
    "tick.len": ("xtick.major.size", "ytick.major.size"),
    "tick.minor": ("xtick.minor.visible", "ytick.minor.visible"),
    "tick.pad": (
        "xtick.major.pad",
        "xtick.minor.pad",
        "ytick.major.pad",
        "ytick.minor.pad",
    ),  # noqa: E501
    "tick.width": ("xtick.major.width", "ytick.major.width"),
    "tick.labelsize": ("xtick.labelsize", "ytick.labelsize"),
}

# Recently added settings. Update these only if the version is recent enough
# NOTE: We don't make 'title.color' a child of 'axes.titlecolor' because
# the latter can take on the value 'auto' and can't handle that right now.
if _version_mpl >= "3.2":
    _rc_matplotlib_default["axes.titlecolor"] = BLACK
    _rc_children["title.color"] = ("axes.titlecolor",)
if _version_mpl >= "3.4":
    _rc_matplotlib_default["xtick.labelcolor"] = BLACK
    _rc_matplotlib_default["ytick.labelcolor"] = BLACK
    _rc_children["tick.labelcolor"] = ("xtick.labelcolor", "ytick.labelcolor")
    _rc_children["grid.labelcolor"] = ("xtick.labelcolor", "ytick.labelcolor")
    _rc_children["meta.color"] += ("xtick.labelcolor", "ytick.labelcolor")

# Setting synonyms. Changing one setting changes the other. Also account for existing
# children. Most of these are aliased due to ultraplot settings overlapping with
# existing matplotlib settings.
_rc_synonyms = (
    ("cmap", "image.cmap", "cmap.sequential"),
    ("cmap.lut", "image.lut"),
    ("font.name", "font.family"),
    ("font.small", "font.smallsize"),
    ("font.large", "font.largesize"),
    ("formatter.limits", "axes.formatter.limits"),
    ("formatter.use_locale", "axes.formatter.use_locale"),
    ("formatter.use_mathtext", "axes.formatter.use_mathtext"),
    ("formatter.min_exponent", "axes.formatter.min_exponent"),
    ("formatter.use_offset", "axes.formatter.useoffset"),
    ("formatter.offset_threshold", "axes.formatter.offset_threshold"),
    ("grid.below", "axes.axisbelow"),
    ("grid.labelpad", "grid.pad"),
    ("grid.linewidth", "grid.width"),
    ("grid.linestyle", "grid.style"),
    ("gridminor.linewidth", "gridminor.width"),
    ("gridminor.linestyle", "gridminor.style"),
    ("label.color", "axes.labelcolor"),
    ("label.pad", "axes.labelpad"),
    ("label.size", "axes.labelsize"),
    ("label.weight", "axes.labelweight"),
    ("margin", "axes.margin"),
    ("meta.width", "meta.linewidth"),
    ("meta.color", "meta.edgecolor"),
    ("tick.labelpad", "tick.pad"),
    ("tick.labelsize", "grid.labelsize"),
    ("tick.labelcolor", "grid.labelcolor"),
    ("tick.labelweight", "grid.labelweight"),
    ("tick.linewidth", "tick.width"),
    ("title.pad", "axes.titlepad"),
    ("title.size", "axes.titlesize"),
    ("title.weight", "axes.titleweight"),
)
for _keys in _rc_synonyms:
    for _key in _keys:
        _set = {_ for k in _keys for _ in {k, *_rc_children.get(k, ())}} - {_key}
        _rc_children[_key] = tuple(sorted(_set))

# Previously removed settings.
# NOTE: Initial idea was to defer deprecation warnings in Configurator to the
# subsequent RcParams indexing. However this turned out be complicated, because
# would have to detect deprecated keys in _get_item_dicts blocks, and need to
# validate values before e.g. applying 'tick.lenratio'. So the renamed parameters
# do not have to be added as _rc_children, since Configurator translates before
# retrieving the list of children in _get_item_dicts.
_rc_removed = {  # {key: (alternative, version)} dictionary
    "rgbcycle": ("", "0.6.0"),  # no alternative, we no longer offer this feature
    "geogrid.latmax": ("Please use ax.format(latmax=N) instead.", "0.6.0"),
    "geogrid.latstep": ("Please use ax.format(latlines=N) instead.", "0.6.0"),
    "geogrid.lonstep": ("Please use ax.format(lonlines=N) instead.", "0.6.0"),
    "gridminor.latstep": ("Please use ax.format(latminorlines=N) instead.", "0.6.0"),
    "gridminor.lonstep": ("Please use ax.format(lonminorlines=N) instead.", "0.6.0"),
}
_rc_renamed = {  # {old_key: (new_key, version)} dictionary
    "abc.format": ("abc", "0.5.0"),
    "align": ("subplots.align", "0.6.0"),
    "axes.facealpha": ("axes.alpha", "0.6.0"),
    "geoaxes.edgecolor": ("axes.edgecolor", "0.6.0"),
    "geoaxes.facealpha": ("axes.alpha", "0.6.0"),
    "geoaxes.facecolor": ("axes.facecolor", "0.6.0"),
    "geoaxes.linewidth": ("axes.linewidth", "0.6.0"),
    "geogrid.alpha": ("grid.alpha", "0.6.0"),
    "geogrid.color": ("grid.color", "0.6.0"),
    "geogrid.labels": ("grid.labels", "0.6.0"),
    "geogrid.labelpad": ("grid.pad", "0.6.0"),
    "geogrid.labelsize": ("grid.labelsize", "0.6.0"),
    "geogrid.linestyle": ("grid.linestyle", "0.6.0"),
    "geogrid.linewidth": ("grid.linewidth", "0.6.0"),
    "share": ("subplots.share", "0.6.0"),
    "small": ("font.smallsize", "0.6.0"),
    "large": ("font.largesize", "0.6.0"),
    "span": ("subplots.span", "0.6.0"),
    "tight": ("subplots.tight", "0.6.0"),
    "axes.formatter.timerotation": ("formatter.timerotation", "0.6.0"),
    "axes.formatter.zerotrim": ("formatter.zerotrim", "0.6.0"),
    "abovetop": ("title.above", "0.7.0"),
    "subplots.pad": ("subplots.outerpad", "0.7.0"),
    "subplots.axpad": ("subplots.innerpad", "0.7.0"),
    "subplots.axwidth": ("subplots.refwidth", "0.7.0"),
    "text.labelsize": ("font.smallsize", "0.8.0"),
    "text.titlesize": ("font.largesize", "0.8.0"),
    "alpha": ("axes.alpha", "0.8.0"),
    "facecolor": ("axes.facecolor", "0.8.0"),
    "edgecolor": ("meta.color", "0.8.0"),
    "color": ("meta.color", "0.8.0"),
    "linewidth": ("meta.width", "0.8.0"),
    "lut": ("cmap.lut", "0.8.0"),
    "image.levels": ("cmap.levels", "0.8.0"),
    "image.inbounds": ("cmap.inbounds", "0.8.0"),
    "image.discrete": ("cmap.discrete", "0.8.0"),
    "image.edgefix": ("edgefix", "0.8.0"),
    "tick.ratio": ("tick.widthratio", "0.8.0"),
    "grid.ratio": ("grid.widthratio", "0.8.0"),
    "abc.style": ("abc", "0.8.0"),
    "grid.loninline": ("grid.inlinelabels", "0.8.0"),
    "grid.latinline": ("grid.inlinelabels", "0.8.0"),
    "cmap.edgefix": ("edgefix", "0.9.0"),
    "basemap": ("geo.backend", "0.10.0"),
    "inlinefmt": ("inlineformat", "0.10.0"),
    "cartopy.circular": ("geo.round", "0.10.0"),
    "cartopy.autoextent": ("geo.extent", "0.10.0"),
    "colorbar.rasterize": ("colorbar.rasterized", "0.10.0"),
}

# Validate the default settings dictionaries using a custom ultraplot _RcParams
# and the original matplotlib RcParams. Also surreptitiously add ultraplot
# font settings to the font keys list (beoolean below always evalutes to True)
# font keys list whlie initializing.
_rc_ultraplot_default = {
    key: value for key, (value, _, _) in _rc_ultraplot_table.items()
}
_rc_ultraplot_validate = {
    key: validator
    for key, (_, validator, _) in _rc_ultraplot_table.items()
    if not (validator is _validate_fontsize and FONT_KEYS.add(key))
}
_rc_ultraplot_default = _RcParams(_rc_ultraplot_default, _rc_ultraplot_validate)
_rc_matplotlib_default = RcParams(_rc_matplotlib_default)

# Important joint matplotlib ultraplot constants
# NOTE: The 'nodots' dictionary should include removed and renamed settings
_rc_categories = {
    ".".join(name.split(".")[: i + 1])
    for dict_ in (_rc_ultraplot_default, _rc_matplotlib_native)
    for name in dict_
    for i in range(len(name.split(".")) - 1)
}
_rc_nodots = {
    name.replace(".", ""): name
    for dict_ in (
        _rc_ultraplot_default,
        _rc_matplotlib_native,
        _rc_renamed,
        _rc_removed,
    )
    for name in dict_.keys()
}
