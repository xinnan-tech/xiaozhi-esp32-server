#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MySQL -> PostgreSQL Liquibase changelog 转换脚本。

用法：
    python convert_changelog.py            # 生成 src/main/resources/db/changelog-pg
    python convert_changelog.py --check    # 只检查，不写文件

设计说明：
- 源目录 src/main/resources/db/changelog 是 MySQL 版本，保留不动；
- 输出目录 src/main/resources/db/changelog-pg 是 PostgreSQL 版本，配套新的 master yaml；
- 包含 JSON 函数 / 动态 SQL 的复杂脚本由人工改写，放在 manual_pg/ 下，优先使用；
- 其余脚本由本脚本自动转换：CREATE TABLE / ALTER TABLE / DROP TABLE /
  INSERT / UPDATE / DELETE 等；
- 无列名的 INSERT 会依据 MySQL 历史列顺序补齐列名（因为 PG 的 ADD COLUMN 总是加在表尾）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # main/manager-api
SRC = ROOT / "src/main/resources/db/changelog"
OUT = ROOT / "src/main/resources/db/changelog-pg"
MANUAL = HERE / "manual_pg"

MASTER = SRC / "db.changelog-master.yaml"

# 含动态 SQL（SET @ / PREPARE）或 JSON 函数的脚本，人工改写
MANUAL_FILES = {
    # 动态 SQL
    "202602061650.sql",
    "202603091051.sql",
    "202603101723.sql",
    "202603111131.sql",
    "202604011545.sql",
    "202605121509.sql",
    "202605251426.sql",
    "202612081500.sql",
    # JSON_TABLE + JSON_ARRAYAGG，无法机械转换，人工改写
    "202601141645.sql",
    # JSON 列上使用 MySQL 字符串函数 replace()，需显式 ::text / ::jsonb
    "202505201744.sql",
}

# 动态 SQL 文件里通过 PREPARE 执行的 ADD COLUMN，仅用于还原 MySQL 历史列顺序
DYNAMIC_COLUMN_OPS = {
    "202602061650.sql": [
        ("ai_agent", "tts_voice_id", "tts_language"),
        ("ai_agent", "tts_language", "tts_volume"),
        ("ai_agent", "tts_volume", "tts_rate"),
        ("ai_agent", "tts_rate", "tts_pitch"),
        ("ai_agent_template", "tts_voice_id", "tts_language"),
        ("ai_agent_template", "tts_language", "tts_volume"),
        ("ai_agent_template", "tts_volume", "tts_rate"),
        ("ai_agent_template", "tts_rate", "tts_pitch"),
    ],
    "202603091051.sql": [("ai_agent_tag_relation", None, "sort")],
    "202603101723.sql": [("ai_voice_clone", "voice_id", "languages")],
    "202603111131.sql": [
        ("ai_rag_dataset", None, "tenant_id"),
        ("ai_rag_dataset", None, "avatar"),
        ("ai_rag_dataset", None, "embedding_model"),
        ("ai_rag_dataset", None, "permission"),
        ("ai_rag_dataset", None, "chunk_method"),
        ("ai_rag_dataset", None, "parser_config"),
        ("ai_rag_dataset", None, "chunk_count"),
        ("ai_rag_dataset", None, "document_count"),
        ("ai_rag_dataset", None, "token_num"),
    ],
    "202604011545.sql": [("ai_agent", "llm_model_id", "slm_model_id")],
    "202612081500.sql": [
        ("ai_agent", "language", "mcp_endpoint_disabled_tools"),
        ("ai_agent", None, "mcp_server_disabled_tools"),
    ],
}

# TINYINT(1) 在实体里是 Boolean 的列（其余 TINYINT 一律 smallint）
BOOLEAN_COLUMNS = {("ai_device_address_book", "has_permission")}

# D-02：大小写语义沿用 MySQL 的不区分大小写/重音。
# PostgreSQL 的库级默认排序规则恒为确定性（DEFAULT_COLLATION_OID 不允许非确定性），
# 因此以「所有文本列显式 COLLATE ci_ai」落地，效果等价于库级：等值比较、唯一约束、
# ORDER BY / GROUP BY / DISTINCT 全部走非确定性 ICU 排序规则（und-u-ks-level2）。
CI_COLLATION = "ci_ai"
# LIKE / ILIKE 不支持非确定性排序规则（PG 硬限制），
# 使用时显式切到确定性的 ICU 排序规则：col COLLATE "und-x-icu" ILIKE pattern
DET_COLLATION = "und-x-icu"
COLLATION_CHANGESET_ID = "000000000000-pg-collation"
COLLATION_FILE = "000000000000-collation.sql"

TEXT_TYPE_RE = re.compile(r"(?i)^(varchar|char|text)\b")

# PostgreSQL 保留字（作为列名时需要双引号）
PG_RESERVED = {
    "all", "analyse", "analyze", "and", "any", "array", "as", "asc", "asymmetric", "authorization",
    "binary", "both", "case", "cast", "check", "collate", "collation", "column", "concurrently",
    "constraint", "create", "cross", "current_catalog", "current_date", "current_role",
    "current_schema", "current_time", "current_timestamp", "current_user", "default", "deferrable",
    "desc", "distinct", "do", "else", "end", "except", "false", "fetch", "for", "foreign", "freeze",
    "from", "full", "grant", "group", "having", "ilike", "in", "initially", "inner", "intersect",
    "into", "is", "isnull", "join", "lateral", "leading", "left", "like", "limit", "localtime",
    "localtimestamp", "natural", "not", "notnull", "null", "offset", "on", "only", "or", "order",
    "outer", "overlaps", "placing", "primary", "references", "returning", "right", "select",
    "session_user", "similar", "some", "symmetric", "table", "tablesample", "then", "to",
    "trailing", "true", "union", "unique", "user", "using", "variadic", "verbose", "when", "where",
    "window", "with",
}


class ConvertError(Exception):
    pass


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def quote_ident(name: str) -> str:
    name = name.strip().strip("`").strip('"')
    if name.lower() in PG_RESERVED:
        return f'"{name.lower()}"'
    return name


def pg_literal(value: str) -> str:
    """把解码后的字符串编码成 PostgreSQL 字面量。"""
    needs_escape = any(ch in value for ch in ("\\", "\n", "\r", "\t", "\x00", "\x1a"))
    if needs_escape:
        out = (value.replace("\\", "\\\\")
               .replace("'", "''")
               .replace("\n", "\\n")
               .replace("\r", "\\r")
               .replace("\t", "\\t")
               .replace("\x00", "\\x00")
               .replace("\x1a", "\\x1a"))
        return "E'" + out + "'"
    return "'" + value.replace("'", "''") + "'"


