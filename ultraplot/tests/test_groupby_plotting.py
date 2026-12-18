"""
Tests for DataFrame and array group splitting via ``hue`` / ``groupby`` / ``by``.
"""

import numpy as np
import pytest

import ultraplot as uplt
from ultraplot.internals.warnings import UltraPlotWarning


def _sample_df():
    pd = pytest.importorskip("pandas")
    return pd.DataFrame(
        {
            "x": [1, 2, 3, 1, 2, 3, 1, 2, 3],
            "y": [10.0, 12.0, 11.0, 20.0, 22.0, 25.0, 15.0, 14.0, 18.0],
            "y_low": [8.0, 10.0, 9.0, 18.0, 20.0, 23.0, 13.0, 12.0, 16.0],
            "city": ["AMS", "AMS", "AMS", "BER", "BER", "BER", "PAR", "PAR", "PAR"],
            "kind": ["A", "A", "A", "A", "A", "A", "B", "B", "B"],
        }
    )


@pytest.mark.parametrize("kwarg", ["hue", "groupby", "by"])
def test_plot_groupby_aliases_and_legend(kwarg):
    df = _sample_df()
    fig, ax = uplt.subplots()
    lines = ax.plot(df, x="x", y="y", legend="ul", cycle="viridis", **{kwarg: "city"})
    fig.canvas.draw()

    assert len(lines) == 3
    assert [line.get_label() for line in lines] == ["AMS", "BER", "PAR"]
    assert len({line.get_color() for line in lines}) == 3
    leg = ax.get_legend()
    assert leg is not None
    assert leg.get_title().get_text() == "city"
    assert [t.get_text() for t in leg.get_texts()] == ["AMS", "BER", "PAR"]
    uplt.close(fig)


def test_scatter_groupby_keyword_data_and_cycle():
    df = _sample_df()
    fig, ax = uplt.subplots()
    sc = ax.scatter(data=df, x="x", y="y", hue="city", cycle="viridis", legend="ul")
    fig.canvas.draw()

    assert len(sc) == 3
    assert [s.get_label() for s in sc] == ["AMS", "BER", "PAR"]
    colors = {tuple(np.round(s.get_facecolors()[0], 3)) for s in sc}
    assert len(colors) == 3
    uplt.close(fig)


def test_bar_and_barh_grouped_pivot():
    df = _sample_df()
    fig, axs = uplt.subplots(ncols=2, share=False)

    bars = axs[0].bar(df, x="x", height="y", hue="city", legend="ul")
    bh = axs[1].barh(df, y="x", height="y", groupby="city")
    fig.canvas.draw()

    assert len(bars) == 3
    assert [b.get_label() for b in bars] == ["AMS", "BER", "PAR"]
    assert axs[0].get_ylabel() == "y"

    assert len(bh) == 3
    assert [b.get_label() for b in bh] == ["AMS", "BER", "PAR"]
    assert axs[1].get_xlabel() == "y"
    uplt.close(fig)


def test_hist_boxplot_violinplot_ragged_groups():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame(
        {
            "score": [1.0, 2.0, 3.0, 4.0, 10.0, 12.0, 15.0],
            "group": ["G1", "G1", "G1", "G1", "G2", "G2", "G2"],
        }
    )
    fig, axs = uplt.subplots(ncols=3, share=False)

    counts, _edges, _patches = axs[0].hist(df, x="score", hue="group", legend="ul")
    axs[1].boxplot(df, y="score", by="group")
    axs[2].violinplot(df, y="score", groupby="group")
    fig.canvas.draw()

    assert len(counts) == 2
    assert counts[0].sum() == 4
    assert counts[1].sum() == 3
    assert [t.get_text() for t in axs[0].get_legend().get_texts()] == ["G1", "G2"]
    assert axs[0].get_xlabel() == "score"

    assert axs[1].get_xlabel() == "group"
    assert axs[1].get_ylabel() == "score"
    assert axs[2].get_xlabel() == "group"
    assert axs[2].get_ylabel() == "score"
    uplt.close(fig)


def test_multi_column_groupby_and_fill_between():
    df = _sample_df()
    fig, axs = uplt.subplots(ncols=2, share=False)

    lines = axs[0].plot(df, x="x", y="y", groupby=["city", "kind"])
    fb = axs[1].fill_between(df, x="x", y1="y_low", y2="y", hue="city", alpha=0.3)

    assert [line.get_label() for line in lines] == ["AMS, A", "BER, A", "PAR, B"]
    assert [poly.get_label() for poly in fb] == ["AMS", "BER", "PAR"]
    uplt.close(fig)


def test_array_hue_without_dataframe():
    x = np.array([1.0, 2.0, 1.0, 2.0])
    y = np.array([3.0, 4.0, 5.0, 6.0])
    groups = np.array(["left", "left", "right", "right"])

    fig, ax = uplt.subplots()
    sc = ax.scatter(x, y, hue=groups, legend="ul")
    fig.canvas.draw()

    assert len(sc) == 2
    assert [s.get_label() for s in sc] == ["left", "right"]
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["left", "right"]
    uplt.close(fig)


