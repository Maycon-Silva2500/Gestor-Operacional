"""
app.py — Servidor local Flask do App de Apoio Operacional & Diário de Bordo (CCO).

Fornece:
- API REST completa para Áreas, Linhas, Diário de Bordo, Quadro de Efetivo e Relatórios
- Orquestração do Robô RPA (Playwright / Modo Mock) com agendamento automático
- Exportação de relatórios em CSV (padrão Excel Brasil) e resumo formatado para WhatsApp/E-mail
- Interface Web servida diretamente em http://localhost:5000
"""

import csv
import io
import os
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional

from dotenv import load_dotenv, set_key
from flask import Flask, Response, jsonify, request, send_from_directory

import database as db
import scraper_gestao as scraper

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
STATIC_DIR = os.path.join(BASE_DIR, "static")

load_dotenv(ENV_PATH, override=True)

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
app.config["JSON_SORT_KEYS"] = False


# =============================================================================
# GERENCIADOR DE AGENDAMENTO AUTOMÁTICO DO ROBÔ RPA
# =============================================================================

class RPAScheduler:
    """Agendador leve em segundo plano para atualização periódica do Quadro de Efetivo."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._wake_event = threading.Event()
        self._running_rpa = False
        self.ultima_execucao: Optional[str] = None
        self.proxima_execucao: Optional[str] = None
        self.ultimo_resultado: Dict[str, Any] = {}
        self.area_id_agendada: Optional[int] = None
        self._thread = threading.Thread(target=self._loop, daemon=True, name="RPAScheduler")

    def iniciar(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def notificar_mudanca(self) -> None:
        self._wake_event.set()

    def executar_coleta(
        self,
        area_id: Optional[int] = None,
        data_ref: Optional[str] = None,
        forcar_mock: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Executa a coleta do efetivo garantindo exclusão mútua (sem execuções simultâneas)."""
        if not self._lock.acquire(blocking=False):
            return {
                "ok": False,
                "modo": "OCUPADO",
                "mensagem": "Já existe uma coleta em andamento. Aguarde a finalização.",
                "linhas_coletadas": 0,
            }

        self._running_rpa = True
        try:
            data_alvo = data_ref or date.today().isoformat()
            linhas = db.listar_linhas(area_id=area_id)
            resultado = scraper.coletar_efetivo_gestao(
                linhas_alvo=linhas,
                data_ref=data_alvo,
                forcar_mock=forcar_mock,
            )

            linhas_salvas = 0
            if resultado["ok"] and resultado["itens"]:
                origem = "MOCK" if resultado["modo"] == "MOCK" else "RPA"
                linhas_salvas = db.salvar_efetivo_lote(data_alvo, resultado["itens"], origem=origem)

            status_log = "SUCESSO" if resultado["ok"] else "ERRO"
            db.registrar_log_rpa(
                area_id=area_id,
                modo=resultado["modo"],
                status=status_log,
                linhas_coletadas=linhas_salvas,
                mensagem=resultado["mensagem"],
            )

            self.ultima_execucao = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
            self.ultimo_resultado = {
                "ok": resultado["ok"],
                "modo": resultado["modo"],
                "mensagem": resultado["mensagem"],
                "linhas_coletadas": linhas_salvas,
                "data_ref": data_alvo,
            }
            return self.ultimo_resultado
        finally:
            self._running_rpa = False
            self._lock.release()

    def _loop(self) -> None:
        while True:
            self._wake_event.clear()
            cfg = db.obter_configuracoes()
            ativo = cfg.get("rpa_auto_enabled", "false").lower() == "true"
            intervalo_min = max(1, int(cfg.get("rpa_interval_minutes", "15") or 15))

            if not ativo:
                self.proxima_execucao = None
                self._wake_event.wait(timeout=30)
                continue

            prox = datetime.now() + timedelta(minutes=intervalo_min)
            self.proxima_execucao = prox.strftime("%H:%M:%S")

            # Aguarda o intervalo ou até o usuário alterar a configuração
            acordou = self._wake_event.wait(timeout=intervalo_min * 60)
            if acordou:
                continue

            # Recheca se ainda está ativo após a espera
            cfg_now = db.obter_configuracoes()
            if cfg_now.get("rpa_auto_enabled", "false").lower() == "true":
                self.executar_coleta(area_id=self.area_id_agendada)


scheduler = RPAScheduler()


# =============================================================================
# ROTA PRINCIPAL (SPA)
# =============================================================================

@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


