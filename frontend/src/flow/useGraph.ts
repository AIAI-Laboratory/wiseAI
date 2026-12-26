// Editor state for one workflow: controlled React Flow nodes/edges, input order, clipboard, undo/redo.
import { useCallback, useReducer, useRef, useState } from "react";
import {
  applyEdgeChanges,
  applyNodeChanges,
  type Connection,
  type Edge,
  type EdgeChange,
  type NodeChange,
  type XYPosition,
} from "@xyflow/react";
import type { GenerateNodeData, Graph, GraphEdge, GraphNode, NodeType } from "../lib/api";
import { toast } from "../components/ui";
import {
  boundsOf,
  connectionProblem,
  copySelection,
  defaultData,
  freeSpot,
  fromFlow,
  makeNode,
  newId,
  nodeSize,
  pasteNodes,
  pruneEdges,
  syncInputs,
  toFlowEdges,
  toFlowNodes,
  type FlowNode,
  type NodeClipboard,
} from "./graph";

const HISTORY = 50;
const COALESCE_MS = 1200;

export interface AddOptions {
  data?: FlowNode["data"];
  /** Connect an existing node's output into the new node. */
  from?: string;
  /** Connect the new node's output into an existing node. */
  to?: string;
}

const deselect = <T extends { selected?: boolean }>(items: T[]) => items.map((i) => (i.selected ? { ...i, selected: false } : i));

