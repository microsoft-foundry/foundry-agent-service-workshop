import { useEffect, useMemo, useState } from "react";
import {
  InteractionRequiredAuthError,
  type AccountInfo,
  type AuthenticationResult,
} from "@azure/msal-browser";
import { useMsal } from "@azure/msal-react";
import { AnnotationForm, type AnnotationInput } from "./Annotation";
import { resolveApiBaseUrl } from "./origin";
import { agentTracesUrl, responseTracesUrl } from "./traces";

type AgentKind = "hosted" | "prompt";
type Version = { version: string; status: string; kind?: AgentKind };
type ToolActivity = {
  id: string;
  name: string;
  source: string;
  status: string;
  arguments?: unknown;
  result?: unknown;
};
type Approval = {
  approvalRequestId: string;
  responseId: string;
  sessionId?: string;
  actions: Array<Record<string, unknown>>;
  decided?: boolean;
};
type Message = {
  id: string;
  createdAt: number;
  role: "user" | "assistant";
  content: string;
  tools: ToolActivity[];
  responseId?: string;
  traceId?: string;
  approval?: Approval;
};
type Conversation = {
  id: string;
  version: string;
  kind: AgentKind;
  sessionId?: string;
  previousResponseId?: string;
  messages: Message[];
};
type StreamEvent = {
  content?: string;
  sessionId?: string;
  agentVersion?: string;
  responseId?: string;
  traceId?: string;
  approvalRequestId?: string;
  actions?: Array<Record<string, unknown>>;
  id?: string;
  name?: string;
  source?: string;
  status?: string;
  arguments?: unknown;
  result?: unknown;
  message?: string;
};

const API = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL, window.location.origin);
const SCOPE = import.meta.env.VITE_FOUNDRY_SCOPE;
const PORTAL_URL = import.meta.env.VITE_FOUNDRY_PORTAL_URL;
// Annotations read the agent span from Log Analytics and write feedback to Azure Monitor.
const LOG_ANALYTICS_SCOPE = "https://api.loganalytics.io/.default";
const AZURE_MONITOR_SCOPE = "https://monitor.azure.com/.default";

function getAccount(accounts: AccountInfo[]): AccountInfo | null {
  return accounts[0] ?? null;
}

async function acquireFoundryToken(
  instance: ReturnType<typeof useMsal>["instance"],
  account: AccountInfo,
  scope = SCOPE,
): Promise<AuthenticationResult> {
  try {
    return await instance.acquireTokenSilent({ account, scopes: [scope] });
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      return instance.acquireTokenPopup({ account, scopes: [scope] });
    }
    throw error;
  }
}

async function readStream(
  response: Response,
  onEvent: (name: string, value: StreamEvent) => void,
): Promise<void> {
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail ?? `The local API returned HTTP ${response.status}.`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      const eventName = frame.match(/^event:\s*(.+)$/m)?.[1];
      const data = frame.match(/^data:\s*(.+)$/m)?.[1];
      if (!eventName || !data) continue;
      const event = JSON.parse(data) as StreamEvent;
      if (eventName === "error") throw new Error(event.message ?? "The agent request failed.");
      if (eventName === "done") completed = true;
      onEvent(eventName, event);
    }
    if (done) {
      if (!completed) throw new Error("The agent stream ended before it completed.");
      break;
    }
  }
}

function displayJson(value: unknown): string {
  if (value === undefined) return "Not included in the response stream.";
  if (value === null || value === "") return JSON.stringify(value);
  if (typeof value === "string") {
    try {
      return JSON.stringify(JSON.parse(value), null, 2);
    } catch {
      return value;
    }
  }
  return JSON.stringify(value, null, 2);
}

