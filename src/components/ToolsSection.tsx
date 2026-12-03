import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { useConfig } from "@/config/ConfigProvider";
import type { SiteConfig } from "@/config/schema";
import { LiquidBlock } from "./Liquid";
import { TypedHeading } from "./TypedHeading";

// A single tool entry from the config.
export type Tool = SiteConfig["content"]["tools"][number];

// Host shown under a tool's name when it has no note.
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
  return <img className="tool-icon" src={tool.icon} alt="" width={48} height={48} loading="lazy" decoding="async" onError={() => setFailed(true)} />;
}

// Grid of linked tool cards; renders nothing when the list is empty.
export function ToolsGrid({ tools }: { tools: readonly Tool[] }) {
  if (tools.length === 0) return <></>;
  return (
    <section id="tools" aria-labelledby="tools-h" className="section">
      <TypedHeading id="tools-h" text="Tools I use" />
      <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        {tools.map((tool, i) => (
          <LiquidBlock as="li" key={tool.name + i} index={i % 4} className="h-full">
            <a className="gh-card tool-card" href={tool.url} target="_blank" rel="noopener noreferrer">
              <ToolIcon tool={tool} />
              <span className="tool-text">
                <span className="tool-name">{tool.name}</span>
                <span className="tool-note">{tool.note || toolHost(tool.url)}</span>
              </span>
              <ArrowUpRight className="tool-arrow" size={16} aria-hidden="true" />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          </LiquidBlock>
        ))}
      </ul>
    </section>
  );
}

// Tools section fed from the site config.
export function Tools() {
  const { config } = useConfig();
  return <ToolsGrid tools={config.content.tools} />;
}
