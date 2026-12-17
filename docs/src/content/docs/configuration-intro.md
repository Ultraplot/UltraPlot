---
title: "Configuring UltraPlot"
description: "Global and local configuration via uplt.rc, meta-settings, searchable rc table, and ultraplotrc files."
section: "Advanced guides"
order: 155
---
## Overview

A dictionary-like object named [`rc`](/api/ultraplot.config.rc), belonging to the [`Configurator`](/api/ultraplot.config.Configurator) class, is created when you import UltraPlot. This is your one-stop shop for working with [matplotlib settings](https://matplotlib.org/stable/tutorials/introductory/customizing.html) stored in [`rc_matplotlib`](/api/ultraplot.config.rc_matplotlib) (our name for the [`rcParams`](https://matplotlib.org/stable/api/matplotlib_configuration_api.html#matplotlib.rcParams) dictionary) and [ultraplot settings](/configuration#ultraplot-settings) stored in [`rc_ultraplot`](/api/ultraplot.config.rc_ultraplot).

To change global settings on-the-fly, simply update [`rc`](/api/ultraplot.config.rc) using either dot notation or as you would any other dictionary:

```python
import ultraplot as uplt
uplt.rc.name = value
uplt.rc['name'] = value
uplt.rc.update(name1=value1, name2=value2)
uplt.rc.update({'name1': value1, 'name2': value2})
```

To apply settings to a particular axes or figure, pass the setting to [`format`](/api/ultraplot.axes.Axes#format) or [`format`](/api/ultraplot.figure.Figure#format):

```python
import ultraplot as uplt
fig, ax = uplt.subplots()
ax.format(name1=value1, name2=value2)
ax.format(rc_kw={'name1': value1, 'name2': value2})
```

To temporarily modify settings for particular figure(s), pass the setting to the [`context`](/api/ultraplot.config.Configurator#context) command:

```python
import ultraplot as uplt
with uplt.rc.context(name1=value1, name2=value2):
    fig, ax = uplt.subplots()
with uplt.rc.context({'name1': value1, 'name2': value2}):
    fig, ax = uplt.subplots()
```

In all of these examples, if the setting name contains dots, you can simply omit the dots. For example, to change the [`rc['title.loc']`](/configuration#rc-title-loc) property, the following approaches are valid:

```python
import ultraplot as uplt
# Apply globally
uplt.rc.titleloc = value
uplt.rc.update(titleloc=value)
# Apply locally
fig, ax = uplt.subplots()
ax.format(titleloc=value)
```

<span id="ug_rcmatplotlib"></span>
## Matplotlib settings

Matplotlib settings are natively stored in the [`rcParams`](https://matplotlib.org/stable/api/matplotlib_configuration_api.html#matplotlib.rcParams) dictionary. UltraPlot makes this dictionary available in the top-level namespace as [`rc_matplotlib`](/api/ultraplot.config.rc_matplotlib). All matplotlib settings can also be changed with [`rc`](/api/ultraplot.config.rc). Details on the matplotlib settings can be found on [this page](https://matplotlib.org/stable/tutorials/introductory/customizing.html).

<span id="rc_UltraPlot"></span>
<span id="ug_rcUltraPlot"></span>
## UltraPlot settings

UltraPlot settings are natively stored in the [`rc_ultraplot`](/api/ultraplot.config.rc_ultraplot) dictionary. They should almost always be changed with [`rc`](/api/ultraplot.config.rc) rather than [`rc_ultraplot`](/api/ultraplot.config.rc_ultraplot) to ensure that [meta-settings](/configuration#meta-settings) are synced. These settings are not found in [`rcParams`](https://matplotlib.org/stable/api/matplotlib_configuration_api.html#matplotlib.rcParams) -- they either control UltraPlot-managed features (e.g., a-b-c labels and geographic gridlines) or they represent existing matplotlib settings with more clear or succinct names. Here's a broad overview of the new settings:

* The `subplots` category includes settings that control the default subplot layout and padding.
* The `navigation` category controls temporary lower-detail previews during interactive panning and 3D rotation. Set [`rc['navigation.preview']`](/configuration#rc-navigation-preview) to `False` when exact fidelity is preferred during mouse gestures. This setting does not affect ordinary draws, animations, or saved figures.
* The `geo` category contains settings related to geographic plotting, including the geographic backend, gridline label settings, and map bound settings.
* The `abc`, `title`, and `label` categories control a-b-c labels, axes titles, and axis labels. The latter two replace `axes.title` and `axes.label`.
* The `suptitle`, `leftlabel`, `toplabel`, `rightlabel`, and `bottomlabel` categories control the figure titles and subplot row and column labels.
* The `formatter` category supersedes matplotlib's `axes.formatter` and includes settings that control the [`AutoFormatter`](/api/ultraplot.ticker.AutoFormatter) behavior.
* The `cmap` category supersedes matplotlib's `image` and includes settings relevant to colormaps and the [`DiscreteNorm`](/api/ultraplot.colors.DiscreteNorm) normalizer.
* The `tick` category supersedes matplotlib's `xtick` and `ytick` to simultaneously control *x* and *y* axis tick and tick label settings.
* The matplotlib `grid` category includes new settings that control the meridian and parallel gridlines and gridline labels managed by [`GeoAxes`](/api/ultraplot.axes.GeoAxes).
* The `gridminor` category optionally controls minor gridlines separately from major gridlines.
* The `land`, `ocean`, `rivers`, `lakes`, `borders`, and `innerborders` categories control geographic content managed by [`GeoAxes`](/api/ultraplot.axes.GeoAxes).

<span id="ug_rcmeta"></span>
## Meta-settings

Some UltraPlot settings may be more accurately described as "meta-settings", as they change several matplotlib and UltraPlot settings at once (note that settings are only synced when they are changed on the [`rc`](/api/ultraplot.config.rc) object rather than the [`rc_ultraplot`](/api/ultraplot.config.rc_ultraplot) and [`rc_matplotlib`](/api/ultraplot.config.rc_matplotlib) dictionaries). Here's a broad overview of the "meta-settings":

* Setting [`rc['font.small']`](/configuration#rc-font-small) (or, equivalently, [`rc.fontsmall`](/configuration#rc-font-small)) changes the [`rc['tick.labelsize']`](/configuration#rc-tick-labelsize), [`rc['grid.labelsize']`](/configuration#rc-grid-labelsize), [`rc['legend.fontsize']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=legend.fontsize#the-matplotlibrc-file), and [`rc['axes.labelsize']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=axes.labelsize#the-matplotlibrc-file).
* Setting [`rc['font.large']`](/configuration#rc-font-large) (or, equivalently, [`rc.fontlarge`](/configuration#rc-font-large)) changes the [`rc['abc.size']`](/configuration#rc-abc-size), [`rc['title.size']`](/configuration#rc-title-size), [`rc['suptitle.size']`](/configuration#rc-suptitle-size), [`rc['leftlabel.size']`](/configuration#rc-leftlabel-size), [`rc['toplabel.size']`](/configuration#rc-toplabel-size), [`rc['rightlabel.size']`](/configuration#rc-rightlabel-size) [`rc['bottomlabel.size']`](/configuration#rc-bottomlabel-size).
* Setting [`rc['meta.color']`](/configuration#rc-meta-color) changes the [`rc['axes.edgecolor']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=axes.edgecolor#the-matplotlibrc-file), [`rc['axes.labelcolor']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=axes.labelcolor#the-matplotlibrc-file) [`rc['tick.labelcolor']`](/configuration#rc-tick-labelcolor), [`rc['hatch.color']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=hatch.color#the-matplotlibrc-file), [`rc['xtick.color']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=xtick.color#the-matplotlibrc-file), and [`rc['ytick.color']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=ytick.color#the-matplotlibrc-file) .
* Setting [`rc['meta.width']`](/configuration#rc-meta-width) changes the [`rc['axes.linewidth']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=axes.linewidth#the-matplotlibrc-file) and the major and minor tickline widths [`rc['xtick.major.width']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=xtick.major.width#the-matplotlibrc-file), [`rc['ytick.major.width']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=ytick.major.width#the-matplotlibrc-file), [`rc['xtick.minor.width']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=xtick.minor.width#the-matplotlibrc-file), and [`rc['ytick.minor.width']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=ytick.minor.width#the-matplotlibrc-file). The minor tickline widths are scaled by [`rc['tick.widthratio']`](/configuration#rc-tick-widthratio) (or, equivalently, [`rc.tickwidthratio`](/configuration#rc-tick-widthratio)).
* Setting [`rc['tick.len']`](/configuration#rc-tick-len) (or, equivalently, [`rc.ticklen`](/configuration#rc-tick-len)) changes the major and minor tickline lengths [`rc['xtick.major.size']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=xtick.major.size#the-matplotlibrc-file), [`rc['ytick.major.size']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=ytick.major.size#the-matplotlibrc-file), [`rc['xtick.minor.size']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=xtick.minor.size#the-matplotlibrc-file), and [`rc['ytick.minor.size']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=ytick.minor.size#the-matplotlibrc-file). The minor tickline lengths are scaled by [`rc['tick.lenratio']`](/configuration#rc-tick-lenratio) (or, equivalently, [`rc.ticklenratio`](/configuration#rc-tick-lenratio)).
* Setting [`rc['grid.color']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=grid.color#the-matplotlibrc-file), [`rc['grid.linewidth']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=grid.linewidth#the-matplotlibrc-file), [`rc['grid.linestyle']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=grid.linestyle#the-matplotlibrc-file), or [`rc['grid.alpha']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=grid.alpha#the-matplotlibrc-file) also changes the corresponding `gridminor` settings. Any distinct `gridminor` settings must be applied after `grid` settings.
* Setting [`rc['grid.linewidth']`](https://matplotlib.org/stable/users/explain/customizing.html?highlight=grid.linewidth#the-matplotlibrc-file) changes the major and minor gridline widths. The minor gridline widths are scaled by [`rc['grid.widthratio']`](/configuration#rc-grid-widthratio) (or, equivalently, [`rc.gridwidthratio`](/configuration#rc-grid-widthratio)).
* Setting [`rc['title.border']`](/configuration#rc-title-border) or [`rc['abc.border']`](/configuration#rc-abc-border) to `True` automatically sets [`rc['title.bbox']`](/configuration#rc-title-bbox) or [`rc['abc.bbox']`](/configuration#rc-abc-bbox) to `False`, and vice versa.

<span id="font_table"></span>
## Relative font size table

When a setting accepts a *relative font size* string, these values are available. The `'med'`, `'med-small'`, and `'med-large'` aliases are added by UltraPlot.

| Size | Scale |
| --- | --- |
| `'xx-small'` | 0.579 |
| `'x-small'` | 0.694 |
| `'small'`, `'smaller'` | 0.833 |
| `'med-small'` | 0.9 |
| `'med'`, `'medium'` | 1.0 |
| `'med-large'` | 1.1 |
| `'large'`, `'larger'` | 1.2 |
| `'x-large'` | 1.440 |
| `'xx-large'` | 1.728 |
