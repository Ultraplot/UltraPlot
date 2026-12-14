.. _mcp_install:

Code Mode MCP server
====================

UltraPlot includes a **Code Mode** Model Context Protocol (MCP) server that
replaces single-purpose tools with two composable tools:

* ``search(query="", category="all", limit=10)`` — discover the Code Mode Python
  SDK (``api``), documentation and examples, release notes, live API symbols,
  ``rc`` settings, keyword aliases, colormaps, cycles, colors, projections,
  scales, locators, formatters, and normalizers.
* ``execute(code, timeout=15.0, include_images=False)`` — run short Python
  scripts inside an isolated, network-disabled sandbox subprocess with ``api``,
  ``uplt`` (``ultraplot``), ``np`` (``numpy``), and ``plt`` (Matplotlib ``Agg``)
  pre-bound. Combine multiple lookups in a single turn or execute and validate
  live UltraPlot figures with structured diagnostics (and optional PNG/SVG output).

Available ``api`` helpers inside ``execute``
--------------------------------------------

* **Docs & release notes:** ``api.search_docs``, ``api.read_doc``,
  ``api.list_docs``, ``api.search_release_notes``
* **Live API & source:** ``api.get_api``, ``api.get_source``,
  ``api.list_symbols``
* **Configuration & registries:** ``api.rc_info``, ``api.aliases``,
  ``api.list_colormaps``, ``api.list_colors``, ``api.list_projections``,
  ``api.list_scales``, ``api.list_locators``, ``api.list_formatters``,
  ``api.list_norms``
* **Live plot validation:** ``api.inspect_figures``, ``api.render_figure``

Run directly with uvx
---------------------

With `uv <https://docs.astral.sh/uv/getting-started/installation/>`__ installed,
your MCP client can launch the server with ``uvx``. uv installs the package and
its dependencies in an isolated environment automatically, so you do not need
to create a virtual environment or install UltraPlot separately.

.. code-block:: bash

   uvx --from 'ultraplot[mcp]' ultraplot-mcp

For clients that use an ``mcpServers`` configuration, add:

.. code-block:: json

   {
     "mcpServers": {
       "ultraplot": {
         "command": "uvx",
         "args": ["--from", "ultraplot[mcp]", "ultraplot-mcp"]
       }
     }
   }

The client starts the server when needed and communicates with it over stdio.
Both ``ultraplot-mcp`` and ``ultraplot-codemode`` (and optional extras
``ultraplot[mcp]`` / ``ultraplot[codemode]``) launch the same Code Mode server.

Install persistently with uv
----------------------------

Alternatively, keep the executable on your ``PATH`` by installing it as a uv
tool:

.. code-block:: bash

   uv tool install 'ultraplot[mcp]'
   ultraplot-mcp --help

Then configure your client to launch ``ultraplot-mcp`` with no arguments.
If uv reports that its executable directory is missing from ``PATH``, run
``uv tool update-shell`` and restart your shell.

Install from a checkout
-----------------------

From a checkout, install the optional ``mcp`` extra in the Python environment
you want the server to use:

.. code-block:: bash

   pip install -e '.[mcp]'

Connect an MCP client or run from the CLI
-----------------------------------------

After installing persistently with uv or pip, register the server with an
installed Codex CLI:

.. code-block:: bash

   ultraplot-mcp install codex

Restart Codex after registration. You can also test Code Mode directly from
the command line:

.. code-block:: bash

   ultraplot-mcp search "shared colorbar"
   ultraplot-mcp execute "api.get_api('subplots')['signature']"
   ultraplot-mcp execute "fig, ax = uplt.subplots(); ax.plot([0, 1], [0, 1]); ax.format(title='Demo')"

For other MCP clients, configure a stdio server with ``ultraplot-mcp`` (or
``ultraplot-codemode``) as the command and no arguments. Use the executable's
absolute path if the client does not inherit your Python environment's ``PATH``.

Documentation helpers read the checkout's ``docs`` directory. If documentation
lives elsewhere, set ``ULTRAPLOT_CODEMODE_DOCS`` (or ``ULTRAPLOT_MCP_DOCS``) to
its absolute path in the MCP client's server environment. API, registry, and
plot-execution helpers always operate against the installed UltraPlot version.