# =============================================================================
# API: ÁREAS OPERACIONAIS
# =============================================================================

@app.route("/api/areas", methods=["GET"])
def api_listar_areas():
    return jsonify(db.listar_areas())


@app.route("/api/areas", methods=["POST"])
def api_criar_area():
    data = request.get_json(silent=True) or {}
    codigo = (data.get("codigo") or "").strip()
    nome = (data.get("nome") or "").strip()
    if not codigo or not nome:
        return jsonify({"erro": "Código e Nome da área são obrigatórios."}), 400
    try:
        area = db.criar_area(
            codigo=codigo,
            nome=nome,
            descricao=data.get("descricao", ""),
            meta_efetivo=float(data.get("meta_efetivo", 95.0)),
        )
        return jsonify(area), 201
    except sqlite3.IntegrityError:
        return jsonify({"erro": f"Já existe uma área com o código '{codigo.upper()}'."}), 409


@app.route("/api/areas/<int:area_id>", methods=["PUT"])
def api_atualizar_area(area_id: int):
    data = request.get_json(silent=True) or {}
    codigo = (data.get("codigo") or "").strip()
    nome = (data.get("nome") or "").strip()
    if not codigo or not nome:
        return jsonify({"erro": "Código e Nome da área são obrigatórios."}), 400
    try:
        area = db.atualizar_area(
            area_id=area_id,
            codigo=codigo,
            nome=nome,
            descricao=data.get("descricao", ""),
            meta_efetivo=float(data.get("meta_efetivo", 95.0)),
        )
        if not area:
            return jsonify({"erro": "Área não encontrada."}), 404
        return jsonify(area)
    except sqlite3.IntegrityError:
        return jsonify({"erro": f"Já existe outra área com o código '{codigo.upper()}'."}), 409


@app.route("/api/areas/<int:area_id>", methods=["DELETE"])
def api_remover_area(area_id: int):
    if db.remover_area(area_id):
        return jsonify({"ok": True})
    return jsonify({"erro": "Área não encontrada."}), 404


# =============================================================================
# API: LINHAS
# =============================================================================

@app.route("/api/linhas", methods=["GET"])
def api_listar_linhas():
    area_id = request.args.get("area_id", type=int)
    return jsonify(db.listar_linhas(area_id=area_id))


@app.route("/api/linhas", methods=["POST"])
def api_criar_linha():
    data = request.get_json(silent=True) or {}
    area_id = data.get("area_id")
    codigo = (data.get("codigo") or "").strip()
    descricao = (data.get("descricao") or "").strip()
    if not area_id or not codigo or not descricao:
        return jsonify({"erro": "Área, Código e Descrição da linha são obrigatórios."}), 400
    try:
        linha = db.criar_linha(
            area_id=int(area_id),
            codigo=codigo,
            descricao=descricao,
            frota_padrao=int(data.get("frota_padrao") or 0),
        )
        return jsonify(linha), 201
    except sqlite3.IntegrityError:
        return jsonify({"erro": f"A linha '{codigo.upper()}' já está cadastrada nesta área."}), 409


@app.route("/api/linhas/<int:linha_id>", methods=["PUT"])
def api_atualizar_linha(linha_id: int):
    data = request.get_json(silent=True) or {}
    area_id = data.get("area_id")
    codigo = (data.get("codigo") or "").strip()
    descricao = (data.get("descricao") or "").strip()
    if not area_id or not codigo or not descricao:
        return jsonify({"erro": "Área, Código e Descrição da linha são obrigatórios."}), 400
    try:
        linha = db.atualizar_linha(
            linha_id=linha_id,
            area_id=int(area_id),
            codigo=codigo,
            descricao=descricao,
            frota_padrao=int(data.get("frota_padrao") or 0),
        )
        if not linha:
            return jsonify({"erro": "Linha não encontrada."}), 404
        return jsonify(linha)
    except sqlite3.IntegrityError:
        return jsonify({"erro": f"Já existe a linha '{codigo.upper()}' nesta área."}), 409


@app.route("/api/linhas/<int:linha_id>", methods=["DELETE"])
def api_remover_linha(linha_id: int):
    if db.remover_linha(linha_id):
        return jsonify({"ok": True})
    return jsonify({"erro": "Linha não encontrada."}), 404


# =============================================================================
# API: DIÁRIO DE BORDO (OCORRÊNCIAS)
# =============================================================================

