"""
database.py — Camada de persistência SQLite local do App de Apoio Operacional (CCO).

Armazena o banco de dados diretamente na pasta local do projeto (data/operacional.db),
sem necessidade de servidor externo.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "operacional.db")


@contextmanager
def get_db():
    """Abre uma conexão SQLite configurada com Row factory e integridade referencial."""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = DELETE;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Cria as tabelas do sistema caso ainda não existam e carrega dados iniciais de exemplo."""
    with get_db() as conn:
        conn.executescript(
            """
            -- 1. Áreas Operacionais (ex: Área A01, Área A02)
            CREATE TABLE IF NOT EXISTS areas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT NOT NULL UNIQUE,
                nome TEXT NOT NULL,
                descricao TEXT DEFAULT '',
                meta_efetivo REAL DEFAULT 95.0,
                criado_em TEXT DEFAULT (datetime('now', 'localtime'))
            );

            -- 2. Linhas vinculadas a cada Área
            CREATE TABLE IF NOT EXISTS linhas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                area_id INTEGER NOT NULL,
                codigo TEXT NOT NULL,
                descricao TEXT NOT NULL,
                frota_padrao INTEGER DEFAULT 0,
                ativa INTEGER DEFAULT 1,
                criado_em TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE(area_id, codigo),
                FOREIGN KEY (area_id) REFERENCES areas(id) ON DELETE CASCADE
            );

            -- 3. Diário de Bordo (Trocas, Desvios, Faltas manuais, Assaltos, Sinistros)
            CREATE TABLE IF NOT EXISTS ocorrencias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_ref TEXT NOT NULL,                -- YYYY-MM-DD
                hora TEXT NOT NULL,                    -- HH:MM
                hora_fim TEXT DEFAULT '',              -- HH:MM (usado em Desvios)
                area_id INTEGER NOT NULL,
                linha_id INTEGER,                      -- Opcional em ocorrências gerais da área
                tipo TEXT NOT NULL CHECK (
                    tipo IN ('TROCA', 'DESVIO', 'FALTA', 'ASSALTO', 'SINISTRO')
                ),
                carro_retirado TEXT DEFAULT '',        -- Usado em TROCA (ou carro envolvido)
                carro_substituto TEXT DEFAULT '',      -- Usado em TROCA
                local_trecho TEXT DEFAULT '',          -- Trecho afetado (DESVIO) ou Local (ASSALTO/SINISTRO)
                motivo TEXT DEFAULT '',                -- Motivo da troca / desvio / falta
                gravidade TEXT DEFAULT '',             -- LEVE, MEDIA, GRAVE (ASSALTO/SINISTRO)
                quantidade INTEGER DEFAULT 1,          -- Qtd de carros faltantes (FALTA) ou 1
                resumo TEXT DEFAULT '',                -- Resumo rápido da ocorrência
                observacoes TEXT DEFAULT '',           -- Detalhamento operacional
                criado_em TEXT DEFAULT (datetime('now', 'localtime')),
                atualizado_em TEXT DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (area_id) REFERENCES areas(id) ON DELETE CASCADE,
                FOREIGN KEY (linha_id) REFERENCES linhas(id) ON DELETE SET NULL
            );

            -- 4. Quadro de Efetivo por Linha e Data (alimentado pelo Robô RPA ou edição manual)
            CREATE TABLE IF NOT EXISTS efetivo_diario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_ref TEXT NOT NULL,                -- YYYY-MM-DD
                area_id INTEGER NOT NULL,
                linha_id INTEGER NOT NULL,
                previstos INTEGER NOT NULL DEFAULT 0,
                realizados INTEGER NOT NULL DEFAULT 0,
                faltas INTEGER NOT NULL DEFAULT 0,
                percentual REAL NOT NULL DEFAULT 0.0,
                origem TEXT DEFAULT 'RPA',             -- RPA, MOCK ou MANUAL
                atualizado_em TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE(data_ref, linha_id),
                FOREIGN KEY (area_id) REFERENCES areas(id) ON DELETE CASCADE,
                FOREIGN KEY (linha_id) REFERENCES linhas(id) ON DELETE CASCADE
            );

            -- 5. Horários de Pegada por Carro (detalhamento do efetivo coletado pelo RPA)
            CREATE TABLE IF NOT EXISTS efetivo_pegadas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                efetivo_id INTEGER NOT NULL,
                prefixo_carro TEXT NOT NULL,
                tabela TEXT DEFAULT '',
                horario_pegada TEXT NOT NULL,          -- HH:MM
                status TEXT DEFAULT 'EM_OPERACAO',     -- EM_OPERACAO, ATRASADO, FALTA
                FOREIGN KEY (efetivo_id) REFERENCES efetivo_diario(id) ON DELETE CASCADE
            );

            -- 6. Log de Execuções do Robô RPA
            CREATE TABLE IF NOT EXISTS rpa_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                executado_em TEXT DEFAULT (datetime('now', 'localtime')),
                area_id INTEGER,
                modo TEXT NOT NULL,                    -- MOCK ou PRODUCAO
                status TEXT NOT NULL,                  -- SUCESSO ou ERRO
                linhas_coletadas INTEGER DEFAULT 0,
                mensagem TEXT DEFAULT '',
                FOREIGN KEY (area_id) REFERENCES areas(id) ON DELETE SET NULL
            );

            -- 7. Configurações Locais (agendamento RPA, meta padrão, etc.)
            CREATE TABLE IF NOT EXISTS configuracoes (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            );

            -- Índices para performance em filtros e relatórios
            CREATE INDEX IF NOT EXISTS idx_ocorrencias_data_area ON ocorrencias(data_ref, area_id);
            CREATE INDEX IF NOT EXISTS idx_ocorrencias_tipo ON ocorrencias(tipo);
            CREATE INDEX IF NOT EXISTS idx_efetivo_data_area ON efetivo_diario(data_ref, area_id);
            CREATE INDEX IF NOT EXISTS idx_linhas_area ON linhas(area_id);
            """
        )

        # Configurações padrão
        defaults = {
            "rpa_auto_enabled": "false",
            "rpa_interval_minutes": "15",
            "rpa_mock_mode": "true",
            "meta_efetivo_global": "95",
        }
        for chave, valor in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES (?, ?)",
                (chave, valor),
            )

        # Se o banco estiver vazio, popula dados iniciais realistas de demonstração
        count_areas = conn.execute("SELECT COUNT(*) FROM areas").fetchone()[0]
        if count_areas == 0:
            _seed_initial_data(conn)


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    """Insere áreas, linhas, efetivo e ocorrências de exemplo para uso imediato."""
    areas_seed = [
        ("A01", "Área A01 — Zona Norte / Centro", "Operação troncal e alimentadoras Zona Norte", 95.0),
        ("A02", "Área A02 — Zona Sul / Terminal", "Corredores expressos e circulares Zona Sul", 95.0),
        ("A03", "Área A03 — Zona Leste / Integrada", "Linhas radiais e interbairros Zona Leste", 93.0),
    ]
    area_ids: Dict[str, int] = {}
    for codigo, nome, desc, meta in areas_seed:
        cur = conn.execute(
            "INSERT INTO areas (codigo, nome, descricao, meta_efetivo) VALUES (?, ?, ?, ?)",
            (codigo, nome, desc, meta),
        )
        area_ids[codigo] = cur.lastrowid

    linhas_seed = [
        ("A01", "101", "Terminal Norte / Centro via Av. Principal", 14),
        ("A01", "104", "Jardim América / Estação Central", 10),
        ("A01", "112", "Parque Industrial / Terminal Norte", 12),
        ("A01", "118", "Circular Vila Nova / Hospital", 8),
        ("A02", "201", "Terminal Sul / Centro Expresso", 16),
        ("A02", "205", "Praia Sul / Rodoviária", 11),
        ("A02", "210", "Bairro Universitário / Terminal Sul", 9),
        ("A03", "302", "Terminal Leste / Centro", 15),
        ("A03", "309", "Conjunto Esperança / Metrô Leste", 10),
    ]
    linha_ids: Dict[str, int] = {}
    for area_cod, cod, desc, frota in linhas_seed:
        cur = conn.execute(
            "INSERT INTO linhas (area_id, codigo, descricao, frota_padrao) VALUES (?, ?, ?, ?)",
            (area_ids[area_cod], cod, desc, frota),
        )
        linha_ids[cod] = cur.lastrowid

    hoje = date.today()
    hoje_str = hoje.isoformat()

    # Efetivo inicial para hoje (Área A01)
    efetivo_hoje = [
        ("A01", "101", 14, 13, [("4012", "T01", "04:40"), ("4018", "T02", "04:55"), ("4025", "T03", "05:10"), ("4031", "T04", "05:25")]),
        ("A01", "104", 10, 10, [("4102", "T01", "05:00"), ("4109", "T02", "05:20"), ("4115", "T03", "05:40")]),
        ("A01", "112", 12, 10, [("4201", "T01", "04:50"), ("4207", "T02", "05:15"), ("4214", "T03", "05:35")]),
        ("A01", "118", 8, 8, [("4304", "T01", "05:10"), ("4311", "T02", "05:30")]),
        ("A02", "201", 16, 15, [("5010", "T01", "04:45"), ("5014", "T02", "05:00")]),
        ("A02", "205", 11, 10, [("5103", "T01", "05:05"), ("5111", "T02", "05:25")]),
        ("A02", "210", 9, 9, [("5202", "T01", "05:15")]),
        ("A03", "302", 15, 13, [("6008", "T01", "04:50"), ("6019", "T02", "05:10")]),
        ("A03", "309", 10, 9, [("6104", "T01", "05:20")]),
    ]
    for area_cod, linha_cod, prev, real, pegadas in efetivo_hoje:
        faltas = max(0, prev - real)
        perc = round((real / prev) * 100, 1) if prev > 0 else 0.0
        cur = conn.execute(
            """
            INSERT INTO efetivo_diario (data_ref, area_id, linha_id, previstos, realizados, faltas, percentual, origem)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'MOCK')
            """,
            (hoje_str, area_ids[area_cod], linha_ids[linha_cod], prev, real, faltas, perc),
        )
        efetivo_id = cur.lastrowid
        for prefixo, tab, hora_p in pegadas:
            conn.execute(
                """
                INSERT INTO efetivo_pegadas (efetivo_id, prefixo_carro, tabela, horario_pegada, status)
                VALUES (?, ?, ?, ?, 'EM_OPERACAO')
                """,
                (efetivo_id, prefixo, tab, hora_p),
            )

    # Histórico de efetivo dos últimos 6 dias para o gráfico de Evolução Diária já nascer populado
    historico_deltas = [
        (6, 2, 1),
        (5, 3, 2),
        (4, 1, 1),
        (3, 4, 2),
        (2, 2, 0),
        (1, 3, 1),
    ]
    for dias_atras, faltas_101, faltas_112 in historico_deltas:
        d_str = (hoje - timedelta(days=dias_atras)).isoformat()
        for linha_cod, prev, faltas_v in [("101", 14, faltas_101), ("112", 12, faltas_112), ("104", 10, 0), ("118", 8, 0)]:
            real_v = max(0, prev - faltas_v)
            perc_v = round((real_v / prev) * 100, 1)
            conn.execute(
                """
                INSERT OR IGNORE INTO efetivo_diario (data_ref, area_id, linha_id, previstos, realizados, faltas, percentual, origem)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'MOCK')
                """,
                (d_str, area_ids["A01"], linha_ids[linha_cod], prev, real_v, faltas_v, perc_v),
            )

    # Ocorrências de exemplo (hoje e dias anteriores)
    ocorrencias_seed = [
        (hoje_str, "06:15", "", "A01", "101", "TROCA", "4012", "4099", "", "Superaquecimento do motor", "", 1, "Troca preventiva no Terminal Norte", "Carro recolhido à garagem; substituto assumiu viagem das 06:25 sem atraso."),
        (hoje_str, "07:40", "09:10", "A01", "112", "DESVIO", "", "", "Av. das Indústrias (altura nº 1400)", "Obra na pista", "", 1, "Desvio temporário sentido bairro", "Desviando pela Rua paralela conforme orientação da fiscalização."),
        (hoje_str, "08:05", "", "A01", "112", "FALTA", "", "", "Tabela T08", "Falta de motorista", "", 1, "Buraco na tabela T08 (pico manhã)", "Acionada reserva operacional para cobrir a próxima faixa."),
        (hoje_str, "10:20", "", "A01", "104", "SINISTRO", "4109", "", "Rotatória Jardim América", "Colisão leve lateral", "LEVE", 1, "Avaria leve em retrovisor sem vítimas", "Veículo seguiu operação após registro fotográfico."),
        ((hoje - timedelta(days=1)).isoformat(), "19:30", "", "A01", "101", "ASSALTO", "4025", "", "Ponto final Vila Esperança", "Assalto a mão armada", "GRAVE", 1, "Ocorrência registrada com BO", "Motorista ileso; carro recolhido para registro policial."),
        ((hoje - timedelta(days=2)).isoformat(), "14:10", "", "A01", "118", "TROCA", "4304", "4350", "", "Falha na porta traseira", "", 1, "Substituição no ponto central", "Manutenção acionada."),
        ((hoje - timedelta(days=3)).isoformat(), "11:00", "", "A02", "201", "SINISTRO", "5010", "", "Corredor Sul Km 4", "Abalroamento traseiro", "MEDIA", 1, "Sinistro sem feridos", "Guincho não necessário."),
    ]
    for (
        d_ref, hora, hora_fim, a_cod, l_cod, tipo, c_ret, c_sub, local_t, motivo, grav, qtd, resumo, obs
    ) in ocorrencias_seed:
        conn.execute(
            """
            INSERT INTO ocorrencias (
                data_ref, hora, hora_fim, area_id, linha_id, tipo,
                carro_retirado, carro_substituto, local_trecho, motivo,
                gravidade, quantidade, resumo, observacoes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                d_ref, hora, hora_fim, area_ids[a_cod], linha_ids[l_cod], tipo,
                c_ret, c_sub, local_t, motivo, grav, qtd, resumo, obs,
            ),
        )


# ---------------------------------------------------------------------------
# Helpers de Áreas e Linhas
# ---------------------------------------------------------------------------

def listar_areas() -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT a.*,
                   (SELECT COUNT(*) FROM linhas l WHERE l.area_id = a.id AND l.ativa = 1) AS total_linhas
            FROM areas a
            ORDER BY a.codigo ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def criar_area(codigo: str, nome: str, descricao: str = "", meta_efetivo: float = 95.0) -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO areas (codigo, nome, descricao, meta_efetivo) VALUES (?, ?, ?, ?)",
            (codigo.strip().upper(), nome.strip(), descricao.strip(), float(meta_efetivo)),
        )
        row = conn.execute("SELECT * FROM areas WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def atualizar_area(area_id: int, codigo: str, nome: str, descricao: str = "", meta_efetivo: float = 95.0) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        conn.execute(
            "UPDATE areas SET codigo = ?, nome = ?, descricao = ?, meta_efetivo = ? WHERE id = ?",
            (codigo.strip().upper(), nome.strip(), descricao.strip(), float(meta_efetivo), area_id),
        )
        row = conn.execute("SELECT * FROM areas WHERE id = ?", (area_id,)).fetchone()
        return dict(row) if row else None


def remover_area(area_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM areas WHERE id = ?", (area_id,))
        return cur.rowcount > 0


def listar_linhas(area_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_db() as conn:
        if area_id:
            rows = conn.execute(
                """
                SELECT l.*, a.codigo AS area_codigo, a.nome AS area_nome
                FROM linhas l
                JOIN areas a ON a.id = l.area_id
                WHERE l.area_id = ?
                ORDER BY l.codigo ASC
                """,
                (area_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT l.*, a.codigo AS area_codigo, a.nome AS area_nome
                FROM linhas l
                JOIN areas a ON a.id = l.area_id
                ORDER BY a.codigo ASC, l.codigo ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]


def criar_linha(area_id: int, codigo: str, descricao: str, frota_padrao: int = 0) -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO linhas (area_id, codigo, descricao, frota_padrao) VALUES (?, ?, ?, ?)",
            (int(area_id), codigo.strip().upper(), descricao.strip(), int(frota_padrao or 0)),
        )
        row = conn.execute(
            """
            SELECT l.*, a.codigo AS area_codigo, a.nome AS area_nome
            FROM linhas l JOIN areas a ON a.id = l.area_id
            WHERE l.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def atualizar_linha(linha_id: int, area_id: int, codigo: str, descricao: str, frota_padrao: int = 0) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        conn.execute(
            "UPDATE linhas SET area_id = ?, codigo = ?, descricao = ?, frota_padrao = ? WHERE id = ?",
            (int(area_id), codigo.strip().upper(), descricao.strip(), int(frota_padrao or 0), linha_id),
        )
        row = conn.execute(
            """
            SELECT l.*, a.codigo AS area_codigo, a.nome AS area_nome
            FROM linhas l JOIN areas a ON a.id = l.area_id
            WHERE l.id = ?
            """,
            (linha_id,),
        ).fetchone()
        return dict(row) if row else None


def remover_linha(linha_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM linhas WHERE id = ?", (linha_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Helpers do Diário de Bordo (Ocorrências)
# ---------------------------------------------------------------------------

def listar_ocorrencias(
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    area_id: Optional[int] = None,
    linha_id: Optional[int] = None,
    tipo: Optional[str] = None,
    busca: Optional[str] = None,
) -> List[Dict[str, Any]]:
    clauses = ["1=1"]
    params: List[Any] = []

    if data_inicio:
        clauses.append("o.data_ref >= ?")
        params.append(data_inicio)
    if data_fim:
        clauses.append("o.data_ref <= ?")
        params.append(data_fim)
    if area_id:
        clauses.append("o.area_id = ?")
        params.append(int(area_id))
    if linha_id:
        clauses.append("o.linha_id = ?")
        params.append(int(linha_id))
    if tipo and tipo != "TODOS":
        clauses.append("o.tipo = ?")
        params.append(tipo.upper())
    if busca:
        like = f"%{busca.strip()}%"
        clauses.append(
            """(
                o.carro_retirado LIKE ? OR o.carro_substituto LIKE ? OR
                o.local_trecho LIKE ? OR o.motivo LIKE ? OR
                o.resumo LIKE ? OR o.observacoes LIKE ? OR
                COALESCE(l.codigo, '') LIKE ? OR COALESCE(l.descricao, '') LIKE ?
            )"""
        )
        params.extend([like] * 8)

    query = f"""
        SELECT o.*,
               a.codigo AS area_codigo,
               a.nome AS area_nome,
               l.codigo AS linha_codigo,
               l.descricao AS linha_descricao
        FROM ocorrencias o
        JOIN areas a ON a.id = o.area_id
        LEFT JOIN linhas l ON l.id = o.linha_id
        WHERE {' AND '.join(clauses)}
        ORDER BY o.data_ref DESC, o.hora DESC, o.id DESC
    """
    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def criar_ocorrencia(dados: Dict[str, Any]) -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO ocorrencias (
                data_ref, hora, hora_fim, area_id, linha_id, tipo,
                carro_retirado, carro_substituto, local_trecho, motivo,
                gravidade, quantidade, resumo, observacoes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dados.get("data_ref") or date.today().isoformat(),
                dados.get("hora") or datetime.now().strftime("%H:%M"),
                dados.get("hora_fim") or "",
                int(dados["area_id"]),
                int(dados["linha_id"]) if dados.get("linha_id") else None,
                dados["tipo"].upper(),
                (dados.get("carro_retirado") or "").strip(),
                (dados.get("carro_substituto") or "").strip(),
                (dados.get("local_trecho") or "").strip(),
                (dados.get("motivo") or "").strip(),
                (dados.get("gravidade") or "").strip().upper(),
                max(1, int(dados.get("quantidade") or 1)),
                (dados.get("resumo") or "").strip(),
                (dados.get("observacoes") or "").strip(),
            ),
        )
        row = conn.execute(
            """
            SELECT o.*, a.codigo AS area_codigo, a.nome AS area_nome,
                   l.codigo AS linha_codigo, l.descricao AS linha_descricao
            FROM ocorrencias o
            JOIN areas a ON a.id = o.area_id
            LEFT JOIN linhas l ON l.id = o.linha_id
            WHERE o.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def atualizar_ocorrencia(oc_id: int, dados: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        conn.execute(
            """
            UPDATE ocorrencias SET
                data_ref = ?, hora = ?, hora_fim = ?, area_id = ?, linha_id = ?, tipo = ?,
                carro_retirado = ?, carro_substituto = ?, local_trecho = ?, motivo = ?,
                gravidade = ?, quantidade = ?, resumo = ?, observacoes = ?,
                atualizado_em = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                dados.get("data_ref") or date.today().isoformat(),
                dados.get("hora") or datetime.now().strftime("%H:%M"),
                dados.get("hora_fim") or "",
                int(dados["area_id"]),
                int(dados["linha_id"]) if dados.get("linha_id") else None,
                dados["tipo"].upper(),
                (dados.get("carro_retirado") or "").strip(),
                (dados.get("carro_substituto") or "").strip(),
                (dados.get("local_trecho") or "").strip(),
                (dados.get("motivo") or "").strip(),
                (dados.get("gravidade") or "").strip().upper(),
                max(1, int(dados.get("quantidade") or 1)),
                (dados.get("resumo") or "").strip(),
                (dados.get("observacoes") or "").strip(),
                oc_id,
            ),
        )
        row = conn.execute(
            """
            SELECT o.*, a.codigo AS area_codigo, a.nome AS area_nome,
                   l.codigo AS linha_codigo, l.descricao AS linha_descricao
            FROM ocorrencias o
            JOIN areas a ON a.id = o.area_id
            LEFT JOIN linhas l ON l.id = o.linha_id
            WHERE o.id = ?
            """,
            (oc_id,),
        ).fetchone()
        return dict(row) if row else None


