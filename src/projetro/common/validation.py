"""Reusable integrity checks for module hand-offs (maths reference §9.3)."""

from __future__ import annotations

import pandas as pd


class ValidationError(ValueError):
    """Raised when a data table violates a hand-off contract."""


def ensure_columns(df: pd.DataFrame, required, *, table: str = "table") -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValidationError(f"{table}: missing required columns {missing}")


def ensure_no_null(df: pd.DataFrame, columns, *, table: str = "table") -> None:
    ensure_columns(df, columns, table=table)
    bad = {c: int(df[c].isna().sum()) for c in columns if df[c].isna().any()}
    if bad:
        raise ValidationError(f"{table}: null values in required keys {bad}")


def ensure_nonneg(df: pd.DataFrame, columns, *, table: str = "table") -> None:
    ensure_columns(df, columns, table=table)
    for c in columns:
        if (df[c] < 0).any():
            raise ValidationError(f"{table}: negative values in {c}")


def check_probabilities(prob_s, *, tol: float = 1e-6) -> None:
    s = pd.Series(prob_s, dtype="float64")
    if len(s) == 0:
        raise ValidationError("scenario probabilities are empty")
    if (s < -tol).any() or (s > 1 + tol).any():
        raise ValidationError("prob_s must lie in [0, 1]")
    total = float(s.sum())
    if abs(total - 1.0) > tol:
        raise ValidationError(f"sum(prob_s) must equal 1, got {total}")


def check_sum_to_one(df: pd.DataFrame, group_cols, value_col: str,
                     *, tol: float = 1e-6, table: str = "table") -> None:
    ensure_columns(df, list(group_cols) + [value_col], table=table)
    sums = df.groupby(list(group_cols), dropna=False)[value_col].sum()
    bad = sums[(sums - 1.0).abs() > tol]
    if not bad.empty:
        raise ValidationError(f"{table}: {value_col} does not sum to 1 per {group_cols}")


def check_leq(df: pd.DataFrame, lhs_col: str, rhs_col: str, *, table: str = "table") -> None:
    ensure_columns(df, [lhs_col, rhs_col], table=table)
    if (df[lhs_col] > df[rhs_col] + 1e-9).any():
        raise ValidationError(f"{table}: {lhs_col} exceeds {rhs_col}")


def check_objective_tolerance(recomputed: float, solver: float, *, tol: float = 1e-6) -> None:
    if abs(float(recomputed) - float(solver)) > tol * max(1.0, abs(float(solver))):
        raise ValidationError(
            f"objective mismatch: recomputed={recomputed} solver={solver}")
