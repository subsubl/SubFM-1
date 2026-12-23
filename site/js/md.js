// SPDX-License-Identifier: MIT
// SubFM-1 minimal markdown renderer — hand-written for this project (no third-party
// code copied; released under the site's MIT licence, see root LICENSING.md).
//
// Scope: the subset of Markdown used by apps/<id>/README.md files in this repo —
// ATX headings, paragraphs, unordered/ordered lists (one nesting level), pipe
// tables, fenced and indented code blocks, blockquotes, horizontal rules, and
// inline code/bold/italic/links/images. It is deliberately NOT a CommonMark
// implementation; anything outside the subset is passed through as escaped text.
//
// SANITISATION MODEL (the important part):
//   1. Every input character is HTML-escaped FIRST (& < > "), so no raw HTML or
//      event-handler attribute can ever survive from the source document.
//   2. Fenced code blocks are extracted before escaping-adjacent steps and
//      restored as escaped <pre><code> content.
//   3. Links/images keep only http(s), mailto, and fragment/relative URLs
//      resolved against an optional baseUrl; anything else (javascript:, data:,
//      vbscript:, protocol-relative hosts we cannot verify) is rendered as
//      plain text, never as an href/src.
//   4. Output is inserted with innerHTML by callers ONLY from this function's
//      return value; all other page data goes through textContent.
//
// Pure ES module — no DOM — so it is unit-testable under `node --test`
// (tests/md.test.mjs).