def test_groupby_error_and_conflict_handling():
    df = _sample_df()
    fig, ax = uplt.subplots()

    with pytest.raises(KeyError, match="not found in DataFrame"):
        ax.plot(df, x="x", y="y", hue="missing_col")

    with pytest.raises(ValueError, match="requires a DataFrame"):
        ax.plot([1, 2], [3, 4], hue="city")

    with pytest.raises(TypeError, match="requires a pandas DataFrame"):
        ax.plot(data={"x": [1, 2], "y": [3, 4], "g": ["a", "b"]}, x="x", y="y", hue="g")

    with pytest.warns(UltraPlotWarning, match="conflicting or duplicate"):
        lines = ax.plot(df, x="x", y="y", hue="city", by="kind")
    assert [line.get_label() for line in lines] == ["AMS", "BER", "PAR"]
    uplt.close(fig)


def test_xarray_dataarray_and_dataset_groupby():
    xr = pytest.importorskip("xarray")

    t = np.array([1.0, 2.0, 3.0])
    da = xr.DataArray(
        np.array([[10.0, 12.0, 11.0], [20.0, 22.0, 25.0]]),
        dims=("city", "time"),
        coords={"city": ["AMS", "BER"], "time": t},
        name="temp",
    )
    ds = xr.Dataset({"temp": da})

    fig, axs = uplt.subplots(ncols=2, share=False)

    # DataArray with dims ("city", "time") transposed to ("time", "city")
    lines_da = axs[0].plot(da, x="time", hue="city", legend="ul")
    # Dataset split along dimension "city"
    lines_ds = axs[1].plot(ds, x="time", y="temp", groupby="city", legend="ul")
    fig.canvas.draw()

    assert [line.get_label() for line in lines_da] == ["AMS", "BER"]
    assert np.allclose(lines_da[0].get_xdata(), t)
    assert [line.get_label() for line in lines_ds] == ["AMS", "BER"]
    assert np.allclose(lines_ds[0].get_xdata(), t)
    uplt.close(fig)


def test_xarray_groupby_dispatch_without_xarray(monkeypatch):
    """
    Exercise DataArray and Dataset groupby dispatch via lightweight stand-ins
    so the logic is verified even when xarray is not installed.
    """
    import sys
    import types

    from ultraplot.internals import inputs

    class FakeDataArray:
        def __init__(self, values, dims, coords=None, name=None):
            self.values = np.asarray(values)
            self.data = self.values
            self.dims = tuple(dims)
            self.coords = coords or {}
            self.name = name
            self.ndim = self.values.ndim
            self.shape = self.values.shape

        def __len__(self):
            return self.shape[0]

        def __getitem__(self, key):
            return FakeDataArray(
                self.values[key], dims=self.dims, coords=self.coords, name=self.name
            )

        def transpose(self, *dims):
            axes = [self.dims.index(d) for d in dims]
            return FakeDataArray(
                np.transpose(self.values, axes),
                dims=dims,
                coords=self.coords,
                name=self.name,
            )

    class FakeDataset:
        def __init__(self, data_vars, coords=None):
            self.data_vars = dict(data_vars)
            self.coords = dict(coords or {})
            self.variables = {**self.coords, **self.data_vars}
            dims = {}
            for arr in self.variables.values():
                for d, s in zip(arr.dims, arr.shape):
                    dims[d] = s
            self.dims = tuple(dims)
            self.sizes = dims

        def __getitem__(self, key):
            return self.variables[key]

        def sel(self, indexers):
            dim, val = next(iter(indexers.items()))
            idx = list(self.coords[dim].values).index(val)
            new_vars = {}
            for k, arr in self.data_vars.items():
                if dim in arr.dims:
                    axis = arr.dims.index(dim)
                    sliced = np.take(arr.values, idx, axis=axis)
                    new_dims = tuple(d for d in arr.dims if d != dim)
                    new_vars[k] = FakeDataArray(sliced, dims=new_dims, name=arr.name)
                else:
                    new_vars[k] = arr
            new_coords = {k: v for k, v in self.coords.items() if k != dim}
            return FakeDataset(new_vars, new_coords)

    fake_xr = types.SimpleNamespace(DataArray=FakeDataArray, Dataset=FakeDataset)
    monkeypatch.setitem(sys.modules, "xarray", fake_xr)
    inputs._load_objects()

    calls = []

    class DummyAxes:
        _name = "cartesian"

        @inputs._preprocess_or_redirect("x", "y")
        def plot(self, x, y, **kwargs):
            calls.append((x, y, kwargs))
            return object()

    t = FakeDataArray([1.0, 2.0, 3.0], dims=("time",), name="time")
    cities = FakeDataArray(["AMS", "BER"], dims=("city",), name="city")
    da = FakeDataArray(
        [[10.0, 12.0, 11.0], [20.0, 22.0, 25.0]],
        dims=("city", "time"),
        coords={"city": cities, "time": t},
        name="temp",
    )
    ds = FakeDataset({"temp": da}, coords={"city": cities, "time": t})

    ax = DummyAxes()
    ax.plot(da, x="time", hue="city")
    assert len(calls) == 1
    assert calls[0][0].dims == ("time", "city")

    calls.clear()
    ax.plot(ds, x="time", y="temp", groupby="city")
    assert len(calls) == 2
    assert [c[2]["label"] for c in calls] == ["AMS", "BER"]
    assert np.allclose(calls[0][1].values, [10.0, 12.0, 11.0])
    assert np.allclose(calls[1][1].values, [20.0, 22.0, 25.0])

    # 1D DataArray slicing preserves FakeDataArray type instead of degrading to ndarray
    calls.clear()
    ax.plot(
        t, FakeDataArray([5.0, 6.0, 7.0], dims=("time",), name="v"), hue=["A", "A", "B"]
    )
    assert len(calls) == 2
    assert isinstance(calls[0][0], FakeDataArray)
    assert isinstance(calls[0][1], FakeDataArray)
