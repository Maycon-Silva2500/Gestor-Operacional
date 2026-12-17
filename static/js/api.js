/**
 * api.js — Cliente HTTP modular para comunicação com o backend Flask local.
 */

const Api = (() => {
  async function request(url, options = {}) {
    const config = {
      headers: { "Content-Type": "application/json" },
      ...options,
    };
    const resp = await fetch(url, config);
    const contentType = resp.headers.get("content-type") || "";
    const payload = contentType.includes("application/json") ? await resp.json() : await resp.text();

    if (!resp.ok) {
      const msg = (payload && (payload.erro || payload.mensagem)) || `Erro HTTP ${resp.status}`;
      throw new Error(msg);
    }
    return payload;
  }

  function buildQuery(params) {
    const qs = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== "") {
        qs.append(k, String(v));
      }
    });
    const str = qs.toString();
    return str ? `?${str}` : "";
  }

  return {
    // Áreas
    getAreas: () => request("/api/areas"),
    createArea: (data) => request("/api/areas", { method: "POST", body: JSON.stringify(data) }),
    updateArea: (id, data) => request(`/api/areas/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    deleteArea: (id) => request(`/api/areas/${id}`, { method: "DELETE" }),

    // Linhas
    getLinhas: (areaId) => request(`/api/linhas${buildQuery({ area_id: areaId })}`),
    createLinha: (data) => request("/api/linhas", { method: "POST", body: JSON.stringify(data) }),
    updateLinha: (id, data) => request(`/api/linhas/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    deleteLinha: (id) => request(`/api/linhas/${id}`, { method: "DELETE" }),

    // Diário de Bordo
    getOcorrencias: (params) => request(`/api/ocorrencias${buildQuery(params)}`),
    createOcorrencia: (data) => request("/api/ocorrencias", { method: "POST", body: JSON.stringify(data) }),
    updateOcorrencia: (id, data) => request(`/api/ocorrencias/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    deleteOcorrencia: (id) => request(`/api/ocorrencias/${id}`, { method: "DELETE" }),

    // Efetivo & RPA
    getEfetivo: (params) => request(`/api/efetivo${buildQuery(params)}`),
    saveEfetivoManual: (data) => request("/api/efetivo/manual", { method: "POST", body: JSON.stringify(data) }),
    executarRPA: (data) => request("/api/rpa/executar", { method: "POST", body: JSON.stringify(data) }),
    getStatusRPA: () => request("/api/rpa/status"),
    saveConfigRPA: (data) => request("/api/rpa/config", { method: "POST", body: JSON.stringify(data) }),

    // Relatórios
    getRelatorio: (params) => request(`/api/relatorios${buildQuery(params)}`),
    getResumoWhatsapp: (params) => request(`/api/relatorios/resumo-whatsapp${buildQuery(params)}`),
    getUrlExportarCSV: (params) => `/api/relatorios/exportar-csv${buildQuery(params)}`,
  };
})();
