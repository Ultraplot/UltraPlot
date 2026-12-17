---
title: "Code Mode MCP server"
description: "Connect an assistant to UltraPlot to find plotting commands and run short Python examples."
section: "Getting started"
order: 8
---
<span id="mcp_install"></span>
UltraPlot's Model Context Protocol (MCP) server gives an assistant two tools. `search` finds documentation, examples, API signatures and plotting settings. `execute` runs a short Python script and returns its result, printed output, warnings and figure details.

If your client used the earlier six tools, refresh its tool list after updating. To check the connection, call `search()`. Use the corresponding `api` methods inside `execute` for operations such as `api.get_source("subplots")` or `api.read_doc(path)`.

## Install from a checkout

From the repository root, install the `mcp` extra and check the available commands.

```bash
python -m pip install -e '.[mcp]'
ultraplot-mcp --help
```

The `codemode` extra installs the same dependency. Both `ultraplot-mcp` and `ultraplot-codemode` start the server over standard input and output when called without arguments.

## Run directly with uvx

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, use the following command for a release that includes Code Mode.

```bash
uvx --from 'ultraplot[mcp]' ultraplot-mcp
```

For clients that use an `mcpServers` configuration, add this entry.

```json
{
  "mcpServers": {
    "ultraplot": {
      "command": "uvx",
      "args": ["--from", "ultraplot[mcp]", "ultraplot-mcp"]
    }
  }
}
```

## Install persistently with uv

For a release that includes Code Mode, use `uv tool install` to keep the executable on your `PATH`.

```bash
uv tool install 'ultraplot[mcp]'
ultraplot-mcp --help
```

## Connect an MCP client

After installing with uv or pip, configure your client to launch `ultraplot-mcp` as a stdio server with no arguments. Use the absolute path if the client does not inherit your shell's `PATH`. If you use Codex, run this command and restart Codex.

```bash
ultraplot-mcp install codex
```

Documentation and release searches use the checkout's `docs` directory. For a wheel or uvx installation, set `ULTRAPLOT_CODEMODE_DOCS` or `ULTRAPLOT_MCP_DOCS` to the absolute path of a separate checkout's `docs` directory in the server environment. API and plotting helpers use the installed UltraPlot version.

## Find a command and try it

Use `search()` to list the available `api` helpers. To narrow a search, pass a query and a category such as `docs`, `api`, `rc`, `aliases`, `colormaps` or `release_notes`. You can try the same tools from the command line.

```bash
ultraplot-mcp search "shared colorbar" --category docs --limit 3
ultraplot-mcp execute "api.get_api('subplots')['signature']"
```

Only run code you trust. Each `execute` call starts a separate Python process with a timeout. The worker restricts imports and socket creation. Use an isolated environment if you need operating system controls.

Inside `execute`, `api` provides the lookup and rendering helpers. UltraPlot, NumPy and Matplotlib's pyplot are already available as `uplt`, `np` and `plt`. This example returns the axis labels and line count alongside the plot diagnostics.

```python
fig, ax = uplt.subplot(refwidth=2.5, refheight=2.5)
x = np.linspace(0, 4, 101)
ax.plot(x, x**2)
ax.format(xlabel="Time (s)", ylabel="Distance (m)", xlocator=1, ylocator=4)
api.inspect_figures()
```

Pass `include_images=True` to `execute` to include PNGs, or call `api.render_figure(fig, fmt="svg")` inside the script for SVG output. The last expression or a variable named `result` supplies the return value. The default timeout is 15 seconds.
