"use client";

import React from "react";

const SQL_KEYWORDS = new Set([
  "SELECT", "FROM", "WHERE", "JOIN", "LEFT", "RIGHT", "INNER", "OUTER", "CROSS",
  "ON", "AS", "GROUP", "BY", "ORDER", "DESC", "ASC", "LIMIT", "OFFSET", "HAVING",
  "WITH", "AND", "OR", "NOT", "IN", "IS", "NULL", "CASE", "WHEN", "THEN", "ELSE",
  "END", "DISTINCT", "UNION", "ALL", "OVER", "PARTITION", "BETWEEN", "LIKE", "CAST",
  "TRUE", "FALSE", "DATE_TRUNC", "STRFTIME", "DATEDIFF", "COALESCE", "ROUND",
  "COUNT", "SUM", "AVG", "MIN", "MAX", "NULLIF", "FILTER", "DROP", "DELETE", "TABLE",
  "INSERT", "UPDATE", "ALTER", "CREATE",
]);

const TOKEN_RE =
  /(--[^\n]*)|('(?:''|[^'])*')|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_][A-Za-z0-9_]*)\b|([(),.;=<>+\-*/]+)/g;

function highlightLine(line: string, lineIdx: number) {
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  TOKEN_RE.lastIndex = 0;

  while ((match = TOKEN_RE.exec(line)) !== null) {
    if (match.index > lastIndex) {
      parts.push(line.slice(lastIndex, match.index));
    }
    const [full, comment, str, num, ident, punct] = match;
    const key = `${lineIdx}-${match.index}`;
    if (comment) {
      parts.push(<span key={key} className="text-slate-500 italic">{comment}</span>);
    } else if (str) {
      parts.push(<span key={key} className="text-emerald-300">{str}</span>);
    } else if (num) {
      parts.push(<span key={key} className="text-amber-300">{num}</span>);
    } else if (ident) {
      const upper = ident.toUpperCase();
      if (SQL_KEYWORDS.has(upper)) {
        const isFn = ["COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "COALESCE", "DATE_TRUNC", "STRFTIME", "DATEDIFF", "NULLIF", "CAST"].includes(upper);
        const isDanger = ["DROP", "DELETE", "ALTER", "INSERT", "UPDATE"].includes(upper);
        parts.push(
          <span
            key={key}
            className={
              isDanger
                ? "font-medium text-rose-400"
                : isFn
                ? "text-cyan-300"
                : "font-medium text-sky-400"
            }
          >
            {ident}
          </span>
        );
      } else {
        parts.push(<span key={key} className="text-slate-100">{ident}</span>);
      }
    } else if (punct) {
      parts.push(<span key={key} className="text-slate-400">{punct}</span>);
    } else {
      parts.push(full);
    }
    lastIndex = match.index + full.length;
  }

  if (lastIndex < line.length) {
    parts.push(line.slice(lastIndex));
  }
  return parts.length ? parts : " ";
}

export default function SqlHighlight({
  code,
  className = "",
  showLineNumbers = true,
}: {
  code: string;
  className?: string;
  showLineNumbers?: boolean;
}) {
  const lines = code.replace(/\r\n/g, "\n").trimEnd().split("\n");

  return (
    <div className={`overflow-auto bg-[#0b101b] font-mono text-[12px] leading-[1.7] ${className}`}>
      <table className="w-full border-collapse">
        <tbody>
          {lines.map((line, idx) => (
            <tr key={idx} className="hover:bg-white/[0.03]">
              {showLineNumbers && (
                <td className="w-10 select-none border-r border-white/[0.06] py-0 pl-3.5 pr-3 text-right text-[10.5px] tabular-nums text-slate-600">
                  {idx + 1}
                </td>
              )}
              <td className="whitespace-pre py-0 pl-4 pr-5 text-slate-200">
                {highlightLine(line, idx)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
