"""Compare SEIR intervention scenarios and plot model fit for Recife."""

from __future__ import annotations

from pathlib import Path
from typing import Final

import matplotlib.pyplot as plt
import pandas as pd

if __package__:
    import src.calibration as calibration
    import src.seir_model as seir_model
else:
    import calibration
    import seir_model


PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
SERIES_PATH: Final[Path] = (
    PROJECT_ROOT / "data" / "processed" / "recife_serie_temporal.csv"
)
FIGURES_DIR: Final[Path] = PROJECT_ROOT / "outputs" / "figures"
HORIZON_DAYS: Final[int] = 365


def gerar_cenarios(
    caminho_dados: Path = SERIES_PATH,
    pasta_figuras: Path = FIGURES_DIR,
    parametros_calibrados: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Calibrate beta, simulate four scenarios, print metrics, and save plots."""
    observations = pd.read_csv(caminho_dados)
    required_columns = {"data", "dias_desde_inicio", "casos_acumulados"}
    missing_columns = required_columns.difference(observations.columns)
    if missing_columns:
        raise ValueError(
            "A série temporal não contém as colunas obrigatórias: "
            f"{', '.join(sorted(missing_columns))}."
        )

    observations["data"] = pd.to_datetime(observations["data"], errors="coerce")
    if observations["data"].isna().any():
        raise ValueError("A coluna data contém valores inválidos.")

    calibrated = (
        parametros_calibrados
        if parametros_calibrados is not None
        else calibration.calibrar_beta(caminho_dados)
    )
    beta = calibrated["beta_otimo"]
    sigma = calibrated["sigma"]
    gamma = calibrated["gamma"]
    population = int(calibrated["N"])
    y0 = (
        calibrated["S0"],
        calibrated["E0_otimo"],
        calibrated["I0_otimo"],
        calibrated["R_inicial"],
    )
    scenarios = {
        "Evolução Natural": (beta, gamma),
        "Controle Zoonótico Moderado": (0.7 * beta, gamma),
        "Controle Zoonótico Intenso": (0.5 * beta, gamma),
        "Intervenção Combinada": (0.7 * beta, 1 / 45.0),
    }

    trajectories: dict[str, pd.DataFrame] = {}
    summary_rows: list[dict[str, float | int | str]] = []
    for name, (scenario_beta, scenario_gamma) in scenarios.items():
        trajectory = seir_model.simular_seir(
            dias=HORIZON_DAYS,
            y0=y0,
            beta=scenario_beta,
            sigma=sigma,
            gamma=scenario_gamma,
            N=population,
        )
        trajectories[name] = trajectory
        peak_index = int(trajectory["I"].idxmax())
        summary_rows.append(
            {
                "Cenário": name,
                "R0 efetivo": scenario_beta / scenario_gamma,
                "Pico de I(t)": trajectory.loc[peak_index, "I"],
                "Dia do pico": int(trajectory.loc[peak_index, "dia"]),
                "Casos acumulados (final)": trajectory["casos_acumulados"].iat[-1],
            }
        )

    summary = pd.DataFrame(summary_rows)
    print("\nComparação dos cenários SEIR (365 dias)")
    print(
        summary.to_string(
            index=False,
            formatters={
                "R0 efetivo": "{:.3f}".format,
                "Pico de I(t)": "{:,.0f}".format,
                "Casos acumulados (final)": "{:,.0f}".format,
            },
        )
    )

    pasta_figuras.mkdir(parents=True, exist_ok=True)
    _plot_historical_fit(
        observations=observations,
        beta=beta,
        sigma=sigma,
        gamma=gamma,
        population=population,
        y0=y0,
        destination=pasta_figuras / "ajuste_historico.png",
    )
    _plot_scenarios(
        trajectories=trajectories,
        destination=pasta_figuras / "comparacao_cenarios.png",
    )
    print(f"\nGraficos salvos em: {pasta_figuras}")
    return summary, trajectories


def _plot_historical_fit(
    observations: pd.DataFrame,
    beta: float,
    sigma: float,
    gamma: float,
    population: int,
    y0: tuple[float, float, float, float],
    destination: Path,
) -> None:
    days = pd.to_numeric(observations["dias_desde_inicio"], errors="coerce")
    observed_cases = pd.to_numeric(observations["casos_acumulados"], errors="coerce")
    if days.isna().any() or observed_cases.isna().any():
        raise ValueError("Dias e casos acumulados devem conter valores numéricos.")

    model = seir_model.simular_seir(
        dias=int(days.max()) + 1,
        y0=y0,
        beta=beta,
        sigma=sigma,
        gamma=gamma,
        N=population,
    )
    start_date = observations["data"].iloc[0]
    model_dates = start_date + pd.to_timedelta(model["dia"], unit="D")

    figure, axis = plt.subplots(figsize=(10, 6))
    axis.scatter(
        observations["data"],
        observed_cases,
        color="#1f77b4",
        label="Notificações e-SUS Sinan",
        zorder=3,
    )
    axis.plot(
        model_dates,
        model["casos_acumulados"],
        color="#d62728",
        linewidth=2,
        label="Modelo SEIR calibrado",
    )
    axis.set(
        title="Casos acumulados observados e ajuste do modelo SEIR",
        xlabel="Data da notificação",
        ylabel="Casos acumulados",
    )
    axis.grid(alpha=0.25)
    axis.legend()
    figure.autofmt_xdate()
    figure.tight_layout()
    figure.savefig(destination, dpi=300, bbox_inches="tight")
    plt.close(figure)


def _plot_scenarios(
    trajectories: dict[str, pd.DataFrame],
    destination: Path,
) -> None:
    figure, axis = plt.subplots(figsize=(10, 6))
    for name, trajectory in trajectories.items():
        axis.plot(
            trajectory["dia"],
            trajectory["I"],
            linewidth=2,
            label=name,
        )
    axis.set(
        title="Comparação de infectados ativos por cenário SEIR",
        xlabel="Dias desde o início da simulação",
        ylabel="Infectados ativos I(t)",
    )
    axis.grid(alpha=0.25)
    axis.legend()
    figure.tight_layout()
    figure.savefig(destination, dpi=300, bbox_inches="tight")
    plt.close(figure)


if __name__ == "__main__":
    gerar_cenarios()
