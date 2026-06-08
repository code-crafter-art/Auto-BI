"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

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

export default function MarkdownText({ text }: MarkdownTextProps) {
  const normalizedText = normalizePythonCodeBlocks(text);

  return (
    <div className="markdown-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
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
        }}
      >
        {normalizedText}
      </ReactMarkdown>
    </div>
  );
}
