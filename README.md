# Modelagem Epidemiológica da Esporotricose Humana no Recife

Implementação computacional de um modelo SEIR determinístico para explorar a
dinâmica de notificações de esporotricose humana no Recife. Projeto acadêmico
da disciplina de Elementos de Epidemiologia Computacional (BSI/DEINFO - UFRPE).

## Resumo

O projeto reúne notificações humanas de 2025 e 2026 obtidas via Lei de Acesso à
Informação (LAI), filtra os registros do município do Recife e constrói séries
temporais diárias e semanais. O parâmetro de transmissão efetivo `beta` é
calibrado numericamente comparando o total acumulado observado com `I + R`
simulado. Em seguida, o modelo compara quatro cenários, incluindo reduções
hipotéticas de transmissão e uma intervenção combinada com maior taxa de
remoção.

Os dados brutos não são distribuídos neste repositório. Para executar o
pipeline, coloque na pasta `data/raw/` os arquivos autorizados iniciados por
`espero25` e `espero26`, em CSV ou XLSX. A análise não deve ser interpretada
como uma estimativa de infectados ativos observados: o e-SUS Sinan registra
notificações, enquanto `I(t)` no modelo representa o estoque de infectados
simulado.

## Contexto da vigilância e dos dados

A **Portaria GM/MS nº 6.734, de 18 de março de 2025**, incluiu a esporotricose
humana na Lista Nacional de Notificação Compulsória, com notificação semanal.
Posteriormente, a versão 2.3.0 do e-SUS Sinan, disponibilizada em **8 de
dezembro de 2025**, habilitou o registro da esporotricose humana no sistema.
Assim, dezembro de 2025 é o início adotado para a série eletrônica analisada,
não a data de publicação da Portaria.

A base deste estudo contém notificações humanas obtidas via LAI para 2025–2026
e filtradas para Recife (`ID_MUNICIP = 261160`). O carregador também reconhece
o código municipal de sete dígitos `2611606` e o nome `RECIFE`. São aceitos
arquivos CSV separados por vírgula ou ponto e vírgula e arquivos XLSX. Após
deduplicação e validação das datas de notificação, os registros anteriores a
dezembro de 2025 ou sem data válida são excluídos.

## Modelo SEIR e premissas

O modelo divide a população humana do Recife (`N = 1.488.920`) em suscetíveis
(`S`), expostos (`E`), infectados (`I`) e removidos/recuperados (`R`):

$$
\begin{aligned}
\frac{dS}{dt} &= -\frac{\beta S I}{N}, \\
\frac{dE}{dt} &= \frac{\beta S I}{N} - \sigma E, \\
\frac{dI}{dt} &= \sigma E - \gamma I, \\
\frac{dR}{dt} &= \gamma I.
\end{aligned}
$$

As taxas clínicas fixadas para as simulações são `sigma = 1/14 dia⁻¹`
(incubação média de 14 dias) e `gamma = 1/90 dia⁻¹` (tempo médio de
infecciosidade/remoção de 90 dias). O `beta` calibrado é uma **taxa de
transmissão efetiva equivalente**: como a base contém notificações humanas,
ele não representa diretamente a transmissão entre gatos nem separa a
transmissão zoonótica de outros fatores. A calibração minimiza o erro
quadrático médio entre casos acumulados observados e simulados (`I + R`).
`I0` é inicializado pelo primeiro valor acumulado observado e `E0` pela
aproximação estacionária `E0 = I0 * gamma / sigma`.

Os cenários de controle são hipóteses para comparação, não estimativas de
efetividade de políticas reais. A intervenção combinada é inspirada em Araújo
et al. (2023), cujo modelo para felinos encontrou que a redução de contato
isolada não basta para controlar a prevalência endêmica, enquanto tratamento
em combinação com medidas de redução de contato pode reduzir substancialmente
a doença e, em determinadas condições modeladas, levar à eliminação. O artigo
estuda a população felina; este projeto não transfere seus parâmetros para a
população humana, e representa as intervenções apenas por mudanças hipotéticas
em `beta` e `gamma`.

## Arquitetura do repositório

```text
.
├── data/
│   ├── raw/                 # Arquivos autorizados e não versionados
│   └── processed/           # Séries semanal e diária geradas pelo pipeline
├── notebooks/
│   └── simulacao_esporotricose_recife.ipynb
├── outputs/
│   └── figures/             # Gráficos gerados em alta resolução
├── src/
│   ├── data_loader.py       # Leitura, filtragem e agregação dos dados
│   ├── seir_model.py        # Sistema SEIR e integração numérica
│   ├── calibration.py       # Calibração de beta e métricas do ajuste
│   └── scenarios.py         # Simulação comparativa e gráficos
├── requirements.txt
└── README.md
```

## Instalação e execução

Requer Python 3.10 ou superior. A partir da raiz do repositório, instale as
dependências:

```bash
python -m pip install -r requirements.txt
```

Coloque os arquivos de dados autorizados `espero25` e `espero26` em
`data/raw/`. Execute o pipeline por etapas:

```bash
python src/data_loader.py
python -m src.calibration
python -m src.scenarios
```

Para executar a apresentação completa, abra o Jupyter Notebook na raiz:

```bash
jupyter notebook
```

Abra `notebooks/simulacao_esporotricose_recife.ipynb` e execute as células em
ordem. O notebook carrega e processa os dados, calibra `beta`, apresenta os
cenários e renderiza os gráficos gerados. Os arquivos processados são gravados
em `data/processed/recife_serie_temporal.csv` e
`data/processed/recife_serie_temporal_diaria.csv`. Os gráficos são salvos em
`outputs/figures/ajuste_historico.png` e
`outputs/figures/comparacao_cenarios.png`.

## Referências

- BRASIL. Ministério da Saúde. **Portaria GM/MS nº 6.734, de 18 de março de
  2025**. Inclui a esporotricose humana na Lista Nacional de Notificação
  Compulsória. [BVSMS - texto da Portaria](https://bvsms.saude.gov.br/bvs/saudelegis/gm/2025/prt6734_31_03_2025.html).
- BRASIL. Ministério da Saúde. **Lançamento da versão 2.3.0 do sistema e-SUS
  Sinan**. Disponibilizada em 8 de dezembro de 2025, incluindo habilitação da
  esporotricose humana. [Documento técnico (PDF)](http://plataforma.saude.gov.br/esussinan/esus-sinan-2.3.0.pdf).
- ARAÚJO, A. A. et al. **Mathematical model of the dynamics of transmission
  and control of sporotrichosis in domestic cats**. *PLOS ONE*, v. 18, n. 2,
  e0272672, 2023. [https://doi.org/10.1371/journal.pone.0272672](https://doi.org/10.1371/journal.pone.0272672).
