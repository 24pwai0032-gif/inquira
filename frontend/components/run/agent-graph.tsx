"use client";

// The live agent graph (the pitch screen's hero). Fixed positions from lib/agents.ts, custom
// nodes and edges, no dragging, panning or zooming: it must not move on the projector.

import {
  BaseEdge,
  EdgeLabelRenderer,
  type Edge,
  type EdgeProps,
  getSmoothStepPath,
  Handle,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
  type ReactFlowInstance,
} from "@xyflow/react";
import { Check, Clock3, TriangleExclamationPoint } from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";

import { AGENTS, type AgentInfo, GAP_X, GRAPH_BOUNDS, LINKS, LOOP_OFFSET, NODE_HEIGHT, type NodeId } from "@/lib/agents";
import type { LoopFlash, NodeState } from "@/lib/run-state";
import { cn } from "@/lib/utils";

const LOOP_FLASH_MS = 5000;

type AgentNodeData = { info: AgentInfo; state: NodeState; now: number; compact: boolean };
type AgentFlowNode = Node<AgentNodeData, "agent"> | Node<Record<string, never>, "spacer">;
type FlowEdgeData = {
  state: "idle" | "active" | "done";
  loop?: "research_more" | "revise";
  flashing: boolean;
  fired: number;
  label?: string;
};
type AgentFlowEdge = Edge<FlowEdgeData, "flow">;