MYSQL_ESCAPES = {
    "0": "\x00", "'": "'", '"': '"', "b": "\b", "n": "\n", "r": "\r", "t": "\t", "Z": "\x1a",
    "\\": "\\",
}


def parse_mysql_string(s: str, i: int):
    """从 s[i]（必须为引号）解析 MySQL 字符串字面量，返回 (value, next_index)。"""
    quote = s[i]
    i += 1
    out = []
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            if i + 1 >= n:
                raise ConvertError("unterminated escape in string")
            nxt = s[i + 1]
            if nxt in MYSQL_ESCAPES:
                out.append(MYSQL_ESCAPES[nxt])
            else:
                # \% 和 \_ 在 LIKE 中保留反斜杠
                out.append("\\" + nxt)
            i += 2
            continue
        if c == quote:
            if i + 1 < n and s[i + 1] == quote:
                out.append(quote)
                i += 2
                continue
            return "".join(out), i + 1
        out.append(c)
        i += 1
    raise ConvertError("unterminated string literal")


def split_top_level(s: str, sep: str = ","):
    """按顶层分隔符切分（忽略括号与字符串内部）。"""
    parts, buf = [], []
    depth = 0
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "'":
            val, j = parse_mysql_string(s, i)
            buf.append(s[i:j])
            i = j
            continue
        if c == "`":
            j = s.find("`", i + 1)
            buf.append(s[i:j + 1])
            i = j + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    tail = "".join(buf)
    if tail.strip() or parts:
        parts.append(tail)
    return [p for p in parts if p.strip()]


def find_matching_paren(s: str, start: int) -> int:
    """s[start] == '('，返回匹配的 ')' 下标。"""
    assert s[start] == "("
    depth = 0
    i, n = start, len(s)
    while i < n:
        c = s[i]
        if c == "'":
            _, i = parse_mysql_string(s, i)
            continue
        if c == "`":
            i = s.find("`", i + 1) + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ConvertError("unbalanced parentheses")


def scan_statements(src: str):
    """把脚本切成语句列表，每项 dict(prefix, sql)。prefix 为此前的注释与空行。"""
    stmts = []
    cur = []
    pending = []
    i, n = 0, len(src)
    quote = None

    def cur_text():
        return "".join(cur).strip()

    while i < n:
        c = src[i]
        if quote:
            cur.append(c)
            if quote == "`":
                if c == "`":
                    if i + 1 < n and src[i + 1] == "`":
                        cur.append("`")
                        i += 2
                        continue
                    quote = None
                i += 1
                continue
            if c == "\\" and i + 1 < n:
                cur.append(src[i + 1])
                i += 2
                continue
            if c == quote:
                if i + 1 < n and src[i + 1] == quote:
                    cur.append(quote)
                    i += 2
                    continue
                quote = None
            i += 1
            continue

        if c in "'\"`":
            quote = c
            cur.append(c)
            i += 1
            continue
        if src.startswith("--", i):
            j = src.find("\n", i)
            if j == -1:
                j = n
            text = src[i:j]
            if cur_text() == "":
                pending.append(text + "\n")
            else:
                cur.append(text)
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i)
            j = n if j == -1 else j + 2
            text = src[i:j]
            if cur_text() == "":
                pending.append(text + "\n")
            else:
                cur.append(text)
            i = j
            continue
        if c == ";":
            text = cur_text()
            if text:
                stmts.append({"prefix": "".join(pending).strip("\n"), "sql": text})
            pending = []
            cur = []
            i += 1
            continue
        if c in "\r\n\t " and cur_text() == "":
            pending.append(c)
            i += 1
            continue
        cur.append(c)
        i += 1
    if cur_text():
        stmts.append({"prefix": "".join(pending).strip("\n"), "sql": cur_text()})
    return stmts


# ---------------------------------------------------------------------------
# 列定义解析
# ---------------------------------------------------------------------------

def map_type(col: dict, table: str) -> str:
    base = col["type"].lower()
    args = col["args"] or ""
    unsigned = col["unsigned"]
    if base == "varchar":
        return f"varchar{args}"
    if base == "char":
        return f"char{args}"
    if base in ("tinytext", "text", "mediumtext", "longtext"):
        return "text"
    if base == "json":
        return "jsonb"
    if base == "datetime":
        precision = 0
        if args:
            precision = int(args.strip("() "))
        return f"timestamp({precision}) without time zone"
    if base == "timestamp":
        precision = 0
        if args:
            precision = int(args.strip("() "))
        return f"timestamp({precision}) without time zone"
    if base == "tinyint":
        if (table, col["name"].lower()) in BOOLEAN_COLUMNS:
            return "boolean"
        return "smallint"
    if base in ("smallint",):
        return "smallint"
    if base in ("mediumint", "int", "integer"):
        return "integer"
    if base == "bigint":
        return "bigint"
    if base == "double":
        return "double precision"
    if base == "float":
        return "real"
    if base == "decimal":
        return f"numeric{args}"
    if base in ("longblob", "blob", "mediumblob", "tinyblob", "binary", "varbinary"):
        return "bytea"
    if base == "enum":
        return "varchar(20)"
    raise ConvertError(f"unsupported column type {base!r} in {table}.{col['name']}")


