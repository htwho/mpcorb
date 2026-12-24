from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class Query:
    search: str = ""
    object_scope: str = "All"
    orbit_class: str = "All"
    valid_only: bool = False
    named_only: bool = False
    a_min: float | None = None
    a_max: float | None = None
    e_min: float | None = None
    e_max: float | None = None
    i_min: float | None = None
    i_max: float | None = None


def filter_asteroids(df: pd.DataFrame, query: Query) -> pd.DataFrame:
    mask = pd.Series(True, index=df.index)
    if query.search.strip():
        term = query.search.strip()
        searchable = df["designation"].fillna("").astype(str) + " " + df["name"].fillna("").astype(str)
        mask &= searchable.str.contains(term, case=False, regex=False)
    if query.object_scope == "Numbered":
        mask &= df["is_numbered"]
    elif query.object_scope == "Unnumbered":
        mask &= ~df["is_numbered"]
    if query.orbit_class != "All":
        mask &= df["orbit_class"].eq(query.orbit_class)
    if query.valid_only:
        mask &= df["is_valid_orbit"]
    if query.named_only:
        mask &= df["has_name"]
    for column in ("a", "e", "i"):
        low, high = getattr(query, f"{column}_min"), getattr(query, f"{column}_max")
        if low is not None:
            mask &= df[column].ge(low)
        if high is not None:
            mask &= df[column].le(high)
    return df.loc[mask]


def page(df: pd.DataFrame, page_number: int, page_size: int, sort_by: str = "designation",
         ascending: bool = True) -> tuple[pd.DataFrame, int]:
    if sort_by not in df.columns:
        sort_by = "designation"
    ordered = df.sort_values(sort_by, ascending=ascending, na_position="last")
    start = max(0, page_number - 1) * page_size
    return ordered.iloc[start:start + page_size], len(df)


def summary(df: pd.DataFrame) -> dict[str, int]:
    return {"total": len(df), "numbered": int(df["is_numbered"].sum()),
            "unnumbered": int((~df["is_numbered"]).sum()),
            "valid": int(df["is_valid_orbit"].sum()),
            "hilda": int(df["orbit_class"].eq("Hilda").sum()),
            "trojan": int(df["orbit_class"].eq("Jupiter Trojan").sum())}