function shorten(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

function subtitle(info: AgentInfo, s: NodeState, now: number): string {
  if (s.status === "waiting" && now && s.waitUntil && s.waitUntil > now) {
    return `Rate limit, ${Math.ceil((s.waitUntil - now) / 1000)}s`;
  }
  if (s.status === "working" || s.status === "waiting") {
    return s.active.length ? `Working on ${s.active.join(" · ")}` : "Working";
  }
  if (s.status === "error") return "Stopped with an error";
  if (s.status === "done") return s.lastMessage ? shorten(s.lastMessage, 34) : "Done";
  return info.role;
}

const AgentNode = memo(function AgentNode({ data }: NodeProps<Node<AgentNodeData, "agent">>) {
  const { info, state, now, compact } = data;
  const Icon = info.icon;
  const waiting = state.status === "waiting" && now > 0 && (state.waitUntil ?? 0) > now;
  const working = state.status === "working" || (state.status === "waiting" && !waiting);
  const stacked = info.id === "web_researcher" && (state.active.length > 1 || state.runs > 1);
  const count = working ? state.active.length : state.runs;

  return (
    <div
      className={cn(
        "relative flex items-center gap-2.5 rounded-xl border bg-raised pr-4 pl-2.5 transition-[border-color,opacity,box-shadow] duration-300",
        state.status === "idle" && "border-hairline opacity-55",
        working && "border-lamp animate-pulse-ring",
        waiting && "border-warn",
        state.status === "done" && "border-hairline",
        state.status === "error" && "border-bad",
        info.decision && "border-dashed",
      )}
      style={{
        width: info.width,
        height: NODE_HEIGHT,
        // a stacked look for the parallel researchers: two cards peeking out behind
        boxShadow: stacked
          ? "4px 4px 0 -1px var(--panel), 4px 4px 0 0 var(--hairline), 8px 8px 0 -1px var(--panel), 8px 8px 0 0 var(--hairline)"
          : undefined,
      }}
      role="group"
      aria-label={`${info.name}: ${state.status}`}
    >
      <Handle type="target" position={Position.Top} id="top" />
      <Handle type="source" position={Position.Bottom} id="bottom" />
      <Handle type="target" position={Position.Left} id="left" />
      <Handle type="source" position={Position.Right} id="right" />
      <Handle type="source" position={Position.Left} id="loop-left-out" />
      <Handle type="target" position={Position.Left} id="loop-left-in" />
      <Handle type="source" position={Position.Right} id="loop-right-out" />
      <Handle type="target" position={Position.Right} id="loop-right-in" />

      <span
        className="grid size-9 shrink-0 place-items-center rounded-lg"
        style={{ backgroundColor: `${info.color}22`, color: info.color }}
      >
        <Icon className="size-4" strokeWidth={2} />
      </span>
      <span className="min-w-0 flex-1 leading-tight">
        <span className={cn("block truncate font-medium text-foreground", compact ? "text-[13px]" : "text-[14px]")}>
          {info.name}
        </span>
        <span className={cn("block truncate text-[12px]", working ? "text-lamp" : waiting ? "text-warn" : "text-subtle")}>
          {subtitle(info, state, now)}
        </span>
      </span>
      {/* status in the corner, so the name keeps the whole width */}
      <span className="absolute top-1.5 right-1.5">
        {state.status === "done" && <Check className="size-3.5" style={{ color: info.color }} aria-hidden />}
        {waiting && <Clock3 className="size-3.5 text-warn" aria-hidden />}
        {state.status === "error" && <TriangleExclamationPoint className="size-3.5 text-bad" aria-hidden />}
      </span>
      {stacked && count > 1 && (
        <span className="absolute -top-2 -left-2 rounded-full border border-hairline bg-panel px-1.5 font-mono text-[10px] leading-4 text-foreground">
          ×{count}
        </span>
      )}
    </div>
  );
});

function FlowEdge({ id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data }: EdgeProps<AgentFlowEdge>) {
  const loop = data?.loop;
  const sideways = sourcePosition === Position.Right && targetPosition === Position.Left;
  const [path] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: 10,
    offset: loop ? LOOP_OFFSET : 16,
    // the Supervisor to Fact-Checker edge climbs through the middle of the gap between columns
    centerX: sideways ? GAP_X : undefined,
  });
  // loop labels sit on the loop's vertical line, halfway up
  const labelX = loop === "revise" ? Math.max(sourceX, targetX) + LOOP_OFFSET : Math.min(sourceX, targetX) - LOOP_OFFSET;
  const labelY = (sourceY + targetY) / 2;
  const state = data?.state ?? "idle";
  const flashing = Boolean(data?.flashing);
  const stroke = flashing || state === "active" ? "var(--lamp)" : state === "done" ? "rgb(148 163 184 / 0.45)" : "rgb(148 163 184 / 0.18)";

  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        className={cn(flashing ? "animate-flow-back" : state === "active" && "animate-flow")}
        style={{
          stroke,
          strokeWidth: flashing ? 2 : 1.4,
          strokeDasharray: loop || state === "active" ? "5 4" : undefined,
          opacity: loop && !flashing && !data?.fired ? 0.55 : 1,
          transition: "stroke 300ms, opacity 300ms",
        }}
      />
      {loop && (flashing || (data?.fired ?? 0) > 0) && (
        <EdgeLabelRenderer>
          <span
            className={cn(
              "nodrag nopan pointer-events-none absolute rounded-full border px-2 py-0.5 text-[10px] font-medium",
              flashing ? "border-lamp bg-lamp text-primary-foreground" : "border-hairline bg-panel text-muted-foreground",
            )}
            style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
          >
            {data?.label} {data?.fired ? `· ${data.fired}` : ""}
          </span>
        </EdgeLabelRenderer>
      )}
    </>
  );
}

const nodeTypes = { agent: AgentNode, spacer: () => <div className="size-px" /> };
const edgeTypes = { flow: FlowEdge };

function edgeState(source: NodeState, target: NodeState): FlowEdgeData["state"] {
  const targetBusy = target.status === "working" || target.status === "waiting";
  if (targetBusy && source.status !== "idle") return "active";
  if (source.status === "done" && target.status !== "idle") return "done";
  return "idle";
}

export interface AgentGraphProps {
  nodes: Record<NodeId, NodeState>;
  loops: LoopFlash[];
  compact?: boolean;
  className?: string;
}