@app.route("/api/ocorrencias", methods=["GET"])
def api_listar_ocorrencias():
    data_ref = request.args.get("data_ref")
    data_inicio = request.args.get("data_inicio") or data_ref
    data_fim = request.args.get("data_fim") or data_ref
    area_id = request.args.get("area_id", type=int)
    linha_id = request.args.get("linha_id", type=int)
    tipo = request.args.get("tipo")
    busca = request.args.get("busca")

    return jsonify(
        db.listar_ocorrencias(
            data_inicio=data_inicio,
            data_fim=data_fim,
            area_id=area_id,
            linha_id=linha_id,
            tipo=tipo,
            busca=busca,
        )
    )


@app.route("/api/ocorrencias", methods=["POST"])
def api_criar_ocorrencia():
    data = request.get_json(silent=True) or {}
    if not data.get("area_id") or not data.get("tipo"):
        return jsonify({"erro": "Área e Tipo de ocorrência são obrigatórios."}), 400
    if data["tipo"].upper() not in ("TROCA", "DESVIO", "FALTA", "ASSALTO", "SINISTRO"):
        return jsonify({"erro": "Tipo de ocorrência inválido."}), 400

    oc = db.criar_ocorrencia(data)
    return jsonify(oc), 201


@app.route("/api/ocorrencias/<int:oc_id>", methods=["PUT"])
def api_atualizar_ocorrencia(oc_id: int):
    data = request.get_json(silent=True) or {}
    if not data.get("area_id") or not data.get("tipo"):
        return jsonify({"erro": "Área e Tipo de ocorrência são obrigatórios."}), 400
    oc = db.atualizar_ocorrencia(oc_id, data)
    if not oc:
        return jsonify({"erro": "Ocorrência não encontrada."}), 404
    return jsonify(oc)


@app.route("/api/ocorrencias/<int:oc_id>", methods=["DELETE"])
def api_remover_ocorrencia(oc_id: int):
    if db.remover_ocorrencia(oc_id):
        return jsonify({"ok": True})
    return jsonify({"erro": "Ocorrência não encontrada."}), 404


# =============================================================================
# API: QUADRO DE EFETIVO & ROBÔ RPA ("GESTÃO DE PROCESSOS")
# =============================================================================

@app.route("/api/efetivo", methods=["GET"])
def api_obter_efetivo():
    data_ref = request.args.get("data_ref") or date.today().isoformat()
    area_id = request.args.get("area_id", type=int)
    return jsonify(db.obter_efetivo(data_ref=data_ref, area_id=area_id))


@app.route("/api/efetivo/manual", methods=["POST"])
def api_salvar_efetivo_manual():
    """Permite ajuste manual pontual de Previstos/Realizados caso o operador precise corrigir."""
    data = request.get_json(silent=True) or {}
    data_ref = data.get("data_ref") or date.today().isoformat()
    if not data.get("area_id") or not data.get("linha_id"):
        return jsonify({"erro": "area_id e linha_id são obrigatórios."}), 400

    db.salvar_efetivo_lote(
        data_ref=data_ref,
        itens=[
            {
                "area_id": int(data["area_id"]),
                "linha_id": int(data["linha_id"]),
                "previstos": int(data.get("previstos", 0)),
                "realizados": int(data.get("realizados", 0)),
                "pegadas": data.get("pegadas", []),
            }
        ],
        origem="MANUAL",
    )
    return jsonify({"ok": True})


@app.route("/api/rpa/executar", methods=["POST"])
def api_executar_rpa():
    data = request.get_json(silent=True) or {}
    area_id = data.get("area_id")
    area_id = int(area_id) if area_id else None
    data_ref = data.get("data_ref") or date.today().isoformat()
    forcar_mock = data.get("forcar_mock")

    resultado = scheduler.executar_coleta(
        area_id=area_id,
        data_ref=data_ref,
        forcar_mock=forcar_mock,
    )
    status_code = 200 if resultado.get("ok") else 400
    return jsonify(resultado), status_code


@app.route("/api/rpa/status", methods=["GET"])
def api_status_rpa():
    cfg_db = db.obter_configuracoes()
    cfg_env = scraper.carregar_config_rpa()
    return jsonify(
        {
            "executando": scheduler._running_rpa,
            "ultima_execucao": scheduler.ultima_execucao,
            "proxima_execucao": scheduler.proxima_execucao,
            "ultimo_resultado": scheduler.ultimo_resultado,
            "agendamento": {
                "ativo": cfg_db.get("rpa_auto_enabled", "false").lower() == "true",
                "intervalo_minutos": int(cfg_db.get("rpa_interval_minutes", "15") or 15),
                "area_id": scheduler.area_id_agendada,
            },
            "credenciais": {
                "url": cfg_env["url"],
                "url_efetivo": cfg_env["url_efetivo"],
                "usuario": cfg_env["usuario"],
                "senha_configurada": bool(cfg_env["senha"]),
                "mock_mode": cfg_env["mock_mode"],
                "headless": cfg_env["headless"],
            },
            "logs": db.listar_logs_rpa(limite=12),
        }
    )