export default function App() {
  const { instance, accounts } = useMsal();
  const account = instance.getActiveAccount() ?? getAccount(accounts);
  const [versions, setVersions] = useState<Version[]>([]);
  const [selectedVersion, setSelectedVersion] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const traces = useMemo(() => {
    try {
      return {
        url: agentTracesUrl(
          PORTAL_URL,
          import.meta.env.VITE_FOUNDRY_PROJECT_ID,
          import.meta.env.VITE_FOUNDRY_AGENT_NAME,
          import.meta.env.VITE_ENTRA_TENANT_ID,
        ),
      };
    } catch (cause) {
      return { error: cause instanceof Error ? cause.message : "Could not build the trace link." };
    }
  }, []);
  const active = conversations.find((conversation) => conversation.id === activeId);
  const statusLabel = useMemo(
    () => versions.find((item) => item.version === selectedVersion)?.status ?? "",
    [selectedVersion, versions],
  );

  async function getToken(): Promise<string> {
    if (!account) throw new Error("Sign in with your workshop Entra account first.");
    return (await acquireFoundryToken(instance, account)).accessToken;
  }

  async function saveAnnotation(traceId: string, version: string, input: AnnotationInput) {
    if (!account) throw new Error("Sign in with your workshop Entra account first.");
    // Each API needs its own token; MSAL gets them from the same sign-in.
    const [foundry, logs, monitor] = [
      await acquireFoundryToken(instance, account),
      await acquireFoundryToken(instance, account, LOG_ANALYTICS_SCOPE),
      await acquireFoundryToken(instance, account, AZURE_MONITOR_SCOPE),
    ];
    const response = await fetch(`${API}/api/annotations`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${foundry.accessToken}`,
        "X-Log-Analytics-Token": logs.accessToken,
        "X-Azure-Monitor-Token": monitor.accessToken,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ trace_id: traceId, agent_version: version, ...input }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(typeof body.detail === "string" ? body.detail : `Could not save the annotation (HTTP ${response.status}).`);
    }
  }

  function newConversation(version = selectedVersion): Conversation | null {
    if (!version) return null;
    const conversation: Conversation = {
      id: crypto.randomUUID(),
      version,
      kind: versions.find((item) => item.version === version)?.kind ?? "hosted",
      messages: [],
    };
    setConversations((existing) => [...existing, conversation]);
    setActiveId(conversation.id);
    return conversation;
  }

  function updateConversation(id: string, change: (conversation: Conversation) => Conversation) {
    setConversations((existing) =>
      existing.map((conversation) => (conversation.id === id ? change(conversation) : conversation)),
    );
  }

  function updateLastMessage(conversationId: string, change: (message: Message) => Message) {
    updateConversation(conversationId, (conversation) => ({
      ...conversation,
      messages: conversation.messages.map((message, index) =>
        index === conversation.messages.length - 1 ? change(message) : message,
      ),
    }));
  }

  async function loadVersions(currentAccount: AccountInfo) {
    const token = (await acquireFoundryToken(instance, currentAccount)).accessToken;
    const response = await fetch(`${API}/api/versions`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail ?? `Could not list versions (HTTP ${response.status}).`);
    }
    const result = (await response.json()) as { versions: Version[] };
    setVersions(result.versions);
    if (result.versions.length) {
      const latest = result.versions.find((item) => item.status === "active") ?? result.versions[0];
      setSelectedVersion(latest.version);
    }
  }

  useEffect(() => {
    if (!account) return;
    loadVersions(account).catch((cause: unknown) =>
      setError(cause instanceof Error ? cause.message : "Could not load agent versions."),
    );
  }, [account?.homeAccountId]);

  async function postStream(
    url: string,
    body: Record<string, unknown>,
    conversationId: string,
  ) {
    const token = await getToken();
    const response = await fetch(`${API}${url}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
    await readStream(response, (name, value) => {
      if (name === "session" && value.sessionId) {
        updateConversation(conversationId, (conversation) => ({
          ...conversation,
          sessionId: value.sessionId,
        }));
      } else if (name === "text") {
        updateLastMessage(conversationId, (message) => ({
          ...message,
          content: message.content + (value.content ?? ""),
        }));
      } else if (name === "tool") {
        updateLastMessage(conversationId, (message) => {
          const index = message.tools.findIndex((tool) => tool.id === value.id);
          const previous = message.tools[index];
          const activity: ToolActivity = {
            id: value.id ?? crypto.randomUUID(),
            name: value.name ?? previous?.name ?? "Tool",
            source: value.source ?? previous?.source ?? "Unknown source",
            status: value.status ?? "running",
            arguments: value.arguments === undefined ? previous?.arguments : value.arguments,
            result: value.result === undefined ? previous?.result : value.result,
          };
          const tools = [...message.tools];
          if (index >= 0) tools[index] = activity;
          else tools.push(activity);
          return { ...message, tools };
        });
      } else if (name === "trace" && value.traceId) {
        updateLastMessage(conversationId, (message) => ({ ...message, traceId: value.traceId }));
      } else if (name === "approval_required") {
        updateLastMessage(conversationId, (message) => ({
          ...message,
          approval: {
            approvalRequestId: value.approvalRequestId ?? "",
            responseId: value.responseId ?? "",
            sessionId: value.sessionId,
            actions: value.actions ?? [],
          },
        }));
      } else if (name === "done") {
        updateConversation(conversationId, (conversation) => ({
          ...conversation,
          sessionId: value.sessionId ?? conversation.sessionId,
          previousResponseId: value.responseId ?? conversation.previousResponseId,
          messages: conversation.messages.map((message, index) =>
            index === conversation.messages.length - 1
              ? { ...message, responseId: value.responseId, createdAt: Date.now() }
              : message,
          ),
        }));
      }
    });
  }

  async function sendMessage(text: string) {
    if (busy || !text.trim()) return;
    const conversation = active ?? newConversation();
    if (!conversation || !text.trim()) return;
    const userMessage: Message = {
      id: crypto.randomUUID(),
      createdAt: Date.now(),
      role: "user",
      content: text.trim(),
      tools: [],
    };
    const assistantMessage: Message = {
      id: crypto.randomUUID(),
      createdAt: Date.now(),
      role: "assistant",
      content: "",
      tools: [],
    };
    updateConversation(conversation.id, (current) => ({
      ...current,
      messages: [...current.messages, userMessage, assistantMessage],
    }));
    setDraft("");
    setBusy(true);
    setError("");
    try {
      await postStream(
        "/api/chat/stream",
        {
          text: text.trim(),
          agent_version: conversation.version,
          agent_kind: conversation.kind,
          session_id: conversation.sessionId,
          previous_response_id: conversation.previousResponseId,
        },
        conversation.id,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The agent request failed.");
    } finally {
      setBusy(false);
    }
  }

  async function decideApproval(message: Message, approve: boolean) {
    if (!active || !message.approval || busy) return;
    if (active.kind === "hosted" && !message.approval.sessionId) return;
    const request = message.approval;
    setBusy(true);
    setError("");
    try {
      await postStream(
        "/api/chat/approve",
        {
          agent_version: active.version,
          agent_kind: active.kind,
          session_id: request.sessionId,
          previous_response_id: request.responseId,
          approval_request_id: request.approvalRequestId,
          approve,
        },
        active.id,
      );
      updateLastMessage(active.id, (current) => ({
        ...current,
        approval:
          current.approval?.approvalRequestId === request.approvalRequestId
            ? { ...current.approval, decided: true }
            : current.approval,
      }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not send your approval decision.");
    } finally {
      setBusy(false);
    }
  }

  async function signIn() {
    setError("");
    try {
      const result = await instance.loginPopup({ scopes: [SCOPE] });
      instance.setActiveAccount(result.account);
      await loadVersions(result.account);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign-in failed.");
    }
  }

  async function signOut() {
    await instance.logoutPopup({ account: account ?? undefined });
    setConversations([]);
    setActiveId("");
    setVersions([]);
    setSelectedVersion("");
  }

  function changeVersion(version: string) {
    setSelectedVersion(version);
    if (active && active.version !== version) newConversation(version);
  }

  if (!account) {
    return (
      <main className="signin-shell">
        <section className="signin-card">
          <div className="brand-mark">S</div>
          <p className="eyebrow">FOUNDRY AGENTS WORKSHOP</p>
          <h1>Shopping Assistant</h1>
          <p>Sign in with your workshop account to chat with the deployed assistant.</p>
          <button className="primary-button" onClick={signIn}>Sign in with Microsoft</button>
          {error && <p className="error-banner" role="alert">{error}</p>}
          <p className="fine-print">Your Foundry access controls what you can invoke.</p>
        </section>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark small">S</div>
          <div><strong>Shopping Assistant</strong><span>Workshop chat</span></div>
        </div>
        <button className="new-chat-button" onClick={() => newConversation()}>＋ New chat</button>
        <div className="history-heading">THIS BROWSER SESSION</div>
        <nav className="history-list" aria-label="Conversation history">
          {conversations.map((conversation, index) => (
            <button
              key={conversation.id}
              className={`history-item ${conversation.id === activeId ? "selected" : ""}`}
              onClick={() => {
                setActiveId(conversation.id);
                setSelectedVersion(conversation.version);
              }}
            >
              <span>Conversation {index + 1}</span>
              <small>Version {conversation.version}</small>
            </button>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="avatar">{(account.name ?? account.username).slice(0, 1).toUpperCase()}</div>
          <div className="user-copy"><strong>{account.name ?? account.username}</strong><span>Signed in</span></div>
          <button className="signout-button" onClick={signOut} aria-label="Sign out">↗</button>
        </div>
      </aside>

      <main className="chat-panel">
        <header className="topbar">
          <div><span className="eyebrow">LOCAL WEB CHAT</span><h1>Shopping Assistant</h1></div>
          <label className="version-control">
            <span>Agent version</span>
            <select value={selectedVersion} onChange={(event) => changeVersion(event.target.value)}>
              {versions.map((item) => (
                <option key={item.version} value={item.version}>
                  v{item.version} · {item.status}
                </option>
              ))}
            </select>
          </label>
        </header>

        {error && <div className="error-banner inline-error" role="alert">{error}</div>}
        {active ? (
          <>
            <section className="conversation-meta" aria-label="Conversation details">
              <span><b>Requested version</b> {active.version} <small>({statusLabel || "selected"})</small></span>
              {active.kind === "prompt" ? (
                <>
                  <span><b>Previous response ID</b> <code>{active.previousResponseId ?? "Set after the first reply"}</code></span>
                  <span className="version-note">Prompt agent: no session. Each turn sends the previous response ID and pins version {active.version}.</span>
                </>
              ) : (
                <>
                  <span><b>Session ID</b> <code>{active.sessionId ?? "Created when you send a message"}</code></span>
                  <span className="version-note">A version change starts a new conversation. An idle Foundry session may resume on the endpoint's selected version.</span>
                </>
              )}
            </section>
            <section className="messages" aria-live="polite">
              {active.messages.length === 0 && (
                <div className="welcome-card">
                  <div className="welcome-icon">✦</div>
                  <h2>How can I help?</h2>
                  <p>Ask a question about shopping, an order, or a return.</p>
                </div>
              )}
              {active.messages.map((message) => (
                <article key={message.id} className={`message ${message.role}`}>
                  <div className="message-avatar">{message.role === "assistant" ? "S" : "You"}</div>
                  <div className="message-body">
                    <div className="message-label">{message.role === "assistant" ? "Assistant" : "You"}</div>
                    <div className="message-content">{message.content || (busy && message.role === "assistant" ? "Thinking…" : "")}</div>
                    {message.tools.map((tool) => (
                      <details className="tool-card" key={tool.id}>
                        <summary>
                          <span className="tool-dot" />
                          <span className="tool-name">{tool.name}</span>
                          <span className="tool-source">{tool.source}</span>
                          <span className="tool-status">{tool.status}</span>
                        </summary>
                        <div className="tool-details">
                          <strong>Arguments</strong><pre>{displayJson(tool.arguments)}</pre>
                          <strong>Result</strong>
                          {tool.result !== undefined ? (
                            <pre>{displayJson(tool.result)}</pre>
                          ) : (
                            <p>{busy ? "Waiting for tool output…" : "Tool output was not included in the response stream. Inspect the trace for details."}</p>
                          )}
                        </div>
                      </details>
                    ))}
                    {message.approval && (
                      <div className="approval-card">
                        <strong>Approval needed</strong>
                        <p>The assistant is waiting before running this tool. Review the arguments above.</p>
                        {message.approval.actions.map((action, index) => (
                          <p className="approval-action" key={index}>{String(action.name ?? "Requested tool")}</p>
                        ))}
                        {message.approval.decided ? (
                          <span className="tool-status">Decision sent</span>
                        ) : (
                          <div className="approval-actions">
                            <button className="primary-button" disabled={busy} onClick={() => decideApproval(message, true)}>Approve</button>
                            <button className="secondary-button" disabled={busy} onClick={() => decideApproval(message, false)}>Decline</button>
                          </div>
                        )}
                      </div>
                    )}
                    {message.responseId && (
                      <div className="trace-link">
                        {traces.url ? (
                          <a href={responseTracesUrl(traces.url, message.createdAt)} target="_blank" rel="noreferrer">Open Foundry portal traces ↗</a>
                        ) : (
                          <span role="alert">{traces.error}</span>
                        )}
                        {message.traceId ? (
                          <span>Trace ID <code>{message.traceId}</code></span>
                        ) : (
                          <span>Trace ID was not provided for this request.</span>
                        )}
                      </div>
                    )}
                    {message.responseId && message.traceId && (
                      <AnnotationForm
                        onSave={(input) => saveAnnotation(message.traceId!, active.version, input)}
                      />
                    )}
                  </div>
                </article>
              ))}
              <div id="messages-end" />
            </section>
            <form
              className="composer"
              onSubmit={(event) => {
                event.preventDefault();
                void sendMessage(draft);
              }}
            >
              <textarea
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
                placeholder="Ask the shopping assistant..."
                rows={2}
                aria-label="Message (Enter to send, Shift+Enter for a new line)"
                disabled={busy}
              />
              <div className="composer-bottom">
                <span>Uses your signed-in Foundry permissions. Do not enter real personal data.</span>
                <button className="primary-button" disabled={busy || !draft.trim()}>Send&nbsp; ↑</button>
              </div>
            </form>
          </>
        ) : (
          <section className="empty-chat">
            <h2>Choose an agent version</h2>
            <p>Start a new chat to create a Foundry session on the selected version.</p>
            <button className="primary-button" disabled={!selectedVersion} onClick={() => newConversation()}>Start a chat</button>
          </section>
        )}
      </main>
    </div>
  );
}
