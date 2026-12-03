"""Calibrate the SEIR transmission rate against Recife's cumulative cases."""

from __future__ import annotations

from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from scipy.optimize import minimize

if __package__:
    import src.seir_model as seir_model
else:
    import seir_model


PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
SERIES_PATH: Final[Path] = (
    PROJECT_ROOT / "data" / "processed" / "recife_serie_temporal.csv"
)
CALIBRATION_BOUNDS: Final[list[tuple[float, float]]] = [
    (1e-5, 1.0),
    (1.0, 100.0),
]
POPULACAO_RECIFE: Final[int] = seir_model.POPULACAO_RECIFE
TAXA_INCUBACAO: Final[float] = seir_model.TAXA_INCUBACAO
TAXA_RECUPERACAO: Final[float] = seir_model.TAXA_RECUPERACAO


def calibrar_beta(
    caminho_dados: Path = SERIES_PATH,
    sigma: float = TAXA_INCUBACAO,
    gamma: float = TAXA_RECUPERACAO,
    populacao: int = POPULACAO_RECIFE,
) -> dict[str, float]:
    """Fit beta by minimizing MSE on observed cumulative case counts.

    The optimizer estimates both beta and the initial active infectious stock
    I0. Initial exposed individuals are set to the stationary approximation
    ``E0 = I0 * gamma / sigma``.
    """
    if sigma <= 0 or gamma <= 0:
        raise ValueError("sigma e gamma devem ser maiores que zero.")
    if populacao < 1:
        raise ValueError("A população deve ser maior que zero.")

    if not caminho_dados.is_file():
        raise FileNotFoundError(f"Arquivo de série temporal não encontrado: {caminho_dados}")
    observacoes = pd.read_csv(caminho_dados)
    colunas_necessarias = {"dias_desde_inicio", "casos_acumulados"}
    colunas_ausentes = colunas_necessarias.difference(observacoes.columns)
    if colunas_ausentes:
        raise ValueError(
            "A série temporal não contém as colunas obrigatórias: "
            f"{', '.join(sorted(colunas_ausentes))}."
        )

    dias_observados = np.asarray(
        pd.to_numeric(observacoes["dias_desde_inicio"], errors="coerce"),
        dtype=float,
    )
    casos_observados = np.asarray(
        pd.to_numeric(observacoes["casos_acumulados"], errors="coerce"),
        dtype=float,
    )
    if (
        not np.isfinite(dias_observados).all()
        or not np.isfinite(casos_observados).all()
    ):
        raise ValueError("Dias e casos acumulados devem conter valores numéricos finitos.")
    if np.any(dias_observados < 0) or np.any(dias_observados % 1 != 0):
        raise ValueError("dias_desde_inicio deve conter dias inteiros não negativos.")
    if np.any(casos_observados < 0):
        raise ValueError("casos_acumulados não pode conter valores negativos.")

    dias = dias_observados.astype(int)
    casos = casos_observados
    if len(dias) < 2:
        raise ValueError("São necessárias ao menos duas observações para calibrar beta.")
    if np.any(np.diff(dias) <= 0):
        raise ValueError("dias_desde_inicio deve estar em ordem crescente e sem duplicatas.")
    r_inicial = 0.0
    numero_dias = int(dias[-1]) + 1

    def condicoes_iniciais(i0: float) -> tuple[float, float, float, float]:
        e0 = i0 * gamma / sigma
        s0 = float(populacao) - e0 - i0 - r_inicial
        estado = (s0, e0, i0, r_inicial)
        while sum(estado) > populacao:
            s0 = float(np.nextafter(s0, -np.inf))
            estado = (s0, e0, i0, r_inicial)
        return estado

    def erro_quadratico_medio(parametros: np.ndarray) -> float:
        beta, i0 = (float(value) for value in parametros)
        y0 = condicoes_iniciais(i0)
        simulacao = seir_model.simular_seir(
            dias=numero_dias,
            y0=y0,
            beta=beta,
            sigma=sigma,
            gamma=gamma,
            N=populacao,
        )
        previsoes = simulacao["casos_acumulados"].to_numpy()[dias]
        return float(np.mean(np.square(casos - previsoes)))

    resultado = minimize(
        erro_quadratico_medio,
        x0=np.array([0.1, max(1.0, min(float(casos[0]), 100.0))]),
        method="L-BFGS-B",
        bounds=CALIBRATION_BOUNDS,
    )
    if not resultado.success:
        raise RuntimeError(f"A calibração de beta falhou: {resultado.message}")

    beta_otimo, i0_otimo = (float(value) for value in resultado.x)
    e0_otimo = i0_otimo * gamma / sigma
    y0 = condicoes_iniciais(i0_otimo)
    s0 = y0[0]
    mse = erro_quadratico_medio(resultado.x)
    simulacao_final = seir_model.simular_seir(
        dias=numero_dias,
        y0=y0,
        beta=beta_otimo,
        sigma=sigma,
        gamma=gamma,
        N=populacao,
    )
    previsoes_finais = simulacao_final["casos_acumulados"].to_numpy()[dias]
    rmse = float(np.sqrt(mse))
    soma_quadrados_total = float(np.sum(np.square(casos - casos.mean())))
    r2 = (
        float(1 - np.sum(np.square(casos - previsoes_finais)) / soma_quadrados_total)
        if soma_quadrados_total > 0
        else float("nan")
    )
    r0 = beta_otimo / gamma

    relatorio = {
        "beta_otimo": beta_otimo,
        "sigma": float(sigma),
        "gamma": float(gamma),
        "N": float(populacao),
        "S0": s0,
        "E0_otimo": e0_otimo,
        "I0_otimo": i0_otimo,
        "R_inicial": r_inicial,
        "R0": r0,
        "MSE": mse,
        "RMSE": rmse,
        "R2": r2,
    }

    print("\nRelatorio de calibracao do modelo SEIR")
    print(f"Dados: {caminho_dados}")
    print(f"Observacoes: {len(casos)}")
    print(f"Beta otimo: {beta_otimo:.8f} dia^-1")
    print(f"I0 otimo: {i0_otimo:.4f}")
    print(f"E0 otimo: {e0_otimo:.4f}")
    print(f"R0: {r0:.4f}")
    print(f"MSE: {mse:.4f}")
    print(f"RMSE: {rmse:.4f}")
    print(f"R2: {r2:.4f}")
    print(
        "Condicoes iniciais: "
        f"S0={s0:.2f}, E0={e0_otimo:.2f}, I0={i0_otimo:.2f}, "
        f"R0_inicial={r_inicial:.2f}"
    )
    return relatorio


if __name__ == "__main__":
    calibrar_beta()