@app.route("/api/rpa/config", methods=["POST"])
def api_salvar_config_rpa():
    """Atualiza agendamento no SQLite e credenciais locais no arquivo .env."""
    data = request.get_json(silent=True) or {}

    if "agendamento_ativo" in data:
        db.salvar_configuracao("rpa_auto_enabled", "true" if data["agendamento_ativo"] else "false")
    if "intervalo_minutos" in data:
        intervalo = max(1, min(240, int(data["intervalo_minutos"] or 15)))
        db.salvar_configuracao("rpa_interval_minutes", str(intervalo))
    if "area_id_agendada" in data:
        val = data["area_id_agendada"]
        scheduler.area_id_agendada = int(val) if val else None

    # Persiste credenciais e flags no .env local (cria o arquivo se não existir)
    if not os.path.exists(ENV_PATH):
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write("# Configurações locais do App Operacional CCO\n")

    env_updates = {
        "GESTAO_URL": data.get("url"),
        "GESTAO_URL_EFETIVO": data.get("url_efetivo"),
        "GESTAO_USUARIO": data.get("usuario"),
    }
    for chave, valor in env_updates.items():
        if valor is not None:
            set_key(ENV_PATH, chave, str(valor).strip())

    # Só sobrescreve a senha se o usuário digitou uma nova
    if data.get("senha"):
        set_key(ENV_PATH, "GESTAO_SENHA", str(data["senha"]))

    if "mock_mode" in data:
        set_key(ENV_PATH, "RPA_MOCK_MODE", "true" if data["mock_mode"] else "false")
    if "headless" in data:
        set_key(ENV_PATH, "RPA_HEADLESS", "true" if data["headless"] else "false")

    scheduler.notificar_mudanca()
    return jsonify({"ok": True, "mensagem": "Configurações locais do RPA salvas com sucesso."})


# =============================================================================
# API: RELATÓRIOS CONSOLIDADOS E EXPORTAÇÃO
# =============================================================================

@app.route("/api/relatorios", methods=["GET"])
def api_relatorios():
    hoje = date.today()
    data_fim = request.args.get("data_fim") or hoje.isoformat()
    data_inicio = request.args.get("data_inicio") or (hoje - timedelta(days=6)).isoformat()
    area_id = request.args.get("area_id", type=int)
    linha_id = request.args.get("linha_id", type=int)

    rel = db.gerar_relatorio_consolidado(
        data_inicio=data_inicio,
        data_fim=data_fim,
        area_id=area_id,
        linha_id=linha_id,
    )
    return jsonify(rel)


@app.route("/api/relatorios/exportar-csv", methods=["GET"])
def api_exportar_csv():
    hoje = date.today()
    data_fim = request.args.get("data_fim") or hoje.isoformat()
    data_inicio = request.args.get("data_inicio") or (hoje - timedelta(days=6)).isoformat()
    area_id = request.args.get("area_id", type=int)
    linha_id = request.args.get("linha_id", type=int)

    rel = db.gerar_relatorio_consolidado(data_inicio, data_fim, area_id, linha_id)

    output = io.StringIO()
    # BOM UTF-8 para abrir com acentuação perfeita no Excel Windows
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";")

    writer.writerow(["RELATÓRIO OPERACIONAL CONSOLIDADO"])
    writer.writerow(["Período", f"{data_inicio} a {data_fim}"])
    writer.writerow([])
    writer.writerow(["INDICADOR", "TOTAL"])
    kpis = rel["kpis"]
    writer.writerow(["Assaltos", kpis["assaltos"]])
    writer.writerow(["Trocas de Carros", kpis["trocas"]])
    writer.writerow(["Sinistros", kpis["sinistros"]])
    writer.writerow(["Desvios de Itinerário", kpis["desvios"]])
    writer.writerow(["Faltas (Quadro de Efetivo)", kpis["faltas_efetivo"]])
    writer.writerow(["Faltas (Diário de Bordo Manual)", kpis["faltas_manuais"]])
    writer.writerow(["Faltas Consolidadas", kpis["faltas_total"]])
    writer.writerow(["Efetivo Médio (%)", f"{kpis['efetivo_medio_pct']}%"])
    writer.writerow([])

    writer.writerow([
        "Data", "Hora", "Hora Fim", "Área", "Linha", "Tipo",
        "Carro Retirado/Envolvido", "Carro Substituto", "Local / Trecho",
        "Motivo", "Gravidade", "Qtd", "Resumo", "Observações",
    ])
    for oc in rel["ocorrencias"]:
        writer.writerow([
            oc["data_ref"],
            oc["hora"],
            oc["hora_fim"],
            oc["area_codigo"],
            oc.get("linha_codigo") or "",
            oc["tipo"],
            oc["carro_retirado"],
            oc["carro_substituto"],
            oc["local_trecho"],
            oc["motivo"],
            oc["gravidade"],
            oc["quantidade"],
            oc["resumo"],
            oc["observacoes"],
        ])

    filename = f"relatorio_operacional_{data_inicio}_a_{data_fim}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/api/relatorios/resumo-whatsapp", methods=["GET"])