def parse_column_def(text: str, table: str, allow_position: bool = False) -> dict:
    """解析 MySQL 列定义（名称、类型、约束）。"""
    text = text.strip()
    m = re.match(r"`?([A-Za-z_][\w]*)`?\s+(.*)$", text, re.S)
    if not m:
        raise ConvertError(f"cannot parse column def: {text[:80]!r}")
    col = {
        "name": m.group(1),
        "type": None,
        "args": None,
        "unsigned": False,
        "not_null": False,
        "default": None,      # ('str'|'kw'|'expr'|'null', value)
        "auto_increment": False,
        "primary_key": False,
        "unique": False,
        "comment": None,
        "on_update": None,
        "after": None,
        "first": False,
        "enum_values": None,
        "charset": None,
    }
    rest = m.group(2).strip()
    m2 = re.match(r"([A-Za-z]+)\s*(\([^()]*\))?", rest)
    if not m2:
        raise ConvertError(f"cannot parse column type: {text[:80]!r}")
    col["type"] = m2.group(1)
    col["args"] = m2.group(2)
    pos = m2.end()
    if col["type"].lower() == "enum" and col["args"]:
        body = col["args"].strip("() ")
        vals = []
        for part in split_top_level(body):
            part = part.strip()
            if part.startswith("'"):
                v, _ = parse_mysql_string(part, 0)
                vals.append(v)
            else:
                vals.append(part)
        col["enum_values"] = vals

    while pos < len(rest):
        while pos < len(rest) and rest[pos] in " \t\r\n":
            pos += 1
        if pos >= len(rest):
            break
        rem = rest[pos:]
        m = re.match(r"UNSIGNED\b", rem, re.I)
        if m:
            col["unsigned"] = True
            pos += m.end()
            continue
        m = re.match(r"SIGNED\b", rem, re.I)
        if m:
            pos += m.end()
            continue
        m = re.match(r"NOT\s+NULL\b", rem, re.I)
        if m:
            col["not_null"] = True
            pos += m.end()
            continue
        m = re.match(r"NULL\b", rem, re.I)
        if m:
            pos += m.end()
            continue
        m = re.match(r"DEFAULT\s+", rem, re.I)
        if m:
            p = pos + m.end()
            if rest[p] == "(":
                end = find_matching_paren(rest, p)
                col["default"] = ("expr", rest[p + 1:end].strip())
                pos = end + 1
                continue
            if rest[p] == "'":
                val, j = parse_mysql_string(rest, p)
                col["default"] = ("str", val)
                pos = j
                continue
            m3 = re.match(r"[A-Za-z_]+(?:\(\s*\d+\s*\))?", rest[p:])
            if m3:
                col["default"] = ("kw", m3.group(0))
                pos = p + m3.end()
                continue
            m3 = re.match(r"-?\d+(?:\.\d+)?", rest[p:])
            if m3:
                col["default"] = ("num", m3.group(0))
                pos = p + m3.end()
                continue
            raise ConvertError(f"cannot parse DEFAULT in {text[:100]!r}")
        m = re.match(r"AUTO_INCREMENT\b", rem, re.I)
        if m:
            col["auto_increment"] = True
            pos += m.end()
            continue
        m = re.match(r"PRIMARY\s+KEY\b", rem, re.I)
        if m:
            col["primary_key"] = True
            pos += m.end()
            continue
        m = re.match(r"UNIQUE(?:\s+KEY)?\b", rem, re.I)
        if m:
            col["unique"] = True
            pos += m.end()
            continue
        m = re.match(r"COMMENT\s+", rem, re.I)
        if m:
            p = pos + m.end()
            if rest[p] != "'":
                raise ConvertError(f"COMMENT without string in {text[:100]!r}")
            val, j = parse_mysql_string(rest, p)
            col["comment"] = val
            pos = j
            continue
        m = re.match(r"ON\s+UPDATE\s+CURRENT_TIMESTAMP(?:\s*\(\s*(\d+)\s*\))?", rem, re.I)
        if m:
            col["on_update"] = m.group(1) or ""
            pos += m.end()
            continue
        m = re.match(r"(?:CHARACTER\s+SET|CHARSET)\s+(\w+)", rem, re.I)
        if m:
            col["charset"] = m.group(1)
            pos += m.end()
            continue
        m = re.match(r"COLLATE\s+(\w+)", rem, re.I)
        if m:
            pos += m.end()
            continue
        if allow_position:
            m = re.match(r"AFTER\s+`?(\w+)`?", rem, re.I)
            if m:
                col["after"] = m.group(1)
                pos += m.end()
                continue
            m = re.match(r"FIRST\b", rem, re.I)
            if m:
                col["first"] = True
                pos += m.end()
                continue
        # 其余（如 GENERATED / COLUMN_FORMAT / STORAGE）暂不支持
        raise ConvertError(f"unsupported column clause {rem[:60]!r} in {text[:120]!r}")
    return col


def col_pg_type(col: dict, table: str) -> str:
    return map_type(col, table)


def render_column(col: dict, table: str) -> str:
    pgtype = map_type(col, table)
    parts = [quote_ident(col["name"]), pgtype]
    if TEXT_TYPE_RE.match(pgtype):
        parts.append(f"COLLATE {CI_COLLATION}")
    if col["on_update"] is not None:
        # PG 不支持 ON UPDATE，由触发器维护；列本身保持 NOT NULL + 默认值
        pass
    if col["auto_increment"]:
        parts.append("GENERATED BY DEFAULT AS IDENTITY")
    if col["not_null"] and not col["auto_increment"] and not col["primary_key"]:
        parts.append("NOT NULL")
    if col["default"] is not None:
        kind, val = col["default"]
        if kind == "expr":
            if val.replace(" ", "").upper() in ("JSON_OBJECT()", "JSONOBJECT()"):
                parts.append("DEFAULT '{}'::jsonb")
            else:
                raise ConvertError(f"unsupported DEFAULT expr ({val}) in {table}.{col['name']}")
        elif kind == "str":
            parts.append("DEFAULT " + pg_literal(val))
        elif kind == "num":
            parts.append("DEFAULT " + val)
        else:
            kw = val
            if re.match(r"(?i)current_timestamp\s*\(\s*\d*\s*\)", kw):
                parts.append("DEFAULT " + kw)
            elif kw.upper() == "TRUE":
                parts.append("DEFAULT TRUE")
            elif kw.upper() == "FALSE":
                parts.append("DEFAULT FALSE")
            elif kw.upper() == "NULL":
                parts.append("DEFAULT NULL")
            else:
                parts.append("DEFAULT " + kw)
    if col["primary_key"]:
        parts.append("PRIMARY KEY")
    if col["unsigned"]:
        parts.append(f'CHECK ({quote_ident(col["name"])} >= 0)')
    if col["enum_values"]:
        vals = ", ".join(pg_literal(v) for v in col["enum_values"])
        parts.append(f'CHECK ({quote_ident(col["name"])} IN ({vals}))')
    return " ".join(parts)


# ---------------------------------------------------------------------------
# 索引名（PG 索引名在 schema 内全局唯一，MySQL 是表内唯一）
# ---------------------------------------------------------------------------

USED_INDEX_NAMES = {}
INDEX_RENAME = {}


def unique_index_name(name: str, table: str) -> str:
    key = (table, name)
    if key in INDEX_RENAME:
        return INDEX_RENAME[key]
    final = name
    if name in USED_INDEX_NAMES and USED_INDEX_NAMES[name] != table:
        final = f"{table}_{name}"
        seq = 2
        while final in USED_INDEX_NAMES and USED_INDEX_NAMES[final] != table:
            final = f"{table}_{name}_{seq}"
            seq += 1
    USED_INDEX_NAMES[final] = table
    INDEX_RENAME[key] = final
    return final


