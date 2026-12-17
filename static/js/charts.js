/**
 * charts.js — Gráficos operacionais interativos com Chart.js (Tema Dark CCO).
 *
 * 1. Efetivo por Linha: Barras agrupadas (Previsto vs Realizado) + Linha de % Efetivo e Meta.
 * 2. Distribuição de Ocorrências: Gráfico Rosca (Donut) com tooltips detalhados.
 * 3. Evolução Diária: Histórico de Faltas e Ocorrências ao longo dos dias.
 */

const Charts = (() => {
  let chartEfetivo = null;
  let chartDistribuicao = null;
  let chartEvolucao = null;

  const COLORS = {
    grid: "rgba(148, 163, 184, 0.12)",
    tick: "#94a3b8",
    text: "#e2e8f0",
    previsto: "rgba(148, 163, 184, 0.45)",
    realizado: "#38bdf8",
    efetivoLinha: "#22c55e",
    meta: "#f59e0b",
    assalto: "#ef4444",
    troca: "#f59e0b",
    sinistro: "#f43f5e",
    desvio: "#38bdf8",
    falta: "#fb923c",
  };

  function setupDefaults() {
    if (typeof Chart === "undefined") return;
    Chart.defaults.color = COLORS.tick;
    Chart.defaults.font.family = "'Inter', sans-serif";
    Chart.defaults.font.size = 12;
  }

  /**
   * Gráfico 1: Efetivo por Linha (Previsto vs Realizado + % Efetivo + Meta)
   */
  function renderEfetivoLinhas(linhas, metaPadrao = 95) {
    const canvas = document.getElementById("chart-efetivo-linhas");
    if (!canvas || typeof Chart === "undefined") return;
    setupDefaults();

    if (chartEfetivo) chartEfetivo.destroy();

    const labels = linhas.map((l) => `L.${l.linha_codigo}`);
    const previstos = linhas.map((l) => l.previstos);
    const realizados = linhas.map((l) => l.realizados);
    const percentuais = linhas.map((l) => l.percentual);
    const metaSerie = linhas.map((l) => l.meta_efetivo || metaPadrao);

    chartEfetivo = new Chart(canvas, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            type: "bar",
            label: "Previstos",
            data: previstos,
            backgroundColor: COLORS.previsto,
            borderRadius: 4,
            barPercentage: 0.72,
            categoryPercentage: 0.65,
            yAxisID: "y",
            order: 3,
          },
          {
            type: "bar",
            label: "Realizados",
            data: realizados,
            backgroundColor: COLORS.realizado,
            borderRadius: 4,
            barPercentage: 0.72,
            categoryPercentage: 0.65,
            yAxisID: "y",
            order: 2,
          },
          {
            type: "line",
            label: "% Efetivo",
            data: percentuais,
            borderColor: COLORS.efetivoLinha,
            backgroundColor: COLORS.efetivoLinha,
            borderWidth: 2.5,
            pointRadius: 4,
            pointHoverRadius: 6,
            tension: 0.25,
            yAxisID: "y1",
            order: 1,
          },
          {
            type: "line",
            label: `Meta (${metaPadrao}%)`,
            data: metaSerie,
            borderColor: COLORS.meta,
            borderDash: [6, 5],
            borderWidth: 1.8,
            pointRadius: 0,
            fill: false,
            yAxisID: "y1",
            order: 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            position: "top",
            labels: { boxWidth: 12, padding: 14, color: COLORS.text },
          },
          tooltip: {
            backgroundColor: "#0e141b",
            borderColor: "#314257",
            borderWidth: 1,
            padding: 10,
            callbacks: {
              title: (items) => {
                const idx = items[0].dataIndex;
                const l = linhas[idx];
                return l ? `Linha ${l.linha_codigo} — ${l.linha_descricao}` : items[0].label;
              },
              label: (ctx) => {
                if (ctx.dataset.yAxisID === "y1") {
                  return ` ${ctx.dataset.label}: ${ctx.parsed.y}%`;
                }
                return ` ${ctx.dataset.label}: ${ctx.parsed.y} carro(s)`;
              },
              afterBody: (items) => {
                const l = linhas[items[0].dataIndex];
                if (!l) return "";
                return `\nFaltas calculadas: ${l.faltas} carro(s)`;
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: COLORS.text, font: { family: "'JetBrains Mono', monospace", weight: "600" } },
          },
          y: {
            beginAtZero: true,
            position: "left",
            title: { display: true, text: "Carros", color: COLORS.tick },
            grid: { color: COLORS.grid },
            ticks: { stepSize: 2 },
          },
          y1: {
            beginAtZero: true,
            max: 105,
            position: "right",
            title: { display: true, text: "% Efetivo", color: COLORS.tick },
            grid: { drawOnChartArea: false },
            ticks: { callback: (v) => `${v}%` },
          },
        },
      },
    });
  }

  /**
   * Gráfico 2: Distribuição de Ocorrências (Donut)
   */
  function renderDistribuicao(distribuicao) {
    const canvas = document.getElementById("chart-distribuicao");
    if (!canvas || typeof Chart === "undefined") return;
    setupDefaults();

    if (chartDistribuicao) chartDistribuicao.destroy();

    const labels = ["Assaltos", "Trocas", "Sinistros", "Desvios", "Faltas"];
    const values = labels.map((k) => Number(distribuicao[k] || 0));
    const total = values.reduce((acc, v) => acc + v, 0);

    chartDistribuicao = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: total > 0 ? values : [1],
            backgroundColor:
              total > 0
                ? [COLORS.assalto, COLORS.troca, COLORS.sinistro, COLORS.desvio, COLORS.falta]
                : ["#1f2a38"],
            borderColor: "#131a23",
            borderWidth: 2,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: {
            position: "bottom",
            labels: { boxWidth: 11, padding: 12, color: COLORS.text },
          },
          tooltip: {
            enabled: total > 0,
            backgroundColor: "#0e141b",
            borderColor: "#314257",
            borderWidth: 1,
            padding: 10,
            callbacks: {
              label: (ctx) => {
                const v = ctx.parsed;
                const pct = total > 0 ? ((v / total) * 100).toFixed(1) : "0.0";
                return ` ${ctx.label}: ${v} (${pct}%)`;
              },
            },
          },
        },
      },
    });
  }

  /**
   * Gráfico 3: Evolução Diária (Faltas & Ocorrências)
   */
  function renderEvolucaoDiaria(serie) {
    const canvas = document.getElementById("chart-evolucao");
    if (!canvas || typeof Chart === "undefined") return;
    setupDefaults();

    if (chartEvolucao) chartEvolucao.destroy();

    const labels = serie.map((d) => {
      const [, m, dia] = d.data_ref.split("-");
      return `${dia}/${m}`;
    });
    const faltas = serie.map((d) => d.faltas_total);
    const ocorrencias = serie.map((d) => d.ocorrencias_total);
    const trocas = serie.map((d) => d.trocas);

    chartEvolucao = new Chart(canvas, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Faltas Totais",
            data: faltas,
            borderColor: COLORS.falta,
            backgroundColor: "rgba(251, 146, 60, 0.14)",
            fill: true,
            borderWidth: 2.5,
            tension: 0.3,
            pointRadius: 3.5,
          },
          {
            label: "Ocorrências (Diário de Bordo)",
            data: ocorrencias,
            borderColor: COLORS.desvio,
            backgroundColor: "rgba(56, 189, 248, 0.10)",
            fill: true,
            borderWidth: 2.2,
            tension: 0.3,
            pointRadius: 3.5,
          },
          {
            label: "Trocas de Carros",
            data: trocas,
            borderColor: COLORS.troca,
            borderDash: [4, 4],
            fill: false,
            borderWidth: 2,
            tension: 0.3,
            pointRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            position: "top",
            labels: { boxWidth: 12, padding: 14, color: COLORS.text },
          },
          tooltip: {
            backgroundColor: "#0e141b",
            borderColor: "#314257",
            borderWidth: 1,
            padding: 10,
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: COLORS.tick, font: { family: "'JetBrains Mono', monospace" } },
          },
          y: {
            beginAtZero: true,
            grid: { color: COLORS.grid },
            ticks: { precision: 0 },
          },
        },
      },
    });
  }

  return {
    renderEfetivoLinhas,
    renderDistribuicao,
    renderEvolucaoDiaria,
  };
})();
