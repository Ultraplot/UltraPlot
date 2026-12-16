---
title: "Frequently asked questions"
description: "How UltraPlot compares to Seaborn/Matplotlib, design philosophy, and inline figure scaling."
section: "Reference"
order: 240
---
## What makes this project different?

There is already a great matplotlib wrapper called [seaborn](https://seaborn.pydata.org/). Also, [pandas](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.DataFrame.plot.html) and [xarray](http://xarray.pydata.org/en/stable/plotting.html) both offer convenient matplotlib plotting commands. How does UltraPlot compare against these tools?

* UltraPlot, seaborn, pandas, and xarray all offer tools for generating rigid, simple, nice-looking plots from data stored in [`DataFrame`](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.DataFrame.html)s and [`DataArray`](https://docs.xarray.dev/en/stable/generated/xarray.DataArray.html)s (UltraPlot tries to apply labels from these objects, just like pandas and xarray).
* UltraPlot is integrated with *cartopy* and *basemap*. You will find plotting geophysical data in UltraPlot to be much more concise than working with cartopy and basemap directly.
* UltraPlot *expands upon* the seaborn tools for working with color and global settings. For example, see [`Colormap`](/api/ultraplot.constructor.Colormap), [`PerceptualColormap`](/api/ultraplot.colors.PerceptualColormap), and [`Configurator`](/api/ultraplot.config.Configurator).
* UltraPlot *expands upon* matplotlib by fixing various quirks, developing a more advanced automatic layout algorithm, simplifying the process of drawing outer colorbars and legends, and much more.
* UltraPlot is *built right into the matplotlib API*, thanks to special subclasses of the [`Figure`](https://matplotlib.org/stable/api/_as_gen/matplotlib.figure.Figure.html) and [`Axes`](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.html) classes, while seaborn, pandas, and xarray are meant to be used separately from the matplotlib API.

In a nutshell, UltraPlot is intended to *unify the convenience of seaborn, pandas, and xarray plotting with the power and customizability of the underlying matplotlib API*.

## Why didn't you add to matplotlib directly?

Since UltraPlot is built right into the matplotlib API, you might be wondering why we didn't contribute to the matplotlib project directly.

* Certain features directly conflict with matplotlib. For example, UltraPlot's tight layout algorithm conflicts with matplotlib's [tight layout](https://matplotlib.org/stable/users/explain/axes/tight_layout_guide.html) by permitting *fluid figure dimensions*, and the new [`GridSpec`](/api/ultraplot.gridspec.GridSpec) class permits *variable spacing* between rows and columns and uses *physical units* rather than figure-relative and axes-relative units.
* Certain features are arguably too redundant. For example, [`format`](/api/ultraplot.axes.Axes#format) is convenient, but the same tasks can be accomplished with existing axes and axis "setter" methods. Also, some of the functionality of [`subplots`](/api/ultraplot.ui.subplots) can be replicated with [axes_grid1](https://matplotlib.org/mpl_toolkits/axes_grid1/index.html). Following [TOOWTDI](https://wiki.python.org/moin/TOOWTDI) philosophy, these features should probably not be integrated.

## Why do my inline figures look different?

These days, most publications prefer plots saved as [vector graphics](https://en.wikipedia.org/wiki/Vector_graphics) <sup>[1]</sup> rather than [raster graphics](https://en.wikipedia.org/wiki/Raster_graphics) <sup>[2]</sup>. When you save vector graphics, the content sizes should be appropriate for embedding the plot in a document (for example, if an academic journal recommends 8-point font for plots, you should use 8-point font in your plotting code).

Most of the default matplotlib backends make low-quality, artifact-plagued jpegs. To keep them legible, matplotlib uses a fairly large default figure width of 6.5 inches (usually only suitable for multi-panel plots) and a slightly large default font size of 10 points (where most journals recommend 5-9 points). This means your figures have to be downscaled so the sizes used in your plotting code are *not* the sizes that appear in the document.

UltraPlot helps you get your figure sizes *correct* for embedding them as vector graphics inside publications.  It uses a slightly smaller default font size, calculates the default figure size from the number of subplot rows and columns, and adds the `journal` keyword argument to [`Figure`](/api/ultraplot.figure.Figure) which can be used to employ figure dimensions from a particular journal standard.  To keep the inline figures legible, UltraPlot also employs a *higher quality* default inline backend.

---

<sup>[1]</sup> [Vector graphics](https://en.wikipedia.org/wiki/Vector_graphics) use physical units (e.g. inches, [points](https://en.wikipedia.org/wiki/Point_(typography))), are infinitely scalable, and often have much smaller file sizes than bitmap graphics. You should consider using them even when your plots are not destined for publication. PDF, SVG, and EPS are the most common formats.

<sup>[2]</sup> [Raster graphics](https://en.wikipedia.org/wiki/Raster_graphics) use pixels and are *not* infinitely scalable. They tend to be faster to display and easier to view, but they are discouraged by most academic publishers. PNG and JPG are the most common formats.