def recall_index_name(name: str, table: str) -> str:
    return INDEX_RENAME.get((table, name), name)


# ---------------------------------------------------------------------------
# CREATE TABLE
# ---------------------------------------------------------------------------

def parse_create_table(stmt: str):
    m = re.match(r"(?is)^CREATE\s+TABLE\s+(IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?\s*\(", stmt)
    if not m:
        raise ConvertError(f"not a CREATE TABLE: {stmt[:80]!r}")
    if_not_exists = bool(m.group(1))
    table = m.group(2)
    open_idx = m.end() - 1
    close_idx = find_matching_paren(stmt, open_idx)
    body = stmt[open_idx + 1:close_idx]
    tail = stmt[close_idx + 1:]

    cols = []
    pk_cols = None
    indexes = []

    for item in split_top_level(body):
        t = item.strip()
        up = t.upper()
        if up.startswith("PRIMARY KEY"):
            mm = re.search(r"\((.*)\)", t, re.S)
            colslist = [c.strip().strip("`") for c in split_top_level(mm.group(1))]
            pk_cols = colslist
            continue
        if re.match(r"(?is)^(?:CONSTRAINT\s+\S+\s+)?(?:UNIQUE\s+)?(?:KEY|INDEX)\b", t):
            mm = re.match(r"(?is)^(?:CONSTRAINT\s+(\w+)\s+)?(UNIQUE\s+)?(?:KEY|INDEX)\s*(`?\w+`?)?\s*\((.*)\)\s*(?:COMMENT\s+('(?:[^'\\]|\\.|'')*'))?\s*$", t)
            if not mm:
                # UNIQUE KEY (col) / UNIQUE INDEX (col) without name
                mm = re.match(r"(?is)^(?:UNIQUE\s+)?(?:KEY|INDEX)\s*\((.*)\)\s*$", t)
                if not mm:
                    raise ConvertError(f"cannot parse index: {t[:100]!r} in {table}")
                idx_name = None
                idx_cols = [c.strip().strip("`") for c in split_top_level(mm.group(1))]
                unique = t.upper().startswith("UNIQUE")
                comment = None
            else:
                name_raw = mm.group(3)
                idx_name = name_raw.strip("`") if name_raw else None
                idx_cols = [c.strip().strip("`") for c in split_top_level(mm.group(4))]
                unique = bool(mm.group(2))
                comment = None
                if mm.group(5) and mm.group(5).startswith("'"):
                    comment, _ = parse_mysql_string(mm.group(5), 0)
            if not idx_name:
                prefix = "uk" if unique else "idx"
                idx_name = f"{prefix}_{table}_{'_'.join(idx_cols)}"
            indexes.append({"name": idx_name, "cols": idx_cols, "unique": unique, "comment": comment})
            continue
        if re.match(r"(?is)^FULLTEXT\b", t):
            raise ConvertError(f"FULLTEXT index unsupported in {table}: {t[:80]}")
        if re.match(r"(?is)^CONSTRAINT\b", t):
            raise ConvertError(f"table constraint unsupported in {table}: {t[:80]}")
        # 普通列
        col = parse_column_def(t, table)
        cols.append(col)

    table_comment = None
    m = re.search(r"(?is)\bCOMMENT\s*=?\s*('(?:[^'\\]|\\.|'')*')", tail)
    if m:
        table_comment, _ = parse_mysql_string(m.group(1), 0)

    return {
        "table": table,
        "if_not_exists": if_not_exists,
        "cols": cols,
        "pk_cols": pk_cols,
        "indexes": indexes,
        "table_comment": table_comment,
    }


def convert_create_table(stmt: str) -> str:
    t = parse_create_table(stmt)
    table = t["table"]
    lines = []
    pk = t["pk_cols"]
    for c in t["cols"]:
        lines.append("    " + render_column(c, table))
    for c in t["cols"]:
        if c["unique"]:
            idx = {"name": f"uk_{table}_{c['name']}", "cols": [c["name"]], "unique": True, "comment": None}
            t["indexes"].append(idx)
    if pk:
        lines.append("    PRIMARY KEY (" + ", ".join(quote_ident(c) for c in pk) + ")")
    head = f"CREATE TABLE {'IF NOT EXISTS ' if t['if_not_exists'] else ''}{quote_ident(table)} (\n"
    body = ",\n".join(lines)
    out = [head + body + "\n);"]
    if t["table_comment"] is not None:
        out.append(f"COMMENT ON TABLE {quote_ident(table)} IS {pg_literal(t['table_comment'])};")
    for c in t["cols"]:
        if c["comment"] is not None:
            out.append(f"COMMENT ON COLUMN {quote_ident(table)}.{quote_ident(c['name'])} IS {pg_literal(c['comment'])};")
    for idx in t["indexes"]:
        name = unique_index_name(idx["name"], table)
        cols = ", ".join(quote_ident(c) for c in idx["cols"])
        kind = "UNIQUE INDEX" if idx["unique"] else "INDEX"
        out.append(f"CREATE {kind} {quote_ident(name)} ON {quote_ident(table)} ({cols});")
        if idx.get("comment"):
            out.append(f"COMMENT ON INDEX {quote_ident(name)} IS {pg_literal(idx['comment'])};")
    for c in t["cols"]:
        if c["on_update"] is not None:
            out.append(render_on_update_trigger(table, c["name"]))
    return "\n".join(out)


def render_on_update_trigger(table: str, column: str) -> str:
    """为 MySQL ON UPDATE CURRENT_TIMESTAMP 列生成 PG 触发器（D-06）。"""
    fn = f"set_{column.lower()}"
    return (
        f"CREATE OR REPLACE FUNCTION {fn}() RETURNS trigger\n"
        "LANGUAGE plpgsql AS $$\n"
        "BEGIN\n"
        f"    NEW.{quote_ident(column)} := CURRENT_TIMESTAMP;\n"
        "    RETURN NEW;\n"
        "END;\n"
        "$$;\n"
        f"CREATE TRIGGER trg_{table}_{column.lower()}\n"
        f"    BEFORE UPDATE ON {quote_ident(table)}\n"
        f"    FOR EACH ROW EXECUTE FUNCTION {fn}();"
    )


# ---------------------------------------------------------------------------
# ALTER TABLE
# ---------------------------------------------------------------------------

