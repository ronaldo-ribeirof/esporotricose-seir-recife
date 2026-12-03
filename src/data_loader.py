"""Load Sinan notification files and build Recife daily and weekly series."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Final

import pandas as pd


PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
RAW_DATA_DIR: Final[Path] = PROJECT_ROOT / "data" / "raw"
PROCESSED_DATA_DIR: Final[Path] = PROJECT_ROOT / "data" / "processed"
NOTIFICATION_START: Final[pd.Timestamp] = pd.Timestamp("2025-12-01")
RECIFE_CODES: Final[set[str]] = {"261160", "2611606"}
SERIES_COLUMNS: Final[list[str]] = [
    "data",
    "dias_desde_inicio",
    "casos_novos",
    "casos_acumulados",
]


def _normalized_name(value: object) -> str:
    """Normalize a column or text value for case- and accent-insensitive matching."""
    text = unicodedata.normalize("NFKD", str(value))
    text = text.encode("ascii", "ignore").decode("ascii").upper().strip()
    return re.sub(r"[^A-Z0-9]+", "_", text).strip("_")


def discover_input_files(raw_dir: Path = RAW_DATA_DIR) -> list[Path]:
    """Find the source files for 2025 and 2026, including optional underscores."""
    files_by_year: dict[str, list[Path]] = {"25": [], "26": []}
    for path in raw_dir.iterdir():
        if not path.is_file() or path.suffix.lower() not in {".csv", ".xlsx"}:
            continue
        match = re.match(r"^espero_?(25|26)(?:\D|$)", path.name, flags=re.IGNORECASE)
        if match:
            files_by_year[match.group(1)].append(path)

    missing_years = [f"20{year}" for year, paths in files_by_year.items() if not paths]
    if missing_years:
        years = ", ".join(missing_years)
        raise FileNotFoundError(f"Nenhum arquivo para {years} encontrado em {raw_dir}")

    return sorted(
        (path for paths in files_by_year.values() for path in paths),
        key=lambda path: path.name.lower(),
    )


def _read_csv(path: Path) -> pd.DataFrame:
    """Read comma- or semicolon-delimited CSV with UTF-8 or Latin-1 encoding."""
    attempts: list[str] = []
    candidates: list[tuple[int, int, pd.DataFrame]] = []
    for encoding in ("utf-8-sig", "latin1"):
        for separator in (";", ","):
            try:
                frame = pd.read_csv(path, sep=separator, encoding=encoding)
                candidates.append((len(frame.columns), len(frame), frame))
            except (UnicodeDecodeError, pd.errors.ParserError, OSError) as exc:
                attempts.append(f"{encoding}/{separator!r}: {exc}")

    if not candidates:
        details = "; ".join(attempts)
        raise ValueError(f"Não foi possível ler o arquivo CSV {path}: {details}")

    return max(candidates, key=lambda candidate: (candidate[0], candidate[1]))[2]


def read_raw_file(path: Path) -> pd.DataFrame:
    """Read one supported source file and print only its schema."""
    if path.suffix.lower() == ".csv":
        frame = _read_csv(path)
    elif path.suffix.lower() == ".xlsx":
        frame = pd.read_excel(path, engine="openpyxl")
    else:
        raise ValueError(f"Formato de arquivo não suportado: {path}")

    frame.columns = [str(column).strip() for column in frame.columns]
    print(f"Colunas encontradas em {path.name}: {list(frame.columns)}")
    return frame


def _municipality_columns(columns: pd.Index) -> list[str]:
    """Return likely Sinan municipality-code or municipality-name columns."""
    normalized = {str(column): _normalized_name(column) for column in columns}
    preferred = ("ID_MUNICIP", "CO_MUNICIP", "MUNICIPIO")
    found = [
        column
        for candidate in preferred
        for column, name in normalized.items()
        if name == candidate
    ]
    for column, name in normalized.items():
        if (
            "RESI" not in name
            and (
                "MUNICIP" in name
                or name.startswith(("ID_MN_", "CO_MUN_"))
                or "MUN_NOT" in name
            )
        ) and column not in found:
            found.append(column)
    return found


def _is_recife(value: object) -> bool:
    if pd.isna(value):
        return False
    text = str(value).strip()
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", maxsplit=1)[0]
    if text in RECIFE_CODES:
        return True
    return _normalized_name(text) == "RECIFE"


def filter_recife_cases(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep Recife notifications, accepting the common IBGE codes or its name."""
    municipality_columns = _municipality_columns(frame.columns)
    if not municipality_columns:
        raise ValueError(
            "Não foi encontrada coluna de município "
            "(por exemplo, ID_MUNICIP, CO_MUNICIP ou MUNICIPIO)."
        )

    matches = pd.Series(False, index=frame.index)
    for column in municipality_columns:
        matches |= frame[column].map(_is_recife)
    return frame.iloc[matches.to_numpy(dtype=bool)].copy()


def _notification_date_column(columns: pd.Index) -> str:
    normalized = {str(column): _normalized_name(column) for column in columns}
    exact_names = (
        "DT_NOTIFIC",
        "DT_NOTIFICACAO",
        "DATA_NOTIFIC",
        "DATA_NOTIFICACAO",
    )
    for expected in exact_names:
        for column, name in normalized.items():
            if name == expected:
                return column
    for column, name in normalized.items():
        if name.startswith("DT_NOTIFIC") or name.startswith("DATA_NOTIFIC"):
            return column
    raise ValueError(
        "Não foi encontrada coluna de data de notificação "
        "(por exemplo, DT_NOTIFIC)."
    )