def api_resumo_whatsapp():
    hoje = date.today()
    data_fim = request.args.get("data_fim") or hoje.isoformat()
    data_inicio = request.args.get("data_inicio") or hoje.isoformat()
    area_id = request.args.get("area_id", type=int)
    linha_id = request.args.get("linha_id", type=int)

    rel = db.gerar_relatorio_consolidado(data_inicio, data_fim, area_id, linha_id)
    efetivo_hoje = db.obter_efetivo(data_ref=data_fim, area_id=area_id)

    area_label = "Todas as Áreas"
    if area_id:
        areas = db.listar_areas()
        for a in areas:
            if a["id"] == area_id:
                area_label = f"{a['codigo']} — {a['nome']}"
                break

    def fmt_data(iso_str: str) -> str:
        try:
            return datetime.strptime(iso_str, "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return iso_str

    k = rel["kpis"]
    ef_res = efetivo_hoje["resumo"]
    periodo_txt = (
        fmt_data(data_inicio)
        if data_inicio == data_fim
        else f"{fmt_data(data_inicio)} a {fmt_data(data_fim)}"
    )

    linhas_msg = [
        f"*RELATÓRIO OPERACIONAL — CCO*",
        f"Período: {periodo_txt}",
        f"Escopo: {area_label}",
        "",
        "*QUADRO DE EFETIVO (Data Base)*",
        f"- Previstos: {ef_res['previstos']} carros",
        f"- Realizados: {ef_res['realizados']} carros",
        f"- Faltas no Efetivo: {ef_res['faltas']}",
        f"- % Efetivo: {ef_res['percentual']}% (Meta: {ef_res['meta_efetivo']}%)",
        "",
        "*INDICADORES DO PERÍODO*",
        f"- Assaltos: {k['assaltos']}",
        f"- Sinistros: {k['sinistros']}",
        f"- Trocas de Carros: {k['trocas']}",
        f"- Desvios de Itinerário: {k['desvios']}",
        f"- Faltas Consolidadas: {k['faltas_total']} (Efetivo: {k['faltas_efetivo']} | Manual: {k['faltas_manuais']})",
    ]

    if rel["ocorrencias"]:
        linhas_msg.append("")
        linhas_msg.append(f"*PRINCIPAIS OCORRÊNCIAS ({len(rel['ocorrencias'])})*")
        for oc in rel["ocorrencias"][:12]:
            linha_str = f"L.{oc['linha_codigo']}" if oc.get("linha_codigo") else oc["area_codigo"]
            detalhe = oc["resumo"] or oc["motivo"] or oc["local_trecho"] or "Sem resumo"
            linhas_msg.append(f"• [{oc['hora']}] {oc['tipo']} ({linha_str}): {detalhe}")
        if len(rel["ocorrencias"]) > 12:
            linhas_msg.append(f"... e mais {len(rel['ocorrencias']) - 12} registro(s).")

    linhas_msg.append("")
    linhas_msg.append(f"_Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}_")

    return jsonify({"texto": "\n".join(linhas_msg)})


# =============================================================================
# INICIALIZAÇÃO
# =============================================================================

db.init_db()
scheduler.iniciar()

if __name__ == "__main__":
    port = int(os.getenv("APP_PORT", "5000"))
    print(f"\n[CCO Operacional] Servidor iniciado em http://localhost:{port}")
    print("[CCO Operacional] Pressione CTRL+C para encerrar.\n")
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