export function useGraph(initial: Graph) {
  const [nodes, setNodesState] = useState<FlowNode[]>(() => syncInputs(toFlowNodes(initial.nodes), toFlowEdges(initial.edges)));
  const [edges, setEdgesState] = useState<Edge[]>(() => toFlowEdges(initial.edges));
  const nodesRef = useRef(nodes);
  const edgesRef = useRef(edges);
  const past = useRef<Graph[]>([]);
  const future = useRef<Graph[]>([]);
  const lastKey = useRef<{ key: string; t: number } | null>(null);
  const [, bump] = useReducer((x: number) => x + 1, 0);

  /** The refs are the source of truth, so several changes in one tick compose correctly. */
  const setBoth = useCallback((n: FlowNode[], e: Edge[]) => {
    const pruned = pruneEdges(n, e);
    const synced = syncInputs(n, pruned);
    nodesRef.current = synced;
    edgesRef.current = pruned;
    setNodesState(synced);
    setEdgesState(pruned);
  }, []);

  /** Records the state before a change. Changes with the same key close together form one undo step. */
  const commit = useCallback((key?: string) => {
    const now = Date.now();
    if (key && lastKey.current?.key === key && now - lastKey.current.t < COALESCE_MS) {
      lastKey.current.t = now;
      return;
    }
    lastKey.current = key ? { key, t: now } : null;
    past.current.push(fromFlow(nodesRef.current, edgesRef.current));
    if (past.current.length > HISTORY) past.current.shift();
    future.current = [];
    bump();
  }, []);

  const restore = useCallback(
    (g: Graph) => {
      lastKey.current = null;
      setBoth(toFlowNodes(g.nodes), toFlowEdges(g.edges));
      bump();
    },
    [setBoth],
  );

  const undo = useCallback(() => {
    const g = past.current.pop();
    if (!g) return;
    future.current.push(fromFlow(nodesRef.current, edgesRef.current));
    restore(g);
  }, [restore]);

  const redo = useCallback(() => {
    const g = future.current.pop();
    if (!g) return;
    past.current.push(fromFlow(nodesRef.current, edgesRef.current));
    restore(g);
  }, [restore]);

  const onNodesChange = useCallback(
    (changes: NodeChange<FlowNode>[]) => {
      if (changes.some((c) => c.type === "remove")) commit("delete");
      // A note being resized: one undo step for the whole drag.
      const resized = changes.find((c) => c.type === "dimensions" && c.resizing);
      if (resized && "id" in resized) commit(`resize:${resized.id}`);
      setBoth(applyNodeChanges(changes, nodesRef.current), edgesRef.current);
    },
    [commit, setBoth],
  );

  const onEdgesChange = useCallback(
    (changes: EdgeChange[]) => {
      if (changes.some((c) => c.type === "remove")) commit("delete");
      setBoth(nodesRef.current, applyEdgeChanges(changes, edgesRef.current));
    },
    [commit, setBoth],
  );

  const onNodeDragStart = useCallback(() => commit(), [commit]);

  /** Adds source → target after checking it; shows why when it isn't allowed. Returns whether it was added. */
  const connect = useCallback(
    (c: Pick<Connection, "source" | "target"> & Partial<Pick<Connection, "sourceHandle" | "targetHandle">>): boolean => {
      const problem = connectionProblem(c.source, c.target, nodesRef.current, edgesRef.current);
      if (problem) {
        toast(problem, { tone: "error" });
        return false;
      }
      commit();
      setBoth(nodesRef.current, [
        ...edgesRef.current,
        {
          id: newId("e"),
          source: c.source,
          target: c.target,
          ...(c.sourceHandle ? { sourceHandle: c.sourceHandle } : {}),
          ...(c.targetHandle ? { targetHandle: c.targetHandle } : {}),
        },
      ]);
      return true;
    },
    [commit, setBoth],
  );

  /** Moves an existing connection to new ends (the old connection doesn't count as "already connected"). */
  const reconnect = useCallback(
    (old: Edge, c: Pick<Connection, "source" | "target"> & Partial<Pick<Connection, "sourceHandle" | "targetHandle">>): boolean => {
      if (old.source === c.source && old.target === c.target && old.sourceHandle === c.sourceHandle && old.targetHandle === c.targetHandle)
        return true;
      const others = edgesRef.current.filter((e) => e.id !== old.id);
      const problem = connectionProblem(c.source, c.target, nodesRef.current, others);
      if (problem) {
        toast(problem, { tone: "error" });
        return false;
      }
      commit();
      setBoth(nodesRef.current, [
        ...others,
        {
          id: newId("e"),
          source: c.source,
          target: c.target,
          ...(c.sourceHandle ? { sourceHandle: c.sourceHandle } : {}),
          ...(c.targetHandle ? { targetHandle: c.targetHandle } : {}),
        },
      ]);
      return true;
    },
    [commit, setBoth],
  );

  const removeEdge = useCallback(
    (id: string) => {
      if (!edgesRef.current.some((e) => e.id === id)) return;
      commit();
      setBoth(
        nodesRef.current,
        edgesRef.current.filter((e) => e.id !== id),
      );
    },
    [commit, setBoth],
  );

  /** Adds a node (selected), optionally wired to an existing node. Returns its id. */
  const addNode = useCallback(
    (type: NodeType, position: XYPosition, opts: AddOptions = {}): string => {
      commit();
      const node = { ...makeNode(type, position, opts.data), selected: true } as FlowNode;
      const all = [...deselect(nodesRef.current), node];
      const extra: Edge[] = [];
      for (const [source, target] of [
        [opts.from, node.id],
        [node.id, opts.to],
      ] as const) {
        if (!source || !target) continue;
        const problem = connectionProblem(source, target, all, [...edgesRef.current, ...extra]);
        if (problem) toast(problem, { tone: "error" });
        else extra.push({ id: newId("e"), source, target });
      }
      setBoth(all, [...edgesRef.current, ...extra]);
      return node.id;
    },
    [commit, setBoth],
  );

  const updateData = useCallback(
    (id: string, patch: Record<string, unknown>, key?: string) => {
      commit(key ?? `data:${id}:${Object.keys(patch).sort().join(",")}`);
      setBoth(
        nodesRef.current.map((n) => (n.id === id ? ({ ...n, data: { ...n.data, ...patch } } as FlowNode) : n)),
        edgesRef.current,
      );
    },
    [commit, setBoth],
  );

  const removeNodes = useCallback(
    (ids: string[]) => {
      if (!ids.length) return;
      commit();
      setBoth(
        nodesRef.current.filter((n) => !ids.includes(n.id)),
        edgesRef.current,
      );
    },
    [commit, setBoth],
  );

  /** Pastes clipboard nodes with their top-left at `at` (or the nearest free spot); the pasted nodes become the selection. */
  const paste = useCallback(
    (clip: { nodes: GraphNode[]; edges: GraphEdge[] }, at: XYPosition): number => {
      const pasted = pasteNodes(clip, at);
      if (!pasted.nodes.length) return 0;
      const spot = freeSpot(at, boundsOf(pasted.nodes), nodesRef.current);
      const moved = pasted.nodes.map((n) => ({ ...n, position: { x: n.position.x + spot.x - at.x, y: n.position.y + spot.y - at.y } }));
      commit();
      setBoth([...deselect(nodesRef.current), ...moved], [...deselect(edgesRef.current), ...pasted.edges]);
      return pasted.nodes.length;
    },
    [commit, setBoth],
  );

  /** The selection as clipboard data (nodes and the connections between them). */
  const copy = useCallback((): NodeClipboard | null => copySelection(nodesRef.current, edgesRef.current), []);

  const cut = useCallback((): NodeClipboard | null => {
    const clip = copySelection(nodesRef.current, edgesRef.current);
    if (clip) removeNodes(clip.nodes.map((n) => n.id));
    return clip;
  }, [removeNodes]);

  /** Copies the selected nodes (and connections into them) to free space next to the originals, and selects the copies. */
  const duplicateSelected = useCallback(() => {
    const selected = nodesRef.current.filter((n) => n.selected);
    if (!selected.length) return;
    commit();
    const box = boundsOf(selected);
    const spot = freeSpot(box, box, nodesRef.current);
    const idMap = new Map(selected.map((n) => [n.id, newId()]));
    const copies = selected.map(
      (n) =>
        ({
          ...n,
          id: idMap.get(n.id)!,
          position: { x: n.position.x + spot.x - box.x, y: n.position.y + spot.y - box.y },
          data: structuredClone(n.data),
          selected: true,
        }) as FlowNode,
    );
    const copiedEdges: Edge[] = edgesRef.current
      .filter((e) => idMap.has(e.target))
      .map((e) => ({
        id: newId("e"),
        source: idMap.get(e.source) ?? e.source,
        target: idMap.get(e.target)!,
        ...(e.sourceHandle ? { sourceHandle: e.sourceHandle } : {}),
        ...(e.targetHandle ? { targetHandle: e.targetHandle } : {}),
      }));
    const remapped = copies.map((n) =>
      n.type === "generate" || n.type === "promptPlan"
        ? ({ ...n, data: { ...n.data, inputs: n.data.inputs.map((i) => idMap.get(i) ?? i) } } as FlowNode)
        : n,
    );
    setBoth([...deselect(nodesRef.current), ...remapped], [...deselect(edgesRef.current), ...copiedEdges]);
  }, [commit, setBoth]);

  /** Keeps an LLM Prompt node's count synced with connected Generate nodes, adding or pruning as needed. */
  const syncPromptPlanCount = useCallback(
    (planNodeId: string, nextCount: number) => {
      const count = Math.max(1, Math.min(6, Math.round(nextCount)));
      const plan = nodesRef.current.find((n) => n.id === planNodeId);
      if (!plan || plan.type !== "promptPlan") return;
      commit(`plan-count:${planNodeId}`);

      const slotOf = (handle: string | null | undefined): number | null => {
        if (!handle) return null;
        const m = /^p(\d+)$/i.exec(handle.trim());
        return m ? Number(m[1]) : null;
      };

      const nextNodes: FlowNode[] = nodesRef.current.map((n) =>
        n.id === planNodeId ? ({ ...n, data: { ...n.data, count } } as FlowNode) : n,
      );
      let nextEdges: Edge[] = [...edgesRef.current];
      const byId = new Map(nextNodes.map((n) => [n.id, n]));

      const slotToTarget = new Map<number, string>();
      const excessEdges: Edge[] = [];
      for (const e of nextEdges) {
        if (e.source !== planNodeId) continue;
        const slot = slotOf(e.sourceHandle);
        if (slot === null) continue;
        if (slot <= count) {
          if (byId.get(e.target)?.type === "generate") slotToTarget.set(slot, e.target);
        } else {
          excessEdges.push(e);
        }
      }

      for (let k = 1; k <= count; k++) {
        if (slotToTarget.has(k)) continue;
        const wanted = {
          x: plan.position.x + 420,
          y: Math.round(plan.position.y + (k - (count + 1) / 2) * 256),
        };
        const pos = freeSpot(wanted, "generate", nextNodes);
        const genData: GenerateNodeData = {
          ...(defaultData("generate") as GenerateNodeData),
          aspect: k === 1 ? "16:9" : "1:1",
          inputs: [],
        };
        const created = makeNode("generate", pos, genData as FlowNode["data"]);
        nextNodes.push(created);
        byId.set(created.id, created);
        nextEdges.push({ id: newId("e"), source: planNodeId, sourceHandle: `p${k}`, target: created.id });
      }

      if (excessEdges.length) {
        const dropIds = new Set(excessEdges.map((e) => e.id));
        const candidateTargets = new Set(excessEdges.map((e) => e.target));
        nextEdges = nextEdges.filter((e) => !dropIds.has(e.id));
        const removedNodes = new Set<string>();
        for (const tid of candidateTargets) {
          const target = byId.get(tid);
          if (!target || target.type !== "generate") continue;
          if (target.data.prompt.trim()) continue;
          const hasOutgoing = nextEdges.some((e) => e.source === tid);
          const hasOtherPlan = nextEdges.some((e) => e.target === tid && byId.get(e.source)?.type === "promptPlan");
          if (!hasOutgoing && !hasOtherPlan) removedNodes.add(tid);
        }
        if (removedNodes.size) {
          setBoth(
            nextNodes.filter((n) => !removedNodes.has(n.id)),
            nextEdges,
          );
          return;
        }
      }

      setBoth(nextNodes, nextEdges);
    },
    [commit, setBoth],
  );

  /** Arranges runnable nodes into 3 clean columns (References -> Prompt/Cutout -> Generators), keeping notes intact. */
  const autoLayout = useCallback(() => {
    const current = nodesRef.current;
    const currentEdges = edgesRef.current;
    if (!current.some((n) => n.type !== "note")) return;
    commit("auto-layout");

    const refRank = (t: NodeType) => (t === "kol" ? 0 : t === "product" ? 1 : 2);
    const slotOf = (nodeId: string): number => {
      const edge = currentEdges.find((e) => e.target === nodeId && /^p\d+$/i.test((e.sourceHandle ?? "").trim()));
      const m = /^p(\d+)$/i.exec((edge?.sourceHandle ?? "").trim());
      return m ? Number(m[1]) : 999;
    };

    const col1 = current
      .filter((n) => n.type === "kol" || n.type === "product" || n.type === "image")
      .sort((a, b) => refRank(a.type) - refRank(b.type) || a.position.y - b.position.y);
    const col2 = current
      .filter((n) => n.type === "promptPlan" || n.type === "removeBackground")
      .sort((a, b) => (a.type === "promptPlan" ? -1 : 1) - (b.type === "promptPlan" ? -1 : 1) || a.position.y - b.position.y);
    const col3 = current
      .filter((n) => n.type === "generate")
      .sort((a, b) => slotOf(a.id) - slotOf(b.id) || a.position.y - b.position.y);

    const positions = new Map<string, XYPosition>();
    const placeColumn = (items: FlowNode[], x: number) => {
      if (!items.length) return;
      const gap = items.length >= 4 ? 20 : 28;
      const totalHeight = items.reduce((sum, n) => sum + nodeSize(n).height, 0) + gap * (items.length - 1);
      let y = Math.round(-totalHeight / 2);
      for (const n of items) {
        positions.set(n.id, { x, y });
        y += nodeSize(n).height + gap;
      }
    };

    placeColumn(col1, 0);
    placeColumn(col2, 380);
    placeColumn(col3, 800);

    setBoth(
      current.map((n) => {
        const pos = positions.get(n.id);
        return pos ? { ...n, position: pos } : n;
      }),
      currentEdges,
    );
  }, [commit, setBoth]);

  /** Clears images and prompts while keeping the graph layout, connections, and settings. */
  const clearInputs = useCallback(() => {
    commit("clear-inputs");
    const cleared = nodesRef.current.map((n) => {
      if (n.type === "image") return { ...n, data: { ...n.data, asset: null } } as FlowNode;
      if (n.type === "kol" || n.type === "product") return { ...n, data: { ...n.data, assets: [] } } as FlowNode;
      if (n.type === "promptPlan" || n.type === "generate") return { ...n, data: { ...n.data, prompt: "" } } as FlowNode;
      return n;
    });
    setBoth(cleared, edgesRef.current);
  }, [commit, setBoth]);

  /** Removes every node and edge from the canvas (undoable). */
  const clearCanvas = useCallback(() => {
    if (!nodesRef.current.length && !edgesRef.current.length) return;
    commit("clear-canvas");
    setBoth([], []);
  }, [commit, setBoth]);

  /** Replaces the entire graph with a template or snapshot (undoable). */
  const replaceGraph = useCallback(
    (graph: Graph) => {
      commit("replace-graph");
      setBoth(toFlowNodes(graph.nodes), toFlowEdges(graph.edges));
    },
    [commit, setBoth],
  );

  /** Selects one node (or none) without touching history. */
  const selectOnly = useCallback(
    (id: string | null) => {
      setBoth(
        nodesRef.current.map((n) => (n.selected === (n.id === id) ? n : { ...n, selected: n.id === id })),
        deselect(edgesRef.current),
      );
    },
    [setBoth],
  );

  const selectAll = useCallback(() => {
    setBoth(
      nodesRef.current.map((n) => (n.selected ? n : { ...n, selected: true })),
      edgesRef.current,
    );
  }, [setBoth]);

  return {
    nodes,
    edges,
    nodesRef,
    edgesRef,
    onNodesChange,
    onEdgesChange,
    onNodeDragStart,
    connect,
    reconnect,
    removeEdge,
    addNode,
    updateData,
    removeNodes,
    paste,
    copy,
    cut,
    duplicateSelected,
    syncPromptPlanCount,
    autoLayout,
    clearInputs,
    clearCanvas,
    replaceGraph,
    selectOnly,
    selectAll,
    undo,
    redo,
    canUndo: past.current.length > 0,
    canRedo: future.current.length > 0,
  };
}