def _parse_notification_dates(values: pd.Series) -> pd.Series:
    """Parse common Sinan dates, Excel serials, and YYYYMMDD values."""
    if pd.api.types.is_numeric_dtype(values):
        numeric_values = pd.Series(
            pd.to_numeric(values, errors="coerce"),
            index=values.index,
        )
        yyyymmdd = numeric_values.ge(10_000_000)
        parsed = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
        if yyyymmdd.any():
            yyyymmdd_values = (
                numeric_values.where(yyyymmdd).dropna().astype("Int64").astype("string")
            )
            parsed.loc[yyyymmdd] = pd.to_datetime(
                yyyymmdd_values,
                format="%Y%m%d",
                errors="coerce",
            )
        excel_serial = numeric_values.notna() & ~yyyymmdd
        if excel_serial.any():
            parsed.loc[excel_serial] = pd.to_datetime(
                numeric_values.where(excel_serial).dropna(),
                unit="D",
                origin="1899-12-30",
                errors="coerce",
            )
        return parsed

    text_values = values.astype("string").str.strip()
    numeric_dates = text_values.str.fullmatch(r"\d{8}", na=False)
    iso_dates = text_values.str.match(r"^\d{4}-\d{2}-\d{2}(?:[ T].*)?$", na=False)
    parsed = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    if iso_dates.any():
        parsed.loc[iso_dates] = pd.to_datetime(
            text_values.loc[iso_dates],
            errors="coerce",
            dayfirst=False,
        )
    other_dates = ~numeric_dates & ~iso_dates
    if other_dates.any():
        parsed.loc[other_dates] = pd.to_datetime(
            text_values.loc[other_dates],
            errors="coerce",
            dayfirst=True,
        )
    if numeric_dates.any():
        parsed.loc[numeric_dates] = pd.to_datetime(
            text_values.loc[numeric_dates],
            format="%Y%m%d",
            errors="coerce",
        )
    return parsed


def _build_series(dates: pd.Series, frequency: str) -> pd.DataFrame:
    """Create a complete daily or Monday-based epidemiological-week series."""
    if dates.empty:
        raise ValueError("Não há datas válidas para construir a série temporal.")

    start = dates.min().normalize()
    end = dates.max().normalize()
    if frequency == "daily":
        index = pd.date_range(start=start, end=end, freq="D", name="data")
        counts = dates.dt.normalize().value_counts().reindex(index, fill_value=0)
    elif frequency == "weekly":
        week_starts = dates.dt.normalize() - pd.to_timedelta(dates.dt.weekday, unit="D")
        first_week = start - pd.to_timedelta(start.weekday(), unit="D")
        last_week = end - pd.to_timedelta(end.weekday(), unit="D")
        index = pd.date_range(
            start=first_week,
            end=last_week,
            freq="7D",
            name="data",
        )
        counts = week_starts.value_counts().reindex(index, fill_value=0)
    else:
        raise ValueError("A frequência deve ser 'daily' ou 'weekly'.")

    result = pd.DataFrame(
        {
            "data": index,
            "dias_desde_inicio": (index - index[0]).days,
            "casos_novos": counts.to_numpy(dtype="int64"),
        }
    )
    result["casos_acumulados"] = result["casos_novos"].cumsum()
    return result.filter(items=SERIES_COLUMNS)


def load_and_process_data(
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load both years, filter Recife and save weekly and daily notification series."""
    files = discover_input_files(raw_dir)
    raw_frames = [read_raw_file(path) for path in files]
    combined = pd.concat(raw_frames, ignore_index=True, sort=False).drop_duplicates()
    recife = filter_recife_cases(combined)

    date_column = _notification_date_column(recife.columns)
    recife["__data_notificacao"] = _parse_notification_dates(recife[date_column])
    valid_dates = (
        recife["__data_notificacao"].notna()
        & (recife["__data_notificacao"] >= NOTIFICATION_START)
    )
    recife = recife.iloc[valid_dates.to_numpy(dtype=bool)]
    if recife.empty:
        raise ValueError(
            "Nenhuma notificação válida de Recife foi encontrada a partir de "
            f"{NOTIFICATION_START:%d/%m/%Y}."
        )

    dates = recife["__data_notificacao"]
    daily = _build_series(dates, "daily")
    weekly = _build_series(dates, "weekly")
    processed_dir.mkdir(parents=True, exist_ok=True)
    weekly.to_csv(processed_dir / "recife_serie_temporal.csv", index=False)
    daily.to_csv(processed_dir / "recife_serie_temporal_diaria.csv", index=False)

    initial_cases = daily["casos_novos"].iat[0]
    print("\nResumo das notificacoes de Recife:")
    print(f"Total de casos validos: {len(recife)}")
    print(f"Data inicial: {dates.min():%Y-%m-%d}")
    print(f"Data final: {dates.max():%Y-%m-%d}")
    print(
        f"I0 (notificacoes no primeiro dia; proxy de incidencia): "
        f"{initial_cases}"
    )
    print(f"Serie semanal salva em: {processed_dir / 'recife_serie_temporal.csv'}")
    print(
        "Serie diaria salva em: "
        f"{processed_dir / 'recife_serie_temporal_diaria.csv'}"
    )
    return weekly, daily


if __name__ == "__main__":
    load_and_process_data()