def parse_alter_table(stmt: str):
    m = re.match(r"(?is)^ALTER\s+TABLE\s+`?(\w+)`?\s+(.*)$", stmt)
    if not m:
        raise ConvertError(f"not an ALTER TABLE: {stmt[:80]!r}")
    table = m.group(1)
    body = m.group(2).strip()
    actions = []
    for item in split_top_level(body):
        t = item.strip()
        up = t.upper()
        if re.match(r"(?is)^ADD\s+(?:COLUMN\s+)?", t):
            rest = re.sub(r"(?is)^ADD\s+(?:COLUMN\s+)?", "", t, count=1)
            if re.match(r"(?is)^(UNIQUE\s+)?(INDEX|KEY)\b", rest):
                mm = re.match(r"(?is)^(UNIQUE\s+)?(?:INDEX|KEY)\s*(`?\w+`?)?\s*\((.*)\)\s*(?:COMMENT\s+('(?:[^'\\]|\\.|'')*'))?\s*$", rest)
                if not mm:
                    raise ConvertError(f"cannot parse ADD INDEX in {table}: {t[:100]}")
                idx_name = mm.group(2).strip("`") if mm.group(2) else None
                idx_cols = [c.strip().strip("`") for c in split_top_level(mm.group(3))]
                unique = bool(mm.group(1))
                if not idx_name:
                    idx_name = f"{'uk' if unique else 'idx'}_{table}_{'_'.join(idx_cols)}"
                actions.append({"kind": "add_index", "name": idx_name, "cols": idx_cols, "unique": unique})
                continue
            if re.match(r"(?is)^PRIMARY\s+KEY\b", rest):
                mm = re.search(r"\((.*)\)", rest, re.S)
                cols = [c.strip().strip("`") for c in split_top_level(mm.group(1))]
                actions.append({"kind": "add_pk", "cols": cols})
                continue
            if re.match(r"(?is)^CONSTRAINT\b", rest):
                raise ConvertError(f"ADD CONSTRAINT unsupported in {table}: {t[:100]}")
            col = parse_column_def(rest, table, allow_position=True)
            actions.append({"kind": "add_column", "col": col})
            continue
        mm = re.match(r"(?is)^DROP\s+(INDEX|KEY)\s+`?(\w+)`?", t)
        if mm:
            actions.append({"kind": "drop_index", "name": mm.group(2)})
            continue
        mm = re.match(r"(?is)^DROP\s+(?:COLUMN\s+)?`?(\w+)`?$", t)
        if mm:
            actions.append({"kind": "drop_column", "name": mm.group(1)})
            continue
        if re.match(r"(?is)^MODIFY\s+(?:COLUMN\s+)?", t):
            rest = re.sub(r"(?is)^MODIFY\s+(?:COLUMN\s+)?", "", t, count=1)
            col = parse_column_def(rest, table)
            actions.append({"kind": "modify_column", "col": col})
            continue
        if re.match(r"(?is)^CHANGE\s+", t):
            raise ConvertError(f"CHANGE COLUMN unsupported in {table}: {t[:100]}")
        if re.match(r"(?is)^(CONVERT\s+TO\s+CHARACTER\s+SET|DEFAULT\s+CHARACTER\s+SET|CHARACTER\s+SET|COLLATE|ENGINE|COMMENT|ALTER\s+COLUMN)", t):
            actions.append({"kind": "noop"})
            continue
        if re.match(r"(?is)^ADD\s+CONSTRAINT\b", t):
            raise ConvertError(f"ADD CONSTRAINT unsupported in {table}: {t[:100]}")
        raise ConvertError(f"unsupported ALTER action in {table}: {t[:120]}")
    return {"table": table, "actions": actions}


