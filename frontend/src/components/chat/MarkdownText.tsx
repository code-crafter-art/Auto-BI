"use client";

import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

interface MarkdownTextProps {
  text: string;
}

function normalizePythonCodeBlocks(text: string) {
  const toFence = (code: string) => {
    const normalized = code
      .replace(/\r\n/g, "\n")
      .replace(/^\s+|\s+$/g, "");
    return `\n\n\`\`\`python\n${normalized}\n\`\`\`\n\n`;
  };

  return text
    .replace(/<python_code_block>\s*([\s\S]*?)\s*<\/python_code_block>/gi, (_match, code: string) => toFence(code))
    .replace(/<python_code_block>\s*([\s\S]*)$/gi, (_match, code: string) => toFence(code));
}

function stripGeneratedImageMarkdown(text: string) {
  return text
    // 移除整行的 markdown 图片语法
    .replace(/^\s*!\[[^\]\n]*(?:图|Figure|Fig\.)\s*\d+[^\]\n]*\]\([^\)\n]*\)\s*$/gim, "")
    .replace(/^\s*!\[[^\]\n]*\]\((?:\.\/?|\/)?(?:[\w.()\-一-鿿% ]+\.(?:png|jpe?g|gif|svg|webp|bmp))\)\s*$/gim, "")
    // 移除行内的任何 markdown 图片语法（避免残留）
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
    // 移除任何 HTML img 标签
    .replace(/<img[^>]*>/gi, "")
    // 清理可能残留的单独图片标记字符
    .replace(/^!$/gm, "")
    .replace(/\n{3,}/g, "\n\n");
}

function normalizePlainTextTables(text: string) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const result: string[] = [];
  let index = 0;
  let inFence = false;

  const splitRow = (line: string) => line.trim().split(/\t+| {2,}/).map((cell) => cell.trim()).filter(Boolean);
  const isTableLine = (line: string) => {
    if (!line.trim() || /^\s*[-*+]\s+/.test(line) || /^\s*\d+[.)]\s+/.test(line)) return false;
    return splitRow(line).length >= 2;
  };
  const escapeCell = (cell: string) => cell.replace(/\|/g, "\\|");

  while (index < lines.length) {
    const line = lines[index];
    if (/^\s*```/.test(line)) {
      inFence = !inFence;
      result.push(line);
      index += 1;
      continue;
    }
    if (inFence || !isTableLine(line)) {
      result.push(line);
      index += 1;
      continue;
    }

    const rows: string[][] = [];
    let cursor = index;
    while (cursor < lines.length && isTableLine(lines[cursor])) {
      rows.push(splitRow(lines[cursor]));
      cursor += 1;
    }

    const columnCount = Math.max(...rows.map((row) => row.length));
    if (rows.length >= 2 && columnCount >= 2) {
      const normalizedRows = rows.map((row) => Array.from({ length: columnCount }, (_, i) => escapeCell(row[i] || "")));
      result.push(`| ${normalizedRows[0].join(" | ")} |`);
      result.push(`| ${Array.from({ length: columnCount }, () => "---").join(" | ")} |`);
      normalizedRows.slice(1).forEach((row) => result.push(`| ${row.join(" | ")} |`));
      index = cursor;
    } else {
      result.push(line);
      index += 1;
    }
  }

  return result.join("\n");
}

export default function MarkdownText({ text }: MarkdownTextProps) {
  const normalizedText = normalizePlainTextTables(stripGeneratedImageMarkdown(normalizePythonCodeBlocks(text)));

  return (
    <div className="markdown-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          h1: ({ children }) => <h1 className="text-base font-bold text-slate-800 mt-3 mb-1.5">{children}</h1>,
          h2: ({ children }) => <h2 className="text-sm font-bold text-slate-800 mt-3 mb-1.5">{children}</h2>,
          h3: ({ children }) => <h3 className="text-[13px] font-bold text-slate-800 mt-2.5 mb-1">{children}</h3>,
          h4: ({ children }) => <h4 className="text-xs font-bold text-slate-700 mt-2 mb-0.5">{children}</h4>,
          p: ({ children }) => <p className="text-[13px] text-slate-600 leading-relaxed mb-1.5 last:mb-0">{children}</p>,
          ul: ({ children }) => <ul className="list-disc pl-4 mb-1.5 text-[13px] text-slate-600 space-y-0.5">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal pl-4 mb-1.5 text-[13px] text-slate-600 space-y-0.5">{children}</ol>,
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => <strong className="font-semibold text-slate-700">{children}</strong>,
          hr: () => <hr className="my-2 border-slate-100" />,
          table: ({ children }) => (
            <div className="my-2 overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="min-w-full border-collapse text-[12px] text-slate-600">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-slate-50 text-slate-700">{children}</thead>,
          th: ({ children }) => <th className="border-b border-slate-200 px-2 py-1.5 text-left font-semibold whitespace-nowrap">{children}</th>,
          td: ({ children }) => <td className="border-t border-slate-100 px-2 py-1.5 align-top">{children}</td>,
          code: ({ className, children, ...props }) => {
            const isInline = !className;
            if (isInline) {
              return (
                <code className="px-1 py-0.5 rounded bg-slate-100 text-[12px] font-mono text-pink-600" {...props}>
                  {children}
                </code>
              );
            }
            return (
              <pre className="my-2 max-h-[360px] p-3 rounded-lg bg-slate-900 text-slate-100 text-[12px] font-mono overflow-auto leading-relaxed border border-slate-700 shadow-inner">
                <code className={className} {...props}>{children}</code>
              </pre>
            );
          },
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-[#7c3aed]/30 pl-3 my-1.5 text-[13px] text-slate-500 italic">
              {children}
            </blockquote>
          ),
          a: ({ children, href }) => (
            <a href={href} target="_blank" rel="noopener noreferrer" className="text-[#7c3aed] hover:underline">
              {children}
            </a>
          ),
          // 完全禁止图片渲染，避免损坏的图标显示
          img: ({ alt, src }) => {
            // 如果有 alt 文本且看起来像图表标题，只显示文本
            if (alt && /图|图表|Figure|Fig/i.test(alt)) {
              return <span className="text-slate-600 text-sm">{alt}</span>;
            }
            return null;
          },
        }}
      >
        {normalizedText}
      </ReactMarkdown>
    </div>
  );
}
