.. _cartopy: https://cartopy.readthedocs.io/stable/

.. _basemap: https://matplotlib.org/basemap/index.html

.. _seaborn: https://seaborn.pydata.org

.. _pandas: https://pandas.pydata.org

.. _xarray: http://xarray.pydata.org/en/stable/

.. _usage:

===============
Using UltraPlot
===============

This page is an orientation to UltraPlot's main concepts and building blocks.
For a hands-on start, make a :doc:`first figure <first_figure>` and then use
the :doc:`recipes` and :ref:`User Guide <ug_basics>` to explore the features
that fit your workflow. The :ref:`API reference` is the detailed reference;
for design context and motivation, see :doc:`Why UltraPlot <why_ultraplot>`.

.. _usage_first_figure:

Your first finished figure
==========================

The recommended learning path is deliberately short:

#. :doc:`Install UltraPlot <install>` and import it as ``uplt``.
#. Follow the :doc:`first figure <first_figure>` walkthrough to create, format, and save a
   complete figure.
#. Try a related :doc:`recipe <recipes>`, then open the guide for the plot
   type or feature you want to add.

You can continue using familiar Matplotlib plotting methods and objects while
adopting UltraPlot's figure layout and formatting helpers incrementally.

.. _usage_background:

Background
==========

UltraPlot is an object-oriented matplotlib wrapper. The "wrapper" part means
that UltraPlot's features are largely a *superset* of matplotlib.  You can use
plotting commands like :func:`~matplotlib.axes.Axes.plot`, :func:`~matplotlib.axes.Axes.scatter`,
:func:`~matplotlib.axes.Axes.contour`, and :func:`~matplotlib.axes.Axes.pcolor` like you always
have. The "object-oriented" part means that UltraPlot's features are implemented with
*subclasses* of the :class:`~matplotlib.figure.Figure` and :class:`~matplotlib.axes.Axes` classes.

If you tend to use :obj:`~matplotlib.pyplot` and are not familiar with the figure and axes
classes, check out `this guide <https://matplotlib.org/stable/api/index.html>`__.
Directly working with matplotlib classes tends to be more clear and concise than
:obj:`~matplotlib.pyplot`, makes things easier when working with multiple figures and axes,
and is certainly more "`pythonic <https://www.python.org/dev/peps/pep-0020/>`__".
Therefore, although many UltraPlot features may still work, we do not officially
support the :obj:`~matplotlib.pyplot` interface.

.. _usage_import:

Importing UltraPlot
=================

Importing UltraPlot immediately adds several
new :ref:`colormaps <ug_cmaps>`, :ref:`property cycles <ug_cycles>`,
:ref:`color names <ug_colors>`, and :ref:`fonts <ug_fonts>` to matplotlib.
If you are only interested in these features, you may want to
import UltraPlot at the top of your script and do nothing else!
We recommend importing UltraPlot as follows:

.. code-block:: python

   import ultraplot as uplt

This differentiates UltraPlot from the usual ``plt`` abbreviation reserved for
the :obj:`~matplotlib.pyplot` module.

.. _usage_classes:

Figure and axes classes
=======================

Creating figures with UltraPlot is very similar to
matplotlib. You can either create the figure and
all of its subplots at once:

.. code-block:: python

   fig, axs = uplt.subplots(...)

or create an empty figure
then fill it with subplots:

.. code-block:: python

   fig = uplt.figure(...)
   axs = fig.add_subplots(...)  # add several subplots
   ax = fig.add_subplot(...)  # add a single subplot
   # axs = fig.subplots(...)  # shorthand
   # ax = fig.subplot(...)  # shorthand

