/**
 * app.js — Controlador principal do App Local de Apoio Operacional & Diário de Bordo (CCO).
 */

(() => {
  // =========================================================================
  // ESTADO GLOBAL
  // =========================================================================
  const state = {
    view: "dashboard",
    areas: [],
    linhas: [],
    areaId: localStorage.getItem("cco_area_id") || "", // "" = Todas as Áreas
    dataRef: hojeISO(),
    dashDays: 7,
    diarioTipoFiltro: "TODOS",
    diarioBusca: "",
    ocorrenciasCache: [],
    efetivoCache: null,
    expandedPegadas: new Set(),
  };

  const VIEW_META = {
    dashboard: ["Dashboard Operacional", "Visão consolidada do efetivo, ocorrências e evolução diária"],
    diario: ["Diário de Bordo", "Registro rápido de trocas, desvios, faltas, assaltos e sinistros"],
    efetivo: ["Quadro de Efetivo & Automação RPA", "Coleta automática no Gestão de Processos e horários de pegada"],
    relatorios: ["Relatórios Consolidados", "Filtros por período, área e linha com exportação CSV e WhatsApp"],
    config: ["Áreas, Linhas & Robô RPA", "Cadastros operacionais e credenciais locais do sistema"],
  };

  // =========================================================================
  // UTILITÁRIOS
  // =========================================================================
  function hojeISO() {
    const d = new Date();
    const off = d.getTimezoneOffset() * 60000;
    return new Date(d.getTime() - off).toISOString().slice(0, 10);
  }

  function subtrairDiasISO(isoDate, dias) {
    const [y, m, d] = isoDate.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    dt.setDate(dt.getDate() - dias);
    const yy = dt.getFullYear();
    const mm = String(dt.getMonth() + 1).padStart(2, "0");
    const dd = String(dt.getDate()).padStart(2, "0");
    return `${yy}-${mm}-${dd}`;
  }

  function horaAtualHHMM() {
    const d = new Date();
    return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  }

  function fmtDataBR(iso) {
    if (!iso) return "—";
    const [y, m, d] = iso.split("-");
    return `${d}/${m}/${y}`;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg, type = "info") {
    const container = document.getElementById("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  function iniciarRelogio() {
    const el = document.getElementById("cco-clock");
    const tick = () => {
      const d = new Date();
      el.textContent = d.toLocaleTimeString("pt-BR", { hour12: false });
    };
    tick();
    setInterval(tick, 1000);
  }

  // =========================================================================
  // NAVEGAÇÃO E FILTROS GLOBAIS
  // =========================================================================
  function setupNavigation() {
    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    document.querySelectorAll(".subtab-btn[data-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".subtab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".subtab-pane").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(btn.dataset.subtab).classList.add("active");
      });
    });

    const globalArea = document.getElementById("global-area-select");
    globalArea.addEventListener("change", () => {
      state.areaId = globalArea.value;
      localStorage.setItem("cco_area_id", state.areaId);
      sincronizarSelectsArea();
      refreshActiveView();
    });

    const globalDate = document.getElementById("global-date-input");
    globalDate.value = state.dataRef;
    globalDate.addEventListener("change", () => {
      state.dataRef = globalDate.value || hojeISO();
      document.getElementById("oc-data").value = state.dataRef;
      refreshActiveView();
    });
  }

  function switchView(viewName) {
    state.view = viewName;
    document.querySelectorAll(".nav-item").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === viewName);
    });
    document.querySelectorAll(".view-section").forEach((s) => {
      s.classList.toggle("active", s.id === `view-${viewName}`);
    });
    const [title, sub] = VIEW_META[viewName] || ["CCO Operacional", ""];
    document.getElementById("view-heading").textContent = title;
    document.getElementById("view-subheading").textContent = sub;
    refreshActiveView();
  }

  async function refreshActiveView() {
    if (state.view === "dashboard") await loadDashboard();
    else if (state.view === "diario") await loadDiario();
    else if (state.view === "efetivo") await loadEfetivo();
    else if (state.view === "relatorios") await loadRelatorios();
    else if (state.view === "config") {
      renderAreasTable();
      renderLinhasTable();
      await loadStatusRPA();
    }
  }

  // =========================================================================
  // CARGA DE ÁREAS E LINHAS
  // =========================================================================
  async function loadAreasELinhas() {
    const [areas, linhas] = await Promise.all([Api.getAreas(), Api.getLinhas()]);
    state.areas = areas;
    state.linhas = linhas;

    // Se a área salva não existir mais, limpa
    if (state.areaId && !state.areas.some((a) => String(a.id) === String(state.areaId))) {
      state.areaId = state.areas.length ? String(state.areas[0].id) : "";
    }

    popularSelectsAreas();
    sincronizarSelectsArea();
  }

  function popularSelectsAreas() {
    const globalSel = document.getElementById("global-area-select");
    const relArea = document.getElementById("rel-area");
    const ocArea = document.getElementById("oc-area");
    const linhaArea = document.getElementById("linha-area");

    const optsComTodas =
      `<option value="">Todas as Áreas</option>` +
      state.areas.map((a) => `<option value="${a.id}">${escapeHtml(a.codigo)} — ${escapeHtml(a.nome)}</option>`).join("");

    const optsSemTodas = state.areas
      .map((a) => `<option value="${a.id}">${escapeHtml(a.codigo)} — ${escapeHtml(a.nome)}</option>`)
      .join("");

    globalSel.innerHTML = optsComTodas;
    relArea.innerHTML = optsComTodas;
    ocArea.innerHTML = optsSemTodas;
    linhaArea.innerHTML = optsSemTodas;

    globalSel.value = state.areaId;
  }

  function sincronizarSelectsArea() {
    const ocArea = document.getElementById("oc-area");
    if (state.areaId) {
      ocArea.value = state.areaId;
    } else if (state.areas.length) {
      ocArea.value = String(state.areas[0].id);
    }
    popularLinhasSelect("oc-linha", ocArea.value, true);

    const relArea = document.getElementById("rel-area");
    relArea.value = state.areaId;
    popularLinhasSelect("rel-linha", relArea.value, true);
  }

  function popularLinhasSelect(selectId, areaId, incluirTodas = true) {
    const sel = document.getElementById(selectId);
    const filtradas = areaId
      ? state.linhas.filter((l) => String(l.area_id) === String(areaId))
      : state.linhas;

    const firstOpt = incluirTodas
      ? `<option value="">${selectId === "oc-linha" ? "— Geral / Sem linha específica —" : "Todas as Linhas"}</option>`
      : "";

    sel.innerHTML =
      firstOpt +
      filtradas
        .map((l) => `<option value="${l.id}">${escapeHtml(l.codigo)} — ${escapeHtml(l.descricao)}</option>`)
        .join("");
  }

  // =========================================================================
  // VIEW 1: DASHBOARD
  // =========================================================================
  async function loadDashboard() {
    try {
      const dataIni = subtrairDiasISO(state.dataRef, state.dashDays - 1);
      const [efetivo, rel] = await Promise.all([
        Api.getEfetivo({ data_ref: state.dataRef, area_id: state.areaId }),
        Api.getRelatorio({ data_inicio: dataIni, data_fim: state.dataRef, area_id: state.areaId }),
      ]);

      const res = efetivo.resumo;
      const k = rel.kpis;

      const elEf = document.getElementById("dash-kpi-efetivo");
      elEf.textContent = `${res.percentual}%`;
      elEf.className = `kpi-value ${res.percentual >= res.meta_efetivo ? "text-ok" : res.percentual >= 85 ? "text-warn" : "text-danger"}`;
      document.getElementById("dash-kpi-efetivo-sub").textContent = `${res.realizados} de ${res.previstos} carros • Meta ${res.meta_efetivo}%`;

      document.getElementById("dash-kpi-faltas").textContent = res.faltas;
      document.getElementById("dash-kpi-faltas-sub").textContent = `Data: ${fmtDataBR(state.dataRef)}`;
      document.getElementById("dash-kpi-trocas").textContent = k.trocas;
      document.getElementById("dash-kpi-criticos").textContent = k.assaltos + k.sinistros;
      document.getElementById("dash-kpi-criticos-sub").textContent = `${k.assaltos} assalto(s) • ${k.sinistros} sinistro(s)`;
      document.getElementById("dash-kpi-desvios").textContent = k.desvios;

      Charts.renderEfetivoLinhas(efetivo.linhas, res.meta_efetivo);
      Charts.renderDistribuicao(rel.distribuicao);
      Charts.renderEvolucaoDiaria(rel.evolucao_diaria);
    } catch (err) {
      toast(`Erro ao carregar dashboard: ${err.message}`, "danger");
    }
  }

  function setupDashboardEvents() {
    document.querySelectorAll("#dash-range-tabs .type-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#dash-range-tabs .type-tab").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.dashDays = Number(btn.dataset.days);
        loadDashboard();
      });
    });

    document.getElementById("dash-btn-rpa").addEventListener("click", () => executarColetaRPA());
  }

  // =========================================================================
  // VIEW 2: DIÁRIO DE BORDO
  // =========================================================================
  function atualizarCamposFormularioOcorrencia() {
    const tipo = document.getElementById("oc-tipo").value;
    const grpRet = document.getElementById("grp-carro-retirado");
    const lblRet = document.getElementById("lbl-carro-retirado");
    const grpSub = document.getElementById("grp-carro-substituto");
    const grpHoraFim = document.getElementById("grp-hora-fim");
    const grpQtd = document.getElementById("grp-quantidade");
    const grpGrav = document.getElementById("grp-gravidade");
    const lblLocal = document.getElementById("lbl-local");

    grpRet.style.display = "none";
    grpSub.style.display = "none";
    grpHoraFim.style.display = "none";
    grpQtd.style.display = "none";
    grpGrav.style.display = "none";

    if (tipo === "TROCA") {
      grpRet.style.display = "flex";
      lblRet.textContent = "Carro Retirado";
      grpSub.style.display = "flex";
      lblLocal.textContent = "Local da Troca (Opcional)";
    } else if (tipo === "DESVIO") {
      grpHoraFim.style.display = "flex";
      lblLocal.textContent = "Trecho Afetado *";
    } else if (tipo === "FALTA") {
      grpQtd.style.display = "flex";
      lblLocal.textContent = "Tabela / Faixa Horária";
    } else if (tipo === "ASSALTO" || tipo === "SINISTRO") {
      grpRet.style.display = "flex";
      lblRet.textContent = "Carro Envolvido";
      grpGrav.style.display = "flex";
      lblLocal.textContent = "Local da Ocorrência *";
    }
  }

  function resetFormOcorrencia() {
    document.getElementById("form-ocorrencia").reset();
    document.getElementById("oc-id").value = "";
    document.getElementById("oc-data").value = state.dataRef;
    document.getElementById("oc-hora").value = horaAtualHHMM();
    document.getElementById("oc-quantidade").value = 1;
    document.getElementById("oc-form-title").textContent = "Novo Registro Operacional";
    document.getElementById("oc-btn-submit").textContent = "Registrar Ocorrência";
    document.getElementById("oc-btn-cancel-edit").style.display = "none";
    sincronizarSelectsArea();
    atualizarCamposFormularioOcorrencia();
  }

  async function loadDiario() {
    try {
      const lista = await Api.getOcorrencias({
        data_ref: state.dataRef,
        area_id: state.areaId,
        tipo: state.diarioTipoFiltro,
        busca: state.diarioBusca,
      });
      state.ocorrenciasCache = lista;
      document.getElementById("diario-count").textContent = lista.length;
      document.getElementById("diario-subtitle").textContent = `Ocorrências de ${fmtDataBR(state.dataRef)}`;
      renderDiarioLista(lista);
    } catch (err) {
      toast(`Erro ao carregar diário: ${err.message}`, "danger");
    }
  }

  function renderDiarioLista(lista) {
    const container = document.getElementById("diario-lista");
    if (!lista.length) {
      container.innerHTML = `<div class="empty-state">Nenhuma ocorrência registrada para os filtros selecionados em ${fmtDataBR(state.dataRef)}.</div>`;
      return;
    }

    container.innerHTML = lista
      .map((oc) => {
        const detalhes = [];
        if (oc.tipo === "TROCA") {
          detalhes.push(`Retirado: <strong class="mono">${escapeHtml(oc.carro_retirado || "—")}</strong> → Substituto: <strong class="mono">${escapeHtml(oc.carro_substituto || "—")}</strong>`);
        } else if (oc.carro_retirado) {
          detalhes.push(`Carro: <strong class="mono">${escapeHtml(oc.carro_retirado)}</strong>`);
        }
        if (oc.tipo === "DESVIO" && oc.hora_fim) {
          detalhes.push(`Término: <strong class="mono">${escapeHtml(oc.hora_fim)}</strong>`);
        }
        if (oc.tipo === "FALTA") {
          detalhes.push(`Qtd. Faltas: <strong class="mono">${oc.quantidade}</strong>`);
        }
        if (oc.gravidade) {
          detalhes.push(`Gravidade: <strong>${escapeHtml(oc.gravidade)}</strong>`);
        }
        if (oc.local_trecho) {
          detalhes.push(`Local: ${escapeHtml(oc.local_trecho)}`);
        }
        if (oc.motivo) {
          detalhes.push(`Motivo: ${escapeHtml(oc.motivo)}`);
        }

        const linhaBadge = oc.linha_codigo
          ? `<span class="badge badge-neutral mono">L.${escapeHtml(oc.linha_codigo)}</span>`
          : "";

        return `
          <article class="oc-card">
            <div class="oc-card-head">
              <div class="oc-meta">
                <span class="oc-time">${escapeHtml(oc.hora)}</span>
                <span class="badge badge-${oc.tipo}">${oc.tipo}</span>
                <span class="badge badge-neutral mono">${escapeHtml(oc.area_codigo)}</span>
                ${linhaBadge}
              </div>
              <div class="oc-actions">
                <button class="btn btn-secondary btn-sm" data-edit-oc="${oc.id}">Editar</button>
                <button class="btn btn-danger btn-sm" data-del-oc="${oc.id}">Excluir</button>
              </div>
            </div>
            <div class="oc-title">${escapeHtml(oc.resumo || oc.motivo || oc.local_trecho || "Registro operacional")}</div>
            ${detalhes.length ? `<div class="oc-details">${detalhes.map((d) => `<span>${d}</span>`).join("")}</div>` : ""}
            ${oc.observacoes ? `<div class="oc-obs">${escapeHtml(oc.observacoes)}</div>` : ""}
          </article>
        `;
      })
      .join("");

    container.querySelectorAll("[data-edit-oc]").forEach((btn) => {
      btn.addEventListener("click", () => preencherEdicaoOcorrencia(Number(btn.dataset.editOc)));
    });
    container.querySelectorAll("[data-del-oc]").forEach((btn) => {
      btn.addEventListener("click", () => excluirOcorrencia(Number(btn.dataset.delOc)));
    });
  }

  function preencherEdicaoOcorrencia(id) {
    const oc = state.ocorrenciasCache.find((o) => o.id === id);
    if (!oc) return;
    document.getElementById("oc-id").value = oc.id;
    document.getElementById("oc-tipo").value = oc.tipo;
    atualizarCamposFormularioOcorrencia();
    document.getElementById("oc-area").value = oc.area_id;
    popularLinhasSelect("oc-linha", oc.area_id, true);
    document.getElementById("oc-linha").value = oc.linha_id || "";
    document.getElementById("oc-data").value = oc.data_ref;
    document.getElementById("oc-hora").value = oc.hora;
    document.getElementById("oc-hora-fim").value = oc.hora_fim || "";
    document.getElementById("oc-carro-retirado").value = oc.carro_retirado || "";
    document.getElementById("oc-carro-substituto").value = oc.carro_substituto || "";
    document.getElementById("oc-local").value = oc.local_trecho || "";
    document.getElementById("oc-motivo").value = oc.motivo || "";
    document.getElementById("oc-gravidade").value = oc.gravidade || "LEVE";
    document.getElementById("oc-quantidade").value = oc.quantidade || 1;
    document.getElementById("oc-resumo").value = oc.resumo || "";
    document.getElementById("oc-obs").value = oc.observacoes || "";

    document.getElementById("oc-form-title").textContent = `Editando Ocorrência #${oc.id}`;
    document.getElementById("oc-btn-submit").textContent = "Salvar Alterações";
    document.getElementById("oc-btn-cancel-edit").style.display = "inline-flex";
  }

  async function excluirOcorrencia(id) {
    if (!confirm("Deseja realmente excluir esta ocorrência do Diário de Bordo?")) return;
    try {
      await Api.deleteOcorrencia(id);
      toast("Ocorrência excluída.", "ok");
      await loadDiario();
    } catch (err) {
      toast(err.message, "danger");
    }
  }

  function setupDiarioEvents() {
    document.getElementById("oc-tipo").addEventListener("change", atualizarCamposFormularioOcorrencia);
    document.getElementById("oc-area").addEventListener("change", (e) => {
      popularLinhasSelect("oc-linha", e.target.value, true);
    });
    document.getElementById("oc-btn-reset").addEventListener("click", resetFormOcorrencia);
    document.getElementById("oc-btn-cancel-edit").addEventListener("click", resetFormOcorrencia);

    document.getElementById("form-ocorrencia").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("oc-id").value;
      const payload = {
        tipo: document.getElementById("oc-tipo").value,
        area_id: Number(document.getElementById("oc-area").value),
        linha_id: document.getElementById("oc-linha").value ? Number(document.getElementById("oc-linha").value) : null,
        data_ref: document.getElementById("oc-data").value,
        hora: document.getElementById("oc-hora").value,
        hora_fim: document.getElementById("oc-hora-fim").value,
        carro_retirado: document.getElementById("oc-carro-retirado").value,
        carro_substituto: document.getElementById("oc-carro-substituto").value,
        local_trecho: document.getElementById("oc-local").value,
        motivo: document.getElementById("oc-motivo").value,
        gravidade: document.getElementById("oc-gravidade").value,
        quantidade: Number(document.getElementById("oc-quantidade").value || 1),
        resumo: document.getElementById("oc-resumo").value,
        observacoes: document.getElementById("oc-obs").value,
      };
      try {
        if (id) {
          await Api.updateOcorrencia(id, payload);
          toast("Ocorrência atualizada com sucesso!", "ok");
        } else {
          await Api.createOcorrencia(payload);
          toast("Ocorrência registrada no Diário de Bordo!", "ok");
        }
        resetFormOcorrencia();
        await loadDiario();
      } catch (err) {
        toast(err.message, "danger");
      }
    });

    document.querySelectorAll("#diario-tipo-tabs .type-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#diario-tipo-tabs .type-tab").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.diarioTipoFiltro = btn.dataset.tipo;
        loadDiario();
      });
    });

    let buscaTimer = null;
    document.getElementById("diario-busca").addEventListener("input", (e) => {
      clearTimeout(buscaTimer);
      buscaTimer = setTimeout(() => {
        state.diarioBusca = e.target.value;
        loadDiario();
      }, 220);
    });
  }

  // =========================================================================
  // VIEW 3: QUADRO DE EFETIVO & ROBÔ RPA
  // =========================================================================
  async function loadEfetivo() {
    try {
      const [dados] = await Promise.all([
        Api.getEfetivo({ data_ref: state.dataRef, area_id: state.areaId }),
        loadStatusRPA(),
      ]);
      state.efetivoCache = dados;
      const r = dados.resumo;

      document.getElementById("ef-kpi-previstos").textContent = r.previstos;
      document.getElementById("ef-kpi-realizados").textContent = r.realizados;
      document.getElementById("ef-kpi-faltas").textContent = r.faltas;
      const elPct = document.getElementById("ef-kpi-percentual");
      elPct.textContent = `${r.percentual}%`;
      elPct.className = `kpi-value ${r.percentual >= r.meta_efetivo ? "text-ok" : r.percentual >= 85 ? "text-warn" : "text-danger"}`;
      document.getElementById("ef-kpi-meta").textContent = `Meta da área: ${r.meta_efetivo}%`;
      document.getElementById("efetivo-ultima-coleta").textContent = r.ultima_atualizacao
        ? `Última atualização: ${r.ultima_atualizacao}`
        : "Sem coleta na data";

      renderTabelaEfetivo(dados.linhas);
    } catch (err) {
      toast(`Erro ao carregar efetivo: ${err.message}`, "danger");
    }
  }

  function renderTabelaEfetivo(linhas) {
    const tbody = document.getElementById("efetivo-tbody");
    if (!linhas.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">Nenhuma linha cadastrada para esta área.</td></tr>`;
      return;
    }

    const htmlRows = [];
    linhas.forEach((l) => {
      const statusCls = l.percentual >= l.meta_efetivo ? "ok" : l.percentual >= 85 ? "warn" : "danger";
      const isExpanded = state.expandedPegadas.has(l.linha_id);
      const qtdPegadas = (l.pegadas || []).length;

      htmlRows.push(`
        <tr>
          <td>
            <strong class="mono">${escapeHtml(l.linha_codigo)}</strong>
            <div class="text-muted" style="font-size:12px;">${escapeHtml(l.linha_descricao)}</div>
          </td>
          <td><span class="badge badge-neutral mono">${escapeHtml(l.area_codigo)}</span></td>
          <td class="mono">${l.previstos}</td>
          <td class="mono text-accent"><strong>${l.realizados}</strong></td>
          <td class="mono ${l.faltas > 0 ? "text-danger" : "text-ok"}"><strong>${l.faltas}</strong></td>
          <td>
            <div class="progress-cell">
              <div class="progress-track">
                <div class="progress-fill ${statusCls}" style="width: ${Math.min(100, l.percentual)}%;"></div>
              </div>
              <span class="mono" style="min-width:48px; text-align:right; font-weight:700;">${l.percentual}%</span>
            </div>
          </td>
          <td><span class="badge badge-neutral">${escapeHtml(l.origem)}</span></td>
          <td style="text-align:right; white-space:nowrap;">
            <button class="btn btn-secondary btn-sm" data-toggle-pegada="${l.linha_id}">
              Pegadas (${qtdPegadas}) ${isExpanded ? "▲" : "▼"}
            </button>
            <button class="btn btn-secondary btn-sm" data-edit-ef="${l.linha_id}">Ajustar</button>
          </td>
        </tr>
      `);

      if (isExpanded) {
        const pegadasHtml = qtdPegadas
          ? `<div class="pegadas-grid">${l.pegadas
              .map(
                (p) => `
                <div class="pegada-chip ${escapeHtml(p.status)}">
                  <span><strong>${escapeHtml(p.tabela || "TAB")}</strong></span>
                  <span>Carro: <strong>${escapeHtml(p.prefixo_carro)}</strong></span>
                  <span class="text-accent">${escapeHtml(p.horario_pegada)}</span>
                  <span class="text-muted" style="font-size:10.5px;">${escapeHtml(p.status)}</span>
                </div>`
              )
              .join("")}</div>`
          : `<span class="text-muted">Nenhum horário de pegada coletado para esta linha. Clique em "Atualizar Efetivo (Gestão de Processos)".</span>`;

        htmlRows.push(`<tr class="pegadas-row"><td colspan="8">${pegadasHtml}</td></tr>`);
      }
    });

    tbody.innerHTML = htmlRows.join("");

    tbody.querySelectorAll("[data-toggle-pegada]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lid = Number(btn.dataset.togglePegada);
        if (state.expandedPegadas.has(lid)) state.expandedPegadas.delete(lid);
        else state.expandedPegadas.add(lid);
        renderTabelaEfetivo(state.efetivoCache.linhas);
      });
    });

    tbody.querySelectorAll("[data-edit-ef]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const l = state.efetivoCache.linhas.find((x) => x.linha_id === Number(btn.dataset.editEf));
        if (!l) return;
        document.getElementById("modal-ef-title").textContent = `Ajustar Efetivo — Linha ${l.linha_codigo}`;
        document.getElementById("ef-man-area-id").value = l.area_id;
        document.getElementById("ef-man-linha-id").value = l.linha_id;
        document.getElementById("ef-man-previstos").value = l.previstos;
        document.getElementById("ef-man-realizados").value = l.realizados;
        document.getElementById("modal-efetivo-manual").classList.add("open");
      });
    });
  }

  async function executarColetaRPA(forcarMock = null) {
    const btn = document.getElementById("btn-rodar-rpa");
    const btnDash = document.getElementById("dash-btn-rpa");
    if (btn) btn.disabled = true;
    if (btnDash) btnDash.disabled = true;
    toast("Iniciando coleta de efetivo (Gestão de Processos)...", "info");

    try {
      const res = await Api.executarRPA({
        area_id: state.areaId ? Number(state.areaId) : null,
        data_ref: state.dataRef,
        forcar_mock: forcarMock,
      });
      toast(res.mensagem, "ok");
      await loadStatusRPA();
      await refreshActiveView();
    } catch (err) {
      toast(err.message, "danger");
      await loadStatusRPA();
    } finally {
      if (btn) btn.disabled = false;
      if (btnDash) btnDash.disabled = false;
    }
  }

  async function loadStatusRPA() {
    try {
      const st = await Api.getStatusRPA();
      const mockMode = st.credenciais.mock_mode;

      document.getElementById("sidebar-rpa-mode").textContent = mockMode ? "Robô: Modo Mock" : "Robô: Produção (RPA)";
      document.getElementById("sidebar-rpa-last").textContent = st.ultima_execucao
        ? `Última: ${st.ultima_execucao.split(" ")[1] || st.ultima_execucao}`
        : st.agendamento.ativo
        ? `Próx: ${st.proxima_execucao || "agendado"}`
        : "Pronto para coleta";

      const badgeModo = document.getElementById("efetivo-badge-modo");
      badgeModo.textContent = mockMode ? "Modo Mock (Teste)" : "Modo Produção (Playwright)";
      badgeModo.className = `badge ${mockMode ? "badge-warn" : "badge-ok"}`;

      document.getElementById("rpa-auto-toggle").checked = st.agendamento.ativo;
      document.getElementById("rpa-interval-select").value = String(st.agendamento.intervalo_minutos);

      // Preenche formulário de configuração RPA
      document.getElementById("rpa-url").value = st.credenciais.url || "";
      document.getElementById("rpa-url-efetivo").value = st.credenciais.url_efetivo || "";
      document.getElementById("rpa-usuario").value = st.credenciais.usuario || "";
      document.getElementById("rpa-senha-status").textContent = st.credenciais.senha_configurada ? "salva no .env" : "não definida";
      document.getElementById("rpa-mock-mode").checked = st.credenciais.mock_mode;
      document.getElementById("rpa-headless").checked = st.credenciais.headless;

      // Renderiza logs do RPA
      const tbody = document.getElementById("rpa-logs-tbody");
      if (!st.logs.length) {
        tbody.innerHTML = `<tr><td colspan="4" class="empty-state">Nenhuma execução registrada ainda.</td></tr>`;
      } else {
        tbody.innerHTML = st.logs
          .map(
            (log) => `
            <tr>
              <td class="mono" style="white-space:nowrap;">${escapeHtml(log.executado_em)}</td>
              <td><span class="badge badge-neutral">${escapeHtml(log.modo)}</span></td>
              <td><span class="badge ${log.status === "SUCESSO" ? "badge-ok" : "badge-danger"}">${escapeHtml(log.status)}</span></td>
              <td style="font-size:12px;">${escapeHtml(log.mensagem)}</td>
            </tr>`
          )
          .join("");
      }
    } catch (err) {
      console.error("Erro ao consultar status RPA:", err);
    }
  }

  function setupEfetivoEvents() {
    document.getElementById("btn-rodar-rpa").addEventListener("click", () => executarColetaRPA());
    document.getElementById("btn-salvar-agendamento").addEventListener("click", async () => {
      try {
        await Api.saveConfigRPA({
          agendamento_ativo: document.getElementById("rpa-auto-toggle").checked,
          intervalo_minutos: Number(document.getElementById("rpa-interval-select").value),
          area_id_agendada: state.areaId ? Number(state.areaId) : null,
        });
        toast("Agendamento automático atualizado!", "ok");
        await loadStatusRPA();
      } catch (err) {
        toast(err.message, "danger");
      }
    });

    document.getElementById("btn-close-ef-manual").addEventListener("click", () => {
      document.getElementById("modal-efetivo-manual").classList.remove("open");
    });

    document.getElementById("form-ef-manual").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await Api.saveEfetivoManual({
          data_ref: state.dataRef,
          area_id: Number(document.getElementById("ef-man-area-id").value),
          linha_id: Number(document.getElementById("ef-man-linha-id").value),
          previstos: Number(document.getElementById("ef-man-previstos").value),
          realizados: Number(document.getElementById("ef-man-realizados").value),
        });
        document.getElementById("modal-efetivo-manual").classList.remove("open");
        toast("Efetivo ajustado manualmente!", "ok");
        await loadEfetivo();
      } catch (err) {
        toast(err.message, "danger");
      }
    });
  }

  // =========================================================================
  // VIEW 4: RELATÓRIOS CONSOLIDADOS
  // =========================================================================
  function getRelatorioParams() {
    return {
      data_inicio: document.getElementById("rel-data-ini").value || subtrairDiasISO(state.dataRef, 6),
      data_fim: document.getElementById("rel-data-fim").value || state.dataRef,
      area_id: document.getElementById("rel-area").value,
      linha_id: document.getElementById("rel-linha").value,
    };
  }

  async function loadRelatorios() {
    try {
      const params = getRelatorioParams();
      const rel = await Api.getRelatorio(params);
      const k = rel.kpis;

      document.getElementById("rel-kpi-assaltos").textContent = k.assaltos;
      document.getElementById("rel-kpi-trocas").textContent = k.trocas;
      document.getElementById("rel-kpi-sinistros").textContent = k.sinistros;
      document.getElementById("rel-kpi-faltas").textContent = k.faltas_total;
      document.getElementById("rel-kpi-faltas-sub").textContent = `Efetivo: ${k.faltas_efetivo} • Manual: ${k.faltas_manuais}`;
      document.getElementById("rel-kpi-efetivo").textContent = `${k.efetivo_medio_pct}%`;
      document.getElementById("rel-kpi-desvios-sub").textContent = `Desvios no período: ${k.desvios}`;
      document.getElementById("rel-total-rows").textContent = rel.ocorrencias.length;

      const tbody = document.getElementById("rel-tbody");
      if (!rel.ocorrencias.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-state">Nenhuma ocorrência encontrada para o período e filtros selecionados.</td></tr>`;
        return;
      }

      tbody.innerHTML = rel.ocorrencias
        .map((oc) => {
          const carros =
            oc.tipo === "TROCA"
              ? `${escapeHtml(oc.carro_retirado || "—")} → ${escapeHtml(oc.carro_substituto || "—")}`
              : escapeHtml(oc.carro_retirado || "—");
          return `
            <tr>
              <td class="mono" style="white-space:nowrap;">${fmtDataBR(oc.data_ref)} ${escapeHtml(oc.hora)}</td>
              <td>
                <span class="badge badge-neutral mono">${escapeHtml(oc.area_codigo)}</span>
                ${oc.linha_codigo ? `<span class="mono" style="margin-left:5px;">L.${escapeHtml(oc.linha_codigo)}</span>` : ""}
              </td>
              <td><span class="badge badge-${oc.tipo}">${oc.tipo}</span></td>
              <td class="mono">${carros}</td>
              <td>${escapeHtml([oc.local_trecho, oc.motivo].filter(Boolean).join(" • ") || "—")}</td>
              <td>${escapeHtml(oc.resumo || oc.observacoes || "—")}</td>
            </tr>`;
        })
        .join("");
    } catch (err) {
      toast(`Erro ao gerar relatório: ${err.message}`, "danger");
    }
  }

  function setupRelatoriosEvents() {
    document.getElementById("rel-data-ini").value = subtrairDiasISO(state.dataRef, 6);
    document.getElementById("rel-data-fim").value = state.dataRef;

    document.getElementById("rel-area").addEventListener("change", (e) => {
      popularLinhasSelect("rel-linha", e.target.value, true);
    });

    document.getElementById("btn-aplicar-relatorio").addEventListener("click", loadRelatorios);

    document.getElementById("btn-exportar-csv").addEventListener("click", () => {
      window.location.href = Api.getUrlExportarCSV(getRelatorioParams());
    });

    document.getElementById("btn-copiar-whatsapp").addEventListener("click", async () => {
      try {
        const res = await Api.getResumoWhatsapp(getRelatorioParams());
        document.getElementById("whatsapp-preview-text").textContent = res.texto;
        document.getElementById("modal-whatsapp").classList.add("open");
      } catch (err) {
        toast(err.message, "danger");
      }
    });

    document.getElementById("btn-close-whatsapp").addEventListener("click", () => {
      document.getElementById("modal-whatsapp").classList.remove("open");
    });

    document.getElementById("btn-copy-whatsapp-text").addEventListener("click", async () => {
      const txt = document.getElementById("whatsapp-preview-text").textContent;
      try {
        await navigator.clipboard.writeText(txt);
        toast("Resumo copiado! Pronto para colar no WhatsApp ou E-mail.", "ok");
      } catch {
        toast("Selecione o texto e pressione Ctrl+C para copiar.", "warn");
      }
    });
  }

  // =========================================================================
  // VIEW 5: CONFIGURAÇÕES (ÁREAS, LINHAS E RPA)
  // =========================================================================
  function renderAreasTable() {
    const tbody = document.getElementById("areas-tbody");
    if (!state.areas.length) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-state">Nenhuma área cadastrada.</td></tr>`;
      return;
    }
    tbody.innerHTML = state.areas
      .map(
        (a) => `
        <tr>
          <td class="mono"><strong>${escapeHtml(a.codigo)}</strong></td>
          <td>
            <div>${escapeHtml(a.nome)}</div>
            <div class="text-muted" style="font-size:11.5px;">${a.total_linhas || 0} linha(s)</div>
          </td>
          <td class="mono">${a.meta_efetivo}%</td>
          <td style="text-align:right; white-space:nowrap;">
            <button class="btn btn-secondary btn-sm" data-edit-area="${a.id}">Editar</button>
            <button class="btn btn-danger btn-sm" data-del-area="${a.id}">Excluir</button>
          </td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll("[data-edit-area]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const a = state.areas.find((x) => x.id === Number(btn.dataset.editArea));
        if (!a) return;
        document.getElementById("area-id").value = a.id;
        document.getElementById("area-codigo").value = a.codigo;
        document.getElementById("area-nome").value = a.nome;
        document.getElementById("area-desc").value = a.descricao || "";
        document.getElementById("area-meta").value = a.meta_efetivo;
        document.getElementById("btn-save-area").textContent = "Atualizar Área";
        document.getElementById("btn-cancel-area").style.display = "inline-flex";
      });
    });

    tbody.querySelectorAll("[data-del-area]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Remover esta área também removerá as linhas e registros vinculados a ela. Continuar?")) return;
        try {
          await Api.deleteArea(Number(btn.dataset.delArea));
          toast("Área removida.", "ok");
          await loadAreasELinhas();
          renderAreasTable();
          renderLinhasTable();
        } catch (err) {
          toast(err.message, "danger");
        }
      });
    });
  }

  function renderLinhasTable() {
    const tbody = document.getElementById("linhas-tbody");
    if (!state.linhas.length) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-state">Nenhuma linha cadastrada.</td></tr>`;
      return;
    }
    tbody.innerHTML = state.linhas
      .map(
        (l) => `
        <tr>
          <td>
            <strong class="mono">${escapeHtml(l.codigo)}</strong>
            <div class="text-muted" style="font-size:11.5px;">${escapeHtml(l.descricao)}</div>
          </td>
          <td><span class="badge badge-neutral mono">${escapeHtml(l.area_codigo)}</span></td>
          <td class="mono">${l.frota_padrao}</td>
          <td style="text-align:right; white-space:nowrap;">
            <button class="btn btn-secondary btn-sm" data-edit-linha="${l.id}">Editar</button>
            <button class="btn btn-danger btn-sm" data-del-linha="${l.id}">Excluir</button>
          </td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll("[data-edit-linha]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const l = state.linhas.find((x) => x.id === Number(btn.dataset.editLinha));
        if (!l) return;
        document.getElementById("linha-id").value = l.id;
        document.getElementById("linha-area").value = l.area_id;
        document.getElementById("linha-codigo").value = l.codigo;
        document.getElementById("linha-desc").value = l.descricao;
        document.getElementById("linha-frota").value = l.frota_padrao;
        document.getElementById("btn-save-linha").textContent = "Atualizar Linha";
        document.getElementById("btn-cancel-linha").style.display = "inline-flex";
      });
    });

    tbody.querySelectorAll("[data-del-linha]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Deseja remover esta linha?")) return;
        try {
          await Api.deleteLinha(Number(btn.dataset.delLinha));
          toast("Linha removida.", "ok");
          await loadAreasELinhas();
          renderAreasTable();
          renderLinhasTable();
        } catch (err) {
          toast(err.message, "danger");
        }
      });
    });
  }

  function setupConfigEvents() {
    const resetAreaForm = () => {
      document.getElementById("form-area").reset();
      document.getElementById("area-id").value = "";
      document.getElementById("area-meta").value = 95;
      document.getElementById("btn-save-area").textContent = "Salvar Área";
      document.getElementById("btn-cancel-area").style.display = "none";
    };

    const resetLinhaForm = () => {
      document.getElementById("form-linha").reset();
      document.getElementById("linha-id").value = "";
      document.getElementById("linha-frota").value = 10;
      document.getElementById("btn-save-linha").textContent = "Salvar Linha";
      document.getElementById("btn-cancel-linha").style.display = "none";
    };

    document.getElementById("btn-cancel-area").addEventListener("click", resetAreaForm);
    document.getElementById("btn-cancel-linha").addEventListener("click", resetLinhaForm);

    document.getElementById("form-area").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("area-id").value;
      const payload = {
        codigo: document.getElementById("area-codigo").value,
        nome: document.getElementById("area-nome").value,
        descricao: document.getElementById("area-desc").value,
        meta_efetivo: Number(document.getElementById("area-meta").value || 95),
      };
      try {
        if (id) await Api.updateArea(id, payload);
        else await Api.createArea(payload);
        toast(id ? "Área atualizada!" : "Área cadastrada!", "ok");
        resetAreaForm();
        await loadAreasELinhas();
        renderAreasTable();
      } catch (err) {
        toast(err.message, "danger");
      }
    });

    document.getElementById("form-linha").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("linha-id").value;
      const payload = {
        area_id: Number(document.getElementById("linha-area").value),
        codigo: document.getElementById("linha-codigo").value,
        descricao: document.getElementById("linha-desc").value,
        frota_padrao: Number(document.getElementById("linha-frota").value || 0),
      };
      try {
        if (id) await Api.updateLinha(id, payload);
        else await Api.createLinha(payload);
        toast(id ? "Linha atualizada!" : "Linha cadastrada!", "ok");
        resetLinhaForm();
        await loadAreasELinhas();
        renderAreasTable();
        renderLinhasTable();
      } catch (err) {
        toast(err.message, "danger");
      }
    });

    document.getElementById("form-rpa-config").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await Api.saveConfigRPA({
          url: document.getElementById("rpa-url").value,
          url_efetivo: document.getElementById("rpa-url-efetivo").value,
          usuario: document.getElementById("rpa-usuario").value,
          senha: document.getElementById("rpa-senha").value,
          mock_mode: document.getElementById("rpa-mock-mode").checked,
          headless: document.getElementById("rpa-headless").checked,
        });
        document.getElementById("rpa-senha").value = "";
        toast("Credenciais e opções do RPA salvas no arquivo .env local!", "ok");
        await loadStatusRPA();
      } catch (err) {
        toast(err.message, "danger");
      }
    });

    document.getElementById("btn-testar-mock").addEventListener("click", () => executarColetaRPA(true));
  }

  // =========================================================================
  // BOOTSTRAP DA APLICAÇÃO
  // =========================================================================
  async function init() {
    iniciarRelogio();
    setupNavigation();
    setupDashboardEvents();
    setupDiarioEvents();
    setupEfetivoEvents();
    setupRelatoriosEvents();
    setupConfigEvents();

    await loadAreasELinhas();
    resetFormOcorrencia();
    await loadStatusRPA();
    await loadDashboard();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
