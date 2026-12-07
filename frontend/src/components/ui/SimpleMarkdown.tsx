import React from "react";

const SAFE_URL_RE = /^(https?:\/\/|\/)/i;

const INLINE_TOKEN_RE =
  /(`[^`]+`|\[[^\]]+\]\([^)]+\)|\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|\*[^*\n]+\*|(?<!\w)_[^_\n]+_(?!\w))/g;

export function renderInlineMarkdown(text: string): React.ReactNode[] {
  const parts = text.split(INLINE_TOKEN_RE);
  return parts.map((part, idx) => {
    if (!part) return null;

    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-100 px-1 py-0.5 text-[11px] font-mono text-slate-800"
        >
          {part.slice(1, -1)}
        </code>
      );
    }

    if (part.startsWith("[") && part.includes("](") && part.endsWith(")")) {
      const splitIdx = part.indexOf("](");
      const label = part.slice(1, splitIdx);
      const href = part.slice(splitIdx + 2, -1).trim();
      if (SAFE_URL_RE.test(href)) {
        return (
          <a
            key={idx}
            href={href}
            target={href.startsWith("http") ? "_blank" : undefined}
            rel={href.startsWith("http") ? "noreferrer noopener" : undefined}
            className="font-medium text-emerald-700 underline underline-offset-2 hover:text-emerald-800"
          >
            {renderInlineMarkdown(label)}
          </a>
        );
      }
      return <React.Fragment key={idx}>{label}</React.Fragment>;
    }

    if (part.startsWith("***") && part.endsWith("***") && part.length > 6) {
      return (
        <strong key={idx} className="font-semibold italic text-slate-900">
          {renderInlineMarkdown(part.slice(3, -3))}
        </strong>
      );
    }

    if (
      ((part.startsWith("**") && part.endsWith("**")) ||
        (part.startsWith("__") && part.endsWith("__"))) &&
      part.length > 4
    ) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {renderInlineMarkdown(part.slice(2, -2))}
        </strong>
      );
    }

    if (part.startsWith("~~") && part.endsWith("~~") && part.length > 4) {
      return (
        <del key={idx} className="text-slate-500">
          {renderInlineMarkdown(part.slice(2, -2))}
        </del>
      );
    }

    if (
      ((part.startsWith("*") && part.endsWith("*")) ||
        (part.startsWith("_") && part.endsWith("_"))) &&
      part.length > 2
    ) {
      return (
        <em key={idx} className="italic text-slate-800">
          {renderInlineMarkdown(part.slice(1, -1))}
        </em>
      );
    }

    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

interface ListNode {
  ordered: boolean;
  text: string;
  children: ListNode[];
  indent: number;
}

function splitTableRow(rowLine: string): string[] {
  const trimmed = rowLine.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return false;
  const cells = splitTableRow(trimmed);
  return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function parseAlignments(sepLine: string): Array<"left" | "center" | "right"> {
  return splitTableRow(sepLine).map((cell) => {
    if (cell.startsWith(":") && cell.endsWith(":")) return "center";
    if (cell.endsWith(":")) return "right";
    return "left";
  });
}

function renderListTree(nodes: ListNode[], keyPrefix: string): React.ReactNode {
  if (nodes.length === 0) return null;
  const ordered = nodes[0].ordered;
  const Tag = ordered ? "ol" : "ul";
  return (
    <Tag
      key={keyPrefix}
      className={`${ordered ? "list-decimal" : "list-disc"} space-y-1.5 pl-4 text-xs leading-relaxed text-slate-700`}
    >
      {nodes.map((node, i) => (
        <li key={`${keyPrefix}-${i}`} className="space-y-1">
          <span>{renderInlineMarkdown(node.text)}</span>
          {node.children.length > 0 && renderListTree(node.children, `${keyPrefix}-${i}-sub`)}
        </li>
      ))}
    </Tag>
  );
}

const LIST_ITEM_RE = /^(\s*)([-*•]|\d+[.)])\s+(.*)$/;
const HEADING_RE = /^(#{1,6})\s+(.+)$/;
const HR_RE = /^(\*{3,}|-{3,}|_{3,})$/;

export function SimpleMarkdown({ content }: { content: string }) {
  const lines = (content || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];

  let i = 0;
  while (i < lines.length) {
    const rawLine = lines[i];
    const trimmed = rawLine.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Fenced code blocks
    if (trimmed.startsWith("```")) {
      const codeLines: string[] = [];
      const startIdx = i;
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length && lines[i].trim().startsWith("```")) i++;
      blocks.push(
        <pre
          key={`code-${startIdx}`}
          className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-[11px] font-mono leading-relaxed text-slate-100"
        >
          <code>{codeLines.join("\n")}</code>
        </pre>
      );
      continue;
    }

    // Horizontal rule
    if (HR_RE.test(trimmed)) {
      blocks.push(<hr key={`hr-${i}`} className="my-2 border-slate-200" />);
      i++;
      continue;
    }

    // Headings H1-H6
    const headingMatch = trimmed.match(HEADING_RE);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const cls =
        level === 1
          ? "pt-1.5 text-sm font-bold text-slate-900"
          : level === 2
            ? "pt-1.5 text-[13px] font-bold text-slate-900"
            : level === 3
              ? "pt-1 text-xs font-bold text-slate-800"
              : "pt-0.5 text-xs font-semibold text-slate-800";
      blocks.push(
        <p key={`h-${i}`} className={cls}>
          {renderInlineMarkdown(headingMatch[2])}
        </p>
      );
      i++;
      continue;
    }

    // Blockquotes
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      const startIdx = i;
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push(
        <blockquote
          key={`bq-${startIdx}`}
          className="border-l-2 border-emerald-400 bg-emerald-50/40 pl-3 py-1.5 pr-2 text-xs text-slate-700"
        >
          <SimpleMarkdown content={quoteLines.join("\n")} />
        </blockquote>
      );
      continue;
    }

    // GFM Tables (header line with | followed by separator row)
    if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const startIdx = i;
      const headers = splitTableRow(trimmed);
      const alignments = parseAlignments(lines[i + 1]);
      i += 2;
      const bodyRows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes("|") && !HR_RE.test(lines[i].trim())) {
        bodyRows.push(splitTableRow(lines[i]));
        i++;
      }

      const alignClass = (idx: number) => {
        const a = alignments[idx] ?? "left";
        return a === "center" ? "text-center" : a === "right" ? "text-right" : "text-left";
      };

      blocks.push(
        <div
          key={`tbl-${startIdx}`}
          className="my-1.5 overflow-x-auto rounded-lg border border-slate-200"
        >
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50">
              <tr>
                {headers.map((h, colIdx) => (
                  <th
                    key={colIdx}
                    className={`px-3 py-2 font-semibold text-slate-800 ${alignClass(colIdx)}`}
                  >
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {bodyRows.map((row, rowIdx) => (
                <tr key={rowIdx} className="hover:bg-slate-50/70">
                  {headers.map((_, colIdx) => (
                    <td
                      key={colIdx}
                      className={`px-3 py-2 text-slate-700 ${alignClass(colIdx)}`}
                    >
                      {renderInlineMarkdown(row[colIdx] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Nested Lists (supports ordered + nested unordered sub-items cleanly)
    const firstListMatch = rawLine.match(LIST_ITEM_RE);
    if (firstListMatch) {
      const startIdx = i;
      const rootNodes: ListNode[] = [];
      const stack: ListNode[] = [];

      while (i < lines.length) {
        const curRaw = lines[i];
        const curTrim = curRaw.trim();
        if (!curTrim) {
          // Peek past a single blank line to see if list continues cleanly (common in Gemini responses)
          if (i + 1 < lines.length && LIST_ITEM_RE.test(lines[i + 1])) {
            const nextMatch = lines[i + 1].match(LIST_ITEM_RE)!;
            const nextOrdered = /^\d+[.)]$/.test(nextMatch[2]);
            const topOrdered = rootNodes[0]?.ordered;
            if (nextOrdered === topOrdered || nextMatch[1].length > 0) {
              i++;
              continue;
            }
          }
          break;
        }

        const m = curRaw.match(LIST_ITEM_RE);
        if (!m) break;

        const indent = m[1].replace(/\t/g, "  ").length;
        const ordered = /^\d+[.)]$/.test(m[2]);
        const node: ListNode = { ordered, text: m[3], children: [], indent };

        while (stack.length > 0 && indent <= stack[stack.length - 1].indent) {
          if (indent === stack[stack.length - 1].indent && ordered === stack[stack.length - 1].ordered) {
            stack.pop();
            break;
          }
          stack.pop();
        }

        if (stack.length === 0) {
          if (rootNodes.length > 0 && rootNodes[0].ordered !== node.ordered && indent === 0) {
            break;
          }
          rootNodes.push(node);
          stack.push(node);
        } else {
          stack[stack.length - 1].children.push(node);
          stack.push(node);
        }
        i++;
      }

      blocks.push(renderListTree(rootNodes, `list-${startIdx}`));
      continue;
    }

    // Paragraph (collect consecutive non-special text lines)
    const paraLines: string[] = [trimmed];
    const startIdx = i;
    i++;
    while (i < lines.length) {
      const nextRaw = lines[i];
      const nextTrim = nextRaw.trim();
      if (
        !nextTrim ||
        nextTrim.startsWith("```") ||
        nextTrim.startsWith(">") ||
        HR_RE.test(nextTrim) ||
        HEADING_RE.test(nextTrim) ||
        LIST_ITEM_RE.test(nextRaw) ||
        (nextTrim.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
      ) {
        break;
      }
      paraLines.push(nextTrim);
      i++;
    }
    blocks.push(
      <p key={`p-${startIdx}`} className="text-xs leading-relaxed text-slate-700">
        {renderInlineMarkdown(paraLines.join(" "))}
      </p>
    );
  }

  return <div className="space-y-2">{blocks}</div>;
}
