/** Server only. Who is asking, so the API can count their new downloads. */
import { randomUUID } from "node:crypto";
import type { NextRequest, NextResponse } from "next/server";
import { VISITOR_COOKIE } from "@/lib/settings";

export type Visitor = {
  /** A random number from their cookie. It says nothing about them. */
  id: string;
  /** Empty when no header can be trusted. The API then counts everyone like that together. */
  address: string;
  isNew: boolean;
};

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

/**
 * Only Vercel's own header, and only on Vercel, which overwrites whatever a
 * visitor puts in it. Anywhere else a visitor could write it, and every
 * other address header, themselves.
 */
function trustedAddress(request: NextRequest) {
  const address = process.env.VERCEL ? request.headers.get("x-vercel-forwarded-for") : null;
  if (!address && process.env.NODE_ENV === "production") {
    console.error("No visitor address to trust, so every visitor shares one network limit. Is VERCEL=1 exposed?");
  }
  return address ?? "";
}

export function readVisitor(request: NextRequest): Visitor {
  const known = request.cookies.get(VISITOR_COOKIE.name)?.value ?? "";
  const isNew = !UUID.test(known);
  return { id: isNew ? randomUUID() : known, address: trustedAddress(request), isNew };
}

export function rememberVisitor(response: NextResponse, visitor: Visitor) {
  if (!visitor.isNew) return;
  response.cookies.set(VISITOR_COOKIE.name, visitor.id, {
    httpOnly: true,
    maxAge: VISITOR_COOKIE.maxAgeSeconds,
    path: "/api/planner",
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
  });
}
