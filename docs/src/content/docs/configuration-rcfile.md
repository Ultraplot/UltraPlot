---
title: "The ultraplotrc file"
description: "Persistent configuration via ultraplotrc."
section: "Hidden"
order: 999
---

<span id="ug_ultraplotrc"></span>
# The ultraplotrc file

When you import UltraPlot for the first time, a `ultraplotrc` file is generated with all lines commented out. This file is just like matplotlibrc, except it controls both matplotlib *and* UltraPlot settings. The syntax is essentially the same as matplotlibrc, and the file path is very similar to matplotlibrc. On most platforms it is found in `~/.UltraPlot/ultraplotrc`, but a loose hidden file in the home directory named `~/.ultraplotrc` is also allowed (use [`user_file`](/api/ultraplot.config.Configurator#user_file) to print the path). To update this file after a version change, simply remove it and restart your python session.

To change the global [`rc`](/api/ultraplot.config.rc) settings, edit and uncomment the lines in the `ultraplotrc` file. To change the settings for a specific project, place a file named either `.ultraplotrc` or `ultraplotrc` in the same directory as your python session, or in an arbitrary parent directory. To generate a `ultraplotrc` file containing the settings you have changed during a python session, use [`save`](/api/ultraplot.config.Configurator#save) (use [`changed`](/api/ultraplot.config.Configurator#changed) to preview a dictionary of the changed settings). To explicitly load a `ultraplotrc` file, use `load`.

As an example, a `ultraplotrc` file containing the default settings is shown below.