/** Re-renders every second while a rate-limit countdown is visible. */
function useNow(active: boolean): number {
  // 0 until mounted: the server render must not read the clock (cacheComponents prerendering)
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!active) return;
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const t = setInterval(tick, 1000);
    return () => {
      clearTimeout(first);
      clearInterval(t);
    };
  }, [active]);
  return now;
}

/** A loop edge flashes for a few seconds after its loop event arrives. */
function useLoopFlash(loops: LoopFlash[]): Set<string> {
  const [flashing, setFlashing] = useState<Set<string>>(new Set());
  const last = loops.at(-1);
  useEffect(() => {
    if (!last) return;
    const kind = last.kind;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- a timed flash started by a new event
    setFlashing((s) => new Set(s).add(kind));
    const t = setTimeout(() => {
      setFlashing((s) => {
        const next = new Set(s);
        next.delete(kind);
        return next;
      });
    }, LOOP_FLASH_MS);
    return () => clearTimeout(t);
  }, [last]);
  return flashing;
}

export function AgentGraph({ nodes, loops, compact = false, className }: AgentGraphProps) {
  const waiting = Object.values(nodes).some((n) => n.status === "waiting");
  const now = useNow(waiting);
  const flashing = useLoopFlash(loops);
  const wrapper = useRef<HTMLDivElement>(null);
  const instance = useRef<ReactFlowInstance<AgentFlowNode, AgentFlowEdge> | null>(null);

  // Keep the whole graph in view when the panel changes size.
  useEffect(() => {
    const el = wrapper.current;
    if (!el) return;
    const observer = new ResizeObserver(() => instance.current?.fitView({ padding: 0.03 }));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const flowNodes = useMemo<AgentFlowNode[]>(
    () => [
      ...AGENTS.map(
        (info): AgentFlowNode => ({
          id: info.id,
          type: "agent",
          position: { x: info.x, y: info.y },
          data: { info, state: nodes[info.id], now, compact },
          draggable: false,
          selectable: false,
          connectable: false,
          width: info.width,
          height: NODE_HEIGHT,
        }),
      ),
      ...(["left", "right"] as const).map(
        (side): AgentFlowNode => ({
          id: `spacer-${side}`,
          type: "spacer",
          position: { x: GRAPH_BOUNDS[side], y: 200 },
          data: {},
          draggable: false,
          selectable: false,
          connectable: false,
          focusable: false,
          width: 1,
          height: 1,
        }),
      ),
    ],
    [nodes, now, compact],
  );

  const flowEdges = useMemo<AgentFlowEdge[]>(
    () =>
      LINKS.map((link) => ({
        id: link.id,
        type: "flow",
        source: link.source,
        target: link.target,
        sourceHandle: link.sourceHandle ?? "bottom",
        targetHandle: link.targetHandle ?? "top",
        selectable: false,
        data: {
          state: link.loop ? "idle" : edgeState(nodes[link.source], nodes[link.target]),
          loop: link.loop,
          flashing: Boolean(link.loop && flashing.has(link.loop)),
          fired: link.loop ? loops.filter((l) => l.kind === link.loop).length : 0,
          label: link.label,
        },
      })),
    [nodes, loops, flashing],
  );

  return (
    <div ref={wrapper} className={cn("agent-flow size-full", className)}>
      <ReactFlow<AgentFlowNode, AgentFlowEdge>
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onInit={(rf) => {
          instance.current = rf;
          rf.fitView({ padding: 0.03 });
        }}
        fitView
        fitViewOptions={{ padding: 0.03 }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        panOnDrag={false}
        zoomOnScroll={false}
        zoomOnPinch={false}
        zoomOnDoubleClick={false}
        preventScrolling={false}
        minZoom={0.3}
        maxZoom={1.25}
        proOptions={{ hideAttribution: true }}
      />
    </div>
  );
}
