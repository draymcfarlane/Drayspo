import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { useConfig } from "@/config/ConfigProvider";
import type { SiteConfig } from "@/config/schema";
import { LiquidBlock } from "./Liquid";
import { TypedHeading } from "./TypedHeading";

// A single tool entry from the config.
export type Tool = SiteConfig["content"]["tools"][number];

// Host shown in a tool card's chip.
export function toolHost(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

// Tool icon that falls back to a lettered tile when the image is missing or broken.
function ToolIcon({ tool }: { tool: Tool }) {
  const [failed, setFailed] = useState(false);
  if (!tool.icon || failed) {
    return <span className="tool-tile" data-testid="tool-tile" aria-hidden="true">{tool.name.trim().charAt(0).toUpperCase()}</span>;
  }
  return <img className="tool-icon" src={tool.icon} alt="" width={56} height={56} loading="lazy" decoding="async" onError={() => setFailed(true)} />;
}

// A named tool group from the config.
export type ToolGroup = SiteConfig["content"]["toolGroups"][number];

// Linked note card for one tool.
function ToolCard({ tool, index }: { tool: Tool; index: number }) {
  return (
    <LiquidBlock as="li" index={index % 3} className="h-full">
      <a className="gh-card tool-card" href={tool.url} target="_blank" rel="noopener noreferrer">
        <span className="tool-top">
          <ToolIcon tool={tool} />
          <span className="tool-chip">
            <span className="tool-chip-host">{toolHost(tool.url)}</span>
            <ArrowUpRight size={12} aria-hidden="true" />
          </span>
        </span>
        <span className="tool-name">{tool.name}</span>
        {tool.note && <span className="tool-note line-clamp-3">{tool.note}</span>}
        <span className="sr-only"> (opens in a new tab)</span>
      </a>
    </LiquidBlock>
  );
}

// One grid of tool cards.
function ToolList({ tools }: { tools: readonly Tool[] }) {
  return (
    <ul className="tool-grid">
      {tools.map((tool, i) => <ToolCard key={tool.name + i} tool={tool} index={i} />)}
    </ul>
  );
}

// Splits tools into the configured groups in order, with the rest under "Other"; null when no group is in use.
export function groupTools(tools: readonly Tool[], groups: readonly ToolGroup[]) {
  const known = new Set(groups.map((g) => g.id));
  const grouped = (tool: Tool) => tool.group !== undefined && known.has(tool.group);
  if (!tools.some(grouped)) return null;
  const blocks = groups
    .map((g) => ({ id: g.id, label: g.label, tools: tools.filter((t) => t.group === g.id) }))
    .filter((b) => b.tools.length > 0);
  const rest = tools.filter((t) => !grouped(t));
  if (rest.length > 0) blocks.push({ id: "__other", label: "Other", tools: rest });
  return blocks;
}

// Tool note cards, grouped when groups are in use; renders nothing when the list is empty.
export function ToolsGrid({ tools, groups = [] }: { tools: readonly Tool[]; groups?: readonly ToolGroup[] }) {
  if (tools.length === 0) return <></>;
  const blocks = groupTools(tools, groups);
  return (
    <section id="tools" aria-labelledby="tools-h" className="section">
      <TypedHeading id="tools-h" text="Tools I use" />
      {blocks ? (
        <div className="tool-groups">
          {blocks.map((block) => (
            <div key={block.id}>
              <h3 className="tool-group-heading">{block.label}</h3>
              <ToolList tools={block.tools} />
            </div>
          ))}
        </div>
      ) : (
        <ToolList tools={tools} />
      )}
    </section>
  );
}

// Tools section fed from the site config.
export function Tools() {
  const { config } = useConfig();
  return <ToolsGrid tools={config.content.tools} groups={config.content.toolGroups} />;
}
