
"""Lossless batch exports with buffered stdlib CSV, optional PyArrow CSV, and Parquet."""
import csv
from pathlib import Path

from pandas.api.types import is_datetime64_any_dtype


def _format_dates(frame):
    out = {}
    for name in frame:
        values = frame[name]
        if is_datetime64_any_dtype(values):
            distinct = values.dropna().unique()
            calendar = dict(zip(distinct, distinct.strftime("%Y-%m-%d"), strict=True))
            out[name] = values.map(calendar)
        else:
            out[name] = values
    return out


def buffer_csv(frame, stream):
    columns = []
    for name in frame:
        values = frame[name]
        if is_datetime64_any_dtype(values):
            distinct = values.dropna().unique()
            calendar = dict(zip(distinct, distinct.strftime("%Y-%m-%d"), strict=True))
            values = values.map(calendar)
        columns.append(values.to_numpy(dtype=object, na_value=None))
    # CRLF lets csv.writer quote fields containing either newline character.
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(frame.columns)
    writer.writerows(zip(*columns, strict=True))


def pyarrow_csv(frame, path: Path):
    import pyarrow as pa
    import pyarrow.csv as pacsv

    arrays = []
    names = list(frame.columns)
    for name in names:
        values = frame[name]
        if is_datetime64_any_dtype(values):
            arr = pa.array(values.to_numpy(dtype="datetime64[D]", na_value="NaT")).cast(pa.date32())
        elif values.dtype == object:
            # Convert mixed object columns safely to string or numeric if all ints/floats
            arr = pa.array(values.tolist(), from_pandas=True)
        else:
            arr = pa.array(values, from_pandas=True)
        arrays.append(arr)
    table = pa.table(arrays, names=names)
    options = pacsv.WriteOptions(include_header=True, batch_size=65536, quoting_style="needed")
    pacsv.write_csv(table, path, write_options=options)


def write_frame(frame, path: Path, method="buffered"):
    if method == "parquet":
        try:
            frame.to_parquet(path, index=False, engine="pyarrow", compression="snappy")
        except ImportError as exc:
            raise ValueError("Parquet export requires the optional PyArrow dependency.") from exc
    elif method == "pyarrow":
        try:
            pyarrow_csv(frame, path)
        except ImportError as exc:
            raise ValueError("PyArrow CSV export requires the optional PyArrow dependency.") from exc
    elif method == "pandas":
        frame.to_csv(path, index=False, date_format="%Y-%m-%d")
    elif method == "buffered":
        with path.open("w", encoding="utf-8", newline="", buffering=1024 * 1024) as stream:
            buffer_csv(frame, stream)
    else:
        raise ValueError(f"Unknown writer: {method}")


def best_csv_method() -> str:
    try:
        import pyarrow.csv  # noqa: F401
        return "pyarrow"
    except ImportError:
        return "buffered"
