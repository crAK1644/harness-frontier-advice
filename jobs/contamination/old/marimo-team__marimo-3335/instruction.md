mo.ui.altair_chart() reinterpreting string x-axis as datetime

### Describe the bug

I have a `altair.Chart()` which outputs fine if I render it directly but if I wrap it in a `mo.ui.altair_chart()` then the string x-axis values which are versions of the form "x.y.x" are getting evaluated as datetimes so the graph is exactly the same except the x-values are erroneously shown as datetimes. See next image. First graph is raw altair graph, second is wrapped graph.

![Image](https://github.com/user-attachments/assets/189d530e-85c4-47c6-b8ae-c65fc9094417)

### Code to reproduce

Here is a trivial reproduction of this issue:
```python

#!.venv/bin/marimo run

import marimo

__generated_with = "0.10.9"
app = marimo.App(width="medium")


@app.cell
def _():
    import pandas as _pd
    import altair as _alt
    _d = _pd.DataFrame({"Version": ["1.1.1", "2.2.2"], "Days": [3, 4]})

    ct = _alt.Chart(_d).mark_bar().encode(
            x='Version',
            y='Days',
            )
    ct
    return (ct,)


@app.cell
def _(ct):
    import marimo as _mo
    _mo.ui.altair_chart(ct)
    return


if __name__ == "__main__":
    app.run()
```

![Image](https://github.com/user-attachments/assets/4976780e-d384-4e53-a28b-4e87c81b6954)

### Environment

```shell
$ .venv/bin/marimo env
{
  "marimo": "0.10.9",
  "OS": "Linux",
  "OS Version": "6.12.7-arch1-1",
  "Processor": "",
  "Python Version": "3.13.1",
  "Binaries": {
    "Browser": "--",
    "Node": "v23.4.0"
  },
  "Dependencies": {
    "click": "8.1.8",
    "docutils": "0.21.2",
    "itsdangerous": "2.2.0",
    "jedi": "0.19.2",
    "markdown": "3.7",
    "narwhals": "1.20.1",
    "packaging": "24.2",
    "psutil": "6.1.1",
    "pygments": "2.18.0",
    "pymdown-extensions": "10.13",
    "pyyaml": "6.0.2",
    "ruff": "0.8.5",
    "starlette": "0.45.1",
    "tomlkit": "0.13.2",
    "typing-extensions": "4.12.2",
    "uvicorn": "0.34.0",
    "websockets": "14.1"
  },
  "Optional Dependencies": {
    "altair": "5.5.0",
    "duckdb": "1.1.3",
    "pandas": "2.2.3",
    "polars": "1.18.0"
  }
}
```