These commands are modeled after `matplotlib.pyplot.subplots` and
`matplotlib.pyplot.figure` and are :ref:`packed with new features <ug_layout>`.
One highlight is the :func:`~ultraplot.figure.Figure.auto_layout` algorithm that
:ref:`automatically adjusts the space between subplots <ug_tight>` (similar to
matplotlib's `tight layout
<https://matplotlib.org/stable/tutorials/intermediate/tight_layout_guide.html>`__)
and :ref:`automatically adjusts the figure size <ug_autosize>` to preserve subplot
sizes and aspect ratios (particularly useful for grids of map projections
and images). All sizing arguments take :ref:`arbitrary units <ug_units>`,
including metric units like ``cm`` and ``mm``.

Instead of the native `matplotlib.figure.Figure` and `matplotlib.axes.Axes`
classes, UltraPlot uses the :class:`~ultraplot.figure.Figure`, :class:`~ultraplot.axes.Axes`, and
:class:`~ultraplot.axes.PlotAxes` subclasses. UltraPlot figures are saved with
:func:`~ultraplot.figure.Figure.save` or `~matplotlib.figure.Figure.savefig`,
and UltraPlot axes belong to one of the following three child classes:

* :class:`~ultraplot.axes.CartesianAxes`:
  For ordinary plots with *x* and *y* coordinates.
* :class:`~ultraplot.axes.GeoAxes`:
  For geographic plots with *longitude* and *latitude* coordinates.
* :class:`~ultraplot.axes.PolarAxes`:
  For polar plots with *azimuth* and *radius* coordinates.

Most of UltraPlot's features are implemented using these subclasses.
They include several new figure and axes methods and added
functionality to existing figure and axes methods.

* The :func:`~ultraplot.axes.Axes.format` and :func:`~ultraplot.figure.Figure.format` commands fine-tunes
  various axes and figure settings.  Think of this as a dedicated
  `~matplotlib.artist.Artist.update` method for axes and figures. See
  :ref:`formatting subplots <ug_format>` for a broad overview, along with the
  individual sections on formatting :ref:`Cartesian plots <ug_cartesian>`,
  :ref:`geographic plots <ug_geoformat>`, and :ref:`polar plots <ug_polar>`.
* The :func:`~ultraplot.axes.Axes.colorbar` and :meth:`~ultraplot.axes.Axes.legend` commands
  draw colorbars and legends inside of subplots or along the outside edges of
  subplots. The :func:`~ultraplot.figure.Figure.colorbar` and :meth:`~ultraplot.figure.Figure.legend``
  commands draw colorbars or legends along the edges of figures (aligned by subplot
  boundaries). These commands considerably :ref:`simplify <ug_guides>` the
  process of drawing colorbars and legends.
* The :class:`~ultraplot.axes.PlotAxes` subclass (used for all UltraPlot axes)
  adds many, many useful features to virtually every plotting command
  (including :func:`~ultraplot.axes.PlotAxes.plot`, :func:`~ultraplot.axes.PlotAxes.scatter`,
  :func:`~ultraplot.axes.PlotAxes.bar`, :func:`~ultraplot.axes.PlotAxes.area`,
  :func:`~ultraplot.axes.PlotAxes.box`, :func:`~ultraplot.axes.PlotAxes.violin`,
  :func:`~ultraplot.axes.PlotAxes.contour`, :func:`~ultraplot.axes.PlotAxes.pcolor`,
  and :func:`~ultraplot.axes.PlotAxes.imshow`). See the :ref:`1D plotting <ug_1dplots>`
  and :ref:`2D plotting <ug_2dplots>` sections for details.

.. _usage_integration:

Integration features
====================

UltraPlot includes *optional* integration features with several external
packages: the `pandas`_ and `xarray`_ packages, used for working with annotated
tables and arrays, the `cartopy`_ and `basemap`_ geographic plotting packages,
and Astropy WCS axes support for astronomical images.

* The :class:`~ultraplot.axes.GeoAxes` class uses the `cartopy`_ or
  `basemap`_ packages to :ref:`plot geophysical data <ug_geoplot>`,
  :ref:`add geographic features <ug_geoformat>`, and
  :ref:`format projections <ug_geoformat>`. :class:`~ultraplot.axes.GeoAxes` provides
  provides a simpler, cleaner interface than the original `cartopy`_ and `basemap`_
  interfaces. Figures can be filled with :class:`~ultraplot.axes.GeoAxes` by passing the
  `proj` keyword to :func:`~ultraplot.ui.subplots`.
* UltraPlot can create native Astropy-backed WCS axes for astronomical plots.
  When Astropy is installed, WCS objects and the ``"wcs"`` / ``"astropy"`` projection
  aliases resolve to :class:`~ultraplot.axes.AstroAxes`, preserving Astropy
  transforms like :meth:`~astropy.visualization.wcsaxes.core.WCSAxes.get_transform`.
* If you pass a :class:`~pandas.Series`, :class:`~pandas.DataFrame`, or :class:`~xarray.DataArray`
  to any plotting command, the axis labels, tick labels, titles, colorbar
  labels, and legend labels are automatically applied from the metadata. If
  you did not supply the *x* and *y* coordinates, they are also inferred from
  the metadata. This works just like the native :func:`~xarray.DataArray.plot` and
  :func:`~pandas.DataFrame.plot` commands. See the sections on :ref:`1D plotting
  <ug_1dintegration>` and :ref:`2D plotting <ug_2dintegration>` for a demonstration.

Since these features are optional,
UltraPlot can be used without installing any of these packages.

.. _ug_astro_axes:

Astropy WCS axes
----------------

UltraPlot can integrate with Astropy's WCSAxes for astronomical images and
world-coordinate overlays. Install Astropy only when you need that support:

.. code-block:: bash

   pip install "ultraplot[astro]"

You can then create WCS-aware axes either by passing a WCS object directly or
by using the ``"wcs"`` projection alias with an explicit ``wcs=...`` argument:

.. code-block:: python

   from astropy.wcs import WCS
   import ultraplot as uplt

   wcs = WCS(naxis=2)
   fig, axs = uplt.subplots(ncols=2, proj=[wcs, "wcs"], wcs=wcs)
   axs[0].imshow(image)
   axs[1].imshow(image)
   axs[1].plot(ra, dec, transform=axs[1].get_transform("icrs"))

These axes are represented by :class:`~ultraplot.axes.AstroAxes`, so they
participate in UltraPlot sharing, panel layout, and figure-level formatting.
UltraPlot's :meth:`~ultraplot.axes.Axes.format` supports a focused subset of WCS
label, tick, and grid controls, while Astropy-specific coordinate customization
is still available directly through ``ax.coords[...]``.

.. _ug_external_axes:

External axes containers (mpltern, others)
------------------------------------------

UltraPlot can wrap third-party Matplotlib projections (e.g., ``mpltern``'s
``"ternary"`` projection) in a lightweight container. The container keeps
UltraPlot's figure/labeling behaviors while delegating plotting calls to the
external axes.

Basic usage mirrors standard subplots:

.. code-block:: python

   import mpltern
   import ultraplot as uplt

   fig, axs = uplt.subplots(ncols=2, projection="ternary")
   axs.format(title="Ternary example", abc=True, abcloc="left")
   axs[0].plot([0.1, 0.7, 0.2], [0.2, 0.2, 0.6], [0.7, 0.1, 0.2])
   axs[1].scatter([0.2, 0.3], [0.5, 0.4], [0.3, 0.3])

Controlling the external content size
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use ``external_shrink_factor`` (or the rc setting ``external.shrink``) to
shrink the *external* axes inside the container, creating margin space for
titles and annotations without resizing the subplot itself:

.. code-block:: python

   uplt.rc["external.shrink"] = 0.8
   fig, axs = uplt.subplots(projection="ternary")
   axs.format(external_shrink_factor=0.7)

Notes and performance
~~~~~~~~~~~~~~~~~~~~~

* Titles and a-b-c labels are rendered by the container, not the external axes,
  so they behave like normal UltraPlot subplots.
* For mpltern with ``external_shrink_factor < 1``, UltraPlot skips the costly
  tight-bbox fitting pass and relies on the shrink factor for layout. This
  keeps rendering fast and stable.

.. _usage_features:

Additional features
===================

Outside of the features provided by the :class:`~ultraplot.figure.Figure` and
:class:`~ultraplot.axes.Axes` subclasses, UltraPlot includes several useful
classes and :ref:`constructor functions <why_constructor>`.

* The :class:`~ultraplot.constructor.Colormap` and :class:`~ultraplot.constructor.Cycle`
  constructor functions can be used to :ref:`slice <ug_cmaps_mod>`,
  and :ref:`merge <ug_cmaps_merge>` existing colormaps and color
  cycles. It can also :ref:`make new colormaps <ug_cmaps_new>`
  and :ref:`color cycles <ug_cycles_new>` from scratch.
* The :class:`~ultraplot.colors.ContinuousColormap` and
  :class:`~ultraplot.colors.DiscreteColormap` subclasses replace the default matplotlib
  colormap classes and add several methods. The new
  :class:`~ultraplot.colors.PerceptualColormap` class is used to make
  colormaps with :ref:`perceptually uniform transitions <ug_perceptual>`.
* The :func:`~ultraplot.demos.show_cmaps`, :func:`~ultraplot.demos.show_cycles`,
  :func:`~ultraplot.demos.show_colors`, :func:`~ultraplot.demos.show_fonts`,
  :func:`~ultraplot.demos.show_channels`, and :func:`~ultraplot.demos.show_colorspaces`
  functions are used to visualize your :ref:`color scheme <ug_colors>`
  and :ref:`font options <ug_fonts>` and
  :ref:`inspect individual colormaps <ug_perceptual>`.
* The :class:`~ultraplot.constructor.Norm` constructor function generates colormap
  normalizers from shorthand names. The new
  :class:`~ultraplot.colors.SegmentedNorm` normalizer scales colors evenly
  w.r.t. index for arbitrarily spaced monotonic levels, and the new
  :class:`~ultraplot.colors.DiscreteNorm` meta-normalizer is used to
  :ref:`break up colormap colors into discrete levels <ug_discrete>`.
* The :class:`~ultraplot.constructor.Locator`, :class:`~ultraplot.constructor.Formatter`, and
  :class:`~ultraplot.constructor.Scale` constructor functions return corresponding class
  instances from flexible input types. These are used to interpret keyword
  arguments passed to :func:`~ultraplot.axes.Axes.format`, and can be used to quickly
  and easily modify :ref:`x and y axis settings <ug_cartesian>`.
* The :func:`~ultraplot.config.rc` object, an instance of
  :class:`~ultraplot.config.Configurator`, is used for
  :ref:`modifying individual settings, changing settings in bulk, and
  temporarily changing settings in context blocks <ug_rc>`.
  It also introduces several :ref:`new setings <ug_config>`
  and sets up the inline plotting backend with :func:`~ultraplot.config.config_inline_backend`
  so that your inline figures look the same as your saved figures.
