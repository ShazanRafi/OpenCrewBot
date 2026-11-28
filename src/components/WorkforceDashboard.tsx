"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  Activity,
  Bot,
  Brain,
  CalendarClock,
  Check,
  CircleAlert,
  Clock3,
  Database,
  FileUp,
  GitBranch,
  Layers3,
  MessageSquare,
  Plug,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";

const API_BASE = `${process.env.NEXT_PUBLIC_WORKFORCE_API_URL || "http://127.0.0.1:8000"}/api/v1`;

type Tab =
  | "overview"
  | "agents"
  | "rooms"
  | "memory"
  | "skills"
  | "approvals"
  | "integrations"
  | "models"
  | "automations"
  | "history";

type Agent = {
  id: string;
  name: string;
  role: string;
  persona: string;
  provider: string;
  model: string;
  skills: string[];
  tools: string[];
  memory_scope: string;
  permission_level: string;
  output_format: string;
};
type Room = { id: string; name: string; topic: string; member_ids: string[] };
type RoomMessage = { id: string; room_id: string; author_type: string; author_id: string; author_name: string; content: string; run_id?: string; task_id?: string; created_at: string };
type AgentMessage = { id: string; agent_id: string; author_type: string; author_id: string; author_name: string; content: string; run_id?: string; created_at: string };
type Task = {
  id: string;
  title: string;
  description: string;
  assigned_agent_id: string;
  skill: string;
  status: string;
  output?: string;
  error?: string;
  attempts: number;
  estimated_cost_usd?: number | null;
};
type Run = {
  id: string;
  request: string;
  status: string;
  mock: boolean;
  created_at: string;
  output?: string;
  error?: string;
  tasks: Task[];
  usage?: { input_tokens?: number; output_tokens?: number };
  estimated_cost_usd?: number | null;
};
type Skill = { id: string; name: string; instructions: string; source: string };
type Approval = {
  id: string;
  action: string;
  preview: string;
  status: string;
  reason: string;
  created_at: string;
  execution?: { source?: string };
};
type Integration = { id: string; name: string; state: string; mode: string; description: string; required_env: string[] };
type WorkflowItem = {
  id: string;
  name: string;
  request: string;
  interval_minutes: number;
  active: boolean;
  next_run_at: string;
  last_run_id?: string;
  last_error?: string;
};
type AuditEvent = { id: number; at: string; actor: string; action: string; resource_id?: string; detail: Record<string, unknown> };
type Memory = { content: string; provenance: { at: string; reason: string }[] };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  const payload: unknown = await response.json();
  if (!response.ok) {
    const detail =
      typeof payload === "object" && payload !== null && "detail" in payload && typeof payload.detail === "string"
        ? payload.detail
        : `Request failed (${response.status}).`;
    throw new Error(detail);
  }
  return payload as T;
}

const tabs: { id: Tab; label: string; icon: typeof Activity }[] = [
  { id: "overview", label: "Work", icon: Activity },
  { id: "agents", label: "Agents", icon: Bot },
  { id: "rooms", label: "Rooms", icon: Layers3 },
  { id: "memory", label: "Memory", icon: Brain },
  { id: "skills", label: "Skills", icon: Sparkles },
  { id: "approvals", label: "Approvals", icon: ShieldCheck },
  { id: "integrations", label: "Integrations", icon: Plug },
  { id: "models", label: "Models", icon: GitBranch },
  { id: "automations", label: "Automations", icon: CalendarClock },
  { id: "history", label: "History", icon: Clock3 },
];

function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <section className={`rounded-2xl border border-white/10 bg-[#181818] p-5 ${className}`}>{children}</section>;
}

function Label({ children }: { children: React.ReactNode }) {
  return <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-neutral-500">{children}</label>;
}

