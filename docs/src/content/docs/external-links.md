---
title: "External links"
description: "Related scientific Python packages, colormap libraries, and palette design tools."
section: "Reference"
order: 230
---
This page contains links to related external projects.

## Python packages

The following packages inspired UltraPlot, are required or optional dependencies of UltraPlot, or are distributed with UltraPlot:

* [matplotlib](https://matplotlib.org) - The powerful data visualization package we all know and love.
* [xarray](http://xarray.pydata.org/en/stable/api.html) - A package for working with annotated ND numpy arrays. If you haven't heard of it and you work with NetCDF files, it will change your life.
* [pandas](https://pandas.pydata.org) - A package that turns spreadsheets and tables into annotated 2D numpy arrays. Invaluable for many types of datasets.
* [pint](https://github.com/hgrecco/pint) - A package for tracking and converting between physical units during mathematical operations and when plotting in matplotlib axes.
* [cartopy](https://cartopy.readthedocs.io/stable/) - A package for plotting geographic and geophysical data in matplotlib. Includes a suite of different map projections.
* [basemap](https://github.com/matplotlib/basemap) - The original cartographic plotting package. Basemap is less closely integrated with matplotlib than cartopy but still quite popular. As of 2020 it is no longer actively maintained.
* [seaborn](https://seaborn.pydata.org) - A statistical data visualization package. Seaborn is based on matplotlib but its interface is mostly separate from matplotlib. It is not generally suitable for geophysical data.
* [hsluv-python](https://github.com/hsluv/hsluv-python/blob/master/hsluv.py) - A python implementation of [HSLuv](https://www.hsluv.org) used for the hue, saturation, luminance math required by [`PerceptualColormap`](/api/ultraplot.colors.PerceptualColormap).
* [TeX Gyre](https://ctan.org/pkg/tex-gyre?lang=en) - An open source re-implementation of popular fonts like [Helvetica](https://en.wikipedia.org/wiki/Helvetica) and [Century](https://en.wikipedia.org/wiki/Century_type_family). These are distributed with UltraPlot and used for its default font families.
* [Fira Math](https://en.wikipedia.org/wiki/Century_type_family) - An open source sans-serif font with a zillion glyphs for mathematical symbols. This is distributed with UltraPlot as a viable alternative to [DejaVu Sans](https://en.wikipedia.org/wiki/DejaVu_fonts).

## Downloadable colormaps

The following colormap repositories are imported and registered by UltraPlot.

* [Color Brewer](http://colorbrewer2.org/#type=sequential&scheme=BuGn&n=3) - The O.G. perceptually uniform colormap distribution. These are included with matplotlib by default.
* [cmOcean](https://matplotlib.org/cmocean/) - Perceptually uniform colormaps designed for oceanography, but suitable for plenty of other applications.
* [SciVisColor](https://sciviscolor.org/) - Science-focused colormaps created by the viz team at UT Austin. Provides tools for concatenating colormaps, suitable for complex datasets with funky distributions.
* [Fabio Crameri](http://www.fabiocrameri.ch/colourmaps.php) - Perceptually uniform colormaps for geoscientists. These maps have unusual and interesting color transitions.

## Tools for making new colormaps

Use these resources to make colormaps from scratch. Then import them into UltraPlot by adding files to the `.UltraPlot/cmaps` folder (see [this section](/guides/colormaps#downloading-colormaps) for details).

* [The UltraPlot API](https://ultraplot.readthedocs.io/en/latest/colormaps.html#Making-new-colormaps) - Namely, the [`ContinuousColormap`](/api/ultraplot.colors.ContinuousColormap) class and [`Colormap`](/api/ultraplot.constructor.Colormap) constructor function.
* [HCL Wizard](http://hclwizard.org:64230/hclwizard/) - An advanced interface for designing perceptually uniform colormaps, with example plots, channel plots, and lots of sliders.
* [SciVisColor](https://sciviscolor.org/home/colormoves/) - An advanced interface for concatenating segments from a suite of colormap presets. Useful for datasets with complex statistical distributions.
* [CCC-tool](http://vrl.cs.brown.edu/color) - An advanced interface for designing, analyzing, and concatenating colormaps, leaning on the [SciViscolor](https://sciviscolor.org/home/colormoves/) presets.
* [HCL Picker](http://tristen.ca/hcl-picker/#/hlc/6/1/15534C/E2E062) - A simple interface for taking cross-sections of the HCL colorspace. Resembles the examples [shown here](/guides/colormaps#perceptually-uniform-colormaps).
* [Chroma.js](https://gka.github.io/palettes/) - A simple interface for Bezier interpolating between lists of colors, with adjustable hue, chroma, and luminance channels.

## Tools for making new color cycles

Use these resources to make color cycles from scratch. Then import them into UltraPlot by adding files to the `.UltraPlot/cycles` folder (see [this section](/guides/cycles#downloading-color-cycles) for details).

* [The UltraPlot API](https://ultraplot.readthedocs.io/en/latest/cycles.html#Making-new-color-cycles) - Namely, the [`DiscreteColormap`](/api/ultraplot.colors.DiscreteColormap) class and [`Cycle`](/api/ultraplot.constructor.Cycle) constructor function.
* [i want hue](http://medialab.github.io/iwanthue/) - An advanced interface for generating perceptually distinct color sets with options for restricting the hue, chroma, and luminance ranges.
* [Color Cycle Picker](https://colorcyclepicker.mpetroff.net/) - An advanced interface for generating perceptually distinct color sets based on seed colors, with colorblind-friendliness measures included.
* [Colorgorical](http://vrl.cs.brown.edu/color) - An advanced interface for making perceptually distinct colors sets with both seed color and channel restriction options.
* [Adobe Color](https://color.adobe.com/explore) - A simple interface for selecting color sets derived from sample images, including an option to upload images and a searchable image database.
* [Color Hunt](https://colorhunt.co/) - A simple interface for selecting preset color sets voted on by users and grouped into stylistic categories like "summer" and "winter".
* [Coolors](https://coolors.co/) - A simple interface for building randomly-generated aesthetically-pleasing color sets that are not necessarily uniformly perceptually distinct.
* [Color Drop](https://colordrop.io/) - A simple interface for selecting preset color sets voted on by users.
