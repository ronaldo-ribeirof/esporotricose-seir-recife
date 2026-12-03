"""SEIR compartmental model for human sporotrichosis in Recife."""

from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd
from scipy.integrate import solve_ivp


POPULACAO_RECIFE: Final[int] = 1_488_920
TAXA_INCUBACAO: Final[float] = 1 / 14.0
TAXA_RECUPERACAO: Final[float] = 1 / 90.0


def simular_seir(
    dias: int,
    y0: tuple[float, float, float, float],
    beta: float,
    sigma: float = TAXA_INCUBACAO,
    gamma: float = TAXA_RECUPERACAO,
    N: int = POPULACAO_RECIFE,
) -> pd.DataFrame:
    """Simulate daily SEIR compartment sizes and incidence.

    Args:
        dias: Number of daily points to return, starting at day zero.
        y0: Initial compartment sizes as ``(S, E, I, R)``.
        beta: Effective transmission rate per day.
        sigma: Incubation progression rate per day.
        gamma: Recovery/removal rate per day.
        N: Total population used to calculate the force of infection.

    Returns:
        DataFrame with compartment sizes, daily incidence, and cumulative
        infections at each requested day.

    Raises:
        ValueError: If the duration, population, parameters, or initial state
            are invalid, or the ODE solver fails.
    """
    if dias < 1:
        raise ValueError("dias deve ser um inteiro maior ou igual a 1.")
    if N < 1:
        raise ValueError("N deve ser um inteiro maior ou igual a 1.")
    if len(y0) != 4:
        raise ValueError("y0 deve conter os valores iniciais (S, E, I, R).")
    if any(not np.isfinite(value) for value in (*y0, beta, sigma, gamma)):
        raise ValueError("y0 e os parâmetros devem conter valores finitos.")
    if any(value < 0 for value in y0):
        raise ValueError("Os valores iniciais dos compartimentos não podem ser negativos.")
    if beta < 0 or sigma < 0 or gamma < 0:
        raise ValueError("beta, sigma e gamma não podem ser negativos.")
    if sum(y0) > N:
        raise ValueError("A soma dos valores iniciais em y0 não pode exceder N.")

    def sistema_seir(
        _: float,
        estado: np.ndarray,
    ) -> tuple[float, float, float, float]:
        suscetiveis, expostos, infectados = estado[:3]
        novas_infeccoes = beta * suscetiveis * infectados / N
        return (
            -novas_infeccoes,
            novas_infeccoes - sigma * expostos,
            sigma * expostos - gamma * infectados,
            gamma * infectados,
        )

    tempos = np.arange(0, dias)
    resultado = solve_ivp(
        sistema_seir,
        (0, max(dias - 1, 1)),
        y0,
        method="RK45",
        t_eval=tempos,
    )
    if not resultado.success:
        raise ValueError(f"A integração do sistema SEIR falhou: {resultado.message}")

    suscetiveis, expostos, infectados, recuperados = resultado.y
    return pd.DataFrame(
        {
            "dia": resultado.t,
            "S": suscetiveis,
            "E": expostos,
            "I": infectados,
            "R": recuperados,
            "incidencia_diaria": sigma * expostos,
            "casos_acumulados": infectados + recuperados,
        }
    )