function Field(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm text-neutral-100 outline-none placeholder:text-neutral-600 focus:border-blue-500 ${props.className || ""}`}
    />
  );
}

function AgentEditor({ agent, skills, busy, onSave, onCancel }: { agent: Agent; skills: Skill[]; busy: boolean; onSave: (agent: Agent) => void; onCancel: () => void }) {
  const [draft, setDraft] = useState<Agent>({ ...agent, tools: agent.tools || [], memory_scope: agent.memory_scope || "individual", output_format: agent.output_format || "Markdown" });
  const toggle = (key: "skills" | "tools", value: string) => setDraft((current) => ({ ...current, [key]: current[key].includes(value) ? current[key].filter((item) => item !== value) : [...current[key], value] }));
  return <Card className="p-4 sm:col-span-2 xl:col-span-3"><form onSubmit={(event) => { event.preventDefault(); onSave(draft); }} className="space-y-3">
    <h2 className="font-semibold">Edit {agent.name}</h2>
    <div className="grid gap-3 sm:grid-cols-2"><div><Label>Name</Label><Field required maxLength={60} value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></div><div><Label>Role</Label><Field required maxLength={120} value={draft.role} onChange={(event) => setDraft({ ...draft, role: event.target.value })} /></div></div>
    <div><Label>Instructions / persona</Label><textarea maxLength={8000} value={draft.persona} onChange={(event) => setDraft({ ...draft, persona: event.target.value })} rows={4} className="w-full rounded-xl border border-white/10 bg-[#101010] p-3 text-sm outline-none focus:border-blue-500" /></div>
    <div className="grid gap-3 sm:grid-cols-2"><div><Label>Model provider</Label><select value={draft.provider} onChange={(event) => setDraft({ ...draft, provider: event.target.value })} className="w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm"><option value="google-genai">Google Gemini API</option><option value="ollama">Ollama (local)</option><option value="openai">OpenAI</option><option value="openai-compatible">OpenAI-compatible endpoint</option></select></div><div><Label>Model identifier</Label><Field required maxLength={120} value={draft.model} onChange={(event) => setDraft({ ...draft, model: event.target.value })} /></div></div>
    <div className="grid gap-3 sm:grid-cols-2"><div><Label>Permission</Label><select value={draft.permission_level} onChange={(event) => setDraft({ ...draft, permission_level: event.target.value })} className="w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm"><option value="ask_first">Ask First</option><option value="controlled_access">Controlled Access</option><option value="full_access">Full Access</option></select></div><div><Label>Memory scope</Label><select value={draft.memory_scope} onChange={(event) => setDraft({ ...draft, memory_scope: event.target.value })} className="w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm"><option value="individual">Individual</option><option value="room">Room</option><option value="project">Project</option><option value="user">User</option></select></div></div>
    <div><Label>Expected output format</Label><Field maxLength={120} value={draft.output_format} onChange={(event) => setDraft({ ...draft, output_format: event.target.value })} /></div>
    <div className="grid gap-3 sm:grid-cols-2"><fieldset><legend className="mb-2 text-xs text-neutral-500">Skills</legend><div className="flex flex-wrap gap-2">{skills.map((skill) => <label key={skill.id} className="flex items-center gap-1.5 rounded-lg bg-white/5 px-2 py-1.5 text-xs"><input type="checkbox" checked={draft.skills.includes(skill.id)} onChange={() => toggle("skills", skill.id)} />{skill.name}</label>)}</div></fieldset><fieldset><legend className="mb-2 text-xs text-neutral-500">Read-only tools</legend><div className="flex flex-wrap gap-2">{[{ id: "github_read", name: "GitHub" }, { id: "spreadsheet_read", name: "CSV" }, { id: "web_search", name: "Web search" }, { id: "memory_read", name: "Memory" }].map((tool) => <label key={tool.id} className="flex items-center gap-1.5 rounded-lg bg-white/5 px-2 py-1.5 text-xs"><input type="checkbox" checked={draft.tools.includes(tool.id)} onChange={() => toggle("tools", tool.id)} />{tool.name}</label>)}</div></fieldset></div>
    <div className="flex gap-2"><button type="button" onClick={onCancel} className="rounded-xl border border-white/10 px-4 py-2 text-sm">Cancel</button><button disabled={busy} className="rounded-xl bg-blue-500 px-4 py-2 text-sm font-medium disabled:opacity-40">Save agent</button></div>
  </form></Card>;
}

function AgentChatPanel({ agent, messages, value, onChange, onSend, busy }: { agent: Agent; messages: AgentMessage[]; value: string; onChange: (value: string) => void; onSend: (event: FormEvent) => void; busy: boolean }) {
  return <Card className="flex min-h-[360px] flex-col sm:col-span-2 xl:col-span-3"><div className="mb-3 border-b border-white/5 pb-3"><h2 className="font-semibold">Chat with {agent.name}</h2><p className="mt-1 text-xs text-neutral-500">This is a direct run assigned only to this agent and saved in its conversation history.</p></div><div className="flex-1 space-y-2 overflow-y-auto">{messages.map((message) => <div key={message.id} className={`max-w-[92%] whitespace-pre-wrap rounded-xl p-3 text-sm leading-6 ${message.author_type === "user" ? "ml-auto bg-blue-500/15" : "bg-black/25 text-neutral-300"}`}><p className="mb-1 text-[10px] font-semibold text-neutral-500">{message.author_name}</p>{message.content}</div>)}{messages.length === 0 && <p className="py-8 text-center text-sm text-neutral-600">Start a direct conversation with this specialist.</p>}</div><form onSubmit={onSend} className="mt-3 flex gap-2 border-t border-white/5 pt-3"><textarea required minLength={4} maxLength={12000} value={value} onChange={(event) => onChange(event.target.value)} rows={2} placeholder={`Ask ${agent.name} a question…`} className="min-w-0 flex-1 resize-y rounded-xl border border-white/10 bg-[#101010] p-3 text-sm outline-none focus:border-blue-500" /><button disabled={busy || !value.trim()} className="self-end rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Send</button></form></Card>;
}

function statusColor(status: string) {
  if (["completed", "done", "approved", "configured", "available"].includes(status)) return "text-emerald-400";
  if (["failed", "error", "rejected", "denied", "unconfigured"].includes(status)) return "text-red-400";
  if (["waiting_approval", "pending", "queued", "running", "interrupted"].includes(status)) return "text-amber-300";
  return "text-neutral-400";
}

export function WorkforceDashboard() {
  const [tab, setTab] = useState<Tab>("overview");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [integrations, setIntegrations] = useState<Integration[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [modelConfig, setModelConfig] = useState({ provider: "google-genai", model: "gemini-3.5-flash-lite", ollama_base_url: "http://127.0.0.1:11434", fallback_provider: "", fallback_model: "", input_cost_usd_per_million: "", output_cost_usd_per_million: "", mode: "unknown" });
  const [connected, setConnected] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [taskRequest, setTaskRequest] = useState("");
  const [mock, setMock] = useState(false);
  const [attachmentId, setAttachmentId] = useState("");
  const [agentDescription, setAgentDescription] = useState("");
  const [editingAgentId, setEditingAgentId] = useState("");
  const [activeAgentChatId, setActiveAgentChatId] = useState("");
  const [agentMessages, setAgentMessages] = useState<AgentMessage[]>([]);
  const [agentMessageText, setAgentMessageText] = useState("");
  const [roomName, setRoomName] = useState("");
  const [roomTopic, setRoomTopic] = useState("");
  const [roomMemberIds, setRoomMemberIds] = useState<string[]>([]);
  const [selectedRoomId, setSelectedRoomId] = useState("");
  const [editingRoom, setEditingRoom] = useState(false);
  const [roomDraft, setRoomDraft] = useState({ name: "", topic: "", member_ids: [] as string[] });
  const [roomMessages, setRoomMessages] = useState<RoomMessage[]>([]);
  const [roomMessage, setRoomMessage] = useState("");
  const [permissionLevel, setPermissionLevel] = useState("ask_first");
  const [memoryScope, setMemoryScope] = useState("project");
  const [memoryId, setMemoryId] = useState("default");
  const [memoryText, setMemoryText] = useState("");
  const [memoryProvenance, setMemoryProvenance] = useState<Memory["provenance"]>([]);
  const [githubUrl, setGithubUrl] = useState("");
  const [integrationResult, setIntegrationResult] = useState("");
  const [slackChannel, setSlackChannel] = useState("");
  const [slackText, setSlackText] = useState("");
  const [workflowName, setWorkflowName] = useState("");
  const [workflowRequest, setWorkflowRequest] = useState("");
  const [workflowInterval, setWorkflowInterval] = useState(60);

  const refresh = useCallback(async () => {
    const [health, agentsData, roomsData, skillsData, runsData, approvalsData, integrationsData, workflowsData, historyData, modelData] =
      await Promise.all([
        request<{ ok: boolean; mode: string }>("/health"),
        request<Agent[]>("/agents"),
        request<Room[]>("/rooms"),
        request<Skill[]>("/skills"),
        request<Run[]>("/runs"),
        request<Approval[]>("/approvals"),
        request<Integration[]>("/integrations"),
        request<WorkflowItem[]>("/workflows"),
        request<{ audit: AuditEvent[] }>("/history"),
        request<{ provider: string; model: string; ollama_base_url?: string; fallback_provider?: string; fallback_model?: string; input_cost_usd_per_million?: number | null; output_cost_usd_per_million?: number | null; mode: string }>("/models"),
      ]);
    setConnected(health.ok);
    setMock(health.mode === "mock");
    setAgents(agentsData);
    setRooms(roomsData);
    setSkills(skillsData);
    setRuns(runsData);
    setApprovals(approvalsData);
    setIntegrations(integrationsData);
    setWorkflows(workflowsData);
    setAudit(historyData.audit);
    setModelConfig({
      provider: modelData.provider,
      model: modelData.model,
      ollama_base_url: modelData.ollama_base_url || "http://127.0.0.1:11434",
      fallback_provider: modelData.fallback_provider || "",
      fallback_model: modelData.fallback_model || "",
      input_cost_usd_per_million: modelData.input_cost_usd_per_million?.toString() || "",
      output_cost_usd_per_million: modelData.output_cost_usd_per_million?.toString() || "",
      mode: modelData.mode,
    });
  }, []);

  useEffect(() => {
    let active = true;
    const load = () => {
      if (!active) return;
      void refresh().catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not connect to workforce backend.");
      });
    };
    const initial = window.setTimeout(load, 0);
    const timer = window.setInterval(() => {
      load();
    }, 2500);
    return () => { active = false; window.clearTimeout(initial); window.clearInterval(timer); };
  }, [refresh]);

  useEffect(() => {
    if (tab !== "memory" || !memoryId) return;
    request<Memory>(`/memories/${memoryScope}/${encodeURIComponent(memoryId)}`)
      .then((memory) => {
        setMemoryText(memory.content);
        setMemoryProvenance(memory.provenance);
      })
      .catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Could not read memory."));
  }, [tab, memoryScope, memoryId]);

  const activeRoomId = rooms.some((room) => room.id === selectedRoomId) ? selectedRoomId : rooms[0]?.id || "";

  useEffect(() => {
    if (tab !== "rooms" || !activeRoomId) return;
    let active = true;
    const loadMessages = () => request<RoomMessage[]>(`/rooms/${encodeURIComponent(activeRoomId)}/messages`)
      .then((messages) => { if (active) setRoomMessages(messages); })
      .catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : "Could not load room history."); });
    void loadMessages();
    const timer = window.setInterval(() => void loadMessages(), 2000);
    return () => { active = false; window.clearInterval(timer); };
  }, [tab, activeRoomId]);

  useEffect(() => {
    if (tab !== "agents" || !activeAgentChatId) return;
    let active = true;
    const loadMessages = () => request<AgentMessage[]>(`/agents/${encodeURIComponent(activeAgentChatId)}/messages`)
      .then((messages) => { if (active) setAgentMessages(messages); })
      .catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : "Could not load agent conversation."); });
    void loadMessages();
    const timer = window.setInterval(() => { void loadMessages(); }, 1800);
    return () => { active = false; window.clearInterval(timer); };
  }, [tab, activeAgentChatId]);

  const liveRuns = useMemo(() => runs.filter((run) => ["queued", "planning", "running", "waiting_approval"].includes(run.status)), [runs]);
  const pendingApprovals = useMemo(() => approvals.filter((item) => item.status === "pending"), [approvals]);

  async function perform(action: () => Promise<unknown>, success?: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      if (success) setNotice(success);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }

  async function submitRun(event: FormEvent) {
    event.preventDefault();
    await perform(
      async () => {
        if (!taskRequest.trim()) throw new Error("Describe the business task first.");
        await request("/runs", {
          method: "POST",
          body: JSON.stringify({
            request: taskRequest,
            project_id: "meet-university",
            permission_level: permissionLevel,
            mock,
            attachment_id: attachmentId || null,
          }),
        });
        setTaskRequest("");
      },
      "Task accepted. Follow the plan and task status below.",
    );
  }

  async function uploadCsv(file?: File) {
    if (!file) return;
    await perform(async () => {
      const form = new FormData();
      form.append("file", file);
      const result = await request<{ id: string; filename: string }>("/files/csv", { method: "POST", body: form });
      setAttachmentId(result.id);
      setNotice(`Attached ${result.filename}. It will be analyzed using actual CSV calculations.`);
    });
  }

  async function createAgent(event: FormEvent) {
    event.preventDefault();
    await perform(
      async () => {
        await request("/agents/generate", { method: "POST", body: JSON.stringify({ description: agentDescription }) });
        setAgentDescription("");
      },
      "Agent created and stored in the workspace.",
    );
  }

  async function saveAgent(agentDraft: Agent) {
    if (!editingAgentId) return;
    await perform(async () => {
      const saved = await request<Agent>(`/agents/${encodeURIComponent(editingAgentId)}`, {
        method: "PUT",
        body: JSON.stringify(agentDraft),
      });
      setAgents((current) => current.map((item) => item.id === saved.id ? saved : item));
      setEditingAgentId("");
    }, "Agent definition saved.");
  }

  async function sendAgentChatMessage(event: FormEvent) {
    event.preventDefault();
    if (!activeAgentChatId || !agentMessageText.trim()) return;
    await perform(async () => {
      await request(`/agents/${encodeURIComponent(activeAgentChatId)}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: agentMessageText }),
      });
      setAgentMessageText("");
    }, "Direct agent task started.");
  }

  async function saveRoom(event: FormEvent) {
    event.preventDefault();
    if (!activeRoomId) return;
    await perform(async () => {
      const saved = await request<Room>(`/rooms/${encodeURIComponent(activeRoomId)}`, {
        method: "PUT",
        body: JSON.stringify(roomDraft),
      });
      setRooms((current) => current.map((room) => room.id === saved.id ? saved : room));
      setEditingRoom(false);
    }, "Room settings saved.");
  }

  async function createRoom(event: FormEvent) {
    event.preventDefault();
    await perform(
      async () => {
        await request("/rooms", {
          method: "POST",
          body: JSON.stringify({
            name: roomName,
            topic: roomTopic,
            member_ids: roomMemberIds.length ? roomMemberIds : agents.slice(0, 3).map((agent) => agent.id),
          }),
        });
        setRoomName("");
        setRoomTopic("");
        setRoomMemberIds([]);
      },
      "Collaboration room created.",
    );
  }

  async function sendRoomMessage(event: FormEvent) {
    event.preventDefault();
    await perform(async () => {
      if (!activeRoomId) throw new Error("Choose a collaboration room first.");
      await request(`/rooms/${encodeURIComponent(activeRoomId)}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: roomMessage }),
      });
      setRoomMessage("");
    }, "Room task started. Agents will post their work in this room.");
  }

  async function saveMemory(event: FormEvent) {
    event.preventDefault();
    await perform(async () => {
      const result = await request<Memory>(`/memories/${memoryScope}/${encodeURIComponent(memoryId)}`, {
        method: "PUT",
        body: JSON.stringify({ content: memoryText, reason: "Edited in Memory Manager" }),
      });
      setMemoryProvenance(result.provenance);
    }, "Markdown memory saved with provenance.");
  }

  async function previewSlack(event: FormEvent) {
    event.preventDefault();
    await perform(async () => {
      await request("/actions/slack/preview", {
        method: "POST",
        body: JSON.stringify({ channel: slackChannel, text: slackText }),
      });
      setSlackText("");
    }, "Approval preview created. No Slack message was sent.");
  }

  async function createWorkflow(event: FormEvent) {
    event.preventDefault();
    await perform(async () => {
      await request("/workflows", {
        method: "POST",
        body: JSON.stringify({
          name: workflowName,
          request: workflowRequest,
          interval_minutes: Number(workflowInterval),
          permission_level: "ask_first",
        }),
      });
      setWorkflowName("");
      setWorkflowRequest("");
    }, "Scheduled workflow created.");
  }

  async function testIntegration(id: string) {
    await perform(async () => {
      const result = await request(`/integrations/${id}/test`, { method: "POST" });
      setIntegrationResult(JSON.stringify(result, null, 2));
    });
  }

  async function inspectGithub(event: FormEvent) {
    event.preventDefault();
    await perform(async () => {
      const result = await request("/integrations/github/inspect", {
        method: "POST",
        body: JSON.stringify({ url: githubUrl }),
      });
      setIntegrationResult(JSON.stringify(result, null, 2));
    });
  }

  async function saveModel(event: FormEvent) {
    event.preventDefault();
    await perform(async () => {
      await request("/models", {
        method: "PUT",
        body: JSON.stringify({
          provider: modelConfig.provider,
          model: modelConfig.model,
          ollama_base_url: modelConfig.ollama_base_url,
          fallback_provider: modelConfig.fallback_provider || null,
          fallback_model: modelConfig.fallback_model || null,
          input_cost_usd_per_million: modelConfig.input_cost_usd_per_million ? Number(modelConfig.input_cost_usd_per_million) : null,
          output_cost_usd_per_million: modelConfig.output_cost_usd_per_million ? Number(modelConfig.output_cost_usd_per_million) : null,
        }),
      });
    }, "Default model configuration saved for workforce agents.");
  }

  return (
    <main className="h-full overflow-y-auto bg-[#111] text-neutral-100">
      <div className="mx-auto max-w-[1440px] px-4 py-5 sm:px-8 sm:py-8">
        <header className="mb-7 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-blue-500/15 p-3 text-blue-300"><Workflow size={22} /></div>
            <div>
              <p className="text-xs uppercase tracking-[0.18em] text-neutral-500">OpenCrewBot 2.0</p>
              <h1 className="text-2xl font-semibold tracking-tight">AI Workforce</h1>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className={`rounded-full border border-white/10 px-3 py-1.5 text-xs ${connected ? "text-emerald-300" : "text-red-300"}`}>
              {connected ? `Backend connected · ${modelConfig.mode}` : "Backend offline"}
            </span>
            <button onClick={() => void refresh()} aria-label="Refresh workspace" className="rounded-xl border border-white/10 p-2 text-neutral-300 hover:bg-white/5">
              <RefreshCw size={16} />
            </button>
            <Link href="/" className="rounded-xl border border-white/10 px-3 py-2 text-sm text-neutral-300 hover:bg-white/5">Bot chat</Link>
          </div>
        </header>

        <div className="mb-5 flex gap-1 overflow-x-auto rounded-2xl border border-white/10 bg-[#161616] p-1.5">
          {tabs.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => setTab(id)} className={`flex shrink-0 items-center gap-2 rounded-xl px-3 py-2 text-sm ${tab === id ? "bg-[#292929] text-white" : "text-neutral-400 hover:text-white"}`}>
              <Icon size={15} />{label}
              {id === "approvals" && pendingApprovals.length > 0 && <span className="rounded-full bg-amber-400 px-1.5 text-[10px] font-semibold text-black">{pendingApprovals.length}</span>}
            </button>
          ))}
        </div>

        {error && <div role="alert" className="mb-4 flex items-start gap-2 rounded-xl border border-red-400/20 bg-red-500/10 p-3 text-sm text-red-200"><CircleAlert size={17} className="mt-0.5 shrink-0" />{error}</div>}
        {notice && <div role="status" className="mb-4 flex items-start gap-2 rounded-xl border border-emerald-400/20 bg-emerald-500/10 p-3 text-sm text-emerald-200"><Check size={17} className="mt-0.5 shrink-0" />{notice}</div>}

        {tab === "overview" && (
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(320px,0.7fr)]">
            <div className="space-y-5">
              <Card>
                <div className="mb-4 flex items-center justify-between gap-3">
                  <div><h2 className="text-lg font-semibold">Give the team a task</h2><p className="mt-1 text-sm text-neutral-500">The Chief of Staff plans work, assigns agents, executes dependencies, then assembles results.</p></div>
                  <span className={`rounded-lg px-2.5 py-1 text-xs ${mock ? "bg-amber-500/10 text-amber-300" : "bg-blue-500/10 text-blue-300"}`}>{mock ? "MOCK" : `${modelConfig.provider} · ${modelConfig.model}`}</span>
                </div>
                <form onSubmit={submitRun} className="space-y-3">
                  <textarea value={taskRequest} onChange={(event) => setTaskRequest(event.target.value)} rows={4} maxLength={12000} placeholder="Example: Analyze this sales spreadsheet, find conversion bottlenecks, and recommend next steps." className="w-full resize-y rounded-xl border border-white/10 bg-[#101010] px-3 py-3 text-sm outline-none placeholder:text-neutral-600 focus:border-blue-500" />
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-3 text-xs text-neutral-400">
                      <label className="flex items-center gap-2"><input type="checkbox" checked={mock} onChange={(event) => setMock(event.target.checked)} />Run explicitly in mock mode</label>
                      <label className="flex items-center gap-2">Permission<select value={permissionLevel} onChange={(event) => setPermissionLevel(event.target.value)} className="rounded-lg border border-white/10 bg-[#101010] px-2 py-1.5 text-xs"><option value="ask_first">Ask First</option><option value="controlled_access">Controlled Access</option><option value="full_access">Full Access</option></select></label>
                      <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/10 px-2.5 py-1.5 hover:bg-white/5"><FileUp size={14} />{attachmentId ? "CSV attached" : "Attach CSV"}<input type="file" accept=".csv,text/csv" className="hidden" onChange={(event) => void uploadCsv(event.target.files?.[0])} /></label>
                    </div>
                    <button disabled={busy || !connected} className="rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-400 disabled:opacity-40">{busy ? "Working…" : "Plan and run"}</button>
                  </div>
                  {attachmentId && <p className="text-xs text-emerald-300">CSV uploaded. Data calculations use the provided file; it is stored locally.</p>}
                </form>
              </Card>
              <section>
                <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Execution plan & history</h2><span className="text-xs text-neutral-500">{runs.length} saved runs</span></div>
                <div className="space-y-3">
                  {runs.slice(0, 8).map((run) => (
                    <Card key={run.id} className="p-4">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0"><p className="line-clamp-2 text-sm font-medium">{run.request}</p><p className="mt-1 text-xs text-neutral-500">{new Date(run.created_at).toLocaleString()} · {run.mock ? "MOCK / simulated" : "Live model requested"}</p></div>
                        <span className={`text-xs font-medium ${statusColor(run.status)}`}>{run.status.replaceAll("_", " ")}</span>
                      </div>
                      {run.tasks?.length > 0 && <div className="mt-4 space-y-2 border-t border-white/5 pt-3">{run.tasks.map((task) => (
                        <details key={task.id} className="rounded-xl bg-black/20 px-3 py-2">
                          <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 text-sm"><span>{task.title} <span className="ml-1 text-xs text-neutral-500">· {agents.find((agent) => agent.id === task.assigned_agent_id)?.name || task.assigned_agent_id}</span></span><span className={`text-xs ${statusColor(task.status)}`}>{task.status.replaceAll("_", " ")}</span></summary>
                          <p className="mt-2 text-xs text-neutral-400">{task.description}</p>
                          {(task.output || task.error) && <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap rounded-lg bg-black/30 p-3 text-xs text-neutral-300">{task.error || task.output}</pre>}
                        </details>
                      ))}</div>}
                      {run.output && <details className="mt-3"><summary className="cursor-pointer text-xs text-blue-300">Consolidated output</summary><pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-black/30 p-3 text-xs text-neutral-300">{run.output}</pre></details>}
                      {run.error && <p className="mt-2 text-xs text-red-300">{run.error}</p>}
                      {["interrupted", "failed", "completed_with_errors", "waiting_approval"].includes(run.status) && <button onClick={() => void perform(() => request(`/runs/${run.id}/resume`, { method: "POST" }), "Run resumed.")} className="mt-3 rounded-lg border border-white/10 px-3 py-1.5 text-xs hover:bg-white/5">Resume</button>}
                      {["queued", "planning", "running"].includes(run.status) && <button onClick={() => void perform(() => request(`/runs/${run.id}/cancel`, { method: "POST" }), "Cancellation requested.")} className="mt-3 rounded-lg border border-red-400/20 px-3 py-1.5 text-xs text-red-300 hover:bg-red-500/10">Cancel run</button>}
                    </Card>
                  ))}
                  {runs.length === 0 && <Card className="text-sm text-neutral-500">No task runs yet. Start with one complex business request above.</Card>}
                </div>
              </section>
            </div>
            <aside className="space-y-5">
              <Card>
                <div className="mb-4 flex items-center gap-2"><Activity size={17} className="text-blue-300" /><h2 className="font-semibold">Workforce status</h2></div>
                <div className="grid grid-cols-2 gap-3">
                  {[["Agents", agents.length], ["Rooms", rooms.length], ["Skills", skills.length], ["In progress", liveRuns.length]].map(([label, count]) => <div key={label} className="rounded-xl bg-black/20 p-3"><p className="text-2xl font-semibold">{count}</p><p className="text-xs text-neutral-500">{label}</p></div>)}
                </div>
                <p className="mt-4 text-xs leading-5 text-neutral-500">Live external findings require configured integrations. Mock results are labeled and must not be submitted as verified research.</p>
              </Card>
              <Card>
                <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Pending approvals</h2><button onClick={() => setTab("approvals")} className="text-xs text-blue-300">Open centre</button></div>
                {pendingApprovals.length ? pendingApprovals.slice(0, 3).map((item) => <div key={item.id} className="mb-2 rounded-xl border border-amber-400/10 bg-amber-400/5 p-3"><p className="text-sm font-medium">{item.action.replaceAll("_", " ")}</p><p className="mt-1 line-clamp-2 whitespace-pre-wrap text-xs text-neutral-400">{item.preview}</p></div>) : <p className="text-sm text-neutral-500">No actions waiting for approval.</p>}
              </Card>
              <Card>
                <h2 className="mb-2 font-semibold">Safety boundary</h2>
                <p className="text-sm leading-6 text-neutral-400">Ask First is the default. External task actions require explicit approval before they can execute.</p>
              </Card>
            </aside>
          </div>
        )}

        {tab === "agents" && (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {agents.map((agent) => <Card key={agent.id} className="p-4"><div className="mb-3 flex items-center gap-2"><div className="rounded-lg bg-blue-500/10 p-2 text-blue-300"><Bot size={17} /></div><div><h2 className="font-medium">{agent.name}</h2><p className="text-xs text-neutral-500">{agent.role}</p></div></div><p className="mb-3 text-sm leading-5 text-neutral-400">{agent.persona}</p><p className="mb-2 text-xs text-neutral-500">{agent.provider} · {agent.model}</p><div className="flex flex-wrap gap-1.5">{agent.skills.map((skill) => <span key={skill} className="rounded-full bg-white/5 px-2 py-1 text-[10px] text-neutral-400">{skill}</span>)}</div><p className="mt-3 text-[11px] text-amber-300">Permission: {agent.permission_level.replaceAll("_", " ")}</p><button onClick={() => setEditingAgentId(agent.id)} className="mt-4 rounded-lg border border-white/10 px-3 py-1.5 text-xs hover:bg-white/5">Edit agent</button><button onClick={() => { setActiveAgentChatId(agent.id); setAgentMessageText(""); }} className="ml-2 mt-4 rounded-lg border border-blue-400/20 px-3 py-1.5 text-xs text-blue-200 hover:bg-blue-500/10">Chat</button></Card>)}
              {agents.filter((agent) => agent.id === editingAgentId).map((agent) => <AgentEditor key={agent.id} agent={agent} skills={skills} busy={busy} onSave={saveAgent} onCancel={() => setEditingAgentId("")} />)}
            </div>
            {agents.filter((agent) => agent.id === activeAgentChatId).map((agent) => <AgentChatPanel key={agent.id} agent={agent} messages={agentMessages} value={agentMessageText} onChange={setAgentMessageText} onSend={sendAgentChatMessage} busy={busy} />)}
            <Card className="h-fit">
              <div className="mb-3 flex items-center gap-2"><Sparkles size={17} className="text-blue-300" /><h2 className="font-semibold">Create a specialist</h2></div>
              <p className="mb-4 text-sm leading-5 text-neutral-500">Describe the role. The factory creates a stored agent definition with a safe Ask First permission default.</p>
              <form onSubmit={createAgent} className="space-y-3"><textarea value={agentDescription} onChange={(event) => setAgentDescription(event.target.value)} rows={5} minLength={8} placeholder="Create a university admissions researcher who compares application requirements and cites official sources." className="w-full rounded-xl border border-white/10 bg-[#101010] p-3 text-sm outline-none focus:border-blue-500" /><button disabled={busy || !agentDescription.trim()} className="w-full rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Generate and save agent</button></form>
              <p className="mt-3 text-xs text-neutral-600">Mock-generated personas are drafts. Inspect and edit them before granting tools or permissions.</p>
            </Card>
          </div>
        )}

        {tab === "rooms" && (
          <div className="grid gap-5 xl:grid-cols-[260px_minmax(0,1fr)_340px]">
            <div className="space-y-3"><Card><h2 className="mb-3 font-semibold">Collaboration rooms</h2><div className="space-y-1">{rooms.map((room) => <button key={room.id} onClick={() => setSelectedRoomId(room.id)} className={`w-full rounded-xl p-3 text-left ${activeRoomId === room.id ? "bg-blue-500/15 text-white" : "text-neutral-400 hover:bg-white/5"}`}><span className="block text-sm font-medium">{room.name}</span><span className="mt-1 block text-xs text-neutral-500">{room.member_ids.length} agents</span></button>)}</div></Card>{editingRoom ? <Card><div className="mb-3 flex items-center justify-between"><h3 className="text-sm font-semibold">Edit room</h3><button type="button" onClick={() => setEditingRoom(false)} className="text-xs text-neutral-500">Cancel</button></div><form onSubmit={saveRoom} className="space-y-3"><div><Label>Room name</Label><Field required maxLength={80} value={roomDraft.name} onChange={(event) => setRoomDraft({ ...roomDraft, name: event.target.value })} /></div><div><Label>Purpose</Label><Field maxLength={1000} value={roomDraft.topic} onChange={(event) => setRoomDraft({ ...roomDraft, topic: event.target.value })} /></div><div><Label>Members</Label><div className="max-h-48 space-y-1 overflow-y-auto rounded-xl border border-white/10 bg-[#101010] p-2">{agents.map((agent) => <label key={agent.id} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-neutral-300 hover:bg-white/5"><input type="checkbox" checked={roomDraft.member_ids.includes(agent.id)} onChange={() => setRoomDraft((current) => ({ ...current, member_ids: current.member_ids.includes(agent.id) ? current.member_ids.filter((id) => id !== agent.id) : [...current.member_ids, agent.id] }))} />{agent.name}</label>)}</div></div><button disabled={busy} className="rounded-xl bg-blue-500 px-4 py-2 text-sm font-medium disabled:opacity-40">Save room</button></form></Card> : <Card><div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">Room members</h3><button onClick={() => { const room = rooms.find((item) => item.id === activeRoomId); if (room) { setRoomDraft({ name: room.name, topic: room.topic, member_ids: [...room.member_ids] }); setEditingRoom(true); } }} className="text-xs text-blue-300">Edit</button></div><div className="flex flex-wrap gap-1.5">{(rooms.find((room) => room.id === activeRoomId)?.member_ids || []).map((id) => <span key={id} className="rounded-full bg-white/5 px-2 py-1 text-[10px] text-neutral-400">{agents.find((agent) => agent.id === id)?.name || id}</span>)}</div></Card>}</div>
            <Card className="flex min-h-[520px] flex-col"><div className="mb-4 border-b border-white/5 pb-3"><h2 className="font-semibold">{rooms.find((room) => room.id === activeRoomId)?.name || "Choose a room"}</h2><p className="mt-1 text-xs text-neutral-500">Agents receive room requests, share intermediate outputs, and use completed prerequisite work.</p></div><div className="flex-1 space-y-3 overflow-y-auto">{roomMessages.map((message) => <div key={message.id} className={`max-w-[92%] rounded-xl p-3 ${message.author_type === "user" ? "ml-auto bg-blue-500/15" : "bg-black/25"}`}><div className="mb-1 flex items-center justify-between gap-3"><span className="text-xs font-semibold">{message.author_name}</span><time className="text-[10px] text-neutral-600">{new Date(message.created_at).toLocaleTimeString()}</time></div><p className="whitespace-pre-wrap text-sm leading-6 text-neutral-300">{message.content}</p>{message.run_id && <p className="mt-2 text-[10px] text-neutral-600">Run {message.run_id.slice(0, 8)}{message.task_id ? ` · task ${message.task_id}` : " · consolidated result"}</p>}</div>)}{roomMessages.length === 0 && <p className="py-16 text-center text-sm text-neutral-600">Start a room task. User messages, agent work, and final responses are saved here.</p>}</div><form onSubmit={sendRoomMessage} className="mt-4 flex gap-2 border-t border-white/5 pt-3"><textarea value={roomMessage} onChange={(event) => setRoomMessage(event.target.value)} maxLength={12000} rows={2} placeholder="Give this room a task for its agents…" className="min-w-0 flex-1 resize-y rounded-xl border border-white/10 bg-[#101010] p-3 text-sm outline-none focus:border-blue-500" /><button disabled={busy || !activeRoomId || !roomMessage.trim()} className="self-end rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Send</button></form></Card>
            <div className="space-y-5"><Card><h2 className="mb-3 font-semibold">Create a room</h2><p className="mb-4 text-xs text-neutral-500">Choose the specialists who should plan and answer tasks in this room.</p><form onSubmit={createRoom} className="space-y-3"><div><Label>Room name</Label><Field required value={roomName} onChange={(event) => setRoomName(event.target.value)} /></div><div><Label>Purpose</Label><Field value={roomTopic} onChange={(event) => setRoomTopic(event.target.value)} /></div><div><Label>Agent members</Label><div className="max-h-48 space-y-1 overflow-y-auto rounded-xl border border-white/10 bg-[#101010] p-2">{agents.map((agent, index) => { const defaultSelected = roomMemberIds.length ? roomMemberIds.includes(agent.id) : index < 3; return <label key={agent.id} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-neutral-300 hover:bg-white/5"><input type="checkbox" checked={defaultSelected} onChange={() => setRoomMemberIds((current) => { const selected = current.length ? current : agents.slice(0, 3).map((item) => item.id); return selected.includes(agent.id) ? selected.filter((id) => id !== agent.id) : [...selected, agent.id]; })} />{agent.name}<span className="text-neutral-600">{agent.role}</span></label>; })}</div></div><button disabled={busy || agents.length === 0 || (roomMemberIds.length === 0 && agents.length === 0)} className="w-full rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Create room</button></form></Card><Card><h3 className="mb-2 text-sm font-semibold">Bounded collaboration</h3><p className="text-xs leading-5 text-neutral-500">Each room request creates a bounded task plan. Independent tasks run concurrently; dependent tasks receive prior work to review. Outputs and the consolidated response are saved to room history.</p></Card></div>
          </div>
        )}

        {tab === "memory" && (
          <div className="grid gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
            <Card className="h-fit"><h2 className="mb-4 font-semibold">Memory location</h2><div className="space-y-3"><div><Label>Scope</Label><select value={memoryScope} onChange={(event) => { setMemoryScope(event.target.value); setMemoryId(event.target.value === "agent" ? agents[0]?.id || "" : event.target.value === "room" ? rooms[0]?.id || "" : event.target.value === "user" ? "default" : "meet-university"); }} className="w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm"><option value="agent">Agent</option><option value="room">Room</option><option value="project">Project</option><option value="user">User preference</option></select></div><div><Label>Memory id</Label><Field value={memoryId} onChange={(event) => setMemoryId(event.target.value)} /></div></div></Card>
            <Card><div className="mb-3 flex items-start justify-between gap-3"><div><h2 className="font-semibold">Editable Markdown memory</h2><p className="mt-1 text-xs text-neutral-500">Saved under local data/memories; provenance records time, reason, and content hashes.</p></div><Database size={18} className="text-blue-300" /></div><form onSubmit={saveMemory}><textarea value={memoryText} onChange={(event) => setMemoryText(event.target.value)} rows={18} className="w-full rounded-xl border border-white/10 bg-[#101010] p-3 font-mono text-sm leading-6 outline-none focus:border-blue-500" placeholder="# Memory notes" /><div className="mt-3 flex flex-wrap items-center justify-between gap-3"><span className="text-xs text-neutral-500">{memoryProvenance.length} recorded edits</span><button disabled={busy} className="rounded-xl bg-blue-500 px-4 py-2 text-sm font-medium disabled:opacity-40">Save memory</button></div></form><div className="mt-4 space-y-2">{memoryProvenance.slice(-5).reverse().map((entry, index) => <div key={`${entry.at}-${index}`} className="rounded-lg bg-black/20 px-3 py-2 text-xs"><span className="text-neutral-300">{entry.reason}</span><span className="ml-2 text-neutral-600">{new Date(entry.at).toLocaleString()}</span></div>)}</div></Card>
          </div>
        )}

        {tab === "skills" && <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{skills.map((skill) => <Card key={skill.id}><div className="mb-3 flex items-center gap-2"><Sparkles size={16} className="text-blue-300" /><h2 className="font-medium">{skill.name}</h2></div><p className="text-sm leading-6 text-neutral-400">{skill.instructions}</p><p className="mt-4 text-[10px] uppercase tracking-wide text-neutral-600">{skill.source} · {skill.id}</p></Card>)}</div>}

        {tab === "approvals" && (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
            <div className="space-y-3">
              {approvals.map((item) => <Card key={item.id} className={item.status === "pending" ? "border-amber-400/20" : ""}><div className="flex items-start justify-between gap-3"><div><h2 className="font-medium">{item.action.replaceAll("_", " ")}</h2><p className="mt-1 text-xs text-neutral-500">{item.reason} · {new Date(item.created_at).toLocaleString()}</p></div><span className={`text-xs uppercase ${statusColor(item.status)}`}>{item.status}</span></div><pre className="mt-3 max-h-60 overflow-auto whitespace-pre-wrap rounded-xl bg-black/30 p-3 text-xs text-neutral-300">{item.preview}</pre>{item.status === "pending" && <div className="mt-3 flex gap-2"><button onClick={() => void perform(() => request(`/approvals/${item.id}`, { method: "POST", body: JSON.stringify({ approve: true }) }), "Approval accepted.")} className="rounded-lg bg-emerald-500/15 px-3 py-2 text-xs text-emerald-200 hover:bg-emerald-500/25">Approve</button><button onClick={() => void perform(() => request(`/approvals/${item.id}`, { method: "POST", body: JSON.stringify({ approve: false }) }), "Rejected. Protected action was not executed.")} className="rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-200 hover:bg-red-500/20">Reject</button></div>}{item.execution && <p className="mt-2 text-xs text-emerald-300">Executed after approval · {item.execution.source}</p>}</Card>)}
              {approvals.length === 0 && <Card className="text-sm text-neutral-500">No approval requests yet.</Card>}
            </div>
            <div className="max-w-xl"><Card className="h-fit"><div className="mb-3 flex items-center gap-2"><MessageSquare size={17} className="text-blue-300" /><h2 className="font-semibold">Preview a Slack post</h2></div><p className="mb-4 text-sm leading-5 text-neutral-500">This creates an approval request. Rejection never calls Slack; posting after approval requires a bot token and channel permission.</p><form onSubmit={previewSlack} className="space-y-3"><div><Label>Channel ID or name</Label><Field required value={slackChannel} onChange={(event) => setSlackChannel(event.target.value)} placeholder="C0123456789 or #team" /></div><div><Label>Message</Label><textarea required value={slackText} onChange={(event) => setSlackText(event.target.value)} rows={4} className="w-full rounded-xl border border-white/10 bg-[#101010] p-3 text-sm outline-none focus:border-blue-500" /></div><button disabled={busy} className="w-full rounded-xl border border-amber-300/20 px-4 py-2.5 text-sm text-amber-200 disabled:opacity-40">Create approval preview</button></form></Card></div>
          </div>
        )}

        {tab === "integrations" && (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
            <div className="grid gap-3 sm:grid-cols-2">{integrations.map((item) => <Card key={item.id} className="p-4"><div className="mb-2 flex items-center justify-between gap-2"><div className="flex items-center gap-2"><Plug size={16} className="text-blue-300" /><h2 className="font-medium">{item.name}</h2></div><span className={`text-xs ${statusColor(item.state)}`}>{item.state}</span></div><p className="text-sm leading-5 text-neutral-400">{item.description}</p><p className="mt-3 text-[10px] uppercase tracking-wide text-neutral-600">{item.mode}</p>{item.required_env.length > 0 && <p className="mt-2 text-[10px] text-neutral-500">Config: {item.required_env.join(", ")}</p>}{item.id === "slack" && <button onClick={() => void testIntegration(item.id)} className="mt-3 rounded-lg border border-white/10 px-3 py-1.5 text-xs hover:bg-white/5">Test connection</button>}</Card>)}</div>
            <Card className="h-fit"><h2 className="mb-3 font-semibold">Read-only GitHub inspection</h2><p className="mb-3 text-sm leading-5 text-neutral-500">Fetches public repository metadata, README excerpt, and open issues. It does not modify the repository.</p><form onSubmit={inspectGithub} className="space-y-3"><Field type="url" required placeholder="https://github.com/owner/repository" value={githubUrl} onChange={(event) => setGithubUrl(event.target.value)} /><button disabled={busy} className="w-full rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Inspect repository</button></form>{integrationResult && <pre className="mt-4 max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-black/30 p-3 text-xs text-neutral-300">{integrationResult}</pre>}</Card>
          </div>
        )}

        {tab === "models" && <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px]"><Card><div className="mb-4 flex items-center gap-2"><GitBranch size={17} className="text-blue-300" /><h2 className="font-semibold">Default model provider</h2></div><p className="mb-4 text-sm leading-5 text-neutral-500">The current workforce default is Google Gemini 3.5 Flash-Lite. Saving applies the selected provider/model to all configured workforce agents. If a model call fails, the optional fallback is tried once.</p><form onSubmit={saveModel} className="space-y-4"><div><Label>Provider</Label><select value={modelConfig.provider} onChange={(event) => setModelConfig({ ...modelConfig, provider: event.target.value })} className="w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm"><option value="ollama">Ollama (local)</option><option value="openai">OpenAI</option><option value="openai-compatible">OpenAI-compatible endpoint</option><option value="google-genai">Google Gemini API</option></select></div><div><Label>Model identifier</Label><Field value={modelConfig.model} onChange={(event) => setModelConfig({ ...modelConfig, model: event.target.value })} /></div>{modelConfig.provider === "ollama" && <div><Label>Ollama endpoint</Label><Field value={modelConfig.ollama_base_url} onChange={(event) => setModelConfig({ ...modelConfig, ollama_base_url: event.target.value })} /></div>}<div className="border-t border-white/5 pt-4"><p className="mb-3 text-sm font-medium">Fallback model (optional)</p><div className="space-y-3"><div><Label>Fallback provider</Label><select value={modelConfig.fallback_provider} onChange={(event) => setModelConfig({ ...modelConfig, fallback_provider: event.target.value })} className="w-full rounded-xl border border-white/10 bg-[#101010] px-3 py-2.5 text-sm"><option value="">Disabled</option><option value="ollama">Ollama (local)</option><option value="openai">OpenAI</option><option value="openai-compatible">OpenAI-compatible endpoint</option><option value="google-genai">Google Gemini API</option></select></div>{modelConfig.fallback_provider && <div><Label>Fallback model identifier</Label><Field required value={modelConfig.fallback_model} onChange={(event) => setModelConfig({ ...modelConfig, fallback_model: event.target.value })} placeholder="model name" /></div>}</div></div><div className="border-t border-white/5 pt-4"><p className="mb-3 text-sm font-medium">Optional cost estimates (USD per million tokens)</p><div className="grid gap-3 sm:grid-cols-2"><div><Label>Input rate</Label><Field type="number" min="0" step="any" value={modelConfig.input_cost_usd_per_million} onChange={(event) => setModelConfig({ ...modelConfig, input_cost_usd_per_million: event.target.value })} placeholder="Leave blank for token counts only" /></div><div><Label>Output rate</Label><Field type="number" min="0" step="any" value={modelConfig.output_cost_usd_per_million} onChange={(event) => setModelConfig({ ...modelConfig, output_cost_usd_per_million: event.target.value })} placeholder="Leave blank for token counts only" /></div></div><p className="mt-2 text-xs text-neutral-600">Enter current rates from your provider. Estimates are recorded with runs and are not provider invoices.</p></div><button disabled={busy} className="rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Save model config</button></form></Card><Card><h2 className="mb-3 font-semibold">Usage and estimates</h2><p className="text-sm leading-6 text-neutral-400">Each run records input and output tokens returned by the provider. If both rates are configured, the backend also stores a per-task and run-level estimate using those rates. Local-model electricity and hardware costs are not included.</p><p className="mt-4 rounded-xl bg-black/20 p-3 text-xs text-amber-200">Never put provider credentials in this form or source code. Configure secrets through environment variables.</p></Card></div>}

        {tab === "automations" && (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
            <div className="space-y-3">{workflows.map((workflow) => <Card key={workflow.id}><div className="flex items-start justify-between gap-3"><div><h2 className="font-medium">{workflow.name}</h2><p className="mt-1 text-sm text-neutral-400">{workflow.request}</p><p className="mt-2 text-xs text-neutral-500">Every {workflow.interval_minutes} min · next {new Date(workflow.next_run_at).toLocaleString()}</p>{workflow.last_error && <p className="mt-2 text-xs text-red-300">{workflow.last_error}</p>}</div><div className="flex gap-2"><button onClick={() => void perform(() => request(`/workflows/${workflow.id}/run`, { method: "POST" }), "Workflow run started.")} className="rounded-lg border border-blue-400/20 px-3 py-1.5 text-xs text-blue-200">Run now</button><button onClick={() => void perform(() => request(`/workflows/${workflow.id}?active=${!workflow.active}`, { method: "PATCH" }), workflow.active ? "Workflow paused." : "Workflow resumed.")} className="rounded-lg border border-white/10 px-3 py-1.5 text-xs">{workflow.active ? "Pause" : "Resume"}</button></div></div>{workflow.last_run_id && <button onClick={() => setTab("history")} className="mt-3 text-xs text-blue-300">Last execution: {workflow.last_run_id}</button>}</Card>)}{workflows.length === 0 && <Card className="text-sm text-neutral-500">No scheduled workflows.</Card>}</div>
            <Card className="h-fit"><div className="mb-3 flex items-center gap-2"><CalendarClock size={17} className="text-blue-300" /><h2 className="font-semibold">Schedule a workflow</h2></div><p className="mb-4 text-sm text-neutral-500">Runs locally while the backend is running. History is recorded; intervals have a 1-minute minimum.</p><form onSubmit={createWorkflow} className="space-y-3"><div><Label>Name</Label><Field required value={workflowName} onChange={(event) => setWorkflowName(event.target.value)} /></div><div><Label>Recurring instruction</Label><textarea required value={workflowRequest} onChange={(event) => setWorkflowRequest(event.target.value)} rows={4} className="w-full rounded-xl border border-white/10 bg-[#101010] p-3 text-sm outline-none focus:border-blue-500" /></div><div><Label>Interval (minutes)</Label><Field type="number" min={1} value={workflowInterval} onChange={(event) => setWorkflowInterval(Number(event.target.value))} /></div><button disabled={busy} className="w-full rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-medium disabled:opacity-40">Create schedule</button></form></Card>
          </div>
        )}

        {tab === "history" && <div className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]"><Card><div className="mb-4 flex items-center gap-2"><Clock3 size={17} className="text-blue-300" /><h2 className="font-semibold">Task execution history</h2></div><div className="space-y-2">{runs.map((run) => <div key={run.id} className="rounded-xl bg-black/20 p-3"><div className="flex items-center justify-between gap-2"><span className="line-clamp-1 text-sm">{run.request}</span><span className={`shrink-0 text-xs ${statusColor(run.status)}`}>{run.status}</span></div><p className="mt-1 text-xs text-neutral-500">{run.id} · {new Date(run.created_at).toLocaleString()} · {run.mock ? "mock" : "live model"} · tokens {run.usage?.input_tokens || 0}/{run.usage?.output_tokens || 0} ? estimated cost {run.estimated_cost_usd == null ? "unpriced" : `$${run.estimated_cost_usd.toFixed(6)}`}</p>{run.error && <p className="mt-1 text-xs text-red-300">{run.error}</p>}</div>)}</div></Card><Card><h2 className="mb-4 flex items-center gap-2 font-semibold"><ShieldCheck size={17} className="text-blue-300" />Audit trail</h2><div className="max-h-[70vh] space-y-2 overflow-auto">{audit.map((entry) => <div key={entry.id} className="rounded-xl bg-black/20 p-3"><div className="flex items-center justify-between gap-2"><span className="text-xs font-medium">{entry.action}</span><span className="text-[10px] text-neutral-600">{new Date(entry.at).toLocaleString()}</span></div><p className="mt-1 text-[10px] text-neutral-500">{entry.actor} · {entry.resource_id || "—"}</p><pre className="mt-1 whitespace-pre-wrap text-[10px] text-neutral-600">{JSON.stringify(entry.detail)}</pre></div>)}</div></Card></div>}

        {busy && <div className="fixed bottom-5 right-5 flex items-center gap-2 rounded-xl border border-white/10 bg-[#202020] px-3 py-2 text-xs text-neutral-300 shadow-xl"><RefreshCw size={13} className="animate-spin" />Updating workspace</div>}
      </div>
    </main>
  );
}