def convert_alter_table(stmt: str) -> str:
    a = parse_alter_table(stmt)
    table = a["table"]
    out = []
    for act in a["actions"]:
        kind = act["kind"]
        if kind == "noop":
            continue
        if kind == "add_column":
            col = act["col"]
            out.append(f"ALTER TABLE {quote_ident(table)} ADD COLUMN {render_column(col, table)};")
            if col["comment"] is not None:
                out.append(f"COMMENT ON COLUMN {quote_ident(table)}.{quote_ident(col['name'])} IS {pg_literal(col['comment'])};")
        elif kind == "modify_column":
            col = act["col"]
            pgtype = map_type(col, table)
            coll = f" COLLATE {CI_COLLATION}" if TEXT_TYPE_RE.match(pgtype) else ""
            out.append(f"ALTER TABLE {quote_ident(table)} ALTER COLUMN {quote_ident(col['name'])} TYPE {pgtype}{coll};")
            if col["comment"] is not None:
                out.append(f"COMMENT ON COLUMN {quote_ident(table)}.{quote_ident(col['name'])} IS {pg_literal(col['comment'])};")
        elif kind == "add_index":
            name = unique_index_name(act["name"], table)
            cols = ", ".join(quote_ident(c) for c in act["cols"])
            kind_word = "UNIQUE INDEX" if act["unique"] else "INDEX"
            out.append(f"CREATE {kind_word} {quote_ident(name)} ON {quote_ident(table)} ({cols});")
        elif kind == "drop_index":
            name = recall_index_name(act["name"], table)
            out.append(f"DROP INDEX IF EXISTS {quote_ident(name)};")
        elif kind == "drop_column":
            out.append(f"ALTER TABLE {quote_ident(table)} DROP COLUMN IF EXISTS {quote_ident(act['name'])};")
        elif kind == "add_pk":
            cols = ", ".join(quote_ident(c) for c in act["cols"])
            out.append(f"ALTER TABLE {quote_ident(table)} ADD PRIMARY KEY ({cols});")
        else:
            raise ConvertError(f"unhandled action {kind}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 数据语句转换
# ---------------------------------------------------------------------------

def convert_data_sql(sql: str) -> str:
    out = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c == "'":
            val, j = parse_mysql_string(sql, i)
            out.append(pg_literal(val))
            i = j
            continue
        if c == '"':
            # MySQL 默认模式下双引号也是字符串
            val, j = parse_mysql_string(sql, i)
            out.append(pg_literal(val))
            i = j
            continue
        if c == "`":
            j = sql.find("`", i + 1)
            out.append(sql[i + 1:j])
            i = j + 1
            continue
        j = i
        while j < n and sql[j] not in "'\"`":
            j += 1
        chunk = sql[i:j]
        chunk = re.sub(r"\bNOW\s*\(\s*(\d*)\s*\)",
                       lambda m: "CURRENT_TIMESTAMP" + (f"({m.group(1)})" if m.group(1) else ""),
                       chunk)
        chunk = re.sub(r"\bCURRENT_TIMESTAMP\s*\(\s*\)", "CURRENT_TIMESTAMP", chunk)
        chunk = re.sub(r"\bCURDATE\s*\(\s*\)", "CURRENT_DATE", chunk)
        out.append(chunk)
        i = j
    return "".join(out)


# ---------------------------------------------------------------------------
# MySQL JSON 函数 -> PostgreSQL jsonb 函数
# ---------------------------------------------------------------------------

def _pg_string_end(s: str, i: int) -> int:
    """s[i] == '\''，返回字符串结束后的下标（PG 单引号字面量，'' 转义）。"""
    i += 1
    n = len(s)
    while i < n:
        if s[i] == "'":
            if i + 1 < n and s[i + 1] == "'":
                i += 2
                continue
            return i + 1
        i += 1
    raise ConvertError("unterminated string")


def _unquote_pg(lit: str) -> str:
    lit = lit.strip()
    if lit.startswith("E'") or lit.startswith("e'"):
        lit = lit[1:]
    if lit.startswith("'") and lit.endswith("'"):
        return lit[1:-1].replace("''", "'")
    raise ConvertError(f"expected string literal, got {lit[:40]!r}")


def _parse_json_path(pg_lit: str):
    """'$.a.b' / '$[0].label' / '$' -> ['a','b'] / ['0','label'] / []"""
    p = _unquote_pg(pg_lit)
    if not p.startswith("$"):
        raise ConvertError(f"bad json path {p!r}")
    rest = p[1:]
    keys = []
    i, n = 0, len(rest)
    while i < n:
        if rest[i] == ".":
            i += 1
            j = i
            while j < n and rest[j] not in ".[":
                j += 1
            keys.append(rest[i:j])
            i = j
        elif rest[i] == "[":
            j = rest.find("]", i)
            keys.append(rest[i + 1:j])
            i = j + 1
        else:
            raise ConvertError(f"bad json path {p!r}")
    return keys


def _pg_path_literal(keys):
    return "'{" + ",".join(keys) + "}'"


def _rewrite_casts(text: str) -> str:
    """CAST(x AS JSON/CHAR/SIGNED) -> PG 写法。"""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "'":
            j = _pg_string_end(text, i)
            out.append(text[i:j])
            i = j
            continue
        m = re.match(r"(?i)CAST\s*\(", text[i:])
        if m:
            open_idx = i + m.end() - 1
            close_idx = find_matching_paren(text, open_idx)
            inner = text[open_idx + 1:close_idx]
            mm = re.search(r"(?is)\s+AS\s+(JSON|CHAR|SIGNED)\s*$", inner)
            if mm:
                expr = inner[:mm.start()].strip()
                target = mm.group(1).upper()
                if target == "JSON":
                    out.append(f"({expr})::jsonb")
                elif target == "CHAR":
                    out.append(f"({expr})::text")
                else:
                    out.append(f"CAST({expr} AS integer)")
                i = close_idx + 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def _jsonb_value(transformed: str, raw: str) -> str:
    r = raw.strip()
    if re.match(r"(?i)^JSON_(OBJECT|ARRAY|SET|REMOVE|EXTRACT|ARRAY_APPEND|ARRAYAGG)\b", r):
        return transformed
    if "::jsonb" in transformed and r.startswith("("):
        return transformed
    if r.startswith("'") or r.startswith("E'") or r.startswith("e'"):
        return f"to_jsonb(({transformed})::text)"
    return f"to_jsonb({transformed})"


def _extract_doc_path(raw_args):
    """给 JSON_EXTRACT 的原始参数，返回 (doc_expr, keys)。"""
    if len(raw_args) != 2:
        raise ConvertError(f"JSON_EXTRACT expects 2 args, got {raw_args}")
    doc = _rewrite_json(raw_args[0].strip())
    keys = _parse_json_path(_rewrite_json(raw_args[1].strip()))
    if not keys:
        return f"({doc})", keys
    return doc, keys


def _arrow(doc: str, keys, text_form: bool) -> str:
    if len(keys) == 1:
        op = "->>" if text_form else "->"
        return f"({doc} {op} '{keys[0].replace(chr(39), chr(39)*2)}')"
    op = "#>>" if text_form else "#>"
    return f"({doc} {op} {_pg_path_literal(keys)})"


def _apply_json_func(fname: str, raw_args):
    args = [a.strip() for a in raw_args]
    targs = [_rewrite_json(a) for a in args]
    up = fname.upper()
    if up == "JSON_OBJECT":
        return "jsonb_build_object(" + ", ".join(targs) + ")"
    if up == "JSON_ARRAY":
        return "jsonb_build_array(" + ", ".join(targs) + ")"
    if up == "JSON_SET":
        if len(targs) < 3 or (len(targs) - 1) % 2 != 0:
            raise ConvertError(f"bad JSON_SET args: {raw_args}")
        expr = targs[0]
        for k in range(0, len(targs) - 1, 2):
            keys = _parse_json_path(targs[k + 1])
            val = _jsonb_value(targs[k + 2], args[k + 2])
            expr = f"jsonb_set({expr}, {_pg_path_literal(keys)}, {val})"
        return expr
    if up == "JSON_REMOVE":
        expr = targs[0]
        for p in targs[1:]:
            keys = _parse_json_path(p)
            if len(keys) != 1:
                raise ConvertError(f"JSON_REMOVE nested path unsupported: {p}")
            expr = f"({expr} - '{keys[0]}')"
        return expr
    if up == "JSON_EXTRACT":
        doc, keys = _extract_doc_path(args)
        return _arrow(doc, keys, text_form=False)
    if up == "JSON_UNQUOTE":
        raw = args[0] if args else ""
        m = re.match(r"(?is)^JSON_EXTRACT\s*\((.*)\)$", raw)
        if m:
            inner_args = split_top_level(m.group(1))
            doc, keys = _extract_doc_path([a.strip() for a in inner_args])
            return _arrow(doc, keys, text_form=True)
        return targs[0]
    if up == "JSON_CONTAINS_PATH":
        if len(targs) != 3 or _unquote_pg(targs[1]) != "one":
            raise ConvertError(f"JSON_CONTAINS_PATH unsupported form: {raw_args}")
        keys = _parse_json_path(targs[2])
        if len(keys) != 1:
            raise ConvertError("JSON_CONTAINS_PATH only supports top-level path")
        return f"jsonb_exists({targs[0]}, '{keys[0]}')"
    if up == "JSON_ARRAY_APPEND":
        if len(targs) != 3 or _unquote_pg(targs[1]) != "$":
            raise ConvertError(f"JSON_ARRAY_APPEND unsupported form: {raw_args}")
        return f"(COALESCE({targs[0]}, '[]'::jsonb) || jsonb_build_array({targs[2]}))"
    raise ConvertError(f"unsupported JSON function {fname}")


def _rewrite_json(text: str) -> str:
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "'":
            j = _pg_string_end(text, i)
            out.append(text[i:j])
            i = j
            continue
        m = re.match(r"(?i)(JSON_[A-Z_]+)\s*\(", text[i:])
        if m:
            open_idx = i + m.end() - 1
            close_idx = find_matching_paren(text, open_idx)
            inner = text[open_idx + 1:close_idx]
            raw_args = [a.strip() for a in split_top_level(inner)] if inner.strip() else []
            out.append(_apply_json_func(m.group(1), raw_args))
            i = close_idx + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def convert_json_sql(sql: str) -> str:
    """对已做基础转换的 SQL 再处理 MySQL JSON 函数。"""
    if "JSON_" not in sql.upper() and "AS JSON" not in sql.upper() and "AS SIGNED" not in sql.upper() \
            and "AS CHAR" not in sql.upper():
        return sql
    if "JSON_TABLE" in sql.upper() or "JSON_ARRAYAGG" in sql.upper():
        raise ConvertError("JSON_TABLE / JSON_ARRAYAGG requires manual conversion")
    s = sql
    # JSON_SEARCH(... '$[*].key') IS NULL -> NOT EXISTS (...)
    s = re.sub(
        r"(?is)JSON_SEARCH\s*\(\s*(\w+)\s*,\s*'one'\s*,\s*'([^']*)'\s*,\s*NULL\s*,\s*'\$\[\*\]\.key'\s*\)\s*IS\s+NULL",
        lambda m: f"NOT EXISTS (SELECT 1 FROM jsonb_array_elements({m.group(1)}) e WHERE e ->> 'key' = '{m.group(2)}')",
        s,
    )
    s = _rewrite_casts(s)
    s = _rewrite_json(s)
    # JSON_EXTRACT 结果参与比较时，改用文本形态 ->> / #>>
    s = re.sub(
        r"\((\w+) -> ('(?:[^']|'')*')\)(?=\s*(?:<>|!=|=|NOT\s+IN\b|IN\b|LIKE\b|ILIKE\b))",
        r"(\1 ->> \2)",
        s,
    )
    s = re.sub(
        r"\((\w+) #> ('\{[^']*\}')\)(?=\s*(?:<>|!=|=|NOT\s+IN\b|IN\b|LIKE\b|ILIKE\b))",
        r"(\1 #>> \2)",
        s,
    )
    return s


# ---------------------------------------------------------------------------
# MySQL schema 模拟（用于补齐无列名 INSERT 的列名）
# ---------------------------------------------------------------------------

class SchemaSim:
    def __init__(self):
        self.tables = {}

    def apply(self, sql: str, filename: str = ""):
        head = re.match(r"(?is)^\s*([A-Za-z]+)\s+([A-Za-z]+)", sql)
        if not head:
            return
        w1 = head.group(1).upper()
        w2 = head.group(2).upper()
        if w1 == "CREATE" and w2 == "TABLE":
            t = parse_create_table(sql)
            table = t["table"]
            cols = [c["name"] for c in t["cols"]]
            if t["if_not_exists"] and table in self.tables:
                return
            self.tables[table] = cols
        elif w1 == "DROP" and w2 == "TABLE":
            m = re.match(r"(?is)^DROP\s+TABLE\s+(IF\s+EXISTS\s+)?`?(\w+)`?", sql)
            if m:
                self.tables.pop(m.group(2), None)
        elif w1 == "ALTER" and w2 == "TABLE":
            a = parse_alter_table(sql)
            table = a["table"]
            cols = self.tables.get(table)
            if cols is None:
                return
            for act in a["actions"]:
                k = act["kind"]
                if k == "add_column":
                    name = act["col"]["name"]
                    if name in cols:
                        continue
                    after = act["col"]["after"]
                    if act["col"]["first"]:
                        cols.insert(0, name)
                    elif after and after in cols:
                        cols.insert(cols.index(after) + 1, name)
                    else:
                        cols.append(name)
                elif k == "drop_column":
                    if act["name"] in cols:
                        cols.remove(act["name"])
        elif w1 == "TRUNCATE":
            pass

    def apply_dynamic(self, ops):
        for table, after, col in ops:
            cols = self.tables.get(table)
            if cols is None:
                continue
            if col in cols:
                continue
            if after and after in cols:
                cols.insert(cols.index(after) + 1, col)
            else:
                cols.append(col)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

_PG_STR_RE = re.compile(r"'(?:[^']|'')*'")


def rewrite_like(sql: str) -> str:
    """给需要确定性排序规则的文本函数/操作符补上 COLLATE "und-x-icu"。

    文本列是 COLLATE ci_ai（非确定性），而 PG 的以下操作不支持非确定性排序规则：
    - LIKE / ILIKE（报 “LIKE 不支持非确定性排序规则”）
    - substring 搜索类函数 replace / strpos / position / regexp_*（报 “nondeterministic
      collations are not supported for substring searches”）
    MySQL 的 LIKE 不区分大小写，故统一改写为 ILIKE；replace/strpos 在 MySQL 本身区分大小写，
    改写后仍是确定性 ICU 比较（保持区分大小写）。
    只在字符串字面量之外替换，避免误伤数据内容。
    """
    parts = _PG_STR_RE.split(sql)
    lits = _PG_STR_RE.findall(sql)
    out = []

    def add_collate(m):
        fn, arg, cast = m.group(1), m.group(2), m.group(3) or ""
        return f"{fn}({arg}{cast} COLLATE \"{DET_COLLATION}\","

    for i, chunk in enumerate(parts):
        chunk = re.sub(r"(?i)\bNOT\s+LIKE\b", f'COLLATE "{DET_COLLATION}" NOT ILIKE', chunk)
        chunk = re.sub(r"(?i)\bLIKE\b", f'COLLATE "{DET_COLLATION}" ILIKE', chunk)
        chunk = re.sub(
            r"(?i)\b(REPLACE|STRPOS)\s*\(\s*([A-Za-z_][\w.]*)(::text)?\s*,",
            add_collate,
            chunk,
        )
        out.append(chunk)
        if i < len(lits):
            out.append(lits[i])
    return "".join(out)


def parse_master():
    text = MASTER.read_text(encoding="utf-8")
    entries = []
    for block in re.split(r"\n\s*-\s*changeSet:", text)[1:]:
        id_m = re.search(r"\bid:\s*(\S+)", block)
        author_m = re.search(r"\bauthor:\s*(\S+)", block)
        path_m = re.search(r"\bpath:\s*classpath:db/changelog/(\S+\.sql)", block)
        if not (id_m and author_m and path_m):
            raise ConvertError(f"cannot parse changeSet block: {block[:100]!r}")
        entries.append({"id": id_m.group(1), "author": author_m.group(1), "file": path_m.group(1)})
    return entries


def main(argv):
    check_only = "--check" in argv
    entries = parse_master()
    print(f"master entries: {len(entries)}")

    sim = SchemaSim()
    out_files = {}
    warnings = []

    for e in entries:
        fname = e["file"]
        src_text = (SRC / fname).read_text(encoding="utf-8-sig")
        stmts = scan_statements(src_text)

        # 1) 用 MySQL 语句更新 schema 模拟
        for st in stmts:
            try:
                sim.apply(st["sql"], fname)
            except ConvertError as exc:
                # 手工文件里可能含动态 SQL 等无法解析的语句，忽略
                if fname not in MANUAL_FILES:
                    warnings.append(f"{fname}: schema sim skipped: {exc}")
        sim.apply_dynamic(DYNAMIC_COLUMN_OPS.get(fname, []))

        if fname in MANUAL_FILES:
            manual_path = MANUAL / fname
            if not manual_path.exists():
                raise ConvertError(f"missing manual PG file: {manual_path}")
            out_files[fname] = manual_path.read_text(encoding="utf-8")
            continue

        # 2) 转换为 PostgreSQL
        out_parts = []
        for st in stmts:
            prefix = st["prefix"].strip("\n")
            sql = st["sql"].strip()
            head = re.match(r"(?is)^\s*([A-Za-z]+)(?:\s+([A-Za-z]+))?", sql)
            w1 = head.group(1).upper()
            w2 = (head.group(2) or "").upper()
            converted = None
            if w1 == "START" and w2 == "TRANSACTION":
                converted = ""
            elif w1 == "COMMIT" or w1 == "BEGIN":
                converted = ""
            elif w1 == "CREATE" and w2 == "TABLE":
                converted = convert_create_table(sql)
            elif w1 == "ALTER" and w2 == "TABLE":
                converted = convert_alter_table(sql)
            elif w1 == "DROP" and w2 == "TABLE":
                converted = convert_data_sql(sql) + ";"
            elif w1 in ("INSERT", "UPDATE", "DELETE"):
                body = sql
                if w1 == "INSERT":
                    m = re.match(r"(?is)^INSERT\s+INTO\s+`?(\w+)`?\s+(\(|VALUES\b)(.*)$", body)
                    if not m:
                        raise ConvertError(f"{fname}: cannot parse INSERT: {sql[:100]}")
                    tbl = m.group(1)
                    if m.group(2) == "VALUES":
                        cols = sim.tables.get(tbl)
                        if cols is None:
                            raise ConvertError(f"{fname}: INSERT into unknown table {tbl}")
                        body = f"INSERT INTO {tbl} ({', '.join(cols)}) VALUES{m.group(3)}"
                converted = convert_json_sql(convert_data_sql(body))
                # jsonb 列上使用 LIKE/ILIKE 时先转 text（MySQL 会隐式转字符串）
                converted = re.sub(
                    r"(?i)\b(config_json|fields|snapshot_data|changed_fields|param_info|context_providers)\s+(I?LIKE\b)",
                    r"(\1::text) \2",
                    converted,
                )
                converted = rewrite_like(converted)
                converted += ";"
            else:
                raise ConvertError(f"{fname}: unsupported statement: {sql[:80]!r}")
            if converted:
                out_parts.append((prefix + "\n" if prefix else "") + converted)

        out_files[fname] = "\n\n".join(out_parts) + "\n"

    if check_only:
        print("check done, no files written")
        return 0

    # D-02：排序规则必须先于建表创建（放在 master 最前面）
    out_files = {COLLATION_FILE: (
        "-- D-02：非确定性 ICU 排序规则（不区分大小写、不区分重音），\n"
        "-- 由所有文本列通过 COLLATE ci_ai 引用，等价 MySQL 的 *_ci 排序规则。\n"
        f"CREATE COLLATION IF NOT EXISTS {CI_COLLATION} "
        "(provider = icu, locale = 'und-u-ks-level2', deterministic = false);\n"
    ), **out_files}

    OUT.mkdir(parents=True, exist_ok=True)
    # 清理旧的自动生成内容（保留 manual 复制出来的同名文件由本次重写覆盖）
    for old in OUT.glob("*.sql"):
        old.unlink()
    for fname, content in out_files.items():
        (OUT / fname).write_text(content, encoding="utf-8", newline="\n")

    # 生成 master yaml
    yaml_lines = [
        "# PostgreSQL 专用 Liquibase 主文件",
        "# 与 db/changelog/db.changelog-master.yaml 一一对应，changeSet id / author 保持一致",
        "databaseChangeLog:",
        "  - changeSet:",
        f"      id: {COLLATION_CHANGESET_ID}",
        "      author: xiaozhi",
        "      comment: 创建非确定性 ICU 排序规则 ci_ai（D-02）",
        "      changes:",
        "        - sqlFile:",
        "            encoding: utf8",
        f"            path: classpath:db/changelog-pg/{COLLATION_FILE}",
    ]
    for e in entries:
        yaml_lines += [
            "  - changeSet:",
            f"      id: {e['id']}",
            f"      author: {e['author']}",
            "      changes:",
            "        - sqlFile:",
            "            encoding: utf8",
            f"            path: classpath:db/changelog-pg/{e['file']}",
        ]
        # 含 PL/pgSQL 函数（$$ 包裹）的文件不能用默认的按分号切分，整文件一次提交
        if "$$" in out_files[e["file"]]:
            yaml_lines.insert(len(yaml_lines) - 1, "            splitStatements: false")
    (OUT / "db.changelog-master-pg.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8", newline="\n")

    print(f"written {len(out_files)} sql files to {OUT}")
    print(f"manual files: {len(MANUAL_FILES)}")
    if warnings:
        print("warnings:")
        for w in warnings:
            print("  " + w)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ConvertError as exc:
        print("ERROR:", exc, file=sys.stderr)
        sys.exit(1)
