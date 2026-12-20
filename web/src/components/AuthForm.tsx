"use client";

import { FormEvent, useEffect, useState } from "react";
import { signIn } from "next-auth/react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { APP_NAME } from "@/lib/app";
import { PlanData } from "@/lib/plan-model";

const PENDING = "transferly.pending";

type Pending = { inputs: unknown; plan: PlanData };

export function AuthForm({ mode }: { mode: "signup" | "login" }) {
  const router = useRouter();
  const [pending, setPending] = useState<Pending | null>(null);
  const [google, setGoogle] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const raw = sessionStorage.getItem(PENDING);
    if (raw) setPending(JSON.parse(raw) as Pending);
    fetch("/api/auth/google-enabled")
      .then((response) => response.json())
      .then((body) => setGoogle(Boolean(body.enabled)))
      .catch(() => setGoogle(false));
  }, []);

  async function savePending() {
    const raw = sessionStorage.getItem(PENDING);
    if (!raw) {
      router.push("/plans");
      return;
    }
    const response = await fetch("/api/plans", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: raw,
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.message || "Could not save the plan.");
    sessionStorage.removeItem(PENDING);
    router.push(`/plans/${body.id}`);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "signup") {
        const response = await fetch("/api/signup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, email, password }),
        });
        const body = await response.json();
        if (!response.ok) throw new Error(body.message || "Could not create the account.");
      }
      const result = await signIn("credentials", { email, password, redirect: false });
      if (result?.error) throw new Error("Email or password is incorrect.");
      await savePending();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const summary = pending
    ? `${pending.plan.college} to ${pending.plan.targets.map((target) => target.school).join(", ")}`
    : "Sign in to open your saved plans.";

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="border-b border-neutral-200 bg-neutral-50 px-8 py-12 lg:border-b-0 lg:border-r">
        <Link href="/" className="text-xs text-neutral-500 underline">
          Back to search
        </Link>
        <p className="mt-10 text-[11px] tracking-[0.16em] text-neutral-500">YOUR PLAN IS READY</p>
        <h1 className="mt-3 text-3xl font-medium tracking-tight">
          {pending ? "Save this plan to your account." : `Welcome to ${APP_NAME}.`}
        </h1>
        <p className="mt-3 text-sm text-neutral-600">{summary}</p>
        {pending && (
          <div className="relative mt-8 overflow-hidden border border-neutral-200 bg-white p-5">
            <div className="pointer-events-none select-none blur-[3px]">
              <p className="text-sm font-medium">Your transfer plan</p>
              <ul className="mt-4 space-y-2 text-sm">
                {pending.plan.cards.slice(0, 6).map((card) => (
                  <li key={card.number} className="flex justify-between border-b border-neutral-100 py-2">
                    <span>{card.options[0]?.join(" and ")}</span>
                    <span className="text-neutral-500">{card.tags.join(" ")}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </section>

      <section className="px-8 py-12">
        <h2 className="text-2xl font-medium">{mode === "signup" ? "Create an account" : "Log in"}</h2>
        <form onSubmit={onSubmit} className="mt-8 max-w-sm space-y-4">
          {mode === "signup" && (
            <label className="block text-sm">
              Name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                className="mt-1 w-full border border-neutral-300 px-3 py-2"
                required
              />
            </label>
          )}
          <label className="block text-sm">
            Email
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="mt-1 w-full border border-neutral-300 px-3 py-2"
              required
            />
          </label>
          <label className="block text-sm">
            Password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              minLength={8}
              className="mt-1 w-full border border-neutral-300 px-3 py-2"
              required
            />
          </label>
          {error && <p className="text-sm">{error}</p>}
          <button type="submit" disabled={busy} className="w-full bg-black px-4 py-3 text-sm text-white disabled:bg-neutral-300">
            {busy ? "Please wait…" : mode === "signup" ? "Create account" : "Log in"}
          </button>
        </form>
        {google && (
          <button
            type="button"
            className="mt-3 w-full max-w-sm border border-neutral-300 px-4 py-3 text-sm"
            onClick={() => signIn("google", { callbackUrl: "/plans/continue" })}
          >
            Continue with Google
          </button>
        )}
        <p className="mt-6 text-sm text-neutral-600">
          {mode === "signup" ? (
            <>
              Already have an account?{" "}
              <Link href="/login" className="underline">
                Log in
              </Link>
            </>
          ) : (
            <>
              Need an account?{" "}
              <Link href="/signup" className="underline">
                Sign up
              </Link>
            </>
          )}
        </p>
      </section>
    </main>
  );
}