def remover_ocorrencia(oc_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM ocorrencias WHERE id = ?", (oc_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Helpers do Quadro de Efetivo e Logs RPA
# ---------------------------------------------------------------------------

def salvar_efetivo_lote(
    data_ref: str,
    itens: List[Dict[str, Any]],
    origem: str = "RPA",
) -> int:
    """
    Salva/atualiza registros de efetivo e seus horários de pegada para a data informada.
    Cada item deve conter: area_id, linha_id, previstos, realizados, pegadas (lista).
    """
    salvos = 0
    with get_db() as conn:
        for item in itens:
            previstos = max(0, int(item.get("previstos", 0)))
            realizados = max(0, int(item.get("realizados", 0)))
            faltas = max(0, previstos - realizados)
            percentual = round((realizados / previstos) * 100, 1) if previstos > 0 else 0.0

            existing = conn.execute(
                "SELECT id FROM efetivo_diario WHERE data_ref = ? AND linha_id = ?",
                (data_ref, int(item["linha_id"])),
            ).fetchone()

            if existing:
                efetivo_id = existing["id"]
                conn.execute(
                    """
                    UPDATE efetivo_diario
                    SET area_id = ?, previstos = ?, realizados = ?, faltas = ?,
                        percentual = ?, origem = ?, atualizado_em = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    (int(item["area_id"]), previstos, realizados, faltas, percentual, origem, efetivo_id),
                )
                conn.execute("DELETE FROM efetivo_pegadas WHERE efetivo_id = ?", (efetivo_id,))
            else:
                cur = conn.execute(
                    """
                    INSERT INTO efetivo_diario (
                        data_ref, area_id, linha_id, previstos, realizados, faltas, percentual, origem
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (data_ref, int(item["area_id"]), int(item["linha_id"]), previstos, realizados, faltas, percentual, origem),
                )
                efetivo_id = cur.lastrowid

            for pegada in item.get("pegadas", []):
                conn.execute(
                    """
                    INSERT INTO efetivo_pegadas (efetivo_id, prefixo_carro, tabela, horario_pegada, status)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        efetivo_id,
                        str(pegada.get("prefixo_carro", "")).strip(),
                        str(pegada.get("tabela", "")).strip(),
                        str(pegada.get("horario_pegada", "")).strip(),
                        str(pegada.get("status", "EM_OPERACAO")).strip().upper(),
                    ),
                )
            salvos += 1
    return salvos


def obter_efetivo(data_ref: str, area_id: Optional[int] = None) -> Dict[str, Any]:
    """Retorna o Quadro de Efetivo por linha com pegadas detalhadas e totais da área."""
    with get_db() as conn:
        if area_id:
            linhas = conn.execute(
                """
                SELECT l.id AS linha_id, l.codigo AS linha_codigo, l.descricao AS linha_descricao,
                       l.frota_padrao, a.id AS area_id, a.codigo AS area_codigo,
                       a.nome AS area_nome, a.meta_efetivo
                FROM linhas l
                JOIN areas a ON a.id = l.area_id
                WHERE l.area_id = ? AND l.ativa = 1
                ORDER BY l.codigo ASC
                """,
                (int(area_id),),
            ).fetchall()
        else:
            linhas = conn.execute(
                """
                SELECT l.id AS linha_id, l.codigo AS linha_codigo, l.descricao AS linha_descricao,
                       l.frota_padrao, a.id AS area_id, a.codigo AS area_codigo,
                       a.nome AS area_nome, a.meta_efetivo
                FROM linhas l
                JOIN areas a ON a.id = l.area_id
                WHERE l.ativa = 1
                ORDER BY a.codigo ASC, l.codigo ASC
                """
            ).fetchall()

        efetivos_rows = conn.execute(
            "SELECT * FROM efetivo_diario WHERE data_ref = ?",
            (data_ref,),
        ).fetchall()
        efetivo_map = {r["linha_id"]: dict(r) for r in efetivos_rows}

        efetivo_ids = [r["id"] for r in efetivos_rows]
        pegadas_map: Dict[int, List[Dict[str, Any]]] = {}
        if efetivo_ids:
            placeholders = ",".join("?" * len(efetivo_ids))
            peg_rows = conn.execute(
                f"SELECT * FROM efetivo_pegadas WHERE efetivo_id IN ({placeholders}) ORDER BY horario_pegada ASC",
                efetivo_ids,
            ).fetchall()
            for pr in peg_rows:
                pegadas_map.setdefault(pr["efetivo_id"], []).append(dict(pr))

        resultado_linhas = []
        total_previstos = 0
        total_realizados = 0
        ultima_atualizacao = None
        metas = []

        for l in linhas:
            ef = efetivo_map.get(l["linha_id"])
            prev = ef["previstos"] if ef else l["frota_padrao"]
            real = ef["realizados"] if ef else 0
            faltas = ef["faltas"] if ef else max(0, prev - real)
            perc = ef["percentual"] if ef else (round((real / prev) * 100, 1) if prev > 0 else 0.0)
            pegadas = pegadas_map.get(ef["id"], []) if ef else []

            total_previstos += prev
            total_realizados += real
            metas.append(l["meta_efetivo"])
            if ef and ef.get("atualizado_em"):
                if not ultima_atualizacao or ef["atualizado_em"] > ultima_atualizacao:
                    ultima_atualizacao = ef["atualizado_em"]

            resultado_linhas.append(
                {
                    "efetivo_id": ef["id"] if ef else None,
                    "data_ref": data_ref,
                    "area_id": l["area_id"],
                    "area_codigo": l["area_codigo"],
                    "area_nome": l["area_nome"],
                    "linha_id": l["linha_id"],
                    "linha_codigo": l["linha_codigo"],
                    "linha_descricao": l["linha_descricao"],
                    "meta_efetivo": l["meta_efetivo"],
                    "previstos": prev,
                    "realizados": real,
                    "faltas": faltas,
                    "percentual": perc,
                    "origem": ef["origem"] if ef else "SEM_COLETA",
                    "atualizado_em": ef["atualizado_em"] if ef else None,
                    "pegadas": pegadas,
                }
            )

        total_faltas = max(0, total_previstos - total_realizados)
        percentual_total = round((total_realizados / total_previstos) * 100, 1) if total_previstos > 0 else 0.0
        meta_media = round(sum(metas) / len(metas), 1) if metas else 95.0

        return {
            "data_ref": data_ref,
            "resumo": {
                "previstos": total_previstos,
                "realizados": total_realizados,
                "faltas": total_faltas,
                "percentual": percentual_total,
                "meta_efetivo": meta_media,
                "ultima_atualizacao": ultima_atualizacao,
            },
            "linhas": resultado_linhas,
        }


def registrar_log_rpa(area_id: Optional[int], modo: str, status: str, linhas_coletadas: int, mensagem: str) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO rpa_logs (area_id, modo, status, linhas_coletadas, mensagem)
            VALUES (?, ?, ?, ?, ?)
            """,
            (area_id, modo, status, linhas_coletadas, mensagem),
        )


def listar_logs_rpa(limite: int = 15) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT r.*, a.codigo AS area_codigo
            FROM rpa_logs r
            LEFT JOIN areas a ON a.id = r.area_id
            ORDER BY r.id DESC
            LIMIT ?
            """,
            (limite,),
        ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Relatórios Consolidados e Dados para Dashboard (Gráficos)
# ---------------------------------------------------------------------------

def gerar_relatorio_consolidado(
    data_inicio: str,
    data_fim: str,
    area_id: Optional[int] = None,
    linha_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Consolida KPIs, distribuição de ocorrências, evolução diária e faltas integradas."""
    ocorrencias = listar_ocorrencias(
        data_inicio=data_inicio,
        data_fim=data_fim,
        area_id=area_id,
        linha_id=linha_id,
    )

    contagem = {"ASSALTO": 0, "TROCA": 0, "SINISTRO": 0, "DESVIO": 0, "FALTA_MANUAL": 0}
    for oc in ocorrencias:
        t = oc["tipo"]
        if t == "FALTA":
            contagem["FALTA_MANUAL"] += int(oc.get("quantidade") or 1)
        elif t in contagem:
            contagem[t] += 1

    # Faltas do Quadro de Efetivo no período
    ef_clauses = ["e.data_ref >= ?", "e.data_ref <= ?"]
    ef_params: List[Any] = [data_inicio, data_fim]
    if area_id:
        ef_clauses.append("e.area_id = ?")
        ef_params.append(int(area_id))
    if linha_id:
        ef_clauses.append("e.linha_id = ?")
        ef_params.append(int(linha_id))

    with get_db() as conn:
        ef_rows = conn.execute(
            f"""
            SELECT e.data_ref, SUM(e.previstos) AS previstos,
                   SUM(e.realizados) AS realizados, SUM(e.faltas) AS faltas
            FROM efetivo_diario e
            WHERE {' AND '.join(ef_clauses)}
            GROUP BY e.data_ref
            ORDER BY e.data_ref ASC
            """,
            ef_params,
        ).fetchall()

    faltas_efetivo_total = sum(int(r["faltas"] or 0) for r in ef_rows)
    previstos_total = sum(int(r["previstos"] or 0) for r in ef_rows)
    realizados_total = sum(int(r["realizados"] or 0) for r in ef_rows)
    efetivo_medio_pct = round((realizados_total / previstos_total) * 100, 1) if previstos_total > 0 else 0.0

    # Evolução diária combinando todos os dias do intervalo
    try:
        d_ini = date.fromisoformat(data_inicio)
        d_fim = date.fromisoformat(data_fim)
    except ValueError:
        d_fim = date.today()
        d_ini = d_fim - timedelta(days=6)

    # Limita a série a no máximo 60 dias para leitura limpa no gráfico
    if (d_fim - d_ini).days > 60:
        d_ini = d_fim - timedelta(days=60)

    evolucao_map: Dict[str, Dict[str, Any]] = {}
    cursor_d = d_ini
    while cursor_d <= d_fim:
        ds = cursor_d.isoformat()
        evolucao_map[ds] = {
            "data_ref": ds,
            "faltas_efetivo": 0,
            "faltas_manuais": 0,
            "faltas_total": 0,
            "ocorrencias_total": 0,
            "trocas": 0,
            "sinistros": 0,
            "assaltos": 0,
            "desvios": 0,
        }
        cursor_d += timedelta(days=1)

    for r in ef_rows:
        ds = r["data_ref"]
        if ds in evolucao_map:
            f_ef = int(r["faltas"] or 0)
            evolucao_map[ds]["faltas_efetivo"] = f_ef
            evolucao_map[ds]["faltas_total"] += f_ef

    for oc in ocorrencias:
        ds = oc["data_ref"]
        if ds not in evolucao_map:
            continue
        t = oc["tipo"]
        evolucao_map[ds]["ocorrencias_total"] += 1
        if t == "FALTA":
            qtd = int(oc.get("quantidade") or 1)
            evolucao_map[ds]["faltas_manuais"] += qtd
            evolucao_map[ds]["faltas_total"] += qtd
        elif t == "TROCA":
            evolucao_map[ds]["trocas"] += 1
        elif t == "SINISTRO":
            evolucao_map[ds]["sinistros"] += 1
        elif t == "ASSALTO":
            evolucao_map[ds]["assaltos"] += 1
        elif t == "DESVIO":
            evolucao_map[ds]["desvios"] += 1

    faltas_consolidadas = faltas_efetivo_total + contagem["FALTA_MANUAL"]

    return {
        "periodo": {"data_inicio": data_inicio, "data_fim": data_fim},
        "kpis": {
            "assaltos": contagem["ASSALTO"],
            "trocas": contagem["TROCA"],
            "sinistros": contagem["SINISTRO"],
            "desvios": contagem["DESVIO"],
            "faltas_efetivo": faltas_efetivo_total,
            "faltas_manuais": contagem["FALTA_MANUAL"],
            "faltas_total": faltas_consolidadas,
            "efetivo_medio_pct": efetivo_medio_pct,
            "total_ocorrencias": len(ocorrencias),
        },
        "distribuicao": {
            "Assaltos": contagem["ASSALTO"],
            "Trocas": contagem["TROCA"],
            "Sinistros": contagem["SINISTRO"],
            "Desvios": contagem["DESVIO"],
            "Faltas": faltas_consolidadas,
        },
        "evolucao_diaria": list(evolucao_map.values()),
        "ocorrencias": ocorrencias,
    }


# ---------------------------------------------------------------------------
# Configurações chave-valor
# ---------------------------------------------------------------------------

def obter_configuracoes() -> Dict[str, str]:
    with get_db() as conn:
        rows = conn.execute("SELECT chave, valor FROM configuracoes").fetchall()
        return {r["chave"]: r["valor"] for r in rows}


def salvar_configuracao(chave: str, valor: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, str(valor)),
        )
