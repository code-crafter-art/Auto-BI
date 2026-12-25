"use client";

import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

interface MarkdownTextProps {
  text: string;
}

function normalizePythonCodeBlocks(text: string) {
  const toFence = (code: string) =>
    `\n\n\`\`\`python\n${code.replace(/\r\n/g, "\n").trim()}\n\`\`\`\n\n`;
  return text
    .replace(/<python_code_block>\s*([\s\S]*?)\s*<\/python_code_block>/gi, (_m, code: string) => toFence(code))
    .replace(/<python_code_block>\s*([\s\S]*)$/gi, (_m, code: string) => toFence(code));
}

function stripGeneratedImageMarkdown(text: string) {
  return text
    .replace(/^\s*!\[[^\]]*\]\([^)]*\)\s*$/gim, "")
    .replace(/<img[^>]*>/gi, "")
    .replace(/\n{3,}/g, "\n\n");
}

export default function MarkdownText({ text }: MarkdownTextProps) {
  const normalizedText = stripGeneratedImageMarkdown(normalizePythonCodeBlocks(text || ""));

  return (
    <div className="markdown-body text-[14.5px] leading-[1.72] text-zinc-700">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          h1: ({ children }) => (
            <h1 className="mb-2 mt-5 text-lg font-semibold tracking-tight text-zinc-950">{children}</h1>
          ),
          h2: ({ children }) => (
            <h2 className="mb-2 mt-5 text-[15.5px] font-semibold tracking-tight text-zinc-950">{children}</h2>
          ),
          h3: ({ children }) => (
            <h3 className="mb-1.5 mt-4 text-[14px] font-semibold text-zinc-900">{children}</h3>
          ),
          h4: ({ children }) => (
            <h4 className="mb-1 mt-3 text-[13.5px] font-semibold text-zinc-800">{children}</h4>
          ),
          p: ({ children }) => (
            <p className="mb-2.5 leading-[1.72] text-zinc-700 last:mb-0">{children}</p>
          ),
          ul: ({ children }) => (
            <ul className="mb-3 list-disc space-y-1 pl-5 text-zinc-700 marker:text-zinc-300">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="mb-3 list-decimal space-y-1 pl-5 text-zinc-700 marker:text-zinc-400">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-[1.68]">{children}</li>,
          strong: ({ children }) => <strong className="font-semibold text-zinc-950">{children}</strong>,
          hr: () => <hr className="my-5 border-zinc-200/80" />,
          table: ({ children }) => (
            <div className="my-3 overflow-x-auto rounded-lg border border-zinc-200">
              <table className="min-w-full border-collapse text-[12.5px] tabular-nums">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-zinc-50 text-zinc-600">{children}</thead>,
          th: ({ children }) => (
            <th className="whitespace-nowrap border-b border-zinc-200 px-3 py-2 text-left text-[11.5px] font-medium text-zinc-500">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="border-t border-zinc-100 px-3 py-2 text-zinc-700">{children}</td>
          ),
          code: ({ className, children, ...props }) => {
            if (!className) {
              return (
                <code
                  className="rounded border border-zinc-200/70 bg-zinc-100 px-1.5 py-0.5 font-mono text-[12.5px] text-zinc-800"
                  {...props}
                >
                  {children}
                </code>
              );
            }
            return (
              <pre className="my-3 max-h-[380px] overflow-auto rounded-lg border border-zinc-800 bg-[#0f1117] p-3.5 font-mono text-[12px] leading-relaxed text-zinc-200">
                <code className={className} {...props}>
                  {children}
                </code>
              </pre>
            );
          },
          blockquote: ({ children }) => (
            <blockquote className="my-3 border-l-2 border-zinc-300 pl-3.5 text-zinc-500">
              {children}
            </blockquote>
          ),
          a: ({ children, href }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 underline decoration-blue-600/30 underline-offset-2 hover:decoration-blue-600"
            >
              {children}
            </a>
          ),
          img: () => null,
        }}
      >
        {normalizedText}
      </ReactMarkdown>
    </div>
  );
}