const ESCAPE_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const esc = (s) => s.replace(/[&<>"]/g, (c) => ESCAPE_MAP[c]);

// Allow-listed URL schemes after resolution.
const SAFE_SCHEMES = /^https?:$/i;
const MAILTO = /^mailto:[^\s@]+@[^\s@]+\.[^\s@]+$/i;

/** Resolve a possibly-relative URL against baseUrl; return null when unsafe. */
function safeUrl(raw, baseUrl) {
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  if (!trimmed || /^\s/.test(trimmed)) return null;
  let url;
  try {
    url = new URL(trimmed, baseUrl || undefined);
  } catch {
    return null; // unparseable (including bare "javascript:..." with odd chars)
  }
  if (MAILTO.test(url.href)) return url.href;
  if (!SAFE_SCHEMES.test(url.protocol)) return null;
  return url.href;
}

/**
 * Rewrite a raw.githubusercontent.com URL to the human-browsable github.com
 * blob/tree URL for the same content, so rendered docs link somewhere useful.
 * Returns the input unchanged when it is not a raw URL.
 */
function toGithubBrowse(url, baseUrl) {
  if (!url) return url;
  try {
    const u = new URL(url, baseUrl || undefined);
    if (u.host !== "raw.githubusercontent.com") return url;
    const m = /^([^/]+)\/([^/]+)\/([^/]+)\/(.+)$/.exec(u.pathname.slice(1));
    if (!m) return url;
    const [, owner, repo, ref, rest] = m;
    const kind = rest.includes(".") ? "blob" : "tree";
    return `https://github.com/${owner}/${repo}/${kind}/${ref}/${rest}`;
  } catch {
    return url;
  }
}

function inline(text, baseUrl) {
  // text is ALREADY escaped; we only add tags around escaped runs.
  let out = text;
  // images first (their alt text stays escaped), then links, then code/bold/italic.
  out = out.replace(/!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)/g, (whole, alt, src) => {
    const url = safeUrl(src, baseUrl);
    if (!url) return whole; // unsafe: leave the literal text (already escaped)
    const resolved = toGithubBrowse(url, baseUrl);
    return `<img src="${esc(resolved)}" alt="${alt}" loading="lazy">`;
  });
  out = out.replace(/\[([^\]]+)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)/g, (whole, label, href) => {
    const url = safeUrl(href, baseUrl);
    if (!url) return whole;
    const resolved = toGithubBrowse(url, baseUrl);
    return `<a href="${esc(resolved)}" rel="noopener noreferrer"${/^https?:/i.test(resolved) ? ' target="_blank"' : ""}>${label}</a>`;
  });
  out = out.replace(/`([^`]+)`/g, (whole, code) => `<code>${code}</code>`);
  out = out.replace(/\*\*([^*]+)\*\*/g, (whole, strong) => `<strong>${strong}</strong>`);
  out = out.replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, (whole, pre, em) => `${pre}<em>${em}</em>`);
  return out;
}

/** Split source into fence-free blocks; fences become token placeholders. */
function extractFences(lines) {
  const fences = [];
  const out = [];
  let inFence = false;
  let fenceChar = "";
  let buf = [];
  for (const line of lines) {
    const m = /^(\s*)(`{3,}|~{3,})(.*)$/.exec(line);
    if (!inFence && m && !/[`~]/.test(m[3])) {
      inFence = true;
      fenceChar = m[2][0];
      buf = [];
      continue;
    }
    if (inFence) {
      const closed = new RegExp(`^\\s*${fenceChar === "`" ? "`" : "~"}{${m ? m[2].length : 3},}\\s*$`).test(line);
      if (closed) {
        fences.push(buf.join("\n"));
        out.push(`\u0000FENCE${fences.length - 1}\u0000`);
        inFence = false;
      } else {
        buf.push(line);
      }
      continue;
    }
    out.push(line);
  }
  if (inFence && buf.length) fences.push(buf.join("\n")); // unterminated fence: render as code
  return { lines: out, fences };
}

function renderListBlock(blockLines, baseUrl, ordered) {
  const items = [];
  let current = null;
  const sub = [];
  const flushItem = () => {
    if (current === null) return;
    let html = inline(esc(current.trim()), baseUrl);
    if (sub.length) {
      html += `<ul>${sub.map((s) => `<li>${inline(esc(s.trim()), baseUrl)}</li>`).join("")}</ul>`;
      sub.length = 0;
    }
    items.push(`<li>${html}</li>`);
    current = null;
  };
  for (const raw of blockLines) {
    const ul = /^\s*[-*+]\s+(.*)$/.exec(raw);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(raw);
    const nested = /^\s{2,}[-*+]\s+(.*)$/.exec(raw);
    if (nested) { sub.push(nested[1]); continue; }
    if (ul || ol) { flushItem(); current = (ul || ol)[1]; continue; }
    if (current !== null && raw.trim() === "") { flushItem(); continue; }
    if (current !== null) { current += " " + raw.trim(); continue; }
    items.push(`<p>${inline(esc(raw.trim()), baseUrl)}</p>`); // loose text inside a list block
  }
  flushItem();
  const tag = ordered ? "ol" : "ul";
  return `<${tag}>${items.join("")}</${tag}>`;
}

function renderTable(blockLines, baseUrl) {
  const rows = blockLines
    .map((l) => l.trim())
    .filter((l) => l.startsWith("|") || l.includes("|"))
    .map((l) => l.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
  if (rows.length < 2) return null;
  const sep = rows[1];
  if (!sep.every((c) => /^:?-{1,}:?$/.test(c))) return null; // not a table separator
  const head = rows[0];
  const body = rows.slice(2);
  const cell = (c) => inline(esc(c), baseUrl);
  return (
    `<table><thead><tr>${head.map((c) => `<th>${cell(c)}</th>`).join("")}</tr></thead>` +
    `<tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${cell(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`
  );
}

/**
 * Render markdown `source` to sanitised HTML.
 * @param {string} source markdown text
 * @param {{baseUrl?: string}} [opts] baseUrl resolves relative links/images
 * @returns {string} HTML string safe for innerHTML insertion
 */
export function renderMarkdown(source, opts = {}) {
  if (typeof source !== "string") return "";
  const baseUrl = typeof opts.baseUrl === "string" ? opts.baseUrl : undefined;
  const text = source.replace(/\r\n?/g, "\n").replace(/\t/g, "    ");
  const { lines, fences } = extractFences(text.split("\n"));

  const blocks = [];
  let i = 0;
  let paragraph = [];
  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push(`<p>${inline(esc(paragraph.join(" ")), baseUrl)}</p>`);
      paragraph = [];
    }
  };
  while (i < lines.length) {
    const line = lines[i];
    const fenceTok = /^\u0000FENCE(\d+)\u0000$/.exec(line);
    if (fenceTok) {
      flushParagraph();
      const code = esc(fences[Number(fenceTok[1])] ?? "");
      blocks.push(`<pre><code>${code}</code></pre>`);
      i += 1;
      continue;
    }
    if (/^\s*$/.test(line)) { flushParagraph(); i += 1; continue; }
    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      flushParagraph();
      const level = Math.min(6, heading[1].length + 1); // h1 in docs -> h2 on page (hero owns h1)
      blocks.push(`<h${level}>${inline(esc(heading[2].trim()), baseUrl)}</h${level}>`);
      i += 1;
      continue;
    }
    if (/^\s*(---+|\*\*\*+|___+)\s*$/.test(line)) { flushParagraph(); blocks.push("<hr>"); i += 1; continue; }
    if (/^\s{4,}\S/.test(line)) {
      // indented code block: collect consecutive indented/blank lines
      flushParagraph();
      const codeLines = [];
      while (i < lines.length && (/^\s{4,}/.test(lines[i]) || /^\s*$/.test(lines[i]))) {
        codeLines.push(lines[i].replace(/^ {4}/, ""));
        i += 1;
      }
      blocks.push(`<pre><code>${esc(codeLines.join("\n").replace(/\n+$/, ""))}</code></pre>`);
      continue;
    }
    if (/^\s*>/.test(line)) {
      flushParagraph();
      const quote = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) { quote.push(lines[i].replace(/^\s*>\s?/, "")); i += 1; }
      blocks.push(`<blockquote><p>${inline(esc(quote.join(" ")), baseUrl)}</p></blockquote>`);
      continue;
    }
    if (/^\s*([-*+]|\d+[.)])\s+/.test(line)) {
      flushParagraph();
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const blockLines = [line];
      i += 1;
      // Consume continuation lines: indented text or further list items; stop at
      // blank lines and at anything that starts a new block type.
      while (i < lines.length) {
        const next = lines[i];
        if (/^\s*$/.test(next)) break;
        if (/^(#{1,6}\s|\s*>|\s*([-*+]|\d+[.)])\s+|\u0000FENCE)/.test(next)) { blockLines.push(next); i += 1; continue; }
        if (/^\s{2,}\S/.test(next)) { blockLines.push(next); i += 1; continue; }
        break;
      }
      blocks.push(renderListBlock(blockLines, baseUrl, ordered));
      continue;
    }
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1])) {
      flushParagraph();
      const blockLines = [];
      while (i < lines.length && lines[i].includes("|") && !/^\s*$/.test(lines[i])) { blockLines.push(lines[i]); i += 1; }
      const table = renderTable(blockLines, baseUrl);
      blocks.push(table ?? `<p>${inline(esc(blockLines.join(" ")), baseUrl)}</p>`);
      continue;
    }
    paragraph.push(line.trim());
    i += 1;
  }
  flushParagraph();

  let html = blocks.join("\n");
  // restore fenced code (already escaped)
  html = html.replace(/\u0000FENCE(\d+)\u0000/g, (whole, n) => {
    // placeholders were turned into <pre> above; this catches any stragglers
    return `<pre><code>${esc(fences[Number(n)] ?? "")}</code></pre>`;
  });
  return html;
}

export { safeUrl, toGithubBrowse };