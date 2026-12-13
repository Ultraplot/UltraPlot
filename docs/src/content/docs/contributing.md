---
title: "How to contribute?"
description: "Guidelines for bug reports, feature requests, tests, documentation, and pull requests."
section: "Reference"
order: 250
---
Contributions of any size are greatly appreciated! You can make a significant impact on UltraPlot by just using it and reporting [issues](https://github.com/ultraplot/ultraplot/issues).

The following sections cover some general guidelines regarding UltraPlot development for new contributors. Feel free to suggest improvements or changes to this workflow.

<span id="contrib_features"></span>
## Feature requests

We are eager to hear your requests for new features and suggestions regarding the current API. You can submit these as [issues](https://github.com/ultraplot/ultraplot/issues/new) on Github. Please make sure to explain in detail how the feature should work and keep the scope as narrow as possible. This will make it easier to implement in small pull requests.

If you are feeling inspired, feel free to add the feature yourself and submit a pull request!

<span id="contrib_bugs"></span>
## Report bugs

Bugs should be reported using the Github [issues](https://github.com/ultraplot/ultraplot/issues) page. When reporting a bug, please follow the template message and include copy-pasteable code that reproduces the issue. This is critical for contributors to fix the bug quickly.

If you can figure out how to fix the bug yourself, feel free to submit a pull request.

<span id="contrib_tests"></span>
## Write tests

Most modern python packages have `test_*.py` scripts that are run by `pytest` via continuous integration whenever commits are pushed to the repository. Currently, UltraPlot's automated checks focus on the examples that appear on the website User Guide, and `Casper van Elteren <https://github.com/cvanelteren>` runs additional tests manually. This approach leaves out many use cases and leaves the project more vulnerable to bugs. Improving ultraplot's continuous integration using `pytest` and `pytest-mpl` is a *critical* item on our to-do list.

If you can think of a useful test for ultraplot, feel free to submit a pull request. Your test will be used in the future.

<span id="contrib_docs"></span>
## Write documentation

Documentation can always be improved. For minor changes, you can edit docstrings and documentation files directly in the GitHub web interface without using a local copy.

* The docstrings are written in [reStructuredText](http://docutils.sourceforge.net/docs/user/rst/quickref.html) with [numpydoc](https://numpydoc.readthedocs.io/en/latest/) style headers. They are embedded in the [API reference](/api) section using a [fork of sphinx-automodapi](https://github.com/lukelbd/sphinx-automodapi).
* Other sections are written using `.rst` files and `.py` files in the `docs` folder. The `.py` files are translated to python notebooks via [jupytext](https://jupytext.readthedocs.io/en/latest/) then embedded in the User Guide using [nbsphinx](https://nbsphinx.readthedocs.io/en/0.5.0/).
* The [default ReST role](https://www.sphinx-doc.org/en/master/usage/configuration.html#confval-default_role) is `py:obj`. Please include `py:obj` links whenever discussing particular functions or classes -- for example, if you are discussing the [`format`](/api/ultraplot.axes.Axes#format) method, please write `` `:func:`~ultraplot.axes.Axes.format`  ``` rather than `format`. ultraplot also uses [intersphinx](http://www.sphinx-doc.org/en/stable/ext/intersphinx.html) so you can link to external packages like matplotlib and cartopy.

To build the documentation locally, run the Python generator and Astro build:

```bash
cd docs
npm install
npm run build:all
# Or start the live development server
npm run dev
```

The built static site is written to `docs/dist/`.

<span id="contrib_lazy_loading"></span>
## Lazy Loading and Adding New Modules

UltraPlot uses a lazy loading mechanism to improve import times. This means that submodules are not imported until they are actually used. This is controlled by the `__getattr__` function in `ultraplot/__init__.py` and the `LazyLoader` helper in `ultraplot/_lazy.py`.

When adding a new submodule, make sure it is compatible with the lazy loader:

1.  **Add the module file or package:** Place your new module in `ultraplot/` as `my_module.py, or as a package directory with aninit__.py`.

2.  **Expose public names via `__all__(optional):** The lazy loader inspectsall__` in modules and packages to know which attributes to expose at the top level. If you want `uplt.MyClass` or `uplt.my_functionto resolve directly, include them inall__in your module. Ifall__` is not present, the lazy loader will still expose the module itself as `uplt.my_module`.

3.  **Add explicit exceptions when needed:** If a top-level name should map to a different module or attribute (or needs special handling), add it to `_LAZY_LOADING_EXCEPTIONS` in `ultraplot/__init__.py`. This mapping controls explicit name-to-module lookups that should override the default discovery behavior.

By following these steps, your module will integrate cleanly with the lazy loading system without requiring manual registry updates.

### Editor type information and docstrings

UltraPlot keeps reusable docstring fragments in the runtime snippet registry so the source tree stays DRY. Release wheels expand those snippets into ordinary literal Python docstrings during the build. Static analysis tools such as Pylance can therefore read complete hover documentation from an installed wheel without UltraPlot maintaining a parallel set of .pyi files.

The checked-in .py files remain the only authored representation. Editable installs continue to use runtime snippet expansion, while normal wheel installs contain the same Python implementation with the docstring literals already expanded.

After changing docstring snippets or the build expansion logic, build a wheel and verify the packaged source:

```bash
pip install --no-build-isolation .
python tools/ci/check_installed_docstrings.py
```

The installed-package check ensures registered snippet placeholders are gone from callable docstrings and that no generated stub files are shipped.

<span id="contrib_pr"></span>
## Preparing pull requests

New features and bug fixes should be addressed using pull requests. Here is a quick guide for submitting pull requests:

1. Fork the [ultraplot GitHub repository](https://github.com/ultraplot/ultraplot).  It's fine to keep "ultraplot" as the fork repository name because it will live under your account.

1. Clone your fork locally using [git](https://git-scm.com/), connect your repository to the upstream (main project), and create a branch as follows:

```bash
git clone git@github.com:YOUR_GITHUB_USERNAME/ultraplot.git
cd ultraplot
git remote add upstream git@github.com:ultraplot/ultraplot.git
git checkout -b your-branch-name main
```

If you need some help with git, follow the [quick start guide](https://git.wiki.kernel.org/index.php/QuickStart).

1. Make an editable install of ultraplot by running:

```bash
pip install -e .
```

This way `import ultraplot` imports your local copy, rather than the stable version you last downloaded from PyPI. You can `import ultraplot; print(ultraplot.__file__)` to verify your local copy has been imported.

1. Install [pre-commit](https://pre-commit.com) and its hook on the `ultraplot` repo as follows:

```bash
pip install --user pre-commit
pre-commit install
```

Afterwards `pre-commit` will run whenever you commit. [pre-commit](https://pre-commit.com/) is a framework for managing and maintaining multi-language pre-commit hooks to ensure code-style and code formatting is consistent.

1. You can now edit your local working copy as necessary. Please follow the [PEP8 style guide](https://www.python.org/dev/peps/pep-0008/). and try to generally adhere to the [black](https://black.readthedocs.io/en/stable/) subset of the PEP8 style (we may automatically enforce the "black" style in the future). When committing, `pre-commit` will modify the files as needed, or will generally be clear about what you need to do to pass the pre-commit test.

Please break your edits up into reasonably sized commits:

```bash
git commit -a -m "<commit message>"
git push -u
```

The commit messages should be short, sweet, and use the imperative mood, e.g. "Fix bug" instead of "Fixed bug".

1. If you intend to make changes or add examples to the user guide, you may want to open the `docs/*.py` files as [jupyter notebooks](https://jupyter-notebook.readthedocs.io/en/stable/). This can be done by [installing jupytext](https://jupytext.readthedocs.io/en/latest/install.html), starting a jupyter session, and opening the `.py` files from the `Files` page.

1. When you're finished, create a new changelog entry in `CHANGELOG.rst`. The entry should be entered as:

```python
* <description> (:pr:`<PR number>`) by `<author name>`_.
```

where `<description>` is the description of the PR related to the change, `<PR number>` is the pull request number, and `<author name>` is your first and last name. Make sure to add yourself to the list of authors at the end of `CHANGELOG.rst` and the list of contributors in `docs/authors.rst`. Also make sure to add the changelog entry under one of the valid `.. rubric:: <heading>` headings listed at the top of `CHANGELOG.rst`.

1. Finally, submit a pull request through the GitHub website using this data:

```python
head-fork: YOUR_GITHUB_USERNAME/ultraplot
compare: your-branch-name

base-fork: ultraplot/ultraplot
base: main
```

Note that you can create the pull request before you're finished with your feature addition or bug fix. The PR will update as you add more commits. UltraPlot developers and contributors can then review your code and offer suggestions.

<span id="contrib_ai"></span>
## AI policy

UltraPlot welcomes contributions from developers at all skill levels, including those who use AI tools as part of their workflow. To keep contributions meaningful and to help new contributors genuinely learn the codebase, we ask that you follow these guidelines.

**Good first issues must be written by humans.** Issues labelled *good first issue* are intentionally kept for people who want to get familiar with the backend. These issues should be scoped, described, and solved by a human — not generated or resolved wholesale by an AI assistant. Working through them yourself is how you build the mental model of the code that makes future contributions easier.

**AI-assisted contributions are welcome for other issues**, provided that:

* You understand and can explain every change you submit. Maintainers may ask questions during review; if you cannot answer them the PR will be closed.
* You disclose AI assistance in the PR description (a one-line note is fine).
* The code meets the same quality bar as any other contribution — correct, tested, and consistent with the existing style.

**AI must not be used to bulk-generate issues, comments, or spam.** Automated issue creation or low-effort AI-generated content will be removed and may result in being blocked from the repository.

The spirit of this policy is simple: AI is a tool, not a substitute for understanding. We want contributions that improve UltraPlot *and* grow the contributor.

<span id="contrib_release"></span>
## Release procedure

Ultraplot follows EffVer ([Effectual Versioning](https://jacobtomlinson.dev/effver/)). Changes to the version number `X.Y.Z` will reflect the effect on users: the major version `X` will be incremented for changes that require user attention (like breaking changes), the minor version `Y` will be incremented for safe feature additions, and the patch number `Z` will be incremented for changes users can safely ignore.

While version 1.0 has been released, we are still in the process of ensuring proplot is fully replaced by ultraplot as we continue development under the ultraplot name. During this transition, the versioning scheme reflects both our commitment to stable APIs and the ongoing work to complete this transition. The minor version number is incremented when changes require user attention (like deprecations or style changes), and the patch number is incremented for additions and fixes that users can safely adopt.

For now, [Casper van Elteren](https://github.com/cvanelteren) is the only one who can publish releases on PyPI, but this will change in the future. Releases should be carried out as follows:

1. Create a new branch `release-vX.Y.Z` with the version for the release.

1. Make sure to update `CHANGELOG.rst` and that all new changes are reflected in the documentation. Before tagging, sync `CITATION.cff` to the release version and date:

```bash
git add CHANGELOG.rst CITATION.cff
git commit -m 'Prepare release metadata'
```

1. Open a new pull request for this branch targeting `main`.

1. After all tests pass and the pull request has been approved, merge into `main`.

1. Get the latest version of the `main` branch:

```bash
git switch main
git pull
```

1. Tag the current commit and push to github:

```bash
git tag -a vX.Y.Z -m "Version X.Y.Z"
git push origin main --tags
```

Pushing a `vX.Y.Z` tag triggers the release workflow, which publishes the package, creates the corresponding GitHub release, and uploads the same `dist/` artifacts to Zenodo through the Zenodo deposit API.

1. After the workflow completes, confirm that the repository "Cite this repository" panel reflects `CITATION.cff`, that the release is available on TestPyPI and PyPI, and that Zenodo created a new release record.

The Zenodo release job uses `CITATION.cff` as the maintained metadata source and requires a GitHub Actions secret named `ZENODO_ACCESS_TOKEN` with the Zenodo scopes `deposit:write` and `deposit:actions`. To avoid duplicate Zenodo records, disable the repository's Zenodo GitHub auto-archiving integration once the API-based workflow is enabled.
