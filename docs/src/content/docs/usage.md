---
title: "Using UltraPlot"
description: "Core mental model, figure and axes classes, format(), constructors, and data-aware workflows."
section: "Getting started"
order: 25
---
This page is an orientation to UltraPlot's main concepts and building blocks. For a hands-on start, make a [first figure](/guides/first_figure) and then use the [Recipes](/guides/recipes) and [User Guide](/guides/basics) to explore the features that fit your workflow. The [API reference](/api) is the detailed reference; for design context and motivation, see [Why UltraPlot](/guides/why_ultraplot).

<span id="usage_first_figure"></span>
## Your first finished figure

The recommended learning path is deliberately short:

1. [Install UltraPlot](/install) and import it as `uplt`.
1. Follow the [first figure](/guides/first_figure) walkthrough to create, format, and save a complete figure.
1. Try a related [recipe](/guides/recipes), then open the guide for the plot type or feature you want to add.

You can continue using familiar Matplotlib plotting methods and objects while adopting UltraPlot's figure layout and formatting helpers incrementally.

<span id="usage_background"></span>
## Background

UltraPlot is an object-oriented matplotlib wrapper. The "wrapper" part means that UltraPlot's features are largely a *superset* of matplotlib.  You can use plotting commands like [`plot`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.plot.html), [`scatter`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.scatter.html), [`contour`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.contour.html), and [`pcolor`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.pcolor.html) like you always have. The "object-oriented" part means that UltraPlot's features are implemented with *subclasses* of the [`Figure`](https://matplotlib.org/stable/api/_as_gen/matplotlib.figure.Figure.html) and [`Axes`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.html) classes.

If you tend to use [`pyplot`](https://matplotlib.org/stable/api/pyplot_summary.html) and are not familiar with the figure and axes classes, check out [this guide](https://matplotlib.org/stable/api/index.html). Directly working with matplotlib classes tends to be more clear and concise than [`pyplot`](https://matplotlib.org/stable/api/pyplot_summary.html), makes things easier when working with multiple figures and axes, and is certainly more "[pythonic](https://www.python.org/dev/peps/pep-0020/)". Therefore, although many UltraPlot features may still work, we do not officially support the [`pyplot`](https://matplotlib.org/stable/api/pyplot_summary.html) interface.

<span id="usage_import"></span>
## Importing UltraPlot

Importing UltraPlot immediately adds several new [colormaps](/guides/colormaps), [property cycles](/guides/cycles), [color names](/guides/colors), and [fonts](/guides/fonts) to matplotlib. If you are only interested in these features, you may want to import UltraPlot at the top of your script and do nothing else! We recommend importing UltraPlot as follows:

```python
import ultraplot as uplt
```

This differentiates UltraPlot from the usual `plt` abbreviation reserved for the [`pyplot`](https://matplotlib.org/stable/api/pyplot_summary.html) module.

<span id="usage_classes"></span>
## Figure and axes classes

Creating figures with UltraPlot is very similar to matplotlib. You can either create the figure and all of its subplots at once:

```python
fig, axs = uplt.subplots(...)
```

or create an empty figure then fill it with subplots:

```python
fig = uplt.figure(...)
axs = fig.add_subplots(...)  # add several subplots
ax = fig.add_subplot(...)  # add a single subplot
# axs = fig.subplots(...)  # shorthand
# ax = fig.subplot(...)  # shorthand
```

These commands are modeled after [`matplotlib.pyplot.subplots`](https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.subplots.html) and [`matplotlib.pyplot.figure`](https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.figure.html) and are [packed with new features](/guides/subplots). One highlight is the [`auto_layout`](/api/ultraplot.figure.Figure#auto_layout) algorithm that [automatically adjusts the space between subplots](/guides/subplots#spacing-and-tight-layout) (similar to matplotlib's [tight layout](https://matplotlib.org/stable/users/explain/axes/tight_layout_guide.html)) and [automatically adjusts the figure size](/guides/subplots#figure-width-and-height) to preserve subplot sizes and aspect ratios (particularly useful for grids of map projections and images). All sizing arguments take [arbitrary units](/guides/subplots#physical-units), including metric units like `cm` and `mm`.

Instead of the native [`matplotlib.figure.Figure`](https://matplotlib.org/stable/api/_as_gen/matplotlib.figure.Figure.html) and [`matplotlib.axes.Axes`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.html) classes, UltraPlot uses the [`Figure`](/api/ultraplot.figure.Figure), [`Axes`](/api/ultraplot.axes.Axes), and [`PlotAxes`](/api/ultraplot.axes.PlotAxes) subclasses. UltraPlot figures are saved with [`save`](/api/ultraplot.figure.Figure#save) or [`savefig`](https://matplotlib.org/stable/api/_as_gen/matplotlib.figure.Figure.savefig.html), and UltraPlot axes belong to one of the following three child classes:

* [`CartesianAxes`](/api/ultraplot.axes.CartesianAxes): For ordinary plots with *x* and *y* coordinates.
* [`GeoAxes`](/api/ultraplot.axes.GeoAxes): For geographic plots with *longitude* and *latitude* coordinates.
* [`PolarAxes`](/api/ultraplot.axes.PolarAxes): For polar plots with *azimuth* and *radius* coordinates.

Most of UltraPlot's features are implemented using these subclasses. They include several new figure and axes methods and added functionality to existing figure and axes methods.

* The [`format`](/api/ultraplot.axes.Axes#format) and [`format`](/api/ultraplot.figure.Figure#format) commands fine-tunes various axes and figure settings.  Think of this as a dedicated [`update`](https://matplotlib.org/stable/api/_as_gen/matplotlib.artist.Artist.update.html) method for axes and figures. See [formatting subplots](/guides/basics#formatting-stuff) for a broad overview, along with the individual sections on formatting [Cartesian plots](/guides/cartesian), [geographic plots](/guides/projections#formatting-projections), and [polar plots](/guides/projections#polar-axes).
* The [`colorbar`](/api/ultraplot.axes.Axes#colorbar) and [`legend`](/api/ultraplot.axes.Axes#legend) commands draw colorbars and legends inside of subplots or along the outside edges of subplots. The [`colorbar`](/api/ultraplot.figure.Figure#colorbar) and [`legend`](/api/ultraplot.figure.Figure#legend)` commands draw colorbars or legends along the edges of figures (aligned by subplot boundaries). These commands considerably [simplify](/guides/colorbars_legends) the process of drawing colorbars and legends.
* The [`PlotAxes`](/api/ultraplot.axes.PlotAxes) subclass (used for all UltraPlot axes) adds many, many useful features to virtually every plotting command (including [`plot`](/api/ultraplot.axes.PlotAxes#plot), [`scatter`](/api/ultraplot.axes.PlotAxes#scatter), [`bar`](/api/ultraplot.axes.PlotAxes#bar), [`area`](/api/ultraplot.axes.PlotAxes#area), [`box`](/api/ultraplot.axes.PlotAxes#box), [`violin`](/api/ultraplot.axes.PlotAxes#violin), [`contour`](/api/ultraplot.axes.PlotAxes#contour), [`pcolor`](/api/ultraplot.axes.PlotAxes#pcolor), and [`imshow`](/api/ultraplot.axes.PlotAxes#imshow)). See the [1D plotting](/guides/1dplots) and [2D plotting](/guides/2dplots) sections for details.

<span id="usage_integration"></span>
## Integration features

UltraPlot works with [pandas](https://pandas.pydata.org) and [xarray](http://xarray.pydata.org/en/stable/) for annotated tables and arrays, [cartopy](https://cartopy.readthedocs.io/stable/) and [basemap](https://matplotlib.org/basemap/index.html) for maps, and [Astropy](https://docs.astropy.org/en/stable/) for astronomical images.

* [`AstroAxes`](/api/ultraplot.axes.AstroAxes) uses Astropy's World Coordinate System to [plot sky positions on an image](#ug_astro_axes). Pass a WCS object as `proj` and use `ax.get_transform("icrs")` for sky coordinates.
* The [`GeoAxes`](/api/ultraplot.axes.GeoAxes) class uses the [cartopy](https://cartopy.readthedocs.io/stable/) or [basemap](https://matplotlib.org/basemap/index.html) packages to [plot geophysical data](/guides/projections#plotting-in-projections), [add geographic features](/guides/projections#formatting-projections), and [format projections](/guides/projections#formatting-projections). [`GeoAxes`](/api/ultraplot.axes.GeoAxes) provides provides a simpler, cleaner interface than the original [cartopy](https://cartopy.readthedocs.io/stable/) and [basemap](https://matplotlib.org/basemap/index.html) interfaces. Figures can be filled with [`GeoAxes`](/api/ultraplot.axes.GeoAxes) by passing the [`proj`](/api#proj) keyword to [`subplots`](/api/ultraplot.ui.subplots).
* If you pass a [`Series`](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.Series.html), [`DataFrame`](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.DataFrame.html), or [`DataArray`](https://docs.xarray.dev/en/stable/generated/xarray.DataArray.html) to any plotting command, the axis labels, tick labels, titles, colorbar labels, and legend labels are automatically applied from the metadata. If you did not supply the *x* and *y* coordinates, they are also inferred from the metadata. This works just like the native [`plot`](https://docs.xarray.dev/en/stable/generated/xarray.DataArray.plot.html) and [`plot`](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.DataFrame.plot.html) commands. See the sections on [1D plotting](/guides/1dplots#pandas-and-xarray-integration) and [2D plotting](/guides/2dplots#pandas-and-xarray-integration) for a demonstration.

Since these features are optional, UltraPlot can be used without installing any of these packages.

<span id="ug_astro_axes"></span>
### Astropy WCS axes

Install the optional dependency with `pip install "ultraplot[astro]"`.
Pass an Astropy World Coordinate System (WCS) object to `proj` to create an [`AstroAxes`](/api/ultraplot.axes.AstroAxes).

For a two-dimensional FITS image, the header describes how pixels map to the sky. This function displays the image in pixel coordinates and marks a source at right ascension `ra` and declination `dec`, both in ICRS degrees.

```python
from astropy.wcs import WCS
import ultraplot as uplt


def mark_source(image, header, ra, dec):
    wcs = WCS(header).celestial
    fig, ax = uplt.subplot(proj=wcs)
    im = ax.imshow(image, cmap="batlow", origin="lower")
    ax.plot(ra, dec, "+", color="black", ms=10, transform=ax.get_transform("icrs"))
    ax.format(xlabel="Right ascension", ylabel="Declination", grid=False)
    ax.colorbar(im, loc="b", label="Brightness")
    return fig, ax
```

You can also use `proj="wcs"` or `proj="astropy"` with `proj_kw={"wcs": wcs}`.
Use `uplt.subplots(ncols=2, proj=wcs)` for two images with the same WCS. Set `share=0` for images with different coordinate mappings.

For the equatorial image above, use [`ax.format`](/api/ultraplot.axes.AstroAxes#format) with `xformatter="hh:mm"` and `yformatter="dd:mm"` to show right ascension in hours and declination in degrees. The limits `xlim` and `ylim` still refer to pixels. Set `grid=True` to show grid lines. Changing `gridcolor` alone preserves their visibility.

Use Astropy's `ax.coords` for direct access to each coordinate.

<span id="ug_external_axes"></span>
### External axes containers (mpltern, others)

UltraPlot can wrap third-party Matplotlib projections (e.g., `mpltern`'s `"ternary"` projection) in a lightweight container. The container keeps UltraPlot's figure/labeling behaviors while delegating plotting calls to the external axes.

Basic usage mirrors standard subplots:

```python
import mpltern
import ultraplot as uplt

fig, axs = uplt.subplots(ncols=2, projection="ternary")
axs.format(title="Ternary example", abc=True, abcloc="left")
axs[0].plot([0.1, 0.7, 0.2], [0.2, 0.2, 0.6], [0.7, 0.1, 0.2])
axs[1].scatter([0.2, 0.3], [0.5, 0.4], [0.3, 0.3])
```

#### Controlling the external content size

Use `external_shrink_factor` (or the rc setting `external.shrink`) to shrink the *external* axes inside the container, creating margin space for titles and annotations without resizing the subplot itself:

```python
uplt.rc["external.shrink"] = 0.8
fig, axs = uplt.subplots(projection="ternary")
axs.format(external_shrink_factor=0.7)
```

#### Notes and performance

* Titles and a-b-c labels are rendered by the container, not the external axes, so they behave like normal UltraPlot subplots.
* For mpltern with `external_shrink_factor < 1`, UltraPlot skips the costly tight-bbox fitting pass and relies on the shrink factor for layout. This keeps rendering fast and stable.

<span id="usage_features"></span>
## Additional features

Outside of the features provided by the [`Figure`](/api/ultraplot.figure.Figure) and [`Axes`](/api/ultraplot.axes.Axes) subclasses, UltraPlot includes several useful classes and [constructor functions](/why#why_constructor).

* The [`Colormap`](/api/ultraplot.constructor.Colormap) and [`Cycle`](/api/ultraplot.constructor.Cycle) constructor functions can be used to [slice](/guides/colormaps#modifying-colormaps), and [merge](/guides/colormaps#merging-colormaps) existing colormaps and color cycles. It can also [make new colormaps](/guides/colormaps#making-colormaps) and [color cycles](/guides/cycles#making-color-cycles) from scratch.
* The [`ContinuousColormap`](/api/ultraplot.colors.ContinuousColormap) and [`DiscreteColormap`](/api/ultraplot.colors.DiscreteColormap) subclasses replace the default matplotlib colormap classes and add several methods. The new [`PerceptualColormap`](/api/ultraplot.colors.PerceptualColormap) class is used to make colormaps with [perceptually uniform transitions](/guides/colormaps#perceptually-uniform-colormaps).
* The [`show_cmaps`](/api/ultraplot.demos.show_cmaps), [`show_cycles`](/api/ultraplot.demos.show_cycles), [`show_colors`](/api/ultraplot.demos.show_colors), [`show_fonts`](/api/ultraplot.demos.show_fonts), [`show_channels`](/api/ultraplot.demos.show_channels), and [`show_colorspaces`](/api/ultraplot.demos.show_colorspaces) functions are used to visualize your [color scheme](/guides/colors) and [font options](/guides/fonts) and [inspect individual colormaps](/guides/colormaps#perceptually-uniform-colormaps).
* The [`Norm`](/api/ultraplot.constructor.Norm) constructor function generates colormap normalizers from shorthand names. The new [`SegmentedNorm`](/api/ultraplot.colors.SegmentedNorm) normalizer scales colors evenly w.r.t. index for arbitrarily spaced monotonic levels, and the new [`DiscreteNorm`](/api/ultraplot.colors.DiscreteNorm) meta-normalizer is used to [break up colormap colors into discrete levels](/guides/2dplots#discrete-levels).
* The [`Locator`](/api/ultraplot.constructor.Locator), [`Formatter`](/api/ultraplot.constructor.Formatter), and [`Scale`](/api/ultraplot.constructor.Scale) constructor functions return corresponding class instances from flexible input types. These are used to interpret keyword arguments passed to [`format`](/api/ultraplot.axes.Axes#format), and can be used to quickly and easily modify [x and y axis settings](/guides/cartesian).
* The [`rc`](/api/ultraplot.config.rc) object, an instance of [`Configurator`](/api/ultraplot.config.Configurator), is used for [modifying individual settings, changing settings in bulk, and temporarily changing settings in context blocks](/guides/basics#settings-and-styles). It also introduces several [new setings](/configuration) and sets up the inline plotting backend with [`config_inline_backend`](/api/ultraplot.config.config_inline_backend) so that your inline figures look the same as your saved figures.
