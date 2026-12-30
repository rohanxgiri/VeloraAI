import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LockKeyhole } from "lucide-react";
import { createContext, useContext, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { ApiError, createApi } from "./api/client";
import type { LocalSession, WorkspaceApi } from "./api/client";
import { Button, FormError, Pending, TextInput } from "./ui";

type Session = { api: WorkspaceApi; principal: LocalSession; logout: () => void };
const Context = createContext<Session | null>(null);

export function useWorkspace() {
  const session = useContext(Context);
  if (!session) throw new Error("CA workspace session is missing.");
  return session;
}

export function SessionGate({ children }: { children: ReactNode }) {
  const [active, setActive] = useState<{ api: WorkspaceApi; principal: LocalSession; cache: QueryClient } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [expired, setExpired] = useState(false);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const token = String(new FormData(form).get("token") ?? "").trim();
    form.reset();
    setBusy(true);
    setError(null);
    setExpired(false);
    try {
      const principal = await createApi(token).session();
      const cache = new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 20_000,
            gcTime: 120_000,
            retry: (count, failure) => count < 1 && (!(failure instanceof ApiError) || failure.status >= 500),
          },
          mutations: { retry: false, gcTime: 0 },
        },
      });
      const api = createApi(token, () => {
        void cache.cancelQueries();
        cache.clear();
        setActive((current) => current?.cache === cache ? null : current);
        setExpired(true);
      });
      setActive({ api, principal, cache });
    } catch (failure) {
      setError(failure instanceof Error ? failure : new Error());
    } finally {
      setBusy(false);
    }
  }

  if (active) {
    const { api, principal, cache } = active;
    return <QueryClientProvider client={cache}>
      <Context.Provider value={{ api, principal, logout: () => {
        setActive(null);
        void cache.cancelQueries();
        cache.clear();
        setError(null);
        setExpired(false);
      } }}>{children}</Context.Provider>
    </QueryClientProvider>;
  }

  return <main className="sign-in">
    <div className="sign-in-identity"><img src="/velora.svg" alt="" /><span>Velora AI</span></div>
    <section className="sign-in-panel">
      <span className="state-icon"><LockKeyhole size={20} aria-hidden="true" /></span>
      <h1>CA workspace</h1>
      <p>Connect with the CA access token from your local Velora setup.</p>
      {expired && <p className="form-error" role="alert">Your session ended. Connect again to continue.</p>}
      <form className="form-stack" onSubmit={login} autoComplete="off">
        <label>CA access token<TextInput name="token" required type="password" autoComplete="off" spellCheck={false} /></label>
        <FormError error={error} />
        <Button variant="primary" type="submit" disabled={busy}>{busy ? <Pending>Connecting</Pending> : "Connect to workspace"}</Button>
      </form>
      <small>Local development · synthetic data only</small>
    </section>
  </main>;
}
